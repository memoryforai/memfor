"""Unit file for the tokens and the models in `agentware_lib.ops.metrics.usageloops`.

What each model finished and used, what was used around the tasks and without a result,
and the start text, worked out from made-up steps and chats.
How the steps and their chats are found: test_usageloops_steps.py.
"""

import datetime
import unittest

from tests.unit.ops._loops_support import A, B, DAY, NEXT, LoopsTestCase, moment

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402

REVIEW = usagechats.REVIEW
LATER = "2026-12-31"


def used(new, chats=1):
    """The tokens of `chats` chats, as LoopsTestCase.chat() makes them."""
    return {"new": new, "cached": 10 * new, "written": chats}


class TokensTestCase(LoopsTestCase):
    """One loop of plan A that began at 10:00."""

    def setUp(self):
        super().setUp()
        self.start("10:00:00")

    def told(self, what, day):
        midnight = moment(day + "T00:00:00") + datetime.timedelta(days=1)
        return what(self.found(midnight.strftime("%Y-%m-%dT%H:%M:%S")), day)

    def models(self, day=DAY):
        return self.told(usageloops.models, day)

    def around(self, day=DAY):
        return self.told(usageloops.around, day)

    def unfinished(self, day=DAY):
        return self.told(usageloops.unfinished, day)

    def all_new(self, *days):
        """All input tokens that stand anywhere in the numbers of `days`."""
        found = [row for day in days for row in (
            *self.models(day).values(), self.around(day), self.unfinished(day))]
        return sum(row["tokens"]["new"] for row in found if row.get("tokens"))


