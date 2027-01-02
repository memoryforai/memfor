"""Owning unit file for `agentware_lib.ops.savemove` (R-MOD-06): the folder follows to a
commit, all of it or nothing, and no unsaved text is ever touched. A team that has another
folder now: `test_savemove_teams.py`.
"""

import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from tests._paths import REPO_ROOT
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._merge_support import LIST, NEW, UI_LIST, MoveTestCase, tag
from tests.unit.ops._saver_support import At, Watch
from tests.unit.ops._send_support import SendTestCase

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.knowledge.index.indexlock as indexlock  # noqa: E402
import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402
import agentware_lib.ops.saveindex as saveindex  # noqa: E402
import agentware_lib.ops.savemove as savemove  # noqa: E402


def held_elsewhere(test, folder):
    """Another process holds the lock of this folder's writers -> what ends it."""
    code = ("import sys, time; sys.path.insert(0, %r)\n"
            "import agentware_lib.knowledge.index.indexlock as lock\n"
            "with lock._index_lock(%r):\n"
            "    print('held', flush=True); time.sleep(600)\n"
            % (os.path.join(REPO_ROOT, "scripts"), test.path(folder)))
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)

    def end():
        child.kill()
        child.wait()
        child.stdout.close()

    test.addCleanup(end)
    test.assertEqual(child.stdout.readline().strip(), b"held")
    return end


