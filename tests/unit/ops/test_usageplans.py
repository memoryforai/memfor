"""Owning unit file for `agentware_lib.ops.metrics.usageplans` (R-MOD-06).

What became of the plans of a made-up memory, how many tasks they had and how many were
added on the way.
"""

import datetime
import os
import unittest

from tests.unit.ops._loops_support import A, B, DAY, KEY, NEXT, LoopsTestCase, moment

import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402
import agentware_lib.ops.metrics.usageplans as usageplans  # noqa: E402

#: 13 and 14 days after DAY.
DAY_13, DAY_14, DAY_15 = "2027-01-11", "2027-01-12", "2027-01-13"


class PlansTestCase(LoopsTestCase):

    def setUp(self):
        super().setUp()
        self.made = []

    def new(self, when, plan=A, kdir=None):
        """The line `plan-new` as the summary of a day hands it over."""
        self.made.append({
            "e": "plan-new", "t": moment(when),
            "plan": usagecount._fingerprint(self.plan_path(plan, kdir), KEY)})

    def plan(self, *status_log, plan=A, status="draft", tasks="⬜🟡"):
        """The file of a plan: its header, its tasks and its status log."""
        self.write(self.plan_path(plan), "\n".join(
            ["# Plan", "", "> Status: " + status, "", "## Tasks", ""]
            + ["- %s **%d** Do it." % (mark, number + 1)
               for number, mark in enumerate(tasks)]
            + ["", "## Status log", ""] + list(status_log)) + "\n")

    def plans(self, day=DAY, until=None):
        """The numbers of `day`. `until` is another moment than its midnight."""
        until = moment(until or day + "T00:00:00") + (
            datetime.timedelta() if until else datetime.timedelta(days=1))
        found = usageloops.runs(self.kdir, self.starts, self.since, until, KEY)
        return usageplans.plans(self.kdir, self.made, found, self.since, until, KEY, day)

    def decided(self):
        """{day: what was decided on it} for the 60 days from DAY on, each worked out
        when that day was over."""
        days = [(moment(DAY + "T00:00:00") + datetime.timedelta(days=n)).date().isoformat()
                for n in range(60)]
        ended = {day: self.plans(day)["ended"] for day in days}
        return {day: words for day, words in ended.items() if words}


class TasksTest(PlansTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usageplans.__doc__)

    def test_a_plan_with_two_runs_counts_its_tasks_once(self):
        self.start("10:00:00")
        self.step("10:05:00", part="pre", total=6)
        self.step("10:10:00", total=7)
        self.start("12:00:00")
        self.step("12:10:00", total=7)
        self.start(NEXT + "T12:00:00")
        self.step(NEXT + "T12:10:00", total=7)
        self.assertEqual(self.plans()["tasks"], 6)
        self.assertEqual(self.plans(NEXT)["tasks"], 0)

    def test_the_tasks_of_two_plans(self):
        self.start("10:00:00")
        self.start("10:00:00", B)
        self.step("10:10:00", total=6)
        self.step("10:10:00", B, total=3)
        self.assertEqual(self.plans()["tasks"], 9)

    def test_the_tasks_of_a_loop_that_was_not_counted(self):
        self.step("10:10:00", total=6)
        self.assertEqual(self.plans()["tasks"], 0)
        self.start("12:00:00")
        self.step("12:10:00", total=6)
        self.assertEqual(self.plans()["tasks"], 0, "it began before, uncounted")

    def test_the_first_step_after_midnight(self):
        self.start("23:50:00")
        self.step(NEXT + "T00:00:00", total=6)
        self.assertEqual(self.plans()["tasks"], 0)
        self.assertEqual(self.plans(NEXT)["tasks"], 6)

    def test_tasks_added_and_taken_away(self):
        self.start("10:00:00")
        for minute, total in enumerate((6, 8, 7, 7, 8)):
            self.step("10:1%d:00" % minute, total=total)
        self.assertEqual(self.plans()["tasksAddedMidway"], 3)

    def test_a_task_added_between_two_runs_is_not_added_on_the_way(self):
        self.start("10:00:00")
        self.step("10:10:00", total=6)
        self.start("12:00:00")
        self.step("12:10:00", total=8)
        self.assertEqual(self.plans()["tasksAddedMidway"], 0)

    def test_a_task_counts_as_added_on_the_day_of_the_step_that_shows_it(self):
        self.start("23:00:00")
        self.step("23:40:00", total=5)
        self.step("23:50:00", total=6)
        self.step(NEXT + "T00:10:00", total=8)
        self.step(NEXT + "T00:20:00", total=9)
        self.assertEqual(self.plans()["tasksAddedMidway"], 1)
        self.assertEqual(self.plans(NEXT)["tasksAddedMidway"], 3)


