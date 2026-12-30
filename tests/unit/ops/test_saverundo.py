"""Owning unit file for `agentware_lib.ops.saverundo` (R-MOD-06)."""

import contextlib
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._merge_support import LIST, UI_LIST, MergeTestCase, tag
from tests.unit.ops._saver_support import SaverTestCase, plain_git

import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402
import agentware_lib.ops.saverundo as saverundo  # noqa: E402


class OpenedTest(SaverTestCase):
    """Whatever a person has open is seen, named and left alone."""

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "-c", "side")
        for text in ("side\n", "side 2\n"):
            self.put("teams/ui/work/list.md", text)
            self.by_hand(text)
        self.git("switch", "-q", "main")
        self.put("teams/ui/work/list.md", "main\n")
        self.by_hand("main")

    def test_every_kind_of_open_work(self):
        patch = plain_git(self.repo, "format-patch", "-2", "--stdout", "side").stdout
        with open(os.path.join(self.tmp, "p.mbox"), "wb") as f:
            f.write(patch)
        for work, words, end in (
                ("merge", ["merge", "side"], ["merge", "--abort"]),
                ("rebase", ["rebase", "side"], ["rebase", "--abort"]),
                ("rebase", ["rebase", "--apply", "side"], ["rebase", "--abort"]),
                ("cherry-pick", ["cherry-pick", "side"], ["cherry-pick", "--abort"]),
                ("revert", ["revert", "--no-edit", "side"], ["revert", "--abort"]),
                ("am", ["am", "-q", self.slashes(self.tmp) + "/p.mbox"],
                 ["am", "--abort"])):
            with self.subTest(words=words):
                self.assertIsNone(saverundo.opened(self.clone))
                self.assertNotEqual(plain_git(self.repo, *words).returncode, 0)
                work_ = saverundo.opened(self.clone)
                self.assertEqual(work_.work, work)
                self.assertIn("you have an open " + work, str(work_.refusal))
                self.assertEqual(saverundo.opened(self.clone).sign, work_.sign,
                                 "the same open work has the same sign")
                self.assertEqual(saverundo.stopped(self.clone).situation, "not in git")
                self.git(*end)
        self.assertIsNone(saverundo.stopped(self.clone))

    def test_a_list_of_commits_between_two_of_them(self):
        """After a commit by hand git keeps only its list of what is left."""
        for word, commits in (("cherry-pick", ["side~1", "side"]),
                              ("revert", ["side", "side~1"])):
            with self.subTest(word=word):
                plain_git(self.repo, word, *commits)
                self.put("teams/ui/work/list.md", word + "\n")
                self.by_hand(word)
                self.assertFalse(os.path.exists(self.clone.own + "/CHERRY_PICK_HEAD"))
                self.assertEqual(saverundo.opened(self.clone).work, word)
                self.git(word, "--quit")

    def test_three_clashes_that_leave_no_open_merge(self):
        """S23: git leaves both texts in a file and none of its signs."""
        base = self.git("rev-parse", "HEAD")
        for words in (["stash", "pop"], ["merge", "--squash", "side"],
                      ["pull", "-q", "--rebase", "--autostash", self.slashes(self.repo),
                       "main"]):
            with self.subTest(words=words):
                self.put("teams/ui/work/list.md", "open\n")
                if words[0] == "stash":
                    self.git("stash", "push", "-q", "-m", "test")
                    self.put("teams/ui/work/list.md", "since\n")
                    self.by_hand("since")
                elif words[0] == "merge":
                    self.by_hand("open")
                else:
                    self.git("switch", "-q", "-c", "behind", "-f", base + "~1")
                    self.put("teams/ui/work/list.md", "open\n")
                plain_git(self.repo, *words)
                found = saverundo.opened(self.clone)
                self.assertIsNone(found.work)
                self.assertEqual((found.refusal.situation, found.refusal.parts),
                                 ("a clash", {"clash": "teams/ui/work/list.md"}))
                self.git("reset", "-q", "--hard", base)
                self.git("switch", "-q", "main")
                self.git("reset", "-q", "--hard", base)

    def test_a_rebase_that_never_began(self):
        """The attack of task 16, round 75: `git pull --rebase --autostash` meets the lock
        of a save, ends, and leaves this. No save went any more until `git rebase --quit`.
        """
        for name in ("rebase-merge", "rebase-apply"):
            with self.subTest(name):
                self.put(".git/%s/autostash" % name, self.git("rev-parse", "HEAD") + "\n")
                self.assertIsNone(saverundo.opened(self.clone))
                note = self.note("ops", name + ".md")
                self.assertSaved(self.save("ops", note), note)
                self.assertTrue(os.path.exists(self.path(".git/%s/autostash" % name)))
                self.put(".git/%s/head-name" % name, "refs/heads/main\n")
                self.assertEqual(saverundo.opened(self.clone).work, "rebase")
                shutil.rmtree(self.path(".git/" + name))

    def test_the_stop_changes_with_each_step(self):
        before = saverundo.stop(self.clone)
        plain_git(self.repo, "cherry-pick", "side~1", "side")
        first = saverundo.stop(self.clone)
        self.put("teams/ui/work/list.md", "solved\n")
        self.git("add", "-A")
        plain_git(self.repo, "-c", "core.editor=true", "cherry-pick", "--continue")
        second = saverundo.stop(self.clone)
        self.assertEqual(len({before, first, second}), 3)
        self.assertTrue(second.startswith(self.git("rev-parse", "HEAD")))

    def test_no_branch_is_open(self):
        self.git("switch", "-q", "--detach")
        self.assertIsNone(saverundo.opened(self.clone))
        self.assertIn("no branch is open", str(saverundo.stopped(self.clone)))


