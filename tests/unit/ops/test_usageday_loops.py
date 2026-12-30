"""Unit file for the loops, plans and models in `agentware_lib.ops.metrics.usageday`.

A whole day worked out by hand, from the files as the loop, the counter and the hook that
copies the chats leave them. The numbers one by one: test_usageloops*.py, test_usageplans.py.
"""

import json
import os
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests.unit.ops.test_usagechats import HAIKU, OPUS, prompts, reviews
from tests.unit.ops.test_usageday import DAY, KEY, DayTestCase, moment, stamp

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402
import agentware_lib.ops.sessionparse as sessionparse  # noqa: E402

BEFORE, NEXT = "2026-12-28", "2026-12-30"
#: Stands in every name and text that must never be in a summary.
SECRET = "zebrafish"
A, B, C = ("2901%02d-%s" % (n, SECRET) for n in (1, 2, 3))
NAMES = {"pre": "PRE_PROMPT", "main": "MAIN_PROMPT", "post": "POST_PROMPT"}


class LoopDayTestCase(DayTestCase):
    """The memory of DayTestCase, with loops."""

    def setUp(self):
        super().setUp()
        self.numbers = 0

    def plan(self, name, text="# Plan\n"):
        """The file of a plan, and its fingerprint in the lines of the counter."""
        path = os.path.join(self.kdir, "work", name, "plan.md")
        if not os.path.exists(path):
            self.write(path, text)
        return usagecount._fingerprint(path, KEY)

    def new(self, when, plan):
        self.lines((when, "plan-new", {"plan": self.plan(plan)}))

    def start(self, when, plan=A):
        self.lines((when, "loop-start", {"plan": self.plan(plan)}))

    def in_log(self, **line):
        path = os.path.join(self.kdir, "logs", "metrics.jsonl")
        self.write(path, (self.read(path) if os.path.exists(path) else "")
                   + json.dumps(line) + "\n")
        sessionparse._reset_read_cache()

    def step(self, when, part="main", plan=A, seconds=60, done=0, total=3, delta=0, heals=0):
        self.in_log(ts=stamp(when), feature=plan, phase=part, phase_wall_s=seconds,
                    tasks_total=total, tasks_remaining=total - done,
                    tasks_done_delta=delta, self_heal_count=heals, stage="loop-" + part)

    def end(self, when, outcome="completed", plan=A):
        self.in_log(event="terminal", ts=stamp(when), feature=plan, outcome=outcome)

    def chat(self, *times, part=None, plan=A, model=OPUS, new=1, cached=0, written=0,
             answered=None):
        """A chat with an answer at the second of `times`, and a line at each other."""
        first = (reviews()[0] if part == "review" else "Hello " + SECRET if part is None
                 else prompts("/%s/work/%s" % (SECRET, plan))[NAMES[part]])
        self.numbers += 1
        lines = [{"type": "user", "message": {"content": first}}, {
            "type": "assistant", "message": {
                "id": "msg-%d" % self.numbers, "model": model, "usage": {
                    "input_tokens": new, "cache_read_input_tokens": cached,
                    "output_tokens": written}}}]
        lines += [{"type": "system", "text": SECRET}] * (len(times) - 2)
        path = os.path.join(self.kdir, "logs", "sessions",
                            "%s-%d" % (SECRET, self.numbers), "main.jsonl")
        self.write(path, "".join(json.dumps(dict(
            line, timestamp=moment(when).isoformat())) + "\n"
            for line, when in zip(lines, times)))
        os.utime(path, (moment(times[-1]).timestamp(),) * 2)

    def review(self, when, plan=A, **review):
        path = self.write(os.path.join(
            self.kdir, "work", plan, ".loop", "adversarial-review-round-1.json"),
            json.dumps(dict({"audit_incomplete": False, "findings": []}, **review)))
        os.utime(path, (moment(when).timestamp(),) * 2)

    def a_day(self):
        """Loop A finishes three tasks after one failed try and with a review; loop B, of
        the evening before, stops in a step without a line; C is refused; a chat."""
        self.new("08:00:00", A)
        # B: one task in the evening, one over midnight with a try on each day.
        self.start(BEFORE + "T23:00:00", B)
        self.step(BEFORE + "T23:10:00", plan=B, seconds=590, done=1, total=4, delta=1)
        self.chat(BEFORE + "T23:00:15", BEFORE + "T23:09:55", part="main", plan=B, new=1000)
        self.step(BEFORE + "T23:50:00", plan=B, seconds=1200, done=1, total=4)
        self.chat(BEFORE + "T23:30:05", BEFORE + "T23:49:55", part="main", plan=B,
                  model=HAIKU, new=10, cached=100, written=1)
        self.step("00:30:00", plan=B, seconds=1800, done=2, total=5, delta=0)
        self.chat("00:00:05", "00:29:55", part="main", plan=B, new=20, cached=200, written=2)
        self.chat("00:30:08", "00:39:55", part="main", plan=B, new=40, cached=400, written=4)
        self.end("00:40:00", "blocked_on_ambiguity", B)
        # A
        self.start("10:00:00", A)
        self.step("10:05:00", "pre", seconds=300)
        self.chat("10:00:05", "10:04:55", part="pre", new=100, cached=1000, written=10)
        self.step("10:15:00", seconds=590)
        self.chat("10:05:15", "10:14:55", part="main", model=HAIKU, new=200, cached=2000,
                  written=20)
        self.step("10:35:00", seconds=1190, done=2, delta=2)
        self.chat("10:15:15", "10:34:55", part="main", new=300, cached=3000, written=30)
        self.step("10:35:10", seconds=8, done=2)  # at the usage limit
        self.step("10:45:00", seconds=580, done=3, delta=1)
        self.chat("10:35:25", "10:44:55", part="main", new=400, cached=4000, written=40)
        self.step("10:47:00", seconds=110, done=3, heals=1)
        self.chat("10:45:15", "10:46:55", part="main", new=500, cached=5000, written=50)
        self.step("10:50:00", "post", seconds=170, done=3)
        self.chat("10:47:15", "10:49:55", part="post", new=600, cached=6000, written=60)
        self.chat("10:51:00", "11:09:00", part="review", new=700, cached=7000, written=70)
        self.review("11:09:30", findings=[
            {"verdict": "confirmed", "dimension": "correctness", "severity": "low",
             "summary": SECRET, "file": SECRET},
            {"verdict": "confirmed", "dimension": SECRET, "severity": SECRET},
            {"verdict": "refuted", "dimension": "security", "severity": "high"}])
        self.end("11:10:00")
        # C
        self.plan(C)
        self.end("12:00:00", "pre_hook_abort", C)
        self.chat("13:00:00", "13:01:00", new=7000)
        self.chat("13:10:00", "13:11:00", new=9000, cached=1000)

    WORKED_OUT = {
        "day": DAY, "complete": True,
        # No chat does anything here. HAIKU failed in A and in B; OPUS finished two tries of
        # A and one of B, and the lost step of B is its fourth.
        "memory": {"stepNotes": {HAIKU: {"none": {"tries": 2}},
                                 OPUS: {"none": {"tries": 4, "finished": 3}}}},
        "skills": {"tasksWithout": {"done": 4, "firstTry": 1, "tokens": {
            "new": 930, "cached": 9300, "written": 93}}},
        "plans": {"made": 1, "tasks": 3, "tasksAddedMidway": 1, "ended": {"finished": 1}},
        "loops": {
            "started": 2,
            "ended": {"blocked_on_ambiguity": 1, "completed": 1, "pre_hook_abort": 1},
            # B 590 + 1200 + 1800 s; A 300 + 590 + 1190 + 8 + 580 + 110 + 170 + 1200 s
            "minutes": {"count": 2, "total": 129, "longest": 69},
            "partMinutes": {"before": 5, "tasks": 101, "after": 3, "review": 20},
            # B 3000 s for one; A 1780 s for two and 580 s
            "taskMinutes": {"count": 4, "total": 89, "longest": 50},
            "emptySteps": 1, "selfRepairs": 1, "reviewRounds": 1,
            "reviewFindings": {"correctness": {"low": 1}, "other": {"other": 1}}},
        "models": {
            OPUS: {"done": 4, "firstTry": 1, "failedTries": 1,
                   "tokens": {"new": 720, "cached": 7200, "written": 72}},
            HAIKU: {"failedTries": 2,
                    "tokens": {"new": 210, "cached": 2100, "written": 21}}},
        "aroundTasks": {"tokens": {"new": 1900, "cached": 19000, "written": 190},
                        "minutes": 30},  # 300 + 110 + 170 + 1200 s
        "unfinished": {"tokens": {"new": 40, "cached": 400, "written": 4}},
        "startText": {"chats": {"count": 2, "middle": 8500},
                      # 220, 440; 1100, 2200, 3300, 4400, 5500, 6600
                      "steps": {"count": 8, "middle": 2750}},
        "failedLoops": [
            {"outcome": "blocked_on_ambiguity", "part": "tasks", "openTasks": 3, "tries": 1,
             "emptySteps": 0, "model": OPUS},
            {"outcome": "pre_hook_abort", "part": "start", "tries": 0, "emptySteps": 0}]}


