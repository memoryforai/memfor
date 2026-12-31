"""Unit file for the memory of a day in `agentware_lib.ops.metrics.usageday`.

The lines of all memories of a PC lie in one file. A summary is about one memory: each line
counts for exactly one of them, or for none if nobody could say which one it was.
"""

import json
import os
import unittest
from unittest import mock

from tests._fixtures import build_synthetic_kb, run_cli
from tests.unit.ops._usage_support import link_folder, usageswitch
from tests.unit.ops.test_usageday import DAY, KEY, ONE, TWO, DayTestCase
from tests.unit.ops.test_usageday_loops import A, LoopDayTestCase

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402

CRASH = {"place": "cli:main", "error": "KeyError"}


class TwoMemoriesTest(LoopDayTestCase):

    def setUp(self):
        super().setUp()
        self.other = os.path.join(self.base, "other")
        os.makedirs(self.other)
        build_synthetic_kb(self.other, [])
        self.theirs = usagecount._fingerprint(self.other, KEY)

    def of(self, kdir, day=DAY):
        return usageday.summary(day, kdir)

    def test_each_has_only_its_own_lines(self):
        """The same plan name in both, so only the memory keeps them apart."""
        mine, theirs = {}, {"memory": self.theirs}
        for own, searches in ((mine, 3), (theirs, 1)):
            for n in range(searches):
                self.lines(("08:0%d:00" % n, "search", dict(own, chat="c%d" % n)))
            self.lines(("11:00:00", "crash", dict(CRASH, **own)))
        self.lines(("10:00:00", "skill", {"what": "proposed"}),
                   ("10:01:00", "skill", dict(theirs, what="approved")))
        self.new("08:00:00", A)
        self.start("10:00:00", A)
        self.step("10:10:00", done=3, delta=3)
        self.end("10:11:00")
        self.lines(("08:30:00", "plan-new", dict(theirs, plan=TWO)),
                   ("08:31:00", "plan-check", dict(theirs, plan=TWO, passed=False)),
                   ("08:32:00", "plan-check", dict(theirs, plan=TWO, passed=True)))
        path = self.write(os.path.join(self.other, "work", A, "plan.md"), "# Plan\n")
        self.lines(("12:00:00", "loop-start",
                    dict(theirs, plan=usagecount._fingerprint(path, KEY))))
        crashes = {"crashes": [dict(CRASH, count=1)]}
        ours = self.of(self.kdir)
        self.assertEqual(ours["memory"], {"searches": 3, "chatsWithSearch": 3})
        self.assertEqual(ours["skills"], {"new": {"proposed": 1}})
        self.assertEqual(ours["failures"], crashes)
        self.assertEqual((ours["plans"]["made"], ours["loops"]["started"]), (1, 1))
        self.assertEqual(ours["loops"]["ended"], {"completed": 1})
        self.assertNotIn("failedChecks", ours["plans"])
        self.assertEqual(self.of(self.other), {
            "day": DAY, "complete": True,
            "memory": {"searches": 1, "chatsWithSearch": 1},
            "plans": {"made": 1, "failedChecks": 1}, "loops": {"started": 1},
            "skills": {"new": {"approved": 1}}, "failures": crashes})

    def test_real_commands_in_two_memories(self):
        self.note("a")
        for kdir, times in ((self.kdir, 3), (self.other, 1)):
            for _ in range(times):
                self.assertEqual(run_cli(["recall", "x"], kdir)[0], 0)
        # The commands use the real clock.
        day = os.path.basename(usageswitch.day_files()[0])[:10]
        self.clock(day + "T23:59:59Z")
        for kdir, times in ((self.kdir, 3), (self.other, 1)):
            self.assertEqual(self.of(kdir, day)["memory"]["searches"], times)

    def test_one_memory_over_a_link_and_with_other_capital_letters(self):
        self.lines(("08:00:00", "search", {}), ("08:01:00", "crash", CRASH))
        self.note("a")
        link = os.path.join(self.base, "a-link")
        link_folder(self.kdir, link)
        expected = self.of(self.kdir)
        self.assertEqual(expected["memory"],
                         {"searches": 1, "notesSaved": {"learning": 1}})
        for spelling in [link, self.kdir + os.sep] + (
                [self.kdir.upper()] if os.name == "nt" else []):
            self.assertEqual(self.of(spelling), expected, spelling)

    def test_a_damaged_line_can_be_of_any_memory(self):
        self.raw(DAY, "{broken")
        for kdir in (self.kdir, self.other, None):
            self.assertFalse(self.of(kdir)["complete"])

    def test_a_memory_that_was_deleted(self):
        gone = os.path.join(self.base, "gone")
        self.lines(("08:00:00", "crash", dict(
            CRASH, memory=usagecount._fingerprint(gone, KEY))))
        self.assertEqual(self.of(gone)["failures"], {"crashes": [dict(CRASH, count=1)]})
        self.assertFalse(os.path.exists(gone))


class NoMemoryTest(DayTestCase):

    def test_a_line_without_a_memory_is_of_none_of_them(self):
        self.lines(("08:00:00", "crash", dict(CRASH, memory=None)),
                   ("08:01:00", "search", {}))
        self.assertEqual(self.day(), {"day": DAY, "complete": True,
                                      "memory": {"searches": 1}})
        self.assertEqual(usageday.summary(DAY, None), {
            "day": DAY, "complete": True,
            "failures": {"crashes": [dict(CRASH, count=1)]}})

    def test_for_no_memory_nothing_else_is_read(self):
        self.note("a")
        nobody = {"memory": None}
        self.lines(("08:00:00", "crash", dict(CRASH, **nobody)),
                   ("09:00:00", "plan-new", dict(nobody, plan=ONE, chat="c1")),
                   ("09:01:00", "loop-start", dict(nobody, plan=ONE)),
                   ("09:02:00", "plan-check", dict(nobody, plan=ONE, passed=True)))
        self.log("c1", "09:00:00", "09:02:00")
        with mock.patch.object(usageday, "_entries", side_effect=AssertionError), \
                mock.patch.object(usageday, "_notes", side_effect=AssertionError), \
                mock.patch.object(usageday, "_loop_numbers", side_effect=AssertionError), \
                mock.patch.object(usagechats, "log_files", side_effect=AssertionError):
            self.assertEqual(usageday.summary(DAY, None), {
                "day": DAY, "complete": True, "plans": {"made": 1},
                "failures": {"crashes": [dict(CRASH, count=1)]}})

    def test_without_a_state_and_without_a_memory(self):
        os.remove(os.path.join(self.usage, "state.json"))
        self.assertEqual(usageday.summary(DAY, None), {"day": DAY, "complete": False})

    def test_neither_path_nor_fingerprint_nor_id_is_in_a_summary(self):
        self.lines(("08:00:00", "search", {}), ("08:01:00", "crash", CRASH),
                   ("08:02:00", "crash", dict(CRASH, memory=None)))
        for kdir in (self.kdir, None):
            text = json.dumps(usageday.summary(DAY, kdir))
            self.assertIn("KeyError", text)
            for secret in (os.path.basename(self.base), self.memory, "8fa26415", KEY):
                self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