class LoopedTest(PlansTestCase):
    """What became of a plan that a loop worked on."""

    def test_finished(self):
        self.start("10:00:00")
        self.step("10:10:00")
        self.end(NEXT + "T10:00:00")
        self.assertEqual(self.decided(), {NEXT: {"finished": 1}})

    def test_finished_only_once(self):
        self.start("10:00:00")
        self.end("10:30:00")
        self.start(NEXT + "T10:00:00")
        self.end(NEXT + "T10:30:00")
        self.end("2026-12-31T10:00:00", "pre_hook_abort")
        self.assertEqual(self.decided(), {DAY: {"finished": 1}})

    def test_stopped_after_14_days_and_not_after_13(self):
        self.start("09:00:00")
        self.end("10:00:00", "hit_max_iterations")
        self.assertEqual(self.plans(DAY_13)["ended"], {})
        self.assertEqual(self.plans(DAY_14, DAY_14 + "T10:00:00")["ended"], {})
        self.assertEqual(self.plans(DAY_14, DAY_14 + "T10:00:01")["ended"],
                         {"stopped": 1})
        self.assertEqual(self.decided(), {DAY_14: {"stopped": 1}})

    def test_a_new_start_when_the_14_days_are_over(self):
        self.start("09:00:00")
        self.end("10:00:00", "hit_max_iterations")
        self.start(DAY_14 + "T10:00:00")
        self.end(DAY_14 + "T12:00:00", "hit_max_iterations")
        self.assertEqual(self.decided(), {DAY_14: {"stopped": 1}})

    def test_finished_in_the_second_of_the_start(self):
        self.start("10:00:00")
        self.end("10:00:00")
        self.assertEqual(self.decided(), {DAY: {"finished": 1}})

    def test_an_end_later_on_the_day_is_not_looked_at(self):
        self.start("10:00:00")
        self.end("10:30:00")
        self.assertEqual(self.plans(DAY, "10:30:00")["ended"], {})

    def test_a_new_start_within_the_14_days(self):
        self.start("09:00:00")
        self.end("10:00:00", "hit_max_iterations")
        self.start(DAY_14 + "T09:59:59")
        self.end(DAY_14 + "T12:00:00", "hit_max_iterations")
        self.assertEqual(self.decided(), {"2027-01-26": {"stopped": 1}})

    def test_a_loop_refused_before_it_begins_is_a_new_start_too(self):
        self.start("09:00:00")
        self.end("10:00:00", "hit_max_iterations")
        self.end(DAY_13 + "T10:00:00", "pre_hook_abort")
        self.assertEqual(self.decided(), {"2027-01-25": {"stopped": 1}})

    def test_a_plan_that_completes_after_it_was_stopped(self):
        self.start("09:00:00")
        self.end("10:00:00", "hit_max_iterations")
        self.start(DAY_15 + "T10:00:00")
        self.end(DAY_15 + "T11:00:00")
        self.assertEqual(self.decided(), {DAY_14: {"stopped": 1}})

    def test_stopped_only_once(self):
        self.start("09:00:00")
        self.end("10:00:00", "hit_max_iterations")
        self.start(DAY_15 + "T10:00:00")
        self.end(DAY_15 + "T11:00:00", "hit_max_iterations")
        self.assertEqual(self.decided(), {DAY_14: {"stopped": 1}})

    def test_an_interrupted_loop_and_an_end_that_comes_late(self):
        """The run was given up after four days, but the plan is finished."""
        self.start("10:00:00")
        self.assertEqual(self.decided(), {"2027-01-16": {"stopped": 1}})
        self.end("2027-01-03T10:00:00")
        self.assertEqual(self.decided(), {"2027-01-03": {"finished": 1}})

    def test_the_14_days_begin_when_a_loop_that_was_given_up_stops_after_all(self):
        self.start("10:00:00")
        self.end("2027-01-03T10:00:00", "hit_max_iterations")
        self.assertEqual(self.decided(), {"2027-01-17": {"stopped": 1}})

    def test_a_plan_finished_before_the_switching_on(self):
        self.end("2026-11-01T10:00:00")
        self.end("10:00:00", "pre_hook_abort")
        self.assertEqual(self.decided(), {})

    def test_an_end_of_a_loop_that_was_not_counted(self):
        self.end("10:00:00")
        self.start("12:00:00")
        self.end("12:30:00")
        self.assertEqual(self.decided(), {}, "it was finished before the first start")

    def test_the_lines_of_the_counter_are_deleted_after_35_days(self):
        """The log still shows that the plan was given up in between, so the day on
        which it completes stays the same."""
        self.start("2026-12-05T09:00:00")
        self.end("2026-12-05T10:00:00", "hit_max_iterations")
        self.start("10:00:00")
        self.end("10:30:00")
        self.assertEqual(self.plans()["ended"], {})
        del self.starts[0]
        self.assertEqual(self.plans()["ended"], {})

    def test_a_pause_before_the_switching_on_decides_nothing(self):
        self.end("2026-11-01T10:00:00", "hit_max_iterations")
        self.start("10:00:00")
        self.end("10:30:00")
        self.assertEqual(self.decided(), {DAY: {"finished": 1}})

    def test_a_loop_that_still_runs(self):
        self.start("10:00:00")
        self.assertEqual(self.plans()["ended"], {})

    def test_two_plans(self):
        for plan in (A, B):
            self.start("10:00:00", plan)
            self.end("10:30:00", plan=plan)
        self.assertEqual(self.plans()["ended"], {"finished": 2})


