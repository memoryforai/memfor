"""One shelf for all clones of a person: whose text lies there?

Second file for `agentware_lib.ops.savesend`; the first one is `test_savesend.py`.
"""

import unittest

from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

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


if __name__ == "__main__":
    unittest.main()
