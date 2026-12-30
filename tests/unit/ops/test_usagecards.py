"""Owning unit file for `agentware_lib.ops.metrics.usagecards` (R-MOD-06).

The card of a loop that did not finish: how it ended, where, after how many tries, and its
last failed action, read from made-up logs through the one walk of `usagechats.chats()`.
"""

import datetime
import os
import unittest

from tests.unit.ops._loops_support import A, B, DAY, KEY, NEXT, LoopsTestCase, moment
from tests.unit.ops.test_usagechats import HAIKU, OPUS, answer, prompts, reviews, user
from tests.unit.ops.test_usagefailures import call, result, said

import agentware_lib.ops.fleet as fleet  # noqa: E402
import agentware_lib.ops.metrics.usagecards as usagecards  # noqa: E402
import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagefailures as usagefailures  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402

REFUSAL = "The user doesn't want to take this action right now."
#: The four fields of a failed action, as failed() makes it.
PUSH = {"tool": "command", "kind": "exit-code", "exitCode": 1, "program": "git"}


def failed(key, at, text="Exit code 1\nerror: x", tool="Bash", **given):
    """An action that fails at `at`; without a command it is a `git push`."""
    given = given or {"command": "git push"}
    return [call(key, at, tool, **given), result(key, at, text, failed=True)]


def went(count, at):
    """`count` actions that go well, all at `at`."""
    return [text for number in range(count) for text in (
        call("ok-%s-%d" % (at, number), at, command="ls"),
        result("ok-%s-%d" % (at, number), at))]


class CardsTestCase(LoopsTestCase):
    """One loop of plan A that began at 10:00, with the logs of its chats."""

    def setUp(self):
        super().setUp()
        self.numbers = 0
        self.start("10:00:00")

    def did(self, begun, ended, *lines, prompt="MAIN_PROMPT", plan=A, model=OPUS,
            helper=(), name=None):
        """The log of a chat, and of a helper of it. Without a `prompt` it is a review,
        without a `model` only the helper answered."""
        self.numbers += 1
        first = prompts("/x/work/" + plan)[prompt] if prompt else reviews()[0]
        own = [answer("a", begun, model, new=1)] if model else []
        logs = {"main.jsonl": [user(first, begun), *own, *lines, said(ended)]}
        if helper or not model:
            logs[os.path.join("subagents", "h.jsonl")] = [
                answer("h", begun, HAIKU, new=1), *helper]
        for file, texts in logs.items():
            path = self.write(os.path.join(
                self.kdir, "logs", "sessions", name or "chat-%02d" % self.numbers, file),
                "".join(text + "\n" for text in texts))
            os.utime(path, (moment("2027-01-01T00:00:00").timestamp(),) * 2)

    def tried(self, *lines, **chat):
        """A step from 10:00:15 to 10:29:55 without a result, and the end of the loop."""
        self.did("10:00:15", "10:29:55", *lines, **chat)
        self.step("10:30:00", seconds=1790, done=1, total=3)
        self.end("10:30:05", "unknown")

    def cards(self, day=DAY):
        until = moment(day + "T00:00:00") + datetime.timedelta(days=1)
        collector = usagefailures.Collector(program=usagecards.program)
        chats = usagechats.chats(self.kdir, self.since, until, collector)
        found = usageloops.runs(self.kdir, self.starts, self.since, until, KEY, chats)
        numbers = usagecards.cards(found, collector.chats, day)
        self.assertEqual(sorted(numbers), ["failedLoops", "failedLoopsLeftOut"])
        self.left_out = numbers["failedLoopsLeftOut"]
        return numbers["failedLoops"]

    def card(self, day=DAY):
        [card] = self.cards(day)
        return card

    def last_action(self):
        """Only the four fields of the failed action."""
        return {name: value for name, value in self.card().items() if name in PUSH}


