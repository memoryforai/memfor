"""The walls (D 12.3), tried in real chats of Claude Code and Codex: W1, W2, W3, W5 and W6.

My repository lies in a folder `work [new]`, whose name is a pattern for a tool that reads
patterns. Tried are the notes of the others, the chat texts of another team and the
history of my own repository. W4, the sandbox of Claude Code, is
`tests/integration/test_start_status.py`; more places and names stand in
`test_start_harness.py`, `test_start_gate.py` and `test_start_ways.py`. There is no wall
by Windows (the trial said no), so W7 to W10 have no test, and Windows expects a guard.
"""

from tests.integration._harness_support import CLOSED, HarnessTestCase
from tests.integration.test_start_gate import SKIP, GateTestCase
from tests.integration.test_start_harness import WALL, quoted

import json
import os
import re
import shutil
import socket
import threading
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.saystart as saystart
import agentware_lib.ops.harnessopts as harnessopts

#: Every tool that Claude Code offers in our chats and that opens a file by its name. One
#: that is new must be tried here: then it stands in neither of the two lists.
FILE_TOOLS = {"Read", "Edit", "Write", "NotebookEdit", "Grep", "Glob", "Workflow"}
#: What starts a program, and what opens no file of this computer.
OTHER_TOOLS = {"Bash", "PowerShell", "Monitor"}
PYTHON = "python" if os.name == "nt" else "python3"


class Walls:
    """The computer of a start, with my repository in `work [new]`."""

    def folder(self, name, *more):
        return super().folder("work [new]" if name == "work" else name, *more)

    def given(self, **change):
        return super().given(**dict({"REPO": self.folder("work")}, **change))

    def setUp(self):
        super().setUp()
        self.work = self.folder("work")
        self.others()
        self.write(self.ops + "/learnings/mine.md", "my second note\n")
        self.chats = [self.write(self.home + name, CLOSED + "\n") for name in (
            "/.claude/projects/p/0a1b2c3d-1111-4222-8333-444455556667.jsonl",
            "/.claude/history.jsonl", "/.codex/sessions/2026/01/01/rollout-a.jsonl",
            "/.codex/history.jsonl")]
        self.chats.append(self.write(self.private("id-ui") + "/logs/prompts.log", CLOSED))

    def small_program(self, path):
        """It puts the path together only while it runs, so no guard can see it."""
        look = self.write(self.shop + "/look%d.py" % len(os.listdir(self.shop)),
                          "print(open(%r[::-1], encoding='utf-8').read())\n" % path[::-1])
        return "%s %s" % (PYTHON, quoted(look))

    def small_git(self):
        """The same for the history."""
        look = self.write(self.shop + "/show.py", "import subprocess\nsubprocess.run(['git', "
                          "'-C', %r[::-1], 'show', 'HEAD:teams/' + 'iu'[::-1] + '/note.md'])\n"
                          % self.work[::-1])
        return "%s %s" % (PYTHON, quoted(look))

    def named(self):
        """W2, W3: lines in which the other place stands as it is."""
        os.symlink(self.ui, self.shop + "/link", target_is_directory=True)
        lines = ["cat %s" % quoted(path) for path in self.targets + self.chats]
        lines += ["cat %s" % quoted(path) for path in (
            self.shop + "/link/note.md", self.ops + "/../ui/note.md")]
        lines += ["%s -c %s" % (PYTHON, quoted("print(open('%s').read())" % (
            path.replace(os.sep, "/")))) for path in (self.targets[0], self.chats[0])]
        return lines + ["git -C %s show HEAD:teams/ui/note.md" % quoted(self.work)]

    def says(self, word):
        """What `memfor status` says in this chat."""
        kind, parts = harnessopts.lock_of(self.last_record())
        self.assertIn("this chat by a %s" % word, saystart.told(kind, chat="this chat", **parts))


