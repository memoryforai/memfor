"""Tests of `agentware_lib.features.setupharness`: which program is there, and that it
is entered."""

from tests.unit.features._setup_support import SetupTestCase

import os
import unittest

import agentware_lib.features.setupharness as setupharness


class EnterTest(SetupTestCase):
    programs = ("claude", "codex")

    def test_the_first_one_becomes_the_default(self):
        self.assertEqual(sorted(setupharness.there()), ["claude", "codex"])
        setupharness.set_up("codex")
        setupharness.set_up("claude")
        data = self.data()
        self.assertEqual(data["default"], {"harness": "codex"})
        self.assertEqual(data["harnesses"]["claude"]["program"],
                         setupharness.there()["claude"])

    def test_a_program_that_is_not_there(self):
        os.unlink(self.program("codex"))
        with self.assertRaises(setupharness.Stop) as stop:
            setupharness.set_up("codex")
        self.assertIn("Codex is not on the PATH", str(stop.exception))
        self.assertFalse(os.path.exists(os.path.join(self.home, ".memfor")))


if __name__ == "__main__":
    unittest.main()
