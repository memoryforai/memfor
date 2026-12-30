"""Unit file for the cards of loops that did not finish in `agentware_lib.ops.metrics.usageday`.

A whole day worked out by hand, from the files as the loop, the counter and the hook that
copies the chats leave them, and the text form. The fields one by one: test_usagecards.py.
"""

import json
import os
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests.unit.ops.test_usagechats import HAIKU, OPUS, answer, prompts, reviews, user
from tests.unit.ops.test_usageday import DAY, KEY
from tests.unit.ops.test_usageday_failures import SECRET, ActionDayTestCase
from tests.unit.ops.test_usageday_loops import A, B, C, NAMES, NEXT, LoopDayTestCase
from tests.unit.ops.test_usagefailures import call, result, said

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402

BROKEN = "Exit code %d\nerror: " + SECRET + " is broken"
CRASH = {"place": "cli:main", "error": "KeyError"}


class CardDayTestCase(ActionDayTestCase, LoopDayTestCase):
    """The memory of ActionDayTestCase, with loops and what they did in their chats."""

    def did(self, name, part, begun, ended, *lines, plan=A, model=OPUS):
        """The chat of a step or of a review."""
        first = (reviews()[0] if part == "review" else
                 prompts("/%s/work/%s" % (SECRET, plan))[NAMES[part]])
        self.chat(name, user(first, begun), answer("a", begun, model, new=1), *lines,
                  said(ended))

    def broke(self, key, at, command, code=1):
        return [call(key, at, command=command), result(key, at, BROKEN % code, True)]

    def a_day(self):
        """Loop A finishes a task and gives up at the next one, B is refused, C finishes
        after a failed command, A again stops in its review; and memfor crashed once."""
        self.start("10:00:00")
        self.did("a1", "main", "10:00:05", "10:09:55",
                 *self.broke("x", "10:09:00", "npm test " + SECRET))
        self.step("10:10:00", seconds=590, done=1, total=3, delta=1)
        self.did("a2", "main", "10:10:05", "10:19:55", model=HAIKU)
        self.step("10:20:00", seconds=590, done=1, total=3)
        self.did("a3", "main", "10:20:05", "10:29:55",
                 call("w", "10:21:00", "Read", file_path="/%s/x" % SECRET),
                 result("w", "10:21:00", "File does not exist. " + SECRET, True),
                 *self.broke("x", "10:29:00", "cd /%s && X=%s git push %s" % (
                     (SECRET,) * 3), 128),
                 call("y", "10:29:30", command="ls " + SECRET), result("y", "10:29:31"))
        self.step("10:30:00", seconds=590, done=1, total=3)
        self.step("10:30:10", seconds=5, done=1, total=3)
        self.step("10:30:20", seconds=5, done=1, total=3)
        self.end("10:30:30", "unknown")
        self.plan(B)
        self.end("11:00:00", "pre_hook_abort", B)
        self.start("11:30:00", C)
        self.did("c1", "main", "11:30:05", "11:39:55",
                 *self.broke("x", "11:39:00", "git push"), plan=C)
        self.step("11:40:00", plan=C, seconds=590, done=3, total=3, delta=3)
        self.end("11:41:00", plan=C)
        self.lines(("11:50:00", "crash", CRASH))
        self.start("12:00:00")
        self.did("a4", "post", "12:00:05", "12:09:55")
        self.step("12:10:00", "post", seconds=590, done=3, total=3)
        self.did("a5", "review", "12:11:00", "12:19:55",
                 *self.broke("x", "12:19:00", "%s --deploy" % SECRET, 256))
        self.end("12:20:00", "adversarial_review_blocked")

    WORKED_OUT = [
        {"outcome": "stopped", "part": "tasks", "openTasks": 2, "tries": 2, "emptySteps": 2,
         "tool": "command", "kind": "exit-code", "exitCode": 128, "program": "git",
         "model": OPUS},
        {"outcome": "pre_hook_abort", "part": "start", "tries": 0, "emptySteps": 0},
        {"outcome": "adversarial_review_blocked", "part": "review", "openTasks": 0,
         "tries": 0, "emptySteps": 0, "tool": "command", "kind": "exit-code",
         "exitCode": "other", "program": "other", "model": OPUS}]


