"""Owning unit file for `agentware_lib.ops.saver` (R-MOD-06).

What a team has written goes into git, and only that. What cannot go is named and
stops nothing else, and no note is lost or put into git against a person's will.
What stands in the way of a whole save: `test_saver_stopped.py`.
"""

import os
import shutil
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import (
    BAD_NAME, BAD_NAME_WHY, LIST, At, SaverTestCase, plain_git)

import agentware_lib.core.paths as paths  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402


class OnlyMyTeamTest(SaverTestCase):

    def test_commit_takes_only_my_team(self):
        """S1: the open file of a neighbour never leaves with mine."""
        mine = [self.note("ops", "learnings/a.md"), self.note("ops", "work/p/plan.md")]
        self.note("ui", "open.md")
        self.put("teams/ui/work/list.md", "changed\n")
        self.put("README.md", "changed\n")
        self.put("shared/decisions/for-all.md")
        self.assertSaved(self.save("ops", *mine), *mine)
        self.assertEqual(self.text("teams/ui/work/list.md"), LIST)
        self.assertFalse({"teams/ui/work/open.md", "README.md", "shared/decisions/for-all.md"}
                         & self.files())
        self.assertIn("Saved-by: memfor", self.git("log", "-1", "--format=%B"))

    def test_foreign_staged_file_is_left(self):
        """S4: a staged file of another team stops nothing and does not go along."""
        self.note("ui", "staged.md")
        self.put("tools/x.py", "beside\n")
        self.git("add", "teams/ui/work/staged.md", "tools/x.py")
        mine = self.note("ops", "a.md")
        self.assertSaved(self.save("ops", mine), mine)
        self.assertNotIn("teams/ui/work/staged.md", self.files())
        self.assertEqual(self.read("teams/ui/work/staged.md"), b"n\n")
        self.assertIn("tools/x.py", self.git("diff", "--cached", "--name-only"),
                      "what is staged beside the memory stays as it is")

    def test_only_a_part_of_the_team(self):
        shard, note = self.note("ops", "fleet/ana.jsonl", "{}\n"), self.note("ops", "a.md")
        self.assertSaved(self.save("ops", area="teams/ops/fleet"), shard)
        self.assertNotIn(note, self.files())

    def test_what_is_for_all_teams_goes_only_by_its_name(self):
        shared, mine = self.put("shared/decisions/for-all.md"), self.note("ops", "a.md")
        self.assertSaved(self.save(None, area="shared"), shared)
        self.assertNotIn(mine, self.files())

    def test_nothing_to_do_makes_no_commit(self):
        before = self.count()
        answer = self.save("ops")
        self.assertSaved(answer)
        self.assertFalse(answer.new)
        self.assertEqual(self.count(), before)

    def test_a_deleted_note_and_an_old_type_leave_git(self):
        self.note("ops", "old.md")
        self.note("ops", "old.pdf")
        self.by_hand()
        for name in ("old.md", "old.pdf"):
            os.unlink(self.path("teams/ops/work/" + name))
        self.assertSaved(self.save("ops"))
        self.assertFalse({"teams/ops/work/old.md", "teams/ops/work/old.pdf"} & self.files())

    def test_no_team_folder_is_an_error_of_the_caller(self):
        with self.assertRaises(FileNotFoundError):
            self.save("nobody")


