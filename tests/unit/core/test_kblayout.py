"""Owning unit file for `agentware_lib.core.kblayout` (R-MOD-06): is a memory one without
teams, and the lines that its `.gitignore` needs.
"""

from tests._paths import REPO_ROOT

import os
import shutil
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.kblayout as kblayout  # noqa: E402


class LayoutTestCase(unittest.TestCase):

    def setUp(self):
        box = tempfile.TemporaryDirectory(prefix="aw-layout-")
        self.addCleanup(box.cleanup)
        self.folder = box.name

    def put(self, name, data=b""):
        path = os.path.join(self.folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


class FlatTest(LayoutTestCase):
    """The attack of task 16, round 84: a folder `teams` in the memory of one person."""

    def test_without_a_folder_for_teams(self):
        self.assertTrue(kblayout.flat(self.folder))
        self.put("MAIN.md")
        self.assertTrue(kblayout.flat(self.folder))

    def test_a_folder_of_that_name_makes_no_teams(self):
        for mark in ("MAIN.md", ".initialized"):
            self.put(mark)
            os.makedirs(os.path.join(self.folder, "teams"), exist_ok=True)
            self.assertTrue(kblayout.flat(self.folder))
            self.put("teams/arsenal.md")
            for name in ("players.md", "MAIN.md", "learnings/a.md", "projects/b.md", "work/c.md"):
                self.put("teams/arsenal/" + name)  # round 96: notes about a team
            self.assertTrue(kblayout.flat(self.folder))
            os.unlink(os.path.join(self.folder, mark))
            self.assertFalse(kblayout.flat(self.folder))  # nothing says that it is one

    def test_with_real_teams(self):
        for sign in ("teams/registry.json", "teams/ops/.team-id", "teams/ops/.initialized"):
            self.put("MAIN.md")
            self.put(sign)
            with self.subTest(sign):
                self.assertFalse(kblayout.flat(self.folder))
            shutil.rmtree(os.path.join(self.folder, "teams"))
            os.makedirs(os.path.join(self.folder, "teams", "arsenal"))
            self.assertTrue(kblayout.flat(self.folder))

    def test_an_older_one_in_which_somebody_works_for_a_team(self):
        """Nothing in its folders shows the teams: whoever names one of them does."""
        self.put("MAIN.md")
        self.put("teams/ops/MAIN.md")
        self.assertTrue(kblayout.flat(self.folder))
        self.addCleanup(kblayout._WITH_TEAMS.clear)
        kblayout.has_teams(self.folder + os.sep)
        self.assertFalse(kblayout.flat(self.folder))
        self.assertTrue(kblayout.flat(os.path.join(self.folder, "teams", "ops")))


class GitignoreTest(LayoutTestCase):

    def lines(self):
        with open(os.path.join(self.folder, ".gitignore"), "rb") as f:
            return f.read()

    def test_a_new_one_and_one_that_has_all(self):
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "created")
        before = self.lines()
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "kept")
        self.assertEqual(self.lines(), before)

    def test_a_letter_of_an_old_encoding_stays_as_it_is(self):
        """The attack of task 16, round 84: every command of the night ended there."""
        mine = "# für Entwürfe\r\nlogs/\r\n".encode("cp1252")
        self.put(".gitignore", mine)
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "appended")
        self.assertTrue(self.lines().startswith(mine))
        self.assertIn(b"\n.index.lock\n", self.lines())
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "kept")


if __name__ == "__main__":
    unittest.main()
