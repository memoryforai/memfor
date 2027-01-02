"""Owning unit file for `agentware_lib.ops.savehome` (R-MOD-06).

A colleague has given the team another name, and it has come between the writing of a note
and its save. At each other step of a save: `tests/integration/test_renamed_team.py`.
"""

import os
import unittest
from unittest import mock

from tests.unit.ops._send_support import SendTestCase

import agentware_lib.core.kblayout as kblayout  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.savehidden as savehidden  # noqa: E402
import agentware_lib.ops.savehome as savehome  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.typedword as typedword  # noqa: E402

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
        with mock.patch.object(gitenv, "git", side_effect=AssertionError("asked for nothing")):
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

    def test_a_list_of_my_own_after_the_last_look(self):
        """memfor has looked, then the person commits a list by hand: only git's own log knows
        the state with that list."""
        self.saves("ui", self.note("ui", "before.md"))
        self.put("teams/ui/.gitignore", "work/mine.md\n")
        self.by_hand("my list")
        self.git("push", "-q")
        mine = self.note("ui", "mine.md", "private\n")
        self.he_renames()
        self.he({"teams/ui/.team-id": "id-another\n", "teams/ui/MAIN.md": "new\n"})
        self.news()
        for team in ("ops", "ui"):
            self.assertEqual(self.saves(team, self.note(team, "l.md", team)).state, "sent")
        self.assertNotIn(b"private\n", [self.there(name) for name in self.on_server()])
        self.assertEqual(self.read(mine), b"private\n")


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

    def assertHeld(self, team="ux"):
        """Nothing of it is on the server, and all of it lies here in this folder."""
        for name in self.on_server():
            self.assertNotIn(b"private", self.there(name) or b"", name)
        for how, name in self.held.items():
            self.assertEqual(self.read(name.replace("/ui/", "/%s/" % team)),
                             b"private %s\n" % how.encode())

    def why(self, how):
        """What `memfor status` says of this one, in the new folder."""
        name = "teams/ux/work/%s.md" % how
        return savehidden.Waits(self.clone).hold([name]).get(name)

    def test_after_a_pull_by_hand(self):
        """As if memfor had brought the new name. Whichever team saves first, and days later."""
        self.news()
        sent = self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertEqual(sent.state, "sent")
        self.assertHeld()
        self.assertIn("exclude.md and 4 more: git ignored it until its team got another name",
                      self.told(self.saved))
        self.assertIn("the filter `lock` encrypted it", self.why("filter"))
        for team in ("ux", "ops", None, "ux"):
            self.saves(team, *([self.note(team, "later.md", team)] if team else []))
            self.assertHeld()
        self.git("add", "teams/ux/work/exclude.md")
        self.saves(None)
        self.assertEqual(self.there("teams/ux/work/exclude.md"), b"private exclude\n",
                         "a person has said that it is for everybody")

    def test_a_save_of_another_team_comes_first(self):
        self.news()
        self.assertSent(self.saves("ops", self.note("ops", "later.md")))
        self.assertHeld()
        self.saves("ux", self.note("ux", "later.md"))
        self.assertHeld()

    def new_team(self, *first):
        """It has the free name: what lies there is from before it, and its own list names
        nothing of it."""
        for name, text in first:
            self.he({"teams/ui/" + name: text})
        self.news()
        self.still_held()

    def test_a_new_team_has_the_free_name(self):
        self.new_team((".team-id", "id-another\n"), ("MAIN.md", "the new ui\n"))

    def test_a_new_team_without_an_id_has_it(self):
        """An older memfor makes one like that."""
        self.new_team(("MAIN.md", "the new ui\n"))

    def test_a_new_team_of_which_only_a_list_is_in_git_has_it(self):
        self.new_team((".gitignore", "logs/\n"))

    def test_a_new_team_that_is_made_here_has_it(self):
        """Its id lies in the folder and is in no commit yet."""
        self.news()
        self.put("teams/ui/.team-id", "id-another\n")
        self.still_held()

    def test_a_pull_of_memfor_comes_between(self):
        """Each run begins with one. Then no look of memfor sees both changes at once."""
        self.news()
        self.he({"teams/ui/MAIN.md": "the new ui\n"})
        self.assertEqual(typedword.received(self.repo + "/teams/ops").went, True)
        self.assertTrue(os.path.exists(self.path("teams/ui/MAIN.md")))
        self.still_held()

    def test_memfor_has_not_saved_in_this_clone_yet(self):
        """It has no note of a last look. git's own log of the clone says what was open."""
        os.unlink(self.clone.own + savehidden._NOTE)
        self.new_team((".team-id", "id-another\n"), ("MAIN.md", "the new ui\n"))

    def test_the_team_was_deleted_and_not_renamed(self):
        self.he({name: None for name in self.on_server() if name.startswith("teams/ux/")})
        self.he({"teams/ui/MAIN.md": "the new ui\n"})
        self.news()
        self.still_held("ops", "ui", "ops", "ui")

    def test_an_old_state_was_looked_at_in_between(self):
        """Its lists do not name the files yet. The state before the pull counts too."""
        old = self.git("rev-parse", "HEAD~4")
        self.assertNotIn("teams/ui/work/top.md", self.git("show", old + ":.gitignore", ok=False))
        self.he({".gitignore": "", "teams/ux/.gitignore": ""})
        self.news()
        self.git("checkout", "-q", old)
        self.git("checkout", "-q", "main")
        for team in ("ux", "ops", "ux"):
            self.saves(team, self.note(team, "later.md", team))
            self.assertHeld()

    def test_git_keeps_no_log(self):
        """Then the last state that memfor has seen says it."""
        for log in ("HEAD", "refs/heads/main"):
            os.unlink(self.path(".git/logs/" + log))
        self.git("config", "core.logAllRefUpdates", "false")
        self.new_team((".team-id", "id-another\n"), ("MAIN.md", "the new ui\n"))

    def test_the_reason_is_true_in_the_folder_of_another_team(self):
        self.new_team(("MAIN.md", "the new ui\n"))
        waits = savehidden.Waits(self.clone)
        names = [self.held[how] for how in ("team", "filter")]
        said = waits.hold(names)
        self.assertIn("another team had this folder before, and an ignore list of then "
                      "names it, but none of today", said[names[0]])
        self.assertNotIn(names[1], said, "its filter names the folder still")

    def test_what_the_new_team_writes_itself_goes(self):
        """Also if a list of the team of before would have named it: what the command has
        made where no file was."""
        mine = self.held.pop("team")
        os.unlink(self.path(mine))
        self.he({"teams/ui/MAIN.md": "the new ui\n"})
        self.news()
        wholefile.write_whole(self.path(mine), "by a command\n")
        self.addCleanup(wholefile.begin)
        self.saves("ui", mine)
        self.assertEqual(self.there(mine), b"by a command\n")
        self.assertHeld("ui")

    def test_it_is_looked_at_once(self):
        """What a person writes there by hand after the first save is the new team's."""
        mine = self.held.pop("team")
        os.unlink(self.path(mine))
        self.new_team(("MAIN.md", "the new ui\n"))
        self.put(mine, "by hand, later\n")
        self.saves("ui")
        self.assertEqual(self.there(mine), b"by hand, later\n")
        self.assertHeld("ui")

    def test_the_history_was_made_anew(self):
        """After `git reset` to it nothing says that the folder was once a team's, but the log."""
        self.anew(".gitignore")
        self.git("fetch", "-q")
        self.git("reset", "-q", "--hard", "origin/main")
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertHeld("ui")

    def still_held(self, *teams):
        for team in teams or ("ops", "ui", "ux", "ui"):
            self.saves(team, self.note(team, "later.md", team))
            self.assertHeld("ui")
        self.assertEqual(self.there("teams/ui/work/later.md"), b"ui")

    def test_memfor_brings_one_name_and_a_pull_by_hand_the_next(self):
        """No commit that memfor has noted knows the folder in which the file lies then."""
        del self.held["filter"]  # it goes out encrypted, before the new name comes
        self.held["mine"] = self.note("ui", "mine.md", "private mine\n")
        self.by_hand("one more")
        self.git("rm", "-q", "--cached", self.held["mine"])
        self.git("commit", "-q", "-m", "this one is mine, and no list says so")
        self.saves("ui", self.note("ui", "n.md"))
        self.assertHeld()
        self.he_renames("ux", "uy")
        self.news()
        for team in ("ux", "uy", "ops", "uy"):
            self.saves(team, self.note(team, "later.md", team))
            self.assertHeld("uy")

    def gets_a_new_team(self, name, *teams):
        """They lie in `ux` by now; that team is `name` now, and a new one has `ux`. What held
        them back names the first folder only."""
        self.assertHeld()
        self.he_renames("ux", name)
        self.news()
        self.he({"teams/ux/.team-id": "id-another\n", "teams/ux/MAIN.md": "the new ux\n"})
        self.news()
        for team in teams:
            self.saves(team, self.note(team, "later.md", team))
            self.assertHeld()
        self.assertEqual(self.there("teams/ux/work/later.md"), b"ux")

    def test_their_second_folder_gets_a_new_team(self):
        self.news()
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.gets_a_new_team("uy", "ux", "uy", "ops", "ux")

    def test_the_old_name_comes_back_and_another_team_saves_first(self):
        self.news()
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.gets_a_new_team("ui", "ops", "ui", "ux", "ux")

    def test_memfor_has_brought_the_first_name_and_the_old_one_comes_back(self):
        """No look lies between the two: for the folder `ui` nothing has changed then."""
        del self.held["filter"]  # it goes out encrypted, before the new name comes
        self.held["mine"] = self.note("ui", "mine.md", "private mine\n")
        self.by_hand("one more")
        self.git("rm", "-q", "--cached", self.held["mine"])
        self.git("commit", "-q", "-m", "this one is mine, and no list says so")
        self.send("ops")
        self.gets_a_new_team("ui", "ux", "ui", "ops", "ux")

    def test_only_the_end_of_the_log_is_there(self):
        """git lets old rows go. The history says then which team had the folder, and what
        its list does not name goes."""
        self.news()
        log = self.path(".git/logs/HEAD")
        with open(log, encoding="utf-8") as f:
            last = f.readlines()[-1]
        with open(log, "w", encoding="utf-8", newline="\n") as f:
            f.write(last)
        os.unlink(self.clone.own + savehidden._NOTE)
        self.note("ui", "by-hand.md", "by hand\n")
        self.new_team((".team-id", "id-another\n"), ("MAIN.md", "the new ui\n"))
        self.assertEqual(self.there("teams/ui/work/by-hand.md"), b"by hand\n")

    def test_the_renaming_has_changed_the_lists_too(self):
        """Nobody sees any more that they named something: the state of before says it."""
        self.he({".gitignore": "", "teams/ux/.gitignore": ""})
        self.news()
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.saves("ux", self.note("ux", "later.md"))
        self.assertHeld()

    def staged(self, by_hand):
        """`git add -f` was for the old folder; whoever brings the new name."""
        self.git("add", "-f", self.held["exclude"])
        if by_hand:
            self.news()
        for team in ("ui", "ux", "ux"):
            self.saves(team, self.note(team, "n.md", team))
            self.assertHeld()

    def test_staged_with_force_and_a_pull_by_hand(self):
        self.staged(True)

    def test_staged_with_force_and_memfor_brings_the_name(self):
        del self.held["filter"]  # it goes out encrypted, before the new name comes
        self.staged(False)

    def test_taken_out_of_git_and_not_in_a_commit(self):
        """Git itself stops such a pull; the next save says how to end that."""
        self.git("rm", "-q", "--cached", "teams/ui/work/list.md")
        with self.assertRaises(gitenv.GitError):
            self.news()
        self.assertTrue(os.path.exists(self.path("teams/ui/work/list.md")))

    def test_nobody_knows_what_the_lists_said(self):
        """Without git's log. What the command itself has written goes, the rest waits."""
        self.news()
        self.note("ui", "by-hand.md", "by hand\n")
        for log in ("HEAD", "refs/heads/main"):
            os.unlink(self.path(".git/logs/" + log))
        self.saves("ui", self.note("ui", "n.md", "mine\n"))
        self.assertEqual((self.there(NEW), self.there("teams/ux/work/by-hand.md")),
                         (b"mine\n", None))
        self.assertIn("git's log of this clone does not say", self.why("by-hand"))
        self.assertHeld()

    def test_the_whole_memory_when_the_team_is_gone(self):
        self.he({name: None for name in self.on_server() if name.startswith("teams/ux/")})
        self.news()
        self.saves(None)
        self.assertHeld("ui")
        self.assertIn("its team is gone now", self.told(self.saved))

    def test_the_command_itself_has_written_one(self):
        """Then it goes along into the new folder, and waits there."""
        self.news()
        names = [self.held[how] for how in ("filter", "exclude", "top", "global", "out")]
        self.saves("ui", names[0])
        self.assertIn("the filter `lock` encrypted it", self.why("filter"))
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

    def test_what_was_there_before_the_pull_goes_too(self):
        """A note that was written by hand, whichever team saves first."""
        for team in ("ui", "ux", "ops", None):
            with self.subTest(team=team):
                name = "hand-%s.md" % team
                self.note("ui", name, "by hand\n")
                self.he_renames()
                self.news()
                self.saves(team, *([self.note(team, "a.md", "a\n")] if team else []))
                self.assertIn("What was not saved in teams/ui went there too: teams/ux/work/"
                              + name, self.told(self.saved))
                self.saves("ux", self.note("ux", "b.md", str(team)))
                self.assertEqual(self.there("teams/ux/work/" + name), b"by hand\n")
                self.assertEqual(os.path.lexists(self.path("teams/ui/work")), False)
                self.he_renames("ux", "ui")
                self.send("ops")

    def test_what_waits_is_not_told_as_gone_there(self):
        """It lies in the new folder, and the next line says why it is not in git."""
        self.put("teams/ui/.gitignore", "work/mine.md\n")
        self.by_hand("my list")
        self.git("push", "-q")
        self.note("ui", "mine.md", "private\n")
        self.he_renames()
        self.he({"teams/ux/.gitignore": ""})
        self.news()
        self.saves("ui", self.note("ui", "n.md", "x\n"))
        said = self.told(self.saved)
        self.assertNotIn("went there too", said)
        self.assertIn("teams/ux/work/mine.md: git ignored it until", said)

    def test_a_text_that_was_open_in_an_editor(self):
        """It is stored after the pull, under the old name and without the colleague's line."""
        place, new = "teams/ui/work/list.md", "teams/ux/work/list.md"
        old = self.read(place)
        self.he_renames()
        self.he({new: b"his\n" + old})
        self.news()
        self.put(place, old + b"mine\n")
        self.saves("ui", self.note("ui", "n.md", "x\n"))
        self.assertEqual(self.there(new), b"his\n" + old + b"mine\n")
        self.assertFalse(os.path.exists(self.path(place)))

    def test_another_text_under_the_name_of_an_old_one(self):
        """Somebody begins a new team with the old name by hand: its first page is no edit of
        the one that the others have, and deletes none of its lines."""
        self.by_hand_list = "".join("line %d\n" % n for n in range(9))
        self.put("teams/ui/MAIN.md", self.by_hand_list)
        self.assertSent(self.saves("ui", "teams/ui/MAIN.md"))
        self.he_renames()
        self.news()
        self.put("teams/ui/MAIN.md", "the new ui\n")
        self.saves("ui", self.note("ui", "n.md", "x\n"))
        self.assertEqual(self.there("teams/ux/MAIN.md"), self.by_hand_list.encode())
        self.assertEqual(len(self.kept("MAIN.md")), 1)

    def test_the_list_that_memfor_has_made_anew(self):
        """Its lines are no word of a person, and the one of the team stands."""
        self.put("teams/ui/.gitignore", "private/\n")
        self.by_hand("a list")
        self.git("push", "-q")
        self.he_renames()
        self.news()
        os.makedirs(self.path("teams/ui"), exist_ok=True)
        kblayout._ensure_kb_gitignore(self.path("teams/ui"))
        self.saves("ui", self.note("ui", "n.md", "x\n"))
        self.assertEqual(self.there("teams/ux/.gitignore"), b"private/\n")
        self.assertNotIn(".gitignore", self.told(self.saved))
        self.assertFalse(os.path.exists(self.path("teams/ui/.gitignore")))

    def test_two_names_in_a_row(self):
        """Each of them typed or brought by memfor."""
        for first, second in ((True, True), (True, False), (False, True)):
            with self.subTest(first=first, second=second):
                name = "%s-%s.md" % (first, second)
                self.note("ui", name, "x\n")
                self.he_renames()
                self.news() if first else self.send("ops")
                self.he_renames("ux", "uy")
                self.news() if second else self.send("ops")
                self.saves("ui", self.note("ui", "a-" + name, "x\n"))
                self.saves("uy", self.note("uy", "b.md", name))
                for one in (name, "a-" + name):
                    self.assertEqual(self.there("teams/uy/work/" + one), b"x\n")
                self.he_renames("uy", "ui")
                self.send("ops")

    def test_many_names_in_a_row_do_not_slow_a_save_down(self):
        """In each old folder stays what a computer makes for itself. Every save asked git
        about each of them, once more for each: after two minutes of new names nobody could
        save any more (tests/load/load_disturbed.py)."""
        def calls(*names):
            """Of a save in another team, after these new names."""
            nonlocal old
            for new in names:
                self.he_renames(old, new)
                self.saves("ops", self.note("ops", new + ".md"))
                for own in ("index.json", "learnings/index.md"):
                    self.put("teams/%s/%s" % (old, own))
                old = new
            seen, real, note = [], gitenv.git, self.note("ops", "last-%s.md" % old)
            with mock.patch.object(gitenv, "git", lambda *a, **k: (
                    seen.append(a), real(*a, **k))[1]):
                self.assertSent(self.saves("ops", note), note)
            return len(seen)

        old = "ui"
        few = calls("ux")
        self.assertEqual(calls("u3", "u4", "u5", "u6"), few)
        late = self.note("u4", "late.md")       # a note in one of them goes home all the same
        self.saves("ops", self.note("ops", "n.md"))
        self.assertEqual((self.read(late.replace("u4", "u6")), os.path.exists(self.path(late))),
                         (b"n\n", False))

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
