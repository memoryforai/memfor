"""Owning unit file for `agentware_lib.features.usagesend` (R-MOD-06).

What leaves for which day and memory, what each answer of the server means for the next time,
and what must never happen: a day twice, a day after a no, or an old answer after a new yes.
The sender is a stand-in here; the real one is proven in tests/integration.
"""

import argparse
import json
import os
import types
import unittest
from unittest import mock

from tests._fixtures import build_synthetic_kb, run_cli
from tests.unit.ops._usage_support import config, usageconsent, usageswitch
from tests.unit.ops.test_usageday import DAY, KEY, DayTestCase, moment

import agentware_lib.features.installrecord as installrecord  # noqa: E402
import agentware_lib.features.usagesend as usagesend  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402
import agentware_lib.ops.metrics.usagedue as usagedue  # noqa: E402
import agentware_lib.ops.metrics.usagemessage as usagemessage  # noqa: E402
import agentware_lib.ops.metrics.usagesource as usagesource  # noqa: E402

FIRST = "8fa26415-0fe4-4860-89e3-87a62d6c2603"
SECOND = "9ab26415-0fe4-4860-89e3-87a62d6c2603"
NOBODY = "7cd26415-0fe4-4860-89e3-87a62d6c2603"
RECORD = {"installId": "5f0c9c1e-7d1e-4a55-9a53-0d3c0b7f2a11", "packageVersion": "main@0a1b2c3",
          "platform": "windows", "architecture": "x64", "harnessInstalled": ["claude"],
          "pythonVersion": "3.12"}
#: Less than the record has: no exact version and no kind of processor.
CLIENT = {"version": "0.0.2", "platform": "windows", "harness": ["claude"]}


