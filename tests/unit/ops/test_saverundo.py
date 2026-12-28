"""Owning unit file for `agentware_lib.ops.saverundo` (R-MOD-06)."""

import os
import shutil
import subprocess
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase, plain_git

import agentware_lib.ops.saverundo as saverundo  # noqa: E402


class OpenedTest(SaverTestCase):
    """Whatever a person has open is seen, named and left alone."""

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "-c", "side")
        for text in ("side\n", "side 2\n"):
            self.put("teams/ui/list.md", text)
            self.by_hand(text)
        self.git("switch", "-q", "main")
        self.put("teams/ui/list.md", "main\n")
        self.by_hand("main")

    def test_every_kind_of_open_work(self):
        patch = plain_git(self.repo, "format-patch", "-2", "--stdout", "side").stdout
        with open(os.path.join(self.tmp, "p.mbox"), "wb") as f:
            f.write(patch)
        for work, words, end in (
                ("merge", ["merge", "side"], ["merge", "--abort"]),
                ("rebase", ["rebase", "side"], ["rebase", "--abort"]),
                ("rebase", ["rebase", "--apply", "side"], ["rebase", "--abort"]),
                ("cherry-pick", ["cherry-pick", "side"], ["cherry-pick", "--abort"]),
                ("revert", ["revert", "--no-edit", "side"], ["revert", "--abort"]),
                ("am", ["am", "-q", self.slashes(self.tmp) + "/p.mbox"],
                 ["am", "--abort"])):
            with self.subTest(words=words):
                self.assertIsNone(saverundo.opened(self.clone))
                self.assertNotEqual(plain_git(self.repo, *words).returncode, 0)
                work_ = saverundo.opened(self.clone)
                self.assertEqual(work_.work, work)
                self.assertIn("you have an open " + work, str(work_.refusal))
                self.assertEqual(saverundo.opened(self.clone).sign, work_.sign,
                                 "the same open work has the same sign")
                self.assertEqual(saverundo.stopped(self.clone).situation, "not in git")
                self.git(*end)
        self.assertIsNone(saverundo.stopped(self.clone))

    def test_a_list_of_commits_between_two_of_them(self):
        """After a commit by hand git keeps only its list of what is left."""
        for word, commits in (("cherry-pick", ["side~1", "side"]),
                              ("revert", ["side", "side~1"])):
            with self.subTest(word=word):
                plain_git(self.repo, word, *commits)
                self.put("teams/ui/list.md", word + "\n")
                self.by_hand(word)
                self.assertFalse(os.path.exists(self.clone.own + "/CHERRY_PICK_HEAD"))
                self.assertEqual(saverundo.opened(self.clone).work, word)
                self.git(word, "--quit")

    def test_three_clashes_that_leave_no_open_merge(self):
        """S23: git leaves both texts in a file and none of its signs."""
        base = self.git("rev-parse", "HEAD")
        for words in (["stash", "pop"], ["merge", "--squash", "side"],
                      ["pull", "-q", "--rebase", "--autostash", self.slashes(self.repo),
                       "main"]):
            with self.subTest(words=words):
                self.put("teams/ui/list.md", "open\n")
                if words[0] == "stash":
                    self.git("stash", "push", "-q", "-m", "test")
                    self.put("teams/ui/list.md", "since\n")
                    self.by_hand("since")
                elif words[0] == "merge":
                    self.by_hand("open")
                else:
                    self.git("switch", "-q", "-c", "behind", "-f", base + "~1")
                    self.put("teams/ui/list.md", "open\n")
                plain_git(self.repo, *words)
                found = saverundo.opened(self.clone)
                self.assertIsNone(found.work)
                self.assertEqual((found.refusal.situation, found.refusal.parts),
                                 ("a clash", {"clash": "teams/ui/list.md"}))
                self.git("reset", "-q", "--hard", base)
                self.git("switch", "-q", "main")
                self.git("reset", "-q", "--hard", base)

    def test_the_stop_changes_with_each_step(self):
        before = saverundo.stop(self.clone)
        plain_git(self.repo, "cherry-pick", "side~1", "side")
        first = saverundo.stop(self.clone)
        self.put("teams/ui/list.md", "solved\n")
        self.git("add", "-A")
        plain_git(self.repo, "-c", "core.editor=true", "cherry-pick", "--continue")
        second = saverundo.stop(self.clone)
        self.assertEqual(len({before, first, second}), 3)
        self.assertTrue(second.startswith(self.git("rev-parse", "HEAD")))

    def test_no_branch_is_open(self):
        self.git("switch", "-q", "--detach")
        self.assertIsNone(saverundo.opened(self.clone))
        self.assertIn("no branch is open", str(saverundo.stopped(self.clone)))


class LockFileTest(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.lock = self.clone.own + "/index.lock"

    def add(self):
        self.note("ops", "a.md")
        return saverundo.run(self.clone, "add", "-A")

    def test_the_lock_file_of_a_dead_git_goes(self):
        self.write(self.lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: False), \
                mock.patch.object(saverundo, "LEFT_OVER", 0):
            self.assertEqual(self.add().returncode, 0)
        self.assertFalse(os.path.exists(self.lock))

    def test_the_lock_file_of_a_git_at_work_stays(self):
        self.write(self.lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: True), \
                mock.patch.object(saverundo, "WAIT", 0.3), \
                mock.patch.object(saverundo, "LEFT_OVER", 0):
            done = self.add()
        self.assertTrue(saverundo.is_busy(done))
        self.assertTrue(os.path.exists(self.lock))
        self.assertIn("another git command is running", gitenv.why(done))

    def test_a_lock_file_that_goes_by_itself(self):
        self.write(self.lock, "")

        def alive(clone):
            os.unlink(self.lock)
            return True
        with mock.patch.object(saverundo, "living", alive), \
                mock.patch.object(saverundo, "LEFT_OVER", 0):
            self.assertEqual(self.add().returncode, 0)

    def test_a_git_that_lives_in_this_clone(self):
        child = subprocess.Popen([shutil.which("git"), "cat-file", "--batch"],
                                 cwd=self.path("teams/ops"), stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL)
        try:
            self.assertTrue(saverundo.living(self.clone))
        finally:
            child.communicate()
        if os.name != "nt":  # there every git.exe of the computer counts
            self.assertFalse(saverundo.living(self.clone))

    def test_another_failure_is_no_busy_git(self):
        done = saverundo.run(self.clone, "add", "no such file")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(saverundo.is_busy(done))


if __name__ == "__main__":
    unittest.main()
