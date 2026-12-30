"""What a command does that runs under a no: it is not counted, and its day is never sent
(agentware_lib.ops.metrics.usagecount, whose owning file is test_usagecount.py).

The chat of such a command lies in the memory all the same. So the day has to be noted, or the
summary of that day would tell what the person did while the no stood there.
"""

import datetime
import os
import unittest
from unittest import mock

from tests._fixtures import build_synthetic_kb, run_cli
from tests.unit.ops._usage_support import usageswitch
from tests.unit.ops.test_usagecount import CountTestCase

import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402


class WithoutAYesTest(CountTestCase):
    """What a command does that runs under a no: it is not counted, and its day is not sent."""

    def at(self, moment, hours=0):
        """The clock of the sending, and the one of the PC `hours` before UTC."""
        zone = datetime.timezone(datetime.timedelta(hours=hours))
        now = datetime.datetime.strptime(moment, "%Y-%m-%dT%H:%MZ").replace(
            tzinfo=datetime.timezone.utc)
        return mock.patch.multiple(usagecount.usagedue, _now=lambda: now, _ZONE=zone)

    def off_days(self, kdir=None):
        state = usageswitch.saved_state()
        return state["memories"].get(self.memory(kdir), {}).get("off", [])

    def test_its_day_is_noted_for_its_memory_and_no_line_is_written(self):
        self.run_ok("recall", "geofence")
        before = self.lines()
        choice, emit = usageswitch.CHOICE_KEY, usageswitch.EMIT_KEY
        for number, given in enumerate((
                {choice: "no"}, {choice: "off"}, {choice: "noo"}, {emit: "0"}), 1):
            with mock.patch.dict(os.environ, given), \
                    self.at("2026-12-%02dT12:00Z" % number):
                self.run_ok("recall", "geofence")
                self.crash(KeyError("x"))
            self.assertEqual(self.off_days()[-1], "2026-12-%02d" % number, given)
        for number, more in ((10, emit + "=0\n"), (11, choice + "=perhaps\n")):
            settings = self.read(self.home_config)
            self.write(self.home_config, settings + more)
            with self.at("2026-12-%02dT12:00Z" % number):
                self.run_ok("index", "validate")  # any command, also one that never counts
            self.write(self.home_config, settings)
            self.assertEqual(self.off_days()[-1], "2026-12-%02d" % number, more)
        self.assertEqual(self.lines(), before)
        self.assertEqual(len(self.off_days()), 6)

    def test_the_dates_it_can_belong_to(self):
        self.run_ok("recall", "geofence")
        for moment, hours, days in (
                ("2026-12-10T12:00Z", 0, ["2026-12-10"]),
                ("2026-12-10T05:59Z", 0, ["2026-12-09", "2026-12-10"]),  # began before midnight
                ("2026-12-10T06:00Z", 0, ["2026-12-10"]),
                ("2026-12-10T20:00Z", 9, ["2026-12-10", "2026-12-11"]),  # so it is for the notes
                ("2026-12-10T08:00Z", -9, ["2026-12-09", "2026-12-10"])):
            with self.at(moment, hours):
                self.assertEqual(sorted(usagecount.usagedue.days_of_now()), days, moment)

    def test_another_memory_keeps_its_day(self):
        self.run_ok("recall", "geofence")
        other = os.path.join(self.base, "other")
        os.makedirs(other)
        build_synthetic_kb(other)
        with mock.patch.dict(os.environ, {"AGENTWARE_KNOWLEDGE_DIR": other}):
            self.assertEqual(run_cli(["recall", "geofence"], other)[0], 0)
            with mock.patch.dict(os.environ, {usageswitch.CHOICE_KEY: "no"}), \
                    self.at("2026-12-10T12:00Z"):
                self.assertEqual(run_cli(["recall", "geofence"], other)[0], 0)
        self.assertEqual(self.off_days(other), ["2026-12-10"])
        self.assertEqual(self.off_days(), [])

    def test_a_no_that_was_typed_into_the_file_deletes_everything(self):
        self.run_ok("recall", "geofence")
        self.write(self.home_config, self.read(self.home_config)
                   + usageswitch.CHOICE_KEY + "=no\n")
        self.run_ok("index", "validate")
        self.assertFalse(os.path.exists(self.usage))
        self.both_on()
        self.assertEqual(self.lines(), [])

    def test_with_the_main_switch_off_nothing_is_noted_or_deleted(self):
        self.run_ok("recall", "geofence")
        before = {name: self.read(os.path.join(self.usage, name))
                  for name in os.listdir(self.usage)}
        self.write(self.home_config, usageswitch.CHOICE_KEY + "=no\n")
        self.run_ok("recall", "geofence")
        self.assertEqual({name: self.read(os.path.join(self.usage, name))
                          for name in os.listdir(self.usage)}, before)


if __name__ == "__main__":
    unittest.main()
