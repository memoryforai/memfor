"""Owning unit file for `agentware_lib.ops.shelfcopy` (R-MOD-06): a copy of what git may
throw away, until git has it for good. Real git, the real saver and the real shelf.
"""

import unittest
from unittest import mock

from tests.unit.ops._shelf_support import BASE, PLAN, STEPS, ShelfTestCase

import agentware_lib.ops.savebranch as savebranch  # noqa: E402
import agentware_lib.ops.shelf as shelf  # noqa: E402
import agentware_lib.ops.shelfcopy as shelfcopy  # noqa: E402

LOST = "no longer holds what was written while"


class HoldsTest(unittest.TestCase):

    def test_a_newer_text_must_hold_every_new_line(self):
        new = [shelfcopy._mark(b"b"), shelfcopy._mark(b"c")]
        for text, want in ((b"x\nc\nb\n", True), (b"x\r\nc\r\nb\r\n", True),
                           (b"b\n", False), (None, False), (b"a\nb\nc\n", True)):
            with self.subTest(text=text):
                self.assertIs(shelfcopy.holds(text, b"a\nb\nc\n", new), want)
        self.assertFalse(shelfcopy.holds(b"a\n", b"b\n", []), "no new line proves nothing")


class CopyTest(ShelfTestCase):
    """copy() by itself; `sign` and `stop` are only words here."""
    kept_on_main = False

    def copy(self, text, sign="1", known=(BASE,), settled=(), stop="s"):
        return shelfcopy.copy(self.clone, "ops", "rebase", sign, {PLAN: text},
                              [{PLAN: t} for t in known], settled, stop)

    def test_no_copy_of_what_git_has(self):
        self.assertIsNone(self.copy(BASE))
        self.assertIsNone(self.copy(BASE.replace(b"\n", b"\r\n")))
        self.assertIsNone(self.copy(None))
        clash = b"<<<<<<< HEAD\n" + BASE + b"=======\n>>>>>>> side\n"
        self.assertIsNone(self.copy(clash, settled=[PLAN]))
        self.assertEqual(self.folders(), [])

    def test_a_newer_text_covers_the_older_one(self):
        one = self.copy(BASE + b"a\n")
        self.assertEqual(self.copy(BASE + b"a\nb\n"), one)
        self.assertEqual(self.kept(PLAN), [BASE + b"a\nb\n"])

    def test_nothing_is_covered_that_lies_nowhere_else(self):
        self.copy(BASE + b"a\n")
        self.copy(BASE + b"b\n")
        self.copy(BASE + b"a\nb\n", sign="another rebase")
        self.assertEqual(self.kept(PLAN), [
            BASE + b"a\n", BASE + b"b\n", BASE + b"a\nb\n"])

    def test_a_text_that_only_lost_lines_gives_way_at_the_same_stop(self):
        self.copy(BASE[2:])
        self.copy(BASE[4:])
        self.assertEqual(self.kept(PLAN), [BASE[4:]])
        self.copy(BASE[6:], stop="the next")
        self.assertEqual(self.kept(PLAN), [BASE[4:], BASE[6:]])

    def test_the_slip_cannot_be_written(self):
        with mock.patch.object(shelf, "put_slip", side_effect=OSError(28, "full")):
            self.assertRaises(OSError, self.copy, BASE + b"a\n")
        self.assertEqual(self.folders(), [])


