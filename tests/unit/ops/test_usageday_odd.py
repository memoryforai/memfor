"""Unit file for odd files and open answers in `agentware_lib.ops.metrics.usageday`.

One damaged line, note or row costs only itself: everything else is counted, and the day is
not complete. The chats, the log of the loops and the index are made up.
"""

import json
import os
import time
import unittest

from tests.unit.ops.test_usagechats import answer, line, user
from tests.unit.ops.test_usageday import DAY, moment
from tests.unit.ops.test_usageday_failures import BEFORE, NEXT, ActionDayTestCase
from tests.unit.ops.test_usagefailures import call, result

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402
import agentware_lib.ops.sessionparse as sessionparse  # noqa: E402

NINES = "9" * 5000
DEEP = '{"a":' * 100000 + "1" + "}" * 100000


class OddTestCase(ActionDayTestCase):

    def sessions(self, name, file="main.jsonl"):
        return os.path.join(self.kdir, "logs", "sessions", name, file)

    def raw_log(self, name, text, written=DAY + "T13:00:00", file="main.jsonl"):
        path = self.sessions(name, file)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
        os.utime(path, (moment(written).timestamp(),) * 2)

    def good_chat(self):
        """One chat with one failure; what else is in the day must not change that."""
        self.chat("good", user("Hello", "08:00:00"),
                  call("ok", "08:01:00", command="make"),
                  result("ok", "08:01:01", "Exit code 2\nerror: no rule", True))

    def loop_log(self, *lines):
        self.write(os.path.join(self.kdir, "logs", "metrics.jsonl"),
                   "".join(text + "\n" for text in lines))
        sessionparse._reset_read_cache()

    def index(self, text):
        self.write(os.path.join(self.kdir, "index.json"),
                   text if isinstance(text, str) else json.dumps(text))


