"""Unit file for the steps in `agentware_lib.ops.metrics.usageloops`.

What the steps of a loop finished, in how many tries, how long it took, and which chat
belongs to which step, worked out from a made-up `logs/metrics.jsonl` and made-up chats.
When a loop began and ended: test_usageloops.py.
"""

import datetime
import os
import unittest

from tests.unit.ops._loops_support import A, B, DAY, NEXT, LoopsTestCase, moment

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402


class WorkTestCase(LoopsTestCase):
    """One loop of plan A that began at 10:00."""

    def setUp(self):
        super().setUp()
        self.start("10:00:00")

    def work(self, until=NEXT + "T00:00:00", number=0):
        """(tasks finished together, the seconds of each of their tries), and how many
        steps were tries without a result, around the tasks and empty."""
        work = usageloops.work(self.found(until)[number])
        return ([(task.count, [step.seconds for step in task.tries])
                 for task in work.tasks],
                len(work.unfinished), len(work.around), len(work.empty))


class TriesTest(WorkTestCase):

    def test_first_try(self):
        self.step("10:01:00", part="pre")
        self.step("10:10:00", seconds=300, done=1, delta=1)
        self.step("10:20:00", seconds=200, done=2, delta=1)
        self.assertEqual(self.work(), ([(1, [300]), (1, [200])], 0, 1, 0))

    def test_second_try(self):
        self.step("10:10:00", seconds=300)
        self.step("10:20:00", seconds=200, done=1, delta=1)
        self.step("10:30:00", seconds=100, done=2, delta=1)
        self.assertEqual(self.work(), ([(1, [300, 200]), (1, [100])], 0, 0, 0))
        self.assertEqual(self.found()[0].steps[1].at, usageloops.work(
            self.found()[0]).tasks[0].at, "the day of the task is that of its last try")

    def test_two_tasks_in_one_step_have_the_tries_of_that_step(self):
        self.step("10:10:00", seconds=300)
        self.step("10:20:00", seconds=200, done=2, delta=2)
        self.assertEqual(self.work(), ([(2, [300, 200])], 0, 0, 0))

    def test_a_step_that_adds_a_task_and_finishes_one(self):
        """`tasks_done_delta` is 0 then: as many tasks are open as before."""
        self.step("10:10:00", seconds=300, done=1, total=5, delta=1)
        self.step("10:20:00", seconds=200, done=2, total=6, delta=0)
        self.assertEqual(self.work()[0], [(1, [300]), (1, [200])])

    def test_the_first_step_of_a_run_has_only_its_own_number(self):
        """Tasks finished before the run, or by hand since then, are not its work."""
        self.step("10:10:00", seconds=300, done=4, delta=1)
        self.assertEqual(self.work()[0], [(1, [300])])

    def test_a_task_finished_before_or_after_the_tasks_is_no_work_of_a_step(self):
        self.step("10:01:00", part="pre", done=2)
        self.step("10:10:00", seconds=300, done=3)
        self.step("10:20:00", part="post", done=4)
        self.assertEqual(self.work(), ([(1, [300])], 0, 2, 0))

    def test_a_task_opened_again(self):
        self.step("10:10:00", seconds=300, done=2, delta=2)
        self.step("10:20:00", seconds=200, done=1)
        self.step("10:30:00", seconds=100, done=2, delta=1)
        self.assertEqual(self.work(), ([(2, [300]), (1, [200, 100])], 0, 0, 0))

    def test_a_task_that_the_next_run_finishes_begins_at_one_again(self):
        self.step("10:10:00", seconds=300)
        self.end("10:11:00", "hit_max_iterations")
        self.start("11:00:00")
        self.step("11:10:00", seconds=200, done=1, delta=1)
        self.assertEqual(self.work(), ([], 1, 0, 0))
        self.assertEqual(self.work(number=1), ([(1, [200])], 0, 0, 0))

    def test_each_step_belongs_to_one_run(self):
        self.step("09:59:00", done=1, delta=1)
        self.step("10:10:00", done=2, delta=1)
        self.step("10:10:00", plan=B, done=1, delta=1)
        self.step("10:20:00", part="post")
        self.end("10:20:00")
        self.step("10:30:00", done=3, delta=1)
        self.assertEqual([len(run.steps) for run in self.found()], [2])
        self.start("10:40:00")
        self.step("10:50:00")
        self.step("10:55:00")
        self.assertEqual([len(run.steps) for run in self.found("10:55:00")], [2, 1])


    def test_a_step_in_the_second_of_the_next_start_counts_once(self):
        self.step("10:30:00", done=1, delta=1)
        self.start("10:30:00")
        self.assertEqual([len(run.steps) for run in self.found()], [0, 1])


