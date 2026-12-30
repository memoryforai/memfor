"""Owning unit file for `agentware_lib.features.usagenotice` (R-MOD-06).

The question about the usage numbers: which key means what, who is never asked, and that
nothing but a clear answer of a person is ever saved.
"""

import contextlib
import io
import os
import sys
import unittest
from unittest import mock

from tests.unit.ops._usage_support import UsageHomeTestCase, config, usageswitch

import agentware_lib.features.usagenotice as usagenotice  # noqa: E402

#: A copy on purpose: these words need a yes before the main switch is on, each change too.
WORDS = (
    "memfor counts how it is used, so that we can make it better: how many searches, "
    "notes, plans and loops, how loops ended, what kind of errors came up, which models "
    "and how many tokens. With it go the version of memfor and the system. "
    "Never your chats, notes, code, commands, file names or your name. "
    "See all numbers: scripts/agentware metrics --summary "
    "Stop at any time: scripts/agentware config --set-usage-metrics off "
    "Is that all right?")
YES_COMMAND = "scripts/agentware config --set-usage-metrics on"
NO_COMMAND = "scripts/agentware config --set-usage-metrics off"


class Screen(io.StringIO):
    """Input or output that says of itself whether it is a terminal."""

    def __init__(self, text="", terminal=True, error=None):
        super().__init__(text)
        self.terminal, self.error, self.reads = terminal, error, 0

    def isatty(self):
        return self.terminal

    def readline(self, *args):
        self.reads += 1
        if self.error is not None:
            raise self.error
        return super().readline(*args)


class NoticeTestCase(UsageHomeTestCase):

    def setUp(self):
        super().setUp()
        self.settings_file("%s=1\n" % usageswitch.GATE_KEY)

    def settings_file(self, text):
        self.write(self.home_config, text)

    def ask(self, typed="", terminal=(True, True), error=None):
        """(what ask() says, what stood on the screen)"""
        self.stdin = Screen(typed, terminal[0], error)
        out = Screen("", terminal[1])
        with mock.patch.object(sys, "stdin", self.stdin), contextlib.redirect_stdout(out):
            word = usagenotice.ask()
        return word, out.getvalue()

    def assertNotAnswered(self, typed="", **how):
        before = self.read(self.home_config)
        word, out = self.ask(typed, **how)
        self.assertEqual(word, "not-asked")
        self.assertEqual(usageswitch.choice(), "not-asked")
        self.assertEqual(self.read(self.home_config), before)
        self.assertFalse(os.path.exists(self.usage))
        self.assertIn(YES_COMMAND + "\n", out)
        self.assertIn(NO_COMMAND + "\n", out)
        return out


