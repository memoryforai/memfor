"""A merge of a person that has met memfor's lock: agentware_lib.ops.emptymerge.

Run: python3 -m unittest tests.unit.ops.test_emptymerge -v
"""

import os
import time
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import At
from tests.unit.ops.test_saveindex import NOTE, IndexTestCase

import agentware_lib.ops.emptymerge as emptymerge  # noqa: E402
import agentware_lib.ops.saveindex as saveindex  # noqa: E402

HIS = "teams/ui/learnings/his.md"


class EmptyMergeTestCase(IndexTestCase):
    """The branch `his` has a note of a colleague, and another README.md if it clashes."""

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "-c", "his")
        self.put(HIS, "his note\n")
        self.put("README.md", "his\n")
        self.by_hand("his")
        self.git("switch", "-q", "main")
        self.put("README.md", "mine\n")
        self.by_hand("mine")

    def merge(self, *more):
        return self.person("merge", *more, "his")


class EndedTest(EmptyMergeTestCase):

    def test_what_git_does_itself(self):
        """The reason for all of this: a commit now would drop the note of the colleague."""
        self.write(self.lock, "")
        self.met()
        os.unlink(self.lock)
        self.person("commit", "-q", "-m", "merge")
        self.assertNotIn(HIS, self.files())
        self.assertIn("his", self.person("branch", "--merged").stdout.decode())

    def test_with_the_lock_held(self):
        with saveindex.held(self.clone):
            self.met()
        self.assertFalse(self.is_open())
        self.assertIn(b"CONFLICT", self.merge().stdout)
        self.assertTrue(self.is_open())
        self.assertFalse(emptymerge.ended(self.clone))  # this one is real
        self.assertTrue(self.is_open())

    def test_a_moment_later(self):
        """git writes the open merge down after the lock has gone."""
        with saveindex.held(self.clone):
            self.met()
            text = self.read(".git/MERGE_HEAD").decode()
            os.unlink(self.merging)
        self.write(self.merging, text)
        told = []
        emptymerge.tell(self.clone, told.append)
        emptymerge.tell(self.clone, told.append)
        self.assertEqual(told, ["nothing merged"])
        self.assertFalse(self.is_open())

    def test_long_after_it_is_no_matter_of_ours(self):
        """`merge -s ours --no-commit`: that nothing of it is there is what he wants."""
        with saveindex.held(self.clone):
            pass
        later = time.time() + 60
        self.merge("-s", "ours", "--no-commit")
        os.utime(self.merging, (later, later))
        self.assertFalse(emptymerge.ended(self.clone))
        self.assertTrue(self.is_open())

    def test_one_that_was_there_before(self):
        self.merge("-s", "ours", "--no-commit")
        old = time.time() - 60
        os.utime(self.merging, (old, old))
        with saveindex.held(self.clone):
            self.assertFalse(emptymerge.ended(self.clone))
        self.assertTrue(self.is_open())

    def test_one_that_had_written_the_index_already(self):
        """The clash, or the whole merge, is in the index; MERGE_HEAD comes afterwards."""
        for more in ((), ("--no-commit", "-X", "ours")):
            with self.subTest(more):
                self.merge(*more)
                text = self.read(".git/MERGE_HEAD").decode()
                os.unlink(self.merging)
                with saveindex.held(self.clone):
                    self.write(self.merging, text)
                self.assertTrue(self.is_open())
                self.person("reset", "-q", "--hard")

    def test_the_index_is_behind_the_last_commit(self):
        """memfor has just committed the same file, and only the copy knows it."""
        self.put("README.md", "newer\n")
        with saveindex.held(self.clone):
            self.git("commit", "-q", "-m", "one", "--", "README.md")
            self.write(self.merging, self.person("rev-parse", "his").stdout.decode())
            self.assertTrue(emptymerge.ended(self.clone))

    def test_without_an_open_merge_nothing_is_asked(self):
        with mock.patch.object(gitenv, "git", side_effect=AssertionError):
            self.assertFalse(emptymerge.ended(self.clone))


