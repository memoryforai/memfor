"""Owning unit file for `agentware_lib.ops.metrics.usagedue` (R-MOD-06).

Which day is sent and when: with clocks before and behind UTC, at most once a day, each day
of each memory once, and never in the way of the command that starts it.
"""

import datetime
import json
import os
import subprocess
import sys
import threading
import time
import types
import unittest
import uuid
from unittest import mock

from tests.unit.ops._usage_support import (
    SCRIPTS, UsageHomeTestCase, config, usageconsent, usageswitch)

import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usagedue as usagedue  # noqa: E402

UTC = datetime.timezone.utc
SEARCH = types.SimpleNamespace(command="recall")
#: Ids whose minutes are 30, 100 and 0. The smallest one on the PC decides.
HALF_PAST = "10000000-0000-4000-8000-00000000003e"
HUNDRED = "00000000-0000-4000-8000-00000000001c"
NONE = "20000000-0000-4000-8000-000000000010"


def moment(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


class DueTestCase(UsageHomeTestCase):
    """Both switches on since noon of 1 December, one memory, and 30 minutes of its own."""

    def setUp(self):
        super().setUp()
        os.environ.pop(usagedue.RUNNING_KEY, None)
        self.both_on()
        self.kdir = os.path.join(self.base, "kb")
        os.makedirs(self.kdir)
        self.save_state()
        self.clock("2026-12-30T12:00:00Z")

    def save_state(self, since="2026-12-01T12:00:00Z", own=NONE, **memories):
        memories = memories or {"a" * 16: (HALF_PAST, self.kdir)}
        self.write(os.path.join(self.usage, ".lock"), "")
        self.write(os.path.join(self.usage, "state.json"), json.dumps(
            {"since": since, "key": "ab" * 32, "folder": usageswitch.place(), "id": own, "memories": {
                name: {"id": own_id, "path": path}
                for name, (own_id, path) in memories.items()}}))

    def clock(self, now, hours=0):
        zone = datetime.timezone(datetime.timedelta(hours=hours))
        for name, value in (("_now", lambda: moment(now)), ("_ZONE", zone)):
            patch = mock.patch.object(usagedue, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def sent(self, **fields):
        if fields:
            self.write(os.path.join(self.usage, "sent.json"), json.dumps(fields))
        return usageswitch.read_sent()

    def claim(self):
        with usageswitch.held() as ours:
            self.assertTrue(ours)
            return usagedue.claim()

    def days(self, own_id=HALF_PAST):
        """The days of a memory that wait."""
        return [day for found, _path, day in usagedue.waiting(usageswitch.saved_state())
                if found == own_id]


class WhenTest(DueTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagedue.__doc__)

    def test_the_made_up_ids_have_the_minutes_they_say(self):
        self.assertEqual([uuid.UUID(one).int % 120 for one in (HALF_PAST, HUNDRED, NONE)],
                         [30, 100, 0])

    def test_a_day_is_due_six_hours_after_its_end_plus_the_minutes(self):
        for hours, before, then in (
                (0, "2026-12-30T06:29:59Z", "2026-12-30T06:30:00Z"),
                (9, "2026-12-30T06:29:59Z", "2026-12-30T06:30:00Z"),
                # Six hours after the end in UTC the 29th is not over there.
                (-8, "2026-12-30T08:29:59Z", "2026-12-30T08:30:00Z"),
                (-11, "2026-12-30T11:29:59Z", "2026-12-30T11:30:00Z")):
            with self.subTest(hours=hours):
                self.sent(next="2026-12-30T06:00:00Z")
                self.clock("2026-12-29T23:00:00Z", hours)
                self.assertFalse(self.claim())
                # What the start of the day before wrote down is the time of this day.
                self.clock("2026-12-29T15:00:00Z", hours)
                self.sent(next="2026-12-29T14:00:00Z")
                self.assertTrue(self.claim())
                self.clock(before, hours)
                self.assertFalse(self.claim())
                self.clock(then, hours)
                self.assertTrue(self.claim())
                self.assertFalse(self.claim(), "once a day")

    def test_without_the_minutes_it_is_six_hours_to_the_second(self):
        self.save_state(**{"a" * 16: (NONE, self.kdir)})
        self.sent(next="2026-12-29T07:00:00Z")
        self.clock("2026-12-29T08:00:00Z")
        self.assertTrue(self.claim())
        for now, due in (("2026-12-30T05:59:59Z", False), ("2026-12-30T06:00:00Z", True)):
            self.clock(now)
            self.assertIs(self.claim(), due, now)

    def test_the_first_time_is_after_the_first_whole_day(self):
        self.save_state("2026-12-28T10:00:00Z")
        for now, due in (("2026-12-28T10:00:01Z", False), ("2026-12-29T23:00:00Z", False),
                         ("2026-12-30T06:29:59Z", False), ("2026-12-30T06:30:00Z", True)):
            self.clock(now)
            self.assertIs(self.claim(), due, now)

    def test_a_new_memory_with_a_smaller_id_makes_no_second_start(self):
        self.clock("2026-12-30T06:30:00Z")
        self.assertTrue(self.claim())
        self.save_state(**{"a" * 16: (HALF_PAST, self.kdir), "b" * 16: (HUNDRED, self.kdir)})
        self.sent(next="2026-12-30T06:30:00Z")
        self.assertTrue(self.claim())
        self.assertEqual(self.sent()["next"], "2026-12-31T07:40:00Z")

    def test_a_late_start_does_not_move_the_next_one(self):
        self.sent(next="2026-12-29T06:30:00Z")
        self.clock("2026-12-30T05:00:00Z")  # the 28th was never sent, the 29th is not ready
        self.assertTrue(self.claim())
        self.assertEqual(self.sent()["next"], "2026-12-30T06:30:00Z")

    def test_a_next_time_within_two_days_can_be_right(self):
        self.sent(next="2027-01-01T12:00:00Z")
        self.assertFalse(self.claim())

    def test_a_next_time_that_is_damaged_or_far_away_does_not_stop_it_for_ever(self):
        for wrong in ("", "tomorrow", 7, None, [], "2031-01-01T00:00:00Z",
                      "2027-01-01T12:00:01Z"):
            self.sent(next=wrong)
            self.assertTrue(self.claim(), wrong)
            self.assertEqual(self.sent()["next"], "2026-12-31T06:30:00Z")

    def test_a_clock_that_was_40_days_ahead_costs_no_day(self):
        """What was written then about days that are not over goes; the rest stays."""
        kept = {"2026-12-28": "stored", "2026-12-29": "empty"}
        self.clock("2027-02-08T12:00:00Z")
        self.sent(days={HALF_PAST: dict(kept, **{
            "2026-12-30": "empty", "2027-02-07": "empty", "no date": "stored"}), NONE: kept})
        self.assertTrue(self.claim())
        self.clock("2026-12-30T12:00:00Z")
        self.assertTrue(self.claim())
        self.assertEqual(self.sent(), {"days": {HALF_PAST: kept, NONE: kept},
                                       "next": "2026-12-31T06:30:00Z"})
        self.clock("2026-12-31T12:00:00Z")
        self.assertIn("2026-12-30", self.days())

    def test_a_clock_that_was_behind_sends_no_day_twice(self):
        """What the server has it keeps, whatever the clock says. The rest is looked at anew."""
        self.sent(next="2026-12-30T06:30:00Z", days={HALF_PAST: {
            "2026-12-20": "stored", "2026-12-28": "stored", "2026-12-29": "rejected"}})
        self.clock("2026-12-19T12:00:00Z")
        self.claim()
        self.assertEqual(self.sent()["days"][HALF_PAST],
                         {"2026-12-20": "stored", "2026-12-28": "stored"})
        self.clock("2026-12-30T12:00:00Z")
        self.assertEqual([day for day in self.days() if day >= "2026-12-20"], [
            "2026-12-%d" % day for day in range(20, 30) if day not in (20, 28)])

    def test_a_damaged_sent_json_begins_anew(self):
        for text in ("", "{", "[]", "7", '{"days": 7}', '{"days": {"x": 7}}',
                     '{"days": {"x": {"2026-12-28": 7}}}', "\x00\x00"):
            self.write(os.path.join(self.usage, "sent.json"), text)
            self.assertTrue(self.claim(), text)
            self.assertFalse(self.claim(), text)
            self.assertEqual(sorted(self.sent()), ["next"], text)


class ConditionTest(DueTestCase):

    def test_with_all_of_them_it_starts(self):
        self.assertTrue(self.claim())

    def test_each_one_alone_missing_starts_nothing_and_writes_nothing(self):
        gate, choice, emit = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                              usageswitch.EMIT_KEY)
        for own, given in (
                (choice + "=yes\n", {}), (choice + "=yes\n", {gate: "1"}),
                (gate + "=1\n", {}), (gate + "=1\n", {choice: "yes"}),
                ("%s=1\n%s=no\n" % (gate, choice), {choice: "yes"}),
                ("%s=1\n%s=yes\n%s=0\n" % (gate, choice, emit), {}),
                ("%s=1\n%s=yes\n" % (gate, choice), {emit: "0"})):
            self.write(self.home_config, own)
            with self.subTest(own=own, given=given), mock.patch.dict(os.environ, given):
                self.assertFalse(self.claim())
        self.assertEqual(self.sent(), {})

    def test_after_a_stop_of_the_server_only_a_new_yes_starts_it_again(self):
        self.sent(stop=True, days={HALF_PAST: {"2026-12-28": "stored"}})
        self.assertFalse(usageswitch.sending())
        self.assertFalse(self.claim())
        usageconsent.switch_on()  # the choice was yes all the time
        self.assertTrue(usageswitch.sending())
        self.assertEqual(self.sent(), {"days": {HALF_PAST: {"2026-12-28": "stored"}}})
        self.assertTrue(self.claim())

    def test_another_folder_for_the_settings_starts_nothing(self):
        other = os.path.join(self.base, "project", "config.env")
        self.write(other, self.read(self.home_config))
        self.write(self.home_config, usageswitch.CHOICE_KEY + "=no\n")
        with mock.patch.object(config, "HOME_CONFIG", other):
            state = json.loads(self.read(os.path.join(self.usage, "state.json")))
            path = self.write(os.path.join(usageswitch.folder(), "state.json"), json.dumps(state))
            self.assertFalse(usageswitch.counting(), "a copy is not the yes for this folder")
            self.assertFalse(self.claim())
            self.write(path, json.dumps(dict(state, folder=usageswitch.place())))
            self.assertTrue(usageswitch.counting(), "so this test means something")
            self.assertEqual(usagedue.usageswitch.saved_state(),
                             dict(state, folder=usageswitch.place()))
            self.assertFalse(self.claim())

    def test_the_process_that_sends_starts_no_other_one(self):
        with mock.patch.dict(os.environ, {usagedue.RUNNING_KEY: "1"}):
            self.assertFalse(self.claim())

    def test_a_file_that_cannot_be_written_starts_nothing(self):
        with mock.patch.object(usageswitch, "write_sent", side_effect=PermissionError):
            with self.assertRaises(OSError):
                self.claim()


class WhichTest(DueTestCase):

    def test_the_last_thirty_days_and_not_the_day_of_the_yes(self):
        self.save_state("2026-10-01T12:00:00Z")
        self.assertEqual((self.days()[0], self.days()[-1], len(self.days())),
                         ("2026-11-30", "2026-12-29", 30))
        self.save_state("2026-12-27T12:00:00Z")
        self.assertEqual(self.days(), ["2026-12-28", "2026-12-29"])

    def test_the_day_of_the_yes_on_the_clock_of_the_pc_is_not_whole_either(self):
        self.save_state("2026-12-27T20:00:00Z")  # the 28th there
        self.clock("2026-12-30T12:00:00Z", 9)
        self.assertEqual(self.days(), ["2026-12-29"])
        self.save_state("2026-12-28T01:00:00Z")  # 20:00 on the 27th there
        self.clock("2026-12-30T12:00:00Z", -5)
        self.assertEqual(self.days(), ["2026-12-29"], "and that of the log neither")

    def test_a_day_that_is_not_over_on_the_pc_comes_again(self):
        self.save_state("2026-12-28T12:00:00Z")
        self.clock("2026-12-30T07:00:00Z", -8)
        self.assertEqual(self.days(), [])
        self.clock("2026-12-30T08:00:00Z", -8)
        self.assertEqual(self.days(), ["2026-12-29"])

    def test_what_has_an_answer_does_not_come_again(self):
        self.save_state("2026-12-23T12:00:00Z")
        for day, word in (("2026-12-24", "stored"), ("2026-12-25", "rejected"),
                          ("2026-12-26", "empty"), ("2026-12-27", "incomplete"),
                          ("2026-12-28", "refused")):
            self.assertTrue(usagedue.note(HALF_PAST, day, word))
        self.assertEqual(self.days(), ["2026-12-29"])
        self.assertEqual(len(self.days(NONE)), 6, "each id for itself")

    def test_a_memory_only_after_the_day_of_its_first_line(self):
        """Under the name it had before, its days were sent already."""
        self.save_state("2026-12-25T12:00:00Z")
        with usageswitch.held():
            usageswitch.add_memory(usageswitch.current_state(), "b" * 16, self.base,
                                   "2026-12-27")
        state = usageswitch.saved_state()
        own_id = state["memories"]["b" * 16]["id"]
        self.assertEqual(self.days(own_id), ["2026-12-28", "2026-12-29"])
        self.assertEqual(len(self.days()), 4)
        self.assertEqual([len(usagedue.sources(state, *day)) for day in (
            (), ("2026-12-25",), ("2026-12-26",), ("2026-12-27",), ("2026-12-28",))],
            [3, 0, 2, 2, 3])

    def test_the_oldest_day_first_and_the_memories_in_turn(self):
        gone = os.path.join(self.base, "gone")
        self.save_state("2026-12-27T12:00:00Z", **{
            "a" * 16: (HALF_PAST, self.kdir), "b" * 16: (HUNDRED, self.base),
            "c" * 16: ("30000000-0000-4000-8000-000000000001", gone)})
        self.assertTrue(usagedue.note(HUNDRED, "2026-12-28", "stored"))
        self.assertEqual(usagedue.waiting(usageswitch.saved_state()), [
            (HALF_PAST, self.kdir, "2026-12-28"), (NONE, None, "2026-12-28"),
            (HALF_PAST, self.kdir, "2026-12-29"), (HUNDRED, self.base, "2026-12-29"),
            (NONE, None, "2026-12-29")])
        os.makedirs(gone)  # a disk that is there again
        self.assertEqual(len(self.days("30000000-0000-4000-8000-000000000001")), 2)


class NoteTest(DueTestCase):

    def test_entries_older_than_35_days_go(self):
        self.sent(next="2026-12-31T06:30:00Z", days={HALF_PAST: {
            "2026-11-24": "stored", "2026-11-25": "stored"}})
        self.assertTrue(usagedue.note(HALF_PAST, "2026-12-29", "stored"))
        self.assertEqual(self.sent(), {"next": "2026-12-31T06:30:00Z", "days": {
            HALF_PAST: {"2026-11-25": "stored", "2026-12-29": "stored"}}})

    def test_a_day_that_cannot_be_worked_out_is_tried_on_three_days(self):
        day = "2026-12-29"
        for now, first, word in (
                ("2026-12-30T12:00:00Z", True, "tried 2026-12-30"),
                ("2026-12-30T23:00:00Z", False, "tried 2026-12-30"),
                ("2026-12-31T12:00:00Z", False, "tried 2026-12-30 2026-12-31"),
                ("2027-01-01T12:00:00Z", False, usagedue.FAILED)):
            self.clock(now)
            self.assertIn(day, self.days())
            self.assertIs(usagedue.failed(HALF_PAST, day), first, now)
            self.assertEqual(self.sent()["days"][HALF_PAST], {day: word})
        self.assertNotIn(day, self.days())
        self.assertIn(day, self.days(NONE), "each id for itself")

    def test_after_a_no_a_failed_day_is_not_written(self):
        usageconsent.switch_off()
        self.assertIs(usagedue.failed(HALF_PAST, "2026-12-29"), False)
        self.assertFalse(os.path.exists(self.usage))

    def test_a_stop_marks_no_day(self):
        self.assertTrue(usagedue.note(HALF_PAST, "2026-12-29", usageswitch.STOP))
        self.assertEqual(self.sent(), {"stop": True, "days": {}})

    def test_after_a_no_nothing_is_written_and_the_folder_stays_gone(self):
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertFalse(os.path.exists(self.usage))
        begin = time.monotonic()
        self.assertFalse(usagedue.note(HALF_PAST, "2026-12-29", "stored"))
        self.assertLess(time.monotonic() - begin, 2, "there is nothing to wait for")
        self.assertFalse(os.path.exists(self.usage))

    def test_a_word_waits_for_a_lock_that_somebody_has_for_a_second(self):
        """An answer that is not written lets the same day go out again."""
        has_it = threading.Event()

        def hold():
            with usageswitch.held() as ours:
                self.assertTrue(ours)
                has_it.set()
                time.sleep(1)
        other = threading.Thread(target=hold)
        other.start()
        self.addCleanup(other.join)
        self.assertTrue(has_it.wait(10))
        self.assertTrue(usagedue.note(HALF_PAST, "2026-12-29", "stored"))
        self.assertEqual(self.sent()["days"][HALF_PAST], {"2026-12-29": "stored"})

    def test_a_lock_file_that_a_no_has_just_deleted_does_not_come_back(self):
        lock = os.path.join(self.usage, ".lock")
        for name in ("state.json", ".lock"):  # the last two, right before the folder
            os.remove(os.path.join(self.usage, name))
        self.assertFalse(usagedue.note(HALF_PAST, "2026-12-29", "stored"))
        self.assertFalse(os.path.exists(lock), "else the folder could not be deleted")
        self.assertEqual(usageconsent.switch_off(), "")
        os.rmdir(self.usage)  # what the no does last; it fails if anything came back

    def test_after_a_no_and_a_new_yes_the_old_answer_is_not_written(self):
        usageconsent.switch_off()
        self.write(self.home_config, usageswitch.GATE_KEY + "=1\n")
        usageconsent.switch_on()
        for word in ("stored", usageswitch.STOP):
            self.assertFalse(usagedue.note(HALF_PAST, "2026-12-29", word))
        self.assertEqual(self.sent(), {})
        self.assertTrue(usagedue.note(usageswitch.saved_state()["id"], "2026-12-29", "empty"))

    def test_a_damaged_state_takes_what_was_sent_with_it(self):
        self.sent(days={HALF_PAST: {"2026-12-28": "stored"}})
        self.write(os.path.join(self.usage, "state.json"), "{")
        self.assertFalse(usageswitch.sending())
        self.assertEqual(usageconsent.switch_on(), "")
        self.assertFalse(os.path.exists(os.path.join(self.usage, "sent.json")))


class StartTest(DueTestCase):
    """What a counted command does. The process that is started is a stand-in."""

    def program(self, text):
        path = self.write(os.path.join(self.base, "stand-in.py"), text)
        return mock.patch.object(usagedue, "_PROGRAM", path)

    def wait_for(self, path):
        until = time.monotonic() + 30
        while not os.path.exists(path):
            self.assertLess(time.monotonic(), until, "nothing was started")
            time.sleep(0.01)

    def test_a_counted_command_starts_it_after_the_lock_was_given_back(self):
        free = []

        def start():
            with usageswitch.held(0) as ours:
                free.append(ours)

        with mock.patch.object(usagedue, "start", start):
            usagecount.ended(SEARCH, 1)  # it failed, so it does not count
            self.assertEqual(free, [])
            usagecount.ended(SEARCH, 0)
            usagecount.ended(SEARCH, 0)
        self.assertEqual(free, [True], "once, and nobody had to wait for it")

    def test_a_start_that_fails_costs_no_line_and_is_not_tried_again_today(self):
        with mock.patch.object(usagedue.subprocess, "Popen", side_effect=OSError) as popen:
            usagecount.ended(SEARCH, 0)
            usagecount.ended(SEARCH, 0)
        self.assertEqual(popen.call_count, 1)
        self.assertEqual(sum(len(self.read(path).splitlines())
                             for path in usageswitch.day_files()), 2)

    def test_what_is_started(self):
        said = os.path.join(self.base, "said.json")
        with self.program(
                "import json, os, sys\n"
                "with open(%r, 'w') as f:\n"
                "    json.dump([sys.argv[1:], os.getcwd(), os.environ.get(%r),\n"
                "               sys.stdin.read(), os.environ.get('GIT_DIR')], f)\n"
                "os.rename(%r, %r)\n" % (said + ".new", usagedue.RUNNING_KEY,
                                         said + ".new", said)), \
                mock.patch.dict(os.environ, {"GIT_DIR": "/of/a/hook"}):
            usagedue.start()
            self.wait_for(said)
        argv, place, running, given, git = json.loads(self.read(said))
        self.assertIsNone(git, "else git would answer for the project of the hook")
        self.assertEqual(argv, ["register-install", "--usage-numbers"])
        self.assertEqual(os.path.realpath(place), self.base, "the home folder")
        self.assertEqual((running, given), ("1", ""))
        self.assertNotIn(usagedue.RUNNING_KEY, os.environ)

    def test_the_program_is_the_one_of_this_checkout(self):
        self.assertEqual(usagedue._PROGRAM, os.path.join(SCRIPTS, "agentware"))
        self.assertTrue(os.path.isfile(usagedue._PROGRAM))

    def test_a_caller_that_reads_the_output_to_its_end_does_not_wait(self):
        done = os.path.join(self.base, "done")
        slow = self.write(os.path.join(self.base, "slow.py"),
                          "import time\ntime.sleep(4)\nopen(%r, 'w').close()\n" % done)
        code = ("import sys\nsys.path.insert(0, %r)\n"
                "import agentware_lib.ops.metrics.usagedue as due\n"
                "due._PROGRAM = %r\ndue.start()\nprint('over')\n" % (SCRIPTS, slow))
        begin = time.monotonic()
        found = subprocess.run([sys.executable, "-W", "always", "-c", code],
                               capture_output=True, text=True)
        took = time.monotonic() - begin
        self.assertEqual((found.stdout, found.stderr), ("over\n", ""))
        self.assertFalse(os.path.exists(done), "it is still running")
        self.assertLess(took, 3.5)
        self.wait_for(done)

    def test_two_commands_at_the_same_moment_start_one(self):
        program = (
            "import os, sys, time\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.ops.metrics.usagedue as due\n"
            "import agentware_lib.ops.metrics.usageswitch as switch\n"
            "open(sys.argv[2] + '.' + sys.argv[3], 'w').close()\n"
            "while not os.path.exists(sys.argv[2]): time.sleep(0.001)\n"
            "with switch.held(30) as ours:\n"
            "    print(ours and due.claim())\n")
        start = os.path.join(self.base, "start")
        self.save_state((datetime.datetime.now(UTC) - datetime.timedelta(days=5)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"))  # these processes have the real clock
        environment = {k: v for k, v in os.environ.items() if k != "AGENTWARE_CONFIG_HOME"}
        running = [subprocess.Popen(
            [sys.executable, "-c", program, SCRIPTS, start, str(n)], text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment, cwd=self.base)
            for n in range(4)]
        for n in range(4):
            self.wait_for("%s.%d" % (start, n))
        self.write(start, "")
        answers = [process.communicate(timeout=60) for process in running]
        self.assertEqual([err for _out, err in answers], [""] * 4)
        self.assertEqual(sorted(out.strip() for out, _err in answers),
                         ["False"] * 3 + ["True"])


class ImportTest(unittest.TestCase):

    def test_the_counter_loads_neither_the_day_nor_the_message(self):
        code = ("import sys\nsys.path.insert(0, %r)\n"
                "import agentware_lib.ops.metrics.usagecount\n"
                "print([m for m in sys.modules if m.endswith(('.usageday', '.usagemessage',"
                " '.usagesend'))], 'agentware_lib.ops.metrics.usagedue' in sys.modules)"
                % SCRIPTS)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             check=True).stdout
        self.assertEqual(out.strip(), "[] True")


if __name__ == "__main__":
    unittest.main()
