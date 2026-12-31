"""Owning unit file for `agentware_lib.ops.metrics.usagefailures` (R-MOD-06).

What the agent did on a day, what failed, what it did next and what stopped it, read from
made-up logs through the one walk of `usagechats.chats()`.
"""

import json
import time
import unittest

from tests.unit.ops.test_usagechats import (
    ChatsTestCase, answer, line, moment, prompts, reviews, user)

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagefailures as usagefailures  # noqa: E402

DAY, NEXT = "2026-12-29", "2026-12-30"
FOUND = "recall: query='x'  strategy=bm25  top_k=5  budget=1500  -> 2 entries (~90 tokens)"
FOUND_JSON = '{\n  "query": "x",\n  "strategy": "bm25",\n  "count": 2,\n  "results": []\n}'
FOUND_PLANS = ('{\n  "query": "x",\n  "strategy": "bm25",\n  "scope": "work",\n'
               '  "count": 2,\n  "results": []\n}')


def call(key, at, tool="Bash", message=None, **given):
    """One action, in a message of its own if no other is named."""
    return line("assistant", at, id=message or "msg-" + key, content=[
        {"type": "tool_use", "id": key, "name": tool, "input": given}])


def search(key, at, **more):
    """An action that searches in the memory."""
    return call(key, at, command="scripts/agentware recall x", **more)


def result(key, at, text="fine", failed=False):
    return line("user", at, content=[
        {"type": "tool_result", "tool_use_id": key, "content": text, "is_error": failed}])


def stop(at, word):
    """What Claude Code writes in place of an answer."""
    return json.dumps(dict(json.loads(line(
        "assistant", at, id="stop-" + at, model="<synthetic>",
        content=[{"type": "text", "text": "You've hit your limit"}])),
        isApiErrorMessage=True, error=word))


def said(at):
    return line("assistant", at, id="said-" + at, content=[{"type": "text", "text": "Hm"}])


class ActionsTestCase(ChatsTestCase):

    def numbers(self, *lines, day=DAY, since="2026-12-01T00:00:00", until=None):
        """What failures() says about `day`, without what is 0 or empty."""
        if lines:
            self.log(*lines)
        collector = usagefailures.Collector()
        until = moment(until or (
            NEXT if day == DAY else "2026-12-31" if day == NEXT else DAY) + "T00:00:00")
        usagechats.chats(self.kdir, moment(since), until, collector)
        found = usagefailures.failures(collector.chats, moment(since), day)
        return {name: value for name, value in found.items() if value}

    def failed(self, text, tool="Bash", **given):
        """(refused, {tool: {kind: count}}) for one action that ended with `text`."""
        found = self.numbers(call("a", "10:00:00", tool, **given),
                             result("a", "10:00:01", text, failed=True))
        self.assertEqual(found["total"], 1)
        return found.get("refused", 0), found.get("actions", {})

    def after(self, *later):
        """What came after a command that failed at 10:00:01."""
        found = self.numbers(
            call("a", "10:00:00", command="make", description="Build"),
            result("a", "10:00:01", "Exit code 2\nerror: no rule", failed=True), *later)
        self.assertEqual(sum(found["after"].values()), 1)
        return next(iter(found["after"]))

    def repeated(self, one, two, first=None, second=None, tool="Bash"):
        """Is the second of two failures the same again?"""
        return self.numbers(
            call("a", "10:00:00", tool, **first or {}), result("a", "10:00:01", one, True),
            call("b", "10:00:02", tool, **second or {}), result("b", "10:00:03", two, True)
        ).get("repeated", 0)


