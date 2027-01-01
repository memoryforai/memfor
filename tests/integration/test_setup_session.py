"""`memfor setup` and the lock of a session on one computer: each of them asks which memory
is meant, and what the one writes the other refuses by.

A setup belongs to no session. It has to work where the settings name nothing or something
that is gone, and it may not be typed in a chat, not even in one that has lost its record.
"""

from tests._paths import REPO_ROOT
from tests.unit.core._session_support import Session
from tests.unit.features._setup_support import SetupTestCase

import json
import os
import shutil
import subprocess
import sys
import time
import unittest

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.startrecord as startrecord
from agentware_lib.core.gitio import git_bash

CHAT = "0a1b2c3d-1111-4222-8333-444455556666"
SCRIPTS = os.path.join(REPO_ROOT, "scripts")


class SessionTestCase(SetupTestCase):

    def entered(self, **about):
        """A memory of before, and what memfor needs beside it."""
        root = self.memory(**about)
        self.done("repo", "work", root)
        self.done("--yes")
        return root

    def start(self, team):
        """The record of a chat of `team`, whose harness is a stand-in."""
        harness = Session(self)
        choice = whichteam.decide(whichteam.READ, whichteam.Typed(team=team))._replace(
            harness="claude", program="/usr/bin/claude", why="typed")
        return harness, startrecord.write(whichteam.for_record(
            choice, KIND="chat", ROLE="work", PROJECT=""), pid=harness.pid)

    def inside(self, harness, record, *words, code=0, give=b"", **env):
        """Type `words` in the chat -> (output, errors). `env`: None takes one away."""
        first = [sys.executable, os.path.join(SCRIPTS, words[0])]
        if words[0].endswith(".sh"):
            first = [git_bash() if os.name == "nt" else "bash", first[1].replace(os.sep, "/")]
        env = dict(startrecord.handover(record), **env)
        said = json.loads(harness.run(
            "import json, os, subprocess, sys\n"
            "for name, value in %r.items():\n"
            "    os.environ.pop(name, None) if value is None else os.environ.update({name: value})\n"
            "done = subprocess.run(%r, input=%r,\n"
            "                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)\n"
            "print(json.dumps([done.returncode, done.stdout.decode('utf-8', 'replace'),\n"
            "                  done.stderr.decode('utf-8', 'replace')]))"
            % (env, first + list(words[1:]), give)))
        self.assertEqual(said[0], code, said)
        return said[1:]


class InAChatTest(SessionTestCase):

    def setUp(self):
        super().setUp()
        self.root = self.entered(teams=("ops", "ui"))
        self.more = self.memory("client", ("web",), ())
        self.harness, self.record = self.start("ops")

    def test_no_setup_from_inside(self):
        """Neither with its record nor without: by the parents, or by the chat number."""
        ways = [({}, "this is a chat"),
                ({startrecord.VARIABLE: None}, "lost its start record"),
                ({startrecord.VARIABLE: "/x"}, "lost its start record")]
        lines = [("setup", "repo", "client", self.more), ("setup", "default", "--team", "ui"),
                 ("setup", "--yes"), ("setup", "harness", "claude")]
        before = self.everything()
        for env, text in ways:
            for line in lines:
                with self.subTest(env=env, line=line):
                    _, said = self.inside(self.harness, self.record, "memfor", *line, code=125,
                                          **env)
                    self.assertIn(text, said)
                    self.assertIn("Nothing was changed.", said)
        startrecord.note_chat(CHAT, self.record)
        self.harness.end()
        os.environ["CLAUDE_CODE_SESSION_ID"] = CHAT
        _, said = self.setup("--yes")
        self.assertIn("lost its start record", said)
        self.assertEqual([p for p in self.changed(before) if "chats" not in p], [])

    def test_a_new_team_from_inside(self):
        """`agentware team create` fills the new memory and not the one of the session."""
        ops = os.path.join(self.root, "teams", "ops")
        before = {p: d for p, d in self.everything().items() if p.startswith(ops + os.sep)}
        self.inside(self.harness, self.record, "agentware", "team", "create", "--name", "late")
        late = os.path.join(self.root, "teams", "late")
        for name in (".schema", ".team-id", ".initialized", "index.json"):
            self.assertTrue(os.path.exists(os.path.join(late, name)), name)
        now = {p: d for p, d in self.everything().items() if p.startswith(ops + os.sep)}
        self.assertEqual({p for p in set(before) | set(now) if before.get(p) != now.get(p)
                          and os.path.basename(p) != ".index.lock"}, set())
        self.assertFalse(os.path.exists(os.path.join(self.home, ".agentware", "config.env")),
                         "where the commands of a plain terminal go is no matter of a chat")
        _, said = self.inside(self.harness, self.record, "agentware", "whereami", "--dir", late,
                              code=125)
        self.assertIn("belongs to another team", said)

    def test_a_new_team_beside_a_variable(self):
        """MEMFOR_TEAM of the shell means another team than the one that is made."""
        os.environ.update(MEMFOR_TEAM="ui", AGENTWARE_ORG_ROOT=self.root)
        done = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "agentware"), "--repo", "work", "team",
             "create", "--name", "late", "--handle", "ana", "--no-set-default"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.root, "teams", "late", ".schema")))


