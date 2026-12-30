"""Owning unit file for `agentware_lib.core.foreignfolder` (R-MOD-06).

What git ignores in somebody's folder is not brought into the memory by a command.
"""

import os
import subprocess
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import GitTestCase

import agentware_lib.core.foreignfolder as foreignfolder  # noqa: E402


class LookTest(GitTestCase):

    def setUp(self):
        super().setUp()
        self.there = self.folder("there")

    def put(self, *names):
        for name in names:
            path = os.path.join(self.there, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.write(path, "x\n")

    def git(self, at="", *words):
        subprocess.run(["git", "-C", os.path.join(self.there, at), *words], check=True,
                       stdout=subprocess.DEVNULL)

    def look(self, below=""):
        return foreignfolder.look(os.path.join(self.there, below) if below else self.there)

    def test_without_a_repository_all_of_it_goes(self):
        self.put("a.md", ".env", "deep/er/b.md")
        os.makedirs(os.path.join(self.there, "empty"))
        self.assertEqual(self.look(), ([".env", "a.md", "deep/er/b.md"], [],
                                       ["deep", "deep/er", "empty"], False))

    def test_what_git_ignores_stays(self):
        self.git("", "init", "-q")
        self.write(os.path.join(self.there, ".gitignore"), ".env\nprivate/\n")
        self.put("one/a.md", "one/.env", "one/private/pay.md", "one/\u00e4 b.md")
        found = self.look("one")
        self.assertEqual((found.files, found.ignored),
                         (["a.md", "\u00e4 b.md"], [".env", "private/pay.md"]))
        self.assertFalse(found.itself)

    def test_each_repository_is_asked_for_its_own_files(self):
        """And the `.git` of none of them comes along, a file of that name neither."""
        for at in ("", "inner"):
            os.makedirs(os.path.join(self.there, at), exist_ok=True)
            self.git(at, "init", "-q")
        self.write(os.path.join(self.there, "inner", ".gitignore"), "*.key\n")
        self.put("a.key", "inner/a.key", "inner/deep/b.key", "inner/c.md")
        self.put("module/x.md")
        self.write(os.path.join(self.there, "module", ".git"), "gitdir: ../nowhere\n")
        found = self.look()
        self.assertEqual(found.files, ["a.key", "inner/.gitignore", "inner/c.md", "module/x.md"])
        self.assertEqual(found.ignored, ["inner/a.key", "inner/deep/b.key"])

    def test_the_folder_itself_is_ignored(self):
        self.git("", "init", "-q")
        self.write(os.path.join(self.there, ".gitignore"), "mine/\n")
        self.put("mine/a.md")
        found = self.look("mine")
        self.assertEqual((found.files, found.ignored, found.itself), ([], ["a.md"], True))

    def test_the_variables_of_another_repository_do_not_count(self):
        """memfor can be called by a hook: git has named its own repository there."""
        self.git("", "init", "-q")
        self.write(os.path.join(self.there, ".gitignore"), "*.key\n")
        self.put("a.key")
        with mock.patch.dict(os.environ, GIT_DIR=os.path.join(self.repo, ".git")):
            self.assertEqual(self.look().ignored, ["a.key"])

    def test_no_answer_is_no_yes(self):
        self.git("", "init", "-q")
        self.put("a.md")
        self.write(os.path.join(self.there, ".git", "config"), "[broken\n")
        with self.assertRaises(foreignfolder.NoAnswer) as said:
            self.look()
        self.assertIn("git does not say what it ignores", str(said.exception))

    def test_a_computer_without_git(self):
        self.put("a.md")
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(self.look().files, ["a.md"])


if __name__ == "__main__":
    unittest.main()
