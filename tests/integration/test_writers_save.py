"""Each command that writes a note saves and sends it, and each word of `kb-git` answers.

The program itself runs, as a person or an agent types it: two computers, one server,
and no `kb-git` word where none is typed. The git lines that an answer prints are typed
in `tests/integration/test_printed_lines.py`.
"""

import os
import shutil
import subprocess
import sys
import unittest

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import (
    BASH, Computer, LIST, LedTestCase, SCRIPTS, pty, writable)
from tests.unit.ops._key_forms import FORMS

KEY = FORMS["an AWS key"][0]
OPS = "teams/ops/"
#: The program with a fault in it: this function of this module raises.
FAULTY = """
import importlib, os, sys
sys.path.insert(0, sys.argv[1])
module, name = importlib.import_module(sys.argv[2]), sys.argv[3]
def faulty(*a, **k):
    raise ZeroDivisionError("a fault")
setattr(module, name, faulty)
import agentware_lib.cli as cli
sys.exit(cli.main(sys.argv[4:]))
"""


def commands(text):
    """[(the words that a person types, the note that is written)], with this text."""
    return [
        (("learn", "--topic", "kettle", "--summary", "how it works", "--tags", "kettle",
          "--content", text), "learnings/kettle.md"),
        (("decide", "--topic", "tea", "--summary", "we drink tea", "--options", "a, b",
          "--choice", "a", "--rationale", text, "--reversible", "yes"),
         "decisions/tea.md"),
        (("relate", "decide-tea", "--relates-to", "learn-kettle"), "decisions/tea.md"),
        (("prefer", "capture", "--global", "--key", "pot",
          "always remember: " + text), "learnings/pref-global-pot.md"),
        (("index", "add", "--id", "ref-pot", "--title", "The pot", "--category",
          "references", "--path", "references/pot.md", "--tags", "pot", "--summary",
          "the pot"), "references/pot.md"),
        (("plan", "new", "260101-pot", "--title", text), "work/260101-pot/plan.md"),
    ]