class EmptyTest(WorkTestCase):
    """At the usage limit Claude Code copies no chat, and the model did nothing. That takes
    seconds. Codex copies none either, but it worked: each step is looked at alone."""

    def test_without_any_chat_the_seconds_decide(self):
        self.step("10:10:00", seconds=59)
        self.assertEqual(self.work(), ([], 0, 0, 1))
        self.step("10:20:00", seconds=60)
        self.assertEqual(self.work(), ([], 1, 0, 1))

    def test_a_chat_elsewhere_in_the_run_changes_nothing(self):
        self.step("10:01:00", part="pre", seconds=60)
        self.step("10:20:00", seconds=600)
        self.step("10:20:10", seconds=8)
        self.assertEqual(self.work(), ([], 1, 1, 1))
        self.chat("10:00:10", "10:00:50", part="pre")
        self.assertEqual(self.work(), ([], 1, 1, 1))

    def test_nor_does_the_chat_of_a_step_without_a_line(self):
        self.step("10:20:00", seconds=600)
        self.chat("10:20:08", "10:25:00")
        self.end("10:26:00", "blocked_on_ambiguity")
        self.assertEqual(self.work(), ([], 2, 0, 0))

    def test_claude_before_and_after_and_codex_for_the_tasks(self):
        self.step("10:05:00", part="pre", seconds=300)
        self.chat("10:00:05", "10:04:55", part="pre")
        for when, done in (("10:25:00", 0), ("10:45:00", 0), ("11:05:00", 1)):
            self.step(when, seconds=1200, done=done, delta=done)
        self.step("11:10:00", part="post", seconds=300, done=1)
        self.chat("11:05:05", "11:09:55", part="post")
        self.end("11:10:05")
        self.assertEqual(self.work(), ([(1, [1200] * 3)], 0, 2, 0))

    def test_codex_and_one_step_with_claude_that_saves_a_learning(self):
        self.step("10:20:00", seconds=1200)
        self.step("10:40:00", seconds=1185, done=1, delta=1)
        self.step("11:00:00", seconds=1200, done=1)
        self.step("11:19:00", seconds=1140, done=2, delta=1)
        self.step("11:22:00", seconds=180, done=2, heals=1)
        self.chat("11:19:05", "11:21:55", promotes=True)
        self.end("11:22:05")
        self.assertEqual(self.work(), ([(1, [1200, 1185]), (1, [1200, 1140])], 0, 1, 0))

    def test_with_a_chat_of_its_own_it_is_a_try(self):
        self.step("10:10:00", seconds=20)
        self.chat("10:09:45", "10:09:55")
        self.assertEqual(self.work(), ([], 1, 0, 0))

    def test_what_finished_a_task_is_never_empty(self):
        self.step("10:01:00", part="pre", seconds=60)
        self.chat("10:00:10", "10:00:50", part="pre")
        self.step("10:10:00", seconds=5, done=1, delta=1)
        self.assertEqual(self.work(), ([(1, [5])], 0, 1, 0))

    def test_an_empty_step_is_no_try_for_the_next_task(self):
        self.step("10:10:00", seconds=8)
        self.step("10:20:00", seconds=300, done=1, delta=1)
        self.assertEqual(self.work(), ([(1, [300])], 0, 0, 1))


