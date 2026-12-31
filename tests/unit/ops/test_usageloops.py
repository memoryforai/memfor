"""Owning unit file for `agentware_lib.ops.metrics.usageloops` (R-MOD-06).

When a loop began and how it ended, worked out from made-up lines of the counter and a
made-up `logs/metrics.jsonl`; its repairs, and what its review found, from made-up files
of the review. What its steps achieved: test_usageloops_steps.py.
"""

import json
import os
import unittest

from tests.unit.ops._loops_support import (
    A, B, DAY, NEXT, LoopsTestCase, moment, stamp)

import agentware_lib.ops.fleet as fleet  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402


class RunTest(LoopsTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usageloops.__doc__)

    def test_a_run_that_ends_well(self):
        self.start("10:00:00")
        self.step("10:05:00", part="pre")
        self.step("10:20:00")
        self.end("10:30:00")
        self.assertEqual(self.runs(), [("29T10:00:00", "29T10:30:00", "completed")])
        self.assertEqual(self.loops(), {"started": 1, "ended": {"completed": 1}})

    def test_each_outcome_and_the_words_nobody_knows(self):
        """`unknown` is what the loop writes if somebody stopped it."""
        told = {word: word for word in fleet.LOOP_OUTCOME_ENUM}
        told.update({"unknown": "stopped", "C:\\secret": "other", "": "other",
                     "interrupted": "other"})
        self.assertIn("adversarial_review_blocked", told)
        for word, outcome in told.items():
            with self.subTest(word):
                self.starts = []
                self.empty_log()
                if word not in ("pre_hook_abort", "premise_falsified"):
                    self.start("10:00:00")
                self.end("10:30:00", word)
                self.assertEqual(self.loops(), {"started": 1, "ended": {outcome: 1}})

    def test_an_outcome_that_is_no_word(self):
        for value in (None, 5, ["completed"], {"a": 1}):
            with self.subTest(value):
                self.starts = []
                self.empty_log()
                self.start("10:00:00")
                self.end("10:30:00", value)
                self.assertEqual(self.loops()["ended"], {"other": 1})

    def test_a_loop_refused_before_it_begins_is_a_run_of_its_own(self):
        for word in ("pre_hook_abort", "premise_falsified"):
            self.empty_log()
            self.end("09:00:00", word)
            self.assertEqual(self.runs(), [("29T09:00:00", "29T09:00:00", word)])
            self.assertEqual(self.loops(), {"started": 1, "ended": {word: 1}})

    def test_a_refused_loop_never_closes_an_open_run(self):
        self.start("10:00:00")
        self.end("10:10:00", "pre_hook_abort")
        self.end("10:11:00", "premise_falsified")
        self.end("10:30:00")
        self.assertEqual(self.runs(), [
            ("29T10:00:00", "29T10:30:00", "completed"),
            ("29T10:10:00", "29T10:10:00", "pre_hook_abort"),
            ("29T10:11:00", "29T10:11:00", "premise_falsified")])

    def test_four_days_after_the_last_sign_of_life(self):
        self.start("10:00:00")
        self.step("11:00:00")
        still = ("29T10:00:00", None, None)
        self.assertEqual(self.runs("2027-01-02T10:00:00"), [still], "an hour less")
        self.assertEqual(self.runs("2027-01-02T11:00:00"), [still], "not yet over")
        given_up = ("29T10:00:00", "02T11:00:00", "interrupted")
        self.assertEqual(self.runs("2027-01-02T12:00:00"), [given_up], "an hour more")
        self.assertEqual(self.loops(), {"started": 1, "ended": {}})
        self.assertEqual(self.loops("2027-01-02"),
                         {"started": 0, "ended": {"interrupted": 1}})

    def test_a_laptop_that_sleeps_over_a_weekend(self):
        """From Friday, 18 December, to Monday, in the middle of the second step."""
        self.start("2026-12-18T15:00:00")
        self.step("2026-12-18T15:50:00", done=1, delta=1)
        self.step("2026-12-21T08:20:00", done=2, delta=1)
        self.step("2026-12-21T08:38:00", done=3, delta=1)
        self.end("2026-12-21T08:40:00")
        monday = self.found("2026-12-22T00:00:00")
        self.assertEqual([(run.end, run.outcome, len(run.steps)) for run in monday],
                         [(moment("2026-12-21T08:40:00"), "completed", 3)])
        done = usageloops.work(monday[0])
        self.assertEqual((len(done.tasks), done.unfinished), (3, []))
        for day in ("2026-12-18", "2026-12-19", "2026-12-20"):
            self.assertEqual(self.loops(day)["ended"], {}, day)

    def test_a_start_alone_is_a_sign_of_life(self):
        self.start("10:00:00")
        self.assertEqual(self.runs("2027-01-02T12:00:00"),
                         [("29T10:00:00", "02T10:00:00", "interrupted")])

    def test_each_step_keeps_a_long_run_alive(self):
        self.start("10:00:00")
        self.step(NEXT + "T09:00:00")
        self.step("2026-12-31T08:00:00")
        self.end("2026-12-31T20:00:00")
        self.assertEqual(self.runs("2027-01-05T00:00:00"),
                         [("29T10:00:00", "31T20:00:00", "completed")])

    def test_a_second_start_ends_the_first_run(self):
        self.start("10:00:00")
        self.start("12:00:00")
        self.end("13:00:00")
        self.assertEqual(self.runs(), [
            ("29T10:00:00", "29T12:00:00", "interrupted"),
            ("29T12:00:00", "29T13:00:00", "completed")])

    def test_a_second_start_after_the_four_days_changes_nothing(self):
        self.start("10:00:00")
        before = self.runs("2027-01-03T00:00:00")
        self.assertEqual(before, [("29T10:00:00", "02T10:00:00", "interrupted")])
        self.start("2027-01-03T10:00:00")
        self.assertEqual(self.runs("2027-01-03T12:00:00"),
                         before + [("03T10:00:00", None, None)])

    def test_an_end_after_the_run_was_given_up_gives_no_second_end(self):
        self.start("10:00:00")
        self.end("2027-01-03T10:00:00")
        self.assertEqual(self.runs("2027-01-04T00:00:00"),
                         [("29T10:00:00", "02T10:00:00", "interrupted")])
        self.assertEqual(self.loops("2027-01-03"), {"started": 0, "ended": {}})

    def test_two_plans_at_once(self):
        self.start("10:00:00")
        self.start("10:01:00", B)
        self.step("10:10:00", B)
        self.end("10:20:00", "hit_max_iterations", B)
        self.end("10:30:00")
        self.assertEqual(self.runs(), [
            ("29T10:00:00", "29T10:30:00", "completed"),
            ("29T10:01:00", "29T10:20:00", "hit_max_iterations")])

    def test_a_run_over_midnight_counts_once_on_each_side(self):
        self.start("23:50:00")
        self.end(NEXT + "T00:10:00")
        self.assertEqual(self.loops(), {"started": 1, "ended": {}})
        self.assertEqual(self.loops(NEXT), {"started": 0, "ended": {"completed": 1}})

    def test_the_first_and_the_last_second_of_a_day(self):
        self.start("00:00:00")
        self.end("23:59:59")
        self.start(NEXT + "T00:00:00", B)
        self.assertEqual(self.loops(), {"started": 1, "ended": {"completed": 1}})
        self.assertEqual(self.loops(NEXT), {"started": 1, "ended": {}})

    def test_what_comes_later_is_not_looked_at(self):
        self.start("10:00:00")
        self.end("12:00:00")
        self.end("12:30:00", "pre_hook_abort", B)
        self.start("13:00:00")
        self.assertEqual(self.runs("11:00:00"), [("29T10:00:00", None, None)])

    def test_nothing_from_before_the_switching_on(self):
        self.since = moment("10:00:00")
        self.start("09:59:59")
        self.end("09:59:59", "pre_hook_abort")
        self.end("10:10:00")
        self.assertEqual(self.runs(), [])
        self.start("10:00:00", B)
        self.end("10:00:00", "premise_falsified")
        self.assertEqual(len(self.runs()), 2)

    def test_an_end_without_a_start_is_no_run(self):
        """The counter drops a line if its folder is busy."""
        self.end("10:10:00")
        self.assertEqual(self.runs(), [])

    def test_an_end_in_the_second_of_the_start(self):
        self.start("10:00:00")
        self.end("10:00:00", "unknown")
        self.assertEqual(self.runs(), [("29T10:00:00", "29T10:00:00", "stopped")])

    def test_the_lines_need_not_be_in_order(self):
        self.start("12:00:00")
        self.start("10:00:00")
        self.end("13:00:00", "hit_max_iterations")
        self.end("11:00:00")
        self.end("10:30:00", "sync_failed")
        self.assertEqual([run[2] for run in self.runs()],
                         ["sync_failed", "hit_max_iterations"])

    def test_steps_outside_of_a_run_are_no_sign_of_its_life(self):
        """They are of loops whose start was not counted."""
        self.step("2026-12-28T12:00:00")
        self.start("10:00:00")
        self.assertEqual(self.runs("2027-01-02T10:00:00"), [("29T10:00:00", None, None)])
        self.end("10:30:00")
        self.step("2026-12-31T12:00:00")
        self.assertEqual(self.runs("2027-01-05T00:00:00"),
                         [("29T10:00:00", "29T10:30:00", "completed")])

    def test_an_end_exactly_four_days_later_is_the_end(self):
        self.start("10:00:00")
        self.end("2027-01-02T10:00:00")
        self.assertEqual(self.runs("2027-01-03T00:00:00"),
                         [("29T10:00:00", "02T10:00:00", "completed")])