class WholeDayTest(CardDayTestCase):

    def test_a_day_worked_out_by_hand(self):
        self.a_day()
        report = self.day()
        self.assertEqual(report["failedLoops"], self.WORKED_OUT)
        self.assertNotIn("failedLoopsLeftOut", report)
        self.assertEqual(report["loops"]["ended"], {
            "stopped": 1, "pre_hook_abort": 1, "completed": 1,
            "adversarial_review_blocked": 1})

    def test_a_finished_day_stays_the_same(self):
        """Ten days later, when somebody went on with every chat of that day."""
        self.a_day()
        self.clock("2027-01-08T12:00:00Z")
        late = "2027-01-07T10:00:00"
        for name in ("a1", "a2", "a3", "a4", "a5", "c1"):
            path = os.path.join(self.kdir, "logs", "sessions", "%s-%s" % (name, SECRET),
                                "main.jsonl")
            self.chat(name, *self.read(path).splitlines(), *self.broke("z", late, "make"))
        self.assertEqual(self.day()["failedLoops"], self.WORKED_OUT)

    def test_no_card_without_a_stopped_loop(self):
        self.start("10:00:00")
        self.assertNotIn("failedLoops", self.day())
        self.end("10:30:00")
        self.assertNotIn("failedLoops", self.day())

    def test_over_midnight_the_card_comes_with_the_end(self):
        self.clock("2027-01-08T12:00:00Z")
        self.start("23:30:00")
        self.step("23:50:00", seconds=1190)
        self.end(NEXT + "T00:10:00", "hit_max_iterations")
        self.assertNotIn("failedLoops", self.day())
        self.assertEqual(self.day(NEXT)["failedLoops"], [{
            "outcome": "hit_max_iterations", "part": "tasks", "openTasks": 3, "tries": 1,
            "emptySteps": 0}])

    def test_twenty_one_stopped_loops(self):
        for number in range(21):
            self.start("10:%02d:00" % number)
            self.end("10:%02d:30" % number, "unknown" if number else "sync_failed")
        report = self.day()
        self.assertEqual([card["outcome"] for card in report["failedLoops"]],
                         ["stopped"] * 20)
        self.assertEqual(report["failedLoopsLeftOut"], 1)
        self.assertEqual(report["loops"]["ended"], {"sync_failed": 1, "stopped": 20})

    def test_each_log_is_read_once(self):
        self.a_day()
        with mock.patch.object(usagechats, "log_lines", wraps=usagechats.log_lines) as read:
            self.day()
        self.assertEqual(sorted(os.path.basename(os.path.dirname(call.args[0]))[:2]
                                for call in read.call_args_list),
                         ["a1", "a2", "a3", "a4", "a5", "c1", "lo"], "`lo` is the loop log")


class CommandTest(CardDayTestCase):

    def metrics(self, *more):
        code, out, err = run_cli(["metrics", "--summary", "--day", DAY, *more], self.kdir)
        self.assertEqual((code, err), (0, ""))
        return out

    def test_no_name_and_no_text_is_ever_shown(self):
        self.a_day()
        plan = usagecount._fingerprint(os.path.join(self.kdir, "work", A, "plan.md"), KEY)
        for more in ((), ("--format", "json")):
            out = self.metrics(*more)
            for word in ("failedLoops", "emptySteps", "exit-code", OPUS):
                self.assertIn(word, out)
            for word in (SECRET, "2901", "msg-", "broken", "push", "npm", "--deploy", "make",
                         plan, KEY, "work/", self.base):
                self.assertNotIn(word, out)
        self.assertEqual(json.loads(out)["failedLoops"], self.WORKED_OUT)

    def test_the_text_form_with_cards_beside_a_crash(self):
        self.a_day()
        out = self.metrics().splitlines()
        self.assertEqual([line for line in out if "failedLoops" in line], [
            "  failedLoops.%d.%s: %s" % (number, name, value)
            for number, card in enumerate(self.WORKED_OUT, 1)
            for name, value in card.items()])
        self.assertIn("  failures.crashes.cli:main KeyError: 1", out)

    def test_switched_off_no_log_is_read(self):
        self.a_day()
        self.write(self.home_config, "")
        with mock.patch.object(usagechats, "log_lines", side_effect=AssertionError):
            self.assertIn("Nothing is counted", self.metrics())


if __name__ == "__main__":
    unittest.main()
