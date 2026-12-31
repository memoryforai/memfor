"""What is asked of `agentware_lib.core.mayuse` without a place: by a start that has no
record yet (may_start), by whoever decides which team is meant (bound), and for a program
that names no record (not_lost).

The rest of that module, for a session that uses a folder, is in `test_mayuse.py`.
"""

from tests._paths import network_away
from tests.unit.core._record_support import CHAT
from tests.unit.core.test_mayuse import Refused, SessionTestCase, mayuse, startrecord

import os
import unittest
from unittest import mock


class StartTest(SessionTestCase):
    """may_start(), before a record is written."""

    def refused_start(self, situation, *words, **change):
        before = self.files()
        with self.assertRaises(Refused) as caught:
            mayuse.may_start(self.given(**change))
        self.assertEqual((caught.exception.situation, self.files()), (situation, before))
        for word in words + ("Nothing was started.",):
            self.assertIn(word, str(caught.exception))

    def test_a_member_may_and_nobody_else(self):
        self.write(os.path.join(self.ops, mayuse.MEMORY_LOCK), "{}")
        mayuse.may_start(self.given())  # a locked team can still be read
        self.refused_start("no member", "no longer a member of", ME="bo")
        self.refused_start("id gone", TEAM_ID="id-other")

    def test_the_project_lies_in_no_other_memory(self):
        other = self.second_team()
        for project in (self.shop, "", self.ops):
            mayuse.may_start(self.given(PROJECT=project))
        for project in (other, os.path.join(other, "learnings")):
            self.refused_start("project elsewhere", project, "cannot work there",
                               PROJECT=project)

    def test_a_project_on_a_network_that_is_away(self):
        other = self.second_team()
        with network_away(self.shop, other):
            mayuse.may_start(self.given())
            self.refused_start("project elsewhere", other, PROJECT=other)


class BoundTest(SessionTestCase):
    """bound(): checks 2, 5 and 6, before there is a place."""

    def refused_with(self, situation, **asked):
        before = self.files()
        with self.assertRaises(Refused) as caught:
            mayuse.bound(self.record, **asked)
        self.assertEqual((caught.exception.situation, self.files()), (situation, before))
        self.assertIn("Nothing was read.", str(caught.exception))

    def test_a_living_session_binds_and_an_ended_one_does_not(self):
        self.assertTrue(mayuse.bound(self.record))
        self.assertTrue(mayuse.bound(self.record, {"team": "ops", "harness": "claude"}))
        harness, self.record = self.session()
        os.environ.update(startrecord.handover(self.record))
        harness.end()
        self.assertFalse(mayuse.bound(self.record))
        self.second_team()
        self.refused_with("ended")
        self.assertFalse(mayuse.bound(self.record, {"team": "ui"}), "it was typed")

    def test_what_is_set_or_typed_has_to_be_the_same(self):
        other = self.second_team()
        self.refused_with("locked", typed={"team": "ui"})
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=other):
            self.refused_with("variable inside")
        with mock.patch.dict(os.environ, MEMFOR_TEAM="ui"):
            self.refused_with("variable inside")

    def test_the_name_of_the_team_is_that_of_today(self):
        self.assertEqual(mayuse.name_today(self.record), "ops")
        self.settings["repositories"]["work"]["teams"]["id-ops"] = "platform"
        self.save_settings()
        self.assertEqual(mayuse.name_today(self.record), "platform")


class NotLostTest(SessionTestCase):
    """not_lost(): somebody has taken MEMFOR_START away."""

    ASK = ("import agentware_lib.core.mayuse as mayuse\n"
           "try: print(mayuse.not_lost())\n"
           "except mayuse.Refused as exc: print(exc.situation)")

    def test_a_plain_terminal_goes_on(self):
        os.environ.pop(startrecord.VARIABLE)
        os.unlink(self.record.path)
        for name in os.listdir(startrecord.starts()):
            os.unlink(os.path.join(startrecord.starts(), name))
        self.assertIsNone(mayuse.not_lost())
        for _program, variable in mayuse.CHATS:     # the number of a chat without memfor
            with mock.patch.dict(os.environ, {variable: CHAT}):
                self.assertIsNone(mayuse.not_lost())

    def test_a_chat_that_a_session_has_noted(self):
        harness, record = self.session()
        harness.end()
        startrecord.note_chat(CHAT, record)
        startrecord.forget(self.record)             # so no parent of mine is a session
        for _program, variable in mayuse.CHATS:
            with mock.patch.dict(os.environ, {variable: CHAT}):
                with self.assertRaises(Refused) as caught:
                    mayuse.not_lost()
            self.assertEqual(caught.exception.situation, "lost start")
        self.assertIsNone(mayuse.not_lost())

    def test_a_program_below_a_session(self):
        startrecord.forget(self.record)
        harness, _ = self.session()
        clean = {startrecord.VARIABLE: ""}
        self.assertEqual(harness.run(self.ASK, clean), "lost start")
        self.assertEqual(harness.run(self.ASK, clean, way="left behind"), "None",
                         "only a guard: nobody sees where it comes from")


if __name__ == "__main__":
    unittest.main()
