"""The day on which the engine changes, in a memory with two teams.

ana's engine folder is a git clone, as a person has it. It holds the older engine first,
and then somebody switches it to this one: below a loop that is at work, beside a program
of her own that commits, merges and pushes by itself, and with a rebase that the older
engine has left open. ben still has the older engine. And there is a way back. Whatever
happens, each note is on the server in the end, or lies aside and is named.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import (
    BASH, Computer, LIST, TwoClonesTestCase, writable)
from tests.integration.test_older_engine import OLDER, unpack
from tests.unit.ops._key_forms import FORMS

OPS = "teams/ops/"
SHARED_LIST = OPS + "work/p/list.md"
PLAN = OPS + "work/260101-pot/"
THE_PLAN = """# Plan: The pot

> Status: ready

## Target packages

- ~/pot

## Tasks

- \u2b1c **1** [e2e] [kb] Buy a pot, note it with `learn`.
  *Verify:* `true` ends with 0

## Acceptance criteria

- [ ] there is a pot

<promise>TASK_COMPLETE</promise>
"""
#: In place of Claude Code: it says that it works, waits for the word, does the one task
#: with the program of the engine folder, and says that it is done.
STAND_IN = """#!/usr/bin/env bash
exec "$STAND_IN_PYTHON" "$STAND_IN_DOES"
"""
DOES = """
import os, subprocess, sys, time
place, engine, plan = (os.environ["STAND_IN_" + k] for k in ("PLACE", "ENGINE", "PLAN"))
open(os.path.join(place, "at-work"), "w").close()
end = time.monotonic() + 240
while not os.path.exists(os.path.join(place, "go-on")):
    if time.monotonic() > end:
        sys.exit("nobody has given the word")
    time.sleep(0.1)
subprocess.run([sys.executable, os.path.join(engine, "scripts", "agentware"), "learn",
                "--topic", "the-pot", "--summary", "s", "--tags", "pot", "--content",
                "written by the loop"], check=True)
with open(os.path.join(plan, "plan.md"), encoding="utf-8") as f:
    text = f.read()
with open(os.path.join(plan, "plan.md"), "w", encoding="utf-8", newline="\\n") as f:
    f.write(text.replace("\\u2b1c", "\\u2705", 1))
with open(os.path.join(plan, "worklog.md"), "a", encoding="utf-8", newline="\\n") as f:
    f.write("- did the task\\n")
print("<promise>TASK_COMPLETE</promise>")
"""
#: A program that somebody has built around the older engine: it commits with memfor's
#: word, and fetches, merges and pushes itself, until the server has it.
HER_OWN = """
import subprocess, sys, time
engine, clone = sys.argv[1:]
subprocess.run([sys.executable, engine, "kb-git", "commit", "--tag", "own"], cwd=clone)
for _ in range(40):
    done = [subprocess.run(["git", *words], cwd=clone).returncode for words in (
        ["fetch", "-q", "origin"], ["merge", "-q", "--no-edit", "origin/main"],
        ["push", "-q", "origin", "HEAD:refs/heads/main"])]
    if not any(done):
        sys.exit(0)
    time.sleep(0.25)
sys.exit("the server has never taken it")
"""
#: What a private word would be, and the hook of this clone that looks for it.
WORD = "quorvex"
NO_WORD = """#!/bin/sh
if git diff --cached -U0 | grep '^+' | grep -q %s; then
  echo 'a private word' >&2
  exit 1