class HowItEndedTest(CardsTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagecards.__doc__)

    def test_a_loop_that_still_runs_and_one_that_finished(self):
        self.assertEqual((self.cards(), self.left_out), ([], 0))
        self.end("11:00:00", "completed")
        self.assertEqual((self.cards(), self.left_out), ([], 0))

    def test_each_outcome(self):
        words = {word: word for word in fleet.LOOP_OUTCOME_ENUM}
        words.update({"unknown": "stopped", "a-word-of-tomorrow": "other"})
        del words["completed"]
        for written, outcome in words.items():
            with self.subTest(written):
                self.empty_log()
                self.end("11:00:00", written)
                part = {"pre_hook_abort": "start", "premise_falsified": "start",
                        "adversarial_review_blocked": "review"}.get(outcome, "before")
                self.assertEqual(self.card(), {
                    "outcome": outcome, "part": part, "tries": 0, "emptySteps": 0})

    def test_a_loop_that_was_killed(self):
        """Its card comes when it is given up, or with the next start of its plan."""
        self.did("10:00:15", "10:20:00")
        self.assertEqual(self.cards(), [])
        card = {"outcome": "interrupted", "part": "tasks", "tries": 1, "emptySteps": 0,
                "model": OPUS}
        self.assertEqual(self.cards(NEXT), [])
        self.assertEqual(self.card("2027-01-02"), card)
        self.start("12:00:00")
        self.assertEqual(self.card(), card)

    def test_the_day_is_that_of_the_end(self):
        self.end(NEXT + "T00:00:00", "unknown")
        self.assertEqual((self.cards(), len(self.cards(NEXT)), self.cards("2026-12-31")),
                         ([], 1, []))

    def test_in_the_order_of_their_end(self):
        self.start("10:05:00", B)
        self.end("11:00:00", "sync_failed", B)
        self.end("11:30:00", "quota_throttled")
        self.assertEqual([card["outcome"] for card in self.cards()],
                         ["sync_failed", "quota_throttled"])

    def test_the_latest_twenty(self):
        self.end("10:00:30", "sync_failed")
        for number in range(1, 20):
            self.start("10:%02d:00" % number)
            self.end("10:%02d:30" % number, "unknown")
        self.assertEqual((len(self.cards()), self.left_out), (20, 0))
        self.start("11:00:00")
        self.end("11:00:30", "quota_throttled")
        found = [card["outcome"] for card in self.cards()]
        self.assertEqual(found, ["stopped"] * 19 + ["quota_throttled"])
        self.assertEqual(self.left_out, 1)


class WhereItEndedTest(CardsTestCase):

    def where(self):
        """(the part, the open tasks) on the card of the loop that ended last."""
        card = self.cards()[-1]
        return card["part"], card.get("openTasks")

    def test_the_part_of_the_last_step(self):
        for number, (part, name) in enumerate((
                ("pre", "before"), ("main", "tasks"), ("post", "after")), 1):
            with self.subTest(part):
                self.step("10:%02d:00" % number, part=part, done=number, total=5)
                self.end("10:%02d:30" % number, "unknown")
                self.assertEqual(self.where(), (name, 5 - number))
                self.start("10:%02d:40" % number)
        self.assertEqual(len(self.cards()), 3)

    def test_a_review(self):
        """Its chat is enough, and so is the word for the end."""
        self.step("10:10:00", part="post", done=3, total=3)
        self.end("10:30:00", "unknown")
        self.assertEqual(self.where(), ("after", 0))
        self.did("10:11:00", "10:20:00", prompt=None)
        self.assertEqual(self.where(), ("review", 0))

    def test_a_blocked_review_without_a_chat(self):
        self.step("10:10:00", part="post", done=3, total=3)
        self.end("10:30:00", "adversarial_review_blocked")
        self.assertEqual(self.where(), ("review", 0))

    def test_a_lost_step(self):
        """It has no line, so nobody knows the tasks after it: the line before counts."""
        self.step("10:10:00", part="pre", total=4)
        self.did("10:10:05", "10:20:00")
        self.end("10:21:00", "unknown")
        self.assertEqual(self.where(), ("tasks", 4))

    def test_a_lost_step_before_the_last_line(self):
        self.did("10:01:00", "10:02:00", prompt="PRE_PROMPT")
        self.step("10:10:00", seconds=300)
        self.end("10:21:00", "unknown")
        self.assertEqual(self.where(), ("tasks", 9))

    def test_only_a_lost_step(self):
        self.did("10:01:00", "10:02:00", prompt="PRE_PROMPT")
        self.end("10:21:00", "unknown")
        self.assertEqual(self.where(), ("before", None))