class SendTestCase(DayTestCase):
    """Two memories and the lines that name none; the yes was on the 27th at noon, so the
    28th and the 29th are due, and it is noon on the 30th."""

    def setUp(self):
        super().setUp()
        self.other = os.path.join(self.base, "other")
        os.makedirs(self.other)
        for kdir in (self.kdir, self.other):
            build_synthetic_kb(kdir)
        patch = mock.patch.object(usagesend.usagesource, "release", lambda _target: "0.0.2")
        patch.start()
        self.addCleanup(patch.stop)
        self.second = usagecount._fingerprint(self.other, KEY)
        self.yes_on("2026-12-27T12:00:00Z")
        self.given, self.answers = [], []

    def yes_on(self, since, **fields):
        self.write(os.path.join(self.usage, ".lock"), "")
        self.write(os.path.join(self.usage, "state.json"), json.dumps(dict({
            "since": since, "key": KEY, "folder": usageswitch.place(), "id": NOBODY, "memories": {
                self.memory: {"path": self.kdir, "id": FIRST},
                self.second: {"path": self.other, "id": SECOND}}}, **fields)))

    def clock(self, now, hours=0):
        super().clock(now, hours)
        for name, value in (("_now", lambda: moment(now)), ("_ZONE", usageday._ZONE)):
            patch = mock.patch.object(usagedue, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def search(self, *days, memory=None):
        self.lines(*((day + "T10:00:00Z", "search",
                      {"memory": memory or self.memory}) for day in days))

    def crash(self, day, place="other", error="KeyError"):
        self.lines((day + "T10:00:00Z", "crash",
                    {"memory": None, "place": place, "error": error}))

    def give(self, message):
        self.given.append(message)
        answer = self.answers.pop(0) if self.answers else "stored"
        return answer() if callable(answer) else answer

    def send(self):
        """What arrived this time: (id, day) of each message."""
        before = len(self.given)
        self.end = usagesend.send_due(lambda: RECORD, self.give)
        return [(message["id"], message["day"]) for message in self.given[before:]]

    def words(self, own_id=FIRST):
        return usageswitch.read_sent().get("days", {}).get(own_id, {})


class MessageTest(SendTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagesend.__doc__)

    def test_one_message_for_each_memory_and_one_for_what_names_none(self):
        self.search(DAY, DAY)
        self.search(DAY, memory=self.second)
        self.crash(DAY)
        self.assertEqual(self.send(), [(FIRST, DAY), (SECOND, DAY), (NOBODY, DAY)])
        top = {"schema": 1, "type": "daily", "day": DAY, "complete": True, "client": CLIENT}
        crash = {"place": "other", "error": "KeyError", "count": 1}
        self.assertEqual(self.given, [
            dict(top, id=FIRST, team="1", memory={"searches": 2}),
            dict(top, id=SECOND, team="1", memory={"searches": 1}),
            dict(top, id=NOBODY, failures={"crashes": [crash]})])
        self.assertEqual(self.end, (3, "done"))
        self.assertNotIn(RECORD["installId"], json.dumps(self.given))
        self.assertEqual(len({m["id"] for m in self.given}), 3)
        self.assertEqual(self.send(), [], "each day once")

    def test_the_size_of_the_team_is_a_range(self):
        profiles = os.path.join(self.kdir, "profiles")
        self.assertEqual(usagesend._team(os.path.join(self.base, "nowhere")), "1")
        os.makedirs(profiles, exist_ok=True)
        self.assertEqual(usagesend._team(self.kdir), "1")
        self.write(os.path.join(profiles, "notes.txt"), "")
        for count in range(1, 23):
            self.write(os.path.join(profiles, "p%d.md" % count), "")
            wanted = ("1" if count == 1 else "2-5" if count <= 5
                      else "6-20" if count <= 20 else "21+")
            self.assertEqual(usagesend._team(self.kdir), wanted, count)

    def test_names_that_an_update_took_away_do_not_cost_the_day(self):
        self.crash(DAY, "ops.gone:function", "GoneError")
        self.crash(DAY, "retrieval.recallcmd:cmd_recall", "OldError")
        self.assertEqual(self.send(), [(NOBODY, DAY)])
        self.assertEqual(self.given[0]["failures"]["crashes"], [
            {"place": place, "error": "other", "count": 1}
            for place in ("other", "retrieval.recallcmd:cmd_recall")])

    def test_a_memory_whose_folder_is_gone_is_left_out(self):
        self.search(DAY)
        self.search(DAY, memory=self.second)
        os.rename(self.other, self.other + ".away")
        self.assertEqual(self.send(), [(FIRST, DAY)])
        os.rename(self.other + ".away", self.other)
        self.assertEqual(self.send(), [(SECOND, DAY)], "nothing was marked meanwhile")

    def test_a_memory_that_came_later(self):
        self.search("2026-12-28", DAY)
        self.yes_on("2026-12-27T12:00:00Z",
                    memories={self.memory: {"path": self.kdir, "id": FIRST}})
        self.assertEqual(self.send(), [(FIRST, "2026-12-28"), (FIRST, DAY)])
        self.yes_on("2026-12-27T12:00:00Z")
        self.search(DAY, memory=self.second)
        self.assertEqual(self.send(), [(SECOND, DAY)])

    def test_a_renamed_memory_is_not_sent_a_second_time(self):
        """Its chats came along, and under its old name they were sent already."""
        self.search("2026-12-28", DAY)
        self.assertEqual(len(self.send()), 2)
        renamed = os.path.join(self.base, "renamed")
        os.rename(self.kdir, renamed)
        name = usagecount._fingerprint(renamed, KEY)
        with usageswitch.held():
            usageswitch.add_memory(usageswitch.current_state(), name, renamed, "2026-12-30")
        self.search("2026-12-30", "2026-12-31", memory=name)
        self.clock("2027-01-01T12:00:00Z")
        new_id = usageswitch.saved_state()["memories"][name]["id"]
        self.assertEqual(self.send(), [(new_id, "2026-12-31")])
        self.assertIs(usageday.summary("2026-12-30", renamed)["complete"], False)

    def test_a_state_of_an_earlier_version(self):
        """It is no proof of a yes any more: the person is asked again."""
        self.crash(DAY)
        path = os.path.join(self.usage, "state.json")
        whole = json.loads(self.read(path))
        for lacks in ("id", "folder"):
            self.write(path, json.dumps({name: whole[name] for name in whole if name != lacks}))
            self.assertFalse(usageswitch.sending())
            self.assertEqual(self.send(), [], lacks)
        self.write(path, json.dumps(whole))
        self.assertEqual(self.send(), [(NOBODY, DAY)], "so this test means something")


class DayOnceTest(SendTestCase):

    def worked_out(self):
        """The days that were worked out while sending, with their memory."""
        with mock.patch.object(usageday, "summary", wraps=usageday.summary) as summary:
            self.send()
        return [call.args for call in summary.call_args_list]

    def test_empty_incomplete_and_refused_days_are_worked_out_once(self):
        self.search("2026-12-28")
        self.raw(DAY, "{damaged")
        with mock.patch.object(usagemessage, "allowed", return_value=False):
            self.assertEqual(len(self.worked_out()), 6)
        self.assertEqual(self.given, [])
        self.assertEqual(self.words(), {"2026-12-28": "refused", DAY: "incomplete"})
        self.assertEqual(self.words(SECOND), {"2026-12-28": "empty", DAY: "incomplete"})
        self.assertEqual(self.worked_out(), [])

    def test_a_day_that_is_not_over_on_the_pc_gets_no_word(self):
        self.search(DAY)
        self.clock("2026-12-30T07:00:00Z", -8)
        self.assertEqual(self.send(), [])
        self.assertEqual(sorted(self.words()), ["2026-12-28"])
        self.clock("2026-12-30T08:00:00Z", -8)
        self.assertEqual(self.send(), [(FIRST, DAY)])

    def test_fourteen_each_time_the_oldest_first(self):
        days = ["2026-12-%02d" % day for day in range(15, 30)]
        self.search(*days)
        self.yes_on("2026-12-14T12:00:00Z")
        self.assertEqual(self.send(), [(FIRST, day) for day in days[:14]])
        self.assertEqual(self.end, (14, "enough"))
        self.assertEqual(self.send(), [(FIRST, days[14])])

    def test_fourteen_also_if_the_server_wants_none_of_them(self):
        days = ["2026-12-%02d" % day for day in range(1, 30)]
        self.search(*days)
        self.yes_on("2026-11-30T12:00:00Z")
        self.answers = ["rejected"] * 40
        self.assertEqual(self.send(), [(FIRST, day) for day in days[:14]])
        self.assertEqual(self.end, (0, "enough"))
        self.assertEqual(self.send(), [(FIRST, day) for day in days[14:28]])

    def test_not_older_than_thirty_days(self):
        self.yes_on("2026-11-01T12:00:00Z")
        self.search("2026-11-29", "2026-11-30")
        self.assertEqual(self.send(), [(FIRST, "2026-11-30")])

    def test_the_day_of_the_yes_is_never_sent(self):
        self.lines(("2026-12-27T13:00:00Z", "search", {}))
        self.assertTrue(self.day("2026-12-27")["complete"], "so this test means something")
        self.assertEqual(self.send(), [])
        self.assertNotIn("2026-12-27", self.words())

    def test_a_day_that_cannot_be_worked_out_holds_up_no_other(self):
        self.search("2026-12-28", DAY)
        really = usageday.summary

        def summary(day, kdir):
            if day == "2026-12-28" and kdir == self.kdir:
                raise KeyError("x")
            return really(day, kdir)

        with mock.patch.object(usageday, "summary", summary):
            self.assertRaises(KeyError, self.send)
        self.assertEqual([m["day"] for m in self.given], [DAY])
        self.assertEqual(self.words()["2026-12-28"], "tried 2026-12-30")
        self.assertEqual(self.send(), [(FIRST, "2026-12-28")])

    def test_a_day_that_never_works_out_is_one_crash_and_then_given_up(self):
        self.search(DAY)
        really = usageday.summary

        def summary(day, kdir):
            if day == DAY and kdir == self.kdir:
                raise KeyError("x")
            return really(day, kdir)

        with mock.patch.object(usageday, "summary", summary):
            self.assertRaises(KeyError, self.send)
            for now in ("2026-12-30T18:00:00Z", "2026-12-31T12:00:00Z", "2027-01-01T12:00:00Z"):
                self.clock(now)
                self.assertEqual(self.send(), [])
        self.assertEqual(self.words()[DAY], "failed")
        self.assertEqual(self.send(), [])

    def test_its_crash_counts_also_if_the_server_gives_no_answer(self):
        self.search("2026-12-28", DAY)
        really = usageday.summary
        self.answers = ["no answer"]
        with mock.patch.object(usageday, "summary", lambda day, kdir: (
                {}["x"] if (day, kdir) == ("2026-12-28", self.kdir) else really(day, kdir))):
            self.assertRaises(KeyError, self.send)
        self.assertEqual(self.words(), {"2026-12-28": "tried 2026-12-30"})

    def live(self, *times):
        """The actions of an answer, each written down at once."""
        path = self.write(os.path.join(self.kdir, "logs", "sessions", "open", "live.jsonl"),
                          "".join(json.dumps({"ts": when}) + "\n" for when in times))
        os.utime(path, (moment(times[-1]).timestamp(),) * 2)

    def test_a_day_waits_for_an_answer_that_is_open_over_night(self):
        self.search("2026-12-28", DAY)
        self.live(DAY + "T23:00:00Z", "2026-12-30T08:00:00Z")
        self.assertEqual(self.send(), [(FIRST, "2026-12-28")])
        self.assertNotIn(DAY, self.words(), "so it is asked again")
        self.assertEqual(self.words(SECOND)[DAY], "empty", "the other memory has none open")
        self.assertEqual(usagesend.messages(DAY, lambda: RECORD)[1][0], (self.kdir, "waiting"))
        copied = self.write(os.path.join(
            self.kdir, "logs", "sessions", "open", "main.jsonl"), json.dumps(
                {"type": "user", "timestamp": DAY + "T22:59:00Z", "message": {}}) + "\n")
        os.utime(copied, (moment("2026-12-30T12:30:00Z").timestamp(),) * 2)
        self.clock("2026-12-30T13:00:00Z")
        self.assertEqual(self.send(), [(FIRST, DAY)])

    def test_a_day_does_not_wait_for_ever(self):
        self.search(DAY)
        self.live(DAY + "T23:00:00Z")
        self.clock("2027-01-01T23:00:00Z")
        self.assertEqual(self.send(), [])
        self.clock("2027-01-02T07:00:00Z")
        self.assertEqual(self.send(), [(FIRST, DAY)])


class AnswerTest(SendTestCase):

    def setUp(self):
        super().setUp()
        self.search("2026-12-28", DAY)
        self.search(DAY, memory=self.second)
        self.all = [(FIRST, "2026-12-28"), (FIRST, DAY), (SECOND, DAY)]

    def test_rejected_is_never_tried_again_and_the_others_go(self):
        self.answers = ["rejected"]
        self.assertEqual(self.send(), self.all)
        self.assertEqual(self.end, (2, "done"))
        self.assertEqual(self.words(), {"2026-12-28": "rejected", DAY: "stored"})
        self.assertEqual(self.send(), [])

    def test_no_answer_and_the_day_comes_again_and_the_others_wait(self):
        for word in ("failed", "a word nobody knows"):
            self.answers = [word]
            self.assertEqual(self.send(), self.all[:1])
            self.assertEqual(self.end, (0, word))
            self.assertEqual(self.words(), {})
        self.answers = ["stored", "failed"]
        self.assertEqual(self.send(), self.all[:2])
        self.assertEqual(self.send(), self.all[1:], "one answered, the other two not")

    def test_without_an_address_no_day_is_marked(self):
        self.answers = ["off"]
        self.assertEqual(self.send(), self.all[:1])
        self.assertEqual(self.words(), {})
        self.assertEqual(self.send(), self.all, "nothing was lost when an address comes")

    def test_after_a_stop_nothing_goes_for_any_memory_until_a_new_yes(self):
        self.answers = ["stored", "stop"]
        self.assertEqual(self.send(), self.all[:2])
        self.assertFalse(usageswitch.sending(), "so no record leaves either")
        self.assertEqual(self.send(), [])
        self.assertEqual(self.end, (0, "no-consent"))
        usageconsent.switch_on()  # the choice was yes all the time
        self.assertEqual(self.send(), self.all[1:])

    def test_a_no_between_a_message_and_its_answer(self):
        def no():
            self.assertEqual(usageconsent.switch_off(), "")
            return "stored"

        self.answers = [no]
        self.assertEqual(self.send(), self.all[:1])
        self.assertFalse(os.path.exists(self.usage), "the folder stays gone")

    def test_a_no_while_a_day_is_worked_out(self):
        really = usageday.summary

        def summary(day, kdir):
            found = really(day, kdir)
            usageconsent.switch_off()
            return found

        with mock.patch.object(usageday, "summary", summary):
            self.assertEqual(self.send(), [])
        self.assertEqual(self.given, [])
        self.assertFalse(os.path.exists(self.usage))

    def test_a_no_written_by_hand_while_a_day_is_worked_out(self):
        really = usageday.summary

        def summary(day, kdir):
            found = really(day, kdir)
            self.write(self.home_config, "%s=1\n%s=no\n"
                       % (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY))
            return found

        with mock.patch.object(usageday, "summary", summary):
            self.assertEqual(self.send(), [])
        self.assertEqual(self.end, (0, "no-consent"))
        self.assertTrue(usagedue.known(FIRST), "nothing was deleted, only the yes is gone")

    def no_and_yes(self):
        usageconsent.switch_off()
        self.write(self.home_config, usageswitch.GATE_KEY + "=1\n")
        usageconsent.switch_on()

    def old_answer(self, word):
        def again():
            self.no_and_yes()
            return word

        self.answers = [again]
        self.assertEqual(self.send(), self.all[:1])
        self.assertEqual(usageswitch.read_sent(), {}, "the old answer is not written")

    def test_a_no_and_a_new_yes_between_a_message_and_its_answer(self):
        self.old_answer("stored")

    def test_a_no_and_a_new_yes_between_a_message_and_a_stop(self):
        self.old_answer("stop")

    def test_a_no_and_a_new_yes_while_a_day_is_worked_out(self):
        really = usageday.summary

        def summary(day, kdir):
            found = really(day, kdir)
            self.no_and_yes()
            return found

        with mock.patch.object(usageday, "summary", summary):
            self.assertEqual(self.send(), [], "the id of the message is gone")

    def test_an_event_at_the_moment_of_sending_keeps_its_line(self):
        def event():
            os.environ["AGENTWARE_KNOWLEDGE_DIR"] = self.kdir
            usagecount.ended(types.SimpleNamespace(command="recall"), 0)
            return "stored"

        before = len(usageswitch.day_files())
        with mock.patch.object(usagecount.dates, "utc_now_iso",
                               return_value="2026-12-30T12:00:00Z"):
            self.answers = [event]
            self.send()
        self.assertEqual(len(usageswitch.day_files()), before + 1)
        self.assertEqual(self.words()["2026-12-28"], "stored")


class ConditionTest(SendTestCase):

    def test_each_one_alone_missing_sends_nothing(self):
        self.search(DAY)
        gate, choice, emit = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                              usageswitch.EMIT_KEY)
        for own, given in (
                (choice + "=yes\n", {gate: "1"}), (gate + "=1\n", {choice: "yes"}),
                ("%s=1\n%s=no\n" % (gate, choice), {choice: "yes"}),
                ("%s=1\n%s=yes\n%s=0\n" % (gate, choice, emit), {emit: "1"}),
                ("%s=1\n%s=yes\n" % (gate, choice), {emit: "0"})):
            self.write(self.home_config, own)
            with self.subTest(own=own, given=given), mock.patch.dict(os.environ, given):
                self.assertEqual(self.send(), [])
        self.both_on()
        self.assertEqual(self.send(), [(FIRST, DAY)])

    def test_the_own_file_says_no_and_another_folder_yes(self):
        self.search(DAY)
        other = os.path.join(self.base, "project")
        os.makedirs(other)
        os.rename(self.usage, os.path.join(other, "usage"))
        self.write(os.path.join(other, "config.env"), self.read(self.home_config))
        self.write(self.home_config, usageswitch.CHOICE_KEY + "=no\n")
        with mock.patch.object(config, "HOME_CONFIG", os.path.join(other, "config.env")):
            path = os.path.join(other, "usage", "state.json")
            self.write(path, json.dumps(dict(json.loads(self.read(path)),
                                             folder=usageswitch.place())))
            self.assertTrue(usageswitch.counting(), "so this test means something")
            self.assertEqual(self.send(), [])