class ModelsTest(TokensTestCase):

    def test_nothing_happened(self):
        self.assertEqual((self.models(), self.unfinished()), ({}, {}))
        self.assertEqual(self.around(), {"tokens": {}, "minutes": 0})

    def test_first_try(self):
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.chat("10:00:05", "10:09:55", tokens={"m": 5})
        self.assertEqual(self.models(), {
            "m": {"done": 1, "firstTry": 1, "failedTries": 0, "tokens": used(5)}})
        self.assertEqual((self.unfinished(), self.around()["tokens"]), ({}, {}))

    def test_the_second_try_by_another_model(self):
        """The first one failed, the other finished it; each has its own tokens."""
        self.step("10:10:00", seconds=600)
        self.step("10:20:00", seconds=590, done=1, delta=1)
        self.chat("10:00:05", "10:09:55", model="small", tokens={"small": 5})
        self.chat("10:10:08", "10:19:55", model="big", tokens={"big": 7})
        self.assertEqual(self.models(), {
            "small": {"done": 0, "firstTry": 0, "failedTries": 1, "tokens": used(5)},
            "big": {"done": 1, "firstTry": 0, "failedTries": 0, "tokens": used(7)}})

    def test_a_helper_has_its_tokens_and_nothing_else(self):
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.chat("10:00:05", "10:09:55", tokens={"m": 5, "helper": 900})
        self.assertEqual(self.models(), {
            "m": {"done": 1, "firstTry": 1, "failedTries": 0, "tokens": used(5)},
            "helper": {"done": 0, "firstTry": 0, "failedTries": 0, "tokens": used(900)}})

    def test_two_tasks_in_one_step(self):
        self.step("10:10:00", seconds=600, done=2, delta=2)
        self.step("10:20:00", seconds=590, done=2)
        self.step("10:30:00", seconds=590, done=4, delta=2)
        for number, minute in ((1, "00"), (2, "10"), (4, "20")):
            self.chat("10:%s:09" % minute, "10:%s:50" % minute, tokens={"m": number})
        self.assertEqual(self.models(), {"m": {
            "done": 4, "firstTry": 2, "failedTries": 1, "tokens": used(7, 3)}})

    def test_two_loops_are_added(self):
        self.start("10:00:00", B)
        for plan, number in ((A, 5), (B, 7)):
            self.step("10:10:00", plan=plan, seconds=600, done=1, delta=1)
            self.chat("10:00:05", "10:09:55", plan=plan, tokens={"m": number})
        self.assertEqual(self.models(), {"m": {
            "done": 2, "firstTry": 2, "failedTries": 0, "tokens": used(12, 2)}})

    def test_all_tries_count_on_the_day_on_which_the_task_was_finished(self):
        self.step("23:50:00", seconds=600)
        self.step(NEXT + "T00:10:00", seconds=1190, done=1, delta=1)
        self.chat("23:40:05", "23:49:55", tokens={"m": 5})
        self.chat("23:50:08", NEXT + "T00:09:55", tokens={"m": 7})
        self.end(NEXT + "T00:20:00")
        self.assertEqual((self.models(), self.unfinished()), ({}, {}))
        self.assertEqual(self.models(NEXT), {"m": {
            "done": 1, "firstTry": 0, "failedTries": 1, "tokens": used(12, 2)}})
        self.assertEqual(self.models(LATER), {})

    def test_a_task_of_the_day_before_the_end(self):
        self.step("23:50:00", seconds=600, done=1, delta=1)
        self.chat("23:40:05", "23:49:55", tokens={"m": 5})
        self.end(NEXT + "T00:20:00")
        self.assertEqual(self.models()["m"]["done"], 1)
        self.assertEqual((self.models(NEXT), self.unfinished(NEXT)), ({}, {}))

    def test_tries_without_a_result_count_when_the_loop_ended(self):
        self.step("23:50:00", seconds=600, done=1, delta=1)
        self.step("23:58:00", seconds=470)
        self.chat("23:40:05", "23:49:55", tokens={"m": 5})
        self.chat("23:50:12", "23:57:50", tokens={"m": 7})
        self.chat("23:58:10", NEXT + "T00:09:00", model="big", tokens={"big": 9})
        self.end(NEXT + "T00:09:05", "blocked_on_ambiguity")
        self.assertEqual(self.models()["m"]["failedTries"], 0)
        self.assertEqual(self.unfinished(), {}, "the loop still runs")
        self.assertEqual(self.models(NEXT), {
            name: {"done": 0, "firstTry": 0, "failedTries": 1, "tokens": {}}
            for name in ("m", "big")})
        self.assertEqual(self.unfinished(NEXT), {"tokens": used(16, 2)})
        self.assertEqual(self.all_new(DAY, NEXT, LATER), 21)

    def test_an_interrupted_loop_counts_on_the_day_of_that_decision(self):
        self.step("10:10:00", seconds=600)
        self.chat("10:00:05", "10:09:55", tokens={"m": 5})
        self.assertEqual((self.models(), self.unfinished()), ({}, {}))
        given_up = "2027-01-02"
        self.assertEqual(self.unfinished(given_up), {"tokens": used(5)})
        self.assertEqual(self.models(given_up)["m"]["failedTries"], 1)

    def test_the_last_chat_of_a_step_says_which_model_it_was(self):
        """AGENTWARE_MAIN_FALLBACK: a step that did nothing is run again by Claude."""
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.chat("10:00:05", "10:04:00", model="small", tokens={"small": 5})
        self.chat("10:04:05", "10:09:00", model="big", tokens={"big": 7})
        rows = self.models()
        self.assertEqual({name: row["firstTry"] for name, row in rows.items()},
                         {"small": 0, "big": 1})
        self.chat("10:09:10", "10:09:20", model=None, tokens={"helper": 1})
        self.assertEqual(self.models()["big"]["firstTry"], 1, "only a helper answered")

    def test_a_loop_without_any_chat(self):
        """Codex: loops, times and tries count, and the tokens are not known."""
        self.step("10:05:00", part="pre", seconds=300)
        self.step("10:10:00", seconds=290)
        self.step("10:20:00", seconds=590, done=1, delta=1)
        self.step("10:30:00", seconds=590)
        self.end("10:31:00", "hit_max_iterations")
        self.assertEqual(self.models(), {"unknown": {
            "done": 1, "firstTry": 0, "failedTries": 2, "tokens": "none"}})
        self.assertEqual(self.around(), {"tokens": "none", "minutes": 5})
        self.assertEqual(self.unfinished(), {"tokens": "none"})

    def test_the_review_of_a_loop_without_any_chat(self):
        self.step("23:40:00", part="post", seconds=300)
        self.end(NEXT + "T00:20:00")
        self.assertEqual(self.around(NEXT), {"tokens": "none", "minutes": 40})

    def test_one_loop_with_chats_beside_one_without(self):
        self.step("10:20:00", part="post", seconds=60)
        self.chat("10:21:00", NEXT + "T00:10:00", part=REVIEW, tokens={"m": 5})
        self.start("20:00:00", B)
        self.step(NEXT + "T00:05:00", plan=B, part="pre", seconds=300)
        self.assertEqual(self.around(NEXT), {"tokens": used(5), "minutes": 5})

    def test_a_missing_chat_in_a_loop_that_has_chats_elsewhere(self):
        """Then there were no tokens; `none` is for a loop of which nobody knows them."""
        for chat in (dict(), dict(part=REVIEW)):
            with self.subTest(chat):
                self.empty_log()
                self.chats = []
                self.step("10:05:00", part="pre", seconds=300)
                self.chat("10:06:00", "10:09:55", **chat)
                self.step("10:05:30", part="post", seconds=0)
                self.end("10:10:00", "unknown")
                self.assertNotEqual(self.around()["tokens"], "none")
        self.empty_log()
        self.chats = []
        self.step("10:05:00", part="pre", seconds=300)
        self.chat("10:05:08", "10:09:55")
        self.end("10:10:00", "unknown")
        self.assertEqual(self.around(), {"tokens": {}, "minutes": 5}, "without a line")
        self.empty_log()
        self.step("10:05:00", part="pre", seconds=300)
        self.step("10:10:00", seconds=290, done=1, delta=1)
        self.assertEqual(self.around(), {"tokens": {}, "minutes": 5}, "with a line")

    def test_a_finished_step_whose_chat_is_missing(self):
        self.step("10:10:00", seconds=600, done=1, delta=1)
        self.step("10:20:00", seconds=590, done=2, delta=1)
        self.chat("10:00:05", "10:09:55", tokens={"m": 5})
        rows = self.models()
        self.assertEqual(rows["unknown"], {
            "done": 1, "firstTry": 1, "failedTries": 0, "tokens": "none"})
        self.assertEqual(rows["m"]["tokens"], used(5))


