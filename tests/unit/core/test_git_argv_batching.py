"""Task 57: a list of files must never outgrow a command line.

REPRODUCED, not supposed: a legacy KB with 14,000 tracked log files raised
`OSError: [Errno 7] Argument list too long` out of `kb-git commit`. A directory in the
ignore contract enumerates whatever the repository tracks beneath it, so that list has
no bound. The commit hands its names to git through the input, and the test asserts the
outcome.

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


@unittest.skipUnless(HAVE_GIT, "git not available")
class LargeLegacyMemoryTest(unittest.TestCase):
    """A large memory can be committed.

    The commit hands names to git through its input, so no list of files can be too
    long for a command line. Here the names alone are longer than that.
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
