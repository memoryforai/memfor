"""Owning unit file for `agentware_lib.ops.saveadded` (R-MOD-06).

What a hook puts into memfor's commit, also if the computer goes off right after it.
"""

import os
import unittest

from tests.unit.ops._key_forms import FORMS
from tests.unit.ops._saver_support import At, SaverTestCase
from tests.unit.ops._send_support import SendTestCase

import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402
import agentware_lib.ops.branchword as branchword  # noqa: E402
import agentware_lib.ops.saveadded as saveadded  # noqa: E402
import agentware_lib.ops.typedword as typedword  # noqa: E402

KEY = FORMS["an AWS key"][0]
TOC, OPEN, FILM = "teams/ops/work/TOC.md", "teams/ui/work/open.md", "teams/ops/work/talk.har"


def stop():
    raise KeyboardInterrupt()


class HookTestCase(SaverTestCase):

    def pre_commit(self, does):
        self.hook(self.clone.common + "/hooks", "pre-commit", does + "\nexit 0\n")

    def note_is_there(self):
        return os.path.exists(self.clone.own + saveadded._NOTE)

    def new(self, before):
        return set(self.git("diff", "--name-only", before, "HEAD").split())


class LookBackTest(HookTestCase):

    def test_the_words_and_the_author_stay(self):
        """commit-msg adds a line that the server may ask for."""
        self.pre_commit("git add -A")
        self.hook(self.clone.common + "/hooks", "commit-msg",
                  "echo 'Ticket: KB-1' >> \"$1\"\n")
        self.put(OPEN)
        self.git("config", "user.name", "Ana")
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note)
        self.assertNotIn(OPEN, self.files())
        said = self.git("log", "-1", "--format=%an%n%B")
        self.assertIn("Ticket: KB-1", said)
        self.assertIn(gitobjects.MARK, said)
        self.assertTrue(said.startswith("Ana\nchore(ops): save"))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_a_list_that_the_hook_keeps_stays_in_the_commit(self):
        """It is a file of my team, and a save would take it along itself."""
        self.pre_commit("ls teams/ops > %s; git add %s" % (TOC, TOC))
        before = self.git("rev-parse", "HEAD")
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note, TOC)
        self.assertEqual(self.new(before), {note, TOC})
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_such_a_list_with_a_key_or_in_another_team_does_not(self):
        for name, text in ((TOC, KEY), ("teams/ui/work/TOC.md", "x"), ("TOC.md", "x"),
                           (FILM, "x"), ("teams/ops/index.json", "x")):
            with self.subTest(name=name):
                self.pre_commit("echo %s > %s; git add -f %s" % (text, name, name))
                before = self.git("rev-parse", "HEAD")
                note = self.note("ops", "n.md", name)
                self.save("ops", note)
                self.assertEqual(self.new(before), {note})
                os.unlink(self.path(name))

    def test_a_hook_that_refuses_a_text_and_adds_all_the_same(self):
        """The attack of task 16: it checks the notes, formats them and stages all that is
        there. The refused note came in with another one, and nobody was told.
        """
        for adds in ("git add -u", "git add -A"):
            for names in (("a.md", "z.md"), ("z.md", "a.md"), ("m.md", "a.md", "k.md", "z.md")):
                bad, *good = (self.note("ops", name) for name in names)
                self.by_hand()
                self.put(bad, "a private word\n")
                for name in good:
                    self.put(name, "%s %s\n" % (adds, names))
                self.hook(self.clone.common + "/hooks", "pre-commit", (
                    "git diff --cached | grep -q '^+a private word' && "
                    "{ echo no; exit 1; }\n%s\nexit 0\n" % adds))
                with self.subTest(adds=adds, names=names):
                    answer = self.save("ops", good[0])
                    self.assertIn(bad, self.told(answer))
                    self.assertNotIn("private", self.git("log", "-p", "--format="))
                    for name in good:
                        self.assertEqual(self.text(name), self.read(name))
                    self.assertFalse(self.note_is_there())
                self.hook(self.clone.common + "/hooks", "pre-commit", "exit 0\n")
                self.put(bad)

    def test_a_note_that_is_half_out_of_git_does_not_come_back(self):
        """`git rm --cached` was typed, the line in .gitignore not yet, and a hook adds
        everything."""
        private, theirs = self.note("ops", "private.md", "p\n"), "teams/ui/work/list.md"
        self.by_hand()
        self.git("rm", "-q", "--cached", private, theirs)
        for name in (private, theirs):
            self.put(name, "password\n")
        self.pre_commit("git add -A; ls teams/ops > %s; git add %s" % (TOC, TOC))
        for n in range(2):
            note = self.note("ops", "n%d.md" % n)
            self.assertIn("half out of git", self.told(self.save("ops", note)))
            self.assertLessEqual({note, TOC}, self.files())
            self.assertNotIn("password", self.git("log", "-p", "--all"))
            self.assertEqual(set(self.git("diff", "--cached", "--name-only").split()),
                             {private, theirs})

    def test_a_folder_that_has_taken_the_name_of_a_note(self):
        """The note goes with that commit. No hook has done that, git has to."""
        self.note("ops", "work/trace", "t\n")
        self.by_hand()
        os.unlink(self.path("teams/ops/work/trace"))
        inside = self.note("ops", "work/trace/ok.md")
        self.note("ops", "work/trace/film.har")
        self.save("ops", inside)
        self.assertIn(inside, self.files())
        self.assertNotIn("teams/ops/work/trace", self.files())

    def test_what_the_hook_deletes_stays(self):
        self.pre_commit("git rm -q --cached teams/ui/work/list.md")
        self.assertSaved(self.save("ops", self.note("ops", "n.md")), "teams/ui/work/list.md")

    def test_a_note_that_is_away_while_git_commits(self):
        """A program puts it aside and writes it anew. git reads the folder once more for its
        commit, and would delete the note for everybody.
        """
        list_ = "teams/ops/work/list.md"
        old = self.text(list_)
        for new in (old + b"a line\n", old + b"two lines\n"):
            note = self.put(list_, new)
            other = self.note("ops", "n%d.md" % len(new))
            path = self.path(note)
            with At(lambda: os.rename(path, path + "~"), before=lambda words: "commit" in words), \
                    At(lambda: os.rename(path + "~", path), after=lambda words: "commit" in words):
                self.save("ops")
            self.assertEqual(self.text(list_), old)
            self.assertIn(other, self.files())
            self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
            with open(path, "rb") as f:
                self.assertEqual(f.read(), new)
            old = new
            self.save("ops")
            self.assertEqual(self.text(list_), new)

    def test_a_note_that_is_away_while_memfor_looks(self):
        """The deletion is staged as a real one, and at the commit the note is there again."""
        list_, path = "teams/ops/work/list.md", self.path("teams/ops/work/list.md")
        old = self.text(list_)
        os.rename(path, path + "~")
        with At(lambda: os.rename(path + "~", path), before=lambda words: "commit" in words):
            self.save("ops", self.note("ops", "n.md"))
        self.assertEqual(self.text(list_), old)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        os.unlink(path)
        self.save("ops")
        self.assertIsNone(self.text(list_))

    def test_the_commits_of_a_person_above_it_stay_his(self):
        self.pre_commit("git add teams/ui")
        self.put(OPEN, "open\n")

        def he():
            os.unlink(self.clone.common + "/hooks/pre-commit")
            self.put("README.md", "his\n")
            self.git("add", "README.md")
            self.git("commit", "-q", "-m", "his own words")
        note = self.note("ops", "n.md")
        with At(he, after=lambda words: "commit" in words):
            self.save("ops", note)
        self.assertEqual(self.git("log", "--format=%s", "-3").split("\n"),
                         ["his own words", "chore(ops): save", "the beginning"])
        self.assertEqual(self.text("README.md"), b"his\n")
        self.assertEqual(self.text(note), self.read(note))
        self.assertNotIn(OPEN, self.files("HEAD^") | self.files())

    def test_what_a_person_commits_above_it_goes(self):
        """The same file: from his commit on it is his wish."""
        self.pre_commit("git add teams/ui")
        self.put(OPEN, "open\n")

        def he():
            os.unlink(self.clone.common + "/hooks/pre-commit")
            self.put(OPEN, "done\n")
            self.git("commit", "-q", "-a", "-m", "his")
            self.git("reset", "-q")
            self.git("add", OPEN)
            self.git("commit", "-q", "--allow-empty", "-m", "his")
        with At(he, after=lambda words: "commit" in words):
            self.save("ops", self.note("ops", "n.md"))
        self.assertEqual(self.text(OPEN), b"done\n")
        self.assertIsNone(self.text(OPEN, "HEAD^^"))

    def test_an_old_commit_of_memfor_on_another_branch_is_not_touched(self):
        """The attack of task 16: beside code, `git switch` in the middle of a save took
        the branch's own commits for what a hook had added, and made one of all."""
        self.git("branch", "feature")
        self.git("switch", "-q", "feature")
        self.save("ops", self.note("ops", "old.md"))
        self.put("src/main.c")
        self.by_hand("code")
        self.git("switch", "-q", "main")
        self.put("lib/a.c")
        self.by_hand("more code")
        feature, main = (self.git("rev-parse", b) for b in ("feature", "main"))
        note = self.note("ops", "new.md")
        with At(lambda: self.git("switch", "-q", "feature"),
                after=lambda words: "commit" in words) as at:
            self.save("ops", note)
        self.assertTrue(at.done)
        self.assertEqual(self.git("rev-parse", "feature"), feature)
        self.assertEqual(self.git("rev-parse", "main^"), main)

    def test_the_note_goes_with_the_save(self):
        self.save("ops", self.note("ops", "n.md"))
        self.assertFalse(self.note_is_there())
        self.save("ops")
        self.assertFalse(self.note_is_there())

    def test_gits_log_names_these_commits_and_counts_them_as_mine(self):
        self.git("branch", "other")
        self.save("ops", self.note("ops", "n.md"))
        self.assertRegex(self.git("reflog", "-1", "--format=%gs"),
                         r"^commit \(memfor [0-9a-f]{16}\): chore\(ops\): save$")
        self.assertTrue(branchword.holds_all(
            self.clone, "refs/heads/main", "refs/heads/other"))