class PlacesOfAMemoryTest(SaverTestCase):

    def test_a_flat_memory(self):
        flat = self.folder("flat")
        gitenv.git(flat, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(flat, "learnings", "logs"))
        for name in ("MAIN.md", "index.json", "learnings/logs/keep.md"):
            self.write(os.path.join(flat, *name.split("/")), "x\n")
        self.assertEqual(self.told(saver.save(flat, None)), "")
        self.assertEqual(gitenv.names(flat, "ls-files", "-z"),
                         ["MAIN.md", "learnings/logs/keep.md"])

    def test_first_save_in_new_repository(self):
        """S2, its half on this computer: nothing was in git before."""
        new = self.folder("new")
        gitenv.git(new, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(new, "teams", "ops", "work"))
        self.write(os.path.join(new, "teams", "ops", "work", "a.md"), "x\n")
        answer = saver.save(new, "ops")
        self.assertEqual((self.told(answer), answer.state, answer.new), ("", "here", True))
        self.assertEqual(gitenv.names(new, "ls-files", "-z"), ["teams/ops/work/a.md"])

    def test_no_repository_is_no_failure(self):
        plain = self.folder("plain")
        os.makedirs(os.path.join(plain, "teams", "ops"))
        answer = saver.save(plain, "ops")
        self.assertEqual((answer.state, answer.failed, answer.commit),
                         ("here", False, None))
        self.assertIsNone(saver.waiting(plain, "ops"))

    def test_a_memory_in_a_linked_worktree(self):
        there = os.path.join(self.tmp, "second")
        self.save("ops", self.note("ops", "first.md"))
        self.git("worktree", "add", "-q", "-b", "side", there)
        with open(os.path.join(there, "teams", "ops", "work", "b.md"), "w") as f:
            f.write("x\n")
        answer = saver.save(there, "ops")
        self.refused(answer, "branch side is open", "kept on branch main",
                     "open in the folder")
        # The person says so: then the worktree is where the memory goes on.
        self.git("switch", "-q", "-c", "other")
        gitenv.git(there, "switch", "-q", "main")
        self.assertEqual(self.told(saver.save(there, "ops")), "")
        self.assertIn("teams/ops/work/b.md", self.files("main"))

    def test_a_memory_in_a_subfolder_of_a_larger_repository(self):
        """Beside other work memfor commits its own files on the open branch."""
        big = self.folder("big")
        gitenv.git(big, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(big, "docs", "memory", "teams", "ops", "work"))
        os.makedirs(os.path.join(big, "src"))
        self.write(os.path.join(big, "src", "app.py"), "code\n")
        gitenv.git(big, "add", "-A")
        gitenv.git(big, "commit", "-q", "-m", "code")
        gitenv.git(big, "switch", "-q", "-c", "topic")
        self.write(os.path.join(big, "src", "app.py"), "code at work\n")
        note = os.path.join(big, "docs", "memory", "teams", "ops", "work", "a.md")
        self.write(note, "x\n")
        answer = saver.save(os.path.join(big, "docs", "memory"), "ops")
        self.assertEqual((self.told(answer), answer.state), ("", "here"))
        self.assertEqual(gitenv.names(big, "ls-tree", "-r", "-z", "--name-only", "topic"),
                         ["docs/memory/teams/ops/work/a.md", "src/app.py"])
        self.assertIn("M src/app.py", gitenv.line(big, "status", "--porcelain"))

    def test_the_repository_of_the_program_is_refused(self):
        note = self.note("ops", "a.md")
        with mock.patch.object(paths, "REPO_ROOT", self.repo):
            answer = self.save("ops", note)
        self.assertEqual((answer.state, answer.failed), ("refused", True))
        self.assertNotIn(note, self.files())