class NoLoopTest(PlansTestCase):
    """What became of a new plan that no loop worked on for 14 days."""

    def setUp(self):
        super().setUp()
        self.new("10:00:00")

    def test_never_started_after_14_days_and_not_after_13(self):
        self.plan()
        self.assertEqual(self.plans(DAY_13)["ended"], {})
        self.assertEqual(self.plans(DAY_14, DAY_14 + "T10:00:00")["ended"], {})
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})

    def test_dropped(self):
        for status in ("cancelled", "superseded"):
            with self.subTest(status):
                self.plan("- 2027-01-05T10:00:00Z draft -> %s by operator reason: x"
                          % status, status=status, tasks="✅⬜")
                self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})

    def test_without_a_loop(self):
        self.plan(tasks="✅⬜")
        self.assertEqual(self.decided(), {DAY_14: {"withoutLoop": 1}})
        self.plan("- 2027-01-05T10:00:00Z running -> done by operator reason: -",
                  status="done")
        self.assertEqual(self.decided(), {DAY_14: {"withoutLoop": 1}})

    def test_a_done_word_that_is_no_task(self):
        self.plan("✅ all good", "- ✅ checked", tasks="⬜")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})

    def test_the_status_without_a_log_is_the_one_in_the_header(self):
        self.plan(status="cancelled")
        self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})
        self.write(self.plan_path(A), "# Plan\n\n> Status: done\n")
        self.assertEqual(self.decided(), {DAY_14: {"withoutLoop": 1}})

    def test_the_last_line_before_the_14_days_counts(self):
        self.plan("- 2027-01-05T10:00:00Z draft -> ready by operator reason: -",
                  "- 2027-01-05T10:00:00Z ready -> cancelled by operator reason: x",
                  "- 2027-01-06T10:00:00Z cancelled -> draft by operator reason: y")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})
        self.plan("- 2027-01-05T10:00:00Z draft -> ready by operator reason: -",
                  "- 2027-01-05T10:00:00Z ready -> cancelled by operator reason: x")
        self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})

    def test_two_changes_in_one_second_count_in_their_order(self):
        self.plan("- 2027-01-05T10:00:00Z ready -> draft by operator reason: x",
                  "- 2027-01-05T10:00:00Z draft -> cancelled by operator reason: x")
        self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})

    def test_the_log_after_a_merge_is_not_in_order(self):
        self.plan("- 2027-01-06T10:00:00Z ready -> cancelled by operator reason: x",
                  "- 2027-01-05T10:00:00Z draft -> ready by operator reason: -")
        self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})

    def test_a_new_status_after_the_14_days_changes_nothing(self):
        """The header already says the new one; the line in the log says the old one."""
        late = "- %sT10:00:00Z draft -> cancelled by operator reason: x" % DAY_14
        self.plan(late, status="cancelled")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})
        self.plan(late.replace("draft -> cancelled", "cancelled -> draft"))
        self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})

    def test_two_new_statuses_after_the_14_days(self):
        self.plan("- %sT11:00:00Z cancelled -> draft by operator reason: x" % DAY_14,
                  "- %sT12:00:00Z draft -> ready by operator reason: x" % DAY_14)
        self.assertEqual(self.decided(), {DAY_14: {"dropped": 1}})

    def test_damaged_lines_in_the_status_log(self):
        self.plan("- 2026-12-30: answered with yes", "- yesterday draft -> done by me",
                  "- 2026-12-30T10:00:00 draft -> done by me", "", "text", "- ")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})

    def test_a_status_line_outside_of_the_status_log(self):
        self.write(self.plan_path(A), "# Plan\n\n> Status: draft\n\n"
                   "- 2026-12-30T10:00:00Z draft -> done by loop reason: an example\n")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})

    def test_a_new_run_after_the_14_days_changes_nothing(self):
        self.plan(tasks="✅✅")
        self.start(DAY_14 + "T10:00:00")
        self.step(DAY_14 + "T10:10:00", done=1, total=2, delta=1)
        self.step(DAY_14 + "T10:20:00", done=2, total=2, delta=1)
        self.end(DAY_14 + "T10:30:00")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}},
                         "it was the loop that finished the tasks")

    def test_a_task_done_by_hand_before_a_late_loop(self):
        self.plan(tasks="✅✅")
        self.start(DAY_15 + "T10:00:00")
        self.step(DAY_15 + "T10:10:00", done=2, total=2, delta=1)
        self.assertEqual(self.decided(), {DAY_14: {"withoutLoop": 1}})

    def test_a_loop_within_the_14_days_decides(self):
        self.plan(tasks="✅✅")
        self.start(DAY_14 + "T09:59:59")
        self.end(DAY_14 + "T12:00:00", "hit_max_iterations")
        self.assertEqual(self.decided(), {"2027-01-26": {"stopped": 1}})

    def test_a_loop_whose_start_was_not_counted(self):
        """The log shows that there was one, so the plan was started."""
        self.plan(tasks="✅✅")
        self.step(NEXT + "T10:00:00", done=2, total=2, delta=1)
        self.assertEqual(self.decided(), {})

    def test_a_loop_of_an_older_plan_with_the_same_name(self):
        self.plan()
        self.step("2026-12-05T10:00:00", done=2, total=2, delta=1)
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})

    def test_a_plan_made_before_the_switching_on(self):
        self.plan()
        self.since = moment("10:00:01")
        self.assertEqual(self.decided(), {})

    def test_a_plan_whose_folder_is_gone_is_not_finished_in_addition(self):
        """It was counted as never started while its folder was there."""
        os.remove(self.plan_path(A))
        os.rmdir(os.path.dirname(self.plan_path(A)))
        self.start(DAY_15 + "T10:00:00")
        self.end(DAY_15 + "T11:00:00")
        self.assertEqual(self.decided(), {})

    def test_a_plan_made_twice_counts_from_the_first_time(self):
        self.plan()
        self.new(NEXT + "T10:00:00")
        self.assertEqual(self.decided(), {DAY_14: {"neverStarted": 1}})

    def test_a_plan_that_is_not_here(self):
        """Deleted, or of another memory."""
        os.remove(self.plan_path(A))
        self.assertEqual(self.decided(), {})
        self.made = []
        other = os.path.join(self.base, "other")
        self.write(self.plan_path(A, other), "# Plan\n")
        self.new("10:00:00", kdir=other)
        self.plan()
        self.assertEqual(self.decided(), {})

    def test_a_plan_that_was_not_counted_as_new(self):
        self.made = []
        self.plan()
        self.assertEqual(self.decided(), {})

    def test_a_plan_made_later_is_not_looked_at(self):
        self.plan()
        self.assertEqual(self.plans(DAY, "09:00:00")["ended"], {})

    def test_the_finished_day_stays_the_same(self):
        """Made when it was over, and with everything that came in the ten days after."""
        self.plan(status="draft")
        self.start("08:00:00", B)
        self.end("09:00:00", "hit_max_iterations", B)
        before = self.decided()
        self.assertEqual(before, {DAY_14: {"neverStarted": 1, "stopped": 1}})
        self.plan("- 2027-01-20T09:00:00Z draft -> ready by loop reason: -",
                  "- 2027-01-20T09:00:00Z ready -> running by loop reason: -",
                  "- 2027-01-20T12:00:00Z running -> done by loop reason: -",
                  status="done", tasks="✅✅")
        for plan in (A, B):
            self.start("2027-01-20T09:00:00", plan)
            self.step("2027-01-20T10:00:00", plan, done=1, total=2, delta=1)
            self.end("2027-01-20T12:00:00", plan=plan)
        self.assertEqual(self.decided(), before)


if __name__ == "__main__":
    unittest.main()
