"""Which index a git call works in: agentware_lib.ops.gitindex.

Run: python3 -m unittest tests.unit.ops.test_gitindex -v
"""

import threading

from tests.unit.ops._gitenv_support import GitTestCase, gitenv

import agentware_lib.ops.gitindex as gitindex  # noqa: E402


class InsteadTest(GitTestCase):

    def staged(self):
        return gitenv.names(self.repo, "ls-files", "-z")

    def test_only_in_there_and_only_in_this_folder(self):
        with gitindex.instead(self.repo, "/one"):
            self.assertEqual(gitindex.of(self.repo), "/one")
            self.assertIsNone(gitindex.of(self.repo + "/below"))
            self.assertIsNone(gitindex.of(None))
        self.assertIsNone(gitindex.of(self.repo))

    def test_it_ends_with_an_error_too(self):
        with self.assertRaises(ValueError), gitindex.instead(self.repo, "/one"):
            raise ValueError
        self.assertIsNone(gitindex.of(self.repo))

    def test_another_thread_reads_the_index_of_the_person(self):
        seen = []
        with gitindex.instead(self.repo, "/one"):
            other = threading.Thread(target=lambda: seen.append(gitindex.of(self.repo)))
            other.start()
            other.join()
        self.assertEqual(seen, [None])

    def test_git_works_in_it(self):
        self.write(self.repo + "/a.md", "a\n")
        before = self.staged()
        with gitindex.instead(self.repo, self.repo + "/.git/another"):
            gitenv.git(self.repo, "add", "a.md")
            self.assertIn("a.md", self.staged())
        self.assertEqual(self.staged(), before)
