"""Tests of `agentware_lib.features.setupharness`: which program is there, what is tried with
it, and that it is entered. With the real programs: `integration/test_setup_harness.py`."""

from tests.unit.features._setup_support import SetupTestCase

import os
import unittest
from unittest import mock

import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.setupharness as setupharness
import agentware_lib.ops.codexrules as codexrules


class EnterTest(SetupTestCase):
    programs = ("claude", "codex")

    def test_the_first_one_becomes_the_default(self):
        self.assertEqual(sorted(setupharness.there()), ["claude", "codex"])
        setupharness.set_up("codex")
        setupharness.set_up("claude")
        data = self.data()
        self.assertEqual(data["default"], {"harness": "codex"})
        for name, words in (("codex", "Codex asks"), ("claude", "Claude Code asks")):
            texts, _works = setupharness.set_up(name)
            self.assertIn(words + " whether you trust the folder", texts[-1])
        self.assertEqual(data["harnesses"]["claude"]["program"],
                         setupharness.there()["claude"])

    def test_a_program_that_is_not_there(self):
        os.unlink(self.program("codex"))
        self.assertIn("Codex is not on the PATH", self.refused("harness", "codex"))
        self.assertIn('there is no harness "codx"', self.refused("harness", "codx"))
        self.assertIn("needs a name", self.refused("harness"))

    def test_a_version_that_is_too_old(self):
        for version, code in (("2.1.294", 125), ("2.0.400", 125), ("none", 125),
                              ("2.1.295", 0), ("2.2.0", 0), ("3.0.1", 0)):
            with self.subTest(version=version):
                self.says(version=version)
                before = self.everything()
                self.assertEqual(self.setup("harness", "claude")[0], code, self.said)
                if code:
                    self.assertEqual(self.changed(before), [])
        self.says(version="2.1.294")
        self.assertIn("Claude Code 2.1.294 is too old for memfor. It needs 2.1.295",
                      self.refused("harness", "claude"))
        # An empty computer: nothing is asked and no memory is made.
        self.assertIn("too old", self.refused("--yes", "--harness", "claude"))

    def test_npm_on_windows(self):
        """The .cmd file on the PATH is never what a start opens."""
        npm = self.folder("npm")
        self.write(npm + "/claude.cmd", "@echo off\n")
        with mock.patch.dict(os.environ, PATH=os.pathsep.join(["here", npm])):
            self.assertIsNone(setupharness._behind_cmd("claude", True))
            real = self.write(npm + "/node_modules/@anthropic-ai/claude-code/bin/claude.exe",
                              "x")
            self.assertEqual(os.path.realpath(setupharness._behind_cmd("claude", True)),
                             os.path.realpath(real))
            self.assertIsNone(setupharness._behind_cmd("codex", True))
            self.assertIsNone(setupharness._behind_cmd("claude", False))


