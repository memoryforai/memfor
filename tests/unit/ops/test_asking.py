"""Tests of `agentware_lib.ops.asking`: a question that nobody understood is a no."""

from tests._paths import REPO_ROOT

import contextlib
import io
import os
import sys
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.ops.asking as asking  # noqa: E402


class _Terminal(io.StringIO):
    def isatty(self):
        return True


class AskingTest(unittest.TestCase):

    def ask(self, do, typed):
        err = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(typed)), \
                contextlib.redirect_stderr(err):
            return do(), err.getvalue()

    def test_yes_and_no(self):
        for typed, answer in (("y\n", True), (" YES \n", True), ("n\n", False),
                              ("no\n", False), ("", False), ("\n\ny\n", True),
                              ("a\nb\nc\ny\n", False)):
            with self.subTest(typed=typed):
                said, shown = self.ask(lambda: asking.yes("OK?"), typed)
                self.assertIs(said, answer)
                self.assertTrue(shown.startswith("OK?\n"))
                self.assertEqual(shown.count("Type y or n"), typed.count("\n") or 1
                                 if answer or typed != "a\nb\nc\ny\n" else 3)

    def test_a_number(self):
        for typed, answer in (("2\n", 2), ("0\n3\n1\n", 1), ("", None), ("a\nb\nc\n1\n", None),
                              ("\u00b2\n1\n", 1)):
            with self.subTest(typed=typed):
                self.assertEqual(self.ask(lambda: asking.number("Which?", 2), typed)[0], answer)

    def test_ctrl_c_is_a_no(self):
        with mock.patch.object(sys, "stdin") as given, \
                contextlib.redirect_stderr(io.StringIO()):
            given.readline.side_effect = KeyboardInterrupt
            self.assertFalse(asking.yes("OK?"))

    def test_both_ends_have_to_be_a_terminal(self):
        for given, told, can in ((_Terminal(), _Terminal(), True),
                                 (io.StringIO(), _Terminal(), False),
                                 (_Terminal(), io.StringIO(), False), (None, None, False)):
            with mock.patch.object(sys, "stdin", given), mock.patch.object(sys, "stderr", told):
                self.assertEqual(asking.can_ask(), can)


if __name__ == "__main__":
    unittest.main()
