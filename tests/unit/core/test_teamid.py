"""Owning unit file for `agentware_lib.core.teamid` (R-MOD-06)."""

import hashlib
import os
import unittest

from tests.unit.ops._gitenv_support import GitTestCase, gitenv

import agentware_lib.core.teamid as teamid  # noqa: E402


class ReadTest(GitTestCase):

    def test_the_first_line_is_the_id(self):
        folder = self.folder("ops")
        self.assertIsNone(teamid.read(folder), "a team without an id is no error")
        for text, want in (("abc123\n", "abc123"), ("abc\r\nmore\n", "abc"), ("\n", None),
                           ("  abc  ", "abc")):
            self.write(os.path.join(folder, teamid.FILE), text)
            self.assertEqual(teamid.read(folder), want, repr(text))

    def test_a_space_is_what_it_is_for_a_shell(self):
        """`scripts/aw-record` reads the same file, byte by byte."""
        for data, want in (("abc\u00a0\n".encode(), "abc\u00a0"),
                           ("\u0085\nabc\n".encode(), "\u0085"), (b"\t\v\f abc \r\n", "abc"),
                           (b"ab\xff\n", "ab\ufffd"), (b" \n\t\n", None), (b"", None)):
            self.assertEqual(teamid.first_line(data), want, data)

    def test_a_file_that_cannot_be_read_is_no_missing_id(self):
        os.makedirs(os.path.join(self.tmp, "ops", teamid.FILE))
        with self.assertRaises(OSError):
            teamid.read(os.path.join(self.tmp, "ops"))


class NewTest(unittest.TestCase):

    def test_every_new_team_gets_another_one(self):
        ids = {teamid.new() for _ in range(50)}
        self.assertEqual(len(ids), 50)
        for number in ids:
            self.assertRegex(number, r"^[0-9a-f]{20}$")
            self.assertEqual(len(number), teamid.LENGTH)


class CalculateTest(GitTestCase):

    def calculated(self, folder, name):
        first = gitenv.line(folder, "rev-list", "--max-parents=0", "HEAD").split()
        shallow = gitenv.line(folder, "rev-parse", "--is-shallow-repository") == "true"
        return teamid.calculate(first, name, shallow)

    def test_two_clones_calculate_the_same_id(self):
        for text in ("1", "2"):
            self.commit(text)
        second = os.path.join(self.tmp, "second")
        gitenv.git(self.tmp, "clone", "-q", self.slashes(self.repo), second)
        first = self.git_first()
        for name in ("ops", "\u00fcber"):
            want = hashlib.sha256(("%s/%s" % (first, name)).encode()).hexdigest()[:20]
            self.assertEqual(self.calculated(self.repo, name), want)
            self.assertEqual(self.calculated(second, name), want)
        self.assertNotEqual(self.calculated(second, "ops"), self.calculated(second, "ui"))

    def git_first(self):
        return gitenv.line(self.repo, "rev-list", "--max-parents=0", "HEAD")

    def test_a_shallow_clone_is_refused_with_the_line_that_completes_it(self):
        for text in ("1", "2"):
            self.commit(text)
        short = os.path.join(self.tmp, "short")
        gitenv.git(self.tmp, "clone", "-q", "--depth", "1",
                   "file://" + ("/" if os.name == "nt" else "") + self.slashes(self.repo),
                   short)
        with self.assertRaisesRegex(teamid.Shallow, "git fetch --unshallow"):
            self.calculated(short, "ops")
        gitenv.git(short, *teamid.COMPLETE[1:], "-q")
        self.assertEqual(self.calculated(short, "ops"), self.calculated(self.repo, "ops"))

    def test_nothing_in_git_yet(self):
        with self.assertRaises(ValueError):
            teamid.calculate([], "ops")


if __name__ == "__main__":
    unittest.main()
