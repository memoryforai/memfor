"""What stands in the way of a save of `agentware_lib.ops.saver`: another branch, open
work of the person, a move that a kill has cut, a git that fails. The save itself:
`test_saver.py`.
"""

import os
import sys
import types
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import LIST, At, SaverTestCase, plain_git
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savewaits as savewaits  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402
import agentware_lib.ops.shelfcopy as shelfcopy  # noqa: E402


class FullDiskTest(SaverTestCase):

    def test_it_is_said_and_the_next_save_takes_the_note_along(self):
        note = self.note("ops", "n.md")
        with mock.patch.object(gitenv.programrun.tempfile, "TemporaryFile",
                               side_effect=OSError(28, "No space left on device")):
            self.refused(self.save("ops"), "not in git yet", "No space left on device")
        self.assertSaved(self.save("ops"), note)


class BranchTest(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.save("ops", self.note("ops", "first.md"))

    def test_another_branch_is_open(self):
        self.git("switch", "-q", "-c", "topic")
        note, top = self.note("ops", "n.md"), self.git("rev-parse", "topic")
        self.refused(self.save("ops", note), "branch topic is open", "kept on branch main")
        self.assertEqual(self.git("rev-parse", "topic"), top)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        refusal, files = savewaits.waiting(self.repo, "ops")
        self.assertEqual((refusal.situation, files), ("other branch", [note]))
        self.git("switch", "-q", "main")
        self.assertIsNone(savewaits.waiting(self.repo, "ops"))
        self.assertSaved(self.save("ops"), note)

    def test_another_branch_is_opened_at_the_commit(self):
        """That branch keeps what it got; the text gets a copy."""
        self.git("branch", "topic")
        note = self.note("ops", "n.md", "mine\n")
        with At(before=lambda w: "commit" in w,
                do=lambda: self.git("switch", "-q", "topic")):
            self.refused(self.save("ops", note), "branch topic was opened during this "
                         "save", "kept on branch main", "/shelf/1")
        self.assertEqual(self.shelf[0]["files"], {note: b"mine\n"})
        self.assertIsNone(self.text(note, "main"))

    def test_another_branch_is_opened_right_after_the_commit(self):
        self.git("branch", "topic")
        note = self.note("ops", "n.md", "mine\n")
        with At(after=lambda w: "commit" in w,
                do=lambda: self.git("switch", "-q", "topic")):
            self.assertEqual(self.save("ops", note).state, "here")
        self.assertEqual(self.text(note, "main"), b"mine\n")
        self.assertEqual(self.shelf, [])

    def test_nobody_guesses_the_branch(self):
        other = self.folder("other")
        gitenv.git(other, "clone", "-q", self.slashes(self.hub), ".")
        gitenv.git(other, "remote", "set-head", "origin", "-d")
        gitenv.git(other, "switch", "-q", "-c", "topic", "origin/main")
        with open(os.path.join(other, "teams", "ops", "n.md"), "w") as f:
            f.write("x\n")
        answer = saver.save(other, "ops")
        self.refused(answer, "does not know on which branch", "kb-git branch NAME",
                     "(here: main, topic)")
        self.assertEqual(gitenv.line(other, "ls-files", "teams/ops/work/n.md"), "")


class OpenWorkTest(SaverTestCase):

    def clash(self, *words):
        """Two branches change one line; `words` is the git command that meets both."""
        self.git("switch", "-q", "-c", "side")
        self.put("teams/ui/work/list.md", "side\ntwo\nthree\n")
        self.by_hand("side")
        self.git("switch", "-q", "main")
        self.put("teams/ui/work/list.md", "main\ntwo\nthree\n")
        self.by_hand("main")
        self.assertNotEqual(plain_git(self.repo, *words).returncode, 0)

    def test_what_is_written_during_an_open_rebase(self):
        """Giving it up sets every known file back, so there is a copy."""
        self.clash("rebase", "side")
        known, new = "teams/ops/work/list.md", self.note("ops", "n.md", "new\n")
        self.put(known, LIST + b"written meanwhile\n")
        film = self.note("ops", "film.mp4", "x\n")
        answer = self.save("ops", known, new)
        self.refused(answer, "you have an open rebase", "a copy lies in /shelf/1",
                     "no copy was made of teams/ops/work/film.mp4: type .mp4")
        self.assertEqual(self.shelf[0]["files"],
                         {known: LIST + b"written meanwhile\n", new: b"new\n"})
        self.assertNotIn(film, self.shelf[0]["files"])
        self.assertEqual((self.shelf[0]["work"], self.shelf[0]["team"]), ("rebase", "ops"))
        self.assertTrue(os.path.isdir(self.clone.own + "/rebase-merge"))
        self.git("rebase", "--abort")
        os.unlink(self.path(film))
        self.assertSaved(self.save("ops"), new)

    def test_a_large_known_file_is_copied_too(self):
        big = self.note("ops", "history.md", "x\n")
        self.by_hand()
        self.clash("merge", "side")
        self.put(big, "x" * 300000)
        self.save("ops", big)
        self.assertEqual(len(self.shelf[0]["files"][big]), 300000)

    def test_a_shelf_that_fails_the_answer_says_that_there_is_no_copy(self):
        self.clash("merge", "side")
        note = self.note("ops", "n.md")
        with mock.patch.object(shelfcopy, "copy",
                               side_effect=OSError(28, "No space left on device")):
            self.refused(self.save("ops", note), "you have an open merge",
                         "no copy was made of teams/ops/work/n.md: No space left")

    def test_no_branch_is_open(self):
        self.git("switch", "-q", "--detach")
        note = self.note("ops", "n.md")
        self.refused(self.save("ops", note), "no branch is open in this folder")
        self.assertNotIn(note, self.files())


class Killed(BaseException):
    """The process is gone: nothing of it goes on, no clean-up either."""


class CutMoveTest(SendTestCase):
    """S22: a kill while git writes the news into the folder. Afterwards one file is
    half, one is missing, one is new, and the branch stands where it stood.
    """

    HIS = {OPS_LIST: lines("his"), "teams/ui/work/list.md": lines("his"),
           "teams/ui/work/new.md": "new text\n"}

    def setUp(self):
        super().setUp()
        self.first_save()
        self.he(self.HIS)
        index = self.clone.own + "/index"

        def die():
            with open(index, "rb") as f:
                old = f.read()
            self.git("read-tree", "-m", "-u", "HEAD", "refs/memfor/server")
            self.put(OPS_LIST, b"his\nt")
            os.unlink(self.path("teams/ui/work/list.md"))
            with open(index, "wb") as f:
                f.write(old)
            raise Killed()

        with At(before=lambda w: "--ff-only" in w, do=die), self.assertRaises(Killed):
            self.saves("ops", self.note("ops", "mine.md"))
        self.assertTrue(os.path.exists(self.clone.moving))

    def assertAllThere(self):
        self.assertFalse(os.path.exists(self.clone.moving))
        self.assertEqual(self.git("status", "--porcelain", "-uno"), "")
        for name, text in self.HIS.items():
            self.assertEqual(self.read(name), self.there(name), name)
            self.assertEqual(self.there(name).decode(),
                             text if isinstance(text, str) else text.decode())

    def test_the_next_save_puts_it_right(self):
        note = self.note("ops", "next.md")
        self.put("notes.txt", b"staged\n")
        self.git("add", "notes.txt")
        self.assertIsNone(savewaits.waiting(self.repo, "ops"))
        self.assertSent(self.saves("ops", note), note, "teams/ops/work/mine.md")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "notes.txt")
        self.git("rm", "-q", "--cached", "notes.txt")
        self.assertAllThere()

    def test_a_typed_pull_puts_it_right(self):
        sent = savesend.pull(self.repo)
        # Half a text can also be one that a person has shortened since.
        self.assertEqual(([s for s, _ in sent.notes], sent.state), (["cut move, kept"], "here"))
        self.assertAllThere()

    def test_what_was_written_since_arrives(self):
        self.put(OPS_LIST, lines("his", "mine since"))
        self.assertSent(self.saves("ops", OPS_LIST), OPS_LIST)
        self.assertEqual(self.there(OPS_LIST), lines("his", "mine since"))

    def test_the_person_has_put_it_right_himself(self):
        self.git("reset", "-q", "--hard")
        self.assertSent(self.saves("ops", self.note("ops", "next.md")))
        self.assertAllThere()

    def test_a_file_that_cannot_be_put_back(self):
        """Nothing goes into git, or the missing file would count as deleted."""
        real, note = gitenv.git, self.note("ops", "next.md")
        top = self.git("rev-parse", "HEAD")
        with mock.patch.object(gitenv, "git", lambda folder, *words, **how: real(
                folder, *(["version"] if words[0] == "checkout-index" else words),
                **how)):
            answer = self.save("ops", note)
            sent = self.send("ops", saved=answer)
        self.refused(answer, "a move of this folder was cut, and %s cannot be written "
                     "back. The next save tries again" % OPS_LIST)
        self.assertEqual(self.git("rev-parse", "HEAD"), top)
        self.assertEqual((sent.state, sent.why[0]), ("here", "a cut move, one file"))
        self.assertTrue(os.path.exists(self.clone.moving))
        self.assertSent(self.saves("ops", note), note)
        self.assertAllThere()

    def test_a_note_of_the_move_that_cannot_be_read(self):
        """S30: nobody knows which files are missing, so nothing goes into git."""
        with open(self.clone.moving, "rb") as f:
            kept = f.read()
        self.write(self.clone.moving, '{"fr')
        note = self.note("ops", "next.md")
        self.refused(self.save("ops", note), "memfor's note of it cannot be read: "
                     + self.clone.moving, "git status", "delete that note")
        refusal, files = savewaits.waiting(self.repo, "ops")
        self.assertEqual(refusal.situation, "a cut move")
        self.assertIn(note, files)
        with open(self.clone.moving, "wb") as f:
            f.write(kept)
        self.assertSent(self.saves("ops", note), note)