class NameAndHookTest(SaverTestCase):

    def test_no_git_name_on_this_computer(self):
        """S3: a stranger can save, and what is set stands in the commit."""
        for said, want in (("", "ana ana@memfor.invalid"),
                           ("[user]\n\tname = Ana B\n", "Ana B ana@memfor.invalid"),
                           ("[user]\n\temail = a@example.invalid\n",
                            "ana a@example.invalid")):
            self.write(os.path.join(self.home, ".gitconfig"), said)
            note = self.note("ops", "n%d.md" % len(said))
            self.assertSaved(self.save("ops", note), note)
            self.assertEqual(self.git("log", "-1", "--format=%an %ae"), want)

    def test_reason_is_named(self):
        """S11, a hook: one refused note does not hold up the others."""
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "git diff --cached | grep -q '^+BAD' && echo 'no BAD here' >&2 && "
                  "exit 1\nexit 0\n")
        good = [self.note("ops", "n%d.md" % i) for i in range(7)]
        bad = self.note("ops", "bad.md", "BAD\n")
        answer = self.save("ops", bad)
        self.refused(answer, "teams/ops/work/bad.md", "no BAD here")
        self.assertTrue(answer.failed)
        self.assertEqual(self.files() & {bad, *good}, set(good))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.put(bad, "good\n")
        self.assertSaved(self.save("ops", bad), bad)

    def test_a_hook_that_asks_with_a_pattern(self):
        """The attack of task 16: git handed memfor's --literal-pathspecs on to it."""
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "git diff --cached -- '*.md' | grep -q '^+BAD' && echo 'no BAD here' >&2 && "
                  "exit 1\nexit 0\n")
        bad = self.note("ops", "bad.md", "BAD\n")
        odd = self.note("ops", "n[1].md")
        self.refused(self.save("ops", bad), "teams/ops/work/bad.md", "no BAD here")
        self.assertEqual(self.files() & {bad, odd}, {odd})

    def test_a_name_with_a_pattern_in_it_is_a_name(self):
        """`n[1].md` is not n1.md, which the hook refuses."""
        odd, other = self.note("ops", "n[1].md"), self.note("ops", "n1.md", "BAD\n")
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "git diff --cached --name-only >> '%s'\ngit diff --cached | grep -q "
                  "'^+BAD' && exit 1\nexit 0\n" % self.slashes(os.path.join(self.tmp, "asked")))
        self.save("ops", odd)
        self.assertEqual(self.files() & {other, odd}, {odd})
        with open(os.path.join(self.tmp, "asked")) as f:  # the halves: once it stood alone
            self.assertIn(odd, f.read().split("\n"))

    def test_a_hook_that_refuses_everything_is_not_asked_for_ever(self):
        calls = os.path.join(self.tmp, "calls")
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "echo x >> '%s'\necho 'closed today' >&2\nexit 1\n"
                  % self.slashes(calls))
        for i in range(60):
            self.note("ops", "n%d.md" % i)
        self.refused(self.save("ops"), "closed today")
        with open(calls) as f:
            self.assertLess(len(f.readlines()), 30)

    def test_a_hook_that_takes_everything_along(self):
        """S25, `git add -A` at its end: only what is listed goes into git."""
        before = self.git("rev-parse", "HEAD")
        calls = os.path.join(self.tmp, "calls")
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "echo x >> '%s'\ngit add -A\n" % self.slashes(calls))
        out = [self.note("ops", "big.txt", "x" * 300000), self.note("ui", "open.md"),
               self.put("shared/rule.md"), self.put("src/main.c")]
        self.note("ui", "list.md", "open\n")
        note = self.note("ops", "n.md")
        answer = self.save("ops", note)
        self.assertTrue(os.path.exists(calls))
        self.assertEqual((answer.state, answer.commit), ("here", self.git("rev-parse", "HEAD")))
        self.assertEqual(self.git("diff", "--name-only", before, "HEAD"), note)
        self.assertEqual(self.git("rev-parse", "HEAD^"), before)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        for name in out:
            self.assertTrue(os.path.exists(self.path(name)), name)
        self.assertSaved(self.save("ui"), "teams/ui/work/open.md", "teams/ui/work/list.md")

    def test_what_a_hook_has_added_is_not_what_another_branch_has(self):
        """He opens another branch after the first look. What differs there was taken for
        what a hook has added, and the memory's branch was made anew without it."""
        self.git("branch", "old")
        self.save("ops", self.note("ops", "a.md"))
        self.git("switch", "-q", "-c", "topic")
        self.put("README.md", "not reviewed\n")
        self.by_hand("topic")
        self.git("switch", "-q", "main")
        main = self.git("rev-parse", "main")
        for branch in ("topic", "old"):
            for calls in range(1, 60):
                seen = []
                with self.subTest(branch=branch, calls=calls), \
                        At(lambda: self.git("switch", "-q", branch),
                           before=lambda _: seen.append(1) or len(seen) == calls) as at:
                    self.save("ops")
                    self.assertEqual(self.git("rev-parse", "main"), main)
                if not at.done:
                    break
                self.git("switch", "-q", "main")
            self.assertGreater(calls, 10)
            self.assertFalse(at.done, "the save has more calls than were tried")

    def test_what_a_person_takes_back_in_this_moment_stays_so(self):
        for name in ("a.md", "b.md"):
            self.save("ops", self.note("ops", name))
        first = self.git("rev-parse", "HEAD^")
        with At(lambda: self.git("reset", "-q", "--soft", first),
                after=lambda words: "commit" in words):
            self.save("ops", self.note("ops", "c.md"))
        self.assertEqual(self.git("rev-parse", "HEAD"), first)
        self.assertSaved(self.save("ops"), "teams/ops/work/b.md", "teams/ops/work/c.md")

    def test_a_new_name_that_the_hook_refuses_keeps_the_old_one(self):
        """S25: else the note would vanish for all the others."""
        old = self.note("ops", "plan.md", "BAD plan\nline\n")
        self.by_hand()
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "git diff --cached --no-renames | grep -q '^+BAD' && exit 1\nexit 0\n")
        self.move(old, "teams/ops/work/plan 2.md")
        self.refused(self.save("ops"), "plan 2.md", "Until then teams/ops/work/plan.md stays")
        self.assertIn(old, self.files())


