"""Unit file for a day of a memory (`agentware_lib.ops.metrics.usageday`) beside the one start.

A chat or a loop of `memfor` writes its logs into the private files of its team, one of
before below the memory. A day has both. And a person can have another name in each
repository: whose note it is says the member list of the repository in which it lies.
"""

from tests._fixtures import build_synthetic_kb
from tests.unit.ops._loops_support import A
from tests.unit.ops.test_usageday import DAY, KEY, DayTestCase, moment, stamp

import json
import os
import unittest
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
import agentware_lib.core.kblayout as kblayout  # noqa: E402
import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402

BEFORE, PRIVATE = 0, 1


class TwoPlacesTest(DayTestCase):

    def setUp(self):
        super().setUp()
        self.write(os.path.join(self.kdir, ".team-id"), "id-ops\n")
        os.makedirs(os.path.join(self.base, ".memfor", "private", "id-ops", "logs"))
        self.places = kblayout.logs_dirs(self.kdir)
        self.assertEqual(len(self.places), 2)

    def put(self, place, name, *lines):
        return self.write(os.path.join(self.places[place], *name.split("/")),
                          "".join(json.dumps(line) + "\n" for line in lines))

    def chat(self, place, name, *times):
        """The log of a chat: one answer with a token at each of `times`."""
        return self.put(place, "sessions/%s/main.jsonl" % name, *({
            "type": "assistant", "timestamp": stamp(when), "message": {
                "id": name + when, "model": "m", "usage": {"output_tokens": 1}}}
            for when in times))

    def end(self, place, when):
        self.put(place, "metrics.jsonl", {"event": "terminal", "ts": stamp(when), "feature": A,
                                          "outcome": "completed"})

    def loop(self, when):
        path = os.path.join(self.kdir, "work", A, "plan.md")
        self.write(path, "# Plan\n")
        return when, "loop-start", {"plan": usagecount._fingerprint(path, KEY)}

    def test_the_time_of_a_plan_that_a_chat_of_memfor_has_made(self):
        self.chat(PRIVATE, "c1", "10:00:00", "10:02:00", "10:04:00")
        self.lines(self.made("10:00:00"), self.checked("10:04:00", True))
        self.assertEqual(self.plans()["minutes"], {"count": 1, "total": 4, "longest": 4})

    def test_a_loop_of_each_place_and_its_end(self):
        self.lines(self.loop("10:00:00"), self.loop("12:00:00"))
        self.end(BEFORE, "11:00:00")
        self.end(PRIVATE, "13:00:00")
        loops = self.day()["loops"]
        self.assertEqual(loops["ended"], {"completed": 2}, loops)

    def test_the_chats_of_both_places_and_one_that_went_on_only_once(self):
        self.chat(BEFORE, "old", "10:00:00")
        self.chat(BEFORE, "both", "11:00:00")
        self.chat(PRIVATE, "both", "11:00:00", "11:01:00")
        self.chat(PRIVATE, "new", "12:00:00")
        found = usagechats.chats(self.kdir, moment("2026-12-01T00:00:00"),
                                 moment("2026-12-30T00:00:00"))
        self.assertEqual([(chat.folder, len(chat.times)) for chat in found],
                         [("old", 1), ("both", 2), ("new", 1)])

    def test_a_day_waits_for_an_answer_of_a_chat_of_memfor(self):
        self.lines(("10:00:00", "search", {}))
        self.assertTrue(self.day()["complete"])
        self.write(os.path.join(self.places[PRIVATE], "prompts.log"),
                   "[%s] [session c9] \nHow?\n" % stamp("23:00:00"))
        self.assertFalse(self.day()["complete"], "its answer has no log yet")
        path = self.chat(PRIVATE, "c9", "23:00:00", "23:30:00")
        os.utime(path, (moment("2026-12-30T00:10:00").timestamp(),) * 2)
        self.assertTrue(self.day()["complete"], "now it has one")


class WhoseNoteTest(DayTestCase):
    """The repositories `work` and `home`, in which the person is `me` and `mimi`, and a
    terminal in which nobody has said which of them is meant."""

    def setUp(self):
        super().setUp()
        rows = {}
        for repo, name in (("work", "me"), ("home", "mimi")):
            root = os.path.join(self.base, repo)
            memory = os.path.join(root, "teams", "own")
            self.write(os.path.join(memory, ".team-id"), "id-" + repo)
            build_synthetic_kb(memory, [{
                "id": who, "title": who, "category": "learnings", "created": DAY,
                "path": "learnings/%s.md" % who, "summary": who, "tags": ["x"],
                "author": who, "body": "\n# x\n"} for who in ("me", "mimi", "another")][
                    :3 if repo == "work" else 2])
            rows[repo] = {"folder": root, "me": name, "teams": {"id-" + repo: "own"}}
        self.write(mysettings.path(), json.dumps({"format": 1, "repositories": rows}))

    def saved(self, *names):
        self.kdir = os.path.join(self.base, *names)
        return self.day()["memory"]["notesSaved"], usageday._person(self.kdir)

    def test_each_repository_has_its_own_name(self):
        self.assertEqual(self.saved("home", "teams", "own"), ({"learning": 1}, "mimi"))
        self.assertEqual(self.saved("work", "teams", "own"), ({"learning": 1}, "me"))

    def test_a_memory_that_stands_in_no_settings_goes_by_the_name_of_before(self):
        self.kdir = os.path.join(self.base, "kb")
        self.note("one")
        self.assertEqual(self.saved("kb"), ({"learning": 1}, "me"))
        with mock.patch.dict(os.environ, {"AGENTWARE_USER_HANDLE": "another"}):
            self.assertEqual(usageday._person(self.kdir), "another")


if __name__ == "__main__":
    unittest.main()
