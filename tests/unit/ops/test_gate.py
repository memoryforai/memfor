"""Owning test for agentware_lib.ops.gate and scripts/hooks/gate.sh."""

from tests.unit.core._record_support import CHAT, Session
from tests.unit.ops._start_support import StartTestCase

import io
import json
import os
import subprocess
import unittest
from unittest import mock

import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
from agentware_lib.core.gitio import git_bash
import agentware_lib.ops.gate as gate
import agentware_lib.ops.harnessopts as harnessopts

BASH = git_bash() if os.name == "nt" else "/bin/bash"      # a Mac has version 3.2


class GateTestCase(StartTestCase):
    """This test process is the harness of the start."""

    def setUp(self):
        super().setUp()
        self.made = self.record(ENGINE=paths.REPO_ROOT)
        self.enter(self.made)

    def enter(self, record):
        os.environ.update(startrecord.handover(record))

    def ask(self, event, locked=None, path=None, **given):
        locked = hasattr(self, "ui") if locked is None else locked
        given = dict({"session_id": CHAT, "cwd": self.shop}, **given)
        return gate.answer(event, locked, path or self.made.path, given)

    def begin(self, source="startup", **more):
        return self.ask(gate.START, source=source, **more)

    def blocked(self, said, text):
        self.assertEqual(said["decision"], "block")
        self.assertIn(text, said["reason"])
        self.assertTrue(said["reason"].endswith("The model was not asked."), said)

    def goes_on(self, said, text=None):
        """Not stopped. `text`: what the person reads."""
        self.assertNotIn("decision", said or {})
        self.assertNotIn("permissionDecision", json.dumps(said))
        if text is None:
            self.assertIsNone(said)
        else:
            self.assertIn(text, said["systemMessage"])
            for untrue in ("was not asked", "did not run", "Nothing was"):
                self.assertNotIn(untrue, said["systemMessage"])


class StartTest(GateTestCase):

    def test_one_memory(self):
        """Every chat goes on, also an old one."""
        for source in ("startup", "resume", "clear", "compact", "of tomorrow", None):
            said = self.begin(source)
            self.goes_on(said, "memfor: notes go to your memory.")
            self.assertEqual(said["hookSpecificOutput"], {
                "hookEventName": "SessionStart",
                "additionalContext": "memfor: notes go to your memory."})
            self.assertEqual(startrecord.chat(CHAT)["START"], self.made["ID"])
            os.remove(os.path.join(startrecord.chats(), CHAT))

    def test_several_a_chat_that_begins(self):
        self.more_memories()
        for source in ("startup", "clear"):
            self.goes_on(self.begin(source), "memfor: notes go to ops.")
            self.assertEqual(startrecord.chat(CHAT)["TEAM_ID"], "id-ops")
            os.remove(os.path.join(startrecord.chats(), CHAT))

    def test_several_a_chat_that_nobody_knows(self):
        self.more_memories()
        for source in ("resume", "compact", "of tomorrow", None):
            self.goes_on(self.begin(source), "does not know to which team this chat")
            self.assertIsNone(startrecord.chat(CHAT))

    def test_a_known_chat_goes_on_in_a_new_start(self):
        self.more_memories()
        startrecord.note_chat(CHAT, self.record(ENGINE=paths.REPO_ROOT))
        for source in ("resume", "compact"):
            self.goes_on(self.begin(source), "notes go to ops")
            self.assertEqual(startrecord.chat(CHAT)["START"], self.made["ID"])

    def test_a_chat_of_another_team_keeps_its_team(self):
        self.more_memories()
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-ui"))
        for source in ("startup", "resume"):
            self.goes_on(self.begin(source), "belongs to another team")
            self.assertEqual(startrecord.chat(CHAT)["TEAM_ID"], "id-ui")

    def no_page(self, source):
        return gate.no_page(json.dumps({"session_id": CHAT, "source": source}))

    def test_the_page_of_the_memory_is_shown_where_the_chat_may_begin(self):
        """The hook of the engine gets the same answer, and notes nothing itself."""
        sources = ("startup", "clear", "resume", "compact", None)
        self.assertEqual([self.no_page(s) for s in sources], [None] * 5)
        # Who has one memory sees it whatever this or another version of Claude Code sends.
        for given in ("{}", '{"session_id": "s1"}', "no json"):
            self.assertIsNone(gate.no_page(given), given)
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-gone"))
        self.assertIsNone(self.no_page("resume"))
        os.remove(os.path.join(startrecord.chats(), CHAT))
        self.more_memories()
        self.assertEqual([self.no_page(s) for s in sources[:2]], [None] * 2)
        for source in sources[2:]:
            said = self.no_page(source)
            self.assertIn("does not know to which team this chat", said)
            self.assertNotIn("The model was not asked.", said, "nobody has stopped it")
        self.assertIsNone(startrecord.chat(CHAT))
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-ui"))
        for source in sources:
            self.assertIn("belongs to another team", self.no_page(source))
        os.remove(os.path.join(startrecord.chats(), CHAT))
        startrecord.note_chat(CHAT, self.made)
        self.assertEqual([self.no_page(s) for s in sources], [None] * 5)
        self.assertIn("the check of memfor", gate.no_page("no json"))
        del os.environ[startrecord.VARIABLE]
        self.assertIsNone(gate.no_page("{}"), "a chat that memfor has not opened")

    def test_one_memory_and_a_chat_of_one_that_is_gone(self):
        """Who has one memory never reads the word team."""
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-gone"))
        said = self.begin("resume")
        self.goes_on(said, "belongs to another memory")
        self.assertNotRegex(said["systemMessage"], r"\bteam\b")


