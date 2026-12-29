"""Owning unit file for `agentware_lib.ops.savehidden` (R-MOD-06).

The attack of task 16: a line of .gitignore kept a file here, the news of the others took
the line away or gave the folder another name, and the next save sent the file.
"""

import json
import os
import unittest

from tests.unit.ops._saver_support import At, SaverTestCase
from tests.unit.ops._send_support import SendTestCase

import agentware_lib.ops.savehidden as savehidden  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402

PAY, IGNORE = "teams/ops/private/pay.md", "teams/ops/.gitignore"


class HereTest(SaverTestCase):
    """Without a server: what git ignored at the last save."""

    def setUp(self):
        super().setUp()
        self.put(IGNORE, "private/\n")
        self.put(PAY, "1000\n")
        self.save("ops")
        self.assertNotIn(PAY, self.files())

    def by_a_hand(self):
        """The line is gone, and the commit that took it away is there."""
        self.put(IGNORE, "\n")
        self.git("commit", "-q", "-m", "x", "--", IGNORE)

    def test_it_waits_until_a_person_adds_it(self):
        self.by_a_hand()
        for _ in range(2):
            answer = self.save("ops", self.note("ops", "n.md"))
            self.assertIn("left out: %s: git has ignored it" % PAY, self.told(answer))
            self.assertEqual((answer.state, answer.failed), ("here", False))
            self.assertNotIn(PAY, self.files())
        self.save("ui", self.note("ui", "n.md"))
        self.put("teams/ops/private/new.md")  # written under the new rules
        self.save("ops")
        self.assertIn("teams/ops/private/new.md", self.files())
        self.git("add", PAY)
        self.assertSaved(self.save("ops"), PAY)
        self.assertEqual(savehidden._read(self.clone)[1], set())

    def test_whoever_takes_out_the_line_here_means_it(self):
        self.put(IGNORE, "\n")
        self.assertSaved(self.save("ops"), PAY)

    def test_an_exception_that_is_added_here_is_meant_too(self):
        self.put(IGNORE, "private/*\n!private/pay.md\n")
        self.assertSaved(self.save("ops"), PAY)

    def test_another_line_that_is_added_here_is_no_wish(self):
        self.by_a_hand()
        self.put(IGNORE, "\ndrafts/\n")
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))

    def test_what_the_command_has_written_itself_goes(self):
        self.by_a_hand()
        self.assertSaved(self.save("ops", PAY), PAY)

    def test_nobody_is_told_of_it_as_waiting(self):
        self.by_a_hand()
        self.assertEqual(saver.keys_waiting(self.repo, "ops"), [])
        self.git("switch", "-q", "-c", "other")
        self.assertIsNone(saver.waiting(self.repo, "ops"))

    def test_another_team_keeps_its_own(self):
        """Its save has not looked yet, so the note about it stays."""
        self.by_a_hand()
        self.save("ui", self.note("ui", "n.md"))
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))

    def test_a_note_that_cannot_be_read_is_none(self):
        for text in ("{", "3", '{"ignored": 3, "held": [4]}'):
            with open(self.clone.own + savehidden._NOTE, "w") as f:
                f.write(text)
            with self.subTest(text=text):
                self.assertEqual(savehidden._read(self.clone), (set(), set()))

    def test_nothing_is_written_as_long_as_nothing_changes(self):
        before = os.stat(self.clone.own + savehidden._NOTE).st_mtime_ns
        self.save("ops", self.note("ops", "n.md"))
        self.assertEqual(os.stat(self.clone.own + savehidden._NOTE).st_mtime_ns, before)
        with open(self.clone.own + savehidden._NOTE) as f:
            self.assertEqual(json.load(f), {"ignored": ["teams/ops/private/"], "held": []})


class NewsTest(SendTestCase):

    def private_here(self, ignore=IGNORE, line="private/\n"):
        self.put(ignore, line)
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ops"))

    def never_sent(self, name=PAY):
        self.saves("ops", self.note("ops", "later.md"))
        self.assertIn("left out: %s: git has ignored it" % name, self.told(self.saved))
        self.assertNotIn(name, self.server("log", "--all", "--name-only", "--format="))

    def test_a_colleague_takes_the_line_out(self):
        self.private_here()
        self.he({IGNORE: "\n"})
        self.send()
        self.never_sent()

    def test_both_add_a_line(self):
        """Both lines stay, as in a log."""
        self.he({IGNORE: "a\nprivate/\n"})
        self.send()
        self.he({IGNORE: "a\nprivate/\ndrafts/\n"})
        self.put(IGNORE, "a\nprivate/\nsecret/\n")
        self.put("teams/ops/secret/k.md")
        self.assertSent(self.saves("ops"))
        self.assertEqual(sorted(self.there(IGNORE).split()),
                         [b"a", b"drafts/", b"private/", b"secret/"])
        self.assertSent(self.saves("ops", self.note("ops", "n.md")))
        self.assertIsNone(self.there("teams/ops/secret/k.md"))

    def test_the_team_gets_another_name(self):
        with open(self.clone.common + "/info/exclude", "a") as f:
            f.write("/teams/ops/private/\n")
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ops", self.note("ops", "n.md")))
        os.rename(os.path.join(self.his, "teams", "ops"),
                  os.path.join(self.his, "teams", "platform"))
        self.he({"teams/platform/more.md": "x\n"})
        self.send()
        now = "teams/platform/private/pay.md"
        self.assertEqual(self.read(now), b"1000\n")
        self.saves("platform", self.put("teams/platform/n2.md"))
        self.assertIn("left out: " + now, self.told(self.saved))
        self.assertIsNone(self.there(now))

    def test_a_kill_in_the_middle_of_the_move(self):
        self.private_here()
        self.he({IGNORE: "\n"})

        def stop():
            raise KeyboardInterrupt()
        with At(stop, after=lambda words: "merge" in words):
            with self.assertRaises(KeyboardInterrupt):
                self.send()
        self.never_sent()


if __name__ == "__main__":
    unittest.main()