class TriesTest(CardsTestCase):

    def tries(self):
        card = self.card()
        return card["tries"], card["emptySteps"]

    def test_only_those_of_the_last_open_task(self):
        for number, done in enumerate((0, 1, 1, 1), 1):
            self.did("10:%d0:15" % number, "10:%d9:00" % number)
            self.step("10:%d9:05" % number, seconds=530, done=done, delta=int(number == 2))
        self.end("10:50:00", "hit_max_iterations")
        self.assertEqual(self.tries(), (2, 0))

    def test_empty_steps_at_the_end_and_in_the_middle(self):
        self.step("10:01:00", seconds=5)
        self.step("10:02:00", seconds=5)
        self.did("10:02:15", "10:09:00")
        self.step("10:09:05", seconds=410)
        self.end("10:20:00", "unknown")
        self.assertEqual(self.tries(), (1, 0))
        # Two with the same values: each is counted by itself.
        self.step("10:10:00", seconds=5)
        self.step("10:10:00", seconds=5)
        self.assertEqual(self.tries(), (1, 2))

    def test_a_lost_step_after_empty_ones(self):
        self.step("10:01:00", seconds=5)
        self.did("10:02:15", "10:09:00")
        self.end("10:20:00", "unknown")
        self.assertEqual(self.tries(), (1, 0))

    def test_a_lost_step_before_empty_ones(self):
        self.did("10:00:15", "10:01:00")
        self.step("10:10:00", seconds=5)
        self.end("10:20:00", "unknown")
        self.assertEqual(self.tries(), (1, 1))

    def test_a_step_after_the_tasks_ends_the_empty_ones(self):
        self.step("10:01:00", seconds=5)
        self.step("10:02:00", part="post", seconds=5)
        self.end("10:20:00", "unknown")
        self.assertEqual(self.tries(), (0, 0))