class NewsTest(MoveTestCase):

    def test_the_news_arrive(self):
        self.news({LIST: tag(l1=" b"), UI_LIST: None})
        self.assertIsNone(self.move())
        self.assertThere(NEW, LIST)
        self.assertFalse(os.path.exists(self.path(UI_LIST)))
        self.assertIsNone(self.move(), "a second time there is nothing to do")

    def test_the_index_is_never_behind_the_branch(self):
        """Else the news look deleted, and the person's next commit deletes them for all."""
        self.news({LIST: tag(l1=" b")})
        look = (b"#!/bin/sh\n[ $1 != committed ] || (unset GIT_INDEX_FILE; git diff --cached "
                b"--name-only) >> \"$MEMFOR_INDEX.seen\"\n")
        with mock.patch.object(saveindex, "_HOOK", look + saveindex._HOOK), \
                Watch(self.repo) as gone:
            self.assertIsNone(self.move())
        self.assertEqual((gone, self.read(".git/index.seen")), (set(), b""))
        self.assertThere(NEW, LIST)

    def test_a_git_that_does_not_know_this_hook(self):
        """Before 2.28: then the index comes right after the move."""
        self.news({LIST: tag(l1=" b")})
        with mock.patch.object(saveindex, "_HOOK", b"#!/bin/sh\nexit 0\n"):
            self.assertIsNone(self.move())
        self.assertThere(NEW, LIST)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_an_older_state_moves_nothing(self):
        self.mine({LIST: tag(l1=" a")})
        self.assertIsNone(self.move(self.base))
        self.assertEqual(self.git("rev-parse", "main"), self.ours)

    def test_somebody_has_committed_meanwhile(self):
        self.news()
        self.mine({LIST: tag(l1=" a")})
        self.assertIs(self.move(), savemove.AGAIN)

    def test_a_person_has_opened_another_branch_at_this_moment(self):
        self.news()
        self.git("switch", "-q", "-c", "other")
        for branch, moves in (("refs/heads/main", False), ("refs/heads/other", True)):
            how = dict(branch=branch)
            if moves:
                self.assertIsNone(savemove.move(self.clone, self.up, "ops", self.fail, **how))
            else:
                with self.assertRaises(gitenv.NotYet) as said:
                    savemove.move(self.clone, self.up, "ops", self.fail, **how)
                self.assertIn("another branch was opened", str(said.exception))

    def test_a_program_that_leaves_the_branch_in_the_middle(self):
        """The attack of task 16, round 75: "memfor itself has failed". git's own words wait
        for the index, so only a program that writes HEAD by itself comes in between.
        """
        self.news()
        with At(lambda: self.put(".git/HEAD", self.git("rev-parse", "HEAD") + "\n"),
                before=lambda words: "diff" in words):
            self.assertIsNone(self.move())
        self.assertEqual(self.read(NEW), b"his\n")

    def test_a_missing_file_holds_nothing_up(self):
        self.news({UI_LIST: tag(l8=" b")})
        os.unlink(self.path(UI_LIST))
        self.assertIsNone(self.move())
        self.assertThere(NEW, UI_LIST)

    def test_an_open_file_that_nobody_else_has_changed(self):
        self.news()
        self.put(UI_LIST, b"open\n")
        self.git("add", "-A")
        self.put("teams/ui/work/new.md", b"new\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.read(UI_LIST), b"open\n")
        self.assertEqual(self.read("teams/ui/work/new.md"), b"new\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), UI_LIST)

    def test_an_empty_clone(self):
        self.news()
        self.git("switch", "-q", "--orphan", "empty")
        self.git("branch", "-q", "-D", "main")
        self.git("branch", "-q", "-m", "main")
        self.put(NEW, b"mine\n")
        self.assertIn("%s lies in the way here" % NEW, self.move())
        self.assertEqual(self.read(NEW), b"mine\n")
        self.assertIsNone(self.clone.head())
        os.unlink(self.path(NEW))
        self.assertIsNone(self.move())
        self.assertThere(NEW, LIST)

    def test_only_the_case_of_a_name_changes(self):
        self.there({}, moves=[(LIST, "teams/ops/tmp"), ("teams/ops/tmp",
                                                        "teams/ops/work/List.md")])
        self.assertIsNone(self.move())
        self.assertThere()
        self.assertIn("List.md", os.listdir(self.path("teams/ops/work")))
        self.assertNotIn("list.md", os.listdir(self.path("teams/ops/work")))

    def test_a_folder_becomes_a_file(self):
        self.both({"teams/ops/old/plan.md": b"p\n"})
        self.there({"teams/ops/old/plan.md": None, "teams/ops/old": b"moved\n"})
        self.assertIsNone(self.move())
        self.assertThere("teams/ops/old")

    def test_a_pushed_link_is_a_text_file(self):
        outside = self.folder("outside")
        self.write(os.path.join(outside, "notes.md"), "at home\n")
        self.both({"teams/ops/p/notes.md": tag()})
        self.there({"teams/ops/p/notes.md": None}, links={
            "teams/ops/in.md": "list.md", "teams/ops/p": outside})
        self.assertIsNone(self.move())
        for name, target in (("in.md", "list.md"), ("p", outside)):
            name = "teams/ops/" + name
            self.assertFalse(os.path.islink(self.path(name)))
            self.assertEqual(self.read(name), os.fsencode(target))
        with open(os.path.join(outside, "notes.md")) as f:
            self.assertEqual(f.read(), "at home\n")

    def test_the_persons_settings_and_hooks_have_no_part_in_it(self):
        self.person("[merge]\n\tff = false\n\tautoStash = true\n"
                    "\tverifySignatures = true\n[branch \"main\"]\n"
                    "\tmergeOptions = --squash --no-commit\n")
        self.news()
        for name in ("post-merge", "reference-transaction", "post-checkout"):
            self.hook(self.clone.common + "/hooks", name, "#!/bin/sh\nexit 1\n")
        self.put(UI_LIST, b"open\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.git("rev-parse", "main"), self.up)
        self.assertEqual(self.git("stash", "list"), "")

    def test_no_stash_and_no_reset(self):
        self.news({UI_LIST: tag(l1=" b")})
        seen, real = [], gitenv.git
        with mock.patch.object(gitenv, "git", lambda *a, **k: (
                seen.append(a[1:]), real(*a, **k))[1]):
            self.assertIsNone(self.move())
        self.assertEqual([w for w in seen if {"stash", "reset", "rebase", "checkout",
                                              "--force", "-f"} & set(w)], [])

    def test_1500_files_need_no_more_git_than_three(self):
        def calls(number):
            self.git("reset", "-q", "--hard", self.base)
            self.news({"teams/ui/many/%d.md" % n: b"n\n" for n in range(number)})
            seen, real = [], gitenv.git
            with mock.patch.object(gitenv, "git", lambda *a, **k: (
                    seen.append(a), real(*a, **k))[1]):
                self.assertIsNone(self.move())
            return len(seen)
        calls(2)  # the teams of the common state are asked for once
        self.assertEqual(calls(1500), calls(3))


class OpenFilesTest(MoveTestCase):
    """The news wait, nothing is written, and the answer says who can end it."""

    def test_a_file_that_is_open_here_and_changed_there(self):
        self.news({LIST: tag(l8=" b")})
        self.put(LIST, tag(l1=" open"))
        self.assertWaits(self.move(), LIST + " has unsaved text here and was changed on "
                         "the server. The next save tries again.")
        self.assertEqual(self.read(LIST), tag(l1=" open"))
        self.assertFalse(os.path.exists(self.path(NEW)), "all of them or none")
        self.assertWaits(self.move(team="ui"), "The next save in team ops takes it along")

    def test_a_new_file_in_the_way(self):
        self.news({"teams/ui/work/new.md": b"his\n"})
        self.put("teams/ui/work/new.md", b"open\n")
        self.assertWaits(self.move(), "teams/ui/work/new.md lies in the way here. The next "
                         "save in team ui takes it along.")
        self.assertEqual(self.read("teams/ui/work/new.md"), b"open\n")

    def test_an_ignored_file_in_the_way(self):
        """`git merge` alone writes over it without a word."""
        self.write(self.clone.common + "/info/exclude", "local.md\n")
        self.news({"teams/ops/work/local.md": b"his\n"})
        self.put("teams/ops/work/local.md", b"my settings\n")
        self.assertWaits(self.move(), "teams/ops/work/local.md lies in the way here. It cannot "
                         "go into git: git ignores it", "does not end by itself")
        self.assertEqual(self.read("teams/ops/work/local.md"), b"my settings\n")

    def test_a_file_that_can_never_be_saved(self):
        self.news({LIST: tag(l8=" b")})
        self.put(LIST, b"x" * (257 << 10))
        self.assertWaits(self.move(), "larger than 256 KiB", "does not end by itself")
        self.put(LIST, b"key\n")
        self.assertWaits(self.move(stays={LIST: "the hook refuses it"}),
                         "It cannot go into git: the hook refuses it. This does not end")

    def test_files_that_no_save_takes_along(self):
        for name in ("README.md", ".gitignore", "teams/registry.json", "TODO.md",
                     "shared/a.md"):
            with self.subTest(name):
                self.git("reset", "-q", "--hard", self.base)
                self.news({name: b"his\n"})
                self.put(name, b"mine\n")
                self.assertWaits(self.move(), name, "it belongs to no team",
                                 "does not end by itself")
                self.assertEqual(self.read(name), b"mine\n")
                os.unlink(self.path(name))

    def test_one_team_alone_does_not_read_the_word(self):
        self.both({f: None for f in self.files() if f.startswith("teams/ui/")})
        self.news({"README.md": b"his\n"})
        self.put("README.md", b"mine\n")
        said = self.move()
        self.assertWaits(said, "it is not one of your notes")
        self.assertNotIn("team", said)

    def test_a_name_that_this_computer_refuses(self):
        self.git("config", "core.protectNTFS", "true")
        number = self.git("hash-object", "-w", "--stdin", inp=b"his\n")
        self.start_of_move = self.git("rev-parse", "main")
        name = "teams/ops/GIT~1/x.md"
        self.up = gitobjects.make(self.clone, self.base,
                                  {name: ("100644", number)}, [self.base], "x")
        self.assertWaits(self.move(), "cannot hold the name %s." % name, "rename it")

    def test_written_in_the_last_moment(self):
        """After our look git looks once more, and writes nothing."""
        self.news({LIST: tag(l8=" b"), "teams/ui/work/new.md": b"his\n"})
        for name in (LIST, "teams/ui/work/new.md"):
            with self.subTest(name):
                with At(lambda: self.put(name, b"late\n"),
                        before=lambda words: "--ff-only" in words):
                    said = self.move()
                self.assertWaits(said, name, savemove.OPEN if name == LIST
                                 else savemove.IN_THE_WAY)
                self.assertEqual(self.read(name), b"late\n")
                self.git("checkout", "-q", "--", LIST)

    def test_another_git_is_at_work(self):
        self.news()
        with mock.patch.object(savemove.saverundo, "living", lambda clone: True), \
                mock.patch.object(savemove.saverundo, "WAIT", 0.2):
            self.write(self.clone.own + "/index.lock", "")
            said = self.move()
        self.assertWaits(said, "another git command is running in this folder. The next "
                               "save tries again.")

    # --- git breaks off the move itself
    def stopped(self, write, at_new=False):
        """git writes something of the move and ends by a signal."""
        real = savemove.saverundo.run

        def run(clone, *words, **how):
            if "--ff-only" not in words:
                return real(clone, *words, **how)
            write()
            if at_new:
                self.git("merge", "-q", "--ff-only", self.up)
            return subprocess.CompletedProcess(words, -9, b"", b"error: it was ended")
        return mock.patch.object(savemove.saverundo, "run", run)

    def test_git_was_stopped_while_it_wrote(self):
        """What it has written goes back at once, and the news wait."""
        self.news({LIST: tag(l1=" b")})
        for name, text in ((NEW, b"his\n"), (LIST, tag(l1=" b")), (LIST, b"1 b\n2")):
            with self.subTest(name), self.stopped(lambda: self.put(name, text)):
                self.assertWaits(self.move(), "it was ended", "The next save tries again")
                self.assertEqual(self.read(LIST), tag())
                self.assertFalse(os.path.exists(self.path(NEW)))
        self.assertIsNone(self.move())
        self.assertThere(NEW, LIST)

    def test_what_git_has_written_cannot_go_back(self):
        """The note of the move stays, so nothing goes into git before it is right."""
        self.news({LIST: tag(l1=" b")})
        refusal = gitenv.NotYet("a cut move, one file", path=LIST, reason="x is stuck")
        with self.stopped(lambda: self.put(LIST, tag(l1=" b"))), \
                mock.patch.object(savemove.saverundo, "put_back", side_effect=refusal):
            self.assertIn("news of the others wait: x is stuck", self.move())
        with open(self.clone.moving) as f:
            self.assertEqual(json.load(f), {"from": self.start_of_move, "to": self.up,
                                            "here": []})

    def test_git_was_stopped_when_all_was_done(self):
        self.news({LIST: tag(l1=" b")})
        with self.stopped(lambda: None, at_new=True):
            self.assertIsNone(self.move())
        self.assertThere(NEW, LIST)


class AgainstAListTest(SendTestCase):
    """I have typed `git add -f` for a file that my ignore list names, and the same one comes
    from a colleague. It stays staged, see tests/unit/ops/test_savehidden.py.
    """

    KEEP = "teams/ops/work/keep.log"

    def setUp(self):
        super().setUp()
        self.first_save()
        self.write(self.clone.common + "/info/exclude", "*.log\n")

    def both(self, mine="his\n"):
        self.put(self.KEEP, mine)
        self.git("add", "-f", self.KEEP)
        self.he({self.KEEP: "his\n", NEW: "news\n"})

    def away(self):
        os.replace(self.path(self.KEEP), os.path.join(self.tmp, "away.log"))

    def news_wait(self):
        said = self.saves("ops").news
        return said and say.saved(said[0], **said[1])

    def assertHisStays(self):
        """The news are here, and no later save takes his file from the others."""
        for _ in range(2):
            self.assertIsNone(self.news_wait())
            self.assertEqual(self.there(self.KEEP), b"his\n")
        self.assertEqual(self.read(NEW), b"news\n")
        self.assertEqual(self.read(self.KEEP), b"his\n")

    def test_the_answer_says_that_it_does_not_end_by_itself(self):
        self.both()
        for _ in range(2):
            said = self.news_wait()
            self.assertIn(self.KEEP + " lies in the way here. It cannot go into git: git "
                          "ignores it. This does not end by itself", said)
            self.assertEqual(self.git("diff", "--cached", "--name-only"), self.KEEP)

    def test_each_way_out_that_it_names_brings_the_news(self):
        ways = {"committed": lambda: self.git("commit", "-q", "-m", "x", "--", self.KEEP),
                "no longer on the list":
                    lambda: self.write(self.clone.common + "/info/exclude", ""),
                "moved away": self.away}
        for name, way in ways.items():
            with self.subTest(name):
                self.both()
                self.assertTrue(self.news_wait())
                way()
                self.assertHisStays()
                self.write(self.clone.common + "/info/exclude", "*.log\n")
                self.he({self.KEEP: None, NEW: None})
                self.assertIsNone(self.news_wait())

    def test_another_text_moved_away(self):
        self.both("mine\n")
        self.assertTrue(self.news_wait())
        self.away()
        self.assertHisStays()

    def test_moved_away_while_the_save_runs(self):
        self.both()
        with At(self.away, before=lambda words: "fetch" in words) as at:
            self.saves("ops")
        self.assertTrue(at.done)
        self.assertHisStays()

    def test_moved_away_and_then_a_pull_by_hand(self):
        """git alone takes a staged file that is gone for one that he has deleted."""
        self.put(self.KEEP, "his\n")
        self.git("add", "-f", self.KEEP)
        self.saves("ops")
        self.away()
        self.saves("ops")
        self.he({self.KEEP: "his\n", NEW: "news\n"})
        self.git("pull", "-q", "--ff-only")
        self.assertHisStays()

    def test_killed_before_git_writes(self):
        self.both()
        self.away()
        with mock.patch.object(savemove, "_git_moves", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.saves("ops")
        self.assertHisStays()

    def test_what_a_person_deletes_on_purpose_still_goes(self):
        """It is in the last commit here, whatever a list says."""
        self.both()
        self.git("commit", "-q", "-m", "x", "--", self.KEEP)
        self.assertHisStays()
        os.unlink(self.path(self.KEEP))
        self.assertIsNone(self.news_wait())
        self.assertIsNone(self.there(self.KEEP))


class SettleTest(MoveTestCase):
    """The next save after a kill puts the move right before it does anything else."""

    def settle(self):
        self.notes = []
        savemove.settle(self.clone, lambda s, **p: self.notes.append((s, p)))

    def test_nothing_was_cut(self):
        self.put(LIST, b"open\n")
        self.settle()
        self.assertEqual(self.read(LIST), b"open\n")

    def test_the_branch_is_at_the_old_commit(self):
        self.news({LIST: tag(l1=" b"), UI_LIST: tag(l1=" b")})
        self.cut_short({LIST: None, UI_LIST: b"1 b"})
        self.settle()
        self.assertFalse(os.path.exists(self.clone.moving))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIsNone(self.move())
        self.assertThere(NEW, LIST, UI_LIST)

    def test_the_branch_is_at_the_new_commit(self):
        """Only the last part is missing: unsaved text follows its team."""
        self.there({}, moves=[("teams/ui", "teams/ux")])
        self.put("teams/ui/work/open.md", b"never saved\n")
        self.git("merge", "-q", "--ff-only", self.up)
        self.note_of_a_move(json.dumps({"from": self.base, "to": self.up, "here": []}))
        self.settle()
        self.assertEqual(self.read("teams/ux/work/open.md"), b"never saved\n")
        self.assertFalse(os.path.exists(self.path("teams/ui/work/open.md")))
        self.assertFalse(os.path.exists(self.clone.moving))

    def test_what_follows_and_is_laid_aside_is_told(self):
        self.there({name: None for name in self.files() if name.startswith("teams/ui/")})
        self.put("teams/ui/work/open.md", b"never saved\n")
        self.git("merge", "-q", "--ff-only", self.up)
        self.note_of_a_move(json.dumps({"from": self.base, "to": self.up, "here": []}))
        self.settle()
        self.assertEqual([s for s, _ in self.notes], ["team gone"])
        self.assertEqual(self.kept("teams/ui/work/open.md"), [b"never saved\n"])

    def test_a_text_that_can_be_mine_is_kept(self):
        """The attack of task 16, round 35: a note that was shortened after the kill looks
        like half of the new one, and the old text was written over it without a word.
        """
        news = {LIST: tag() + b"his line\n", UI_LIST: tag() + b"his line\n"}
        short, long_ = tag()[:9], tag() + b"mine\n"
        for mine, stands, kept in ((short, tag(), [short]), (b"", tag(), [b""]),
                                   (long_, long_, []), (None, tag(), []), (tag(), tag(), []),
                                   (news[LIST], tag(), [])):
            with self.subTest(mine=mine):
                self.setUp()
                self.news(news)
                self.cut_short({LIST: mine, UI_LIST: tag(), NEW: None})
                self.settle()
                self.assertEqual(self.read(LIST), stands)
                self.assertEqual(self.kept(LIST), kept)
                self.assertEqual([(s, p["file"]) for s, p in self.notes],
                                 [("cut move, kept", [LIST])] if kept else [])

    def test_nothing_is_written_over_without_a_copy(self):
        self.news({LIST: tag() + b"his line\n"})
        self.cut_short({LIST: tag()[:9]})
        with mock.patch.object(savemove.shelf, "lay", side_effect=gitenv.GitError("full")):
            with self.assertRaises(gitenv.NotYet):
                self.settle()
        self.assertEqual(self.read(LIST), tag()[:9])
        self.assertTrue(os.path.exists(self.clone.moving))

    def test_the_note_stays_until_all_is_right(self):
        self.news({LIST: tag(l1=" b")})
        self.cut_short({LIST: None})
        for name in ("put_back", "wait_for_git"):
            with self.subTest(name), mock.patch.object(
                    savemove.saverundo, name, side_effect=gitenv.NotYet("x", reason="r")):
                with self.assertRaises(gitenv.NotYet):
                    self.settle()
            self.assertTrue(os.path.exists(self.clone.moving))
        self.settle()
        self.assertEqual(self.read(LIST), tag())

    def test_somebody_is_writing_there(self):
        """Else his text would be written over in the moment after the look."""
        self.news({UI_LIST: tag(l1=" b")})
        self.cut_short({UI_LIST: None})
        end = held_elsewhere(self, "teams/ui")
        with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.2):
            with self.assertRaises(gitenv.NotYet) as said:
                self.settle()
        self.assertIn("somebody is writing there now", str(said.exception))
        self.assertFalse(os.path.exists(self.path(UI_LIST)))
        self.assertTrue(os.path.exists(self.clone.moving))
        end()
        self.settle()
        self.assertEqual(self.read(UI_LIST), tag())


class FlatTest(MoveTestCase):
    """A memory of one person, without teams."""

    def setUp(self):
        super().setUp()
        self.flat({"learnings/a.md": b"a\n", "MAIN.md": b"m\n"})

    def test_the_news_arrive_and_the_lock_is_that_of_the_memory(self):
        self.there({"learnings/a.md": b"his\n", "learnings/b.md": b"b\n"})
        taken, real = [], indexlock.lock_for_git
        with mock.patch.object(indexlock, "lock_for_git", lambda folder: (
                taken.append(os.path.relpath(folder, self.repo)), real(folder))[1]):
            self.assertIsNone(self.move(team=None))
        self.assertEqual(taken, ["."])
        self.assertThere("learnings/a.md", "learnings/b.md")

    def test_an_open_file_goes_with_the_next_save(self):
        self.there({"learnings/a.md": b"his\n", "learnings/b.md": b"b\n"})
        self.put("learnings/a.md", b"mine\n")
        self.start_of_move = self.git("rev-parse", "main")
        said = self.move(team=None)
        self.assertWaits(said, "learnings/a.md", "next save")
        self.assertNotIn("team", said)
        self.assertFalse(os.path.exists(self.path("learnings/b.md")))


class WritersTest(MoveTestCase):

    def test_another_team_is_writing(self):
        self.news({UI_LIST: tag(l1=" b"), "shared/a.md": b"a\n"})
        self.put("shared/b.md")
        for folder in ("teams/ui", "shared"):
            with self.subTest(folder):
                end = held_elsewhere(self, folder)
                with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.2):
                    self.assertWaits(self.move(), "somebody is writing in 1 other folder.")
                end()
        self.assertIsNone(self.move())
        self.assertThere(NEW, UI_LIST)

    def test_a_team_without_news_may_go_on_writing(self):
        self.news()
        held_elsewhere(self, "teams/ui")
        with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.2):
            self.assertIsNone(self.move())

    def test_the_locks_are_free_again(self):
        self.news({UI_LIST: tag(l1=" b")})
        self.put(UI_LIST, b"open\n")
        self.move()
        with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.2):
            for team in ("ops", "ui"):
                indexlock.wait_for_turn(self.path("teams/" + team))

    def test_two_names_for_one_folder_are_one_lock(self):
        """`ops` and `Ops` on a Mac: the move must not wait for itself."""
        self.news()
        ops = self.path("teams/ops")
        with mock.patch.object(savemove, "_folders", return_value=[ops, ops + "/."]):
            self.assertIsNone(self.move())

    def test_the_lock_makes_no_folder(self):
        self.news({"teams/new/.team-id": b"id-n\n", "teams/new/n.md": b"n\n"})
        self.assertIsNone(self.move())
        self.assertEqual(sorted(os.listdir(self.path("teams/new"))), [".team-id", "n.md"])


if __name__ == "__main__":
    unittest.main()
