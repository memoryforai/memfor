"""Tests of `agentware_lib.ops.codexrules`: one file of our own, tried before it counts.
That the real Codex keeps to it: `tests/integration/test_setup_harness.py`."""

from tests.unit.ops._start_support import StartTestCase

import json
import os
import sys
import unittest
from unittest import mock

import agentware_lib.core.paths as paths
import agentware_lib.ops.codexrules as codexrules
import agentware_lib.ops.harnessopts as harnessopts

WORDS = harnessopts.SAVING_WORDS


class RulesTest(StartTestCase):

    def setUp(self):
        super().setUp()
        self.mine = self.write(self.home + "/.codex/rules/default.rules",
                               '# mine\nprefix_rule(pattern=["ls"], decision="allow")')
        self.asked, self.answers = [], None
        run = mock.patch.object(codexrules, "_allows", self.allows)
        run.start()
        self.addCleanup(run.stop)

    def allows(self, trial, command, codex):
        """Codex, as it answers for a right file."""
        self.asked.append(command)
        with open(trial, encoding="utf-8") as f:
            self.assertEqual(f.read(), codexrules.text(WORDS))
        right = command[0] == "agentware"
        return right if self.answers is None else self.answers(command, right)

    def read(self, path):
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()

    def test_every_word_and_the_two_programs(self):
        lines = codexrules.text(WORDS).splitlines()
        rules = [ln for ln in lines if ln.startswith("prefix_rule")]
        self.assertEqual(len(rules), len(WORDS))
        self.assertIn('prefix_rule(pattern=["agentware", "index", "add"], decision="allow")',
                      rules)
        for name in ("agentware", "memfor"):
            place = os.path.join(paths.REPO_ROOT, "scripts", name)
            for endings in (("",), ("", ".cmd")):       # Windows opens the .cmd file
                with mock.patch.object(codexrules, "_ENDINGS", endings):
                    self.assertIn('host_executable(name="%s", paths=[%s])' % (name, ", ".join(
                        json.dumps(place + e, ensure_ascii=False) for e in endings)),
                        codexrules.text(WORDS).splitlines())
        # No word of ours that sends, asks or changes who may do what.
        for word in ("push", "kb-git", "team", "setup", "loop", "approve", "e2e"):
            self.assertNotIn('"%s"' % word, "".join(rules))

    def test_written_once_beside_the_rules_of_the_person(self):
        before = self.read(self.mine)
        self.assertFalse(codexrules.fits(WORDS))
        codexrules.write(WORDS, "codex")
        self.assertTrue(codexrules.fits(WORDS))
        about = os.stat(codexrules.path())
        codexrules.write(WORDS, "codex")
        again = os.stat(codexrules.path())
        self.assertEqual((about.st_ino, about.st_mtime_ns), (again.st_ino, again.st_mtime_ns))
        self.assertEqual(self.read(self.mine), before)
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.mine))),
                         ["default.rules", "memfor.rules"])
        self.assertEqual(len([c for c in self.asked if c[0] != "agentware"]), 6)

    def test_old_or_longer_does_not_fit(self):
        for other in (codexrules.text(WORDS[1:]), codexrules.text(WORDS) + "# more\n"):
            self.write(codexrules.path(), other)
            self.assertFalse(codexrules.fits(WORDS))
            self.assertFalse(codexrules.is_foreign())
            codexrules.write(WORDS, "codex")
            self.assertTrue(codexrules.fits(WORDS))
        with mock.patch.object(paths, "REPO_ROOT", "/another/engine"):
            self.assertFalse(codexrules.fits(WORDS))

    def test_a_file_of_somebody_else(self):
        self.assertFalse(codexrules.is_foreign())
        self.write(codexrules.path(), "# my own\n")
        self.assertTrue(codexrules.is_foreign())

    def test_what_codex_reads_in_another_way_does_not_count(self):
        self.write(codexrules.path(), "old\n")
        for wrong in ("agentware", "git", "memfor", None):
            def answers(command, right, wrong=wrong):
                name = command[0] if command[0] in ("agentware", "git", "memfor") else None
                return right is not (name == wrong)
            self.answers = answers
            with self.subTest(wrong=wrong), self.assertRaises(codexrules.NotTried):
                codexrules.write(WORDS, "codex")
            self.assertEqual(self.read(codexrules.path()), "old\n")
            self.assertEqual(sorted(os.listdir(os.path.dirname(self.mine))),
                             ["default.rules", "memfor.rules"])


class NoAnswerTest(StartTestCase):

    def test_a_codex_that_cannot_do_it(self):
        for program in (sys.executable, self.tmp + "/gone"):   # a Python knows no execpolicy
            with self.assertRaises(codexrules.NotTried) as caught:
                codexrules.write(WORDS, program)
            self.assertTrue(str(caught.exception))
            self.assertFalse(os.path.exists(codexrules.path()))


if __name__ == "__main__":
    unittest.main()