class ToolsAndKindsTest(ActionsTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagefailures.__doc__)

    def test_each_tool(self):
        for name, tool in (
                ("Bash", "command"), ("PowerShell", "command"), ("Read", "read"),
                ("Write", "edit"), ("Edit", "edit"), ("NotebookEdit", "edit"),
                ("Grep", "search"), ("Glob", "search"), ("WebSearch", "web"),
                ("WebFetch", "web"), ("mcp__secret_server__send", "mcp"),
                ("Agent", "other"), ("SecretTool", "other")):
            with self.subTest(name):
                self.assertEqual(self.failed("Hm", name), (0, {tool: {"other": 1}}))

    def test_each_kind(self):
        for text, kind in (
                ("Exit code 1\nerror: x", "exit-code"),
                ("Exit code 1", "exit-code"),
                ("Exit code 127\nbash: foo: command not found", "not-found"),
                ("Exit code 1270", "exit-code"),
                ("Exit code 127", "exit-code"),  # a Windows program that ended with -1
                ("Exit code 127\nTraceback: x", "exit-code"),
                ("Exit code 127\n/x/run.sh: line 3: ./y: No such file or directory",
                 "not-found"),
                ("Exit code 1\njqq : The term 'jqq' is not recognized as the name of a cmdlet,"
                 " function, script file", "not-found"),
                ("Exit code 1\nmore\njqq: The term 'jqq' is not recognized as a name of a\n"
                 "cmdlet, function", "not-found"),
                ("Exit code 1\n'jqq' is not recognized as an internal or external command,",
                 "not-found"),
                ("Exit code 1\nThe format is not recognized as valid", "exit-code"),
                ("Command timed out after 2m 0s", "timeout"),
                ("Exit code 143\nCommand timed out after 2m 0s Working", "timeout"),
                ("Exit code 1\nThe Command timed out after a while", "exit-code"),
                ("File does not exist. Note: your current working directory is /x",
                 "missing-file"),
                ("<tool_use_error>Path does not exist: /x</tool_use_error>", "missing-file"),
                ("<tool_use_error>String to replace not found in file.\nString: x",
                 "edit-conflict"),
                ("<tool_use_error>File has not been read yet. Read it first",
                 "edit-conflict"),
                ("File has been modified since read, either by the user or by a linter",
                 "edit-conflict"),
                ("File has been unexpectedly modified since", "edit-conflict"),
                ("Found 3 matches of the string to replace, but replace_all is false",
                 "edit-conflict"),
                ("<tool_use_error>InputValidationError: Read failed", "bad-input"),
                ("<tool_use_error>Error: InputValidationError: x", "bad-input"),
                ("A sentence of tomorrow. File does not exist", "other"),
                ("", "other")):
            with self.subTest(text):
                self.assertEqual(self.failed(text), (0, {"command": {kind: 1}}))

    def test_the_example_of_each_row_has_the_kind_of_its_row(self):
        self.assertEqual({kind for kind, _begins, _example in usagefailures.KINDS},
                         {"exit-code", "not-found", "timeout", "missing-file",
                          "edit-conflict", "bad-input"})
        for kind, _begins, example in usagefailures.KINDS:
            with self.subTest(example):
                self.assertEqual(self.failed(example), (0, {"command": {kind: 1}}))

    def test_a_refusal_is_no_failure(self):
        for text in (
                "The user doesn't want to proceed with this tool use. The tool use was",
                "The user doesn't want to take this action right now. STOP",
                "Permission to use Bash with command rm has been denied.",
                "Permission for this action was denied by the classifier. Reason: x",
                "This command passes a secret on",
                "Dangerous rm operation on a critical path",
                "Dangerous rmdir operation on a critical path",
                "<tool_use_error>Permission to use Read has been denied",
                "Claude requested permissions to use a tool, but you haven't granted it yet.",
                "PreToolUse:mcp__x__y hook error: no",
                "[Tool call not completed: your task was stopped. The call may have run in",
                "[Tool call did not complete: the turn was ended to deliver the message",
                "[Tool call interrupted: the session ended before this call's result was",
                "ls in 'C:\\x' was blocked. For security, Claude Code may only read files in",
                *(example for _begins, example in usagefailures.REFUSED)):
            with self.subTest(text):
                self.assertEqual(self.failed(text), (1, {}))
        found = self.numbers()
        self.assertEqual(found, {"total": 1, "refused": 1})

    def test_only_the_beginning_makes_a_refusal(self):
        for text, tool, expected in (
                ("Exit code 1\nls: Permission to use x: Permission denied", "Bash",
                 {"command": {"exit-code": 1}}),
                ("Access denied. Permission to use this page", "WebFetch",
                 {"web": {"other": 1}}),
                ("Exit code 1\n/x was blocked. For security, Claude Code may only y", "Bash",
                 {"command": {"exit-code": 1}}),
                ("The hook says: This command requires approval", "Bash",
                 {"command": {"other": 1}}),
                ("[Tool call log] x", "Bash", {"command": {"other": 1}})):
            with self.subTest(text):
                self.assertEqual(self.failed(text, tool), (0, expected))

    def test_what_went_well_is_only_counted(self):
        """The same words in a page or a file say nothing."""
        self.assertEqual(self.numbers(
            call("a", "10:00:00", "WebFetch"), result("a", "10:00:01", "Access denied"),
            call("b", "10:00:02"), result("b", "10:00:03", "Exit code 1"),
            call("c", "10:00:04"), result("c", "10:00:05", "Permission to use x")),
            {"total": 3})

    def test_an_answer_in_blocks(self):
        self.assertEqual(self.failed([
            {"type": "image"}, {"type": "text", "text": "Exit code 127\nx: not found"}]),
            (0, {"command": {"not-found": 1}}))


