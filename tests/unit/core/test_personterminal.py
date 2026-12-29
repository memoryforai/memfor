"""Owning unit file for `agentware_lib.core.personterminal` (R-MOD-06).

A real terminal stands in `tests/integration/test_writers_save.py`; Windows has none in
its Python, so the streams here are stand-ins.
"""

from tests._paths import REPO_ROOT

import io
import os
import sys
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.personterminal as personterminal  # noqa: E402


class Stream(io.StringIO):

    def __init__(self, terminal, text=""):
        super().__init__(text)
        self.terminal = terminal

    def isatty(self):
        return self.terminal


class PersonTest(unittest.TestCase):

    def asks(self, input_=True, output=True, errors=True, **env):
        bare = {k: v for k, v in os.environ.items() if k not in personterminal.CHAT_MARKS}
        with mock.patch.dict(os.environ, dict(bare, **env), clear=True), \
                mock.patch.multiple(sys, stdin=Stream(input_), stdout=Stream(output),
                                    stderr=Stream(errors)):
            return personterminal.is_person_terminal()

    def test_input_and_error_output_are_a_terminal(self):
        self.assertTrue(self.asks())
        self.assertTrue(self.asks(output=False))  # the answer goes into a file
        self.assertFalse(self.asks(input_=False))
        self.assertFalse(self.asks(errors=False))

    def test_a_chat_has_started_it(self):
        self.assertEqual(personterminal.CHAT_MARKS,
                         ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"))
        for mark in personterminal.CHAT_MARKS:
            self.assertFalse(self.asks(**{mark: "7"}), mark)

    def test_nothing_switches_it_on(self):
        """An agent would find such a variable, and use it."""
        for name in ("AGENTWARE_PERSON", "CI", "TERM", "FORCE_TTY"):
            self.assertFalse(self.asks(input_=False, **{name: "1"}), name)

    def test_the_input_of_a_program_that_shall_have_none(self):
        """Windows says of it that it is a terminal, and then a question waits there."""
        with open(os.devnull) as nothing, open(os.devnull, "w") as nowhere:
            with mock.patch.multiple(sys, stdin=nothing, stderr=nowhere):
                self.assertFalse(personterminal.is_terminal(sys.stdin))
                self.assertFalse(personterminal.is_person_terminal())

    def test_a_stream_that_is_closed_or_missing(self):
        closed = Stream(True)
        closed.isatty = mock.Mock(side_effect=ValueError("closed"))
        for stream in (None, closed):
            with mock.patch.object(sys, "stdin", stream):
                self.assertFalse(personterminal.is_person_terminal())


class AskedTest(unittest.TestCase):

    def test_only_yes_is_a_yes(self):
        for answer, yes in (("yes\n", True), (" YES \n", True), ("y\n", False), ("", False),
                            ("no\n", False), ("yes please\n", False)):
            errors = Stream(True)
            with mock.patch.multiple(sys, stdin=Stream(True, answer), stderr=errors):
                self.assertEqual(personterminal.asked("Sure? "), yes, answer)
            self.assertEqual(errors.getvalue(), "Sure? ")


if __name__ == "__main__":
    unittest.main()
