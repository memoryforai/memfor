"""Unit file for the usage counter (`agentware_lib.ops.metrics.usagecount`) beside the one start.

A person can have several teams, and a chat is locked to one. A line belongs to the memory
for which its command worked: the one of the chat, or the one that was typed. A refusal is
no use of memfor and no crash. And what the counter itself is refused is never seen.
"""

from tests.unit.ops._usage_support import usageconsent, usageswitch
from tests.integration._chat_support import ChatTestCase

import json
import os
import tempfile
import types
import unittest
from unittest import mock

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.curationcmd  # noqa: F401 - takes a function that a test replaces
import agentware_lib.ops.metrics.usagecount as usagecount
import agentware_lib.ops.metrics.usagedue as usagedue
import agentware_lib.retrieval.recallcmd as recallcmd

LEARN = ("learn", "--topic", "quokka", "--summary", "About it", "--tags", "x", "--content",
         "It sleeps under the third bridge.")


class SessionTestCase(ChatTestCase):
    """The person said yes to the counting, and has the teams ops and ui."""

    def setUp(self):
        super().setUp()
        settings = os.path.join(self.home, ".agentware")
        os.makedirs(settings, exist_ok=True)
        path = self.write(os.path.join(settings, "config.env"), "%s=1\n%s=yes\n" % (
            usageswitch.GATE_KEY, usageswitch.CHOICE_KEY))
        for name, value in (("HOME_CONFIG", path), ("CONFIG_PATHS", (path,))):
            patch = mock.patch.object(config, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        os.environ[usagedue.RUNNING_KEY] = "1"  # no command of a test starts the sending
        self.assertEqual(usageconsent._prove(), "")
        self.ops, self.ui = (self.path("teams/" + team) for team in ("ops", "ui"))

    def lines(self):
        found = []
        for path in sorted(usageswitch.day_files()):
            with open(path, encoding="utf-8") as f:
                found += map(json.loads, f)
        return found

    def events(self):
        """[(event, the team of its memory, or None if it names none)]"""
        key = usageswitch.saved_state()["key"]
        teams = {usagecount._fingerprint(path, key): os.path.basename(path)
                 for path in (self.ops, self.ui)}
        return [(line["e"], teams[line["memory"]] if "memory" in line else None)
                for line in self.lines()]


class WhichMemoryTest(SessionTestCase):

    def test_a_chat_counts_for_its_own_team_and_knows_no_other(self):
        code, said = self.type("recall", "quokka")
        self.assertEqual(code, 0, said)
        self.assertEqual(self.events(), [("search", "ops")])
        self.assertEqual([memory["path"] for memory in
                          usageswitch.saved_state()["memories"].values()], [self.ops])

    def test_a_typed_team_is_the_one_that_counts(self):
        for team in ("ui", "ops"):
            code, said = self.type("--team", "work/" + team, "recall", "quokka", chat=False)
            self.assertEqual(code, 0, said)
        self.assertEqual(self.events(), [("search", "ui"), ("search", "ops")])

    def test_a_crash_too_is_one_of_the_typed_team(self):
        with mock.patch.object(config, "require_knowledge_dir", side_effect=KeyError("x")), \
                self.assertRaises(KeyError):
            self.type("--team", "work/ui", "recall", "quokka", chat=False)
        self.assertEqual(self.events(), [("crash", "ui")])

    def test_words_from_a_file_are_counted_once(self):
        path = os.path.join(tempfile.gettempdir(), "memfor-args-%d.json" % os.getpid())
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        self.write(path, json.dumps(LEARN[1:]))
        with mock.patch.dict(os.environ, {"AGENTWARE_STAGE": "loop-main"}):
            code, said = self.type("--team", "work/ops", "learn", "--args-file", path,
                                   chat=False)
        self.assertEqual(code, 0, said)
        self.assertEqual(self.events(), [("loop-note", "ops")])


class RefusedTest(SessionTestCase):

    def test_another_team_in_a_chat(self):
        code, said = self.type("--team", "work/ui", "recall", "quokka")
        self.assertEqual(code, 125, said)
        self.assertEqual(self.lines(), [])

    def test_no_word_which_team(self):
        code, said = self.type("recall", "quokka", chat=False)
        self.assertEqual(code, 125, said)
        self.assertEqual(self.lines(), [])

    def test_a_words_file_that_is_not_there(self):
        code, said = self.type("learn", "--args-file", "nowhere.json", chat=False)
        self.assertEqual(code, 125, said)
        self.assertEqual(self.lines(), [])

    def test_a_refusal_that_the_command_has_swallowed(self):
        """It ends with 125 although its handler said 0, so it is no search."""
        def swallows(_args):
            with self.assertRaises(startrecord.Refused):
                config.resolve_knowledge_dir()
            return 0
        with mock.patch.object(recallcmd, "cmd_recall", swallows):
            code, said = self.type("recall", "quokka", chat=False)
        self.assertEqual(code, 125, said)
        self.assertEqual(self.lines(), [])

    def test_the_counter_looks_for_a_memory_that_the_command_never_asked_for(self):
        """While a variable says no it notes the day of each command. In a terminal with two
        teams and no default nobody can say of which memory, and that is no end for a
        command that needs none."""
        with mock.patch.dict(os.environ, {usageswitch.EMIT_KEY: "0"}):
            code, said = self.type("skill", "list", chat=False)
        self.assertEqual(code, 0, said)

    def test_a_refusal_from_before_the_count_stays(self):
        with sessionplace.Command() as command:
            command.refused = refused = object()
            usagecount.ended(types.SimpleNamespace(command="recall"), None, KeyError("x"))
            self.assertIs(command.refused, refused)


if __name__ == "__main__":
    unittest.main()
