"""Owning unit file for `agentware_lib.ops.branchword` (R-MOD-06).

A person says on which branch the memory is kept. Notes that lie only on another
branch are named, and a line of git is printed only if nothing comes back with it.
"""

import shutil
import unittest

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase, plain_git

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.branchword as branchword  # noqa: E402
import agentware_lib.ops.savebranch as savebranch  # noqa: E402

ON_PURPOSE = "may have been taken out on purpose"


class WordCase(SaverTestCase):

    def word(self, name=None):
        code, notes = branchword.branch(self.repo, name, limit=0)
        return code, "\n".join(say.saved(s, **p) for s, p in notes)

    def kept_on(self):
        return savebranch.short(savebranch.written(self.clone).get("branch", ""))

    def on_side(self, branch, name, start="main"):
        """An older engine, or a hand, has committed there."""
        self.git("switch", "-q", "-C", branch, "--no-track", start)
        note = self.note("ops", name)
        self.by_hand(name)
        self.git("switch", "-q", "main")
        return note

    def typed(self, said):
        """Type the two lines that the answer prints."""
        line = said.split("type, in a terminal, in the folder ")[1].split("\n")[0]
        for command in line.split(":  ", 1)[1].split("  then  "):
            words = command.split()
            self.assertEqual(words[0], "git")
            done = plain_git(self.repo, *words[1:])
            self.assertEqual(done.returncode, 0, done.stderr)


class SaidTest(WordCase):

    def test_where_the_memory_is_kept_and_where_it_goes(self):
        code, said = self.word()
        self.assertEqual((code, said), (0, (
            "memfor: this memory is kept on branch main. It goes to origin, branch main "
            "there (%s)." % self.slashes(self.hub))))
        self.assertEqual(self.kept_on(), "", "asking writes nothing")
        self.git("remote", "remove", "origin")
        self.assertIn("It follows no server", self.word()[1])

    def test_a_password_is_never_shown(self):
        self.git("remote", "set-url", "origin", "https://ana:word-1@example.invalid/n.git")
        for said in (self.word()[1], self.word("main")[1]):
            self.assertIn("https://example.invalid/n.git", said)
            self.assertNotIn("word-1", said)

    def test_nobody_knows(self):
        self.git("branch", "topic")
        self.git("remote", "remove", "origin")
        code, said = self.word()
        self.assertEqual(code, 125)
        self.assertIn("(here: main, topic)", said)

    def test_git_leads_to_another_place_now(self):
        """A person says which one is meant, and gets the line that leads back."""
        self.word("main")
        old = self.slashes(self.hub)
        cases = (
            # a fork took the name: the old place has a name of its own
            ([["remote", "rename", "origin", "old"],
              ["remote", "add", "origin", "/srv/fork"],
              ["config", "branch.main.remote", "origin"]],
             "git config branch.main.remote old"),
            # the same remote has a new address
            ([["remote", "set-url", "origin", "/srv/new"]],
             "git remote set-url origin " + say.quote(old)),
            # no remote leads there any more, and git sends the branch nowhere
            ([["remote", "remove", "origin"]],
             "git remote add origin %s  then  git config branch.main.remote origin  then  "
             "git config branch.main.merge refs/heads/main" % say.quote(old)),
            # another branch there
            ([["config", "branch.main.merge", "refs/heads/trunk"]],
             "git config branch.main.merge refs/heads/main"),
            # a setting turns the address
            ([["config", "url./srv/other.insteadOf", old]],
             "git config --get-regexp insteadof"))
        settings = self.clone.common + "/config"
        with open(settings, "rb") as f:
            before = f.read()
        for commands, line in cases:
            with self.subTest(line=line):
                for command in commands:
                    self.git(*command)
                code, said = self.word()
                self.assertEqual(code, 125)
                self.assertIn("To stay with %s:  %s" % (old, line), said)
                with open(settings, "wb") as f:
                    f.write(before)
        self.assertEqual(self.word()[0], 0)

    def test_no_repository_and_a_save_at_work(self):
        plain = self.folder("plain")
        self.assertEqual(branchword.branch(plain),
                         (125, [("branch, no repository", {})]))
        with gitenv.Lock(self.clone.save_lock, 1):
            code, said = self.word("main")
        self.assertEqual(code, 125)
        self.assertIn("another save is at work (process ", said)
        self.assertEqual(self.kept_on(), "")


