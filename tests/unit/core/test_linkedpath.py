"""Tests of `agentware_lib.core.linkedpath`: a junction of Windows is a link too."""

from tests._paths import REPO_ROOT, link_folder, network_away

import os
import sys
import tempfile
import types
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.core.linkedpath as linkedpath  # noqa: E402


class HereTest(unittest.TestCase):

    def test_a_folder_that_has_been_removed(self):
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        with tempfile.TemporaryDirectory() as folder:
            gone = os.path.realpath(os.path.join(folder, "gone"))
            os.mkdir(gone)
            os.chdir(gone)
            self.assertEqual(linkedpath.here(), gone)
            with mock.patch.object(linkedpath.os, "getcwd", side_effect=FileNotFoundError(2, "")):
                self.assertIsNone(linkedpath.here())
            os.chdir(before)  # Windows removes no folder in which somebody stands


class IsLinkTest(unittest.TestCase):

    def test_what_is_one(self):
        with tempfile.TemporaryDirectory() as folder:
            there, link = os.path.join(folder, "there"), os.path.join(folder, "link")
            os.makedirs(there + "/inner")
            link_folder(there, link)        # on Windows a junction
            for path, want in ((there, False), (link, True), (link + "/inner", False),
                               (folder + "/nothing", False), ("a\0b", False)):
                self.assertEqual(linkedpath.is_link(path), want, path)
            os.rename(there, there + "-gone")
            self.assertTrue(linkedpath.is_link(link), "it leads nowhere now")
            os.rename(there + "-gone", there)

    def test_what_windows_says_of_a_junction(self):
        """And of a file that lies in a cloud, which is an ordinary one."""
        real = os.lstat(REPO_ROOT)
        for tag, want in ((0xA0000003, True), (0x9000001A, False), (0, False)):
            with mock.patch.object(linkedpath.os, "lstat", lambda _: types.SimpleNamespace(
                    st_mode=real.st_mode, st_reparse_tag=tag)):
                self.assertEqual(linkedpath.is_link("x"), want, hex(tag))


class WalkTest(unittest.TestCase):

    def test_it_goes_into_no_junction(self):
        """Python goes into one up to 3.11; here an ordinary folder stands for it."""
        with tempfile.TemporaryDirectory() as folder:
            for name in ("a/b", "his/deep"):
                os.makedirs(os.path.join(folder, name))
            for name in ("one.md", "a/b/two.md", "his/three.md", "his/deep/four.md"):
                open(os.path.join(folder, name), "w").close()
            is_link = linkedpath.is_link
            with mock.patch.object(linkedpath, "is_link",
                                   lambda p: os.path.basename(p) == "his" or is_link(p)):
                found = [(sorted(folders), files)
                         for _, folders, files in linkedpath.walk(folder)]
            self.assertEqual(found, [(["a"], ["one.md"]), (["b"], []), ([], ["two.md"])])

    def test_it_says_what_it_leaves_out(self):
        """Each link to a folder, before anything beside it is handed out; who hears it
        can end the walk. A link to a file is among the files, as with os.walk."""
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as his:
            os.makedirs(os.path.join(folder, "a"))
            places = [os.path.join(folder, *name) for name in (("a", "deep"), ("his",))]
            for place in places:
                link_folder(his, place)
            said = []
            for here, folders, _files in linkedpath.walk(folder, said.append):
                said.append((os.path.basename(here), folders[:]))
            self.assertEqual(said, [places[1], (os.path.basename(folder), ["a"]),
                                    places[0], ("a", [])])

            def refuse(_path):
                raise PermissionError
            with self.assertRaises(PermissionError):
                next(linkedpath.walk(folder, refuse))


class RealTest(unittest.TestCase):
    """Where does a path lead, if Windows cannot ask the network folder in it?"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = os.path.realpath(folder.name)
        self.there, self.link = os.path.join(self.top, "there"), os.path.join(self.top, "link")
        os.makedirs(os.path.join(self.there, "inner"))
        link_folder(self.there, self.link)

    def test_as_realpath_if_the_disk_answers(self):
        for path in (self.link, self.link + "/inner/../inner", self.top + "/no/such", "."):
            self.assertEqual(linkedpath.real(path), os.path.realpath(path))

    def test_a_link_above_still_counts(self):
        inner = os.path.join(self.there, "inner")
        with network_away(inner):
            for path in (self.link + "/inner", self.link + "/x/../inner/", inner):
                self.assertEqual(linkedpath.real(path), inner, path)
            self.assertEqual(linkedpath.real(self.link + "/inner/a/b"),
                             os.path.join(inner, "a", "b"))

    def test_as_it_is_written_if_all_is_away(self):
        drive = os.path.join(os.path.splitdrive(self.top)[0], os.sep)
        with network_away(drive):
            asked = os.path.realpath
            with mock.patch.object(os.path, "realpath", side_effect=asked) as counted:
                self.assertEqual(linkedpath.real(self.link + "/a/../b/c"),
                                 os.path.join(self.link, "b", "c"))
                self.assertEqual(counted.call_count, 2)     # each can take long
            self.assertEqual(linkedpath.real(drive), drive)

    def test_a_top_that_goes_away_meanwhile(self):
        """It answers once and then no more: an end all the same."""
        answers = [OSError(64, "away"), self.top]
        with mock.patch.object(os.path, "realpath",
                               side_effect=lambda _: self._next(answers)):
            self.assertEqual(linkedpath.real(self.there + "/a"),
                             os.path.join(self.there, "a"))

    @staticmethod
    def _next(answers):
        found = answers.pop(0) if answers else OSError(64, "away")
        if isinstance(found, OSError):
            raise found
        return found


if __name__ == "__main__":
    unittest.main()