class WholeDayTest(LoopDayTestCase):

    def test_a_day_worked_out_by_hand(self):
        self.a_day()
        self.assertEqual(self.day(), self.WORKED_OUT)

    def test_a_finished_day_stays_the_same(self):
        """Made one day and ten days later, with more loops, chats and tasks since."""
        self.a_day()
        self.start(NEXT + "T09:00:00", A)
        self.step(NEXT + "T09:10:00", done=3, total=9)
        self.chat(NEXT + "T09:00:05", NEXT + "T09:09:00", part="main", new=5)
        self.end(NEXT + "T09:20:00", "completed")
        self.start(NEXT + "T10:00:00", B)
        self.chat(NEXT + "T10:00:05", NEXT + "T10:09:00", part="review", new=5)
        self.assertEqual(self.day(), self.WORKED_OUT)
        self.clock("2027-01-08T12:00:00Z")
        self.write(os.path.join(self.kdir, "work", C, "plan.md"), "# Plan\n- ✅ **1** x\n")
        self.chat("2027-01-07T10:00:00", "2027-01-07T10:01:00")
        for number in range(1, 16):  # somebody went on with every chat of that day
            path = os.path.join(self.kdir, "logs", "sessions", "%s-%d" % (SECRET, number),
                                "main.jsonl")
            self.write(path, self.read(path) + json.dumps({
                "type": "assistant", "timestamp": "2027-01-07T11:00:00Z", "message": {
                    "id": "later", "model": HAIKU, "usage": {"input_tokens": 9}}}) + "\n")
        self.assertEqual(self.day(), self.WORKED_OUT)

    def test_all_tokens_of_the_loops_stand_in_one_day_only(self):
        """Every chat has another power of two."""
        self.start("23:00:00")
        for number, (part, first, last) in enumerate((
                ("pre", "23:00:05", "23:09:55"), ("main", "23:10:05", "23:19:55"),
                ("main", "23:20:05", "23:49:55"),
                ("main", "23:50:05", NEXT + "T00:09:55"),
                ("post", NEXT + "T00:10:05", NEXT + "T00:14:55"),
                ("review", NEXT + "T00:16:00", NEXT + "T00:20:00"),
                ("review", NEXT + "T00:17:00", NEXT + "T00:21:00"))):
            self.chat(first, last, part=part, new=2 ** number)
        self.step("23:10:00", "pre", seconds=600)
        self.step("23:20:00", seconds=600, done=1, delta=1)
        self.step("23:50:00", seconds=1800, done=1)
        self.step(NEXT + "T00:10:00", seconds=1200, done=2, delta=1)
        self.step(NEXT + "T00:15:00", "post", seconds=300, done=2)
        self.end(NEXT + "T00:30:00")
        self.clock("2027-01-02T12:00:00Z")
        new = {}
        for day in (BEFORE, DAY, NEXT, "2026-12-31"):
            report = self.day(day)
            new[day] = (
                report.get("models", {}).get(OPUS, {}).get("tokens", {}).get("new"),
                report.get("aroundTasks", {}).get("tokens", {}).get("new"))
            self.assertNotIn("unfinished", report)
        self.assertEqual(new, {BEFORE: (None, None), DAY: (2, 1), NEXT: (12, 112),
                               "2026-12-31": (None, None)})

    def test_nothing_that_did_not_happen(self):
        self.start("10:00:00")
        self.assertEqual(self.day(), {"day": DAY, "complete": True,
                                      "loops": {"started": 1}})
        self.assertNotIn("loops", self.day("2026-12-27"))

    def test_nothing_from_before_the_switching_on(self):
        self.a_day()
        self.since("2026-12-29T12:30:00Z")
        self.assertEqual(self.day(), {
            "day": DAY, "complete": True,
            "startText": {"chats": {"count": 2, "middle": 8500}}})

    def test_a_day_outside_of_the_counted_time_reads_no_log(self):
        """Also the first and the last day a date can be."""
        self.a_day()
        state = os.path.join(self.usage, "state.json")
        kept = self.read(state)
        os.remove(state)
        self.assertEqual(self.day(NEXT), {"day": NEXT, "complete": False})
        self.write(state, kept)
        with mock.patch.object(usagechats, "chats", side_effect=AssertionError):
            for day in ("0001-01-01", "2026-11-30", "2026-12-31", "9999-12-31"):
                self.assertEqual(self.day(day), {"day": day, "complete": False})
        for day in ("2026-12-01", NEXT):
            with self.subTest(day), mock.patch.object(
                    usagechats, "chats", return_value=[]) as read:
                self.day(day)
                read.assert_called()

    def test_a_loop_of_another_memory(self):
        self.lines(("10:00:00", "loop-start", {"plan": "f" * 16}))
        self.assertEqual(self.day(), {"day": DAY, "complete": True})

    def test_today_only_what_was_until_now(self):
        self.a_day()
        self.clock("2026-12-29T10:20:00Z")
        report = self.day()
        self.assertFalse(report["complete"])
        self.assertEqual(report["loops"], {
            "started": 1, "ended": {"blocked_on_ambiguity": 1},
            "minutes": {"count": 1, "total": 60, "longest": 60},
            "partMinutes": {"tasks": 60},
            "taskMinutes": {"count": 1, "total": 50, "longest": 50}})
        self.assertEqual(report["aroundTasks"]["tokens"]["new"], 100)


