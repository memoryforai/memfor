"""Owning unit file for `agentware_lib.features.dreamsteps.dreamgit` (R-MOD-06)."""

import os
import unittest

from tests.unit.features._dreamnight_support import NightTestCase, dreamgit


class OpenWorkTest(NightTestCase):

    def test_nothing_is_open(self):
        self.assertIsNone(dreamgit._dream_open_work(self.ops))
        self.put("teams/ops/list.md", "unsaved\n")
        self.assertIsNone(dreamgit._dream_open_work(self.ops))

    def test_a_rebase_is_named_in_one_line_and_not_ended(self):
        self.open_rebase()
        said = dreamgit._dream_open_work(self.ops)
        self.assertIn("rebase", said)
        self.assertNotIn("\n", said)
        self.assertNotRegex(said, r"--abort|reset|checkout")
        self.assertTrue(os.path.isdir(self.path(".git/rebase-merge")))

    def test_a_merge_counts_too(self):
        with open(self.path(".git/MERGE_HEAD"), "w", encoding="utf-8") as f:
            f.write(self.git("rev-parse", "HEAD") + "\n")
        self.assertIn("merge", dreamgit._dream_open_work(self.ops))

    def test_a_folder_without_git(self):
        self.assertIsNone(dreamgit._dream_open_work(self.folder("plain")))


class HeadAndWordsTest(NightTestCase):

    def test_the_commit_in_short(self):
        self.assertEqual(dreamgit._dream_short_head(self.ops),
                         self.git("rev-parse", "--short", "HEAD"))
        self.assertEqual(dreamgit._dream_short_head(self.folder("plain")), "?")

    def test_a_sentence_of_two_lines_is_one_entry(self):
        self.assertEqual(dreamgit._dream_said(["memfor: a\n      b", "c"]),
                         ["memfor: a b", "c"])


if __name__ == "__main__":
    unittest.main()