class LeftOutTest(SaverTestCase):

    def test_one_file_never_stops_the_others(self):
        good = self.note("ops", "good.md")
        for name, text, why in ((BAD_NAME, "x\n", BAD_NAME_WHY),
                                ("film.mp4", "x\n", "type .mp4"),
                                ("big.md", "x" * 300000, "larger than 256 KiB"),
                                ("new/film.zip", "x\n", "type .zip")):
            bad = self.note("ops", name, text)
            with self.subTest(name=name):
                answer = self.save("ops", bad)
                self.refused(answer, "left out: ", why)
                self.assertFalse(answer.failed, "the rest is in git")
                self.assertNotIn(bad, self.files())
                self.assertIn(good, self.files())
            os.unlink(self.path(bad))

    def test_a_git_folder_of_its_own(self):
        inner = self.path("teams/ops/tool")
        gitenv.git(self.tmp, "init", "-q", inner)
        self.write(os.path.join(inner, "a.md"), "x\n")
        good = self.note("ops", "good.md")
        answer = self.save("ops", good)
        self.assertIn("a git folder of its own", self.told(answer))
        self.assertEqual(answer.state, "here", "what the command wrote is in git")
        self.assertEqual(self.text(good), b"n\n")

    def test_working_files_of_editors(self):
        """They can hold text that nobody has saved. An old one leaves git, for every
        team, and stays on the disk.
        """
        stay = [self.note("ops", n, "unsaved\n") for n in
                (".list.md.swp", "~$plan.docx", "._list.md", "list.md~", "#list.md#")]
        old = self.note("ui", ".list.md.swp", "unsaved\n")
        self.git("add", "-f", old)
        self.git("commit", "-q", "-m", "by an older engine")
        good = [self.note("ops", n) for n in ("a#b.md", "x.swift", "work/.hidden.md")]
        self.assertSaved(self.save("ops", *good), *good)
        self.assertFalse({old, *stay} & self.files())
        self.assertEqual({self.read(f) for f in [old, *stay]}, {b"unsaved\n"})

    def test_logs_only_directly_below_the_team(self):
        keep = self.note("ops", "learnings/logs/keep.md")
        local = self.note("ops", "logs/chat.md")
        self.assertSaved(self.save("ops", keep), keep)
        self.assertNotIn(local, self.files())
        self.git("add", "-f", local)
        self.git("commit", "-q", "-m", "by an older engine")
        self.put(keep, "more\n")
        self.assertSaved(self.save("ops", keep), keep)
        self.assertNotIn(local, self.files())
        self.assertTrue(os.path.exists(self.path(local)))
        self.assertIn("logs/", self.read("teams/ops/.gitignore").decode())

    def test_a_listed_file_that_goes_again(self):
        self.note("ops", "side.md")
        good = self.note("ops", "good.md")
        with At(before=lambda w: "add" in w,
                do=lambda: os.unlink(self.path("teams/ops/work/side.md"))):
            self.assertSaved(self.save("ops", good), good)

    def test_gits_spelling_counts(self):
        """A folder renamed only in case, an accent in two forms. Where the two names
        are one file, git keeps its own name for it. Where they are two, both count.
        """
        for old, new in (("Notes/a.md", "notes/a.md"), ("caf\u00e9.md", "cafe\u0301.md")):
            old, new = self.note("ops", "work/" + old, "1\n"), "teams/ops/work/" + new
            self.by_hand()
            one = os.path.exists(self.path(new))
            top = old.split("/")[3], new.split("/")[3]
            self.move("teams/ops/work/" + top[0], "teams/ops/work/between")
            self.move("teams/ops/work/between", "teams/ops/work/" + top[1])
            self.put(new, "2\n")
            answer = self.save("ops", new)
            with self.subTest(new=new):
                self.assertEqual((self.told(answer), answer.state), ("", "here"))
                self.assertEqual({f for f in self.files() if f in (old, new)},
                                 {old if one else new})
                self.assertEqual(self.text(old if one else new), b"2\n")