fi
""" % WORD


class DayOfChangeTest(TwoClonesTestCase):

    @classmethod
    def setUpClass(cls):
        """The engine folder with both engines: a commit of the older one, and one of all
        files as they lie here now."""
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory(prefix="aw-day-", ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        room = os.path.realpath(tmp.name)
        cls.engines, index = os.path.join(room, "engine"), os.path.join(room, "index")
        cls.his = unpack(os.path.join(room, "his"))
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", REPO_ROOT,
                        cls.engines], check=True)

        def git(*words, folder=REPO_ROOT, **env):
            return subprocess.run(
                ["git", *words], cwd=folder, check=True, stdout=subprocess.PIPE,
                env=dict(os.environ, **env)).stdout.decode().strip()

        here = dict(GIT_DIR=os.path.join(cls.engines, ".git"), GIT_WORK_TREE=REPO_ROOT,
                    GIT_INDEX_FILE=index)
        git("read-tree", "HEAD", **here)
        git("add", "-A", **here)
        cls.newer = git("-c", "user.name=ana", "-c", "user.email=ana@example.invalid",
                        "commit-tree", git("write-tree", **here), "-p", "HEAD", "-m", "now",
                        folder=cls.engines)
        git("checkout", "-q", "--detach", OLDER, folder=cls.engines)

    def setUp(self):
        super().setUp()
        self.ana = self.begin(self.folders)
        self.engine = os.path.join(self.ana.home, "engine")
        shutil.copytree(self.engines, self.engine, symlinks=True)
        self.addCleanup(shutil.rmtree, self.engine, onerror=writable)
        self.program = [sys.executable, os.path.join(self.engine, "scripts", "agentware")]
        self.ben = Computer(self, "ben", self.hub)
        for who in (self.ana, self.ben):
            who.env.update(AGENTWARE_ORG_ROOT=who.clone, AGENTWARE_TEAM="ops",
                           AGENTWARE_USER_HANDLE=who.name)
        self.ana.write(PLAN + "plan.md", THE_PLAN.encode())
        self.learns("before")
        self.old_save()

    # --- what people do
    def switch(self, to):
        """Somebody brings another engine into the folder; nobody is asked to stop."""
        self.ana.run("git", "checkout", "-q", "--detach", to, cwd=self.engine)

    def says(self, *words, code=0, who=None):
        who = who or self.ana
        got, out, err = who.command(*words, program=self.program if who is self.ana
                                    else self.his)
        self.assertEqual(got, code, "%s\n%s%s" % (words, out, err))
        return out + err

    def learns(self, topic, text=None, who=None):
        return self.says("learn", "--topic", topic, "--summary", "s", "--tags", "pot",
                         "--content", text or "text of " + topic, who=who)

    def old_save(self, who=None):
        """As the older engine wants it: both words are typed."""
        self.says("kb-git", "commit", "--tag", "notes", who=who)
        return self.says("kb-git", "push", who=who)

    def ben_writes(self, topic, text=None):
        self.says("kb-git", "pull", who=self.ben)
        self.learns(topic, text, who=self.ben)
        self.assertIn("kb-git push: pushed", self.old_save(self.ben))

    def her_own(self):
        return subprocess.Popen(
            [sys.executable, "-c", HER_OWN, self.program[1], self.ana.clone],
            env=self.ana.env, cwd=self.ana.clone, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    # --- what must hold
    def arrived(self, *topics):
        for topic in topics:
            text = self.there("%slearnings/%s.md" % (OPS, topic))
            self.assertIn(b"text of " + topic.encode(), text or b"", topic)

    def once(self, *topics):
        """One commit has brought each note, however many programs were at work."""
        for topic in topics:
            made = self.ana.run("git", "log", "--no-merges", "--format=%H", "main", "--",
                                "%slearnings/%s.md" % (OPS, topic), cwd=self.hub).split()
            self.assertEqual(len(made), 1, topic)

    def at_rest(self):
        """The next save sends all that is left, and git has nothing open."""
        self.assertIn("saved and sent", self.learns("the-end"))
        self.arrived("before", "the-end")
        self.assertEqual(self.ana.git("status", "--porcelain"), "")
        self.assertEqual(self.ana.git("rev-parse", "HEAD"),
                         self.ana.run("git", "rev-parse", "main", cwd=self.hub).strip())

    # --- the day
    def test_the_engine_changes_below_a_loop(self):
        home = self.ana.home
        self.ana.write("bin/claude", STAND_IN.encode(), folder=home)
        self.ana.write("does.py", DOES.encode(), folder=home)
        os.chmod(os.path.join(home, "bin", "claude"), 0o755)
        env = dict(self.ana.env, AGENTWARE_CLI="claude", AGENTWARE_NO_STREAM="1",
                   AGENTWARE_METRICS_EMIT="0", AGENTWARE_DISABLE_ORG_LINT="1",
                   AGENTWARE_DISABLE_RELEASE_GATE="1", AGENTWARE_DISABLE_TARGET_GATE="1",
                   STAND_IN_PYTHON=sys.executable.replace(os.sep, "/"),
                   STAND_IN_DOES=os.path.join(home, "does.py"), STAND_IN_PLACE=home,
                   STAND_IN_ENGINE=self.engine,
                   STAND_IN_PLAN=os.path.join(self.ana.clone, *PLAN.split("/")[:-1]))
        env["PATH"] = os.path.join(home, "bin") + os.pathsep + env["PATH"]
        with open(os.path.join(home, "loop.log"), "w+b") as log:
            loop = subprocess.Popen(
                [BASH, "agentware.sh", "260101-pot", "--skip-pre", "--skip-post",
                 "--max-iterations", "1"], cwd=self.engine, env=env,
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            try:
                while not os.path.exists(os.path.join(home, "at-work")):
                    self.assertIsNone(loop.poll(), "the loop has ended before its work")
                    time.sleep(0.1)
                self.switch(self.newer)
                self.assertIn("saved and sent", self.learns("beside-the-loop"))
                self.ana.write("go-on", b"", folder=home)
                code = loop.wait(300)
            finally:
                loop.kill()
                loop.wait()
                log.seek(0)
                said = log.read().decode("utf-8", "replace")
        self.assertEqual(code, 0, said[-4000:])
        self.at_rest()
        self.arrived("beside-the-loop")
        self.assertIn(b"written by the loop", self.there(OPS + "learnings/the-pot.md"))
        self.assertIn(b"did the task", self.there(PLAN + "worklog.md"))
        self.assertIn("\u2705 **1**".encode(), self.there(PLAN + "plan.md"))

    def test_beside_a_program_of_her_own(self):
        """It runs once after a save and then during some, while ben's notes arrive."""
        self.switch(self.newer)
        self.assertIn("saved and sent", self.learns("one"))
        own = self.her_own()
        self.assertEqual(own.wait(120), 0, own.stdout.read())
        own.stdout.close()
        for turn in range(3):
            self.ben_writes("ben-%d" % turn)
            self.ana.write(OPS + "work/p/typed-%d.md" % turn, b"by an editor\n")
            own = self.her_own()
            self.learns("beside-%d" % turn)
            said = own.communicate(timeout=120)[0]
            self.assertEqual(own.returncode, 0, said)
        self.at_rest()
        notes = ["%s-%d" % (name, turn) for name in ("ben", "beside") for turn in range(3)]
        self.arrived("one", *notes)
        self.once("one", *notes)
        for turn in range(3):
            self.assertEqual(self.there(OPS + "work/p/typed-%d.md" % turn), b"by an editor\n")

    def test_a_key_and_a_private_word(self):
        """Both stay here and are named. ben's note with that word arrives all the same."""
        self.switch(self.newer)
        key = FORMS["an npm token"][0]
        said = self.learns("token", "text of token " + key)
        self.assertIn("looks like a key", said)
        self.assertNotIn(key, said)
        hook = os.path.join(self.ana.clone, ".git", "hooks", "pre-commit")
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        self.ana.write(".git/hooks/pre-commit", NO_WORD.encode())
        os.chmod(hook, 0o755)
        said = self.learns("private", "text of private: " + WORD)
        self.assertIn("a private word", said)
        self.assertIn(OPS + "learnings/private.md", said)
        self.ben_writes("his", "text of his: " + WORD)
        self.assertIn("saved and sent", self.learns("clean"))
        self.arrived("clean", "his")
        self.assertIn(WORD.encode(), self.ana.read(OPS + "learnings/his.md"))
        for topic in ("token", "private"):
            self.assertIsNone(self.there("%slearnings/%s.md" % (OPS, topic)))
            self.assertIsNotNone(self.ana.read("%slearnings/%s.md" % (OPS, topic)))
        self.assertNotIn(key, self.ana.run("git", "log", "-p", "--all", cwd=self.hub))

    def rebase_left_open(self):
        """ben has changed the same line, and the older engine stops in its rebase."""
        self.says("kb-git", "pull", who=self.ben)
        self.ben.write(SHARED_LIST, LIST.replace(b"3\n", b"3 ben\n"))
        self.assertIn("kb-git push: pushed", self.old_save(self.ben))
        self.ana.write(SHARED_LIST, LIST.replace(b"3\n", b"3 ana\n"))
        self.says("kb-git", "commit", "--tag", "notes")
        self.says("kb-git", "push", "--on-prose-conflict", "pause", code=3)  # as its loop
        self.assertTrue(self.is_open())
        self.switch(self.newer)

    def is_open(self):
        return os.path.exists(os.path.join(self.ana.clone, ".git", "rebase-merge"))

    def rebase_ends(self, word, line):
        """It is named and not touched. However it is ended, no text is gone."""
        self.rebase_left_open()
        self.ana.write(OPS + "work/p/open.md", b"written meanwhile\n")
        said = self.learns("meanwhile")
        self.assertIn("rebase", said)
        self.assertNotIn("saved and sent", said)
        self.assertTrue(self.is_open())
        if word == "--continue":
            self.ana.write(SHARED_LIST, LIST.replace(b"3\n", line + b"\n"))
            self.ana.git("add", SHARED_LIST)
        self.ana.git("rebase", word)
        self.assertFalse(self.is_open())
        said = self.learns("afterwards")
        self.arrived("afterwards")
        there, aside = self.all_there(), self.aside()
        for text in (b"text of meanwhile", b"written meanwhile", b"3 ben", line):
            self.assertTrue(text in there or text in aside, (text, said))
        if line not in there:
            self.assertIn("aside", said)
        self.at_rest()

    def test_her_rebase_is_given_up(self):
        """As the older engine advises."""
        self.rebase_ends("--abort", b"3 ana")

    def test_her_rebase_goes_on(self):
        self.rebase_ends("--continue", b"3 ben, ana")

    def all_there(self):
        return subprocess.run(["git", "log", "-p", "-m", "--format=", "main"], cwd=self.hub,
                              stdout=subprocess.PIPE, check=True).stdout

    def aside(self):
        """All texts that lie outside of git for her."""
        out = b""
        for at, _folders, files in os.walk(os.path.join(self.ana.home, ".memfor")):
            for name in files:
                with open(os.path.join(at, name), "rb") as f:
                    out += f.read()
        return out

    def test_the_way_back(self):
        """One note is not sent yet and one text lies aside: the older engine goes on, it
        sends the note, and the text stays where it was."""
        self.switch(self.newer)
        self.ben_writes("his")
        self.ben.write(SHARED_LIST, LIST.replace(b"3\n", b"3 ben\n"))
        self.old_save(self.ben)
        self.ana.write(SHARED_LIST, LIST.replace(b"3\n", b"3 ana\n"))
        said = self.learns("lost-one")
        self.assertIn("somebody changed the same line", said)
        self.assertIn(b"3 ana", self.aside())
        os.rename(self.hub, self.hub + ".off")
        self.assertIn("Not sent yet", self.learns("unsent"))
        os.rename(self.hub + ".off", self.hub)
        self.switch(OLDER)
        self.learns("back")
        self.assertIn("kb-git push: pushed", self.old_save())
        self.arrived("before", "his", "lost-one", "unsent", "back")
        self.assertIn(b"3 ana", self.aside())
        self.assertEqual(self.ana.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