class OnceTest(ActionsTestCase):

    def test_a_call_without_an_answer_does_not_count(self):
        self.assertEqual(self.numbers(user("Hello"), call("a", "10:00:00")), {})

    def test_an_answer_without_its_call_does_not_count(self):
        self.assertEqual(self.numbers(result("a", "10:00:01", "Exit code 1", True)), {})

    def test_what_stands_in_the_file_twice_counts_once(self):
        one = [call("a", "10:00:00"), result("a", "10:00:01", "Exit code 1", True)]
        kinds = [json.dumps(dict(json.loads(text), type="progress")) for text in one]
        self.assertEqual(self.numbers(*one, *kinds, *one), {
            "total": 1, "actions": {"command": {"exit-code": 1}}, "after": {"none": 1}})
        self.assertEqual(self.numbers(*kinds), {})

    def test_a_helper_that_begins_with_a_copy_of_the_chat(self):
        one = [call("a", "10:00:00"), result("a", "10:00:01")]
        self.log(*one)
        self.log(*one, call("b", "10:00:02"), result("b", "10:00:03"),
                 file="subagents/agent-1.jsonl")
        self.assertEqual(self.numbers(), {"total": 2})

    def test_damaged_lines(self):
        good = [call("a", "10:00:00"), result("a", "10:00:01", "Exit code 1", True)]
        bad = ['{"type": "assist', "[]", line("assistant", "10:00:02", content="x"),
               line("assistant", None, content=[]),
               line("assistant", "10:00:02", content=[
                   7, {"type": "tool_use"}, {"type": "tool_use", "id": [], "name": "Bash"},
                   {"type": "tool_use", "id": "x", "name": {}},
                   {"type": "tool_use", "id": "y", "name": "Bash", "input": [1]}]),
               line("user", "10:00:03", content=[
                   None, {"type": "tool_result"}, {"type": "tool_result", "tool_use_id": {}},
                   {"type": "tool_result", "tool_use_id": "y", "content": 7}]),
               json.dumps({"type": "user", "timestamp": moment("10:00:04").isoformat(),
                           "message": "x"})]
        self.assertEqual(self.numbers(*bad, *good, *bad), {
            "total": 2, "actions": {"command": {"exit-code": 1}}, "after": {"none": 1}})

    def test_two_readings_because_an_old_loop_is_open(self):
        self.log(call("a", "10:00:00"), result("a", "10:00:01", "Exit code 1", True),
                 stop("10:00:02", "rate_limit"))
        collector = usagefailures.Collector()
        for since in ("2026-12-28T00:00:00", "2026-12-20T00:00:00"):
            usagechats.chats(self.kdir, moment(since), moment(NEXT + "T00:00:00"), collector)
            found = usagefailures.failures(collector.chats, moment(since), DAY)
            self.assertEqual((found["total"], found["repeated"], found["stoppedBy"]),
                             (1, 0, {"limit": 1}))

    def test_the_loops_see_the_same_chats_with_and_without_the_collector(self):
        self.log(user(prompts()["MAIN_PROMPT"]), answer("a", new=5), call("b", "10:02:00"))
        self.log(stop("10:00:00", "authentication_failed"), chat="two")
        limits = moment("2026-12-01T00:00:00"), moment(NEXT + "T00:00:00")
        alone = usagechats.chats(self.kdir, *limits)
        self.assertEqual(len(alone), 1)
        self.assertEqual(alone, usagechats.chats(
            self.kdir, *limits, usagefailures.Collector()))

    def test_what_the_collector_knows_of_each_chat(self):
        self.log(user("Hello", "09:00:00"), call("a", "10:00:00"))
        self.log(user(reviews()[0], "08:00:00"), call("a", "10:00:00"), chat="two")
        collector = usagefailures.Collector()
        usagechats.chats(self.kdir, moment("2026-12-01T00:00:00"),
                         moment(NEXT + "T00:00:00"), collector)
        self.assertEqual([(chat.part, chat.begun) for chat in collector.chats], [
            (None, moment("09:00:00")), ("review", moment("08:00:00"))])

    def test_a_failed_command_keeps_its_exit_code_and_what_the_program_was_called(self):
        """Nothing else does, and without somebody to ask the program is not known."""
        self.log(call("a", "10:00:00", command="make x"),
                 result("a", "10:00:01", "Exit code 2\nerror", True),
                 call("b", "10:00:02", command="make x"), result("b", "10:00:03"),
                 call("c", "10:00:04", command="make x"),
                 result("c", "10:00:05", "Permission to use Bash was denied", True),
                 call("d", "10:00:06", "Read"), result("d", "10:00:07", "Exit code 2", True),
                 call("e", "10:00:08", command="make x"))
        for program, name in ((str.upper, "MAKE X"), (None, None)):
            collector = usagefailures.Collector(program=program)
            usagechats.chats(self.kdir, moment("2026-12-01T00:00:00"),
                             moment(NEXT + "T00:00:00"), collector)
            [actions] = collector.chats[0].logs
            self.assertEqual([action.ended for action in actions],
                             [(2, name), None, None, None, None])

    def test_the_failures_of_a_review_count(self):
        self.assertEqual(self.numbers(
            user(reviews()[0]), call("a", "10:01:00"),
            result("a", "10:01:01", "Exit code 1", True))["actions"],
            {"command": {"exit-code": 1}})

    def test_no_logs_as_with_codex(self):
        self.assertEqual(self.numbers(), {})