class BelongsTest(LoopsTestCase):

    def test_a_start_of_another_memory_is_left_out(self):
        other = os.path.join(self.base, "other")
        self.write(self.plan_path(A, other), "# Plan\n")
        self.start("10:00:00", kdir=other)
        self.end("10:30:00")
        self.assertEqual(self.runs(), [])

    def test_a_plan_whose_folder_is_gone(self):
        self.start("10:00:00", "290101-gone")
        self.assertEqual(self.runs(), [], "nothing here names it")
        self.end("10:30:00", plan="290101-gone")
        self.assertEqual(self.runs(), [("29T10:00:00", "29T10:30:00", "completed")])

    def test_a_plan_that_only_later_lines_name(self):
        """Its folder was there when the day was over, so the day had this loop."""
        self.start("23:50:00", "290101-gone")
        self.step(NEXT + "T00:10:00", "290101-gone")
        self.assertEqual(self.loops(), {"started": 1, "ended": {}})

    def test_a_folder_without_a_plan_still_names_its_loop(self):
        self.start("10:00:00")
        os.remove(self.plan_path(A))
        self.assertEqual(self.runs(), [("29T10:00:00", None, None)])

    def test_a_plan_of_the_auto_folder(self):
        """The loop writes only the last part of its name into the log."""
        self.start("10:00:00", "auto/290101-c")
        self.write(self.plan_path("auto/290101-c"), "# Plan\n")
        self.assertEqual(self.runs(), [("29T10:00:00", None, None)])
        self.end("10:30:00", plan="290101-c")
        ended = [("29T10:00:00", "29T10:30:00", "completed")]
        self.assertEqual(self.runs(), ended)
        os.remove(self.plan_path("auto/290101-c"))
        os.rmdir(os.path.dirname(self.plan_path("auto/290101-c")))
        self.assertEqual(self.runs(), ended, "its folder is gone")

    @unittest.skipUnless(os.name == "nt", "only Windows takes both spellings for one")
    def test_a_name_typed_in_other_letters(self):
        self.start("10:00:00", A.upper())
        self.end("10:30:00", plan=A.upper())
        self.assertEqual(self.runs(), [("29T10:00:00", "29T10:30:00", "completed")])