class PromptTest(GateTestCase):

    def ask_model(self, **more):
        return self.ask(gate.PROMPT, prompt="hi", **more)

    def test_a_prompt_goes_on(self):
        self.goes_on(self.ask_model())
        self.more_memories()
        self.begin()
        self.goes_on(self.ask_model())

    def test_with_another_memory_only_a_known_chat(self):
        self.more_memories()
        self.blocked(self.ask_model(), "does not know to which team this chat")
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-ui"))
        self.blocked(self.ask_model(), "belongs to another team")

    def test_what_stops_with_another_memory_and_is_only_said_with_one(self):
        """The checks 1 to 6."""
        def lost():
            os.remove(self.made.path)

        def id_gone():
            self.write(self.ops + "/.team-id", "id-new\n")

        def variable():
            os.environ["MEMFOR_REPO"] = "home"

        def other_record():
            os.environ[startrecord.VARIABLE] = self.record(TEAM_ID="id-ui").path

        def no_record():
            del os.environ[startrecord.VARIABLE]

        for fault, text in ((lost, "lost its start record"), (id_gone, "does not carry"),
                            (variable, "MEMFOR_REPO=home"), (other_record, "MEMFOR_START="),
                            (no_record, "MEMFOR_START= ")):
            for several in (False, True):
                with self.subTest(text, several=several):
                    self.doCleanups()
                    vars(self).pop("ui", None)
                    self.setUp()
                    if several:
                        self.more_memories()
                    self.begin()
                    fault()
                    said = self.ask_model()
                    if several:
                        self.blocked(said, text)
                    else:
                        self.goes_on(said, text)
                        self.assertNotRegex(said["systemMessage"], r"\bteam\b(?!s)")

    def test_settings_that_cannot_be_read(self):
        self.begin()
        self.write(startrecord.home() + "/settings.json", "{")
        self.goes_on(self.ask_model(locked=False))
        self.assertEqual(self.ask(gate.TOOL, locked=True, tool_name="Bash", tool_input={
            "command": "ls"})["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_memory_that_arrives_later(self):
        """This chat has no lock. It is told to the person, and nothing is stopped."""
        self.begin()
        self.more_memories()
        self.goes_on(self.ask_model(locked=False), "This chat is not locked to ops yet.")


class ProcessTest(GateTestCase):
    """Claude Code moved the chat into another process of its own."""

    def setUp(self):
        super().setUp()
        startrecord.forget(self.made)
        self.harness = Session(self)
        self.made = startrecord.write(self.given(), pid=self.harness.pid)
        self.enter(self.made)
        self.more_memories()
        os.environ["CLAUDE_PID"] = str(os.getpid())

    def noted(self):
        return os.getpid() in {pid for pid, _ in startrecord.living(self.made)}

    def test_it_is_noted_if_the_chat_is_ours(self):
        self.blocked(self.ask(gate.PROMPT), "does not know")
        self.assertFalse(self.noted())
        startrecord.note_chat(CHAT, self.made)
        self.goes_on(self.ask(gate.PROMPT))
        self.assertTrue(self.noted())
        self.assertEqual(startrecord.alive(self.made), startrecord.MINE)

    def test_a_chat_that_begins(self):
        self.goes_on(self.begin(), "notes go to ops")
        self.assertTrue(self.noted())

    def test_not_if_the_chat_names_another_start(self):
        startrecord.note_chat(CHAT, startrecord.write(self.given(), pid=self.harness.pid))
        self.blocked(self.ask(gate.PROMPT), "belongs to another session")
        self.assertFalse(self.noted())

    def test_not_below_the_harness_of_another_start(self):
        """A chat of ui opens Claude Code with the settings file of ops."""
        startrecord.write(self.given(TEAM_ID="id-ui"), pid=os.getpid())
        self.begin()
        self.assertFalse(self.noted())
        self.blocked(self.ask(gate.PROMPT), "belongs to another session")

    def test_not_a_process_that_is_no_parent(self):
        for wrong in ("", "x", "1" * 9, str(Session(self).pid)):
            os.environ["CLAUDE_PID"] = wrong
            self.begin()
            self.assertEqual(len(startrecord.living(self.made)), 1, wrong)


class ToolTest(GateTestCase):

    def tool(self, command, **more):
        return self.ask(gate.TOOL, tool_name="Bash", tool_input={"command": command}, **more)

    def test_a_prompt_that_takes_in_a_chat_of_another_team(self):
        text = "look at @" + self.home + "/.claude/history.jsonl"
        self.goes_on(self.ask(gate.PROMPT, prompt=text))
        self.begin()
        self.more_memories()
        self.blocked(self.ask(gate.PROMPT, prompt=text), "is not known as a chat of ops")
        self.goes_on(self.ask(gate.PROMPT, prompt="look at @a.txt"))

    def test_what_names_another_memory(self):
        self.more_memories()
        said = self.tool("cat %s/note.md" % self.ui)["hookSpecificOutput"]
        self.assertEqual(said["permissionDecision"], "deny")
        self.assertEqual(said["hookEventName"], "PreToolUse")
        self.assertIn("belongs to another team. This session is locked to ops.",
                      said["permissionDecisionReason"])
        self.assertTrue(said["permissionDecisionReason"].endswith("The tool did not run."))
        self.assertIsNone(self.tool("cat %s/note.md" % self.ops))
        self.assertIsNone(self.tool("make test"))

    def test_with_one_memory_nothing(self):
        self.assertIsNone(self.tool("grep -r x / ; cat %s/.memfor/x" % self.home))

    def test_it_stops_if_it_cannot_look(self):
        self.more_memories()
        self.write(startrecord.home() + "/settings.json", "{")
        self.assertIn("deny", json.dumps(self.tool("ls", locked=True)))


class ScriptTest(GateTestCase):
    """The script, by the line that a start writes for it, in a shell as Claude Code opens
    one: Git Bash on Windows, and in the folder of the project."""

    def run_line(self, line, stdin, env=None):
        return subprocess.run([BASH, "-c", line], input=stdin.encode(), cwd=self.shop,
                              env=dict(os.environ, **(env or {})), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)

    def call(self, event, mode, stdin=None, env=None):
        stdin = json.dumps({"session_id": CHAT, "source": "startup"}) if stdin is None else stdin
        line = harnessopts._hook(self.made, event, mode == "locked")["command"]
        return self.run_line(line, stdin, env)

    def test_the_lines_of_the_settings_file(self):
        """On Windows this is the only guard, so each of its answers is asked for here."""
        self.more_memories()
        done = harnessopts.options(self.made, self.shop, "work", [])
        with open(done.files[0], encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]

        def said(event, **given):
            (hook,), = [group["hooks"] for group in hooks[event]]
            ran = self.run_line(hook["command"], json.dumps(dict(
                {"session_id": CHAT, "cwd": self.shop, "hook_event_name": event}, **given)))
            self.assertEqual((ran.returncode, ran.stderr), (0, b""), event)
            return json.loads(ran.stdout or b"null")

        def tool(path):
            return said(gate.TOOL, tool_name="Bash", tool_input={
                "command": "cat '%s'" % path.replace(os.sep, "/")})
        self.blocked(said(gate.PROMPT), "does not know to which team this chat")
        self.goes_on(said(gate.START, source="startup"), "memfor: notes go to ops.")
        self.goes_on(said(gate.PROMPT))
        self.goes_on(tool(self.ops + "/note.md"))
        no = tool(self.ui + "/note.md")["hookSpecificOutput"]
        self.assertEqual(no["permissionDecision"], "deny")
        self.assertIn("belongs to another team", no["permissionDecisionReason"])

    def test_the_script(self):
        done = self.call("SessionStart", "open")
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(json.loads(done.stdout)["systemMessage"],
                         "memfor: notes go to your memory.")
        done = self.call("UserPromptSubmit", "open")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    def test_a_project_changes_nothing_in_it(self):
        self.write(self.shop + "/json.py", "raise SystemExit(3)\n")
        done = self.call("SessionStart", "open",
                         env={"PYTHONPATH": self.shop, "PYTHONSTARTUP": self.shop + "/json.py"})
        self.assertIn(b"notes go to", done.stdout)

    def test_input_that_is_none(self):
        for mode in ("open", "locked"):
            for stdin in ("", "{", "[]", "null"):
                done = self.call("UserPromptSubmit", mode, stdin=stdin)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout).get("decision"),
                                 "block" if mode == "locked" else None, (mode, stdin))
        said = json.loads(self.call("PreToolUse", "locked", stdin="{").stdout)
        self.assertEqual(said["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_without_python(self):
        for mode, code in (("open", 0), ("locked", 2)):
            done = self.call("UserPromptSubmit", mode, env={
                "PATH": self.folder("empty"), "AW_PYTHON": ""})
            self.assertEqual(done.returncode, code)
            self.assertIn(b"needs Python 3", done.stderr)


class MainTest(GateTestCase):

    def test_whatever_breaks_stops_only_a_locked_chat(self):
        for mode, event, word in (("locked", gate.PROMPT, '"block"'), ("locked", gate.TOOL, '"deny"'),
                                  ("open", gate.PROMPT, "systemMessage"),
                                  ("locked", gate.START, "systemMessage")):
            out = io.StringIO()
            with mock.patch.object(gate, "answer", side_effect=RuntimeError("x")), \
                    mock.patch("sys.stdin", mock.Mock(buffer=io.BytesIO(b"{}"))), \
                    mock.patch("sys.stdout", out):
                self.assertEqual(gate.called([event, mode, self.made.path]), 0)
            self.assertIn(word, out.getvalue())
            self.assertIn("RuntimeError: x", out.getvalue())


if __name__ == "__main__":
    unittest.main()