class LockFileTest(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.lock = self.clone.own + "/index.lock"

    def add(self):
        self.note("ops", "a.md")
        return saverundo.run(self.clone, "add", "-A")

    def test_the_lock_file_of_a_dead_git_goes(self):
        self.write(self.lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: set()), \
                mock.patch.object(saverundo, "LEFT_OVER", 0):
            self.assertEqual(self.add().returncode, 0)
        self.assertFalse(os.path.exists(self.lock))

    def test_the_lock_file_of_a_branch_stops_no_save(self):
        """The attack of task 16, round 85: a kill in the middle of `update-ref`. A file that
        was taken out of git goes in a commit of its own, and that call stumbled for good.
        """
        note = self.note("ops", "mine.md")
        self.save("ops")
        self.git("rm", "-q", "--cached", note)
        self.put(".gitignore", "mine.md\n")
        self.write(self.clone.own + "/refs/heads/main.lock", "")
        said = self.told(self.save("ops", self.note("ops", "next.md")))
        self.assertIn("out of git, for everybody: " + note, said)
        self.assertNotIn("not in git yet", said)
        self.assertNotIn(note, self.files())

    def test_the_lock_file_of_a_git_at_work_stays(self):
        self.write(self.lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: {"1"}), \
                mock.patch.object(saverundo, "WAIT", 0.3), \
                mock.patch.object(saverundo, "LEFT_OVER", 0):
            done = self.add()
        self.assertTrue(saverundo.is_busy(done))
        self.assertTrue(os.path.exists(self.lock))
        self.assertIn("another git command is running", gitenv.why(done))

    def test_the_words_of_a_person_s_commit_stay(self):
        """Round 85: his commit fails because memfor was faster, and only this file has them."""
        path = self.clone.own + "/COMMIT_EDITMSG"
        for words in ("What I have typed\n", "caf\udce9\n"):
            with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                f.write(words)
            self.assertSaved(self.save("ops", self.note("ops", "a.md", words[:3])))
            with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                self.assertEqual(f.read(), words)
        with saverundo.own_words(self.clone):
            self.write(path, "he has written meanwhile\n")
        with open(path) as f:
            self.assertEqual(f.read(), "he has written meanwhile\n")

    def test_a_lock_file_that_goes_by_itself(self):
        self.write(self.lock, "")

        def alive(clone):
            if os.path.exists(self.lock):
                os.unlink(self.lock)
            return {"1"}
        with mock.patch.object(saverundo, "living", alive), \
                mock.patch.object(saverundo, "LEFT_OVER", 0):
            self.assertEqual(self.add().returncode, 0)

    def test_a_git_that_lives_in_this_clone(self):
        child = subprocess.Popen([shutil.which("git"), "cat-file", "--batch"],
                                 cwd=self.path("teams/ops"), stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL)
        try:
            here = saverundo.living(self.clone)
            self.assertTrue(here if os.name == "nt" else here == {str(child.pid)}, here)
        finally:
            child.communicate()
        if os.name != "nt":  # there every git.exe of the computer counts
            self.assertFalse(saverundo.living(self.clone))

    def test_another_failure_is_no_busy_git(self):
        done = saverundo.run(self.clone, "add", "no such file")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(saverundo.is_busy(done))


class CutTest(MergeTestCase):
    """The note of a move that a kill has cut."""

    def test_no_note(self):
        self.assertIsNone(saverundo.cut(self.clone))

    def test_a_note_that_can_be_read(self):
        self.there({LIST: tag(l1=" b")})
        for before in (self.base, None):
            self.note_of_a_move(json.dumps({"from": before, "to": self.up, "here": ["a"]}))
            self.assertEqual(saverundo.cut(self.clone), (before, self.up, ["a"]))

    def test_a_note_that_says_nothing(self):
        """S30: a power cut leaves it empty or half, a clean-up takes its commit away."""
        self.there({LIST: tag(l1=" b")})
        good = {"from": self.base, "to": self.up, "here": []}
        gone = "0123456789" * 4
        for text in ("", '{"from', "[]", "null", "{}", json.dumps(dict(good, to=None)),
                     json.dumps(dict(good, to="main")), json.dumps(dict(good, to=gone)),
                     json.dumps(dict(good, **{"from": gone})),
                     json.dumps(dict(good, **{"from": None, "to": gone})),
                     json.dumps(dict(good, **{"from": self.up, "to": self.base})),
                     json.dumps(dict(good, here=[1])), json.dumps(dict(good, here=None))):
            with self.subTest(text):
                self.note_of_a_move(text)
                with self.assertRaises(gitenv.NotYet) as said:
                    saverundo.cut(self.clone)
                self.assertEqual((said.exception.situation, said.exception.parts["path"]),
                                 ("a cut move", self.clone.moving))
                self.assertIn("cannot be read", str(said.exception))

    def test_a_note_that_does_not_open(self):
        os.makedirs(self.clone.moving)
        with self.assertRaises(gitenv.NotYet), \
                mock.patch.object(saverundo.filelock, "BUSY_WAITS", ()):
            saverundo.cut(self.clone)

    def test_a_git_that_has_outlived_its_save_is_waited_for(self):
        answers = [{"1", "2"}, {"1", "2"}, {"2", "3"}, {"3"}]  # 3 belongs to no killed save
        with mock.patch.object(saverundo, "living", lambda clone: answers.pop(0)), \
                mock.patch.object(saverundo, "_of_memfor", lambda number: True):
            saverundo.wait_for_git(self.clone)
        self.assertEqual(answers, [])

    @contextlib.contextmanager
    def git_that_waits(self, *front):
        child = subprocess.Popen([shutil.which("git"), *front, "cat-file", "--batch"],
                                 cwd=self.repo, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE)
        try:
            child.stdin.write(b"HEAD\n")
            child.stdin.flush()
            child.stdout.readline()  # so it is at work
            yield
        finally:
            child.communicate()

    def test_only_a_git_that_memfor_has_started_is_waited_for(self):
        """The attack of task 16, round 75: after a kill a `git log` that stood open in
        another window stopped every save until somebody closed it.
        """
        with mock.patch.object(saverundo, "LEFT_OVER", 0.1), \
                mock.patch.object(saverundo, "WAIT", 0.2):
            with self.git_that_waits():
                saverundo.wait_for_git(self.clone)
            with self.git_that_waits(*gitenv.ALWAYS):
                if os.name == "nt":  # there none of them outlives its save
                    saverundo.wait_for_git(self.clone)
                else:
                    self.assertRaises(gitenv.NotYet, saverundo.wait_for_git, self.clone)

    def test_a_git_that_does_not_end(self):
        """On Windows it cannot be one of memfor, and nobody knows its folder: one that
        watches another folder for ever must not stop every save after a kill.
        """
        with mock.patch.object(saverundo, "living", lambda clone: {None}), \
                mock.patch.object(saverundo, "LEFT_OVER", 0.1), \
                mock.patch.object(saverundo, "WAIT", 0.2):
            if os.name == "nt":
                saverundo.wait_for_git(self.clone)
                return
            with self.assertRaises(gitenv.NotYet) as said:
                saverundo.wait_for_git(self.clone)
        self.assertIn(saverundo.BUSY, str(said.exception))


NEW, DEEP = "teams/ops/work/new.md", "teams/ui/deep/er/new.md"


class PutBackTest(MergeTestCase):
    """Each file of a cut move gets the text of the branch back, and nobody's text goes."""

    def setUp(self):
        super().setUp()
        self.both({"teams/ops/work/gone.md": tag(), "teams/ops/work/other.md": tag()})
        self.there({LIST: tag(l3=" his"), UI_LIST: tag(l3=" his"), NEW: b"new text\n",
                    DEEP: b"new text\n", "teams/ops/work/gone.md": None})

    def put_back(self, left=(), here=()):
        self.cut_short(dict(left))
        found = saverundo.cut(self.clone)._replace(here=list(here))
        saverundo.put_back(self.clone, found, gitobjects.changed(
            self.clone.top, found.before, found.to), self.clone.head())

    def assertAsBefore(self, *but):
        """The folder is at the branch, but for these files."""
        self.assertEqual(self.open_files(), sorted(but))

    def open_files(self):
        rows = gitenv.names(self.repo, "status", "--porcelain", "-z",
                            "--untracked-files=all")
        return sorted(row[3:] for row in rows)

    def test_new_half_and_missing_files(self):
        self.put_back({UI_LIST: b"1\n2\n3 h", LIST: None, NEW: b"new te"})
        self.assertAsBefore()
        self.assertEqual(self.read(UI_LIST), tag())
        self.assertFalse(os.path.exists(self.path("teams/ui/deep")), "no empty folder")
        self.assertTrue(os.path.exists(self.path("teams/ops")))

    def test_an_empty_file_is_a_beginning_too(self):
        self.put_back({UI_LIST: b"", DEEP: b""})
        self.assertAsBefore()

    def test_windows_line_ends(self):
        """What git writes there is not what it stores, and the kill can come between
        the two signs of a line end.
        """
        self.git("config", "core.autocrlf", "true")
        self.put_back({UI_LIST: b"1\r\n2\r\n3 his\r", NEW: b"new text\r"})
        self.assertAsBefore()
        self.assertEqual(self.read(UI_LIST), tag().replace(b"\n", b"\r\n"))

    def test_what_somebody_has_written_since_stays(self):
        self.put_back({
            LIST: tag(l3=" his", l8=" since"),          # into the new text
            UI_LIST: tag(l8=" since"),                  # git had not come to it yet
            NEW: b"typed over it\n", "teams/ops/work/gone.md": tag(l1=" since")})
        self.assertAsBefore(LIST, UI_LIST, NEW, "teams/ops/work/gone.md")
        self.assertEqual(self.read(LIST), tag(l8=" since"))
        self.assertEqual(self.read(UI_LIST), tag(l8=" since"))
        self.assertEqual(self.read(NEW), b"typed over it\n")

    def test_a_file_that_git_had_not_come_to_stays_as_it_was(self):
        self.put_back({LIST: tag(), UI_LIST: b"1\n"})
        self.assertAsBefore()
        self.assertEqual(self.read(LIST), tag())

    def test_what_cannot_be_joined_stays_as_it_is(self):
        self.put_back({LIST: tag(l3=" his and mine")})
        self.assertEqual(self.read(LIST), tag(l3=" his and mine"))
        self.assertAsBefore(LIST)

    def test_a_file_that_a_person_has_taken_out_of_git_since(self):
        self.cut_short({LIST: tag(l3=" his")})
        self.git("rm", "-q", "--cached", LIST)
        found = saverundo.cut(self.clone)
        saverundo.put_back(self.clone, found, gitobjects.changed(
            self.clone.top, found.before, found.to), self.clone.head())
        self.assertNotIn(LIST, gitenv.names(self.repo, "ls-files", "-z"))
        self.assertTrue(os.path.exists(self.path(LIST)))

    def test_other_open_and_staged_files_are_not_touched(self):
        self.cut_short({})
        self.put("teams/ops/work/other.md", b"open\n")
        self.put("staged.txt", b"staged\n")
        self.git("add", "staged.txt")
        found = saverundo.cut(self.clone)
        saverundo.put_back(self.clone, found, gitobjects.changed(
            self.clone.top, found.before, found.to), self.clone.head())
        self.assertAsBefore("staged.txt", "teams/ops/work/other.md")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "staged.txt")
        self.assertEqual(self.read("teams/ops/work/other.md"), b"open\n")

    def test_files_that_lay_in_the_way_are_the_persons(self):
        self.put_back(here=[NEW])
        self.assertAsBefore(NEW)
        self.assertEqual(self.read(NEW), b"new text\n")

    def test_the_person_has_committed_something_else_since(self):
        self.cut_short({LIST: None})
        self.put("mine.txt", b"mine\n")
        self.git("add", "mine.txt")
        self.git("commit", "-q", "-m", "mine")
        self.put_back_now()
        self.assertAsBefore()
        self.assertEqual(self.read("mine.txt"), b"mine\n")

    def put_back_now(self):
        found = saverundo.cut(self.clone)
        saverundo.put_back(self.clone, found, gitobjects.changed(
            self.clone.top, found.before, found.to), self.clone.head())

    def test_a_folder_has_taken_the_place_of_a_file(self):
        self.there({"teams/ops/work/other.md": None, "teams/ops/other.md/a.md": b"a\n"})
        self.put_back()
        self.assertAsBefore()
        self.assertEqual(self.read("teams/ops/work/other.md"), tag())

    def test_a_file_has_taken_the_place_of_a_folder(self):
        self.both({"teams/ops/old/plan.md": b"p\n"})
        self.there({"teams/ops/old/plan.md": None, "teams/ops/old": b"moved\n"})
        self.put_back()
        self.assertAsBefore()
        self.assertEqual(self.read("teams/ops/old/plan.md"), b"p\n")

    def test_only_the_case_of_a_name_changes(self):
        """On a Mac and on Windows both names are one file: it must not go."""
        self.there({}, moves=[(LIST, "teams/ops/tmp"), ("teams/ops/tmp",
                                                        "teams/ops/work/List.md")])
        self.put_back()
        self.assertAsBefore()
        self.assertEqual(self.read(LIST), tag())

    def test_nothing_was_in_git_here(self):
        self.git("switch", "-q", "--orphan", "empty")
        self.git("read-tree", "-m", "-u", self.up)
        self.git("read-tree", "--empty")
        self.put("mine.txt", b"mine\n")
        saverundo.put_back(self.clone, saverundo.Cut(None, self.up, []),
                           gitobjects.changed(self.clone.top, None, self.up), None)
        self.assertAsBefore("mine.txt")

    def test_a_file_that_git_cannot_write_is_named(self):
        """Else the next save takes a missing file for deleted."""
        real = saverundo.run

        def run(clone, *words, **how):
            if words[0] != "checkout-index":
                return real(clone, *words, **how)
            return subprocess.CompletedProcess(words, 128, b"", b"fatal: x")
        for left in (None, b"1\n2\n3 h"):
            with self.subTest(left), mock.patch.object(saverundo, "run", run):
                with self.assertRaises(gitenv.NotYet) as said:
                    self.put_back({UI_LIST: left, LIST: tag(),
                                   "teams/ops/work/gone.md": tag()})
                self.assertEqual(said.exception.parts["path"], UI_LIST)
                self.assertIn(UI_LIST + " cannot be written back", str(said.exception))
                self.git("read-tree", "-m", "-u", self.base)
                self.git("reset", "-q", "--hard", self.base)

    def test_a_file_that_cannot_be_deleted_or_joined_is_named(self):
        for what, name in (("unlink", DEEP), ("replace", LIST)):
            real = getattr(os, what)

            def refuse(path, *rest, name=name, real=real):
                if os.path.realpath(rest[0] if rest else path) == self.path(name):
                    raise PermissionError(13, "denied")
                return real(path, *rest)
            with self.subTest(what), mock.patch.object(os, what, refuse), \
                    mock.patch.object(saverundo.filelock, "BUSY_WAITS", ()):
                with self.assertRaises(gitenv.NotYet) as said:
                    self.put_back({LIST: tag(l3=" his", l8=" since")})
                self.assertEqual(said.exception.parts["path"], name)
            self.git("reset", "-q", "--hard", self.base)
            self.git("clean", "-q", "-f", "-d", "teams")

    def test_another_git_holds_the_index(self):
        """It is waited for; if it stays, nothing has been put back by halves."""
        self.cut_short({UI_LIST: None})
        lock = self.clone.own + "/index.lock"
        self.write(lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: {"1"}), \
                mock.patch.object(saverundo, "WAIT", 0.2):
            with self.assertRaises(gitenv.NotYet) as said:
                self.put_back_now()
        self.assertIn(saverundo.BUSY, str(said.exception))
        os.unlink(lock)
        self.put_back_now()
        self.assertAsBefore()

    def test_a_clone_with_only_one_team_on_the_disk(self):
        self.git("sparse-checkout", "set", "teams/ops")
        self.put_back({LIST: None})
        self.assertAsBefore()
        self.assertFalse(os.path.exists(self.path(UI_LIST)))
        self.assertEqual(self.read(LIST), tag())

    def test_1500_files_need_no_more_git_than_three(self):
        def calls(number):
            self.git("reset", "-q", "--hard", self.base)
            self.both({"teams/ui/many/%d.md" % n: b"n\n" for n in range(number)})
            self.there({"teams/ui/many/%d.md" % n: b"n 2\n" for n in range(number)})
            seen, real = [], gitenv.git
            # Half of them git had not come to yet.
            self.cut_short({"teams/ui/many/1.md": None, **{
                "teams/ui/many/%d.md" % n: b"n\n" for n in range(2, number, 2)}})
            with mock.patch.object(gitenv, "git", lambda *a, **k: (
                    seen.append(a), real(*a, **k))[1]):
                self.put_back_now()
            self.assertAsBefore()
            return len(seen)
        self.assertEqual(calls(3), calls(1500))


if __name__ == "__main__":
    unittest.main()