class OverMidnightTest(LoopDayTestCase):
    """The table of the days in the plan: what is counted on which day."""

    def setUp(self):
        super().setUp()
        self.clock("2027-01-30T12:00:00Z")

    def both(self, *path):
        """The value at `path` on DAY and on the day after it."""
        found = []
        for day in (DAY, NEXT):
            value = self.day(day)
            for name in path:
                value = value.get(name, {})
            found.append(value or None)
        return tuple(found)

    def test_a_loop_and_its_parts(self):
        self.new("23:00:00", A)
        self.start("23:30:00")
        self.step("23:50:00", seconds=1200, total=3)
        self.step(NEXT + "T00:10:00", seconds=600, done=1, total=4)
        self.step(NEXT + "T00:10:05", seconds=3, done=1, total=4)
        self.step(NEXT + "T00:15:00", "post", seconds=300, done=1, total=4, heals=1)
        self.review(NEXT + "T00:18:00", audit_incomplete=True, findings=[
            {"verdict": "confirmed", "dimension": "correctness", "severity": "low"}])
        self.end(NEXT + "T00:20:00")
        for path, both in (
                (("loops", "started"), (1, None)),
                (("loops", "ended"), (None, {"completed": 1})),
                (("loops", "minutes", "total"), (None, 40)),
                (("loops", "partMinutes"), (None, {"tasks": 30, "after": 5, "review": 5})),
                (("loops", "taskMinutes", "total"), (None, 30)),
                (("loops", "selfRepairs"), (None, 1)),
                (("loops", "reviewRounds"), (None, 1)),
                (("loops", "reviewsIncomplete"), (None, 1)),
                (("loops", "reviewFindings"), (None, {"correctness": {"low": 1}})),
                (("loops", "emptySteps"), (None, 1)),
                (("models", "unknown", "done"), (None, 1)),
                (("models", "unknown", "failedTries"), (None, 1)),
                (("aroundTasks", "minutes"), (None, 10)),
                (("plans", "made"), (1, None)), (("plans", "tasks"), (3, None)),
                (("plans", "tasksAddedMidway"), (None, 1)),
                (("plans", "ended"), (None, {"finished": 1}))):
            with self.subTest(path):
                self.assertEqual(self.both(*path), both)

    def test_a_refused_loop_counts_with_its_end(self):
        self.plan(A)
        self.end("23:59:59", "premise_falsified")
        self.assertEqual(self.both("loops"), (
            {"started": 1, "ended": {"premise_falsified": 1}}, None))

    def test_what_had_no_result(self):
        self.start("23:30:00")
        self.step("23:50:00", seconds=1190)
        self.chat("23:30:15", "23:49:55", part="main", new=5)
        self.end(NEXT + "T00:20:00", "unknown")
        self.assertEqual(self.both("unfinished", "tokens", "new"), (None, 5))
        self.assertEqual(self.both("models"), (None, {OPUS: {"failedTries": 1}}))
        self.assertEqual(self.both("startText", "steps", "count"), (1, None))

    def test_an_interrupted_loop(self):
        self.start("10:00:00")
        self.step("10:10:00", seconds=590)
        self.assertEqual(self.both("loops", "ended"), (None, {"interrupted": 1}))

    def test_a_plan_from_before_the_switching_on_is_not_a_new_one(self):
        self.lines(("2026-12-15T23:00:00Z", "plan-check",
                    {"plan": self.plan(A), "passed": True}))
        self.assertEqual(self.both("plans"), (None, None))

    def test_a_plan_that_nobody_started(self):
        self.new("2026-12-15T23:00:00Z", A)
        self.new("2026-12-16T01:00:00Z", B)
        self.assertEqual(self.both("plans", "ended"),
                         ({"neverStarted": 1}, {"neverStarted": 1}))