class LastActionTest(CardsTestCase):

    def test_a_whole_card(self):
        self.tried(*went(2, "10:10:00"), *failed("x", "10:20:00"))
        self.assertEqual(self.card(), dict(
            PUSH, outcome="stopped", part="tasks", openTasks=2, tries=1, emptySteps=0,
            model=OPUS))

    def test_no_failed_action_and_no_action(self):
        self.tried(*went(2, "10:10:00"))
        self.assertEqual(self.last_action(), {})

    def test_at_most_three_actions_after_it(self):
        for count, fields in ((0, PUSH), (3, PUSH), (4, {})):
            with self.subTest(count):
                self.empty_log()
                self.numbers = 0
                self.tried(*failed("x", "10:20:00"), *went(count, "10:21:00"))
                self.assertEqual(self.last_action(), fields)

    def test_the_last_one_counts(self):
        self.tried(*failed("x", "10:20:00"),
                   *failed("y", "10:21:00", "File does not exist.", "Read", file_path="/x"))
        self.assertEqual(self.last_action(), {"tool": "read", "kind": "missing-file"})

    def test_two_that_failed_at_the_same_moment(self):
        """The later one in the order of the logs, and the helper's come last."""
        read = failed("y", "10:20:00", "File does not exist.", "Read", file_path="/x")
        self.tried(*failed("x", "10:20:00"), helper=read)
        self.assertEqual(self.last_action()["tool"], "read")

    def test_a_refusal_is_no_failure_but_an_action(self):
        self.tried(*failed("x", "10:20:00", REFUSAL))
        self.assertEqual(self.last_action(), {})
        self.did("10:00:15", "10:29:55", *failed("x", "10:20:00"), *went(2, "10:21:00"),
                 *failed("y", "10:22:00", REFUSAL), name="chat-01")
        self.assertEqual(self.last_action(), PUSH)
        self.did("10:00:15", "10:29:55", *failed("x", "10:20:00"), *went(3, "10:21:00"),
                 *failed("y", "10:22:00", REFUSAL), name="chat-01")
        self.assertEqual(self.last_action(), {})

    def test_an_action_without_an_answer_came_after_it(self):
        """The loop was killed in it."""
        open_one = call("z", "10:22:00", command="sleep 99")
        self.tried(*failed("x", "10:20:00"), *went(2, "10:21:00"), open_one)
        self.assertEqual(self.last_action(), PUSH)
        self.did("10:00:15", "10:29:55", *failed("x", "10:20:00"), *went(3, "10:21:00"),
                 open_one, name="chat-01")
        self.assertEqual(self.last_action(), {})

    def test_a_failure_in_the_log_of_a_helper(self):
        self.tried(*went(3, "10:21:00"), helper=failed("x", "10:20:00"))
        self.assertEqual(self.last_action(), PUSH)
        self.did("10:00:15", "10:29:55", *went(4, "10:21:00"),
                 helper=failed("x", "10:20:00"), name="chat-01")
        self.assertEqual(self.last_action(), {})

    def test_the_actions_of_helpers_come_after_it_too(self):
        self.tried(*failed("x", "10:20:00"), *went(2, "10:21:00"),
                   helper=went(2, "10:22:00"))
        self.assertEqual(self.last_action(), {})

    def test_what_came_after_the_end_does_not_count(self):
        """Somebody went on with the chat. The end has whole seconds, a chat has not."""
        self.tried(*failed("x", "10:30:05.700"), *went(9, "10:31:00"),
                   *failed("y", "10:32:00", "File does not exist.", "Read"))
        self.assertEqual(self.last_action(), PUSH)

    def test_an_action_without_an_answer_after_the_end_does_not_count(self):
        """Somebody went on with the chat, and that was stopped as well."""
        three = [*failed("x", "10:20:00"), *went(3, "10:21:00")]
        self.tried(*three, call("z", "10:30:05.700", command="sleep 99"))
        self.assertEqual(self.last_action(), {})
        self.did("10:00:15", "10:29:55", *three, call("z", "10:30:06", command="sleep 99"),
                 name="chat-01")
        self.assertEqual(self.last_action(), PUSH)

    def test_only_a_failure_after_the_end(self):
        self.tried(*failed("x", "10:30:06"))
        self.assertEqual(self.last_action(), {})


