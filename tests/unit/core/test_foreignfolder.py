"""Owning unit file for `agentware_lib.core.foreignfolder` (R-MOD-06).

What git ignores in somebody's folder is not brought into the memory by a command.
"""

import os
import subprocess
import unittest
from unittest import mock

from tests._paths import link_folder
from tests.unit.ops._gitenv_support import GitTestCase

import agentware_lib.core.foreignfolder as foreignfolder  # noqa: E402


class FolderTestCase(GitTestCase):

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


class LookTest(FolderTestCase):

    def test_without_a_repository_all_of_it_goes(self):
        self.put("a.md", ".env", "deep/er/b.md")
        os.makedirs(os.path.join(self.there, "empty"))
        self.assertEqual(self.look(), ([".env", "a.md", "deep/er/b.md"], [], [],
                                       ["deep", "empty", "deep/er"]))

    def test_what_git_ignores_stays(self):
        self.git("", "init", "-q")
        self.write(os.path.join(self.there, ".gitignore"), ".env\nprivate/\n")
        self.put("one/a.md", "one/.env", "one/private/pay.md", "one/\u00e4 b.md")
        found = self.look("one")
        self.assertEqual((found.files, found.ignored),
                         (["a.md", "\u00e4 b.md"], [".env", "private/pay.md"]))

    def test_what_git_has_it_does_not_ignore(self):
        """Many keep the home folder in git with the line `*` and add what they want."""
        self.write(os.path.join(self.there, ".gitignore"), "*\n")
        self.put("one/a.md", "one/b.md", "one/inner/c.md", "one/inner/d.md")
        for at, name in (("", "one/a.md"), ("one/inner", "c.md")):
            self.git(at, "init", "-q")
            self.git(at, "add", "-f", name)
        found = self.look()
        self.assertEqual((found.files, found.ignored), (
            ["one/a.md", "one/inner/c.md"], [".gitignore", "one/b.md", "one/inner/d.md"]))

    def test_each_repository_is_asked_for_its_own_files(self):
        """And the `.git` of none of them comes along, a file of that name neither."""
        for at in ("", "inner"):
            os.makedirs(os.path.join(self.there, at), exist_ok=True)
            self.git(at, "init", "-q")
        self.write(os.path.join(self.there, "inner", ".gitignore"), "*.key\n")
        self.put("a.key", "inner/a.key", "inner/deep/b.key", "inner/c.md")
        self.put("module/x.md", "module/pay.md")
        self.write(os.path.join(self.there, "module", ".git"), "gitdir: ../nowhere\n")
        self.write(os.path.join(self.there, "module", ".gitignore"), "pay.md\n")
        found = self.look()
        self.assertEqual(found.files, ["a.key", "inner/.gitignore", "inner/c.md",
                                       "module/.gitignore", "module/x.md"])
        self.assertEqual(found.ignored, ["inner/a.key", "inner/deep/b.key", "module/pay.md"])

    def test_an_ignore_list_without_its_repository_counts(self):
        """A copied worktree, whose `.git` points nowhere, and a folder without one."""
        self.write(os.path.join(self.there, ".gitignore"), "pay.md\nmine/\n")
        self.put("a.md", "pay.md", "docs/b.md", "docs/pay.md", "docs/deep/pay.md", "mine/c.md")
        stay = ["docs/deep/pay.md", "docs/pay.md", "mine/c.md", "pay.md"]
        for text in (None, "gitdir: ../nowhere\n"):
            with self.subTest(text), mock.patch.dict(
                    os.environ, GIT_WORK_TREE=self.repo, GIT_INDEX_FILE="none"):
                if text:
                    self.write(os.path.join(self.there, ".git"), text)
                found = self.look()
                self.assertEqual((found.files, found.ignored),
                                 ([".gitignore", "a.md", "docs/b.md"], stay))
        self.assertEqual(self.look("docs").ignored, ["deep/pay.md", "pay.md"])
        self.assertEqual(self.look("mine").files, ["c.md"])

    def test_the_folder_itself_is_ignored(self):
        """Whoever names it has said something newer than this one line. All others count:
        those of the outer repository, of the person's list for all, and the inner ones."""
        self.git("", "init", "-q")
        home = self.home
        self.person("[core]\n\texcludesFile = %s/all\n" % self.slashes(home))
        self.put("work/mine/a.md", "work/mine/b.log", "work/mine/c.bak", "work/mine/d.tmp",
                 "work/mine/shop/pay.md", "work/mine/shop/e.md")
        self.git("work/mine/shop", "init", "-q")
        self.write(os.path.join(self.there, "work/mine/shop/.gitignore"), "/pay.md\n")
        self.write(os.path.join(self.there, ".git/info/exclude"), "*.log\n")
        lines = ("*\n", "/work/\n", "/work/mine\n", "mine/\n*\n", "work/*\n!nothing\n")
        for outer, everywhere in (*((line, "*.tmp\n") for line in lines),
                                  ("/work/mine/\n", "mine\n*.tmp\n*\n")):
            self.write(os.path.join(self.there, ".gitignore"), outer + "*.bak\n")
            self.write(home + "/all", everywhere)
            with self.subTest(outer=outer, everywhere=everywhere):
                found = self.look("work/mine")
                self.assertEqual(found.files, ["a.md", "shop/.gitignore", "shop/e.md"])
                self.assertEqual(found.ignored, ["b.log", "c.bak", "d.tmp", "shop/pay.md"])

    def test_a_link_that_leads_to_another_place(self):
        """Out of the folder, to an ignored file, to nothing, or to a folder. On Windows a
        person can make only the last one."""
        self.write(os.path.join(self.there, ".gitignore"), "private/\n*.key\n")
        self.put("private/pay.md", "docs/a.md", "docs/b.key", "docs/deep/c.md")
        docs = os.path.join(self.there, "docs")
        link_folder(os.path.join(self.there, "private"), docs + "/more")
        self.assertEqual(self.look("docs"), (
            ["a.md", "deep/c.md"], ["b.key"], ["more"], ["deep"]))
        for name, to in (("out.md", "../private/pay.md"), ("key.md", "b.key"),
                         ("in.md", "deep/c.md"), ("gone.md", "no.md")):
            if os.name != "nt":
                os.symlink(to, os.path.join(docs, name))
        if os.name != "nt":
            self.assertEqual(self.look("docs"), (
                ["a.md", "deep/c.md", "in.md"], ["b.key", "key.md"],
                ["gone.md", "more", "out.md"], ["deep"]))