class OddChatTest(OddTestCase):

    def actions(self, *lines):
        """(all actions of the day, complete) with these raw lines in a second chat; the good
        chat has one."""
        self.good_chat()
        self.raw_log("odd", "\n".join(lines) + "\n")
        report = self.day()
        return report["failures"]["total"], report["complete"]

    def test_the_day_without_an_odd_line_is_complete(self):
        self.assertEqual(self.actions(user("Hi", "09:00:00")), (1, True))

    def test_a_damaged_line_costs_only_itself(self):
        for number, odd in enumerate((
                '{"type": "user", "timest', "[1, 2]", "7", "\x00\x00", '"text"', DEEP,
                line("user", "09:00:01", content="x").replace("2026-", "1960-"),
                line("user", "09:00:01", content="x").replace("2026-", "0001-"),
                line("user", "09:00:01", content="x").replace("2026-", "9999-"),
                line("user", "09:00:01", content="x").replace("+00:00", ""),
                json.dumps({"type": "user", "timestamp": 7}),
                json.dumps({"type": "user", "timestamp": "yesterday"}))):
            with self.subTest(number=number, begins=odd[:60]):
                self.assertEqual(self.actions(
                    user("Hi", "09:00:00"), odd, call("a", "09:01:00", command="make x"),
                    result("a", "09:01:01", "Exit code 2\nerror: x", True)), (2, False))

    def test_bytes_that_are_no_text(self):
        self.good_chat()
        self.raw_log("odd", user("Hi", "09:00:00").encode() + b"\n\xff\xfe{\xe9}\n")
        report = self.day()
        self.assertEqual((report["failures"]["total"], report["complete"]), (1, False))

    def test_odd_texts_that_are_no_damage(self):
        for number, lines in enumerate((
                [call("a", "09:01:00", command="head -n %s x/skills/a/SKILL.md" % NINES),
                 result("a", "09:01:01")],
                [call("a", "09:01:00", command="sed -n 1,%sp x/SKILL.md" % NINES),
                 result("a", "09:01:01")],
                [call("a", "09:01:00", command="x"),
                 result("a", "09:01:01", "recall: query='x' -> %s entries" % NINES)],
                [call("a", "09:01:00", command="x"), result("a", "09:01:01", (
                    '{\n  "query": "x",\n  "strategy": "bm25",\n  "count": %s,\n' % NINES))],
                [call("a", "09:01:00", "Skill", skill={"a": 1}), result("a", "09:01:01")],
                [call("a", "09:01:00", "Skill", skill=["a"]), result("a", "09:01:01")],
                [call("a", "09:01:00", "Read", file_path=["a"], offset="x"),
                 result("a", "09:01:01")],
                [call("a", "09:01:00", command={"a": 1}), result("a", "09:01:01")],
                [call("a", "09:01:00", command="\ud800 cat \ud800\x00"),
                 result("a", "09:01:01", "\ud800\x00")],
                [json.dumps({"type": "assistant", "message": "x",
                             "timestamp": moment("09:01:00").isoformat()})])):
            with self.subTest(number=number):
                self.assertEqual(self.actions(user("Hi", "09:00:00"), *lines),
                                 (len(lines), True))

    def test_an_answer_whose_numbers_cannot_be_right(self):
        good = answer("a", "09:01:00", new=5, written=7)
        for change in ({"input_tokens": -5}, {"output_tokens": 10 ** 12},
                       {"cache_read_input_tokens": int(NINES[:4000])}):
            odd = json.loads(good)
            odd["message"]["usage"].update(change)
            with self.subTest(change=list(change)):
                self.assertEqual(self.actions(user("Hi", "09:00:00"), json.dumps(odd)),
                                 (1, False))
        for usage in ([1], "x", 7):
            odd = json.loads(good)
            odd["message"]["usage"] = usage
            with self.subTest(usage=usage):
                self.assertEqual(self.actions(user("Hi", "09:00:00"), json.dumps(odd)),
                                 (1, False))

    def test_ids_that_are_no_text(self):
        for wrong in ({"a": 1}, [1], 7):
            sent, came = json.loads(call("a", "09:01:00", command="make x")), json.loads(
                result("a", "09:01:01", "Exit code 2\nerror: x", True))
            sent["message"]["id"] = wrong
            with self.subTest(message=wrong):
                self.assertEqual(self.actions(json.dumps(sent), json.dumps(came)), (2, False))
            sent["message"]["id"] = "m"
            sent["message"]["content"][0]["id"] = wrong
            came["message"]["content"][0]["tool_use_id"] = wrong
            with self.subTest(action=wrong):
                self.assertEqual(self.actions(json.dumps(sent), json.dumps(came)), (1, True))

    def test_an_empty_log(self):
        self.good_chat()
        self.raw_log("odd", "")
        self.assertIs(self.day()["complete"], False)
        self.assertIs(self.day(BEFORE)["complete"], True, "it was written on the other day")

    def test_a_log_that_was_cut(self):
        """The rest is missing from the last whole line until the log was written."""
        self.good_chat()
        self.raw_log("odd", user("Hi", "23:59:00") + '\n{"type": "assi',
                     NEXT + "T00:10:00")
        self.assertEqual([self.day(day)["complete"] for day in (BEFORE, DAY)], [True, False])
        self.raw_log("odd", user("Hi", BEFORE + "T09:00:00") + '\n{"type": "assi',
                     BEFORE + "T09:10:00")
        self.assertEqual([self.day(day)["complete"] for day in (BEFORE, DAY)], [False, True])

    def test_a_damaged_line_of_another_day(self):
        self.good_chat()
        self.raw_log("odd", "\n".join((
            user("Hi", BEFORE + "T09:00:00"), "{", user("Hi", BEFORE + "T09:00:05"),
            user("Hi", "09:00:00"))) + "\n")
        self.assertEqual([self.day(day)["complete"] for day in (BEFORE, DAY)], [False, True])

    def test_a_damaged_log_of_a_helper(self):
        self.good_chat()
        self.raw_log("good-zebrafish", "{", file=os.path.join("subagents", "h.jsonl"))
        self.assertIs(self.day()["complete"], False)

    def test_sixteen_thousand_failures_in_one_chat(self):
        """Also with one message that sent them all, and with a search before each."""
        lines = []
        for number in range(16000):
            at = "%02d:%02d:%02d" % (9 + number // 3600, number // 60 % 60, number % 60)
            lines += [call("k%d" % number, at, command="make %d" % number,
                           message="one" if number < 8000 else None),
                      result("k%d" % number, at, "Exit code 2\nerror: x", True)]
        self.raw_log("odd", "\n".join(lines) + "\n")
        begun = time.perf_counter()
        report = self.day()
        self.assertLess(time.perf_counter() - begun, 5)
        self.assertEqual((report["failures"]["total"], report["complete"]), (16000, True))


class OddMemoryTest(OddTestCase):

    def saved(self):
        report = self.day()
        return report.get("memory", {}).get("notesSaved"), report["complete"]

    def test_a_damaged_index_is_worked_out_from_the_notes(self):
        self.assertEqual(self.saved(), ({"learning": 1}, True))
        with open(os.path.join(self.kdir, "index.json"), encoding="utf-8") as f:
            entries = json.load(f)["entries"]
        for odd in ({}, [], 7, "", "{", DEEP, {"entries": 7}, {"entries": None},
                    {"entries": ["x"]}, {"entries": entries + ["x"]},
                    {"entries": entries + [{"path": 5, "created": DAY}]},
                    {"entries": entries + [{"path": "", "created": DAY}]},
                    {"entries": [dict(entry, created=[1]) for entry in entries]}):
            with self.subTest(odd=str(odd)[:40]):
                self.index(odd)
                self.assertEqual(self.saved(), ({"learning": 1}, True))

    def test_a_damaged_index_and_a_note_that_is_no_text(self):
        """Now nobody knows all the notes: the good rows count, and it is not complete."""
        with open(os.path.join(self.kdir, "index.json"), encoding="utf-8") as f:
            entries = json.load(f)["entries"]
        with open(os.path.join(self.kdir, "learnings", "third.md"), "wb") as f:
            f.write(b"---\nid: third\n---\ncaf\xe9\n")
        self.assertEqual(self.saved(), ({"learning": 1}, True), "the index is good")
        self.index({"entries": entries + ["x"]})
        self.assertEqual(self.saved(), ({"learning": 1}, False))

    def note_file(self, name, header, text=b"text\n"):
        with open(os.path.join(self.kdir, "learnings", name + ".md"), "wb") as f:
            f.write(("---\nid: %s\ncreated: %s\nauthor: me\n%s---\n" % (
                name, DAY, header)).encode("utf-8") + text)
        with open(os.path.join(self.kdir, "index.json"), encoding="utf-8") as f:
            data = json.load(f)
        data["entries"].append({"id": name, "path": "learnings/%s.md" % name,
                                "created": DAY})
        self.index(data)
        self.saved_here("learnings/%s.md" % name)

    def test_a_note_with_a_byte_that_is_no_text(self):
        self.note_file("odd", "category: decisions\ntags: [x]\n", b"caf\xe9\n")
        self.assertEqual(self.saved(), ({"learning": 1, "decision": 1}, True))

    def test_a_header_with_a_list_in_place_of_a_word(self):
        self.note_file("odd", "category: [a, b]\ntags: x\n")
        self.assertEqual(self.saved(), ({"learning": 1, "other": 1}, True))

    def test_a_row_whose_file_is_gone_or_can_be_none(self):
        with open(os.path.join(self.kdir, "index.json"), encoding="utf-8") as f:
            data = json.load(f)
        data["entries"] += [{"path": "learnings/gone.md", "created": DAY},
                            {"path": "learnings/\x00.md", "created": DAY}]
        self.index(data)
        self.assertEqual(self.saved(), ({"learning": 1}, True))


class OddLoopLogTest(OddTestCase):

    def test_a_damaged_line_costs_the_day(self):
        self.good_chat()
        good = json.dumps({"event": "terminal", "feature": "a", "outcome": "completed",
                           "ts": DAY + "T10:00:00Z"})
        self.loop_log(good, good)
        self.assertIs(self.day()["complete"], True)
        step = {"feature": "a", "ts": DAY + "T10:00:00Z", "phase": "main", "phase_wall_s": 1,
                "tasks_total": 3, "tasks_remaining": 1, "tasks_done_delta": 1,
                "self_heal_count": 0}
        for odd in (
                "{", "[" * 100000, "7", dict(step, phase_wall_s=10 ** 7),
                dict(step, tasks_total=-1), dict(step, tasks_total=10 ** 5),
                dict(step, tasks_total="3"), dict(step, phase={"x": 1}),
                dict(step, feature=["a"]), dict(step, ts="2026-13-45T00:00:00Z"),
                dict(step, event=["terminal"])):
            odd = odd if isinstance(odd, str) else json.dumps(odd)
            with self.subTest(odd=odd[:200]):
                self.loop_log(good, odd, good)
                report = self.day()
                self.assertEqual((report["failures"]["total"], report["complete"]), (1, False))
                self.assertIs(self.day(BEFORE)["complete"], True)

    def test_an_empty_log_costs_all_days_before_it(self):
        """memfor makes it with its first line, so an empty one has lost everything."""
        self.good_chat()
        self.loop_log()
        path = os.path.join(self.kdir, "logs", "metrics.jsonl")
        self.write(path, "")
        for written, complete in ((NEXT + "T09:00:00", [False, False]),
                                  (BEFORE + "T09:00:00", [False, True])):
            os.utime(path, (moment(written).timestamp(),) * 2)
            with self.subTest(written=written):
                self.assertEqual(
                    [self.day(day)["complete"] for day in (BEFORE, DAY)], complete)
        os.remove(path)
        self.assertIs(self.day()["complete"], True, "no loop ran yet")

    def test_lines_of_other_kinds_are_no_damage(self):
        self.good_chat()
        self.loop_log(*(json.dumps(dict(fields, ts=DAY + "T10:00:00Z")) for fields in (
            {}, {"event": "something-new", "feature": "a"}, {"feature": "a", "phase": "new"},
            {"event": "terminal", "feature": "a b", "outcome": "completed"},
            {"event": "terminal", "feature": "a", "outcome": "new"},
            {"event": "terminal", "feature": "a", "outcome": ["it ended all the same"]})))
        self.assertIs(self.day()["complete"], True)


class OpenAnswerTest(OddTestCase):
    """live.jsonl has each action at once, main.jsonl is copied when the answer is over."""

    def live(self, name, *times):
        self.raw_log(name, "".join(json.dumps({"ts": when, "tool": "Bash"}) + "\n"
                                   for when in times), times[-1][:19], "live.jsonl")

    def copied(self, name, when):
        self.raw_log(name, user("Hi", "09:00:00") + "\n", when)

    def complete(self, now=NEXT + "T12:00:00Z"):
        self.clock(now)
        waits = [day for day in (BEFORE, DAY, NEXT) if usageday.waits(day, self.kdir)]
        return [self.day(day)["complete"] for day in (BEFORE, DAY)], waits

    def test_an_answer_that_is_open_over_night(self):
        self.live("open", DAY + "T23:00:00Z", NEXT + "T00:30:00Z")
        self.assertEqual(self.complete(), ([True, False], [DAY, NEXT]))
        self.copied("open", DAY + "T22:00:00")  # the end of the answer before
        self.assertEqual(self.complete(), ([True, False], [DAY, NEXT]))
        self.copied("open", NEXT + "T00:40:00")
        self.assertEqual(self.complete(), ([True, True], []))

    def test_one_that_never_ends(self):
        self.live("died", DAY + "T23:00:00Z")
        for now, complete in (("2027-01-01T23:59:59Z", False), ("2027-01-02T00:00:00Z", True)):
            with self.subTest(now=now):
                self.assertEqual(self.complete(now)[0], [True, complete])

    def test_one_that_began_only_this_morning(self):
        self.copied("open", DAY + "T22:00:00")
        self.live("open", DAY + "T21:59:59Z", NEXT + "T09:00:00Z")
        self.assertEqual(self.complete(), ([True, True], [NEXT]))

    def test_the_lines_of_an_answer_that_is_over(self):
        self.live("over", DAY + "T10:00:00Z")
        self.copied("over", DAY + "T10:00:05")
        self.assertEqual(self.complete(), ([True, True], []))

    def prompts(self, *lines):
        """The log of all prompts: a head for each one, then its text."""
        self.write(os.path.join(self.kdir, "logs", "prompts.log"), "".join(
            "[%s] [session %s] [cwd /x] [origin=human] [turn=1]\nHello\n\n" % line
            for line in lines))

    def test_an_answer_in_which_nothing_went_well_yet(self):
        """It waits for a permission, or each action failed: live.jsonl has no line."""
        self.prompts((DAY + "T23:00:00Z", "open"))
        self.assertEqual(self.complete(), ([True, False], [DAY]))
        self.copied("open", DAY + "T22:00:00")
        self.assertEqual(self.complete(), ([True, False], [DAY]))
        self.copied("open", NEXT + "T00:40:00")
        self.assertEqual(self.complete(), ([True, True], []))
        self.prompts((DAY + "T09:00:00Z", "open"), (DAY + "T23:00:00Z", "open"))
        self.copied("open", DAY + "T10:00:00")
        self.assertEqual(self.complete(), ([True, False], [DAY]), "the last one counts")

    def test_only_the_head_of_a_prompt_counts(self):
        self.prompts((BEFORE + "T10:00:00Z", "one"), (DAY + "T10:00:00Z", "one"),
                     (DAY + "T09:00:00Z", "two"), ("yesterday", "three"),
                     (DAY + "T10:00:00Z", "unknown"))
        self.copied("one", DAY + "T10:00:05")
        self.copied("two", DAY + "T10:00:05")
        with open(os.path.join(self.kdir, "logs", "prompts.log"), "ab") as f:
            f.write(b" [%sT10:00:00Z] [session four]\n\xff\n" % DAY.encode())
        self.assertEqual(self.complete(), ([True, True], []))

    def test_nothing_is_waited_for_without_a_memory_or_a_log(self):
        self.live("open", DAY + "T23:00:00Z")
        self.assertIs(usageday.waits(DAY, None), False)
        self.assertIs(usagechats.is_open(os.path.join(self.base, "nowhere"),
                                         moment(DAY + "T00:00:00Z"),
                                         moment(NEXT + "T00:00:00Z")), False)

    def test_a_damaged_live_log(self):
        self.raw_log("odd", b"{\n[]\n\xff\n7\n", DAY + "T23:00:00", "live.jsonl")
        self.assertEqual(self.complete(), ([True, True], []))


if __name__ == "__main__":
    unittest.main()