class RepeatedTest(ActionsTestCase):

    def test_the_same_with_another_time_path_and_number(self):
        self.assertEqual(self.repeated(
            "Exit code 1\n12 files read\nerror: 2026-12-29 10:00:00 /a/b.py line 123456",
            "Exit code 1\n7 files read\nall fine\n"
            "error: 2026-12-29 10:07:09 /c/d.py line 654321"), 1)

    def test_two_that_only_begin_alike(self):
        self.assertEqual(self.repeated(
            "Exit code 1\nerror: no rule", "Exit code 1\nerror: disk is full"), 0)

    def test_another_tool(self):
        self.assertEqual(self.numbers(
            call("a", "10:00:00", "Bash"), result("a", "10:00:01", "error: x", True),
            call("b", "10:00:02", "Glob"), result("b", "10:00:03", "error: x", True)
        ).get("repeated", 0), 0)

    def test_a_missing_file_is_the_same_only_for_the_same_file(self):
        text = "File does not exist."
        for tool, name in (("Read", "file_path"), ("Edit", "file_path"),
                           ("NotebookEdit", "notebook_path")):
            for other, count in (("/x/a", 1), ("/x/b", 0)):
                with self.subTest(tool, other=other):
                    self.assertEqual(self.repeated(
                        text, text, {name: "/x/a"}, {name: other}, tool), count)

    def test_three_times_are_two_repeats(self):
        lines = []
        for number in range(3):
            lines += [call("k%d" % number, "10:0%d:00" % number),
                      result("k%d" % number, "10:0%d:01" % number, "error: x", True)]
        self.assertEqual(self.numbers(*lines)["repeated"], 2)

    def test_a_refusal_is_never_a_repeat(self):
        text = "Permission to use Bash has been denied"
        self.assertEqual(self.repeated(text, text), 0)

    def test_a_helper_makes_the_same_mistake_first(self):
        """Its log is read later, but it was earlier."""
        self.log(call("a", "10:00:00"), result("a", "2026-12-29T10:00:01", "error: x", True))
        self.log(call("b", "2026-12-28T10:00:00"),
                 result("b", "2026-12-28T10:00:01", "error: x", True),
                 file="subagents/agent-1.jsonl")
        self.assertEqual(self.numbers()["repeated"], 1)
        self.assertNotIn("repeated", self.numbers(day="2026-12-28"))

    def test_another_chat_is_no_repeat(self):
        for chat in ("one", "two"):
            self.log(call("a", "10:00:00"), result("a", "10:00:01", "error: x", True),
                     chat=chat)
        found = self.numbers()
        self.assertEqual((found["total"], found.get("repeated", 0)), (2, 0))

    def test_a_word_of_thirty_thousand_letters_takes_no_time(self):
        for word in ("a" * 30000, "a1" * 15000, "a." * 15000):
            text = "Exit code 1\nerror: " + word
            begun = time.perf_counter()
            self.assertEqual(self.repeated(text, text), 1)
            self.assertLess(time.perf_counter() - begun, 1)