class OpenWorkTest(ShelfTestCase):

    def written(self, text, *files):
        """The chat writes a text during the open work; the save cannot commit it."""
        self.put(PLAN, text)
        answer = self.save("ops", PLAN, *files)
        self.assertEqual(answer.state, "folder")
        return self.told(answer)

    def test_what_is_written_during_an_open_rebase(self):
        """Abort and skip set every known file back, and with it goes what the chat
        has written into one."""
        text = BASE + b"written by the chat\n"
        for end in ("--abort", "--continue"):
            with self.subTest(end=end):
                self.again()
                self.clashes("rebase")
                said = self.written(BASE + b"first\n")
                self.assertIn("you have an open rebase", said)
                self.assertIn("git may throw away", said)
                said = self.written(text)
                self.assertEqual(self.kept(PLAN)[-1], text)
                self.assertNotIn("a copy", self.told(self.save("ui")))
                if end == "--continue":
                    for _ in range(2):
                        self.solve()
                        self.typed("rebase", "--continue")
                else:
                    self.typed("rebase", "--abort")
                self.assertEqual(self.clash(), "")
                answer = self.save("ops")
                self.assertEqual(answer.state, "here", self.told(answer))
                if end == "--abort":
                    self.assertIn("%s %s you had an open rebase" % (PLAN, LOST),
                                  self.told(answer))
                    self.assertIn(self.folders()[-1], self.told(answer))
                    self.assertNotIn(LOST, self.told(self.save("ops")), "said once")
                    self.assertEqual(answer.aside[1]["file"], PLAN)
                else:
                    self.assertNotIn(LOST, self.told(answer))
                    self.assertIsNone(answer.aside)
                    self.assertEqual(self.text(PLAN), text)

    def test_a_second_rebase_has_its_own_entry(self):
        """Not covered by a later rebase, nor by a text that has lost a line."""
        self.clashes("rebase")
        first, second, third = (BASE + b"%s\n" % w for w in (b"one", b"two", b"three"))
        self.written(first)
        self.typed("rebase", "--abort")
        self.typed("rebase", "side")
        said = self.written(second)
        self.assertEqual((self.kept(PLAN), said.count(LOST)), ([first, second], 1))
        said = self.written(third)
        self.assertEqual((self.kept(PLAN), said.count(LOST)), ([first, second, third], 1))
        self.assertEqual(self.sentence(), (2, PLAN))
        self.assertIsNone(self.sentence("ui"))
        self.written(third + b"more\n")
        self.assertEqual(self.kept(PLAN), [first, second, third + b"more\n"])
        self.typed("rebase", "--abort")
        said = self.told(self.save("ops"))
        self.assertEqual((said.count(LOST), self.sentence()), (1, (3, PLAN)))

    def test_what_was_written_at_another_stop(self):
        """`--skip` throws the first text away, and the second one goes into git: the
        first is no step on the way to it. After `--continue` an older commit has it.
        """
        for end in ("--skip", "--continue"):
            with self.subTest(end=end):
                self.again()
                self.clashes("rebase")
                self.written(BASE + b"what was measured\nstate: begun\n")
                if end == "--continue":
                    self.solve()
                self.typed("rebase", end)
                self.assertTrue(self.clash())
                now = self.read(PLAN)
                self.assertEqual(now == BASE, end == "--skip")
                last = (BASE + b"written later\n" if end == "--skip"
                        else now.replace(b"begun", b"done"))
                self.written(last)
                self.solve()
                self.typed("rebase", "--continue")
                for _ in range(2):
                    answer = self.save("ops")
                    self.assertEqual(self.text(PLAN), last)
                    self.assertEqual(answer.aside and answer.aside[1]["n"],
                                     1 if end == "--skip" else None, self.told(answer))

    def test_the_older_commit_is_looked_for_once(self):
        self.clashes("rebase")
        self.written(BASE + b"state: begun\n")
        self.solve()
        self.typed("rebase", "--continue")
        self.written(BASE + b"state: done\n")
        self.solve()
        self.typed("rebase", "--continue")
        self.save("ops")
        with mock.patch.object(shelfcopy, "_older", side_effect=AssertionError):
            self.assertIsNone(self.save("ops").aside)

    def test_the_same_clash_twice(self):
        """`git am --skip` goes on to a patch that clashes in the same file."""
        self.clashes("am")
        for word in (b"written by the chat\n", b"written later\n"):
            self.assertTrue(self.clash())
            self.put(STEPS, self.read(STEPS) + word)
            said = self.told(self.save("ui"))
            if word == b"written by the chat\n":
                self.typed("am", "--skip")
                self.assertNotIn(word, self.read(STEPS))
        self.assertIn(LOST, said)
        self.assertEqual([(b"by the chat" in t, b"later" in t) for t in self.kept(STEPS)],
                         [(True, False), (False, True)])

    def test_the_ways_out_of_other_open_work(self):
        """They throw away what was written into the files of the clash itself."""
        for how in ("merge", "cherry-pick", "revert", "am"):
            with self.subTest(how=how):
                self.again()
                self.clashes(how)
                text = self.read(STEPS) + b"written by the chat\n"
                self.put(STEPS, text)
                note = self.note("ui", "n.md", "new %s\n" % how)
                self.assertIn("a copy lies in", self.told(self.save("ui", STEPS, note)))
                self.typed(how, "--abort")
                self.assertNotIn(b"by the chat", self.read(STEPS))
                answer = self.save("ui")
                self.assertIn("%s %s you had an open %s" % (STEPS, LOST, how),
                              self.told(answer))
                self.assertEqual(self.text(note), b"new %s\n" % how.encode())
                self.assertEqual(self.kept(STEPS), [text])

    def test_no_copy_where_nothing_can_be_lost(self):
        for begin, end in ((["switch", "-q", "--detach"], ["switch", "-q", "main"]),
                           (["bisect", "start", "HEAD", "HEAD~1"], ["bisect", "reset"])):
            with self.subTest(begin=begin):
                self.typed(*begin)
                text = BASE + begin[0].encode() + b"\n"
                self.put(PLAN, text)
                self.save("ops", PLAN)
                self.assertEqual(self.folders(), [])
                self.typed(*end)
                self.assertSaved(self.save("ops"), PLAN)

    def test_no_copy_goes_while_it_is_open(self):
        """After the first `--continue` git has the text, but only until an `--abort`."""
        text = BASE + b"written by the chat\n"
        for server in (True, False):
            with self.subTest(server=server):
                self.again()
                if not server:
                    self.without_a_server()
                self.clashes("cherry-pick")
                self.written(text)
                self.solve()
                self.typed("cherry-pick", "--continue")
                self.assertTrue(self.clash())
                self.assertEqual(self.text(PLAN), text)
                self.save("ops")
                self.assertEqual(self.kept(PLAN), [text])
                self.typed("cherry-pick", "--abort")
                self.assertIn(LOST, self.told(self.save("ops")))
                self.assertEqual((self.kept(PLAN), self.sentence()), ([text], (1, PLAN)))

    def test_an_older_state_counts_until_the_work_has_ended(self):
        """Until then an `--abort` takes the newer one away too."""
        self.clashes("cherry-pick")
        for state in (b"begun\n", b"done\n"):
            self.written(BASE + state)
        self.solve()
        self.typed("cherry-pick", "--continue")
        self.save("ops")
        self.assertEqual(self.sentence(), (1, PLAN))
        self.solve()
        self.typed("cherry-pick", "--continue")
        self.assertIsNone(self.save("ops").aside)

    def test_an_entry_that_was_named_gets_no_other_text(self):
        """A person has read its number, and what he finds there is what was said."""
        self.clashes("rebase")
        first = BASE + b"one\n"
        self.written(first)
        self.assertIn(LOST, self.written(BASE))
        self.written(first + b"two\n")
        self.assertEqual(self.kept(PLAN), [first, first + b"two\n"])


