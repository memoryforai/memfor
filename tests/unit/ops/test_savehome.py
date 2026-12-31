"""Owning unit file for `agentware_lib.ops.savehome` (R-MOD-06).

A colleague has given the team another name, and it has come between the writing of a note
and its save. At each other step of a save: `tests/integration/test_renamed_team.py`.
"""

import os
import unittest

from tests.unit.ops._send_support import SendTestCase

import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.savehome as savehome  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402

OLD, NEW = "teams/ui/work/n.md", "teams/ux/work/n.md"


class RenamedTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        self.first_save()

    def he_renames(self, old="ui", new="ux"):
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        gitenv.git(self.his, "mv", "teams/" + old, "teams/" + new)
        gitenv.git(self.his, "commit", "-q", "-m", "%s is %s now" % (old, new))
        gitenv.git(self.his, "push", "-q")

    def news(self):
        """A person types it: git takes only what is in git to the new folder."""
        self.git("pull", "-q", "--no-rebase", "--no-edit")


class NameNowTest(RenamedTestCase):

    def test_the_id_that_git_had_there_says_it(self):
        self.assertEqual(savehome.name_now(self.clone, "ui"), "ui")
        self.he_renames()
        self.news()
        self.assertEqual(savehome.name_now(self.clone, "ui"), "ux")
        self.assertEqual(savehome.name_now(self.clone, "ux"), "ux")
        self.assertEqual(savehome.paths_now(self.clone, [OLD, "teams/ops/work/x.md", "a"]),
                         {OLD: NEW, "teams/ops/work/x.md": "teams/ops/work/x.md", "a": "a"})

    def test_twice_and_a_team_that_is_gone(self):
        self.he_renames()
        self.he_renames("ux", "uy")
        self.news()
        self.assertEqual(savehome.name_now(self.clone, "ui"), "uy")
        self.he({"teams/uy/" + name: None for name in (".team-id", "work/list.md")})
        self.news()
        self.assertIsNone(savehome.name_now(self.clone, "ui"))

    def test_a_folder_that_never_had_an_id_keeps_its_name(self):
        self.note("new", "n.md")
        self.assertEqual(savehome.name_now(self.clone, "new"), "new")

    def test_a_new_team_with_the_free_name_keeps_it(self):
        self.he_renames()
        self.news()
        self.note("ui", ".team-id", "id-another\n")
        self.assertEqual(savehome.name_now(self.clone, "ui"), "ui")


class BringTest(RenamedTestCase):

    def test_a_note_in_what_is_left_of_the_old_folder(self):
        self.he_renames()
        self.news()
        sent = self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertEqual((sent.state, self.there(NEW), self.there(OLD)),
                         ("sent", b"mine\n", None))
        self.assertEqual(self.told(self.saved),
                         "memfor: the folder teams/ui is teams/ux now, somebody has renamed "
                         "it. This went there.")
        self.assertEqual((self.saved.team, list(self.saved.wrote)), ("ux", [NEW]))
        self.assertIn(NEW, self.saved.came, "its lists have to be made anew")
        self.assertFalse(os.path.exists(self.path(OLD)))

    def test_the_note_is_there_already(self):
        """The news came with another save, which took the unsaved note along."""
        self.he_renames()
        self.note("ui", "n.md", "mine\n")
        self.send("ops")
        self.assertFalse(os.path.exists(self.path(OLD)))
        self.saved = saver.save(self.repo, "ui", wrote={OLD: b"mine\n"})
        self.assertEqual(self.send("ux", saved=self.saved).state, "sent")
        self.assertEqual((self.there(NEW), self.there(OLD)), (b"mine\n", None))

    def test_the_new_folder_holds_another_text(self):
        """His stands, mine lies on the shelf, and nothing is called sent."""
        self.he_renames()
        self.he({NEW: "his\n"})
        self.news()
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertEqual((self.there(NEW), self.there(OLD)), (b"his\n", None))
        self.assertEqual(len(self.kept("n.md")), 1)
        self.assertIn("n.md", self.told(self.saved))

    def test_the_team_is_gone(self):
        self.he({"teams/ui/" + name: None for name in (".team-id", "work/list.md")})
        self.news()
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertIsNone(self.there(OLD))
        self.assertEqual(len(self.kept("n.md")), 1)
        self.assertIn("somebody has taken the folder of these notes out", self.told(self.saved))


if __name__ == "__main__":
    unittest.main()