class LastChatTest(CardsTestCase):

    def test_a_failure_in_an_earlier_chat_does_not_count(self):
        self.did("10:00:15", "10:09:00", *failed("x", "10:08:59"))
        self.step("10:09:05", seconds=530)
        self.did("10:10:00", "10:19:00", model=HAIKU)
        self.step("10:19:05", seconds=540)
        self.end("10:20:00", "unknown")
        card = self.card()
        self.assertEqual((card["model"], card["tries"]), (HAIKU, 2))
        self.assertNotIn("tool", card)

    def test_empty_steps_have_no_chat_so_the_one_before_them_is_the_last(self):
        self.did("10:00:15", "10:09:00", *failed("x", "10:08:59"))
        self.step("10:09:05", seconds=530)
        self.step("10:10:00", seconds=5)
        self.end("10:20:00", "unknown")
        self.assertEqual(self.last_action(), PUSH)
        self.assertEqual(self.card()["emptySteps"], 1)

    def test_a_last_step_without_a_chat_that_was_not_empty(self):
        """Claude before the tasks and Codex for them: nobody knows what came last."""
        self.did("10:00:15", "10:04:00", *failed("x", "10:03:59"), prompt="PRE_PROMPT")
        self.step("10:05:00", part="pre", seconds=290)
        for when in ("10:23:00", "10:41:00", "10:59:00"):
            self.step(when, seconds=1080)
        self.end("11:00:00", "hit_max_iterations")
        self.assertEqual(self.card(), {
            "outcome": "hit_max_iterations", "part": "tasks", "openTasks": 9, "tries": 3,
            "emptySteps": 0})
        self.step("10:59:30", seconds=8)
        self.assertEqual((self.card()["emptySteps"], "model" in self.card()), (1, False))

    def test_a_review_after_a_step_without_a_chat(self):
        self.step("10:23:00", seconds=1080, done=9)
        self.did("10:24:00", "10:30:00", *failed("x", "10:29:59"), prompt=None, model=HAIKU)
        self.end("10:31:00", "adversarial_review_blocked")
        self.assertEqual((self.card()["model"], self.last_action()), (HAIKU, PUSH))

    def test_a_lost_step_and_a_review(self):
        self.step("10:05:00", part="post", seconds=100, done=9)
        self.did("10:06:00", "10:07:00", *failed("x", "10:06:30"), prompt=None,
                 model=HAIKU)
        self.end("10:20:00", "adversarial_review_blocked")
        self.assertEqual((self.card()["model"], self.last_action()), (HAIKU, PUSH))
        self.did("10:07:30", "10:08:00")
        self.assertEqual((self.card()["model"], self.last_action()), (OPUS, {}))

    def test_two_reviews_that_end_at_the_same_moment(self):
        """The one that began later, then the greater name of the folder."""
        self.step("10:05:00", part="post", seconds=100, done=9)
        self.end("10:20:00", "adversarial_review_blocked")
        push = failed("x", "10:07:59")
        self.did("10:06:01", "10:08:00", *push, prompt=None, name="a")
        self.did("10:06:00", "10:08:00", prompt=None, name="b")
        self.assertEqual(self.last_action(), PUSH)
        self.did("10:06:01", "10:08:00", prompt=None, name="b")
        self.assertEqual(self.last_action(), {})
        self.did("10:06:01", "10:08:00", *push, prompt=None, name="c")
        self.assertEqual(self.last_action(), PUSH)

    def test_two_reviews_at_the_same_time(self):
        """The one that was over last counts, not the one that began last."""
        self.step("10:05:00", part="post", seconds=100, done=9)
        self.end("10:20:00", "adversarial_review_blocked")
        self.did("10:06:00", "10:12:00", *failed("x", "10:11:59"), prompt=None, model=HAIKU)
        self.did("10:07:00", "10:09:00", prompt=None)
        self.assertEqual((self.card()["model"], self.last_action()), (HAIKU, PUSH))

    def test_no_chat_at_all(self):
        """Codex writes none, and a loop can end before the first one."""
        self.step("10:10:00", seconds=590, done=1)
        self.end("10:20:00", "hit_max_iterations")
        self.assertEqual(self.card(), {
            "outcome": "hit_max_iterations", "part": "tasks", "openTasks": 8, "tries": 1,
            "emptySteps": 0})

    def test_a_chat_without_a_model(self):
        self.tried(*failed("x", "10:20:00"), model=None)
        self.assertNotIn("model", self.card())
        self.assertEqual(self.last_action(), PUSH)

    def test_a_private_model(self):
        self.tried(model="zebrafish-1")
        self.assertEqual(self.card()["model"], "other")