class CommandTest(SendTestCase):
    """The two hidden options of `register-install`, with a stand-in for the sender program."""

    def setUp(self):
        super().setUp()
        os.environ.pop(usagedue.RUNNING_KEY)
        self.got = os.path.join(self.base, "got.jsonl")
        program = self.write(os.path.join(self.base, "sender.py"), (
            "import json, sys\n"
            "given = json.load(sys.stdin)\n"
            "with open(%r, 'a') as f:\n"
            "    f.write(json.dumps(given) + '\\n')\n"
            "print(json.dumps({'state': 'stored'}))\n") % self.got)
        for owner, name, value in (
                (installrecord, "SENDER", program),
                (usagesource, "version", lambda _target: "main@0a1b2c3")):
            patch = mock.patch.object(owner, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_it(self, *argv):
        return run_cli(["register-install", *argv], self.kdir)

    def got_lines(self):
        if not os.path.exists(self.got):
            return []
        return [json.loads(line) for line in self.read(self.got).splitlines()]

    def test_it_gives_the_sender_the_message_the_yes_and_the_trial_address(self):
        self.search(DAY)
        address = "http://127.0.0.1:9/v1/reports"
        self.write(self.home_config, self.read(self.home_config)
                   + "%s=%s\n" % (usageswitch.SERVER_KEY, address))
        code, shown, _err = self.run_it("--day", DAY)
        self.assertEqual(code, 0)
        self.assertEqual(self.got_lines(), [], "looking at a day sends nothing")
        self.assertEqual(self.words(), {})
        self.assertEqual(self.run_it("--usage-numbers"), (0, "Days sent: 1 (done)\n", ""))
        [given] = self.got_lines()
        self.assertEqual(sorted(given), ["message", "numbers", "server"])
        self.assertIs(given["numbers"], True)
        self.assertEqual(given["server"], address)
        self.assertEqual([given["message"]], json.loads(shown), "exactly what was shown")
        self.assertTrue(usagemessage.allowed(given["message"]))
        self.assertFalse(os.path.exists(os.path.join(self.settings, "install.json")),
                         "it is no installation")

    def test_a_day_that_does_not_go_says_why(self):
        self.search(DAY)
        self.search("2026-12-27")
        for day, word, times in ((DAY, "empty", 2), ("2026-12-30", "incomplete", 3),
                                 ("2026-12-27", "incomplete", 3)):
            code, out, err = self.run_it("--day", day)
            self.assertEqual((code, len(json.loads(out))), (0, 3 - times), day)
            self.assertEqual(err.count("not sent (%s)" % word), times, day)
        self.assertEqual(self.run_it("--day", "yesterday")[0], 1)

    def test_with_a_switch_off_both_say_so_and_do_nothing(self):
        self.search(DAY)
        gate, choice = usageswitch.GATE_KEY, usageswitch.CHOICE_KEY
        for settings, words in ((choice + "=yes\n", "this version"),
                                (gate + "=1\n", "switched off"),
                                ("%s=1\n%s=no\n" % (gate, choice), "switched off")):
            self.write(self.home_config, settings)
            for argv in (("--usage-numbers",), ("--day", DAY), ("--day", "no-day")):
                code, out, err = self.run_it(*argv)
                self.assertEqual((code, out.count("\n"), err), (0, 1, ""))
                self.assertIn("Nothing is counted", out)
                self.assertIn(words, out)
        self.write(self.home_config, gate + "=1\n")
        with mock.patch.dict(os.environ, {choice: "yes"}):
            self.assertIn("switched off", self.run_it("--usage-numbers")[1])
        self.yes_on("2026-12-27T12:00:00Z")  # the no above deleted it
        self.write(self.home_config, choice + "=yes\n")
        with mock.patch.dict(os.environ, {gate: "1"}):
            self.assertTrue(usageswitch.counting(), "so this test means something")
            self.assertIn("Nothing is sent", self.run_it("--usage-numbers")[1])
        self.assertEqual(self.got_lines(), [])
        self.assertEqual(self.words(), {})

    def test_help_names_the_options_only_while_the_main_switch_is_on(self):
        def text():
            commands = argparse.ArgumentParser().add_subparsers()
            installrecord.register_register_install(
                commands, argparse.ArgumentParser(add_help=False))
            return commands.choices["register-install"].format_help()

        with mock.patch.object(usageswitch, "gate_open", return_value=False):
            hidden = text()
        self.assertIn("--show", hidden)
        self.assertNotIn("--usage-numbers", hidden)
        self.assertNotIn("--day", hidden)
        shown = text()
        self.assertIn("--usage-numbers", shown)
        self.assertIn("--day", shown)

    def test_the_process_in_the_background_goes_behind_all_others(self):
        with mock.patch.object(os, "nice", create=True) as nice:
            self.run_it("--usage-numbers")
            nice.assert_not_called()
            with mock.patch.dict(os.environ, {usagedue.RUNNING_KEY: "1"}):
                self.run_it("--usage-numbers")
            nice.assert_called_once_with(10)

    def test_a_sender_that_breaks_off_marks_no_day(self):
        self.search(DAY)
        broken = self.write(os.path.join(self.base, "broken.py"), "import os\nos._exit(3)\n")
        with mock.patch.object(installrecord, "SENDER", broken):
            self.assertEqual(self.run_it("--usage-numbers"),
                             (0, "Days sent: 0 (failed)\n", ""))
        self.assertEqual(self.run_it("--usage-numbers")[1], "Days sent: 1 (done)\n")


if __name__ == "__main__":
    unittest.main()