class WritersTestCase(LedTestCase):

    def heads(self):
        """Where the server's branch stands."""
        return subprocess.run(["git", "rev-parse", "main"], cwd=self.hub, check=True,
                              stdout=subprocess.PIPE).stdout.decode().strip()

    def history(self):
        """All that ever arrived there."""
        return subprocess.run(["git", "log", "-p", "--all"], cwd=self.hub, check=True,
                              stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")

    def his(self, name, text=b"his\n"):
        """ben sends this file by hand."""
        self.ben.git("pull", "-q", "--ff-only")
        self.ben.write(name, text)
        self.ben.git("add", "-A")
        self.ben.git("commit", "-q", "-m", "his")
        self.ben.git("push", "-q")

    def unsent(self, topic="mine", who=None):
        """A note that is in git here and not on the server."""
        who = who or self.ana
        self.assertEqual(who.learn(topic, AGENTWARE_KB_PUSH="0"), (
            0, "memfor: saved: %slearnings/%s.md.\n" % (OPS, topic)))
        return "%slearnings/%s.md" % (OPS, topic)


class EachCommandTest(WritersTestCase):

    def each(self, text, who=None, **env):
        """Type them one after the other -> [(the note, exit code, what is said)]."""
        who = who or self.ana
        for words, note in commands(text):
            if words[0] == "index":
                who.write(OPS + note, b"# The pot\n\n%s\n" % text.encode())
            code, _out, err = who.command(*words, **env)
            yield OPS + note, code, err

    def test_the_note_is_on_the_server_and_the_second_clone_finds_it(self):
        for note, code, err in self.each("the pot is blue"):
            with self.subTest(note=note):
                self.assertEqual((code, err), (0, "memfor: saved and sent: %s.\n" % note))
                self.assertEqual(self.there(note), self.ana.read(note))
        self.ben.agentware("kb-git", "pull")
        for key in ("learn-kettle", "decide-tea", "ref-pot"):
            self.assertIn(key, self.ben.agentware("query", "--id", key))
        self.assertIn("the pot is blue", self.ben.agentware("prefer", "digest"))
        self.assertIn(b"learn-kettle", self.ben.read(OPS + "decisions/tea.md"))
        self.assertIsNotNone(self.ben.read(OPS + "work/260101-pot/plan.md"))

    def test_a_key_stays_here_and_the_next_note_is_sent(self):
        for note, code, err in self.each("the key is " + KEY):
            with self.subTest(note=note):
                self.assertEqual(code, 0, err)
                self.assertIn("memfor: written: %s" % note, err)
                self.assertIn("looks like a key (an AWS key)", err)
                self.assertNotIn(KEY[4:], err)
                self.assertIn(KEY.encode(), self.ana.read(note))
                self.assertIsNone(self.there(note))
        code, err = self.ana.learn("next")
        self.assertEqual((code, err.count("looks like a key")), (0, 5), err)
        self.assertIsNotNone(self.there(OPS + "learnings/next.md"))
        self.assertNotIn(KEY, self.history())

    def test_saving_is_switched_off(self):
        head, before = self.ana.git("rev-parse", "HEAD"), self.heads()
        for note, code, err in self.each("text", AGENTWARE_KB_AUTOCOMMIT="0"):
            self.assertEqual((code, err), (0, ""), note)
            self.assertIsNotNone(self.ana.read(note))
        self.assertEqual((self.ana.git("rev-parse", "HEAD"), self.heads()), (head, before))

    def test_sending_is_switched_off(self):
        before = self.heads()
        for note, code, err in self.each("text", AGENTWARE_KB_PUSH="0"):
            self.assertEqual((code, err), (0, "memfor: saved: %s.\n" % note))
            self.assertEqual(self.ana.git("status", "--porcelain"), "")
        self.assertEqual(self.heads(), before)

    def test_there_is_no_server(self):
        alone = Computer(self, "alone", None)
        shutil.copytree(os.path.join(self.ana.clone, "teams", "ops"),
                        os.path.join(alone.clone, "teams", "ops"))
        alone.git("init", "-q", "-b", "main")
        self.lead(alone)
        for note, code, err in self.each("text", alone):
            self.assertEqual((code, err), (0, "memfor: saved: %s.\n" % note))
            self.assertEqual(alone.git("status", "--porcelain"), "")

    def test_there_is_no_git(self):
        shutil.rmtree(os.path.join(self.ana.clone, ".git"), onerror=writable)
        for note, code, err in self.each("text"):
            self.assertEqual((code, err), (0, "memfor: saved: %s.\n" % note[len(OPS):]))

    def test_the_server_is_away(self):
        os.rename(self.hub, self.hub + ".off")
        code, err = self.ana.learn("tea")
        self.assertEqual(code, 0)
        self.assertIn("memfor: saved: %slearnings/tea.md. Not sent yet: the server could "
                      "not be read" % OPS, err)
        os.rename(self.hub + ".off", self.hub)
        self.assertEqual(self.ana.learn("pot")[0], 0)
        self.assertIsNotNone(self.there(OPS + "learnings/tea.md"))

    def test_a_memory_inside_a_copy_of_the_engine(self):
        """Nothing is ever saved into the engine's own repository."""
        copy = os.path.join(self.tmp, "engine")
        for part in ("scripts", "templates"):
            shutil.copytree(os.path.join(REPO_ROOT, part), os.path.join(copy, part),
                            ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(os.path.join(REPO_ROOT, "AGENTS.md"), copy)
        self.ana.run("git", "init", "-q", "-b", "main", cwd=copy)
        self.ana.run("git", "add", "-A", cwd=copy)
        self.ana.run("git", "commit", "-q", "-m", "engine", cwd=copy)
        memory = os.path.join(copy, "kb")
        for name in (".initialized", "MAIN.md", "learnings/x.md"):
            self.ana.write(name, b"x\n", folder=memory)
        program = [sys.executable, os.path.join(copy, "scripts", "agentware")]
        env = dict(program=program, AGENTWARE_KNOWLEDGE_DIR=memory)
        code, _out, err = self.ana.command(
            "learn", "--topic", "tea", "--summary", "s", "--tags", "t", "--content", "x",
            **env)
        self.assertEqual((code, err.count("saved and sent")), (0, 0), err)
        self.assertTrue(os.path.exists(os.path.join(memory, "learnings", "tea.md")))
        code, _out, err = self.ana.command("kb-git", "commit", **env)
        self.assertEqual(code, 1)
        self.assertIn("refusing", err)
        self.assertEqual(self.ana.run("git", "rev-list", "--count", "HEAD", cwd=copy), "1\n")


class AsideTest(WritersTestCase):

    def test_same_line_twice_goes_to_shelf(self):
        """S7: the server's line stands, my whole text is kept, and the exit code says
        so. No mark of a clash reaches a note, and each save names the shelf until it
        is cleared.
        """
        self.assertEqual(self.ana.learn("tea")[0], 0)
        note = OPS + "learnings/tea.md"
        self.his(note, self.there(note).replace(b"about tea", b"his words"))
        words = ("learn", "--topic", "tea", "--summary", "my words", "--tags", "tea",
                 "--content", "text", "--force")
        self.ana.agentware("index", "remove", "--id", "learn-tea")
        os.unlink(os.path.join(self.ana.clone, *note.split("/")))
        code, _out, err = self.ana.command(*words)
        self.assertEqual(code, 1, err)
        self.assertIn("memfor: %s: somebody changed the same line. Their line stands."
                      % note, err)
        self.assertNotIn("sent", err)
        self.assertRegex(err.strip().split("\n")[-1],
                         r"^memfor: 1 text lies aside, the newest from teams/ops/learnings"
                         r"/tea\.md:  .*agentware kb-git aside$")
        self.assertIn(b"his words", self.there(note))
        self.assertNotIn(b"my words", self.there(note))
        self.assertEqual(self.ana.read(note), self.there(note))
        self.assertNotRegex(self.there(note), rb"<<<<<<<|>>>>>>>")
        kept = err.split("Your whole text is kept:\n")[1].split("\n")[0].strip()
        with open(os.path.join(kept, *note.split("/")), "rb") as f:
            self.assertIn(b"my words", f.read())
        code, err = self.ana.learn("pot")
        self.assertEqual((code, err.count("1 text lies aside")), (0, 1), err)
        # Only the number clears it for somebody who is no person in a terminal.
        self.assertEqual(self.ana.command("kb-git", "aside", "--done", "all")[0], 125)
        self.assertEqual(self.ana.command(
            "kb-git", "aside", "--done", os.path.basename(kept))[0], 0)
        self.assertNotIn("aside", self.ana.learn("cup")[1])


class SwitchedOffTest(WritersTestCase):
    """Sending is off: the news of the others come, and mine stay here."""

    def check(self, note, *pull):
        self.his(OPS + "learnings/his.md")
        before = self.heads()
        self.assertEqual(pull[0](*pull[1:]), 0)
        self.assertEqual(self.ana.read(OPS + "learnings/his.md"), b"his\n")
        self.assertEqual(self.heads(), before)
        self.assertIsNone(self.there(note))

    def test_after_a_typed_pull(self):
        self.check(self.unsent(), lambda: self.ana.command(
            "kb-git", "pull", AGENTWARE_KB_PUSH="0")[0])
        self.assertEqual(self.ana.command("kb-git", "push")[1], "kb-git push: pushed\n")
        self.assertIsNotNone(self.there(OPS + "learnings/mine.md"))

    def test_after_the_start_of_a_loop(self):
        """The loop's own start, `run_pre_hooks`, with everything else that it does."""
        note = self.unsent()
        self.ana.write(OPS + "work/260101-x/plan.md", b"# Plan: x\n")

        def start():
            script = ('set -u; cd "$1"; log() { :; }; run_org_lint_gate() { :; }; '
                      'run_plan_gates() { :; }; INITIALIZED=true; FEATURE=260101-x; '
                      'DOCS_DIR="$2"; . scripts/loop/hooks.sh; run_pre_hooks')
            done = subprocess.run(
                [BASH, "-c", script, "start", REPO_ROOT.replace(os.sep, "/"),
                 os.path.join(self.ana.clone, "teams", "ops", "work", "260101-x")],
                env=dict(self.ana.env, AGENTWARE_KB_PUSH="0"), cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, timeout=300)
            self.assertIn(b"kb-git pull: 1 file came", done.stdout)
            return done.returncode

        self.check(note, start)


class WordsTest(WritersTestCase):

    def words(self, *words, who=None):
        return (who or self.ana).command("kb-git", *words)

    def test_kb_git_words_answer(self):
        """S12: every word and option of an older loop, with its exit code."""
        self.assertEqual(self.words("commit")[:2], (
            0, "kb-git commit: nothing to commit — work tree clean.\n"))
        before = self.heads()
        self.ana.write(OPS + "learnings/a.md", b"a\n")
        code, out, _err = self.words("commit", "--tag", "x", "--type", "feat", "--message",
                                     "a note")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"^kb-git commit: [0-9a-f]{9} — feat\(x\): a note")
        self.assertEqual(self.heads(), before)  # a commit leaves the server as it is
        self.assertEqual(self.words("push", "--on-prose-conflict", "pause",
                                    "--max-retries", "0"), (0, "kb-git push: pushed\n", ""))
        self.assertEqual(self.there(OPS + "learnings/a.md"), b"a\n")
        self.assertEqual(self.words("push", "--on-prose-conflict", "abort"), (
            0, "kb-git push: up to date, the server has all of it\n", ""))
        self.assertEqual(self.words("pull"), (0, "kb-git pull: up to date\n", ""))
        self.assertEqual(self.words("merge-continue"), (
            0, "kb-git merge-continue: nothing to continue\n", ""))
        code, out, err = self.words("status")
        self.assertEqual((code, out), (
            0, "is_work_tree: yes\nhas_upstream: yes\nis_clean:     yes\n"))
        self.assertEqual(err, "memfor: this memory is kept on branch main. It goes to "
                         "origin, branch main there (%s).\n" % self.hub)
        self.assertEqual(self.words("branch"), (0, "", err))
        self.assertEqual(self.words("aside"), (0, "", "memfor: nothing lies aside.\n"))
        self.assertEqual(self.words("aside", "--done", "7")[0], 125)

    def test_the_loops_own_script_runs_unchanged(self):
        """`scripts/loop/kbsync.sh`, `kb_sync_push`: its return code decides whether the
        loop is called failed.
        """
        self.ana.write(OPS + "work/p/a.md", b"a\n")
        self.words("commit")
        self.his(OPS + "work/p/his.md")
        script = 'cd "$1"; log() { :; }; . scripts/loop/kbsync.sh; kb_sync_push'
        done = subprocess.run([BASH, "-c", script, "loop", REPO_ROOT.replace(os.sep, "/")],
                              env=self.ana.env, cwd=REPO_ROOT, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        self.assertEqual((done.returncode, done.stdout), (0, b""))
        self.assertEqual(self.there(OPS + "work/p/a.md"), b"a\n")

    def test_only_the_fleet_is_committed(self):
        self.ana.write(OPS + "work/p/plan.md", b"open\n")
        self.assertEqual(self.ana.command("fleet-emit", "--outcome", "complete",
                                          "--feature", "260101-x")[0], 0)
        self.assertNotEqual(self.ana.git("status", "--porcelain"), "")
        self.assertEqual(self.words("commit", "--only", "fleet")[0], 0)
        self.assertEqual(self.ana.git("status", "--porcelain", "-uall"),
                         "?? teams/ops/work/p/plan.md")

    def test_a_command_that_only_reads_makes_no_commit(self):
        self.assertEqual(self.ana.command("prefer", "capture", "--global", "tea")[0], 0)
        self.ana.write(OPS + "work/p/list.md", b"open\n")
        head = self.ana.git("rev-parse", "HEAD")
        for words in (("prefer", "digest"), ("prefer", "list"), ("query", "--tag", "x"),
                      ("recall", "tea")):
            _code, _out, err = self.ana.command(*words)
            self.assertNotIn("memfor: ", err, words)
        self.assertEqual(self.ana.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.ana.git("status", "--porcelain"),
                         "M teams/ops/work/p/list.md")

    def test_unsaved_work_is_never_mixed_in(self):
        """S13: README.md is open here and changed there. It belongs to no team, so no
        save takes it along: my note is sent, only the news wait, and nobody's exit
        code is an error.
        """
        self.ana.write("README.md", b"one\n")
        self.ana.git("add", "README.md")
        self.ana.git("commit", "-q", "-m", "readme")
        self.ana.git("push", "-q")
        self.his("README.md", b"his\n")
        self.ana.write("README.md", b"open\n")
        code, err = self.ana.learn("tea")
        self.assertEqual(code, 0, err)
        self.assertIn("memfor: saved and sent: teams/ops/learnings/tea.md.", err)
        self.assertIn("news of the others wait: README.md has unsaved text here and was "
                      "changed on the server.", err)
        self.assertIn("Commit it, or move", err.replace("commit it", "Commit it"))
        self.assertIsNotNone(self.there(OPS + "learnings/tea.md"))
        code, out, err = self.words("pull")
        self.assertEqual((code, out), (0, "kb-git pull: the news wait, see the line above "
                                       "(not blocking work).\n"))
        self.assertIn("README.md has unsaved text here", err)
        code, _out, err = self.words("push")
        self.assertEqual(code, 0)
        self.assertIn("README.md has unsaved text here", self.words("status")[2])
        self.assertEqual(self.ana.read("README.md"), b"open\n")
        self.assertEqual(self.there("README.md"), b"his\n")
        self.ana.git("commit", "-q", "-m", "mine", "--", "README.md")
        self.assertIn("lies aside", self.words("push")[2])

    def test_what_is_missing_comes_back(self):
        self.assertEqual(self.ana.learn("tea")[0], 0)
        for word in ("pull", "push"):
            with self.subTest(word=word):
                shutil.rmtree(os.path.join(self.ana.clone, "teams", "ops"))
                shutil.rmtree(os.path.join(self.ana.clone, "teams", "ui"))
                self.ana.write("teams/ui/work/p/list.md", b"mine\n")
                code, _out, err = self.words(word)
                self.assertEqual(code, 0, err)
                for team in ("ops", "ui"):
                    self.assertRegex(err, r"teams/%s had lost its \.team-id: \d+ missing "
                                     r"files are back" % team)
                self.assertIsNotNone(self.ana.read(OPS + "learnings/tea.md"))
                self.assertEqual(self.ana.read("teams/ui/work/p/list.md"), b"mine\n")
                self.ana.write("teams/ui/work/p/list.md", LIST)


class AsOneTest(WritersTestCase):
    """`push --as-one`: only the last texts go out."""

    def as_one(self):
        return self.ana.command("kb-git", "push", "--as-one")

    def test_only_the_last_state_goes_out(self):
        for online in (True, False):
            with self.subTest(online=online):
                topic = "safe-%d" % online
                note = self.unsent(topic)
                self.unsent("other-%d" % online)
                self.ana.write(note, b"password hunter2\n")
                self.assertEqual(self.ana.command("kb-git", "commit")[0], 0)
                self.ana.write(note, b"in the safe\n")
                if not online:
                    os.rename(self.hub, self.hub + ".off")
                    code, out, err = self.as_one()
                    self.assertEqual(code, 0)
                    self.assertIn("could not be read", out + err)
                    os.rename(self.hub + ".off", self.hub)
                code, _out, err = self.as_one() if online else self.ana.command(
                    "kb-git", "push")
                self.assertEqual(code, 0, err)
                self.assertEqual(self.there(note), b"in the safe\n")
                self.assertIsNotNone(self.there(OPS + "learnings/other-%d.md" % online))
                self.assertNotIn("hunter2", self.history())

    def test_as_one_sends_no_text_that_is_older_than_the_folder(self):
        """The new text lies open in another team, so git still holds the word."""
        self.lead(self.ana, "ui")
        note = "teams/ui/learnings/u.md"
        self.ana.write(note, b"hunter2\n")
        self.assertEqual(self.ana.command("kb-git", "commit")[0], 0)
        self.ana.write(note, b"safe\n")
        self.lead(self.ana, "ops")
        before = self.heads()
        code, _out, err = self.as_one()
        self.assertEqual((code, self.heads()), (0, before))
        self.assertIn("not sent: %s has text here that is not in git yet" % note, err)
        self.lead(self.ana, "ui")
        self.assertEqual(self.ana.command("kb-git", "commit")[0], 0)
        self.assertEqual(self.as_one()[1], "kb-git push: pushed\n")
        self.assertEqual(self.there(note), b"safe\n")
        self.assertNotIn("hunter2", self.history())

    def test_as_one_keeps_the_common_beginning(self):
        """git here knows nothing of the server's branch any more: it is asked first."""
        self.his(OPS + "learnings/his.md")
        self.ana.git("update-ref", "-d", "refs/remotes/origin/main")
        note = self.unsent()
        self.assertEqual(self.as_one()[0], 0)
        self.assertIsNotNone(self.there(note))
        self.assertEqual(self.there(OPS + "learnings/his.md"), b"his\n")
        self.assertEqual(self.history().count("the memory"), 1)


class PersonTest(WritersTestCase):
    """What only a person in a terminal may say. Windows has no such terminal in its
    Python, so there only the refusal is tried."""

    def further(self):
        self.ana.git("branch", "--track", "topic", "origin/main")

    def kept_on(self):
        return self.ana.command("kb-git", "branch")[2].split("kept on branch ")[1][:5]

    def test_the_branch(self):
        code, out, err = self.ana.command("kb-git", "branch", "topic")
        self.assertEqual((code, out), (125, ""))
        self.assertIn("only a person says this. Type it in a terminal of your own:", err)
        self.assertTrue(err.endswith("agentware kb-git branch topic\n"), err)
        if pty:
            for mark in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
                code, said = self.ana.in_a_terminal("kb-git", "branch", "topic",
                                                    **{mark: "1"})
                self.assertEqual(code, 125, said)
        self.assertEqual(self.kept_on(), "main.")
        if pty:
            code, said = self.ana.in_a_terminal("kb-git", "branch", "topic")
            self.assertEqual(code, 0, said)
            self.assertEqual(self.kept_on(), "topic")
            code, said = self.ana.in_a_terminal("kb-git", "branch", "nobody")
            self.assertEqual(code, 125, said)
            self.assertIn("there is no branch nobody here", said)

    def test_what_lies_nowhere_else(self):
        note = OPS + "work/p/list.md"
        self.his(note, LIST.replace(b"5\n", b"his\n"))
        self.ana.write(note, LIST.replace(b"5\n", b"mine\n"))
        self.assertIn("1 text lies aside", self.ana.learn("pot")[1])
        code, _out, err = self.ana.command("kb-git", "aside", "--done", "all")
        self.assertEqual(code, 125)
        self.assertIn("0 cleared. 1 text lies nowhere else and stays.", err)
        if pty:
            for answer, code, word in ((b"no\n", 125, "stays"), (b"yes\n", 0, "1 cleared")):
                got, said = self.ana.in_a_terminal("kb-git", "aside", "--done", "all",
                                                   answer=answer)
                self.assertEqual(got, code, said)
                self.assertIn("Type yes:", said)
                self.assertIn(word, said)
            self.assertIn("nothing lies aside", self.ana.command("kb-git", "aside")[2])


class OwnFaultTest(WritersTestCase):
    """A program error of memfor: what is said of the note is true, the trace is in the
    log, and the command has done its work."""

    #: Where the fault is, what is true then, and what then stands on the server.
    ROWS = (
        ("agentware_lib.ops.shelfcopy", "look", "saved and sent", True),
        ("agentware_lib.ops.savelook", "look", "saved", False),
        ("agentware_lib.ops.savemove", "move", "saved and sent", True),
        ("agentware_lib.ops.saver", "save", "written", False),
        ("agentware_lib.ops.saveanswer", "lines", "saved and sent", True),
    )

    def test_the_word_is_true(self):
        for number, (module, name, word, sent) in enumerate(self.ROWS):
            with self.subTest(fault="%s.%s" % (module, name)):
                self.his(OPS + "learnings/his-%d.md" % number)
                note = "%slearnings/n%d.md" % (OPS, number)
                program = [sys.executable, "-c", FAULTY, SCRIPTS, module, name]
                code, _out, err = self.ana.command(
                    "learn", "--topic", "n%d" % number, "--summary", "s", "--tags", "t",
                    "--content", "x", program=program)
                self.assertEqual(code, 0, err)
                log = os.path.join(self.ana.clone, "teams", "ops", "logs",
                                   "memfor-errors.log")
                self.assertIn("memfor: %s: %s. memfor itself has failed: "
                              "ZeroDivisionError. The place is in " % (word, note), err)
                self.assertNotIn("Traceback", err)
                with open(log, encoding="utf-8") as f:
                    self.assertIn("a fault", f.read())
                self.assertIsNotNone(self.ana.read(note))
                self.assertEqual(self.there(note) is not None, sent)
                os.unlink(log)
        self.assertEqual(self.ana.learn("after")[0], 0)
        for number in range(len(self.ROWS)):
            self.assertIsNotNone(self.there("%slearnings/n%d.md" % (OPS, number)))

    def test_a_typed_word_does_not_end_either(self):
        self.unsent()
        program = [sys.executable, "-c", FAULTY, SCRIPTS, "agentware_lib.ops.savelook",
                   "look"]
        for word, true in (("push", "what is in git here is not sent yet"),
                           ("pull", "the news of the others may be missing")):
            code, _out, err = self.ana.command("kb-git", word, program=program)
            self.assertEqual(code, 0, err)
            self.assertIn("memfor: %s. memfor itself has failed: ZeroDivisionError." % true,
                          err)


class OldMemoriesTest(WritersTestCase):
    """S26, S30: memories that nobody has set up anew."""

    def test_two_clones_of_a_flat_memory(self):
        self.hub += "-flat"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.hub], check=True)
        both = []
        for name in ("flat-ana", "flat-ben"):
            if both:
                who = Computer(self, name, self.hub)
            else:
                who = Computer(self, name, self.hub)
                for file in ("MAIN.md", ".initialized", "learnings/x.md", "index.json"):
                    who.write(file, b"{}\n" if "json" in file else b"x\n")
                who.write(".gitignore", b"logs/\n")
                who.git("switch", "-q", "-C", "main")
                who.git("add", "-A")
                who.git("commit", "-q", "-m", "flat")
                who.git("push", "-q", "-u", "origin", "main")
            who.agentware("config", "--set-knowledge-dir", who.clone)
            both.append(who)
        os.unlink(os.path.join(both[0].clone, "index.json"))
        for who in both:
            code, err = who.learn("from-" + who.name)
            self.assertEqual(code, 0, err)
            self.assertIn("memfor: saved and sent: learnings/from-%s.md" % who.name, err)
        both[0].agentware("kb-git", "pull")
        for who in both:
            for name in ("flat-ana", "flat-ben"):
                self.assertIsNotNone(who.read("learnings/from-%s.md" % name))
        # The list of an old engine leaves git and stays here.
        self.assertIsNone(self.there("index.json"))
        self.assertIsNotNone(both[1].read("index.json"))

    def test_a_note_for_all_teams_is_written_and_named(self):
        self.his("shared/OWNERS.md", b"| ana | curator |\n")
        self.ana.write("shared/.initialized", b"x\n")
        self.ana.agentware("kb-git", "pull")
        head = self.ana.git("rev-parse", "HEAD")
        code, _out, err = self.ana.command(
            "learn", "--topic", "all", "--summary", "s", "--tags", "t", "--content", "x",
            "--to-shared", AGENTWARE_KNOWLEDGE_DIR=os.path.join(self.ana.clone, "shared"),
            AGENTWARE_USER_HANDLE="ana")
        self.assertEqual(code, 0, err)
        self.assertRegex(err, r"^memfor: written: shared/learnings/all\.md and \d more\. "
                         r"It is for all teams, so it is not sent by itself\.")
        self.assertEqual(self.ana.git("rev-parse", "HEAD"), head)
        line = err.strip().split("\n")[-1].strip()
        self.ana.typed(line.replace("\\", "/") if os.name == "nt" else line)
        self.ana.agentware("kb-git", "push")
        self.assertIsNotNone(self.there("shared/learnings/all.md"))

    def test_written_but_not_in_git(self):
        """S30: an open rebase, another branch. The text says "written", and the next
        save that can takes the note along.
        """
        self.ana.git("switch", "-q", "-c", "topic")
        code, err = self.ana.learn("tea")
        self.assertEqual(code, 0)
        self.assertIn("memfor: written: teams/ops/learnings/tea.md. Not in git yet: branch "
                      "topic is open, and this memory is kept on branch main.", err)
        self.assertIn("branch topic is open", self.ana.command("kb-git", "status")[2])
        self.ana.git("switch", "-q", "main")
        self.ana.git("switch", "-q", "--detach")
        code, err = self.ana.learn("pot")
        self.assertEqual(code, 0)
        self.assertIn("Not in git yet", err)
        self.ana.git("switch", "-q", "main")
        self.assertEqual(self.ana.learn("cup")[0], 0)
        for topic in ("tea", "pot", "cup"):
            self.assertIsNotNone(self.there(OPS + "learnings/%s.md" % topic))


if __name__ == "__main__":
    unittest.main()