class AfterTest(ActionsTestCase):

    def test_each_word(self):
        for later, word in (
                ([], "none"),
                ([said("10:00:05")], "none"),
                ([call("b", "10:00:05", command="ls")], "other"),
                ([call("b", "10:00:05", "WebSearch"), result("b", "10:00:06")], "web"),
                ([call("b", "10:00:05", command="make", description="Again")], "same"),
                ([call("b", "10:00:05", "PowerShell", command="make")], "other"),
                ([search("b", "10:00:05"), result("b", "10:00:06", "x\n" + FOUND)], "note"),
                ([search("b", "10:00:05"), result("b", "10:00:06", FOUND_JSON)], "note"),
                ([search("b", "10:00:05"), result("b", "10:00:06", FOUND_PLANS)], "other"),
                ([call("b", "10:00:05", command="cat x"), result("b", "10:00:06", FOUND)],
                 "other"),
                ([search("b", "10:00:05")], "other")):
            with self.subTest(word, later=later):
                self.assertEqual(self.after(*later), word)

    def test_the_same_action_with_its_fields_in_another_order(self):
        found = self.numbers(
            call("a", "10:00:00", command="make", timeout=5),
            result("a", "10:00:01", "Exit code 1", True),
            call("b", "10:00:02", timeout=5, command="make"))
        self.assertEqual(found["after"], {"same": 1})

    def test_the_answers_of_searches(self):
        for text, count in (
                ("", 0), (FOUND, 1), (FOUND.replace("2 entries", "1 entry"), 1),
                ("$ x\n" + FOUND + "\n" + FOUND_JSON, 2), ("  1\t" + FOUND, 0),
                (FOUND_PLANS, 0), (FOUND_PLANS + "\n" + FOUND_JSON, 1),
                ("recall (scope=work): query='x'  -> 0 entries", 0),
                (FOUND_JSON + '\n{\n  "count": 7,\n}', 1), ('{\n  "count": 7,\n}', 0)):
            with self.subTest(text):
                self.assertEqual(len(usagefailures.searches(text)), count)

    def test_only_the_first_message_after_it(self):
        self.assertEqual(self.after(
            call("b", "10:00:05", command="ls"), result("b", "10:00:06"),
            call("c", "10:00:07"), result("c", "10:00:08", FOUND)), "other")

    def test_several_sent_together_and_the_best_word_wins(self):
        def together(*tools):
            return [call(key, "10:00:05", tool, message="m", **given)
                    for key, tool, given in tools]
        ls, web = ("b", "Bash", {"command": "ls"}), ("c", "WebFetch", {})
        again = ("d", "Bash", {"command": "make"})
        self.assertEqual(self.after(*together(ls, again)), "same")
        self.assertEqual(self.after(*together(ls, again, web)), "web")
        found = ("b", "Bash", {"command": "scripts/agentware recall x"})
        self.assertEqual(self.after(
            *together(found, again, web), result("b", "10:00:06", FOUND)), "note")

    def test_the_answer_of_the_first_stands_between_two_sent_together(self):
        self.assertEqual(self.after(
            call("b", "10:00:05", message="m", command="ls"), result("b", "10:00:06"),
            call("c", "10:00:06", "WebSearch", message="m")), "web")

    def test_what_was_sent_before_the_failure_was_known(self):
        """In the same message: before the answer, or written while it came."""
        found = self.numbers(
            call("a", "10:00:00", message="m"),
            call("b", "10:00:00", "WebSearch", message="m"),
            result("a", "10:00:01", "Exit code 1", True),
            call("c", "10:00:02", "WebSearch", message="m"),
            result("b", "10:00:03"), result("c", "10:00:03"),
            search("d", "10:00:04"), result("d", "10:00:05", FOUND))
        self.assertEqual(found["after"], {"note": 1})

    def test_a_helper_and_its_chat_have_nothing_to_do_with_each_other(self):
        self.log(call("a", "10:00:00"), result("a", "10:00:01", "Exit code 1", True))
        self.log(call("b", "10:00:02"), result("b", "10:00:03"),
                 file="subagents/agent-1.jsonl")
        self.assertEqual(self.numbers()["after"], {"none": 1})

    def test_messages_without_an_id_are_not_one_message(self):
        lines = [json.dumps(dict(json.loads(text), message=dict(
            json.loads(text)["message"], id=None))) for text in (
                call("a", "10:00:00"), call("b", "10:00:05", "WebSearch"))]
        found = self.numbers(lines[0], result("a", "10:00:01", "Exit code 1", True), lines[1])
        self.assertEqual(found["after"], {"web": 1})


