"""Owning unit file for `agentware_lib.ops.savemove` (R-MOD-06): the folder follows to a
commit, all of it or nothing, and no unsaved text is ever touched.
"""

import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from tests._paths import REPO_ROOT
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._merge_support import LIST, UI_LIST, MergeTestCase, tag
from tests.unit.ops._saver_support import At

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.knowledge.index.indexlock as indexlock  # noqa: E402
import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402
import agentware_lib.ops.savemove as savemove  # noqa: E402

NEW = "teams/ops/his.md"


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


class MoveTestCase(MergeTestCase):

    def move(self, to=None, team="ops", stays=None):
        """Why the news wait, as a person reads it; None if the folder is there."""
        self.notes = []
        out = savemove.move(self.clone, to or self.up, team,
                            lambda s, **p: self.notes.append((s, p)), stays)
        self.told_aside = "\n".join(say.saved(s, **p) for s, p in self.notes)
        return out if out in (None, savemove.AGAIN) else say.saved(out[0], **out[1])

    def assertThere(self, *files):
        """The branch and the folder are at the server's state, with nothing open."""
        self.assertEqual(self.git("rev-parse", "main"), self.up)
        self.assertEqual(self.git("diff", "--name-only", "HEAD"), "")
        self.assertFalse(os.path.exists(self.clone.moving))
        for name in files:
            self.assertEqual(self.read(name), self.text(name, self.up), name)

    def assertWaits(self, said, *words):
        """Nothing was written at all, and the answer has these words."""
        for word in words:
            self.assertIn(word, said or "the news are there")
        self.assertEqual(self.git("rev-parse", "main"), self.start_of_move)
        self.assertFalse(os.path.exists(self.clone.moving))

    def news(self, files=(), **how):
        """The server has these, and one more note."""
        self.there(dict({NEW: b"his\n"}, **dict(files)), **how)
        self.start_of_move = self.git("rev-parse", "main")