class ChatsTest(WorkTestCase):

    def owners(self, until=NEXT + "T00:00:00", number=0):
        """The minute of the first line of each chat, for each step and for those
        without a line."""
        run = self.found(until)[number]
        return [[chat.times[0].strftime("%H:%M:%S") for chat in step.chats]
                for step in run.steps + run.lost], len(run.lost)

    def test_a_chat_between_two_short_steps(self):
        """Both are within the 20 seconds, but a chat begins before its line."""
        self.step("10:10:10", seconds=10)
        self.step("10:10:22", seconds=10)
        self.chat("10:10:13", "10:10:20")
        self.assertEqual(self.owners(), ([[], ["10:10:13"]], 0))
        self.chat("10:10:01", "10:10:09")
        self.assertEqual(self.owners(), ([["10:10:01"], ["10:10:13"]], 0))

    def test_the_step_with_the_most_time_in_common(self):
        """The same plan twice at once: the lines of both stand in one run."""
        self.step("10:20:00", seconds=1200)
        self.step("10:30:00", seconds=900)
        self.chat("10:15:05", "10:29:00")
        self.assertEqual(self.owners(), ([[], ["10:15:05"]], 0))

    def test_two_chats_in_one_step(self):
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.chat("10:00:05", "10:04:00")
        self.chat("10:04:05", "10:09:00")
        self.assertEqual(self.owners(), ([["10:00:05", "10:04:05"]], 0))

    def test_the_line_is_written_a_little_later_than_the_step_ended(self):
        self.step("10:10:00", seconds=60)
        self.chat("10:08:41", "10:08:41")
        self.assertEqual(self.owners(), ([["10:08:41"]], 0))
        self.chats = []
        self.chat("10:08:38", "10:08:40")
        self.assertEqual(self.owners(), ([["10:08:38"]], 0), "20 seconds")
        self.chats = []
        self.chat("10:08:38", "10:08:39")
        self.assertEqual(self.owners(), ([[]], 0), "21 seconds")

    def test_the_log_has_whole_seconds_and_a_chat_has_not(self):
        self.step("10:10:00", seconds=0)
        self.step("10:10:02", seconds=0)
        self.chat("10:10:00", "10:10:00")
        late = self.chats[0].times[0].replace(microsecond=700000)
        self.chats = [self.chats[0]._replace(times=[late, late])]
        self.assertEqual(self.owners(), ([["10:10:00"], []], 0))

    def test_only_a_step_of_the_same_part_and_plan(self):
        self.step("10:10:00", part="pre", seconds=600)
        self.step("10:10:00", plan=B, seconds=600)
        self.chat("10:02:00", "10:09:00")
        self.chat("10:02:00", "10:09:00", part=None)
        self.assertEqual(self.owners(), ([[]], 0))

    @unittest.skipUnless(os.name == "nt", "only Windows takes both spellings for one")
    def test_a_name_in_other_letters(self):
        self.step("10:10:00", seconds=600)
        self.chat("10:02:00", "10:09:00", plan=A.upper())
        self.assertEqual(self.owners(), ([["10:02:00"]], 0))

    def test_a_step_without_a_line_in_each_part(self):
        """The loop stopped before it wrote the line, 8 seconds after the last one."""
        for part, told in (("pre", ([], 0, 2, 0)), ("main", ([], 2, 0, 0)),
                           ("post", ([], 0, 2, 0))):
            with self.subTest(part):
                self.empty_log()
                self.chats = []
                self.step("10:10:00", part=part, seconds=600)
                self.chat("10:00:05", "10:09:55", part=part)
                self.chat("10:10:08", "10:15:00", part=part)
                self.end("10:15:05", "blocked_on_ambiguity")
                self.assertEqual(self.owners(),
                                 ([["10:00:05"], ["10:10:08"]], 1))
                self.assertEqual(self.work(), told)
                lost, = self.found()[0].lost
                self.assertEqual((lost.at, lost.seconds), (moment("10:15:05"), 0))

    def test_a_step_without_a_line_is_the_last_try_and_none_of_a_finished_task(self):
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.chat("10:00:05", "10:09:55")
        self.chat("10:10:08", "10:15:00")
        self.end("10:15:05", "blocked_on_ambiguity")
        self.assertEqual(self.work(), ([(1, [600])], 1, 0, 0))

    def test_a_step_without_a_line_in_the_second_of_the_end(self):
        """The end has whole seconds, a chat has not. A very short step can begin and
        stop the loop within one."""
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.chat("10:15:05")
        self.end("10:15:05", "blocked_on_ambiguity")
        self.later(0.7)
        self.assertEqual(self.owners(), ([[], ["10:15:05"]], 1))
        self.assertEqual(self.work(), ([(1, [600])], 1, 0, 0))
        self.later(0.3)
        self.assertEqual(self.owners(), ([[]], 0), "the next second")

    def test_while_the_loop_runs_its_line_can_still_come(self):
        """Else its tokens would count today, and tomorrow again with the line."""
        self.step("23:50:00", seconds=600)
        self.chat("23:40:05", "23:49:55")
        self.chat("23:50:08", "23:59:59")
        self.assertEqual(self.owners(), ([["23:40:05"]], 0))
        self.step(NEXT + "T00:00:02", seconds=600, done=1, delta=1)
        self.end(NEXT + "T00:01:00")
        self.assertEqual(self.owners(), ([["23:40:05"]], 0))
        self.assertEqual(self.owners("2026-12-31T00:00:00"),
                         ([["23:40:05"], ["23:50:08"]], 0))

    def test_a_chat_that_began_outside_of_the_run_is_none_of_its_steps(self):
        self.chat("09:59:59", "10:01:00")
        self.end("10:15:00")
        self.chat("10:15:01", "10:16:00")
        self.assertEqual(self.owners(), ([], 0))

    def test_a_chat_stays_in_the_run_in_which_it_began(self):
        """The loop was stopped and started again at once."""
        self.chat("10:01:00", "10:04:58")
        self.end("10:05:00", "unknown")
        self.start("10:05:02")
        self.step("10:06:00", seconds=50, done=1, delta=1)
        self.assertEqual(self.owners(), ([["10:01:00"]], 1))
        self.assertEqual(self.owners(number=1), ([[]], 0))

    def test_a_chat_that_somebody_goes_on_with_later_changes_no_finished_day(self):
        self.step("10:10:00", seconds=300)
        self.step("10:20:00", seconds=590, done=1, delta=1)
        self.chat("10:05:05", "10:09:55")
        self.chat("10:10:08", "10:19:50")
        self.end("10:21:00")
        before = self.owners(), self.work()
        self.chats = []
        self.chat("10:05:05", "10:09:55", "2026-12-31T09:00:00")
        self.chat("10:10:08", "10:19:50")
        self.assertEqual((self.owners(), self.work()), before)

    def test_the_lines_of_its_chats_keep_a_run_alive(self):
        self.chat("10:00:10", "2027-01-01T00:00:00", "2027-01-04T12:00:00")
        self.end("2027-01-07T20:00:00")
        late = "2027-01-08T00:00:00"
        self.assertEqual(self.runs(late), [("29T10:00:00", "07T20:00:00", "completed")])
        self.assertEqual(self.runs("2027-01-04T11:00:00"), [("29T10:00:00", None, None)])
        self.chats = [self.chats[0]._replace(plan=B)]
        self.assertEqual(self.runs(late), [("29T10:00:00", "02T10:00:00", "interrupted")])

    def test_a_chat_from_before_the_start_is_no_sign_of_life(self):
        self.chat("09:00:00", "20:00:00")
        self.assertEqual(self.runs("2027-01-03T00:00:00"),
                         [("29T10:00:00", "02T10:00:00", "interrupted")])

    def test_the_review_keeps_the_run_alive_whose_part_after_ended_last(self):
        late = "2027-01-06T00:00:00"
        self.step("10:30:00", part="post")
        self.chat("10:31:00", "2027-01-01T09:00:00", part=usagechats.REVIEW)
        self.end("2027-01-05T08:00:00")
        completed = [("29T10:00:00", "05T08:00:00", "completed")]
        self.assertEqual(self.runs(late), completed)
        self.step("10:30:30", plan=B, part="main")
        self.step("10:31:30", plan=B, part="post")
        self.assertEqual(self.runs(late), completed)
        self.step("10:30:40", plan=B, part="post")
        self.assertEqual(self.runs(late), [("29T10:00:00", "02T10:30:00", "interrupted")])
        self.end("10:30:50", plan=B)
        self.assertEqual(self.runs(late), completed, "B was over")

    def test_so_does_the_review_of_a_run_that_left_out_the_part_after(self):
        late = "2027-01-06T00:00:00"
        self.step("10:30:00")
        self.end("2027-01-05T08:00:00")
        self.assertEqual(self.runs(late), [("29T10:00:00", "02T10:30:00", "interrupted")])
        self.chat("10:31:00", "2027-01-01T09:00:00", part=usagechats.REVIEW)
        self.assertEqual(self.runs(late), [("29T10:00:00", "05T08:00:00", "completed")])

    def test_steps_and_chats_together_keep_it_alive(self):
        self.step("10:30:00")
        self.step("2027-01-05T15:00:00")
        self.end("2027-01-05T16:00:00")
        self.assertEqual(self.runs("2027-01-06T00:00:00"),
                         [("29T10:00:00", "02T10:30:00", "interrupted")])
        self.chat("10:00:10", "2027-01-01T20:00:00")
        self.assertEqual(self.runs("2027-01-06T00:00:00"),
                         [("29T10:00:00", "05T16:00:00", "completed")])