class StoppedTest(ActionsTestCase):

    def test_each_word(self):
        for word, group in (
                ("rate_limit", "limit"), ("billing_error", "limit"),
                ("authentication_failed", "login"), ("oauth_org_not_allowed", "login"),
                ("cloud_credential_error", "login"), ("account_on_hold", "login"),
                ("overloaded", "network"), ("server_error", "network"),
                ("invalid_request", "other"), ("secret words", "other"), (None, "other"),
                ([], "other")):
            with self.subTest(word=word):
                self.assertEqual(self.numbers(user("Hello"), stop("10:00:00", word)),
                                 {"stoppedBy": {group: 1}})

    def test_several_in_a_row_are_one(self):
        self.assertEqual(self.numbers(
            stop("10:00:00", "rate_limit"), user("go on", "10:01:00"),
            stop("10:01:01", "rate_limit"), user("go on", "10:02:00"),
            stop("10:02:01", "overloaded"))["stoppedBy"], {"limit": 1})

    def test_an_answer_between_them_makes_two(self):
        self.assertEqual(self.numbers(
            stop("10:00:00", "rate_limit"), user("go on", "10:01:00"), said("10:01:01"),
            stop("10:02:00", "rate_limit"))["stoppedBy"], {"limit": 2})

    def test_only_with_the_mark_and_only_in_an_answer(self):
        """An `error` alone is not enough."""
        text = json.loads(stop("10:00:00", "rate_limit"))
        for odd in (dict(text, isApiErrorMessage=False), dict(text, type="system")):
            self.assertEqual(self.numbers(json.dumps(odd)), {})

    def test_a_helper_stops_at_the_same_limit(self):
        self.log(call("a", "10:00:00"), stop("10:00:02", "rate_limit"))
        self.log(stop("10:00:01", "rate_limit"), file="subagents/agent-1.jsonl")
        self.assertEqual(self.numbers()["stoppedBy"], {"limit": 1})

    def test_a_chat_with_nothing_but_a_login_error(self):
        """It has no tokens, so for the loops it is no chat."""
        self.log(user("Hello"), stop("10:00:00", "authentication_failed"))
        self.assertEqual(self.chats(), [])
        self.assertEqual(self.numbers(), {"stoppedBy": {"login": 1}})