class ReviewTest(LoopsTestCase):
    """One loop of plan A whose part "after" ended at 10:20 and which ended at 10:40."""

    def setUp(self):
        super().setUp()
        self.start("10:00:00")
        self.step("10:20:00", part="post")
        self.end("10:40:00", "adversarial_review_blocked")

    def review(self, when, *findings, number=1, plan=A, text=None, **other):
        """The file of a round, last written at `when` and a fraction of a second.
        `findings` are (verdict, dimension, severity)."""
        path = os.path.join(os.path.dirname(self.plan_path(plan)), ".loop",
                            "adversarial-review-round-%d.json" % number)
        self.write(path, json.dumps(dict({
            "audit_incomplete": False, "findings": [
                {"verdict": verdict, "dimension": dimension, "severity": severity,
                 "summary": "a secret"} for verdict, dimension, severity in findings],
            "critic": {"additional_findings": [
                {"verdict": "confirmed", "dimension": "correctness", "severity": "low"}]},
        }, **other)) if text is None else text)
        written = moment(when).timestamp() + 0.75
        os.utime(path, (written, written))
        return path

    def reviews(self, day=DAY, until=NEXT + "T00:00:00"):
        """(rounds, those that could not finish, the findings)"""
        found = usageloops.reviews(self.kdir, self.found(until), day)
        return (found["reviewRounds"], found["reviewsIncomplete"],
                found["reviewFindings"])

    def test_no_review(self):
        self.assertEqual(self.reviews(), (0, 0, {}))

    def test_only_confirmed_findings_count(self):
        self.review("10:30:00", ("confirmed", "correctness", "low"),
                    ("confirmed", "correctness", "low"),
                    ("confirmed", "correctness", "high"),
                    ("confirmed", "test-quality", "info"),
                    ("uncertain", "correctness", "medium"),
                    ("refuted", "security-governance", "high"),
                    (None, "correctness", "low"), (["confirmed"], "correctness", "low"))
        self.assertEqual(self.reviews(), (1, 0, {
            "correctness": {"low": 2, "high": 1}, "test-quality": {"info": 1}}))

    def test_a_word_nobody_knows(self):
        self.review("10:30:00", ("confirmed", "C:\\secret", "low"),
                    ("confirmed", ["correctness"], "low"),
                    ("confirmed", "correctness", "terrible"),
                    ("confirmed", None, None))
        self.assertEqual(self.reviews(), (1, 0, {
            "other": {"low": 2, "other": 1}, "correctness": {"other": 1}}))

    def test_two_rounds_and_one_that_could_not_finish(self):
        self.review("10:25:00", ("confirmed", "correctness", "low"))
        self.review("10:35:00", ("confirmed", "correctness", "low"), number=2,
                    audit_incomplete=True)
        self.assertEqual(self.reviews(), (2, 1, {"correctness": {"low": 2}}))

    def test_the_seconds_at_both_ends(self):
        """`terminal` has whole seconds, the time of a file has fractions."""
        for when, rounds in (("10:19:59", 0), ("10:20:00", 1), ("10:40:00", 1),
                             ("10:40:01", 0)):
            with self.subTest(when):
                self.review(when)
                self.assertEqual(self.reviews()[0], rounds)

    def test_a_file_of_an_older_run(self):
        self.start("12:00:00")
        self.step("12:20:00", part="post")
        self.end("12:40:00")
        self.review("10:30:00", ("confirmed", "correctness", "low"), number=2)
        self.review("12:30:00")
        self.assertEqual(self.reviews(), (2, 0, {"correctness": {"low": 1}}),
                         "one round for each of the two runs")

    def test_a_damaged_file_is_a_round_that_could_not_finish(self):
        for text in ("", "{broken", "[]", "5", "{}", '{"findings": 5}',
                     '{"audit_incomplete": false}', '{"findings": []}'):
            with self.subTest(text):
                self.review("10:30:00", text=text)
                self.assertEqual(self.reviews(), (1, 1, {}))

    def test_a_damaged_finding_does_not_hide_the_others(self):
        path = self.review("10:30:00", text=json.dumps({
            "audit_incomplete": False, "findings": [5, None, [], {}, {
                "verdict": "confirmed", "dimension": "correctness",
                "severity": "low"}]}))
        self.assertEqual(self.reviews(), (1, 0, {"correctness": {"low": 1}}))
        with open(path, "rb") as f:
            raw = f.read()
        with open(path, "wb") as f:  # written with the letters of an old Windows
            f.write(raw.replace(b'"verdict"', b'"file": "\xe4", "verdict"'))
        os.utime(path, (moment("10:30:00").timestamp(),) * 2)
        self.assertEqual(self.reviews(), (1, 0, {"correctness": {"low": 1}}))

    def test_a_memory_in_a_folder_with_brackets(self):
        self.kdir = os.path.join(self.base, "kb [1]")
        self.log = os.path.join(self.kdir, "logs", "metrics.jsonl")
        self.write(self.plan_path(A), "# Plan\n")
        self.starts = []
        self.start("10:00:00")
        self.step("10:20:00", part="post")
        self.end("10:40:00")
        self.review("10:30:00")
        self.assertEqual(self.reviews()[0], 1)

    def test_other_files_beside_it(self):
        self.review("10:30:00")
        folder = os.path.join(os.path.dirname(self.plan_path(A)), ".loop")
        for name in ("adversarial-review-round-1.err", "adversarial-review.json",
                     "adversarial-remediate-round-1.json"):
            path = self.write(os.path.join(folder, name), "{}")
            os.utime(path, (moment("10:30:00").timestamp(),) * 2)
        self.assertEqual(self.reviews()[0], 1)

    def test_a_plan_of_the_auto_folder(self):
        self.write(self.plan_path("auto/290101-c"), "# Plan\n")
        self.start("13:00:00", "auto/290101-c")
        self.step("13:20:00", "290101-c", part="post")
        self.end("13:40:00", plan="290101-c")
        self.review("13:30:00", plan="auto/290101-c")
        self.assertEqual(self.reviews()[0], 1)

    def test_a_loop_that_left_out_the_part_after(self):
        self.start("13:00:00", B)
        self.step("13:20:00", B)
        self.end("13:40:00", plan=B)
        for when, rounds in (("13:19:59", 0), ("13:30:00", 1), ("13:40:01", 0)):
            self.review(when, plan=B)
            self.assertEqual(self.reviews()[0], rounds, when)

    def test_a_loop_without_any_step_has_no_review(self):
        self.start("13:00:00", B)
        self.end("13:40:00", plan=B)
        self.review("13:30:00", plan=B)
        self.assertEqual(self.reviews()[0], 0)

    def test_the_day_on_which_the_loop_ended(self):
        self.start("23:00:00", B)
        self.step("23:20:00", B, part="post")
        self.review("23:30:00", plan=B)
        self.assertEqual(self.reviews()[0], 0, "the loop still runs")
        self.end(NEXT + "T00:10:00", plan=B)
        late = "2026-12-31T00:00:00"
        self.assertEqual(self.reviews(until=late)[0], 0)
        self.assertEqual(self.reviews(NEXT, late)[0], 1)


