"""Owning unit file for `agentware_lib.ops.formerly` (R-MOD-06).

Asked alone: which state was open here before a team got another name, and what its lists
said. What becomes of such a file in a save: `tests/unit/ops/test_savehome.py`.
"""

import os
import unittest

from tests.unit.ops.test_savehome import RenamedTestCase

import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.formerly as formerly  # noqa: E402

FOLDER = "teams/ui/"


class LeftTest(RenamedTestCase):

    def test_the_folders_without_an_id(self):
        self.assertEqual(formerly.left(self.clone), [])
        self.he_renames()
        self.note("ui", "n.md")
        self.note(".hidden", "n.md")
        self.put("teams/a file.md", "x\n")
        self.news()
        self.assertEqual(formerly.left(self.clone), ["ui"])


class LastStateTest(RenamedTestCase):

    def asked(self):
        return formerly.last_state(self.clone, FOLDER, fetchedlook.last_id(
            self.clone, FOLDER + ".team-id"))

    def test_the_commit_that_was_open(self):
        self.he_renames()
        before = self.git("rev-parse", "HEAD")
        self.news()
        self.assertEqual(self.asked(), before)
        # Saves since then, and a second name, change nothing of it.
        self.saves("ux", self.note("ux", "a.md"))
        self.he_renames("ux", "uy")
        self.news()
        self.assertEqual(self.asked(), before)

    def test_with_a_commit_of_my_own_it_is_mine(self):
        """Not the parent of the commit that renames: that one does not have it."""
        self.he_renames()
        self.note("ops", "own.md")
        self.by_hand("mine")
        mine = self.git("rev-parse", "HEAD")
        self.news()
        self.assertEqual(self.asked(), mine)

    def test_nobody_knows(self):
        self.he_renames()
        self.news()
        self.assertIsNone(formerly.last_state(self.clone, FOLDER, "id-of-nobody"))
        os.unlink(self.path(".git/logs/HEAD"))
        self.assertIsNotNone(self.asked(), "git reads the log of the branch then")
        os.unlink(self.path(".git/logs/refs/heads/main"))
        self.assertIsNone(self.asked())


class HeldBackTest(RenamedTestCase):

    def test_every_list_of_then_and_no_other(self):
        for place, text in ((".gitignore", "/teams/ui/work/top.md\n*.secret\n"),
                            (FOLDER + ".gitignore", "deep/\n"),
                            (FOLDER + "work/.gitignore", "near.md\n!open.secret\n"),
                            (FOLDER + ".gitattributes", "work/f*.md filter=lock\n")):
            self.put(place, text)
        self.by_hand("the lists")
        then = self.git("rev-parse", "HEAD")
        for place in (".gitignore", FOLDER + ".gitignore", FOLDER + "work/.gitignore",
                      FOLDER + ".gitattributes"):
            os.unlink(self.path(place))
        self.put(FOLDER + ".gitignore", "new.md\n")
        self.by_hand("other lists")
        self.put(".git/info/exclude", "/teams/ui/work/mine.md\n")
        files = {"top.md": "", "a.secret": "", "open.secret": None, "deep/x.md": "",
                 "near.md": "", "f1.md": "lock", "new.md": None, "mine.md": "", "n.md": None,
                 "with space\u00e9.md": None}
        before = self.git("status", "--porcelain")
        said = formerly.held_back(self.clone, then, [FOLDER + "work/" + f for f in files])
        self.assertEqual(said, {FOLDER + "work/" + f: how for f, how in files.items()
                                if how is not None})
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(formerly.held_back(self.clone, then, []), {})
        self.assertEqual([n for n in os.listdir(self.clone.memfor) if n.startswith("tmp-")], [])


if __name__ == "__main__":
    unittest.main()
