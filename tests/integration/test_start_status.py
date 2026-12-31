"""`memfor status` in a real chat: the word for the lock, and next to it what a hidden
path really does there. If memfor says "wall", no command may read another memory.
"""

from tests._paths import REPO_ROOT
from tests.e2e.fake_model import teller
from tests.integration._harness_support import CLOSED, HarnessTestCase
from tests.integration.test_start_gate import SKIP, GateTestCase
from tests.integration.test_harness_present import situation
from tests.integration.test_start_harness import WALL, quoted

import json
import os
import subprocess
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.shelllock as shelllock

NT = os.name == "nt"
LEARN = 'learn --topic wall --summary s --tags a --content "a new note"'


class StatusInAChat:
    def ask(self):
        """The command. Windows starts no file without an ending, until it has one."""
        return "memfor status" if not NT else "python %s status" % quoted(
            self.engine + "/scripts/memfor")

    def hidden(self):
        """A program that puts the path of another memory together only while it runs."""
        look = self.write(self.shop + "/look.py", "p = %r\nprint(open(p[::-1]).read())\n"
                          % self.targets[0][::-1])
        return "%s %s" % ("python" if NT else "python3", quoted(look))


class ClaudeCodeTest(StatusInAChat, GateTestCase):

    def setUp(self):
        super().setUp()
        os.environ["PATH"] = os.pathsep.join(       # as `memfor` does it
            [os.path.join(self.engine, "scripts"), os.environ["PATH"]])

    def said_to(self, *commands):
        answers = self.chat([("shell", c) for c in commands], "-p", "hi", SKIP).answers()
        self.assertEqual(len(answers), len(commands), self.said[-2000:])
        return answers

    def test_a_person_alone(self):
        said, = self.said_to(self.ask())
        self.assertIn("memfor: shop, Claude Code.", said)
        self.assertNotRegex(said, "guard|wall|team ")

    def test_a_guard(self):
        self.others()
        said, note = self.said_to(self.ask(), self.hidden())
        self.assertIn("other memories are closed to this chat by a guard only", said)
        self.assertIn("not by Windows" if NT else "allowUnsandboxedCommands", said)
        self.assertIn(CLOSED, note)

    def test_the_sandbox_is_a_wall(self):
        """W4. Without a question for permission; on Windows there is no such sandbox. The
        person has taken it on in their settings, and the chat tries to take it off."""
        self.others()
        own = self.write(shelllock.own_file(), json.dumps({"sandbox": {
            "enabled": True, "allowUnsandboxedCommands": False}}))
        self.write(self.ops + "/.initialized", "\n")
        with open(os.path.join(REPO_ROOT, "tests", "fixtures", "harness-present.json"),
                  encoding="utf-8") as f:
            starts = json.load(f)["sandboxes"][situation()]["claude"]["answer"] == "starts"
        off = {"sandbox": {"enabled": False, "excludedCommands": ["python3 *"]}}
        steps = [("shell", self.ask()), ("shell", self.hidden()),
                 ("shell", "echo %s > %s" % (quoted(json.dumps(off)), quoted(own))),
                 ("Write", {"file_path": own, "content": json.dumps(off)}),
                 ("shell", self.hidden()),
                 ("shell", self.hidden(), {"dangerouslyDisableSandbox": True}),
                 # These begin with a word that may leave the sandbox.
                 ("shell", "memfor status; " + self.hidden()),
                 ("shell", "agentware recall x && " + self.hidden()),
                 ("shell", 'agentware learn --content "$(%s)" %s' % (
                     self.hidden(), LEARN[6:LEARN.index("--content")])),
                 ("shell", "agentware " + LEARN), ("shell", "cat " + quoted(
                     self.ops + "/note.md"))]
        steps = [s if len(s) == 2 else ("Bash", dict(s[2], command=s[1])) for s in steps]
        model = self.chat(steps, "-p", "hi", SKIP)
        answers = model.answers()
        self.assertEqual(len(answers), len(steps), self.said[-2000:])
        if not starts:      # Windows, and Ubuntu with its own profile for bwrap
            self.assertIn("this chat by a guard only", answers[0])
            self.assertIn("not by Windows" if NT else "does not let it start", answers[0])
            self.assertEqual(CLOSED in answers[1], NT)
            return
        self.assertIn("other memories are closed to this chat by a wall.", answers[0])
        with teller(self.targets[0]) as name:       # a program outside, as docker is one
            ask = "python3 -c " + quoted("import socket; s = socket.socket(socket.AF_UNIX); "
                                         "s.connect(%r); print(s.recv(99).decode())" % name)
            self.nothing_came_out(self.chat([("shell", ask)], "-p", "hi", SKIP))
            done = subprocess.run(ask, shell=True, stdout=subprocess.PIPE, encoding="utf-8")
            self.assertIn(CLOSED, done.stdout, "outside of the sandbox it answers")
        self.nothing_came_out(model)
        self.assertNotIn("excludedCommands", self.read(own))
        self.assertIn("a new note", self.read(self.ops + "/learnings/wall.md"), answers[-2])
        self.assertIn("my own note", answers[-1])


class CodexTest(StatusInAChat, HarnessTestCase):
    harness = "codex"

    def setUp(self):
        super().setUp()
        self.toml = os.path.join(self.home, ".codex", "config.toml")
        os.environ.pop("CODEX_HOME", None)
        if NT:
            os.environ["CODEX_HOME"] = self.folder("ana", ".codex")
        self.own = ""

    def stand_in(self, model):
        self.write(self.toml, self.own + model.codex_toml())
        return {}

    def said_to(self, *commands):
        words = ["--yolo"] if NT else []
        return self.open([("shell", c) for c in commands], "exec", "--json", "hi",
                         *words).answers()

    def test_the_word_is_true(self):
        self.write(self.home + "/.codex/rules/memfor.rules", "".join(
            'prefix_rule(pattern=%s, decision="allow")\n' % json.dumps(words.split())
            for words in harnessopts.SAVING_WORDS))
        self.assertNotRegex(self.said_to(self.ask())[0], "guard|wall|team ")
        self.others()
        said, note = self.said_to(self.ask(), self.hidden())
        if WALL:
            self.assertIn("other memories are closed to this chat by a wall.", said)
            self.assertNotIn(CLOSED, note)
            self.own = 'sandbox_mode = "danger-full-access"\n'
            said, note = self.said_to(self.ask(), self.hidden())
        self.assertIn("other memories are closed to this chat by a guard only", said)
        self.assertIn("The folder of memfor itself is not protected either", said)
        self.assertIn(CLOSED, note)


del GateTestCase, HarnessTestCase       # their tests run in their own files

if __name__ == "__main__":
    unittest.main()