class TakenOutByHandTest(SaverTestCase):

    def take_out(self, name):
        self.git("rm", "-q", "--cached", name)
        with open(self.clone.common + "/info/exclude", "a") as f:
            f.write("/%s\n" % name)

    def test_taken_out_of_git_by_hand(self):
        private = self.note("ops", "private.md", "p\n")
        self.by_hand()
        for team in ("ops", "ui"):
            with self.subTest(team=team):
                self.git("add", "-f", private)
                plain_git(self.repo, "commit", "-q", "-m", "back")
                self.take_out(private)
                answer = self.save(team, self.note(team, "n.md", team))
                self.assertIn("out of git, for everybody: teams/ops/work/private.md",
                              self.told(answer))
                self.assertNotIn(private, self.files())
                self.assertEqual(self.read(private), b"p\n")
        self.put(private, "p\npassword\n")
        self.assertSaved(self.save("ops"))
        self.assertNotIn(private, self.files())

    def test_a_kill_in_between_brings_nothing_back(self):
        """The commit that takes it out comes before anything touches git's index."""
        private = self.note("ops", "private.md", "p\n")
        self.by_hand()
        self.take_out(private)

        def stop():
            raise KeyboardInterrupt()
        for word in ("commit-tree", "update-ref", "reset", "add"):
            with self.subTest(before=word), At(before=lambda w: word in w, do=stop):
                with self.assertRaises(KeyboardInterrupt):
                    self.save("ops", self.note("ops", word + ".md"))
            self.assertNotIn(private, self.git("ls-files"))
        self.save("ops")
        self.assertNotIn(private, self.files())

    def test_not_taken_out_of_git(self):
        """An ignored file that git knows, a lost index: no wish of the person."""
        kept = self.note("ops", "kept.md")
        self.by_hand()
        self.put(".gitignore", "kept.md\n")
        os.unlink(self.clone.own + "/index")
        self.assertSaved(self.save("ops", self.note("ops", "n.md")), kept)

    def test_a_save_between_the_two_steps_of_taking_a_note_out(self):
        """`git rm --cached`, a save, the line in .gitignore: what is written into the
        note afterwards stays here."""
        private = self.note("ops", "private.md", "p\n")
        self.by_hand()
        for team in ("ops", "ui"):
            with self.subTest(team=team):
                self.git("add", "-f", private)
                plain_git(self.repo, "commit", "-q", "--allow-empty", "-m", "back")
                self.git("rm", "-q", "--cached", private)
                answer = self.save(team, self.note(team, "n.md", team + "\n"))
                self.assertEqual(answer.state, "here")
                self.assertIn("teams/%s/work/n.md" % team, self.files())
                self.assertNotIn(private, self.git("ls-files"))
                self.assertEqual("private.md: it is half out of git" in self.told(answer),
                                 team == "ops", "only its own team is told")
        self.put(".gitignore", "private.md\n")
        self.put(private, "p\npassword\n")
        self.save("ops", self.note("ops", "m.md"))
        self.assertNotIn(private, self.files())
        self.assertNotIn("password", self.git("log", "-p", "--all"))

    def test_it_is_typed_right_before_the_commit(self):
        private, more = self.note("ops", "private.md", "p\n"), self.note("ops", "n.md")
        self.by_hand()
        for name in (private, more):
            self.put(name, "password\n")
        with At(before=lambda words: "diff" in words,
                do=lambda: self.git("rm", "-q", "--cached", private)) as at:
            answer = self.save("ops")
        self.assertTrue(at.done)
        self.assertIn("half out of git", self.told(answer))
        self.assertEqual(self.text(more), b"password\n")
        self.assertEqual(self.text(private), b"p\n")

    def test_a_note_that_is_half_out_and_is_to_stay_after_all(self):
        note = self.note("ops", "n.md")
        self.by_hand()
        self.git("rm", "-q", "--cached", note)
        self.put(note, "more\n")
        self.refused(self.save("ops", note), "half out of git")
        self.git("add", note)
        self.assertSaved(self.save("ops"), note)
        self.assertEqual(self.git("show", "HEAD:" + note).strip(), "more")