class QuestionTest(NoticeTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagenotice.__doc__)

    def test_enter_and_y_are_a_yes(self):
        for typed in ("\n", "y\n", "Y\n", " yes \n", "YES\n"):
            with self.subTest(typed):
                self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
                word, _ = self.ask(typed)
                self.assertEqual((word, usageswitch.choice()), ("yes", "yes"))
                self.assertTrue(usageswitch.sending())
                self.assertEqual(self.stdin.reads, 1)

    def test_n_is_a_no(self):
        for typed in ("n\n", "N\n", " no \n", "No\n"):
            with self.subTest(typed):
                self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
                word, _ = self.ask(typed)
                self.assertEqual((word, usageswitch.choice()), ("no", "no"))
                self.assertFalse(usageswitch.counting())
                self.assertFalse(os.path.exists(self.usage))

    def test_the_words_stand_on_the_screen_before_the_question(self):
        _, out = self.ask("n\n")
        self.assertEqual(" ".join(out.split("[Y/n]")[0].split()), WORDS)

    def test_no_line_is_wider_than_a_small_window(self):
        for terminal in ((True, True), (False, False)):
            self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
            for line in self.ask("n\n", terminal)[1].splitlines():
                self.assertLessEqual(len(line), 90, line)
                self.assertTrue(line.isascii(), line)

    def test_something_else_is_asked_once_more(self):
        for typed, answer in (("what?\ny\n", "yes"), ("nein\nn\n", "no")):
            with self.subTest(typed):
                self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
                word, out = self.ask(typed)
                self.assertEqual(word, answer)
                self.assertEqual(out.count("[Y/n]"), 2)

    def test_something_else_twice_is_no_answer(self):
        out = self.assertNotAnswered("nein\nnot sure\ny\n")
        self.assertEqual(out.count("[Y/n]"), 2)
        self.assertEqual(self.stdin.reads, 2)

    def test_the_end_of_the_input_is_no_answer(self):
        self.assertNotAnswered("")
        self.assertNotAnswered("what?\n")

    def test_ctrl_c_is_no_answer_and_ends_nothing(self):
        self.assertNotAnswered(error=KeyboardInterrupt())

    def test_an_input_that_cannot_be_read_is_no_answer(self):
        for error in (OSError("gone"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")):
            self.assertNotAnswered(error=error)


class NobodyThereTest(NoticeTestCase):

    def test_without_a_terminal_it_only_shows_the_words_and_the_commands(self):
        for terminal in ((False, False), (True, False), (False, True)):
            with self.subTest(terminal):
                out = self.assertNotAnswered("y\n", terminal=terminal)
                self.assertTrue(" ".join(out.split()).startswith(WORDS))
                self.assertNotIn("[Y/n]", out)
                self.assertEqual(self.stdin.reads, 0)

    def test_the_empty_device_is_no_answer(self):
        # On Windows it says that it is a terminal, so the question comes and gets no answer.
        with open(os.devnull, encoding="utf-8") as nothing, \
                mock.patch.object(sys, "stdin", nothing), \
                contextlib.redirect_stdout(Screen()):
            self.assertEqual(usagenotice.ask(), "not-asked")
        self.assertEqual(usageswitch.choice(), "not-asked")

    def test_a_closed_or_missing_input_is_no_terminal(self):
        closed = io.StringIO()
        closed.close()
        for stdin in (closed, None):
            out = Screen()
            with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(out):
                self.assertEqual(usagenotice.ask(), "not-asked")
            self.assertIn(YES_COMMAND, out.getvalue())


class NotAskedAtAllTest(NoticeTestCase):

    def assertSilent(self, word):
        before = os.path.exists(self.home_config) and self.read(self.home_config)
        self.assertEqual(self.ask("y\n"), (word, ""))
        self.assertEqual(self.stdin.reads, 0)
        self.assertEqual(os.path.exists(self.home_config) and self.read(self.home_config),
                         before)

    def test_while_the_main_switch_is_off(self):
        self.settings_file("")
        self.assertSilent("not-asked")
        os.remove(self.home_config)
        self.assertSilent("not-asked")

    def test_who_has_answered_is_not_asked_again(self):
        for word in ("yes", "no"):
            self.settings_file("%s=1\n%s=%s\n" % (
                usageswitch.GATE_KEY, usageswitch.CHOICE_KEY, word))
            self.assertSilent(word)

    def test_with_the_counting_switched_off_for_everything(self):
        self.settings_file("%s=1\n%s=0\n" % (usageswitch.GATE_KEY, usageswitch.EMIT_KEY))
        self.assertSilent("not-asked")
        self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
        os.environ[usageswitch.EMIT_KEY] = "0"
        self.assertSilent("not-asked")


class SavingTest(NoticeTestCase):

    def test_an_answer_that_cannot_be_saved_is_said_and_is_no_answer(self):
        for typed in ("y\n", "n\n"):
            for error in (OSError("full"), ValueError("not text")):
                with mock.patch.object(config, "_set_config_value", side_effect=error):
                    word, out = self.ask(typed)
                self.assertEqual(word, "not-asked")
                self.assertIn("could not be saved", out)
                self.assertNotIn("is saved", out)

    def test_a_no_is_a_no_if_the_deleting_fails(self):
        with mock.patch.object(usageswitch, "_forget", side_effect=OSError("busy")):
            word, out = self.ask("n\n")
        self.assertEqual((word, usageswitch.choice()), ("no", "no"))
        self.assertNotIn("could not be saved", out)

    def test_the_other_settings_stay(self):
        self.settings_file("%s=1\nAGENTWARE_TEAM=blue\n" % usageswitch.GATE_KEY)
        self.ask("\n")
        self.assertIn("AGENTWARE_TEAM=blue\n", self.read(self.home_config))


if __name__ == "__main__":
    unittest.main()