class WhichLogsTest(LoopDayTestCase):

    def read_since(self, day=DAY):
        """From when on the logs of the chats were read, one time after the other."""
        with mock.patch.object(usagechats, "chats", wraps=usagechats.chats) as read:
            self.day(day)
        return [call.args[1] for call in read.call_args_list]

    def test_old_logs_are_read_only_for_a_loop_of_that_time(self):
        self.start("2026-12-20T10:00:00Z")
        self.end("2026-12-20T11:00:00Z")
        self.start("10:00:00")
        self.assertEqual(self.read_since(), [moment(BEFORE + "T00:00:00")])
        self.start(BEFORE + "T01:00:00", B)
        self.step("08:00:00", plan=B)
        self.assertEqual(self.read_since(), [moment(BEFORE + "T00:00:00")])
        self.start("2026-12-26T12:00:00Z", C)
        for day in ("2026-12-27", BEFORE, DAY):
            self.step(day + "T11:00:00", plan=C)
        self.assertEqual(self.read_since(), [moment(BEFORE + "T00:00:00"),
                                             moment("2026-12-26T12:00:00Z")])

    def test_a_task_that_began_days_before_has_all_its_tokens(self):
        self.start("2026-12-26T12:00:00Z")
        for number, day in enumerate(("2026-12-27", BEFORE, DAY)):
            self.step(day + "T11:00:00", seconds=590, done=number // 2, delta=number // 2)
            self.chat(day + "T10:51:00", day + "T10:59:00", part="main", new=10 ** number)
        self.end("11:10:00")
        self.assertEqual(self.day()["models"][OPUS], {
            "done": 1, "failedTries": 2,
            "tokens": {"new": 111, "cached": 0, "written": 0}})

    def test_a_chat_alone_keeps_a_loop_alive(self):
        """Its lines alone would give the loop up on the 28th."""
        self.start("2026-12-27T08:00:00Z")
        self.chat("2026-12-27T08:00:05Z", "2026-12-27T08:01:00Z", BEFORE + "T07:00:00",
                  "06:00:00", "09:00:00", part="main", new=5)
        self.step("09:00:10", seconds=176400, done=1, delta=1)
        self.end("09:10:00")
        self.assertNotIn("loops", self.day(BEFORE))
        self.assertEqual(self.day()["loops"]["ended"], {"completed": 1})

    def test_never_from_before_the_switching_on(self):
        self.since(BEFORE + "T12:00:00Z")
        self.start("10:00:00")
        self.assertEqual(self.read_since(), [moment(BEFORE + "T12:00:00")])


class CommandTest(LoopDayTestCase):

    def metrics(self, *more):
        code, out, err = run_cli(["metrics", "--summary", "--day", DAY, *more], self.kdir)
        self.assertEqual((code, err), (0, ""))
        return out

    def test_no_name_and_no_text_is_ever_shown(self):
        self.a_day()
        prices = self.write(os.path.join(self.base, "prices.json"), json.dumps(
            {SECRET + "-model": {"input": 1.0, "output": 1.0}}))
        self.start("14:00:00", A)
        self.step("14:10:00", seconds=590, done=4, total=4, delta=1)
        self.chat("14:00:15", "14:09:00", part="main", model=SECRET + "-model", new=5)
        plan = usagecount._fingerprint(os.path.join(self.kdir, "work", A, "plan.md"), KEY)
        for more in ((), ("--format", "json"), ("--prices", prices, "--format", "json")):
            out = self.metrics(*more)
            for word in ("aroundTasks", OPUS, "other", "reviewFindings"):
                self.assertIn(word, out)
            for word in (SECRET, "2901", "msg-", plan, KEY, "work/", self.base):
                self.assertNotIn(word, out)
        self.assertEqual(json.loads(self.metrics("--format", "json"))["models"]["other"], {
            "done": 1, "firstTry": 1, "tokens": {"new": 5, "cached": 0, "written": 0}})

    def test_codex_as_json_and_as_text(self):
        """No chats: loops, times and tries count, and the tokens are not known."""
        self.start("10:00:00")
        self.step("10:05:00", "pre", seconds=300)
        self.step("10:20:00", seconds=890, done=1, delta=1)
        self.end("10:21:00", "hit_max_iterations")
        report = json.loads(self.metrics("--format", "json"))
        self.assertEqual(report["models"], {
            "unknown": {"done": 1, "firstTry": 1, "tokens": "none"}})
        self.assertEqual(report["aroundTasks"], {"tokens": "none", "minutes": 5})
        self.assertEqual(report["loops"]["taskMinutes"]["total"], 15)
        out = self.metrics()
        for words in ("models.unknown.tokens: none", "loops.partMinutes.before: 5",
                      "aroundTasks.minutes: 5"):
            self.assertIn(words, out)

    def test_switched_off_no_log_is_read(self):
        self.a_day()
        for settings in ("AGENTWARE_USAGE_GATE=1\n", "AGENTWARE_USAGE_METRICS=yes\n"):
            self.write(self.home_config, settings)
            with self.subTest(settings), \
                    mock.patch.object(usagechats, "chats", side_effect=AssertionError), \
                    mock.patch.object(usageday, "_events_until", side_effect=AssertionError):
                self.assertIn("Nothing is counted", self.metrics())


if __name__ == "__main__":
    unittest.main()
