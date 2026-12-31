"""Unit file for the numbers of two parts at once in `agentware_lib.ops.metrics.usageday`.

A whole day worked out by hand, with a loop, its chats and the learnings it saved, and which
older chats are read for it. The numbers one by one: test_usagejoined.py.
"""

import json
import os
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests.unit.ops.test_usagechats import HAIKU, OPUS, answer, prompts, reviews, user
from tests.unit.ops.test_usageday import DAY, KEY
from tests.unit.ops.test_usageday_failures import (
    KB, NEW, NOTHING_FOUND, OLD, SECRET, ActionDayTestCase)
from tests.unit.ops.test_usageday_loops import A, LoopDayTestCase
from tests.unit.ops.test_usagefailures import FOUND, call, result, said

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402

#: What logs() calls the log of the loops.
LOOP_LOG = ""
FAR, ALSO = "learnings/far-%s.md" % SECRET, "learnings/also-%s.md" % SECRET


class JoinedDayTestCase(ActionDayTestCase, LoopDayTestCase):
    """The memory of ActionDayTestCase with two more notes, loops and their chats."""

    def setUp(self):
        super().setUp()
        self.note(FAR[len("learnings/"):-len(".md")], created="2026-12-18")
        self.note(ALSO[len("learnings/"):-len(".md")])

    def saved(self, when, path):
        """The line of the counter for a learning that a loop saved."""
        self.lines((when, "loop-note", {
            "note": usagecount._fingerprint(os.path.join(self.kdir, path), KEY)}))

    def opens(self, name, at, path=FAR, first="Hello"):
        """A chat that opens a note, all at one time."""
        self.chat(name, user(first, at), call("a", at, command="cat " + KB + path),
                  result("a", at))

    def main(self, name, begun, ended, *did, model=OPUS, new=1):
        """The chat of a step of loop A."""
        self.chat(name, user(prompts("/%s/work/%s" % (SECRET, A))["MAIN_PROMPT"], begun),
                  answer("a", begun, model, new=new, cached=10 * new, written=new // 10),
                  *did, said(ended))

    def a_day(self):
        """Loop A does three tasks in three steps and stops in a fourth one."""
        # One learning was opened ten days ago already. The other old one stands in a
        # chat too, but nobody opened it there.
        self.saved("2026-12-18T09:00:00", FAR)
        self.opens("early", "2026-12-19T09:00:00")
        self.saved("2026-12-20T09:00:00", OLD)
        self.chat("other", user("Hello", "2026-12-21T09:00:00"),
                  call("a", "2026-12-21T09:00:01", command="ls " + KB + OLD),
                  result("a", "2026-12-21T09:00:02"))
        self.lines(("10:10:00", "search", {"chat": "s1"}),
                   ("11:10:00", "search", {"chat": "s3"}))
        self.start("10:00:00")
        self.main("s1", "10:00:05", "10:29:55",
                  call("b", "10:10:00", command="scripts/agentware recall " + SECRET),
                  result("b", "10:10:01", NOTHING_FOUND), model=HAIKU, new=100)
        self.step("10:30:00", seconds=1800, total=4)
        self.main("s2", "10:30:05", "10:59:55",
                  call("b", "10:40:00", command="cat " + KB + OLD), result("b", "10:40:01"),
                  call("c", "10:41:00", "Skill", skill="onboarding"),
                  result("c", "10:41:01"), new=200)
        self.saved("10:45:00", NEW)
        self.step("11:00:00", seconds=1800, done=2, total=4, delta=2)
        self.main("s3", "11:00:05", "11:29:55",
                  call("b", "11:10:00", command="scripts/agentware recall " + SECRET),
                  result("b", "11:10:01", "%s\n  %s%s" % (FOUND, KB, OLD)), new=800)
        self.saved("11:20:00", ALSO)
        self.step("11:30:00", seconds=1800, done=3, total=4, delta=1)
        self.main("s4", "11:30:05", "11:39:55",
                  call("b", "11:31:00", command="ls " + SECRET), result("b", "11:31:01"),
                  model=HAIKU, new=400)
        self.end("11:40:00", "blocked_on_ambiguity")
        self.chat("now", user("Hello " + SECRET, "12:00:00"),
                  answer("a", "12:00:01", new=500, cached=5000, written=50),
                  call("b", "12:01:00", command="cat " + KB + FAR), result("b", "12:01:01"),
                  call("c", "12:02:00", command="cat " + KB + NEW), result("c", "12:02:01"),
                  call("d", "12:03:00", command="cat %sMAIN.md" % KB),
                  result("d", "12:03:01"),
                  call("e", "12:04:00", "Skill", skill=SECRET), result("e", "12:04:01"))

    WORKED_OUT = {
        "day": DAY, "complete": True,
        "memory": {
            "searches": 2, "chatsWithSearch": 2, "notesSaved": {"learning": 2},
            "chats": 5, "notesReused": 2,  # OLD in "s2" and FAR in "now"
            "emptySearches": 1,
            "stepNotes": {
                HAIKU: {"searched": {"tries": 1}, "none": {"tries": 1}},
                OPUS: {"opened": {"tries": 1, "finished": 1},
                       "shown": {"tries": 1, "finished": 1}}}},
        "plans": {"tasks": 4},  # of a plan that was started for the first time
        "loops": {
            "started": 1, "ended": {"blocked_on_ambiguity": 1},
            "minutes": {"count": 1, "total": 90, "longest": 90},
            "partMinutes": {"tasks": 90},
            "taskMinutes": {"count": 3, "total": 90, "longest": 30}},
        "models": {
            OPUS: {"done": 3, "firstTry": 1,
                   "tokens": {"new": 1000, "cached": 10000, "written": 100}},
            HAIKU: {"failedTries": 2,
                    "tokens": {"new": 100, "cached": 1000, "written": 10}}},
        "unfinished": {"tokens": {"new": 400, "cached": 4000, "written": 40}},
        "startText": {"chats": {"count": 1, "middle": 5500},
                      # 1100, 2200, 4400, 8800
                      "steps": {"count": 4, "middle": 3300}},
        "skills": {
            "used": {"onboarding": 1, "own": 1},
            # "s1" and "s2"; "s3"
            "tasksWith": {"done": 2, "tokens": {"new": 300, "cached": 3000, "written": 30}},
            "tasksWithout": {"done": 1, "firstTry": 1, "tokens": {
                "new": 800, "cached": 8000, "written": 80}},
            "loopLearnings": 2,  # NEW and ALSO
            "loopLearningsOpened": 2},  # OLD in "s2", NEW in "now"; FAR was ten days ago
        "failedLoops": [{"outcome": "blocked_on_ambiguity", "part": "tasks", "openTasks": 1,
                         "tries": 1, "emptySteps": 0, "model": HAIKU}],
        "failures": {"total": 9}}


class WholeDayTest(JoinedDayTestCase):

    def test_a_day_worked_out_by_hand(self):
        self.a_day()
        self.assertEqual(self.day(), self.WORKED_OUT)

    def test_a_finished_day_stays_the_same(self):
        """Ten days later, when the older chats went on, too, and are in the walk now."""
        self.a_day()
        self.clock("2027-01-08T12:00:00Z")
        root = os.path.join(self.kdir, "logs", "sessions")
        late = "2027-01-07T10:00:0"
        for name in ("early", "other", "s1", "s2", "s3", "s4", "now"):
            old = self.read(os.path.join(root, "%s-%s" % (name, SECRET), "main.jsonl"))
            self.chat(name, *old.splitlines(), call(
                "y", late + "0", command="cat %s%s %s%s" % (KB, ALSO, KB, OLD)),
                result("y", late + "1"))
        self.saved("2027-01-07T09:00:00", ALSO)
        self.assertEqual(self.day(), self.WORKED_OUT)

    def test_no_name_and_no_text_is_ever_shown(self):
        self.a_day()
        mark = usagecount._fingerprint(os.path.join(self.kdir, NEW), KEY)
        for more in ((), ("--format", "json")):
            code, out, err = run_cli(["metrics", "--summary", "--day", DAY, *more], self.kdir)
            self.assertEqual((code, err), (0, ""))
            for word in ("stepNotes", "tasksWith", "tasksWithout", "loopLearningsOpened"):
                self.assertIn(word, out)
            for word in (SECRET, "2901", "msg-", mark, KEY, "learnings/", "MAIN", self.base):
                self.assertNotIn(word, out)
        self.assertEqual(json.loads(out), self.WORKED_OUT)


class OpenedLaterTest(JoinedDayTestCase):
    """A learning of a loop that was saved before the walk through the logs begins."""

    def setUp(self):
        super().setUp()
        self.saved("2026-12-18T09:00:00", FAR)

    def opened(self, day=DAY):
        return self.day(day).get("skills", {}).get("loopLearningsOpened", 0)

    def test_ten_days_ago_and_again_today_counts_then_and_not_today(self):
        self.opens("early", "2026-12-19T09:00:00")
        self.opens("now", "10:00:00")
        self.assertEqual((self.opened("2026-12-19"), self.opened()), (1, 0))

    def test_today_for_the_first_time(self):
        self.opens("now", "10:00:00")
        self.assertEqual((self.opened("2026-12-19"), self.opened()), (0, 1))

    def test_by_a_helper_with_a_path_of_windows(self):
        self.opens("now", "10:00:00")
        self.chat("early", user("Hello", "2026-12-19T09:00:00"))
        self.assertEqual(self.opened(), 1)
        self.chat("early", call("a", "2026-12-19T09:00:00", "Read",
                                file_path="C:\\kb\\" + FAR.replace("/", "\\")),
                  result("a", "2026-12-19T09:00:00"), helper="h")
        self.assertEqual(self.opened(), 0)

    def test_an_older_chat_that_does_not_count(self):
        self.opens("now", "10:00:00")
        self.opens("review", "2026-12-19T09:00:00", first=reviews()[0])
        self.opens("saved-it", "2026-12-18T08:59:59")
        self.assertEqual(self.opened(), 1)


class WhichLogsTest(JoinedDayTestCase):

    def logs(self):
        """The chats of the logs that one summary reads, each as often as it was read, and
        LOOP_LOG for the log of the loops."""
        with mock.patch.object(usagechats, "log_lines", wraps=usagechats.log_lines) as read:
            self.day()
        return sorted(os.path.basename(os.path.dirname(call.args[0]))[:-len(SECRET) - 1]
                      for call in read.call_args_list)

    def test_each_log_is_read_once(self):
        self.a_day()
        self.opens("without-the-name", "2026-12-22T09:00:00", path=ALSO)
        self.assertEqual(self.logs(),
                         [LOOP_LOG, "early", "now", "other", "s1", "s2", "s3", "s4"])

    def test_no_older_chat_without_a_need(self):
        self.opens("early", "2026-12-19T09:00:00")
        self.opens("now", "12:00:00")
        with mock.patch.object(usagechats, "look_back", side_effect=AssertionError):
            self.assertNotIn("skills", self.day())  # no loop saved a note
            self.saved("2026-12-20T09:00:00", OLD)  # nobody opened this one today
            self.assertNotIn("skills", self.day())
            self.saved("10:00:00", NEW)
            self.assertEqual(self.day()["skills"], {"loopLearnings": 1})
            self.saved("2026-12-28T00:00:00", FAR)  # the walk has all chats since then
            self.assertEqual(self.day()["skills"],
                             {"loopLearnings": 1, "loopLearningsOpened": 1})

    def test_the_walk_that_went_back_for_a_loop_has_read_them(self):
        """A loop of days is open, so the walk begins with it and nothing is left over."""
        self.start("2026-12-26T12:00:00Z")
        for day in ("2026-12-27", "2026-12-28", DAY):
            self.step(day + "T11:00:00")
        self.saved("2026-12-26T13:00:00", FAR)
        self.opens("early", "2026-12-27T09:00:00")
        self.opens("now", "12:00:00")
        with mock.patch.object(usagechats, "look_back", side_effect=AssertionError):
            self.assertNotIn("skills", self.day())


if __name__ == "__main__":
    unittest.main()
