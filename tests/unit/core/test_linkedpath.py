"""Tests of `agentware_lib.core.linkedpath`: a junction of Windows is a link too."""

from tests._paths import REPO_ROOT, link_folder

import os
import sys
import tempfile
import types
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.core.linkedpath as linkedpath  # noqa: E402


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
        """Python itself goes into one; here an ordinary folder stands for it."""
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
            places = [link_folder(his, os.path.join(folder, *name))
                      for name in (("a", "deep"), ("his",))]
            said = []
            for here, folders, _files in linkedpath.walk(folder, said.append):
                said.append((os.path.basename(here), folders[:]))
            self.assertEqual(said, [places[1], (os.path.basename(folder), ["a"]),
                                    places[0], ("a", [])])

            def refuse(_path):
                raise PermissionError
            with self.assertRaises(PermissionError):
                next(linkedpath.walk(folder, refuse))


if __name__ == "__main__":
    unittest.main()
