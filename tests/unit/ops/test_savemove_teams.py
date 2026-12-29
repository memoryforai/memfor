"""What the move of the folder does with the unsaved files of a team whose folder has
another name now, or none (`agentware_lib.ops.savemove`). The move itself:
`test_savemove.py`.
"""

import os
import unittest
from unittest import mock

from tests.unit.ops._merge_support import UI_LIST, MoveTestCase, tag

import agentware_lib.ops.savemove as savemove  # noqa: E402


class MovedTeamTest(MoveTestCase):

    def renamed(self, files=()):
        self.news(files, moves=[("teams/ui", "teams/ux")])

    def test_unsaved_files_follow_the_id(self):
        self.write(self.clone.common + "/info/exclude", "local.md\n")
        self.renamed()
        self.put("teams/ui/work/open.md", b"never saved\n")
        self.put("teams/ui/deep/down/x.md", b"x\n")
        self.put("teams/ui/work/local.md", b"ignored\n")
        self.put("teams/ui/logs/chat.jsonl", b"private\n")
        self.put("teams/ui/index.json", b"made here\n")
        self.assertIsNone(self.move())
        for name, want in (("work/open.md", b"never saved\n"), ("deep/down/x.md", b"x\n"),
                           ("work/local.md", b"ignored\n"), ("logs/chat.jsonl", b"private\n")):
            self.assertEqual(self.read("teams/ux/" + name), want)
            self.assertFalse(os.path.exists(self.path("teams/ui/" + name)), name)
        self.assertFalse(os.path.exists(self.path("teams/ui/deep")))
        # Each folder has a list of its own, which is made anew.
        self.assertFalse(os.path.exists(self.path("teams/ux/index.json")))
        self.assertEqual((self.notes, self.folders()), ([], []))

    def test_the_new_folder_has_the_same_name_already(self):
        """Nothing in common: theirs stands, mine lies on the shelf."""
        self.renamed({"teams/ux/work/open.md": b"his\n"})
        self.put("teams/ui/work/open.md", b"mine\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.read("teams/ux/work/open.md"), b"his\n")
        self.assertEqual(self.kept("teams/ui/work/open.md"), [b"mine\n"])
        self.assertIn("teams/ui/work/open.md: somebody changed the same line", self.told_aside)
        self.assertFalse(os.path.exists(self.path("teams/ui/work/open.md")))

    def test_a_file_that_cannot_follow_holds_nobody_up(self):
        """A file stands where its folder would go: its text lies aside, the move ends."""
        self.write(self.clone.common + "/info/exclude", "local.md\n")
        self.renamed({"teams/ux/drafts": b"a file now\n"})
        self.put("teams/ui/drafts/new.md", b"mine\n")
        self.put("teams/ui/drafts/local.md", b"ignored\n")
        self.assertIsNone(self.move())
        self.assertFalse(os.path.exists(self.clone.moving))
        self.assertEqual(self.kept("teams/ui/drafts/new.md"), [b"mine\n"])
        self.assertIn("teams/ui/drafts/new.md", self.told_aside)
        self.assertEqual(self.read("teams/ui/drafts/local.md"), b"ignored\n")
        self.assertIsNone(self.move())

    def test_a_file_that_may_not_be_moved_holds_nobody_up(self):
        self.renamed()
        self.put("teams/ui/work/open.md", b"mine\n")
        rename = os.rename

        def no(old, new):
            if old.endswith("open.md"):
                raise PermissionError(13, "Permission denied")
            rename(old, new)
        with mock.patch.object(savemove.filelock, "BUSY_WAITS", ()), \
                mock.patch.object(os, "rename", no):
            self.assertIsNone(self.move())
        self.assertFalse(os.path.exists(self.clone.moving))
        self.assertEqual(self.kept("teams/ui/work/open.md"), [b"mine\n"])

    def test_news_for_a_note_that_is_half_out_of_git(self):
        """`git rm --cached` was typed: nothing is written over the text here."""
        self.news({UI_LIST: tag(l1=" his")})
        self.git("rm", "-q", "--cached", UI_LIST)
        self.put(UI_LIST, b"private\n")
        self.assertIsNotNone(self.move())
        self.assertEqual(self.read(UI_LIST), b"private\n")

    def test_somebody_writes_there_meanwhile(self):
        """What is unsaved in the new folder is never joined away."""
        before = self.git("rev-parse", "main")
        self.renamed()
        self.assertIsNone(self.move())
        self.put("teams/ux/work/list.md", tag(l1=" typed"))
        self.put(UI_LIST, tag(l8=" open"))
        savemove.follow(self.clone, before, self.up,
                        lambda s, **p: self.assertEqual(s, "lost a conflict"))
        self.assertEqual(self.read("teams/ux/work/list.md"), tag(l1=" typed"))
        self.assertEqual(self.kept(UI_LIST), [tag(l8=" open")])

    def test_a_team_that_is_gone(self):
        self.write(self.clone.common + "/info/exclude", "local.md\n")
        self.there({f: None for f in self.files() if f.startswith("teams/ui/")})
        # .DS_Store is not ignored in this memory, and still nobody's text.
        for name in ("a.md", "b.md", "local.md", ".DS_Store"):
            self.put("teams/ui/" + name, name.encode())
        self.assertIsNone(self.move())
        self.assertEqual([(s, p["file"]) for s, p in self.notes],
                         [("team gone", ["teams/ui/a.md", "teams/ui/b.md"])])
        self.assertEqual(self.kept("teams/ui/b.md"), [b"b.md"])
        self.assertIn(os.sep + "id-ui" + os.sep, self.folders()[0])
        self.assertEqual(sorted(os.listdir(self.path("teams/ui"))),
                         [".DS_Store", ".index.lock", "local.md"])
        self.assertEqual(len(self.folders()), 1)

    def test_another_team_has_the_name_now(self):
        """The same note stands in both: what is open belongs to the old team."""
        self.there({"teams/ui/.team-id": b"id-other\n", UI_LIST: tag()},
                   moves=[("teams/ui", "teams/ux")])
        self.put(UI_LIST, tag(l1=" open"))
        self.assertIsNone(self.move())
        self.assertEqual(self.read("teams/ux/work/list.md"), tag(l1=" open"))
        self.assertEqual(self.read(UI_LIST), tag())
        self.assertEqual(self.git("status", "--porcelain", "-uno").split(),
                         ["M", "teams/ux/work/list.md"])

    def test_only_the_case_of_the_teams_name(self):
        """On some systems both are one folder. The text must be there in any case."""
        self.news(moves=[("teams/ui", "teams/tmp"), ("teams/tmp", "teams/UI")])
        self.put("teams/ui/work/open.md", b"open\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.read("teams/UI/work/open.md"), b"open\n")
        self.assertEqual(self.folders(), [])

    def test_a_second_time_it_changes_nothing(self):
        """After a kill it is done once more."""
        self.renamed()
        self.put("teams/ui/work/open.md", b"open\n")
        before = self.git("rev-parse", "main")
        self.assertIsNone(self.move())
        self.put("teams/ui/work/late.md", b"late\n")
        for _ in range(2):
            savemove.follow(self.clone, before, self.up, self.fail)
        self.assertEqual(self.read("teams/ux/work/open.md"), b"open\n")
        self.assertEqual(self.read("teams/ux/work/late.md"), b"late\n")


if __name__ == "__main__":
    unittest.main()