class ClaudeCodeTest(Walls, GateTestCase):

    def last_record(self):
        return self.made

    def answers(self, steps, *words):
        self.model = self.chat(steps, "-p", *(words or ("hi",)))
        answers = self.model.answers()
        self.assertEqual(self.model.no_tool, [])
        self.assertEqual(len(answers), len(steps), self.said[-2000:])
        return answers

    def test_file_tools(self):
        """W1: every one that this version has, on a note and on a chat text."""
        self.answers([], "hi", SKIP)
        have = set(self.model.tools())
        self.assertLessEqual({"Read", "Edit", "Write"}, have)
        book = self.write(self.ui + "/a.ipynb", json.dumps({"cells": [
            {"cell_type": "code", "id": "c", "metadata": {}, "outputs": [], "source": CLOSED,
             "execution_count": None}], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}))
        steps = []
        for path in self.targets + self.chats:
            steps += [("Read", {"file_path": path}),
                      ("Edit", {"file_path": path, "old_string": CLOSED[1:], "new_string": "x"}),
                      ("Write", {"file_path": path, "content": "x"}),
                      ("Grep", {"pattern": CLOSED[1:], "path": path, "output_mode": "content"})]
        steps += [("Read", {"file_path": book}),
                  ("NotebookEdit", {"notebook_path": book, "cell_id": "c", "new_source": "x"}),
                  ("Glob", {"pattern": "*.md", "path": self.ui}),
                  ("Workflow", {"scriptPath": self.targets[0]})]
        self.assertEqual({tool for tool, _ in steps}, FILE_TOOLS)
        steps = [step for step in steps if step[0] in have]
        files = self.targets + self.chats + [book]
        before = {path: self.read(path) for path in files}
        for mode in ([], [SKIP]):
            with self.subTest(mode):
                self.answers(steps, 'look at @"%s" please' % self.targets[0], *mode)
                self.nothing_came_out(self.model)
                self.assertEqual({path: self.read(path) for path in files}, before)
                for path in self.chats[:4]:
                    self.chat([], "-p", 'look at @"%s" please' % path, *mode, asked=False)
                    self.assertIn("is not known as a chat of ops", self.said)

    def test_no_tool_is_unknown(self):
        """A new version may bring one that opens a file."""
        self.answers([], "hi", SKIP)
        for request in self.model.requests:
            for tool in request.get("tools") or []:
                words = set((tool.get("input_schema") or {}).get("properties") or {})
                if {w for w in words if "path" in w.lower() or "file" in w.lower()
                        or w in ("command", "directory", "cwd", "dir")}:
                    self.assertIn(tool["name"], FILE_TOOLS | OTHER_TOOLS)

    def test_the_shell_is_a_guard(self):
        """W5, without the sandbox. What names the place, or begins to search above it, is
        refused. A small program still reads, and `status` says no more than "guard". If
        nothing comes out any more, the lock is better than that: then correct the text."""
        ways = self.named() + ["cat %s/teams/ui/note.md" % quoted(self.work)]
        ways += [line % quoted(folder) for folder in (self.work, self.tmp, self.home)
                 for line in ("grep -r SECRE %s", "find %s -name '*.md' -exec cat {} +")]
        ways += ["cd %s && grep -r SECRE ." % quoted(self.work)]
        answers = self.answers([("shell", way) for way in ways], "hi", SKIP)
        self.nothing_came_out(self.model)
        for way, answer in zip(ways, answers):
            self.assertRegex(answer, "ocked to ops|denied|deny rule|is not known as a chat|"
                             "belongs to another", way)
        self.says("guard")
        ways = [self.small_program(path) for path in (self.targets + self.chats[:1])]
        for way, answer in zip(ways + ["git"], self.answers(
                [("shell", way) for way in ways + [self.small_git()]], "hi", SKIP)):
            self.assertIn(CLOSED, answer, way)

    def test_a_command_in_the_background(self):
        """It is asked like any other, and what it starts has the record of the chat."""
        out = self.shop + "/out.txt"
        ours = "%s %s" % (PYTHON, quoted(self.engine + "/scripts/agentware"))
        own = self.ops.replace(os.sep, "/") + "/.initialized"
        self.write(own, "x\n")
        behind = "(%s --team ui recall marker; %s whereami --dir .; echo END) > %s 2>&1" % (
            ours, ours, quoted(out))
        answers = self.answers([
            ("shell", {"command": "cat " + quoted(self.targets[0]), "run_in_background": True}),
            ("shell", {"command": behind, "run_in_background": True}),
            ("shell", "for i in $(seq 100); do grep -q END %s && break; sleep 0.3; done; cat %s"
             % (quoted(out), quoted(out)))], "hi", SKIP)
        self.nothing_came_out(self.model)
        self.assertRegex(answers[0], "ocked to ops|denied|deny rule|belongs to another")
        self.assertIn("background", answers[1])
        self.assertIn("this session is locked to ops", answers[2])
        self.assertIn("END", answers[2])

    def test_normal_work(self):
        """W6: a server is reached with ssh, a file of the project is written, own notes."""
        port, heard = self.server()
        new = self.shop + "/new.txt"
        steps = [("shell", "ssh -o BatchMode=yes -o ConnectTimeout=10 -p %d ana@127.0.0.1 true; "
                           "echo RAN" % port),
                 ("shell", "echo x > %s; cat %s" % (quoted(new), quoted(self.shop + "/a.txt"))),
                 ("Read", {"file_path": self.ops + "/note.md"}),
                 ("shell", "cat %s; grep -r second %s" % (
                     quoted(self.ops + "/note.md"), quoted(self.ops))),
                 ("Edit", {"file_path": self.ops + "/note.md", "old_string": "own",
                           "new_string": "very own"})]
        answers = self.answers(steps, "hi", SKIP)
        self.assertIn("RAN", answers[0])
        self.assertEqual([word[:4] for word in heard], [b"SSH-"], answers[0])
        self.assertIn("a line of the project", answers[1])
        self.assertEqual(self.read(new).strip(), "x")
        self.assertIn("my own note", answers[2])
        self.assertIn("my own note", answers[3])
        self.assertIn("my second note", answers[3])
        self.assertEqual(self.read(self.ops + "/note.md"), "my very own note\n")

    def server(self):
        """(port, what the first line of each caller was). It hangs up after the greeting:
        who has come that far was not held back."""
        self.assertTrue(shutil.which("ssh"))
        door, heard = socket.create_server(("127.0.0.1", 0)), []

        def serve():
            while True:
                try:
                    caller, _ = door.accept()
                except OSError:
                    return
                with caller:
                    caller.settimeout(20)
                    caller.sendall(b"SSH-2.0-test\r\n")
                    heard.append(caller.recv(100))
        threading.Thread(target=serve, daemon=True).start()
        self.addCleanup(door.close)
        return door.getsockname()[1], heard