class RepairTest(WorkTestCase):
    """Steps after the last task that only promote what was learned."""

    def test_after_the_last_task(self):
        self.step("10:10:00", seconds=300, done=9, delta=1)
        self.step("10:20:00", seconds=200, done=9, heals=1)
        self.step("10:30:00", seconds=100, done=9, heals=2)
        self.assertEqual(self.work(), ([(1, [300])], 0, 2, 0))

    def test_it_is_not_empty_either(self):
        self.step("10:10:00", seconds=300, done=9, delta=1)
        self.chat("10:05:05", "10:09:55")
        self.step("10:20:00", seconds=5, done=9, heals=1)
        self.assertEqual(self.work(), ([(1, [300])], 0, 1, 0))

    def test_one_after_which_a_new_task_is_open(self):
        self.step("10:10:00", seconds=300, done=9, delta=1)
        self.step("10:20:00", seconds=200, done=9, total=10, heals=1)
        self.step("10:30:00", seconds=100, done=10, total=10, delta=1)
        self.assertEqual(self.work(), ([(1, [300]), (1, [100])], 0, 1, 0))

    def test_one_that_finished_a_task_is_a_try(self):
        self.step("10:10:00", seconds=300, done=9, delta=1)
        self.step("10:20:00", seconds=200, done=10, total=10, heals=1)
        self.assertEqual(self.work(), ([(1, [300]), (1, [200])], 0, 0, 0))

    def test_one_without_a_line(self):
        self.step("10:10:00", seconds=300, done=9, delta=1)
        self.chat("10:10:08", "10:12:00", promotes=True)
        self.end("10:13:00", "unknown")
        self.assertEqual(self.work(), ([(1, [300])], 0, 1, 0))


