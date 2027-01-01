"""The record of a run and the line that opens a harness for one step.

Whole lines of the loop: tests/integration/test_run_begin.py; whole runs with the real
programs: tests/integration/test_run_record.py.
"""

from tests._paths import REPO_ROOT
from tests.unit.ops._start_support import StartTestCase

import contextlib
import io
import json
import os
import unittest
from unittest import mock

import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.reviewagent as reviewagent
import agentware_lib.ops.runstart as runstart

PLAN = "261201-pot"


class RunTestCase(StartTestCase):

    def setUp(self):
        super().setUp()
        self.engine = REPO_ROOT     # any other copy is refused
        self.programs = {name: self.write(os.path.join(self.tmp, "bin", name), "")
                         for name in ("claude", "codex")}
        self.settings["harnesses"] = {n: {"program": p} for n, p in self.programs.items()}
        self.save_settings()
        self.run_ = self.record(KIND="run", PLAN=PLAN, WHY="typed",
                                PROGRAM=self.programs["claude"])

    def ask(self, *words, inside=None, code=0, **env):
        """(what bash gets, what the person reads) of one word."""
        out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
        with mock.patch.dict(os.environ, dict(startrecord.handover(
                self.run_ if inside is None else inside), **env)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = runstart.called(list(words))
        out.flush()
        self.assertEqual(got, code, err.getvalue())
        return out.buffer.getvalue().decode(), err.getvalue()

    def opened(self, *words, code=0, **how):
        """(program and arguments, the record in its variables) of the harness that opens."""
        with mock.patch.object(runstart.startcmd, "open_harness", return_value=0) as opens:
            self.ask("open", *words, code=code, **how)
        if code:
            opens.assert_not_called()
            return None
        argv, env = opens.call_args[0]
        return argv, startrecord.read(env[startrecord.VARIABLE])

    def one(self, name, **change):
        return self.record(**dict({"KIND": name}, **change))


class OpenTest(RunTestCase):

    def test_the_options_of_a_start_replace_the_agent_of_before(self):
        argv, record = self.opened("a", "claude", "-p", "--agent", "a", "--model", "m", "--agent")
        self.assertEqual(argv[:2], [self.run_["PROGRAM"], "--settings"])
        self.assertEqual(argv[3:], ["--agent", "a", "-p", "--model", "m", "--agent"],
                         "the last word is the text for the model")
        self.assertEqual(record["ID"], self.run_["ID"])
        self.assertEqual(self.opened("a", "codex", "exec", "--agent")[0][-2:], ["--", "--agent"])

    def test_the_other_program_has_a_record_of_its_own_in_the_run(self):
        argv, first = self.opened("a", "codex", "exec", "--json", "-x")
        self.assertEqual((argv[0], argv[-2:]), (self.programs["codex"], ["--", "-x"]))
        self.assertEqual([first[n] for n in (
            "KIND", "PLAN", "HARNESS", "PARENT", "PID", "TEAM_ID")],
                         ["run", PLAN, "codex", self.run_["ID"], self.run_["PID"],
                          self.run_["TEAM_ID"]])
        _, second = self.opened("a", "codex", "exec", "x")
        self.assertEqual(second["ID"], first["ID"], "one for all its steps")

    def test_a_program_that_is_not_there(self):
        os.remove(self.programs["codex"])
        self.opened("a", "codex", "exec", "x", code=125, PATH="")
        _, said = self.ask("check", "main", code=125)
        self.assertIn("Codex", said, "the loop reads no output of a step, so it waits")

    def test_a_dry_run_opens_nothing(self):
        with mock.patch.object(runstart.startcmd, "open_harness") as opens:
            out, _ = self.ask("show", "a", "claude", "-p", "two words")
        opens.assert_not_called()
        self.assertTrue(out.endswith(" --agent a -p 'two words'\n"), out)


class HelperTest(RunTestCase):
    """The review of a run: a command that starts a harness and reads what it says."""

    def helper(self, *words, record=None):
        env = startrecord.handover(record or self.run_)
        with mock.patch.dict(os.environ, env):
            return runstart.helper(*words, dict(os.environ, CI="true"))

    def test_outside_of_a_session(self):
        self.assertIsNone(runstart.helper("a", "x", None, {}))

    def test_claude_code(self):
        argv, env = self.helper("a", "x", "opus")
        self.assertEqual(argv[3:], ["--agent", "a", "-p", "--dangerously-skip-permissions",
                                    "--model", "opus", "x"])
        self.assertEqual((env["CI"], env[startrecord.VARIABLE]), ("true", self.run_.path))
        self.assertEqual(self.helper("a", None, None)[0][3:],
                         ["--agent", "a", "-p", "--dangerously-skip-permissions"])

    def test_codex(self):
        run = self.one("run", HARNESS="codex", PROGRAM=self.programs["codex"])
        argv, _ = self.helper("a", "x", "opus", record=run)
        self.assertEqual(argv[:5], [self.programs["codex"], "--add-dir", run["PROJECT"], "exec",
                                    "--dangerously-bypass-approvals-and-sandbox"])
        self.assertEqual(argv[-2:], ["--", "x"])
        self.assertNotIn("opus", argv)
        argv, _ = self.helper("a", None, "gpt-5.4", record=run)
        self.assertEqual(argv[argv.index("--model") + 1], "gpt-5.4")
        self.assertEqual(argv[-2:], ["--", "-"], "its text comes by the standard input")

    def test_the_review_takes_this_line(self):
        with mock.patch.dict(os.environ, startrecord.handover(self.run_)):
            argv, given, env = reviewagent._review_build_invocation({}, "a", "x")
            self.assertEqual((argv[:2], argv[-1], given), (
                [self.programs["claude"], "--settings"], "x", None))
            self.assertEqual((env["CI"], env[startrecord.VARIABLE]), ("true", self.run_.path))
            long = "x" * 200000
            argv, given, _ = reviewagent._review_build_invocation({}, "a", long)
            self.assertEqual((argv[-1], given), ("--dangerously-skip-permissions", long))

    def test_in_a_chat_it_has_a_record_of_its_own(self):
        """The files beside the record of a chat say how the chat was opened."""
        chat = self.one("chat")
        _, env = self.helper("a", "x", None, record=chat)
        job = startrecord.read(env[startrecord.VARIABLE])
        self.assertEqual((job["KIND"], job["PARENT"]), ("job", chat["ID"]))


class CheckTest(RunTestCase):

    def mark(self, record):
        """What the hook notes when a chat of this start says its first word."""
        with mock.patch.dict(os.environ, startrecord.handover(record)):
            startrecord.note_chat("0a1b2c3d-1111-4222-8333-" + record["ID"][-12:].rjust(
                12, "0"), record)

    def test_our_hook_has_run(self):
        self.ask("check", "pre")        # no harness was opened
        self.opened("a", "claude", "-p", "x")
        _, said = self.ask("check", "pre", code=125)
        self.assertIn("No task was started.", said)
        _, said = self.ask("check", "main", code=125)
        self.assertIn("The run ends after this step.", said)
        self.mark(self.one("chat"))
        self.ask("check", "pre", code=125)      # of another start
        self.mark(self.run_)
        self.assertEqual(self.ask("check", "pre"), ("", ""))

    def test_forget_takes_all_of_this_run_and_nothing_else(self):
        chat = self.one("chat")
        self.opened("a", "codex", "exec", "x")
        self.ask("forget")
        self.assertEqual([one["ID"] for one in startrecord.records()], [chat["ID"]])
        self.ask("forget", inside=chat)
        self.assertEqual([one["ID"] for one in startrecord.records()], [chat["ID"]])


if __name__ == "__main__":
    unittest.main()