class GitThatFailsTest(SaverTestCase):

    def dead_at(self, number):
        """The git call with this number is killed -> (the patch, its counter)."""
        real, seen = gitenv.git, []

        def git(folder, *words, **how):
            seen.append(words)
            if len(seen) == number:
                raise_ = how.get("ok", True)
                done = types.SimpleNamespace(returncode=-9, stdout=b"", stderr=b"")
                if raise_:
                    raise gitenv.GitError(gitenv.why(done))
                return done
            return real(folder, *words, **how)
        return mock.patch.object(gitenv, "git", git), seen

    def test_a_question_that_git_does_not_answer(self):
        """At every single call: no answer is no "no", so nothing goes to a branch
        that happens to be open, and no file or hook is to blame.
        """
        self.save("ops", self.note("ops", "first.md"))
        self.git("switch", "-q", "-c", "topic")
        note, heads = self.note("ops", "n.md"), self.git("for-each-ref", "refs/heads")
        number = 0
        while True:
            number += 1
            patch, seen = self.dead_at(number)
            with patch:
                answer = self.save("ops", note)
            with self.subTest(call=number):
                self.assertEqual(answer.state, "folder")
                self.assertEqual(self.git("for-each-ref", "refs/heads"), heads)
                self.assertNotIn("hook", self.told(answer))
            if len(seen) < number:
                break
        self.assertGreater(number, 5)

    def test_git_ended_by_a_signal(self):
        for word in ("add", "commit"):
            note, real = self.note("ops", word + ".md"), gitenv.git
            dead = types.SimpleNamespace(returncode=-9, stdout=b"", stderr=b"")
            with mock.patch.object(gitenv, "git", lambda folder, *w, **how: (
                    dead if word in w else real(folder, *w, **how))):
                self.refused(self.save("ops", note),
                             "not in git yet: git ended with -9")
            self.assertSaved(self.save("ops", note), note)

    def test_a_git_that_fails_is_not_no_git(self):
        note = self.note("ops", "n.md")
        self.write(self.clone.common + "/config", "[core\n")
        answer = self.save("ops", note)
        self.assertEqual((answer.state, answer.failed), ("folder", True))
        self.assertIn("not in git yet: ", self.told(answer))
        self.assertEqual(savewaits.waiting(self.repo, "ops")[1], [])

    def test_a_fault_of_memfor_itself(self):
        note = self.note("ops", "n.md")

        def fault():
            raise RuntimeError("put in")
        with At(before=lambda w: "add" in w, do=fault), \
                mock.patch.object(sys, "stderr"):
            self.refused(self.save("ops", note), "memfor itself has failed")
        self.assertSaved(self.save("ops", note), note)

    def test_waiting_ends_and_names_the_holder(self):
        note = self.note("ops", "n.md")
        with gitenv.Lock(self.clone.save_lock, 1):
            self.refused(self.save("ops", note, limit=0),
                         "another save is at work", "process %d" % os.getpid())
        self.assertSaved(self.save("ops", note), note)

    def test_a_large_first_save_needs_no_more_git_calls(self):
        calls = {}
        for count in (3, 3000):
            new = self.folder("n%d" % count)
            gitenv.git(new, "init", "-q", "-b", "main")
            os.makedirs(os.path.join(new, "teams", "ops", "work"))
            for i in range(count):
                with open(os.path.join(new, "teams", "ops", "work", "%d.md" % i), "w") as f:
                    f.write("%d\n" % i)
            patch, seen = self.dead_at(0)
            with patch:
                self.assertEqual(self.told(saver.save(new, "ops")), "")
            calls[count] = len(seen)
            self.assertEqual(len(gitenv.names(new, "ls-files", "-z")), count)
        self.assertLessEqual(calls[3000], calls[3])


if __name__ == "__main__":
    unittest.main()