class RepairTest(LoopsTestCase):

    def repairs(self, day=DAY, until=NEXT + "T00:00:00"):
        return usageloops.reviews(self.kdir, self.found(until), day)["selfRepairs"]

    def test_every_step_that_only_promotes_is_a_repair(self):
        """The loop sets its own number back when a task is open again, so the number
        in `terminal` can be 0 after a repair."""
        self.start("10:00:00")
        self.step("10:10:00", done=9, delta=1)
        self.step("10:11:00", done=9, heals=1)
        self.step("10:12:00", done=9, total=10, heals=2)
        self.step("10:20:00", done=10, total=10, delta=1)
        self.assertEqual(self.repairs(), 0, "the loop still runs")
        self.end("10:30:00")
        self.assertEqual(self.repairs(), 2)

    def test_a_repair_whose_line_is_missing(self):
        self.start("10:00:00")
        self.step("10:10:00", done=9, delta=1)
        self.chat("10:10:10", "10:12:00", promotes=True)
        self.chat("10:13:00", "10:14:00")
        self.end("10:15:00", "unknown")
        self.assertEqual(self.repairs(), 1)

    def test_the_day_on_which_the_loop_ended(self):
        self.start("23:00:00")
        self.step("23:10:00", heals=1)
        self.end(NEXT + "T00:10:00")
        late = "2026-12-31T00:00:00"
        self.assertEqual(self.repairs(until=late), 0)
        self.assertEqual(self.repairs(NEXT, late), 1)