class SettingsTest(FolderTestCase):
    """The attack of task 16, round 76: what git ignores by a setting and not by a list
    of the folder itself.
    """

    def setUp(self):
        super().setUp()
        self.git("", "init", "-q")
        self.put("docs/a.md", "docs/PAY.md")

    def stays(self):
        found = self.look("docs")
        self.assertEqual((found.files, found.ignored), (["a.md"], ["PAY.md"]))

    def test_a_link_to_the_folder_leads_into_the_project(self):
        self.write(os.path.join(self.there, ".gitignore"), "PAY.md\n")
        link = os.path.join(self.tmp, "link")
        link_folder(os.path.join(self.there, "docs"), link)
        self.assertEqual(foreignfolder.look(link).ignored, ["PAY.md"])

    def test_the_settings_of_the_project(self):
        self.write(os.path.join(self.there, ".gitignore"), "pay.md\n")
        self.git("", "config", "core.ignoreCase", "true")
        self.stays()
        self.git("", "config", "core.ignoreCase", "false")
        self.assertEqual(self.look("docs").ignored, [])
        self.write(os.path.join(self.there, "mine"), "PAY.md\n")
        self.git("", "config", "core.excludesFile", "mine")  # below the project
        self.stays()

    def test_a_list_that_a_variable_of_git_names(self):
        self.write(os.path.join(self.tmp, "list"), "PAY.md\n")
        settings = os.path.join(self.tmp, "settings")
        self.write(settings, "[core]\n\texcludesFile = %s/list\n" % self.slashes(self.tmp))
        with mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=settings):
            self.stays()

    def test_what_somebody_else_leaves_there(self):
        look = self.look().without(["docs/a.md"])
        self.assertEqual((look.files, look.ignored), (["docs/PAY.md"], ["docs/a.md"]))


class MoveTest(FolderTestCase):

    def test_what_is_ignored_stays_in_the_old_place(self):
        self.git("", "init", "-q")
        self.write(os.path.join(self.there, ".gitignore"), "/old/pay.md\n/old/LEDGER\n")
        self.put("old/a.md", "old/deep/b.md", "old/pay.md", "old/LEDGER")
        old, new = (os.path.join(self.there, name) for name in ("old", "new"))
        self.assertEqual(foreignfolder.move(old, new, ("LEDGER",)), ["pay.md"])
        self.assertEqual(self.look("new").files, ["LEDGER", "a.md", "deep/b.md"])
        self.assertEqual(sorted(n for _, _, names in os.walk(old) for n in names), ["pay.md"])

    def test_else_the_whole_folder_moves(self):
        self.put("old/a.md")
        old, new = (os.path.join(self.there, name) for name in ("old", "new"))
        self.assertEqual(foreignfolder.move(old, new, ()), [])
        self.assertFalse(os.path.exists(old))
        self.assertEqual(self.look("new").files, ["a.md"])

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
            self.put("deep/.gitignore")
            with self.assertRaises(foreignfolder.NoAnswer) as said:
                self.look()
            self.assertIn("no git here to read it", str(said.exception))
            os.makedirs(os.path.join(self.there, ".git"))
            with self.assertRaises(foreignfolder.NoAnswer):
                self.look("deep")


if __name__ == "__main__":
    unittest.main()
