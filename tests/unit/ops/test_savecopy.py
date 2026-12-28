"""Owning unit file for `agentware_lib.ops.savecopy` (R-MOD-06).

A stand-in takes the place of the shelf: what it is given is what would lie there.
"""

import unittest
from unittest import mock

from tests.unit.ops._saver_support import SaverTestCase, plain_git

import agentware_lib.ops.savecopy as savecopy  # noqa: E402
import agentware_lib.ops.saverundo as saverundo  # noqa: E402
import agentware_lib.ops.shelfcopy as shelfcopy  # noqa: E402

OPS = "teams/ops/"


def full(*_, **__):
    raise OSError(28, "No space left on device")


class MeanwhileTest(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "-c", "side")
        self.put("teams/ui/list.md", "side\n")
        self.by_hand("side")
        self.git("switch", "-q", "main")
        self.put("teams/ui/list.md", "main\n")
        self.by_hand("main")

    def meanwhile(self, *words):
        if words:
            plain_git(self.repo, *words)
        return savecopy.meanwhile(self.clone, "ops", OPS, saverundo.opened(self.clone))

    def test_the_shelf_gets_what_only_the_folder_has(self):
        plain_git(self.repo, "cherry-pick", "side")
        self.note("ops", "staged.md", "s\n")
        self.git("add", OPS + "staged.md")
        self.note("ops", "open.md", "o\n")
        self.note("ops", "film.mp4", "f\n")
        refusal, without = self.meanwhile()
        self.assertEqual((refusal.situation, refusal.parts),
                         ("open work", {"work": "cherry-pick", "shelf": "/shelf/1"}))
        self.assertEqual(without, [(OPS + "film.mp4", "type .mp4")])
        self.assertEqual(self.shelf[0]["files"],
                         {OPS + "staged.md": b"s\n", OPS + "open.md": b"o\n"})
        self.assertEqual(self.shelf[0]["settled"], [OPS + "staged.md"],
                         "git has the staged text and could still throw it away")
        self.assertEqual(self.shelf[0]["stop"], saverundo.stop(self.clone))

    def test_a_file_that_git_knows_is_copied_whatever_its_size(self):
        """`git merge --abort` puts back the old text of a known file, of a new one
        it knows nothing."""
        big = "x" * 300000
        self.note("ops", "list.md", big)
        self.note("ops", "new.md", big)
        _refusal, without = self.meanwhile("merge", "side")
        self.assertEqual(self.shelf[0]["files"], {OPS + "list.md": big.encode()})
        self.assertEqual(without, [(OPS + "new.md", "larger than 256 KiB")])

    def test_nothing_written_makes_no_copy(self):
        refusal, without = self.meanwhile("merge", "side")
        self.assertEqual((refusal.situation, without, self.shelf), ("not in git", [], []))

    def test_a_clash_without_open_work(self):
        self.put(OPS + "list.md", "mine\n")
        refusal, _without = self.meanwhile("merge", "--squash", "side")
        self.assertEqual((refusal.situation, refusal.parts), (
            "a clash, copy", {"clash": "teams/ui/list.md", "shelf": "/shelf/1"}))
        self.assertEqual(self.shelf[0]["work"], "clash")

    def test_a_shelf_that_fails_is_told_for_every_file(self):
        note = self.note("ops", "n.md")
        with mock.patch.object(shelfcopy, "copy", full):
            refusal, without = self.meanwhile("merge", "side")
        self.assertEqual((refusal.situation, without),
                         ("not in git", [(note, "No space left on device")]))


class LandedTest(SaverTestCase):

    def test_only_what_the_memorys_branch_does_not_have(self):
        before = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "-c", "topic")
        new, known = self.note("ops", "n.md", "mine\n"), OPS + "list.md"
        self.by_hand("the save landed here")
        refusal, without = savecopy.landed(self.clone, "ops", "refs/heads/main",
                                           before, [new, known])
        self.assertEqual((refusal.situation, refusal.parts), (
            "just opened", {"open": "topic", "branch": "main", "shelf": "/shelf/1"}))
        self.assertEqual((self.shelf[0]["files"], without), ({new: b"mine\n"}, []))
        self.assertEqual(savecopy.landed(self.clone, "ops", "refs/heads/main", before,
                                         [known]), (None, []))

    def test_without_any_open_branch(self):
        before = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "--detach")
        new = self.note("ops", "n.md", "mine\n")
        self.by_hand()
        refusal, _without = savecopy.landed(self.clone, "ops", "refs/heads/main",
                                            before, [new])
        self.assertEqual(refusal.situation, "just opened, no branch")

    def test_a_shelf_that_fails_hides_no_other_branch(self):
        before = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "-c", "topic")
        new = self.note("ops", "n.md", "mine\n")
        self.by_hand()
        with mock.patch.object(shelfcopy, "copy", full):
            refusal, without = savecopy.landed(self.clone, "ops", "refs/heads/main",
                                               before, [new])
        self.assertEqual((refusal.situation, without),
                         ("other branch", [(new, "No space left on device")]))


if __name__ == "__main__":
    unittest.main()
