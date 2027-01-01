"""Owning unit file for `agentware_lib.ops.savehome` (R-MOD-06).

A colleague has given the team another name, and it has come between the writing of a note
and its save. At each other step of a save: `tests/integration/test_renamed_team.py`.
"""

import os
import unittest

from tests.unit.ops._send_support import SendTestCase

import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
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

    def on_server(self):
        return gitenv.names(self.hub, "ls-tree", "-r", "-z", "--name-only", "main")

    def news(self):
        """A person types it: git takes only what is in git to the new folder."""
        self.git("pull", "-q", "--no-rebase", "--no-edit")


class NameNowTest(RenamedTestCase):

    def test_the_id_that_git_had_there_says_it(self):
        self.assertEqual(fetchedlook.name_now(self.clone, "ui"), "ui")
        self.he_renames()
        self.news()
        self.assertEqual(fetchedlook.name_now(self.clone, "ui"), "ux")
        self.assertEqual(fetchedlook.name_now(self.clone, "ux"), "ux")
        self.assertEqual(savehome.paths_now(self.clone, [OLD, "teams/ops/work/x.md", "a"]),
                         {OLD: NEW, "teams/ops/work/x.md": "teams/ops/work/x.md", "a": "a"})

    def test_twice_and_a_team_that_is_gone(self):
        self.he_renames()
        self.he_renames("ux", "uy")
        self.news()
        self.assertEqual(fetchedlook.name_now(self.clone, "ui"), "uy")
        self.he({"teams/uy/" + name: None for name in (".team-id", "work/list.md")})
        self.news()
        self.assertIsNone(fetchedlook.name_now(self.clone, "ui"))

    def test_a_folder_that_never_had_an_id_keeps_its_name(self):
        self.note("new", "n.md")
        self.assertEqual(fetchedlook.name_now(self.clone, "new"), "new")

    def test_a_new_team_with_the_free_name_keeps_it(self):
        self.he_renames()
        self.news()
        self.note("ui", ".team-id", "id-another\n")
        self.assertEqual(fetchedlook.name_now(self.clone, "ui"), "ui")

    def test_a_new_team_without_an_id_that_is_in_git_keeps_it(self):
        """An older memfor makes a team without one. Any file of it in the last commit counts,
        also one that an older memfor has saved into the old folder after the new name came."""
        for gone in (False, True):
            with self.subTest(gone=gone):
                if gone:
                    self.he({"teams/ux/" + name: None for name in (".team-id", "work/list.md")})
                else:
                    self.he_renames()
                    self.he({"teams/ui/MAIN.md": "the new ui\n"})
                self.news()
                self.assertEqual(fetchedlook.name_now(self.clone, "ui"), "ui")
                self.assertEqual(savehome.paths_now(self.clone, [OLD]), {OLD: OLD})


class NewTeamTest(RenamedTestCase):

    def test_its_notes_and_open_lines_stay_in_it(self):
        main = "teams/ui/MAIN.md"
        for gone in (False, True):
            with self.subTest(gone=gone):
                if gone:
                    self.he({"teams/ux/" + name: None for name in (".team-id", "work/list.md")})
                else:
                    self.he_renames()
                    self.he({main: "the new ui\n"})
                self.news()
                self.put(main, "the new ui\nmine, %s\n" % gone)
                name = "teams/ui/work/%s.md" % gone
                sent = self.saves("ui", self.note("ui", "%s.md" % gone, "mine\n"))
                self.assertEqual((sent.state, self.told(self.saved)), ("sent", ""))
                self.assertEqual((self.there(name), self.there(main)),
                                 (b"mine\n", b"the new ui\nmine, %s\n" % str(gone).encode()))
                self.assertFalse(any("mine" in str(self.there(f)) for f in self.on_server()
                                     if not f.startswith("teams/ui/")))


class PrivateTest(RenamedTestCase):
    """What was held back in the old folder goes from neither folder without a word of the
    person, though the list that named it has gone with the team or names only the old path."""

    def setUp(self):
        super().setUp()
        self.held = {}
        for how, place in (("exclude", ".git/info/exclude"), ("top", ".gitignore"),
                           ("global", ".git/my-list"), ("team", "teams/ui/.gitignore")):
            self.held[how] = "teams/ui/work/%s.md" % how
            line = "work/team.md" if how == "team" else "/" + self.held[how]
            with open(self.path(place), "a", encoding="utf-8") as f:
                f.write(line + "\n")
        self.git("config", "core.excludesFile", self.path(".git/my-list"))
        self.held["out"] = self.note("ui", "out.md", "private out\n")
        self.by_hand("the lists, and a file that goes out")
        self.git("rm", "-q", "--cached", self.held["out"])
        with open(self.path(".git/info/exclude"), "a", encoding="utf-8") as f:
            f.write("/%s\n" % self.held["out"])
        self.git("commit", "-q", "-m", "it is mine again")
        self.git("push", "-q")
        for how in ("exclude", "top", "global", "team"):
            self.put(self.held[how], "private %s\n" % how)
        self.assertSent(self.saves("ui", self.note("ui", "before.md")))
        with open(self.path(".git/info/attributes"), "a", encoding="utf-8") as f:
            f.write("/teams/ui/work/filter.md filter=lock\n")
        self.git("config", "filter.lock.clean", "sed s/private/locked/")
        self.git("config", "filter.lock.smudge", "sed s/locked/private/")
        self.held["filter"] = self.note("ui", "filter.md", "private filter\n")
        self.he_renames()

    def assertHeld(self):
        for name in self.on_server():
            self.assertNotIn(b"private", self.there(name) or b"", name)
        for how, name in self.held.items():
            self.assertEqual(self.read(name), b"private %s\n" % how.encode())

    def test_after_a_pull_by_hand(self):
        self.news()
        sent = self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertHeld()
        said = self.told(self.saved)
        self.assertIn("not saved, it lies in teams/ui still: teams/ui/work/", said)
        self.assertEqual(sent.state, "sent")
        self.assertSent(self.saves("ux", self.note("ux", "later.md")))
        self.assertHeld()

    def test_a_save_under_the_new_name_and_one_of_the_whole_memory(self):
        self.news()
        self.assertSent(self.saves("ux", self.note("ux", "later.md")))
        self.assertHeld()
        self.saves(None)
        self.assertHeld()
        self.assertIn("its team is teams/ux now", self.told(self.saved))
        self.git("add", self.held["team"])
        self.saves(None)
        self.assertEqual(self.there(self.held["team"]), b"private team\n",
                         "a person has said that it is for everybody")

    def test_the_whole_memory_when_the_team_is_gone(self):
        self.he({name: None for name in self.on_server() if name.startswith("teams/ux/")})
        self.news()
        self.saves(None)
        self.assertHeld()
        self.assertIn("its team is gone now", self.told(self.saved))

    def test_the_command_itself_has_written_one(self):
        """Then it goes along into the new folder, and waits there."""
        self.news()
        names = [self.held[how] for how in ("filter", "exclude", "top", "global", "out")]
        self.saves("ui", names[0])
        self.assertIn("the filter `lock` encrypted it", self.told(self.saved))
        self.saves("ui", *names[1:], self.note("ui", "n.md", "mine\n"))
        self.assertIn("git ignored it until its team got another name", self.told(self.saved))
        self.saves("ux", self.note("ux", "later.md"))
        for name in self.on_server():
            self.assertNotIn(b"private", self.there(name) or b"", name)
        for name in names:
            self.assertFalse(os.path.exists(self.path(name)), name)
            self.assertTrue(os.path.exists(self.path(name.replace("/ui/", "/ux/"))), name)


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