class SentTest(ShelfTestCase):

    def merged(self):
        """A note that was written during a merge and is part of its commit."""
        self.clashes("merge")
        note = self.note("ops", "n.md", "written while it was open\n")
        self.save("ops", note)
        self.solve()
        self.git("commit", "-q", "-m", "merged")
        answer = self.save("ops")
        self.assertEqual((answer.state, answer.aside), ("here", None))
        return note

    def test_a_copy_stays_until_its_text_is_sent(self):
        """`git pull --rebase` drops a merge commit with all that stands only in it."""
        note = self.merged()
        entry = shelf.entries(self.clone, "ops")[0]
        self.assertEqual((entry.lost, entry.slip["at"]),
                         ([], self.git("rev-parse", "HEAD")))
        shelfcopy.sent(self.clone, "ops")
        self.assertEqual(len(self.kept(note)), 1, "the server does not have it")
        self.put(note, "the first line is another one now\n")
        self.assertSaved(self.save("ops"), note)
        self.assertIsNone(self.sentence())
        self.git("update-ref", savebranch.SERVER, "HEAD")
        shelfcopy.sent(self.clone, "ops")
        self.assertEqual(self.folders(), [])

    def test_the_commit_is_dropped_before_it_was_sent(self):
        note = self.merged()
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertIn(LOST, self.told(self.save("ops")))
        self.assertEqual(self.sentence(), (1, note))

    def test_without_a_server_it_goes_at_once(self):
        self.without_a_server()
        self.merged()
        self.assertEqual(self.folders(), [])


class LookTest(ShelfTestCase):

    def copied(self, text):
        self.put(PLAN, text)
        self.save("ops", PLAN)

    def test_a_copy_of_another_clone_is_not_touched(self):
        shelfcopy.copy(self.clone, "ops", "merge", "1", {PLAN: b"x\n"}, [])
        slip = shelfcopy.copies(self.clone, "ops")[0]
        shelf.put_slip(dict(slip, clone=self.folder("other")))
        self.assertEqual(shelfcopy.copies(self.clone, "ops"), [])
        self.assertNotIn(LOST, self.told(self.save("ops")))
        self.assertEqual(len(self.folders()), 1)

    def test_many_states_of_one_plan_are_steps_on_the_way(self):
        self.clashes("merge")
        for number in range(5):
            self.copied(BASE + b"updated: 08:%02d\n" % number)
        self.assertEqual((len(self.kept(PLAN)), self.sentence()), (5, (4, PLAN)))
        self.solve()
        self.git("commit", "-q", "-m", "merged")
        self.assertIsNone(self.save("ops").aside)
        self.assertEqual({e.slip["past"] == [PLAN]
                          for e in shelf.entries(self.clone, "ops")[:-1]}, {True})

    def test_a_look_that_fails_takes_nothing_from_the_save(self):
        """The commit is made all the same, and the answer says what is wrong."""
        shelfcopy.copy(self.clone, "ops", "merge", "1", {PLAN: b"x\n"}, [])
        note = self.note("ops", "n.md")
        with mock.patch.object(shelf, "text_of", side_effect=OSError(13, "no right")):
            answer = self.save("ops", note)
        self.assertIn("what lies aside cannot be read: no right", self.told(answer))
        self.assertEqual((answer.state, self.text(note)), ("here", b"n\n"))
        with mock.patch.object(shelf, "entries", side_effect=OSError(13, "no right")):
            answer = self.save("ops", self.note("ops", "m.md"))
        self.assertEqual((answer.state, answer.aside),
                         ("here", ("shelf fails", {"reason": "no right"})))


if __name__ == "__main__":
    unittest.main()