class KillTest(SendTestCase, HookTestCase):

    def killed(self, team="ops"):
        with At(stop, after=lambda words: "commit" in words):
            with self.assertRaises(KeyboardInterrupt):
                self.save(team, self.note(team, "n.md"))
        self.assertTrue(self.note_is_there())

    def nothing_out(self, *names):
        self.assertFalse(self.note_is_there())
        sent = self.server("log", "--all", "--name-only", "--format=").split()
        self.assertFalse(set(names).intersection(sent))
        self.assertEqual({n for n in names if os.path.exists(self.path(n))}, set(names))

    def test_after_a_kill_the_next_save_looks_back(self):
        self.pre_commit("git add -A")
        self.put(OPEN)
        self.put(FILM)
        self.killed()
        self.assertIn(OPEN, self.files())
        self.saves("ops", self.note("ops", "m.md"))
        self.assertIn("left out: " + FILM, self.told(self.saved))
        self.assertEqual(self.there("teams/ops/work/n.md"), b"n\n")
        self.nothing_out(OPEN, FILM)
        self.assertSent(self.saves("ui"), OPEN)

    def test_a_send_alone_looks_back_too(self):
        self.pre_commit("git add -A")
        self.put(OPEN)
        self.killed()
        self.assertSent(self.send(), "teams/ops/work/n.md")
        self.nothing_out(OPEN)

    def test_a_typed_word_too(self):
        self.pre_commit("git add -A")
        self.put(OPEN)
        self.killed()
        typedword._first(self.clone, "ops")
        self.assertNotIn(OPEN, self.files())
        self.nothing_out(OPEN)

    def test_a_key_that_stays_on_another_branch_is_named(self):
        """The attack of task 16, round 45: main is made anew without the key, and a branch
        that was opened meanwhile still has the commit.
        """
        self.pre_commit("git add -A")
        self.note("ops", "key.md", KEY)
        self.killed()
        self.assertIn("teams/ops/work/key.md", self.files())
        self.git("branch", "side")
        self.saves("ops")
        told = ("a hook has put what looks like a key into branch side: "
                "teams/ops/work/key.md. Do not send that branch as it is.")
        self.assertIn(told, self.told(self.saved))
        self.saves("ops")
        self.assertNotIn(told, self.told(self.saved))
        self.assertIsNone(self.there("teams/ops/work/key.md"))

    def test_a_commit_that_lands_on_another_branch_with_a_key(self):
        self.pre_commit("git add -A")
        self.note("ops", "key.md", KEY)
        self.git("branch", "side")
        with At(lambda: self.git("switch", "-q", "side"), before=lambda w: "commit" in w):
            self.saves("ops", self.note("ops", "n.md"))
        self.assertIn("looks like a key into branch side: teams/ops/work/key.md",
                      self.told(self.saved))

    def test_a_branch_without_a_key_is_nobodys_business(self):
        self.pre_commit("git add -A")
        self.put(OPEN)
        self.killed()
        self.git("branch", "side")
        self.saves("ops")
        self.assertNotIn("branch side", self.told(self.saved))

    def test_a_kill_while_it_is_put_right(self):
        self.pre_commit("git add -A")
        self.put(OPEN)
        for word in ("hash-object", "update-ref", "reset"):
            self.put("teams/ops/work/n.md", word)
            with self.subTest(after=word):
                with At(stop, after=lambda words: "commit" in words):
                    with self.assertRaises(KeyboardInterrupt):
                        self.save("ops")
                with At(stop, after=lambda words, word=word: word in words):
                    with self.assertRaises(KeyboardInterrupt):
                        saveadded.settle(self.clone, print)
                self.assertSent(self.send(), "teams/ops/work/n.md")
                self.nothing_out(OPEN)

    def test_the_branch_has_got_another_name_since(self):
        """The attack of task 16, round 76: the note `saving` asked for a branch that is
        gone, and no save came to its end any more. What the hook has added goes all the same.
        """
        self.pre_commit("git add -A")
        self.put(OPEN)
        self.killed()
        self.git("branch", "-m", "main", "work")
        self.saves("ops", self.note("ops", "m.md"))
        self.assertNotIn(OPEN, self.files())
        self.nothing_out(OPEN)
        self.assertIn("teams/ops/work/m.md", self.files())

    def test_the_branch_gets_another_name_in_the_middle_of_a_save(self):
        self.pre_commit("git add -A")
        self.put(OPEN)
        for name, moment in (("one", "commit"), ("two", "update-ref")):
            note = self.note("ops", name + ".md")
            with self.subTest(moment), At(
                    lambda name=name: self.git("branch", "-m", name),
                    after=lambda w, moment=moment: moment in w):
                self.saves("ops", note)
            self.saves("ops")
            self.assertIn(note, self.files())
            self.nothing_out(OPEN)
        self.assertNotIn(OPEN, self.files())

    def test_a_key_that_came_in_at_the_last_moment(self):
        note = self.note("ops", "key.md", "fine\n")
        with At(lambda: self.note("ops", "key.md", KEY), before=lambda w: "commit" in w):
            with At(stop, after=lambda words: "commit" in words):
                with self.assertRaises(KeyboardInterrupt):
                    self.save("ops")
        self.assertIn(note, self.files())
        self.assertSent(self.send())
        self.nothing_out(note)

    def test_a_note_that_cannot_be_read_stops_nobody(self):
        for text in ("", "{", "null", "{}"):
            os.makedirs(self.clone.own + "/memfor", exist_ok=True)
            with open(self.clone.own + saveadded._NOTE, "w") as f:
                f.write(text)
            with self.subTest(text=text):
                self.assertIsNone(saveadded.settle(self.clone, self.fail))


if __name__ == "__main__":
    unittest.main()