class NotedTest(WordCase):

    def test_a_person_says_it_once(self):
        self.git("branch", "topic")
        code, said = self.word("topic")
        self.assertEqual((code, self.kept_on()), (0, "topic"))
        self.assertIn("kept on branch topic from now on. It follows no server", said)
        self.assertIn("kept on branch topic.", self.word()[1])

    def test_what_is_refused(self):
        self.git("switch", "-q", "--orphan", "empty")
        self.put("README.md")
        self.by_hand("no memory here")
        self.git("switch", "-q", "-c", "pages", "main")
        self.put("site/x.html")
        self.by_hand("other work")
        self.git("switch", "-q", "main")
        for name, why in (("none", "there is no branch none here"),
                          ("empty", "branch empty holds no memory"),
                          ("pages", "branch pages also holds site, which is no memory")):
            code, said = self.word(name)
            self.assertEqual((code, self.kept_on()), (125, ""), name)
            self.assertIn(why, said)
            self.assertIn("Nothing was changed", said)

    def test_a_branch_without_a_commit(self):
        """Refused like one without the memory, as long as another one holds it."""
        self.git("switch", "-q", "--orphan", "unborn")
        self.assertEqual(self.word("unborn")[0], 125)
        new = self.folder("new")
        gitenv.git(new, "init", "-q", "-b", "main")
        self.assertEqual(branchword.branch(new, "main")[0], 0)

    def test_a_name_that_a_shell_could_run(self):
        self.on_side("x;y", "mine.md")
        self.git("branch", "-q", "--unset-upstream", "main")
        code, said = self.word("main")
        self.assertEqual(code, 0)
        self.assertIn("git merge --ff --no-edit 'x;y'", said)

    def test_the_memory_of_one_person_beside_older_work(self):
        """The question names what would go out; his word answers it."""
        shutil.rmtree(self.path("teams"))
        self.put("src/app.py")
        self.by_hand("code")
        self.put("MAIN.md")
        self.by_hand("a memory")
        self.clone = gitenv.Clone(self.repo)
        self.assertTrue(self.clone.flat)
        self.assertIn("this folder held src before the memory was made in it", self.word()[1])
        self.assertEqual((self.word("main")[0], self.kept_on()), (0, "main"))
        self.assertEqual(self.word()[0], 0)

    def test_beside_other_work(self):
        """Without a name, and for a branch with code, the word names what is there."""
        self.put("src/app.py")
        self.by_hand("code")
        code, said = self.word()
        self.assertEqual(code, 125)
        self.assertIn("this repository also holds src", said)
        self.assertEqual(self.word("main")[0], 125)
        # An old branch holds the memory alone: then a person may mean this one.
        self.git("branch", "old", "main~1")
        code, said = self.word("main")
        self.assertEqual((code, self.kept_on()), (0, "main"))
        self.assertIn("But this repository also holds src", said)


class NotesElsewhereTest(WordCase):

    def test_what_was_never_sent_comes_over_first(self):
        """The printed lines, typed as they stand, bring the notes over."""
        self.word("main")
        self.git("branch", "next")
        note = self.note("ops", "mine.md")
        self.by_hand()
        code, said = self.word("next")
        self.assertEqual((code, self.kept_on()), (125, "main"))
        self.assertIn("branch main holds notes that are not on the server and not on "
                      "branch next: teams/ops/work/mine.md. Nothing was changed.", said)
        self.typed(said)
        self.assertIn(note, self.files("next"))
        code, said = self.word("next")
        self.assertEqual((code, self.kept_on()), (0, "next"))
        self.assertNotIn("git merge", said)

    def test_what_was_sent_may_have_been_taken_out(self):
        """`next` does not hold the last state of the server: no line of git."""
        self.git("branch", "next")
        note = self.note("ops", "sent.md")
        self.by_hand()
        self.word("main")
        self.git("push", "-q", "origin", "main")
        code, said = self.word("next")
        self.assertEqual((code, self.kept_on()), (0, "next"))
        self.assertIn("branch main holds notes that are not on branch next: " + note, said)
        self.assertIn(ON_PURPOSE, said)
        self.assertNotIn("git merge", said)

    def test_two_beginnings_are_never_mixed(self):
        self.word("main")
        self.git("switch", "-q", "--orphan", "anew")
        self.note("ops", ".team-id", "id-ops\n")
        self.by_hand("made anew")
        self.git("switch", "-q", "main")
        self.note("ops", "mine.md")
        self.by_hand()
        code, said = self.word("anew")
        self.assertEqual((code, self.kept_on()), (125, "main"))
        self.assertIn("The two have no common beginning", said)
        self.assertNotIn("git merge", said)

    def test_the_word_names_what_other_branches_hold(self):
        first = self.on_side("draft", "d.md")
        self.on_side("idea", "i.md")
        for name in (None, "main", None):
            code, said = self.word(name)
            self.assertEqual(code, 0)
            self.assertIn("branch draft holds notes that are not on the server and not "
                          "on branch main: %s." % first, said)
            self.assertIn("The same holds for: idea. To bring them along, type", said)
        self.typed(said)
        self.assertIn(first, self.files("main"))
        self.assertNotIn("draft", self.word()[1])

    def test_a_branch_that_was_sent_is_not_named(self):
        self.on_side("sent", "s.md")
        self.git("push", "-q", "-u", "origin", "sent")
        self.git("remote", "set-head", "origin", "main")
        code, said = self.word()
        self.assertEqual(code, 0)
        self.assertNotIn("sent", said)

    def test_only_a_commit_of_ones_own_is_known_to_be_new(self):
        """git's log of the branch says that it received something from elsewhere."""
        self.on_side("other", "o.md")
        self.git("branch", "got", "main")
        main = "refs/heads/main"
        self.assertTrue(branchword.holds_all(self.clone, "refs/heads/other", main))
        self.git("switch", "-q", "got")
        self.git("merge", "-q", "other")
        self.git("switch", "-q", "main")
        self.assertFalse(branchword.holds_all(self.clone, "refs/heads/got", main))


if __name__ == "__main__":
    unittest.main()