class ExitCodeTest(CardsTestCase):

    def test_each_code(self):
        for text, kind, code in (
                ("Exit code 0", "exit-code", 0), ("Exit code 1\nerror", "exit-code", 1),
                ("Exit code 127\nx: command not found", "not-found", 127),
                ("Exit code 255", "exit-code", 255), ("Exit code 256", "exit-code", "other"),
                ("Exit code 3221225786", "exit-code", "other"),
                ("Exit code " + "9" * 5000, "exit-code", "other"),
                ("Exit code -1", "other", "other"),
                ("Exit code 143\nCommand timed out after 2m", "timeout", 143),
                ("<tool_use_error>Exit code 2", "exit-code", 2),
                ("Command timed out after 2m", "timeout", None),
                ("It said Exit code 2", "other", None), ("", "other", None)):
            with self.subTest(text[:40]):
                self.empty_log()
                self.numbers = 0
                self.tried(*failed("x", "10:20:00", text))
                card = self.last_action()
                self.assertEqual((card["kind"], card.get("exitCode")), (kind, code))
                self.assertEqual("exitCode" in card, code is not None)

    def test_only_a_command_has_a_code_and_a_program(self):
        self.tried(*failed("x", "10:20:00", "Exit code 1", "mcp__secret__run",
                           command="git push"))
        self.assertEqual(self.last_action(), {"tool": "mcp", "kind": "exit-code"})

    def test_a_command_without_its_text(self):
        for given in ({"description": "x"}, {"command": ["git"]}):
            with self.subTest(given):
                self.empty_log()
                self.numbers = 0
                self.tried(*failed("x", "10:20:00", **given))
                self.assertEqual(self.last_action()["program"], "other")


class ProgramTest(unittest.TestCase):

    def test_which_program(self):
        for command, name in (
                ("git push", "git"), ("/usr/bin/git push", "git"),
                ("C:\\Git\\bin\\GIT.EXE push", "git"), ("./gradle.bat build", "gradle"),
                ("python3.11 -m x", "python3"), ("scripts/agentware recall x", "agentware"),
                ("cd /x && npm test", "npm"), ("cd /x; ls\nmake", "make"),
                ("cat a | python -", "python"), ("make && git push", "make"),
                ("X=1 git a", "git"), ("X=\"a b\" Y=2 git a", "git"), ("X=git", "other"),
                ("(cd /x && git status)", "git"), ("(git)", "git"), ("( git a )", "git"),
                ("& git a", "git"), ("&git a", "git"), ("# git\nls", "other"),
                ("\"C:/Program Files/Git/bin/git.exe\" x", "other"),
                ("echo 'a; git b'", "other"), ("echo \"a && git b\"", "other"),
                ("& \"git\" x", "other"), ("cat <<'END'\ngit\nEND", "other"),
                ("timeout 9 python x", "python"), ("timeout 60 npm test", "npm"),
                ("timeout -k 5 --foreground 1.5m git push", "git"),
                ("timeout -s KILL 9 zebrafish git", "other"), ("timeout 9", "other"),
                ("timeout $T git x", "other"), ("sudo git a", "git"),
                ("sudo -E -u git zebrafish", "other"), ("sudo -u me docker ps", "docker"),
                ("time -p make", "make"), ("env A=1 B=2 node x", "node"),
                ("env -i -u A node x", "node"), ("nohup node x &", "node"),
                ("sudo env A=1 timeout 9 make", "make"), ("sudo", "other"),
                ("env", "other"), ("timeout git", "git"), ("if true; then git x", "git"),
                ("if ! git diff --quiet; then npm x; fi", "git"), ("{ make; }", "make"),
                ("for git in *; do python $git; done", "python"), ("then", "other"),
                ("while sleep 1; do timeout 9 docker ps; done", "docker"),
                ("test x || { echo git; }", "other"), ("done git", "other"),
                ("zebrafish --git git", "other"), ("zebrafish-git", "other"),
                ("git-zebrafish", "other"), ("", "other"), (" ;; && ", "other")):
            with self.subTest(command):
                self.assertEqual(usagecards.program(command), name)

    def test_each_name_of_the_list_and_no_other(self):
        for name in usagecards.PROGRAMS:
            self.assertEqual(usagecards.program(name + " x"), name)
        self.assertEqual(sorted(usagecards.PROGRAMS), sorted(
            "git npm npx node python python3 pip bash sh gh docker make cargo go java mvn "
            "gradle pytest ruff eslint tsc agentware powershell".split()))


if __name__ == "__main__":
    unittest.main()
