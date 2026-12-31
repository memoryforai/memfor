"""Unit file for what is sent (`agentware_lib.ops.metrics.usagedue`) beside the one start.

The days of all memories of a computer stand in one state, and a chat is locked to one of
them. It reads no day of another team, and it does not begin a sending that could read
nothing: a program in the background belongs to no chat any more.
"""

from tests.unit.ops._usage_support import usageswitch
from tests.unit.ops.test_usagecount_session import SessionTestCase

import contextlib
import json
import os
import shutil
import unittest
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.metrics.usagedue as usagedue


class SendingTestCase(SessionTestCase):

    def setUp(self):
        super().setUp()
        for team in ("ops", "ui"):
            code, said = self.type("--team", "work/" + team, "recall", "x", chat=False)
            self.assertEqual(code, 0, said)
        del os.environ[usagedue.RUNNING_KEY]

    @contextlib.contextmanager
    def in_a_chat(self):
        record = startrecord.write(self.given, pid=os.getpid())
        with mock.patch.dict(os.environ, startrecord.handover(record)):
            yield
        self.assertTrue(startrecord.forget(record))

    def folders(self):
        """Of each source. The state holds the memories in the order of a random key."""
        return {path for _id, path in usagedue.sources(usageswitch.saved_state())}


class WhichDaysTest(SendingTestCase):

    def test_a_terminal_reads_all_and_a_chat_only_its_own(self):
        self.assertEqual(self.folders(), {self.ops, self.ui, None})
        with self.in_a_chat():
            self.assertEqual(self.folders(), {self.ops, None})

    def test_a_chat_shows_no_day_of_another_team(self):
        with mock.patch("agentware_lib.features.usagesend._message",
                        side_effect=lambda own_id, kdir, day, record: ({"of": kdir}, None)), \
                mock.patch.object(usagedue, "first_day", return_value=usagedue._now().date()), \
                mock.patch.object(usagedue, "_ids", side_effect=lambda state: [
                    (own["id"], own["path"], "") for own in state["memories"].values()]):
            day = usagedue._now().date().isoformat()
            for chat, teams in ((False, {self.ops, self.ui}), (True, {self.ops})):
                code, said = self.type("register-install", "--day", day, chat=chat)
                self.assertEqual(code, 0, said)
                self.assertEqual({one["of"] for one in json.loads(said)}, teams)


class WhoBeginsTest(SendingTestCase):

    def claim(self):
        """Is it due, a year from now? And is the next time written down?"""
        late = usagedue._now() + 365 * usagedue._DAY
        with usageswitch.held() as ours, mock.patch.object(usagedue, "_now", lambda: late), \
                mock.patch.object(usageswitch, "sending", return_value=True):
            self.assertTrue(ours)
            return usagedue.claim(), "next" in usageswitch.read_sent()

    def test_no_chat_with_another_memory_beside_it(self):
        with self.in_a_chat():
            self.assertEqual(self.claim(), (False, False))
        self.assertEqual(self.claim(), (True, True), "the next command in a terminal does")

    def test_a_chat_of_the_only_memory(self):
        shutil.rmtree(self.ui)
        self.write(mysettings.path(), json.dumps({"format": 1, "repositories": {"work": {
            "folder": self.repo, "me": "ana", "teams": {"id-ops": "ops"}}}}))
        with self.in_a_chat():
            self.assertEqual(self.claim(), (True, True))

    def test_nobody_begins_if_the_settings_cannot_be_read(self):
        with self.in_a_chat():
            self.write(mysettings.path(), "{")
            self.assertEqual(self.claim(), (False, False))


if __name__ == "__main__":
    unittest.main()