class CommittedTest(EmptyMergeTestCase):
    """The attack of task 16, round 96. memfor is killed with the lock, the merge of a
    person meets it, and he does what git tells him: remove the lock, and commit.
    """
    WORK = "teams/ops/work/mine.md"

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "his")
        self.git("rm", "-q", "README.md")
        self.git("commit", "-q", "-m", "no clash")
        self.git("switch", "-q", "main")
        self.begun, self.since = self.clone.head(), time.time_ns()

    def advice(self):
        self.write(self.lock, "")
        self.met()
        os.unlink(self.lock)
        self.person("commit", "-q", "-m", "merge")
        self.assertNotIn(HIS, self.files())

    def committed(self):
        emptymerge.committed(self.clone, self.begun, self.since)
        told = []
        emptymerge.tell(self.clone, told.append)
        return told

    def test_it_is_no_merge_any_more(self):
        self.advice()
        self.assertEqual(self.committed(), ["nothing merged"])
        self.assertEqual(self.clone.head(), self.begun)
        self.assertEqual(self.merge().returncode, 0)
        self.assertEqual(self.text(HIS), b"his note\n")

    def test_what_he_has_committed_with_it_and_after_it_stays(self):
        self.write(self.lock, "")
        self.met()
        os.unlink(self.lock)
        self.git("add", self.put(self.WORK, "1\n"))
        self.person("commit", "-q", "-m", "merge")
        self.put(self.WORK, "2\n")
        self.person("commit", "-q", "-a", "-m", "later\n\nits second part")
        files = self.files()
        self.assertEqual(self.committed(), ["nothing merged"])
        self.assertEqual(self.git("log", "--format=%s", self.begun + ".."), "later\nmerge")
        self.assertIn("its second part", self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.git("rev-list", "--merges", self.begun + ".."), "")
        self.assertEqual((self.files(), self.staged()), (files, []))
        self.assertEqual(self.text(self.WORK, "HEAD~1"), b"1\n")
        self.assertEqual(self.merge().returncode, 0)
        self.assertEqual(self.text(HIS), b"his note\n")

    def test_a_real_merge_stays(self):
        self.assertEqual(self.merge().returncode, 0)
        self.put(self.WORK)
        self.by_hand("later")
        now = self.clone.head()
        self.assertEqual((self.committed(), self.clone.head()), ([], now))

    def test_a_later_merge_does_not_say_that_all_is_in_it(self):
        """The review before the merge: he pulls once more, and the first note was gone."""
        self.advice()
        self.git("switch", "-q", "his")
        self.put("teams/ui/learnings/his2.md", "his second\n")
        self.by_hand("second")
        self.git("switch", "-q", "main")
        self.assertEqual(self.merge().returncode, 0)
        files = self.files()
        self.assertNotIn(HIS, files)
        self.assertEqual(self.committed(), ["nothing merged"])
        self.assertEqual((self.files(), self.staged()), (files, []))
        self.assertEqual(self.git("rev-list", "--merges", self.begun + ".."), "")
        self.assertEqual(self.merge().returncode, 0)
        self.assertEqual(self.text(HIS), b"his note\n")
        self.assertEqual(self.text("teams/ui/learnings/his2.md"), b"his second\n")

    def _clash(self, text):
        """Both have changed one file; he resolves it with `text` and commits."""
        self.git("switch", "-q", "-c", "clash", "his~2")
        self.put("README.md", "theirs\n")
        self.by_hand("theirs")
        self.git("switch", "-q", "main")
        self.assertNotEqual(self.person("merge", "clash").returncode, 0)
        self.put("README.md", text)
        self.git("add", "README.md")
        self.person("commit", "-q", "-m", "resolved")
        self.assertEqual(self.git("rev-list", "--merges", self.begun + "..").split(),
                         [self.clone.head()])

    def test_one_with_only_his_own_text_in_a_file_of_both_is_none(self):
        """It looks like the merge that git calls open although it has merged nothing, and
        that one would take the others' line away from everybody without a word.
        """
        self._clash("mine\n")
        self.assertEqual(self.committed(), ["nothing merged"])
        self.assertEqual(self.git("rev-list", "--merges", self.begun + ".."), "")
        self.assertEqual(self.text("README.md"), b"mine\n")

    def test_a_clash_that_he_has_resolved_with_a_new_text_stays(self):
        self._clash("both\n")
        now = self.clone.head()
        self.assertEqual((self.committed(), self.clone.head()), ([], now))

    def test_one_that_the_server_has_stays(self):
        self.advice()
        self.git("push", "-q", "origin", "main")
        now = self.clone.head()
        self.assertEqual((self.committed(), self.clone.head()), ([], now))

    def test_one_from_before_stays(self):
        self.merge("-s", "ours")
        self.begun = now = self.clone.head()
        self.assertEqual((self.committed(), self.clone.head()), ([], now))

        self.begun, self.since = self.git("rev-parse", "HEAD^"), self.since + 60 * 10 ** 9
        self.assertEqual((self.committed(), self.clone.head()), ([], now))

    def test_a_commit_that_is_gone(self):
        self.advice()
        self.begun = "1" * 40
        now = self.clone.head()
        self.assertEqual((self.committed(), self.clone.head()), ([], now))

    def test_a_repository_without_a_commit(self):
        self.git("switch", "-q", "--orphan", "empty")
        self.begun = None
        self.assertEqual(self.committed(), [])


class SaveTest(EmptyMergeTestCase):

    def test_the_save_goes_on(self):
        for moment in ("diff-index", "add", "ls-files"):
            with self.subTest(moment):
                note = NOTE.replace("new", moment)  # with an edited one git ends at once
                self.put(note)
                met = []
                with At(lambda: met.append(self.met()),
                        before=lambda w: moment in w and os.path.exists(self.lock)):
                    answer = self.save("ops")
                self.assertEqual(len(met), 1)
                self.assertEqual([s for s, _ in answer.notes], ["nothing merged"])
                self.assertIn(note, self.files())
                self.assertEqual(self.staged(), [])
                self.assertFalse(self.is_open())
        self.assertIn(b"CONFLICT", self.merge().stdout)

    def test_right_before_the_commit(self):
        """There the note is staged already, and git itself does not begin a merge."""
        self.put(NOTE)
        met = []
        with At(lambda: met.append(self.merge()), before=lambda w: "commit" in w):
            answer = self.save("ops")
        self.assertNotEqual(met[0].returncode, 0)
        self.assertEqual(answer.notes, [])
        self.assertFalse(self.is_open())
        self.assertIn(NOTE, self.files())


if __name__ == "__main__":
    unittest.main()