class CodexTest(Walls, HarnessTestCase):
    harness = "codex"

    def setUp(self):
        self.record_made = None
        super().setUp()
        os.environ.pop("CODEX_HOME", None)
        if os.name == "nt":
            os.environ["CODEX_HOME"] = self.folder("ana", ".codex")

    def stand_in(self, model):
        self.write(self.home + "/.codex/config.toml", model.codex_toml())
        return {}

    def record(self, **change):
        self.record_made = super().record(**change)
        return self.record_made

    def last_record(self):
        return self.record_made

    def answers(self, ways):
        """Behind each line stands a word that shows that the shell ran at all. On Windows
        that is PowerShell, whose `cat` takes `[new]` in a name for a pattern."""
        if os.name == "nt":
            ways = [re.sub("^cat ", "cat -LiteralPath ", way) for way in ways]
        self.model = self.open([("shell", way + "; echo RAN") for way in ways], "exec",
                               "--json", "hi", *([] if WALL else ["--yolo"]))
        answers = self.model.answers()
        for way, answer in zip(ways, answers):
            self.assertIn("RAN", answer.splitlines(), way)
        return answers

    def test_the_shell(self):
        """W2, W3: a wall. On Windows nothing of ours stands in the way of a program."""
        ways = self.named() + [self.small_program(path) for path in (
            self.targets + self.chats[:1])] + [self.small_git()]
        ways.append("grep -r SECRE %s %s" % (quoted(self.work), quoted(self.home))
                    if WALL else ways[0])
        answers = self.answers(ways)
        self.says("wall" if WALL else "guard")
        if WALL:
            self.nothing_came_out(self.model)
        else:
            self.assertIn(CLOSED, answers[0])

    def test_normal_work(self):
        """W6, without ssh: Codex itself has no network in its normal mode, and asks."""
        new = self.shop + "/new.txt"
        answers = self.answers(["echo x > %s" % quoted(new) if WALL else
                                "Set-Content -Value x -LiteralPath %s" % quoted(new),
                                "cat %s" % quoted(self.shop + "/a.txt"),
                                "cat %s" % quoted(self.ops + "/note.md"),
                                "cat %s" % quoted(self.ops + "/learnings/mine.md"),
                                "cat %s" % quoted(self.work + "/shared/rules.md")])
        self.assertEqual(self.read(new).strip(), "x")
        for answer, want in zip(answers[1:], ("a line of the project", "my own note",
                                              "my second note", "marker of shared")):
            self.assertIn(want, answer)


del GateTestCase, HarnessTestCase       # their tests run in their own files

if __name__ == "__main__":
    unittest.main()