class WhichDayTest(ActionsTestCase):

    def test_a_chat_over_midnight(self):
        self.log(call("a", "23:00:00"), result("a", "23:00:01"),
                 call("b", NEXT + "T01:00:00"), result("b", NEXT + "T01:00:01"),
                 call("c", NEXT + "T01:00:02"), result("c", NEXT + "T01:00:03"))
        self.assertEqual(self.numbers()["total"], 1)
        self.assertEqual(self.numbers(day=NEXT)["total"], 2)

    def test_the_answer_decides(self):
        self.log(call("a", "23:59:00"),
                 result("a", NEXT + "T00:00:00", "Exit code 1", True),
                 call("b", NEXT + "T00:00:05", "WebSearch"))
        self.assertEqual(self.numbers(), {})
        self.assertEqual(self.numbers(day=NEXT), {
            "total": 1, "actions": {"command": {"exit-code": 1}}, "after": {"web": 1}})

    def test_what_came_after_midnight_does_not_change_the_day(self):
        self.log(call("a", "23:59:00"), result("a", "23:59:01", "Exit code 1", True),
                 call("b", NEXT + "T00:00:00", "WebSearch"),
                 result("b", NEXT + "T00:00:06"))
        self.assertEqual(self.numbers()["after"], {"none": 1})
        self.assertEqual(self.numbers(day=NEXT), {"total": 1})

    def test_a_search_that_ended_after_midnight(self):
        self.log(call("a", "23:59:00"), result("a", "23:59:01", "Exit code 1", True),
                 search("b", "23:59:59"),
                 result("b", NEXT + "T00:00:01", FOUND))
        self.assertEqual(self.numbers()["after"], {"other": 1})

    def test_a_repeat_counts_on_the_day_of_the_second_one(self):
        self.log(call("a", "10:00:00"), result("a", "10:00:01", "error: x", True),
                 call("b", NEXT + "T10:00:00"),
                 result("b", NEXT + "T10:00:01", "error: x", True))
        self.assertNotIn("repeated", self.numbers())
        self.assertEqual(self.numbers(day=NEXT)["repeated"], 1)

    def test_a_repeat_of_yesterday_is_none_of_today(self):
        self.log(call("a", "10:00:00"), result("a", "10:00:01", "error: x", True),
                 call("b", "10:01:00"), result("b", "10:01:01", "error: x", True),
                 call("c", NEXT + "T10:00:00"), result("c", NEXT + "T10:00:01"))
        self.assertEqual(self.numbers()["repeated"], 1)
        self.assertEqual(self.numbers(day=NEXT), {"total": 1})

    def test_stops_over_midnight_count_on_the_day_of_the_first(self):
        self.log(stop("23:59:00", "rate_limit"), stop(NEXT + "T00:01:00", "rate_limit"))
        self.assertEqual(self.numbers(), {"stoppedBy": {"limit": 1}})
        self.assertEqual(self.numbers(day=NEXT), {})

    def test_from_before_the_switching_on(self):
        self.log(call("a", "09:00:00"), result("a", "09:00:01", "error: x", True),
                 stop("09:30:00", "rate_limit"),
                 call("b", "09:59:00"), result("b", "10:00:00", "error: x", True))
        self.assertEqual(self.numbers(since="10:00:00"), {
            "total": 1, "actions": {"command": {"other": 1}}, "after": {"none": 1}})


if __name__ == "__main__":
    unittest.main()