class ChatTest(SetupTestCase):
    """The test chat of Claude Code."""

    def setUp(self):
        super().setUp()
        self.done("--yes")
        os.unlink(os.path.join(self.home, ".memfor", "settings.json"))
        self.done("repo", "personal", self.place, "--me", "ana")

    def left(self):
        return [name for folder in (startrecord.starts(), startrecord.chats())
                for name in os.listdir(folder)]

    def test_nothing_of_it_stays(self):
        said = self.done("harness", "claude")
        self.assertIn("Claude Code's own memory is off there", said)
        self.assertNotIn("tried", said)
        self.assertEqual(self.left(), [])
        before = self.everything()
        self.done("harness", "claude")
        self.assertEqual(self.changed(before), [])

    def test_what_went_wrong_is_said(self):
        for says, part in (
                ({"hooks": False}, "disableAllHooks and allowManagedHooksOnly"),
                ({"answer": {"api_error": "no_credential"}}, "is not signed in. Type claude"),
                ({"answer": {"result": "Invalid key. Please run /login"}}, "not signed in"),
                ({"answer": {"is_error": True, "result": "Overloaded."}},
                 "did not answer: Overloaded. Try again:"),
                # A hook of the person stops the question. Claude Code calls that a success.
                ({"code": 0, "answer": {"num_turns": 0, "result": "Blocked by hook:\n[x]: no\n"}},
                 "did not answer: Blocked by hook: [x]: no. Try again:"),
                ({"code": 3, "answer": {"result": ""}}, "it ended with code 3")):
            with self.subTest(says=says):
                self.says(**says)
                code, said = self.setup("harness", "claude")
                self.assertEqual(code, 125)
                self.assertIn(part, said)
                self.assertIn("setup harness claude", said)
                self.assertIn("claude", self.data()["harnesses"])
                self.assertEqual(self.left(), [])

    def test_it_is_tried_until_it_has_worked(self):
        """`memfor setup` typed again does not call something ready that never worked."""
        self.says(answer={"api_error": "no_credential"})
        self.assertEqual(self.setup("harness", "claude")[0], 125)
        for _ in range(2):
            code, said = self.setup()
            self.assertEqual(code, 125, said)
            self.assertIn("is not signed in. Type claude", said)
        self.assertNotIn("checked", self.data()["harnesses"]["claude"])
        self.says()
        self.assertIn("whether you trust the folder", self.done())
        self.assertEqual(self.data()["harnesses"]["claude"]["checked"], "2.1.358")
        self.says(answer={"api_error": "no_credential"})
        self.assertNotIn("signed in", self.done())      # it is not asked any more
        self.assertEqual(self.setup("harness", "claude")[0], 125)
        self.assertNotIn("checked", self.data()["harnesses"]["claude"])
        os.unlink(self.program("claude"))       # and what is gone cannot be tried
        self.assertNotIn("Claude", self.done())

    def test_one_that_never_ends(self):
        with mock.patch.object(setupharness, "_CHAT_SECONDS", 0):
            code, said = self.setup("harness", "claude")
        self.assertEqual(code, 125)
        self.assertIn("it took longer than", said)
        self.assertEqual(self.left(), [])


class NoMemoryTest(SetupTestCase):

    def test_a_chat_is_tried_when_there_is_a_memory(self):
        self.says(hooks=False)
        said = self.done("harness", "claude")
        self.assertIn("no chat was tried yet, because memfor knows no memory here", said)
        self.assertNotIn("checked", self.data()["harnesses"]["claude"])
        code, said = self.setup("--yes")
        self.assertEqual(code, 125, said)
        self.assertIn("the hook of memfor did not run in it", said)
        self.assertTrue(os.path.isdir(self.place))


class CodexTest(SetupTestCase):
    programs = ("codex",)

    def test_the_rules_come_with_it(self):
        said = self.done("--yes")
        self.assertTrue(os.path.isfile(codexrules.path()))
        self.assertIn("without a question in every Codex chat on this computer, also in one "
                      "that memfor did not open: agentware learn, agentware decide", said)
        self.assertIn("keeps the notes you save, not the conversation", said)

    def test_rules_that_codex_does_not_take(self):
        self.says(rules=False)
        code, said = self.setup("harness", "codex")
        self.assertEqual(code, 125)
        self.assertIn("It will ask before each save", said)
        self.assertNotIn("without a question", said)
        self.assertFalse(os.path.exists(codexrules.path()))
        self.assertIn("codex", self.data()["harnesses"])
        self.says()
        self.done("--yes")      # makes the memory, and tries the rules once more
        self.assertTrue(os.path.isfile(codexrules.path()))
        self.assertEqual(self.data()["harnesses"]["codex"]["checked"], "2.1.358")

    def test_a_file_of_somebody_else(self):
        self.write(codexrules.path(), "# my own\n")
        self.assertIn("is not from memfor. Give it another name", self.refused(
            "harness", "codex"))
        self.refused("--yes")


if __name__ == "__main__":
    unittest.main()
