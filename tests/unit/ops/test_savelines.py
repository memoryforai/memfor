"""Owning unit file for `agentware_lib.ops.savelines` (R-MOD-06)."""

import unittest

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.ops.gitrules as gitrules  # noqa: E402
import agentware_lib.ops.savelines as savelines  # noqa: E402

TOP, TEAM = ".gitignore", "teams/ops/.gitignore"
IGNORE, ATTRIBUTES = gitrules.IGNORE, gitrules.ATTRIBUTES


class ListTest(unittest.TestCase):

    def test_one_further_down_comes_later(self):
        texts = {TEAM: b"!a.md\n", TOP: b"b\na.md\n", "teams/.gitignore": b"c\n",
                 ".gitattributes": b"* text\n"}
        self.assertEqual(savelines.rows(IGNORE, texts), [
            ["/**/b", "b", TOP], ["/**/a.md", "a.md", TOP],
            ["/teams/**/c", "c", "teams/.gitignore"],
            ["!/teams/ops/**/a.md", "!a.md", TEAM]])
        self.assertEqual([x[2] for x in savelines.rows(ATTRIBUTES, texts)], [ATTRIBUTES])

    def test_another_text_for_one_file(self):
        old = savelines.rows(IGNORE, {TOP: b"a\n", TEAM: b"b\n"})
        self.assertEqual([x[1] for x in savelines.with_text(IGNORE, old, TOP, b"c\nd\n")],
                         ["c", "d", "b"])
        self.assertEqual([x[1] for x in savelines.with_text(IGNORE, old, TEAM, None)], ["a"])

    def test_the_new_name_of_a_team(self):
        old = savelines.rows(IGNORE, {TOP: b"/teams/ops/x\ny\n"})
        self.assertEqual(savelines.renamed(old, {"teams/ops/": "teams/ux/"}), [
            ["/teams/ops/x", "/teams/ops/x", TOP], ["/teams/ux/x", None, TOP],
            ["/**/y", "y", TOP]])


class NewsTest(SaverTestCase):

    def step(self, text, name=TEAM):
        self.put(name, text)
        self.by_hand()
        return self.git("rev-parse", "HEAD")

    def news(self, before):
        return savelines.News(self.clone, before, self.clone.head())

    def test_every_text_on_the_way(self):
        """Also one that has come and gone between the two."""
        before = self.clone.head()
        for text in ("a\n", "a\nb\n", "c\n"):
            self.step(text)
        self.assertEqual({text for path, text in self.news(before).texts if path == TEAM},
                         {b"a\n", b"a\nb\n", b"c\n"})
        self.assertEqual(self.news(self.clone.head()).texts, [])
        self.assertEqual(self.news("1" * 40).texts, [])
        self.assertEqual(self.news(None).texts, [])

    def test_the_new_name_of_a_team(self):
        before = self.clone.head()
        self.git("mv", "teams/ops", "teams/ux")
        self.by_hand()
        self.assertEqual(self.news(before).names, {"teams/ops/": "teams/ux/"})

    def test_what_a_commit_by_hand_has_taken_out(self):
        """git's own log tells which commit was made here; memfor's own are none by hand,
        and a rebase makes his commits once more.
        """
        mine = self.note("ops", "mine.md")
        self.save("ops")
        start = self.clone.head()
        self.git("rm", "-q", mine)
        self.git("commit", "-q", "-m", "x")
        self.assertEqual(self.news(start).gone, [mine])
        his = self.clone.head()
        self.git("reset", "-q", "--hard", start)
        self.git("update-ref", "refs/heads/his", his)
        self.git("reflog", "expire", "--expire=now", "--all")
        self.git("merge", "-q", "--ff-only", "his")
        self.assertEqual(self.news(start).gone, [])
        self.git("reset", "-q", "--hard", start)
        self.note("ui", "n.md")
        self.by_hand()
        self.git("cherry-pick", his)
        self.assertEqual(self.news(start).gone, [mine])

    def test_the_first_commit_that_was_open_here(self):
        first = self.clone.head()
        self.step("a\n")
        self.assertEqual(savelines.oldest(self.clone), first)
        gitenv.git(self.tmp, "init", "-q", "-b", "main", "empty")
        self.assertIsNone(savelines.oldest(gitenv.Clone(self.tmp + "/empty")))


if __name__ == "__main__":
    unittest.main()
