"""Owning unit file for `agentware_lib.core.teamname` (R-MOD-06)."""

from tests._paths import REPO_ROOT

import os
import sys
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.teamname as teamname  # noqa: E402


class WhyNotTest(unittest.TestCase):

    def test_plain_names(self):
        for name in ("ops", "a", "team-2", "a" * 40, "personal", "helper", "com"):
            self.assertIsNone(teamname.why_not(name), name)

    def test_a_name_that_is_no_plain_word(self):
        for name in ("", "../x", "a/b", "My Team", "Ops", "CON", "2nd", "-x", "a_b", "a.b",
                     "\u00fcber", "ops\n", "a" * 41):
            self.assertIn("begins with a letter", teamname.why_not(name) or "", repr(name))

    def test_a_folder_that_windows_cannot_have(self):
        for name in ("con", "aux", "com1", "nul"):
            self.assertIn("Windows", teamname.why_not(name))

    def test_the_words_of_memfor(self):
        self.assertEqual(sorted(teamname.RESERVED), sorted((
            "status", "setup", "loop", "resume", "settings", "approve", "doctor",
            "update", "uninstall", "version", "help")))
        for name in teamname.RESERVED:
            self.assertIn("command of memfor", teamname.why_not(name))


if __name__ == "__main__":
    unittest.main()
