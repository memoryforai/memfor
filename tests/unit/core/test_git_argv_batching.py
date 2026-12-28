"""Task 57: a list of files must never outgrow a command line.

REPRODUCED, not supposed: a legacy KB with 14,000 tracked log files raised
`OSError: [Errno 7] Argument list too long` out of `kb-git commit`. A directory in the
ignore contract enumerates whatever the repository tracks beneath it, so that list has
no bound. `git_pathspec_batches` splits one for a command line; the commit hands its
names to git through the input instead, and its test asserts the outcome.

Stdlib-only unittest; every scenario runs against a throwaway temp repo (R-LOC-03).
"""

import os
import shutil
import subprocess
import tempfile
import unittest

try:
    from tests._fixtures import load_cli
except ImportError:  # discover -s tests
    from _fixtures import load_cli


CLI = load_cli()

from agentware_lib.core import gitio
from agentware_lib.core.gitio import git_pathspec_batches


def _have_git():
    try:
        subprocess.run(["git", "--version"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
        return True
    except FileNotFoundError:
        return False


HAVE_GIT = _have_git()


def _git(cwd, *args, check=True):
    return subprocess.run(["git", "-C", cwd] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, check=check)


def _argv_bytes(paths):
    return sum(len(str(p).encode("utf-8")) + 1 for p in paths)


class PathspecBatchesTest(unittest.TestCase):
    """The batcher itself: budget respected, nothing dropped, nothing reordered."""

    def test_batching_empty_yields_nothing(self):
        self.assertEqual(list(git_pathspec_batches([])), [])

    def test_batching_small_list_is_a_single_batch(self):
        paths = ["a.md", "b.md", "c.md"]
        self.assertEqual(list(git_pathspec_batches(paths)), [paths])

    def test_batching_preserves_every_path_exactly_once_and_in_order(self):
        paths = ["logs/sessions/%04d.md" % i for i in range(5000)]
        batches = list(git_pathspec_batches(paths, max_bytes=4096))
        self.assertGreater(len(batches), 1, "budget did not force a split")
        flat = [p for b in batches for p in b]
        self.assertEqual(flat, paths, "batching lost, duplicated or reordered a path")

    def test_batching_every_batch_is_within_the_byte_budget(self):
        paths = ["logs/sessions/%04d.md" % i for i in range(5000)]
        for batch in git_pathspec_batches(paths, max_bytes=4096):
            self.assertLessEqual(_argv_bytes(batch), 4096,
                                 "batch exceeded its byte budget")

    def test_batching_respects_the_count_cap(self):
        paths = ["%d" % i for i in range(2500)]
        for batch in git_pathspec_batches(paths, max_bytes=10 ** 9, max_count=100):
            self.assertLessEqual(len(batch), 100)

    def test_batching_yields_an_over_long_path_alone_rather_than_dropping_it(self):
        # Silently skipping a path would leave a real file tracked forever, which
        # is a worse failure than handing the kernel one long argument.
        huge = "x" * 5000
        batches = list(git_pathspec_batches(["a.md", huge, "b.md"], max_bytes=100))
        flat = [p for b in batches for p in b]
        self.assertIn(huge, flat)
        self.assertEqual(flat, ["a.md", huge, "b.md"])
        self.assertIn([huge], batches, "the over-long path was not isolated")

    def test_batching_default_budget_leaves_headroom_under_arg_max(self):
        # The reproduction raised at ~1.30 MB. A default anywhere near the
        # platform ceiling would be a lock that passes and still breaks live.
        self.assertLessEqual(gitio.GIT_ARGV_BATCH_BYTES, 256 * 1024)


@unittest.skipUnless(HAVE_GIT, "git not available")
class LargeLegacyMemoryTest(unittest.TestCase):
    """The outcome the batches were made for: a large memory can be committed.

    The commit itself hands names to git through its input now, so no list of files
    can be too long for a command line. Here the names alone are longer than that.
    """

    COUNT, NAME = 6500, "logs/sessions/%05d-" + "x" * 190 + ".md"

    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="aw-argv-batch-")
        self.addCleanup(shutil.rmtree, self.repo, True)
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "user.email", "test@example.com")
        _git(self.repo, "config", "user.name", "Test")
        os.makedirs(os.path.join(self.repo, "learnings"))
        self.names = [self.NAME % i for i in range(self.COUNT)]
        self.assertGreater(_argv_bytes(self.names), 1 << 20)

    def _commit(self):
        from tests._fixtures import run_cli
        code, _out, err = run_cli(
            ["kb-git", "commit", "--path", self.repo], self.repo)
        self.assertEqual(code, 0, "commit failed on a large KB: %s" % err)
        return set(_git(self.repo, "ls-files").stdout.split("\n")) - {""}

    def _write(self, rels):
        for rel in rels:
            path = os.path.join(self.repo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("body\n")

    def test_commit_path_survives_a_large_legacy_run_state(self):
        self._write(self.names + ["learnings/a.md"])
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "legacy: run state tracked")
        self._write(["learnings/b.md"])
        self.assertEqual(self._commit(),
                         {"learnings/a.md", "learnings/b.md", ".gitignore"})
        for rel in self.names:
            self.assertTrue(os.path.isfile(os.path.join(self.repo, rel)), rel)

    def test_first_commit_takes_every_file_of_a_large_memory(self):
        notes = [name.replace("logs/sessions/", "learnings/") for name in self.names]
        self._write(notes)
        self.assertEqual(self._commit(), set(notes))


if __name__ == "__main__":
    unittest.main()
