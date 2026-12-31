"""`agentware_lib.ops.saver` in every place where a memory can lie.

A flat memory, a new repository, a linked worktree, a folder of a larger repository, a
folder behind a link. The save itself: `test_saver.py`.
"""

import os
import shutil
import unittest
from unittest import mock

from tests._paths import link_folder
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.core.paths as paths  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savewaits as savewaits  # noqa: E402


class PlacesOfAMemoryTest(SaverTestCase):

    def test_a_flat_memory(self):
        flat = self.folder("flat")
        gitenv.git(flat, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(flat, "learnings", "logs"))
        for name in ("MAIN.md", "index.json", "learnings/logs/keep.md"):
            self.write(os.path.join(flat, *name.split("/")), "x\n")
        self.assertEqual(self.told(saver.save(flat, None)), "")
        self.assertEqual(gitenv.names(flat, "ls-files", "-z"),
                         ["MAIN.md", "learnings/logs/keep.md"])

    def test_first_save_in_new_repository(self):
        """S2, its half on this computer: nothing was in git before."""
        new = self.folder("new")
        gitenv.git(new, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(new, "teams", "ops", "work"))
        self.write(os.path.join(new, "teams", "ops", "work", "a.md"), "x\n")
        answer = saver.save(new, "ops")
        self.assertEqual((self.told(answer), answer.state, answer.new), ("", "here", True))
        self.assertEqual(gitenv.names(new, "ls-files", "-z"), ["teams/ops/work/a.md"])

    def test_no_repository_is_no_failure(self):
        plain = self.folder("plain")
        os.makedirs(os.path.join(plain, "teams", "ops"))
        answer = saver.save(plain, "ops")
        self.assertEqual((answer.state, answer.failed, answer.commit),
                         ("here", False, None))
        self.assertIsNone(savewaits.waiting(plain, "ops"))
        # The sandboxes of the harnesses leave an empty one above it, or a stub.
        above = self.folder(".git")
        self.assertEqual(os.listdir(above), [])
        self.assertFalse(saver.save(plain, "ops").failed)
        self.folder(".git", "info")
        self.write(os.path.join(above, "config.worktree"), "")
        self.assertFalse(saver.save(plain, "ops").failed)
        for part in ("HEAD", "objects", "refs"):    # a repository that is damaged
            with self.subTest(part):
                self.write(os.path.join(above, part), "x")
                self.assertTrue(saver.save(plain, "ops").failed)
                os.unlink(os.path.join(above, part))
        self.folder("plain", ".git")        # here it is what is left of a repository
        self.assertTrue(saver.save(plain, "ops").failed)

    def test_a_memory_in_a_linked_worktree(self):
        there = os.path.join(self.tmp, "second")
        self.save("ops", self.note("ops", "first.md"))
        self.git("worktree", "add", "-q", "-b", "side", there)
        with open(os.path.join(there, "teams", "ops", "work", "b.md"), "w") as f:
            f.write("x\n")
        answer = saver.save(there, "ops")
        self.refused(answer, "branch side is open", "kept on branch main",
                     "open in the folder")
        # The person says so: then the worktree is where the memory goes on.
        self.git("switch", "-q", "-c", "other")
        gitenv.git(there, "switch", "-q", "main")
        self.assertEqual(self.told(saver.save(there, "ops")), "")
        self.assertIn("teams/ops/work/b.md", self.files("main"))

    def test_a_note_behind_a_link_stops_nobody(self):
        """`learnings` is a link to another folder: git cannot have what is written there,
        and all else goes. git gives no answer to a question about such a file."""
        shutil.rmtree(self.path("teams/ops/learnings"), ignore_errors=True)
        link_folder(self.folder("elsewhere"), self.path("teams/ops/learnings"))
        there, good = "teams/ops/learnings/b.md", self.note("ops", "a.md")
        self.write(self.path(there), "x\n")
        answer = saver.save(self.repo, "ops", wrote={there: b"x\n", good: b"x\n"})
        self.assertEqual((answer.state, answer.failed), ("folder", False), self.told(answer))
        self.assertIn(good, self.files("main"))
        self.assertIn("left out: %s: behind a link" % there, self.told(answer))

    def test_a_memory_in_a_subfolder_of_a_larger_repository(self):
        """Beside other work memfor commits its own files on the open branch."""
        big = self.folder("big")
        gitenv.git(big, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(big, "docs", "memory", "teams", "ops", "work"))
        os.makedirs(os.path.join(big, "src"))
        self.write(os.path.join(big, "src", "app.py"), "code\n")
        gitenv.git(big, "add", "-A")
        gitenv.git(big, "commit", "-q", "-m", "code")
        gitenv.git(big, "switch", "-q", "-c", "topic")
        self.write(os.path.join(big, "src", "app.py"), "code at work\n")
        note = os.path.join(big, "docs", "memory", "teams", "ops", "work", "a.md")
        self.write(note, "x\n")
        answer = saver.save(os.path.join(big, "docs", "memory"), "ops")
        self.assertEqual((self.told(answer), answer.state), ("", "here"))
        self.assertEqual(gitenv.names(big, "ls-tree", "-r", "-z", "--name-only", "topic"),
                         ["docs/memory/teams/ops/work/a.md", "src/app.py"])
        self.assertIn("M src/app.py", gitenv.line(big, "status", "--porcelain"))

    def test_a_flat_memory_at_the_top_of_a_code_project(self):
        """Neither what is open there nor what is staged goes into the commit."""
        big = self.folder("big")
        gitenv.git(big, "init", "-q", "-b", "main")
        for name in ("src/app.py", "src/new.py", "MAIN.md", "learnings/a.md"):
            os.makedirs(os.path.dirname(os.path.join(big, name)), exist_ok=True)
            self.write(os.path.join(big, name), "x\n")
        gitenv.git(big, "add", "src/app.py")
        gitenv.git(big, "commit", "-q", "-m", "code")
        self.write(os.path.join(big, "src", "app.py"), "at work\n")
        gitenv.git(big, "add", "src/new.py")
        answer = saver.save(big, None)
        self.assertEqual((self.told(answer), answer.state), ("", "here"))
        self.assertEqual(gitenv.names(big, "ls-tree", "-r", "-z", "--name-only", "main"),
                         ["MAIN.md", "learnings/a.md", "src/app.py"])
        self.assertEqual(gitenv.line(big, "status", "--porcelain").split("\n"),
                         ["M src/app.py", "A  src/new.py"])

    def test_the_repository_of_the_program_is_refused(self):
        note = self.note("ops", "a.md")
        with mock.patch.object(paths, "REPO_ROOT", self.repo):
            answer = self.save("ops", note)
        self.assertEqual((answer.state, answer.failed), ("refused", True))
        self.assertNotIn(note, self.files())


if __name__ == "__main__":
    unittest.main()