class DeletionThatWaitsTest(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.plan = self.note("ops", "plan.md", "our plan\nsecond line\n")
        self.old = self.note("ops", "old.md", "no longer needed\n")
        self.by_hand()

    def test_renamed_to_a_name_that_stays_out(self):
        """The deletion waits until the text has another place in git."""
        for new, more, waits in ((BAD_NAME, "", True), ("plan.pdf", "", False),
                                 ("plan 2.md", "x" * 300000, False)):
            with self.subTest(new=new):
                self.git("checkout", "-q", "-f", "main")
                text = self.read(self.plan)
                self.move(self.plan, "teams/ops/" + new)
                self.put("teams/ops/" + new, text + more.encode())
                os.unlink(self.path(self.old))
                other = self.note("ops", "other.md", new)
                answer = self.save("ops", other)
                self.assertIn("Until then teams/ops/", self.told(answer))
                self.assertIn(self.plan, self.files())
                self.assertEqual(self.old in self.files(), waits,
                                 "a name that must be put right holds every deletion")
                self.assertEqual(self.text(other), new.encode())
                self.move("teams/ops/" + new, "teams/ops/work/good.md")
                self.put("teams/ops/work/good.md", text)
                self.assertSaved(self.save("ops"), "teams/ops/work/good.md")
                self.assertFalse({self.plan, self.old} & self.files())
                for name, was in ((self.plan, text), (self.old, b"no longer needed\n")):
                    self.put(name, was)
                os.unlink(self.path("teams/ops/work/good.md"))
                self.by_hand()

    def test_a_note_with_a_new_name_and_other_lines(self):
        """Nobody can tell that it is the same note, so no deletion goes out."""
        self.move(self.plan, "teams/ops/" + BAD_NAME)
        self.put("teams/ops/" + BAD_NAME, "another plan\n")
        os.unlink(self.path("teams/ui/work/list.md"))
        told = self.told(self.save("ops"))
        self.assertIn("Until then teams/ops/work/plan.md stays", told)
        self.assertIn(self.plan, self.files())
        self.assertSaved(self.save("ui"))
        self.assertNotIn("teams/ui/work/list.md", self.files(), "other teams go on")

    def test_a_new_name_that_git_ignores(self):
        """It may be meant: the old name goes, and the answer names the file."""
        self.put(".gitignore", "drafts/\n")
        self.move(self.plan, "teams/ops/drafts/plan.md")
        self.assertIn("left out: teams/ops/drafts/plan.md: git ignores it",
                      self.told(self.save("ops")))
        self.assertNotIn(self.plan, self.files())
        self.assertSaved(self.save("ops"))

    def test_a_team_folder_without_its_id(self):
        shutil.rmtree(self.path("teams/ops"))
        new = self.note("ops", "plan.md", "new\n")
        self.refused(self.save("ops", new), "teams/ops has lost its .team-id",
                     "kb-git pull", "git commit -m 'teams/ops has gone' -- teams/ops")
        self.assertEqual(self.text(self.plan), b"our plan\nsecond line\n")
        self.assertSaved(self.save("ui", self.note("ui", "n.md")), "teams/ui/work/n.md")

    def test_all_notes_gone_at_once(self):
        for name in (self.plan, self.old, "teams/ops/work/list.md"):
            os.unlink(self.path(name))
        mine = self.note("ops", "new.md")
        for _ in range(2):  # it is said until they are back or deleted in git
            self.assertIn("3 notes are gone from teams/ops at once",
                          self.told(self.save("ops", mine)))
            self.assertLessEqual({self.plan, self.old, mine}, self.files())
        # He puts one back: the other two still wait.
        self.put(self.plan, "our plan\nsecond line\n")
        self.assertIn("2 notes are gone", self.told(self.save("ops")))
        self.git("commit", "-q", "-m", "old notes deleted", "--",
                 self.old, "teams/ops/work/list.md")
        self.assertSaved(self.save("ops"))
        self.assertNotIn(self.old, self.files())

    def test_a_folder_put_in_order_is_not_emptied(self):
        for name in ("plan.md", "old.md", "list.md"):
            self.move("teams/ops/work/" + name, "teams/ops/work/2026/" + name)
        self.assertSaved(self.save("ops"), "teams/ops/work/2026/plan.md")
        self.assertNotIn(self.plan, self.files())


class WhatTheCommandWroteTest(SaverTestCase):

    def test_written_and_gone_again(self):
        """The writer knows its text: that nothing lies there now is no success."""
        note = "teams/ops/work/n.md"
        answer = saver.save(self.repo, "ops", wrote={note: b"mine\n"})
        self.refused(answer)
        self.assertNotIn("left out", self.told(answer))  # its text is kept, and no lie told
        self.assertEqual(self.shelf[0]["files"], {note: b"mine\n"})

    def test_written_into_a_note_that_leaves_git_with_this_save(self):
        """In one answer: out of git, and not saved. The commit has no text of it."""
        note = self.note("ops", "private.md", "p\n")
        self.by_hand()
        self.put(".gitignore", "private.md\n")
        self.git("rm", "-q", "--cached", note)
        self.put(note, "more\n")
        answer = self.save("ops", note)
        self.refused(answer, "git ignores it")
        self.assertIn("out of git, for everybody", self.told(answer))

    def test_another_text_stands_there_since(self):
        note = self.note("ops", "n.md", "old\n")
        self.by_hand()
        answer = saver.save(self.repo, "ops", wrote={note: b"mine\n"})
        self.refused(answer)
        self.assertEqual(self.shelf[0]["files"], {note: b"mine\n"})
        self.assertEqual(self.text(note), b"old\n")

    def test_git_is_told_not_to_look(self):
        note = self.note("ops", "n.md", "old\n")
        self.by_hand()
        self.git("update-index", "--skip-worktree", note)
        self.put(note, "mine\n")
        self.refused(self.save("ops", note), "git update-index")

    def test_written_where_git_ignores_it(self):
        self.put(".gitignore", "drafts/\n")
        self.refused(self.save("ops", self.note("ops", "drafts/a.md")), "git ignores it")

    def test_a_deletion_by_the_command_does_not_wait(self):
        for name in ("a.md", "list.md"):
            self.note("ops", name)
        self.by_hand()
        gone = ["teams/ops/work/a.md", "teams/ops/work/list.md"]
        for name in gone:
            os.unlink(self.path(name))
        self.assertSaved(self.save("ops", *gone))
        self.assertFalse(set(gone) & self.files())


if __name__ == "__main__":
    unittest.main()