class NewsTest(MoveTestCase):

    def test_the_news_arrive(self):
        self.news({LIST: tag(l1=" b"), UI_LIST: None})
        self.assertIsNone(self.move())
        self.assertThere(NEW, LIST)
        self.assertFalse(os.path.exists(self.path(UI_LIST)))
        self.assertIsNone(self.move(), "a second time there is nothing to do")

    def test_an_older_state_moves_nothing(self):
        self.mine({LIST: tag(l1=" a")})
        self.assertIsNone(self.move(self.base))
        self.assertEqual(self.git("rev-parse", "main"), self.ours)

    def test_somebody_has_committed_meanwhile(self):
        self.news()
        self.mine({LIST: tag(l1=" a")})
        self.assertIs(self.move(), savemove.AGAIN)

    def test_a_missing_file_holds_nothing_up(self):
        self.news({UI_LIST: tag(l8=" b")})
        os.unlink(self.path(UI_LIST))
        self.assertIsNone(self.move())
        self.assertThere(NEW, UI_LIST)

    def test_an_open_file_that_nobody_else_has_changed(self):
        self.news()
        self.put(UI_LIST, b"open\n")
        self.git("add", "-A")
        self.put("teams/ui/new.md", b"new\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.read(UI_LIST), b"open\n")
        self.assertEqual(self.read("teams/ui/new.md"), b"new\n")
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
                                                        "teams/ops/List.md")])
        self.assertIsNone(self.move())
        self.assertThere()
        self.assertIn("List.md", os.listdir(self.path("teams/ops")))
        self.assertNotIn("list.md", os.listdir(self.path("teams/ops")))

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
        self.news({"teams/ui/new.md": b"his\n"})
        self.put("teams/ui/new.md", b"open\n")
        self.assertWaits(self.move(), "teams/ui/new.md lies in the way here. The next "
                         "save in team ui takes it along.")
        self.assertEqual(self.read("teams/ui/new.md"), b"open\n")

    def test_an_ignored_file_in_the_way(self):
        """`git merge` alone writes over it without a word."""
        self.write(self.clone.common + "/info/exclude", "local.md\n")
        self.news({"teams/ops/local.md": b"his\n"})
        self.put("teams/ops/local.md", b"my settings\n")
        self.assertWaits(self.move(), "teams/ops/local.md lies in the way here. It cannot "
                         "go into git: git ignores it", "does not end by itself")
        self.assertEqual(self.read("teams/ops/local.md"), b"my settings\n")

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
        self.news({LIST: tag(l8=" b"), "teams/ui/new.md": b"his\n"})
        for name in (LIST, "teams/ui/new.md"):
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
        self.put("teams/ui/open.md", b"never saved\n")
        self.git("merge", "-q", "--ff-only", self.up)
        self.note_of_a_move(json.dumps({"from": self.base, "to": self.up, "here": []}))
        self.settle()
        self.assertEqual(self.read("teams/ux/open.md"), b"never saved\n")
        self.assertFalse(os.path.exists(self.path("teams/ui/open.md")))
        self.assertFalse(os.path.exists(self.clone.moving))

    def test_what_follows_and_is_laid_aside_is_told(self):
        self.there({name: None for name in self.files() if name.startswith("teams/ui/")})
        self.put("teams/ui/open.md", b"never saved\n")
        self.git("merge", "-q", "--ff-only", self.up)
        self.note_of_a_move(json.dumps({"from": self.base, "to": self.up, "here": []}))
        self.settle()
        self.assertEqual([s for s, _ in self.notes], ["team gone"])
        self.assertEqual(self.kept("teams/ui/open.md"), [b"never saved\n"])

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
        taken, real = [], indexlock.lock_if_there
        with mock.patch.object(indexlock, "lock_if_there", lambda folder: (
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


class MovedTeamTest(MoveTestCase):

    def renamed(self, files=()):
        self.news(files, moves=[("teams/ui", "teams/ux")])

    def test_unsaved_files_follow_the_id(self):
        self.write(self.clone.common + "/info/exclude", "local.md\n")
        self.renamed()
        self.put("teams/ui/open.md", b"never saved\n")
        self.put("teams/ui/deep/down/x.md", b"x\n")
        self.put("teams/ui/local.md", b"ignored\n")
        self.put("teams/ui/logs/chat.jsonl", b"private\n")
        self.put("teams/ui/index.json", b"made here\n")
        self.assertIsNone(self.move())
        for name, want in (("open.md", b"never saved\n"), ("deep/down/x.md", b"x\n"),
                           ("local.md", b"ignored\n"), ("logs/chat.jsonl", b"private\n")):
            self.assertEqual(self.read("teams/ux/" + name), want)
            self.assertFalse(os.path.exists(self.path("teams/ui/" + name)), name)
        self.assertFalse(os.path.exists(self.path("teams/ui/deep")))
        # Each folder has a list of its own, which is made anew.
        self.assertFalse(os.path.exists(self.path("teams/ux/index.json")))
        self.assertEqual((self.notes, self.folders()), ([], []))

    def test_the_new_folder_has_the_same_name_already(self):
        """Nothing in common: theirs stands, mine lies on the shelf."""
        self.renamed({"teams/ux/open.md": b"his\n"})
        self.put("teams/ui/open.md", b"mine\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.read("teams/ux/open.md"), b"his\n")
        self.assertEqual(self.kept("teams/ui/open.md"), [b"mine\n"])
        self.assertIn("teams/ui/open.md: somebody changed the same line", self.told_aside)
        self.assertFalse(os.path.exists(self.path("teams/ui/open.md")))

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
        self.put("teams/ui/open.md", b"mine\n")
        rename = os.rename

        def no(old, new):
            if old.endswith("open.md"):
                raise PermissionError(13, "Permission denied")
            rename(old, new)
        with mock.patch.object(savemove.filelock, "BUSY_WAITS", ()), \
                mock.patch.object(os, "rename", no):
            self.assertIsNone(self.move())
        self.assertFalse(os.path.exists(self.clone.moving))
        self.assertEqual(self.kept("teams/ui/open.md"), [b"mine\n"])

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
        self.put("teams/ux/list.md", tag(l1=" typed"))
        self.put(UI_LIST, tag(l8=" open"))
        savemove.follow(self.clone, before, self.up,
                        lambda s, **p: self.assertEqual(s, "lost a conflict"))
        self.assertEqual(self.read("teams/ux/list.md"), tag(l1=" typed"))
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
        self.assertEqual(self.read("teams/ux/list.md"), tag(l1=" open"))
        self.assertEqual(self.read(UI_LIST), tag())
        self.assertEqual(self.git("status", "--porcelain", "-uno").split(),
                         ["M", "teams/ux/list.md"])

    def test_only_the_case_of_the_teams_name(self):
        """On some systems both are one folder. The text must be there in any case."""
        self.news(moves=[("teams/ui", "teams/tmp"), ("teams/tmp", "teams/UI")])
        self.put("teams/ui/open.md", b"open\n")
        self.assertIsNone(self.move())
        self.assertEqual(self.read("teams/UI/open.md"), b"open\n")
        self.assertEqual(self.folders(), [])

    def test_a_second_time_it_changes_nothing(self):
        """After a kill it is done once more."""
        self.renamed()
        self.put("teams/ui/open.md", b"open\n")
        before = self.git("rev-parse", "main")
        self.assertIsNone(self.move())
        self.put("teams/ui/late.md", b"late\n")
        for _ in range(2):
            savemove.follow(self.clone, before, self.up, self.fail)
        self.assertEqual(self.read("teams/ux/open.md"), b"open\n")
        self.assertEqual(self.read("teams/ux/late.md"), b"late\n")


if __name__ == "__main__":
    unittest.main()