class TimesTest(WorkTestCase):

    def times(self, day=DAY):
        midnight = moment(day + "T00:00:00") + datetime.timedelta(days=1)
        return usageloops.times(self.found(midnight.strftime("%Y-%m-%dT%H:%M:%S")), day)

    def test_a_whole_loop(self):
        self.step("10:05:00", part="pre", seconds=240)
        self.step("10:20:00", seconds=600)
        self.step("10:40:00", seconds=900, done=2, delta=2)
        self.step("10:41:00", seconds=9, done=2)
        self.step("10:50:00", seconds=300, done=3, delta=1)
        self.step("10:55:00", seconds=120, done=3, heals=1)
        self.step("11:00:00", part="post", seconds=180, done=3)
        self.end("11:30:00")
        self.assertEqual(self.times(), {
            "minutes": {"count": 1, "total": 69, "longest": 69},
            "partMinutes": {"before": 4, "tasks": 32, "after": 3, "review": 30},
            "taskMinutes": {"count": 3, "total": 30, "longest": 12},
            "emptySteps": 1})

    def test_nothing_happened(self):
        self.assertEqual(self.times(), {
            "minutes": {}, "partMinutes": {}, "taskMinutes": {}, "emptySteps": 0})

    def test_two_loops(self):
        self.step("10:20:00", seconds=600)
        self.end("10:21:00", "hit_max_iterations")
        self.start("10:30:00", B)
        self.step("10:50:00", B, seconds=1200)
        self.end("10:51:00", plan=B)
        self.assertEqual(self.times()["minutes"],
                         {"count": 2, "total": 30, "longest": 20})
        self.assertEqual(self.times()["partMinutes"], {"tasks": 30})
        self.assertEqual(self.times(NEXT)["minutes"], {}, "they ended the day before")

    def test_the_part_after_is_missing(self):
        """The review began after the last step, if there was one."""
        self.step("10:20:00", seconds=600)
        self.end("10:45:00", "hit_max_iterations")
        self.assertEqual(self.times()["partMinutes"], {"tasks": 10})
        self.assertEqual(self.times()["minutes"]["total"], 10)
        self.chat("10:21:00", "10:44:55", part=usagechats.REVIEW)
        self.assertEqual(self.times()["partMinutes"], {"tasks": 10, "review": 25})
        self.assertEqual(self.times()["minutes"]["total"], 35)

    def test_the_review_begins_after_the_last_step_of_the_part_after(self):
        self.step("10:20:00", part="post", seconds=300)
        self.step("10:30:00", part="post", seconds=300)
        self.end("10:40:00")
        self.assertEqual(self.times()["partMinutes"], {"after": 10, "review": 10})

    def test_only_a_run_with_an_end_of_its_own_gives_minutes(self):
        self.step("10:20:00", seconds=600, done=1, delta=1)
        self.assertEqual(self.times()["minutes"], {}, "it is still running")
        self.start("11:00:00")
        self.end("12:00:00", "pre_hook_abort")
        told = self.times()
        self.assertEqual((told["minutes"], told["partMinutes"]), ({}, {}),
                         "one interrupted, one refused")
        self.assertEqual(told["taskMinutes"], {"count": 1, "total": 10, "longest": 10})

    def test_each_number_on_its_day(self):
        self.step("23:50:00", seconds=600, done=1, delta=1)
        self.step("23:55:00", seconds=5, done=1)
        self.step(NEXT + "T00:10:00", seconds=300, done=2, delta=1)
        self.step(NEXT + "T00:11:00", seconds=5, done=2)
        self.step(NEXT + "T00:12:00", seconds=5, done=2)
        self.end(NEXT + "T00:20:00", "hit_max_iterations")
        self.assertEqual(self.times(), {
            "minutes": {}, "partMinutes": {}, "emptySteps": 1,
            "taskMinutes": {"count": 1, "total": 10, "longest": 10}})
        self.assertEqual(self.times(NEXT), {
            "minutes": {"count": 1, "total": 15, "longest": 15},
            "partMinutes": {"tasks": 15}, "emptySteps": 2,
            "taskMinutes": {"count": 1, "total": 5, "longest": 5}})

    def test_a_silence_of_60_minutes_and_of_61(self):
        self.step("13:00:00", seconds=3 * 3600, done=1, delta=1)
        self.chat("10:00:10", "11:00:00", "12:00:00", "12:59:50")
        self.assertEqual(self.times()["taskMinutes"]["total"], 180)
        self.chats = []
        self.chat("10:00:10", "11:00:00", "12:01:00", "12:59:50")
        self.assertEqual(self.times()["taskMinutes"]["total"], 119)

    def test_a_silence_at_the_beginning_or_the_end_of_a_step(self):
        self.step("13:00:00", seconds=3 * 3600, done=1, delta=1)
        self.chat("11:30:00", "12:20:00", "12:50:00")
        self.assertEqual(self.times()["taskMinutes"]["total"], 90)
        self.chats = []
        self.chat("10:00:10", "10:50:00", "11:40:00")
        self.assertEqual(self.times()["taskMinutes"]["total"], 100)

    def test_a_chat_that_seems_to_begin_before_its_step(self):
        self.step("13:00:00", seconds=9000, done=1, delta=1)
        self.chat("10:29:50", "11:50:00", "12:40:00")
        self.assertEqual(self.work()[0], [(1, [4200])])

    def test_all_chats_of_a_step_together_break_the_silence(self):
        self.step("13:00:00", seconds=3 * 3600, done=1, delta=1)
        self.chat("10:00:10", "10:50:00", "12:20:00", "12:59:00")
        self.chat("11:30:00", "11:31:00")
        self.assertEqual(self.times()["taskMinutes"]["total"], 180)

    def test_a_step_without_a_chat_keeps_its_seconds(self):
        self.step("13:00:00", seconds=3 * 3600, done=1, delta=1)
        self.assertEqual(self.times()["taskMinutes"]["total"], 180)

    def test_a_silence_in_the_review(self):
        self.step("10:30:00", part="post", seconds=60)
        self.end("13:00:00")
        self.assertEqual(self.times()["partMinutes"]["review"], 150)
        self.chat("10:31:00", "10:40:00", part=usagechats.REVIEW)
        self.chat("12:50:00", "12:59:00", part=usagechats.REVIEW)
        self.assertEqual(self.times()["partMinutes"]["review"], 20)

    def reviews(self):
        return [[chat.times[0].strftime("%H:%M:%S") for chat in run.reviews]
                for run in self.found()]

    def test_the_review_chats_of_two_loops_at_once(self):
        """B had no review and was over: the later chat is of A all the same."""
        self.start("10:01:00", B)
        self.step("10:30:00", part="post")
        self.step("10:40:00", plan=B, part="post")
        self.end("10:41:00", plan=B)
        self.end("11:30:00")
        self.chat("10:29:00", "10:31:00", part=usagechats.REVIEW)
        for when in ("10:35:00", "10:40:30", "10:45:00", "11:31:00"):
            self.chat(when, when, part=usagechats.REVIEW)
        self.chat("10:46:00", "10:47:00", part=None)
        self.assertEqual(self.reviews(), [["10:35:00", "10:45:00"], ["10:40:30"]])
        self.assertEqual([run.lost for run in self.found()], [[], []])

    def test_the_review_of_a_loop_that_still_runs(self):
        self.step("10:20:00")
        self.chat("10:25:00", "10:26:00", part=usagechats.REVIEW)
        self.assertEqual(self.reviews(), [["10:25:00"]], "the part after can be left out")
        self.step("10:30:00", part="post")
        self.chat("10:35:00", "10:36:00", part=usagechats.REVIEW)
        self.assertEqual(self.reviews(), [["10:35:00"]], "it was not, so that was no review")

    def test_a_loop_in_its_review_beside_one_with_its_tasks(self):
        """A left out the part after. The steps of B that come later show that B worked."""
        self.start("10:01:00", B)
        self.step("10:30:00")
        self.step("10:30:30", plan=B)
        self.chat("10:31:00", "10:40:00", part=usagechats.REVIEW)
        self.step("10:50:00", plan=B)
        self.end("10:55:00")
        self.assertEqual(self.reviews(), [["10:31:00"], []])


if __name__ == "__main__":
    unittest.main()
