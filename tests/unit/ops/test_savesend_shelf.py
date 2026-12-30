"""One shelf for all clones of a person: whose text lies there, and until when?

Second file for `agentware_lib.ops.savesend`; the first one is `test_savesend.py`.
"""

import unittest
from unittest import mock

from tests.unit.ops._saver_support import At
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.ops.saveserver as saveserver  # noqa: E402
import agentware_lib.ops.shelf as shelf  # noqa: E402


class SharedShelfTest(SendTestCase):

    def saves_and(self, text):
        """Another clone of mine lays this text on the shelf while I send mine."""
        self.first_save()
        self.saved = self.save("ops", self.put(OPS_LIST, lines("mine")))
        shelf.lay(self.clone, OPS_LIST, text)
        return self.words(self.send("ops", saved=self.saved))

    def test_the_text_of_another_clone_is_no_conflict_of_mine(self):
        """The attack of task 16, round 45: the same file was changed in both clones, mine
        was on the server, and I was told that it had lost.
        """
        self.assertEqual(self.saves_and(lines("of the other clone")), "")
        self.assertEqual(self.there(OPS_LIST), lines("mine"))

    def test_a_conflict_that_another_save_has_settled_for_me(self):
        """Its send took my commit along and laid my line aside: my answer says so too."""
        self.first_save()
        mine = self.saved = self.save("ops", self.put(OPS_LIST, lines("mine")))
        self.he({OPS_LIST: lines("his")})
        for saved in (None, mine):
            sent = self.send("ops", saved=saved)
            self.assertEqual([parts["file"] for situation, parts in sent.notes
                              if situation == "lost a conflict"], [[OPS_LIST]])
        self.assertEqual(self.there(OPS_LIST), lines("his"))


class LostAnswerTest(SendTestCase):
    """The connection breaks while a push that has laid a text aside is on its way."""

    def setUp(self):
        super().setUp()
        self.save("ops")
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))

    def send_with(self, answer, times=1):
        """`answer(real push)` takes the place of the first `times` pushes."""
        real, count = saveserver.push, []

        def push(*words):
            count.append(1)
            return answer(lambda: real(*words)) if len(count) <= times else real(*words)

        with mock.patch.object(saveserver, "push", push):
            return self.saves("ops", OPS_LIST)

    def test_the_server_has_taken_it(self):
        def arrived(push):
            push()
            return saveserver.NO_ANSWER, "the connection broke"

        sent = self.send_with(arrived)
        self.assertEqual((sent.state, [s for s, _ in sent.notes], sent.news),
                         ("sent", ["lost a conflict"], None))
        self.assertEqual((sent.pushes, len(self.kept("list.md"))), (1, 1))
        self.assertEqual(self.read(OPS_LIST), lines("his"))

    def test_the_server_has_not(self):
        sent = self.send_with(lambda push: (saveserver.NO_ANSWER, "broke"))
        self.assertEqual((sent.state, [s for s, _ in sent.notes]),
                         ("sent", ["lost a conflict"]))
        self.assertEqual((sent.pushes, len(self.kept("list.md"))), (2, 1))

    def test_never(self):
        """The server can still be at work with it: the text stays where it is safe."""
        sent = self.send_with(lambda push: (saveserver.NO_ANSWER, "it broke"), 99)
        self.assertWaits(sent, "waiting", "it broke")
        self.assertEqual((sent.pushes, len(self.kept("list.md"))), (3, 1))

    def test_the_server_takes_it_while_the_next_push_is_on_its_way(self):
        """The attack of round 65: the first try was given up, and then it came."""
        first = []

        def late(push):
            if not first:
                first.append(push)
                return saveserver.NO_ANSWER, "broke"
            first[0]()
            return push()

        sent = self.send_with(late, 2)
        self.assertEqual((sent.state, [s for s, _ in sent.notes]),
                         ("sent", ["lost a conflict"]))
        self.assertEqual((self.read(OPS_LIST), len(self.kept("list.md"))), (lines("his"), 1))

    def test_ended_after_the_push(self):
        """Ctrl-C, or a full disk, while the folder follows."""
        for moment in (dict(before=lambda w: "--ff-only" in w), dict(after=lambda w: "--ff-only" in w),
                       dict(before=lambda w: "update-ref" in w and "--stdin" in w)):
            with self.subTest(moment):
                self.he({OPS_LIST: lines("his %s" % len(self.kept("list.md")))})
                self.put(OPS_LIST, lines("mine"))
                was = len(self.kept("list.md"))
                with self.assertRaises(KeyboardInterrupt), At(do=self.ctrl_c, **moment):
                    self.saves("ops", OPS_LIST)
                self.assertEqual(len(self.kept("list.md")), was + 1)
                self.assertEqual(self.saves("ops").state, "sent")
                self.assertEqual(len(self.kept("list.md")), was + 1)

    def ctrl_c(self):
        raise KeyboardInterrupt

    def test_ended_in_the_middle_of_a_push(self):
        """Nobody knows whether it has arrived, so the text stays where it is safe."""
        def ctrl_c(push):
            push()
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.send_with(ctrl_c)
        self.assertEqual(len(self.kept("list.md")), 1)
        self.assertEqual(self.saves("ops").state, "sent")
        self.assertEqual(self.read(OPS_LIST), lines("his"))
        self.assertEqual(len(self.kept("list.md")), 1)


if __name__ == "__main__":
    unittest.main()