class AroundTest(TokensTestCase):

    def test_before_after_and_the_repairs(self):
        self.step("10:05:00", part="pre", seconds=300)
        self.step("10:10:00", seconds=290, done=9, delta=1)
        self.step("10:15:00", seconds=240, done=9, heals=1)
        self.step("10:20:00", part="post", seconds=180, done=9)
        self.chat("10:00:05", "10:04:55", part="pre", tokens={"m": 1})
        self.chat("10:05:15", "10:09:55", tokens={"m": 2})
        self.chat("10:11:05", "10:14:55", tokens={"m": 4}, promotes=True)
        self.chat("10:17:05", "10:19:55", part="post", tokens={"m": 8, "helper": 16})
        self.assertEqual(self.around(), {"tokens": used(29, 4), "minutes": 12})
        self.assertEqual(self.models()["m"]["tokens"], used(2))
        self.assertEqual(self.all_new(DAY), 31)

    def test_the_review(self):
        self.step("10:20:00", part="post", seconds=60)
        self.chat("10:19:05", "10:19:55", part="post", tokens={"m": 1})
        self.chat("10:21:00", "10:30:00", part=REVIEW, tokens={"m": 2})
        self.chat("10:22:00", "10:40:00", part=REVIEW, tokens={"m": 4})
        self.assertEqual(self.around(), {"tokens": used(7, 3), "minutes": 1},
                         "the time of the review is not known yet")
        self.end("10:50:00")
        self.assertEqual(self.around(), {"tokens": used(7, 3), "minutes": 31})

    def test_each_part_on_its_day(self):
        """The step and the tokens when they ended, the time of the review with the loop."""
        self.step("23:40:00", part="post", seconds=300)
        self.chat("23:35:05", "23:39:55", part="post", tokens={"m": 1})
        self.chat("23:41:00", "23:50:00", part=REVIEW, tokens={"m": 2})
        self.chat("23:51:00", NEXT + "T00:10:00", part=REVIEW, tokens={"m": 4})
        self.end(NEXT + "T00:20:00")
        self.assertEqual(self.around(), {"tokens": used(3, 2), "minutes": 5})
        self.assertEqual(self.around(NEXT), {"tokens": used(4), "minutes": 40})
        self.assertEqual(self.around(LATER), {"tokens": {}, "minutes": 0})

    def test_the_time_of_a_review_whose_tokens_were_yesterday(self):
        """`none` would say that nobody knows them."""
        self.step("23:40:00", part="post", seconds=300)
        self.chat("23:41:00", "23:50:00", part=REVIEW)
        self.end(NEXT + "T00:20:00")
        self.assertEqual(self.around(NEXT), {"tokens": {}, "minutes": 40})

    def test_a_review_chat_that_somebody_goes_on_with_after_the_loop(self):
        self.step("10:20:00", part="post", seconds=60)
        self.chat("10:21:00", "10:30:00", LATER + "T09:00:00", part=REVIEW)
        self.end("10:50:00")
        self.assertEqual(self.around()["tokens"], used(1))
        self.assertEqual(self.around(LATER)["tokens"], {})

    def test_a_review_chat_in_the_second_of_the_end(self):
        self.step("10:20:00", part="post", seconds=60)
        self.chat("10:50:00", part=REVIEW)
        self.end("10:50:00")
        self.assertEqual(self.around()["tokens"], used(1))
        self.later(0.7)
        self.assertEqual(self.around()["tokens"], used(1), "the log has whole seconds")
        self.later(0.3)
        self.assertEqual(self.found()[0].reviews, [], "the next second")

    def test_the_review_chats_of_two_loops_one_without_an_end(self):
        self.step("10:20:00", part="post", seconds=60)
        self.chat("10:21:00", "10:30:00", part=REVIEW, tokens={"m": 1})
        self.start("11:00:00", B)
        self.step("11:20:00", plan=B, part="post", seconds=60)
        self.chat("11:21:00", "11:30:00", part=REVIEW, tokens={"m": 2})
        self.end("11:40:00", plan=B)
        self.chat("12:00:00", "12:10:00", part=REVIEW, tokens={"m": 4})
        self.assertEqual([[chat.tokens["m"]["new"] for chat in run.reviews]
                          for run in self.found()], [[1, 4], [2]])
        self.assertEqual(self.around(), {"tokens": used(7, 3), "minutes": 22})
        self.assertEqual(self.around(NEXT), {"tokens": {}, "minutes": 0},
                         "given up: nobody knows how long its review took")

    def test_a_step_without_a_line_around_the_tasks(self):
        self.step("10:05:00", part="pre", seconds=300)
        self.chat("10:00:05", "10:04:55", part="pre", tokens={"m": 1})
        self.chat("10:05:10", "10:06:00", part="pre", tokens={"m": 2})
        self.end("10:07:00", "unknown")
        self.assertEqual(self.around(), {"tokens": used(3, 2), "minutes": 5})
        self.assertEqual((self.unfinished(), self.models()), ({}, {}))

    def test_an_empty_step_is_nowhere(self):
        self.step("10:01:00", part="pre", seconds=60)
        self.chat("10:00:10", "10:00:50", part="pre")
        self.step("10:20:00", seconds=59)
        self.end("10:21:00", "unknown")
        self.assertEqual((self.models(), self.unfinished()), ({}, {}))
        self.assertEqual(self.around()["minutes"], 1)

    def test_a_try_with_codex_beside_steps_with_claude(self):
        self.step("10:01:00", part="pre", seconds=60)
        self.chat("10:00:10", "10:00:50", part="pre")
        self.step("10:20:00", seconds=1000)
        self.end("10:21:00", "unknown")
        self.assertEqual(self.models(), {"unknown": {
            "done": 0, "firstTry": 0, "failedTries": 1, "tokens": "none"}})
        self.assertEqual(self.unfinished(), {"tokens": "none"}, "nobody knows them")

    def test_the_review_of_a_loop_that_left_out_the_part_after(self):
        self.step("10:20:00", seconds=890, done=1, delta=1)
        self.chat("10:05:15", "10:19:55", tokens={"m": 1})
        self.chat("10:20:30", "10:44:00", part=REVIEW, tokens={"m": 80})
        self.end("10:45:00")
        self.assertEqual(self.around(), {"tokens": used(80), "minutes": 25})