class InAnOlderChatTest(SessionTestCase):
    """A chat that memfor did not open. An agent types there what a person would type: what it
    names is meant for the whole computer, and the trial is a chat of its own."""

    def setUp(self):
        super().setUp()
        os.environ.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=CHAT)

    def before(self, *teams):
        root = self.memory(teams=teams, server=False)
        self.write(self.old_config, "AGENTWARE_ORG_ROOT=%s\nAGENTWARE_TEAM=%s\n" % (
            root, teams[-1]))
        return root

    def test_the_whole_setup(self):
        for teams in (("ops",), ("ops", "ui")):
            with self.subTest(teams=teams):
                self.before(*teams)
                said = self.done("--yes")
                self.assertNotIn("locked", said)
                self.assertEqual(self.data()["harnesses"]["claude"]["checked"], "2.1.358")
                shutil.rmtree(os.path.join(self.home, "work"))
                shutil.rmtree(mysettings.home())

    def test_another_default(self):
        self.before("ops", "ui")
        self.done("--yes")
        self.assertIn("ops", self.done("default", "--team", "ops"))

    def test_one_memory_that_is_away_does_not_stop_the_trial(self):
        root = self.before("ops")
        self.done("--yes")
        self.done("repo", "client", self.memory("client", ("web",), (), server=False))
        os.rename(root, root + "-away")
        self.assertNotIn("is not at", self.done("harness", "claude"))
        os.rename(os.path.join(self.home, "client"), os.path.join(self.home, "client-away"))
        self.assertIn("is not at", self.refused("harness", "claude"))


class AfterASessionTest(SessionTestCase):

    def test_in_a_terminal_of_an_ended_chat(self):
        """Its variable is still set. A setup belongs to no session, so it goes on, also
        from the moment on in which a second memory stands in the settings."""
        self.entered(others=())
        harness, record = self.start("ops")
        harness.end()
        os.environ.update(startrecord.handover(record), CLAUDE_CODE_SESSION_ID=CHAT)
        startrecord.note_chat(CHAT, record)
        said = self.done("repo", "client", self.memory("client", ("web",), ()))
        self.assertIn("client", said)
        self.assertEqual(sorted(self.data()["repositories"]), ["client", "work"])
        self.done("default", "--team", "web")
        self.assertEqual(os.environ[startrecord.VARIABLE], record.path)

    def test_after_a_setup_that_was_killed_in_its_test_chat(self):
        """The record and the chat file of that chat stay, and nobody is in it any more."""
        self.entered()
        self.says(waits=True)
        killed = subprocess.Popen(
            [sys.executable, os.path.join(SCRIPTS, "memfor"), "setup", "harness", "claude"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            until = time.monotonic() + 60
            while not (os.path.isdir(startrecord.chats()) and os.listdir(startrecord.chats())):
                self.assertLess(time.monotonic(), until, "no chat was tried")
                self.assertIsNone(killed.poll(), "it ended by itself")
                time.sleep(0.05)
        finally:
            killed.kill()
            killed.wait()
            os.unlink(os.path.join(self.bin, "stand-in.json"))
        self.assertEqual(len(os.listdir(startrecord.chats())), 1)
        self.done("harness", "claude")
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ops")

    def test_the_test_chat_beside_variables_of_the_shell(self):
        """It is a chat of its own, whatever the shell says about teams."""
        root = self.entered(teams=("ops", "ui"))
        os.environ.update(MEMFOR_TEAM="nobody", AGENTWARE_ORG_ROOT=root, AGENTWARE_TEAM="ui",
                          AGENTWARE_KNOWLEDGE_DIR=self.home)
        self.assertNotIn("tried", self.done("harness", "claude"))
        for folder in (startrecord.starts(), startrecord.chats()):
            self.assertEqual(os.listdir(folder), [])

    def test_the_settings_name_a_folder_that_is_gone(self):
        root = self.entered()
        os.rename(root, root + "-2")
        self.done("repo", "work", root + "-2")
        self.assertEqual(self.data()["repositories"]["work"]["folder"], root + "-2")


class LogsTest(SessionTestCase):

    def test_logs_of_before_are_found_and_new_ones_are_private(self):
        """The setup gives the id by which the logs of a chat get a place of their own."""
        ops = os.path.join(self.home, "work", "teams", "ops")
        old = self.write(os.path.join(ops, "logs", "metrics.jsonl"), '{"event": "before"}\n')
        root = self.entered()
        self.assertEqual(kblayout.logs_dirs(ops), [os.path.dirname(old)])
        harness, record = self.start("ops")
        self.inside(harness, record, "hooks/log-prompt.sh", give=json.dumps(
            {"session_id": CHAT, "prompt": "a marker prompt", "cwd": self.home}).encode())
        private = os.path.join(mysettings.home(), "private", record["TEAM_ID"], "logs")
        self.assertEqual(kblayout.logs_dirs(ops), [os.path.dirname(old), private])
        self.assertEqual(self.read(old), b'{"event": "before"}\n')
        self.assertIn(b"a marker prompt", self.read(private + "/prompts.log"))
        self.assertEqual(self.git(root, "status", "--porcelain"), "")


class SettingsTest(SessionTestCase):

    def test_the_words_of_before_change_nothing_from_inside(self):
        """`memfor setup` is refused there, and so is what set the memory before it."""
        self.entered()
        harness, record = self.start("ops")
        before = self.everything()
        for word in ("--set-knowledge-dir", "--set-org-root", "--set-team"):
            _, said = self.inside(harness, record, "agentware", "config", word, self.home,
                                  code=125)
            self.assertIn("Nothing was", said)
        self.assertEqual(self.changed(before), [])


if __name__ == "__main__":
    unittest.main()