class LogTest(LoopsTestCase):

    def test_no_log_and_no_folder_of_plans(self):
        self.start("10:00:00")
        self.assertFalse(os.path.exists(self.log))
        self.assertEqual(self.runs(), [("29T10:00:00", None, None)])
        self.kdir = os.path.join(self.base, "nowhere")
        self.assertEqual(self.runs(), [])

    def test_unknown_and_damaged_lines_are_skipped(self):
        self.start("10:00:00")
        good = {"event": "terminal", "ts": stamp("10:20:00"), "feature": A,
                "outcome": "completed"}
        for text in ("{broken", "[]", "5", "", "\u00e4", "{}",
                     json.dumps(dict(good, event="task_transition")),
                     json.dumps(dict(good, event="graph_health")),
                     json.dumps(dict(good, event="done_stamp_failed")),
                     json.dumps(dict(good, event=["terminal"])),
                     json.dumps(dict(good, ts=None)), json.dumps(dict(good, ts=5)),
                     json.dumps(dict(good, ts="yesterday")),
                     json.dumps(dict(good, ts="2026-12-29T10:20:00")),
                     json.dumps(dict(good, feature=None)),
                     json.dumps(dict(good, feature=[A])),
                     json.dumps(dict(good, feature="../" + A)),
                     json.dumps(dict(good, feature="a\0b")),
                     json.dumps({k: v for k, v in good.items() if k != "feature"})):
            self.raw(text)
        self.assertEqual(self.runs(), [("29T10:00:00", None, None)])
        self.end("10:30:00")
        self.assertEqual(self.runs(), [("29T10:00:00", "29T10:30:00", "completed")])

    def test_only_lines_of_a_step_are_a_sign_of_life(self):
        self.start("10:00:00")
        late = "2027-01-02T09:00:00"
        for line in ({"event": "task_transition", "stage": "loop-main"},
                     {"event": "done_stamp_failed", "phase": "main"},
                     {"phase": "dream"}, {"phase": ["main"]}, {"stage": "loop-main"}):
            self.step(late, **dict({"phase": None}, **line))
        self.step(late, B)
        self.assertEqual(self.runs("2027-01-03T00:00:00"),
                         [("29T10:00:00", "02T10:00:00", "interrupted")])
        for part in ("pre", "main", "post"):
            with self.subTest(part):
                self.empty_log()
                self.step(late, part=part)
                self.assertEqual(self.runs("2027-01-03T00:00:00"),
                                 [("29T10:00:00", None, None)])

    def test_a_line_with_a_damaged_number_is_skipped(self):
        self.start("10:00:00")
        for name in ("phase_wall_s", "tasks_total", "tasks_remaining",
                     "tasks_done_delta", "self_heal_count"):
            for value in (None, "60", -1, 1.5, True, [1], 10 ** 30):
                self.step("10:10:00", **{name: value})
        self.assertEqual(self.found()[0].steps, [])
        self.step("10:20:00", seconds=0)
        self.assertEqual(len(self.found()[0].steps), 1)


if __name__ == "__main__":
    unittest.main()