class StartTextTest(TokensTestCase):

    def start_text(self, day=DAY, until=None):
        until = until or (moment(day + "T00:00:00") + datetime.timedelta(
            days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        return usageloops.start_text(self.found(until), self.chats, self.since, day)

    def test_the_middle_of_each_kind(self):
        for number, size in enumerate((900, 100, 200)):
            self.chat("09:0%d:00" % number, part=None, start_text=size)
        for part, size in (("pre", 10), ("main", 13), ("post", 20), ("main", 40),
                           (REVIEW, 9999)):
            self.chat("10:01:00", "10:02:00", part=part, start_text=size)
        self.assertEqual(self.start_text(), {
            "chats": {"count": 3, "middle": 200}, "steps": {"count": 4, "middle": 16}})
        self.assertIsInstance(self.start_text()["steps"]["middle"], int)

    def test_nothing(self):
        self.chat("09:00:00", part=None, start_text=None)
        self.assertEqual(self.start_text(), {})

    def test_a_chat_over_midnight_counts_once(self):
        self.chat("23:50:00", NEXT + "T00:10:00", part=None, start_text=5)
        self.chat("23:51:00", NEXT + "T00:10:00", start_text=7)
        both = {"chats": {"count": 1, "middle": 5}, "steps": {"count": 1, "middle": 7}}
        self.assertEqual(self.start_text(), both)
        self.assertEqual(self.start_text(NEXT), {})
        self.step(NEXT + "T00:11:00", seconds=1260, done=1, delta=1)
        self.end(NEXT + "T00:20:00")
        self.assertEqual(self.start_text(), both, "the same when it is made later")

    def test_only_steps_of_a_loop_that_was_counted(self):
        self.chat("09:59:59", "10:01:00")
        self.chat("10:01:00", plan=B)
        self.assertEqual(self.start_text(), {})
        self.chat("10:00:00")
        self.end("10:30:00")
        self.chat("10:30:00")
        self.chat("10:30:01")
        self.assertEqual(self.start_text(), {"steps": {"count": 2, "middle": 1}})
        self.later(-0.3)
        self.assertEqual(self.start_text(), {"steps": {"count": 3, "middle": 1}},
                         "in the second of the end")

    def test_a_chat_from_before_the_switching_on(self):
        self.since = moment("09:00:00")
        self.chat("08:59:59", "09:30:00", part=None)
        self.assertEqual(self.start_text(), {})
        self.chat("09:00:00", part=None)
        self.assertEqual(self.start_text(), {"chats": {"count": 1, "middle": 1}})


if __name__ == "__main__":
    unittest.main()
