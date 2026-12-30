"""Owning unit file for `agentware_lib.ops.metrics.usagechats` (R-MOD-06).

Which chat is a step of a loop, a review or an ordinary one, and what it used, read from
made-up logs. The prompts are the ones of the engine, never copies of them.
"""

import datetime
import json
import os
import unittest
from unittest import mock

from tests.unit.ops._usage_support import UsageHomeTestCase
from tests.unit.ops.test_sessionusage_counting import _loop_prompts

import agentware_lib.ops.metrics.metricspricing as metricspricing  # noqa: E402
import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagefailures as usagefailures  # noqa: E402
import agentware_lib.ops.reviewprompts as reviewprompts  # noqa: E402

OPUS, HAIKU = "claude-opus-5-6", "claude-haiku-5-5"
#: Git Bash writes a folder of Windows like this.
PLAN_FOLDER = "C:\\Users\\x\\memory/work/260101-demo"


def moment(text):
    """`2026-12-29T10:00:00`; without a day it is 29 December."""
    text = text if "T" in text else "2026-12-29T" + text
    return datetime.datetime.fromisoformat(text + "+00:00")


def prompts(folder=PLAN_FOLDER):
    return {name: text.replace("$DOCS_DIR", folder)
            for name, text in _loop_prompts().items()}


def reviews(effort="max"):
    cfg = {"effort": effort}
    finding = {"dimension": "correctness", "summary": "s"}
    return [
        reviewprompts._review_build_reviewer_prompt("correctness", "+x", "c", cfg),
        reviewprompts._review_build_verify_prompt(finding, "+x", cfg),
        reviewprompts._review_build_critic_prompt(["a"], "+x", "c", [finding], cfg),
        reviewprompts._review_build_fixer_prompt([finding], "+x", "c", cfg)]


def line(kind, at, **message):
    return json.dumps({"type": kind, "message": message,
                       "timestamp": at and moment(at).isoformat()})


def user(content, at="10:00:00"):
    return line("user", at, content=content)


def answer(mid, at="10:01:00", model=OPUS, new=0, saved=0, cached=0, written=0):
    """`saved` are the cache writes."""
    return line("assistant", at, id=mid, model=model, usage={
        "input_tokens": new, "cache_creation_input_tokens": saved,
        "cache_read_input_tokens": cached, "output_tokens": written})


class ChatsTestCase(UsageHomeTestCase):

    def setUp(self):
        super().setUp()
        self.kdir = os.path.join(self.base, "kb")

    def log(self, *lines, chat="one", file="main.jsonl"):
        return self.write(os.path.join(self.kdir, "logs", "sessions", chat, file),
                          "".join(text + "\n" for text in lines))

    def chats(self, since="2026-12-01T00:00:00", until="2026-12-30T00:00:00"):
        return usagechats.chats(self.kdir, moment(since), moment(until))

    def chat(self, *lines, **limits):
        """The one chat of a memory, or None if it is no chat."""
        if lines:
            self.log(*lines)
        found = self.chats(**limits)
        self.assertLessEqual(len(found), 1)
        return found[0] if found else None

    def kind(self, first):
        chat = self.chat(user(first), answer("a", new=1))
        return chat.part, chat.plan


class KindTest(ChatsTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagechats.__doc__)

    def test_each_prompt_of_the_loop(self):
        parts = {"PRE_PROMPT": "pre", "MAIN_PROMPT": "main", "PROMOTE_PROMPT": "main",
                 "POST_PROMPT": "post", "MERGE_PROMPT": None}
        self.assertEqual(set(parts), set(prompts()))
        for name, part in parts.items():
            with self.subTest(name):
                chat = self.chat(user(prompts()[name]), answer("a", new=1))
                self.assertEqual((chat.part, chat.plan),
                                 (part, part and "260101-demo"))
                self.assertEqual(chat.promotes, name == "PROMOTE_PROMPT")

    def test_each_prompt_of_the_review_with_any_word_for_the_effort(self):
        for effort in ("max", "high", "very (very) high", None):
            for text in reviews(effort):
                with self.subTest(effort=effort, text=text[130:170]):
                    self.assertEqual(self.kind(text), ("review", None))

    def test_the_name_of_the_plan_and_not_of_a_folder_before_it(self):
        for folder, plan in (
                ("/home/x/work/memory/teams/t/work/260101-demo", "260101-demo"),
                ("/kb/work/auto/260101-demo", "260101-demo"),
                ("/kb/work/auto", "auto"),
                ("/kb/work/No_date", "No_date")):
            for name in ("PRE_PROMPT", "MAIN_PROMPT", "PROMOTE_PROMPT", "POST_PROMPT"):
                with self.subTest(folder=folder, prompt=name):
                    self.assertEqual(self.kind(prompts(folder)[name])[1], plan)

    def test_the_first_plan_counts(self):
        """The person can add a text of their own to each prompt of the loop."""
        text = prompts()["MAIN_PROMPT"] + "\nLike /kb/work/260102-other/plan.md"
        self.assertEqual(self.kind(text), ("main", "260101-demo"))

    def test_a_person_who_types_the_same_first_words(self):
        for text in (
                "You are implementing the login feature. Work through tasks in my list",
                "You are implementing the login page: /kb/work/260101-demo/plan.md",
                "You are reviewing the plan for 260101-demo before implementation.",
                "Reason at max effort about this",
                "What is this?\n" + prompts()["MAIN_PROMPT"],
                "What is this?\n" + reviews()[0]):
            with self.subTest(text[:50]):
                self.assertEqual(self.kind(text), (None, None))

    def test_only_the_first_message_counts(self):
        chat = self.chat(user("Hello"), answer("a", new=1),
                         user(prompts()["MAIN_PROMPT"]))
        self.assertIsNone(chat.part)

    def test_a_first_message_in_blocks_and_one_without_text(self):
        blocks = [{"type": "image"}, "odd", {"type": "text", "text": None},
                  {"type": "text", "text": prompts()["MAIN_PROMPT"]}]
        self.assertEqual(self.kind(blocks), ("main", "260101-demo"))
        for content in (None, 7, [], [{"type": "image"}]):
            with self.subTest(content=content):
                self.assertEqual(self.kind(content), (None, None))

    def test_a_first_message_that_is_damaged(self):
        for first in ('{"type": "user", "message": "text"}', '{"type": "user"}'):
            with self.subTest(first):
                chat = self.chat(first, answer("a", new=1))
                self.assertEqual((chat.part, chat.plan), (None, None))


class WhichChatsTest(ChatsTestCase):

    def test_no_logs_at_all(self):
        self.assertEqual(self.chats(), [])

    def test_a_folder_without_the_log_of_a_chat(self):
        self.log(answer("a", new=1), file="live.jsonl")
        self.log(answer("b", new=1), file="subagents/agent-1.jsonl")
        self.write(os.path.join(self.kdir, "logs", "sessions", "note.txt"), "x")
        self.assertEqual(self.chats(), [])

    def test_a_chat_without_tokens_is_no_chat(self):
        """At the limit the CLI writes an answer of its own."""
        self.assertIsNone(self.chat(user("Hello")))
        self.assertIsNone(self.chat(user("Hello"), answer("a", model="<synthetic>")))
        self.assertIsNone(self.chat(user("Hello"), line(
            "assistant", "10:01:00", id="a", model=OPUS)))

    def test_a_chat_without_any_time_belongs_nowhere(self):
        self.assertIsNone(self.chat(user("Hello", None), answer("a", None, new=1)))

    def test_an_answer_without_a_time_counts(self):
        chat = self.chat(user("Hello"), answer("a", None, new=1))
        self.assertEqual((chat.tokens[OPUS]["new"], chat.times),
                         (1, [moment("10:00:00")]))

    def test_the_times_are_in_order(self):
        """A helper works while the chat goes on."""
        self.log(user("Hello", "10:00:00"), answer("a", "10:09:00", new=1))
        self.log(answer("b", "10:05:00", new=1), file="subagents/agent-1.jsonl")
        self.assertEqual(self.chat().times, [
            moment("10:00:00"), moment("10:05:00"), moment("10:09:00")])

    def test_damaged_lines_are_skipped(self):
        for bad in ("{broken", "[1]", "7", "", '{"type": "assistant", "message": 7}',
                    '{"type": "assistant", "timestamp": "2026-12-29T10:00:30"}',
                    '{"type": "user", "timestamp": 7}'):
            with self.subTest(bad):
                chat = self.chat(user("Hello"), bad, answer("a", new=5))
                self.assertEqual(chat.tokens[OPUS]["new"], 5)
                self.assertEqual(chat.times, [moment("10:00:00"), moment("10:01:00")])

    def test_the_holes_around_damaged_lines(self):
        """From the last whole line before to the first one after; at the end of a log until
        it was written."""
        written = moment("12:00:00")
        good = [user("x", "10:0%d:00" % minute) for minute in range(4)]
        at = [moment("10:0%d:00" % minute) for minute in range(4)]
        for lines, holes in (
                (good, []),
                ([good[0], "", good[1]], []),
                ([good[0], "{", good[1]], [(at[0], at[1])]),
                (["{", good[1]], [(at[1], at[1])]),
                ([good[0], "{", "7", good[1], good[2], "{"],
                 [(at[0], at[1]), (at[2], written)]),
                ([good[0], "{", line("user", None, content="no time"), good[3]],
                 [(at[0], at[3])]),
                ([good[3], "{", good[0]], [(at[0], at[3])]),
                (["{"], [(written, written)]),
                ([], [(written, written)])):
            path = self.log(*lines)
            os.utime(path, (written.timestamp(),) * 2)
            found = []
            for whole, _moment in usagechats.without_damaged(path, found):
                self.assertIsInstance(whole, dict)
            self.assertEqual(found, holes, lines)

    def test_the_times_that_can_be_right(self):
        for text, wanted in (
                ("2026-12-29T10:00:00Z", moment("10:00:00")),
                ("2026-12-29T10:00:00.000Z", moment("10:00:00")),
                ("2026-12-29T15:30:00+05:30", moment("10:00:00")),
                ("2020-01-01T00:00:00Z", moment("2020-01-01T00:00:00")),
                ("2019-12-31T23:59:59Z", None), ("2100-01-01T00:00:00Z", None),
                ("0001-01-01T00:00:00+14:00", None), ("9999-12-31T23:59:59-12:00", None),
                ("2026-12-29T10:00:00", None), ("", None), (None, None), (7, None),
                (["x"], None)):
            self.assertEqual(usagechats.moment_of(text), wanted, text)

    def test_bytes_that_are_no_text_are_skipped(self):
        path = self.log(user("Hello"), answer("a", new=5))
        with open(path, "ab") as f:
            f.write(b'{"type": "\xff"}\n')
        self.assertEqual(self.chat().tokens[OPUS]["new"], 5)

    def test_the_chats_stand_in_the_order_of_their_beginning(self):
        self.log(user("Hello", "12:00:00"), answer("a", "12:01:00", new=1), chat="a")
        self.log(user("Hello", "11:00:00"), answer("b", "11:01:00", new=2), chat="b")
        self.assertEqual([chat.tokens[OPUS]["new"] for chat in self.chats()], [2, 1])

    def test_logs_that_were_last_written_before_the_time_are_not_read(self):
        path = self.log(user("Hello"), answer("a", new=1))
        for since, count in (("10:01:00", 1), ("10:01:01", 0)):
            with self.subTest(since):
                os.utime(path, (moment("10:01:00").timestamp(),) * 2)
                self.assertEqual(len(self.chats(since=since)), count)

    def test_what_came_later_is_not_counted(self):
        """The same summary, made before and after somebody went on with the chat."""
        self.log(user("Hello", "23:58:00"), answer("a", "23:59:59", new=1),
                 answer("b", "2026-12-30T00:00:00", HAIKU, new=2),
                 answer("c", "2026-12-30T00:00:01", HAIKU, new=4))
        chat = self.chat()
        self.assertEqual((chat.model, set(chat.tokens), chat.tokens[OPUS]["new"]),
                         (OPUS, {OPUS}, 1))
        # Whether it was over by then has to be seen.
        self.assertEqual(chat.times[-1], moment("2026-12-30T00:00:01"))
        self.assertIsNone(self.chat(until="23:59:59"))


class TokensTest(ChatsTestCase):

    def test_the_three_sums(self):
        chat = self.chat(user("Hello"), answer("a", new=1, saved=20, cached=300, written=4000),
                         answer("b", new=1, saved=10, cached=100, written=1000))
        self.assertEqual(chat.tokens,
                         {OPUS: {"new": 32, "cached": 400, "written": 5000}})

    def test_a_message_in_several_lines_counts_once_and_the_last_line_wins(self):
        chat = self.chat(user("Hello"), answer("a", new=10, written=1),
                         answer("b", new=100), answer("a", new=10, written=7))
        self.assertEqual(chat.tokens, {OPUS: {"new": 110, "cached": 0, "written": 7}})

    def test_helpers_and_helpers_of_helpers(self):
        self.log(user("Hello"), answer("a", new=1))
        self.log(user("Look", "10:02:00"), answer("b", "10:03:00", new=10),
                 answer("a", new=1),  # a helper can begin with a copy of the chat
                 file="subagents/agent-1.jsonl")
        self.log(answer("c", "10:04:00", new=100),
                 file="subagents/workflows/w/agent-2.jsonl")
        self.log(answer("d", new=1000), file="subagents/agent-1.txt")
        chat = self.chat()
        self.assertEqual(chat.tokens[OPUS]["new"], 111)
        self.assertEqual(chat.times[-1], moment("10:04:00"))

    def test_the_first_message_of_a_helper_says_nothing_about_the_chat(self):
        self.log(answer("a", new=1))
        self.log(user(prompts()["MAIN_PROMPT"]), file="subagents/agent-1.jsonl")
        self.assertIsNone(self.chat().part)

    def test_the_model_is_the_one_with_the_most_messages_in_the_main_chat(self):
        self.log(user("Hello"), answer("a", model=HAIKU, new=900),
                 answer("b", new=1), answer("c", new=1),
                 *[answer("s%d" % n, model="<synthetic>") for n in range(5)])
        self.log(*[answer("h%d" % n, model=HAIKU, new=1) for n in range(9)],
                 file="subagents/agent-1.jsonl")
        chat = self.chat()
        self.assertEqual(chat.model, OPUS)
        self.assertEqual({model: tokens["new"] for model, tokens in chat.tokens.items()},
                         {OPUS: 2, HAIKU: 909})

    def test_lines_are_not_messages(self):
        chat = self.chat(user("Hello"), *[answer("a", model=HAIKU, new=1)] * 5,
                         answer("b", new=1), answer("c", new=1))
        self.assertEqual(chat.model, OPUS)

    def test_a_chat_in_which_only_a_helper_answered(self):
        self.log(user("Hello"))
        self.log(answer("a", new=3), file="subagents/agent-1.jsonl")
        chat = self.chat()
        self.assertEqual((chat.model, chat.start_text), (None, None))
        self.assertEqual(chat.tokens[OPUS]["new"], 3)

    def test_the_names_of_models(self):
        for model, name in ((OPUS, OPUS), (OPUS + "[1m]", OPUS),
                            ("claude-haiku-4-5-20251001", "claude-haiku-4-5"),
                            ("claude-opus-5-7", "other"), ("our-secret-model", "other"),
                            ("", "other"), (None, "other"), (7, "other"),
                            ("default", "other")):
            with self.subTest(model=model):
                chat = self.chat(user("Hello"), answer("a", model=model, new=1))
                self.assertEqual((chat.model, set(chat.tokens)), (name, {name}))

    def test_versions_of_one_model_are_added(self):
        chat = self.chat(user("Hello"), answer("a", new=1),
                         answer("b", model=OPUS + "[1m]", new=2))
        self.assertEqual(chat.tokens[OPUS]["new"], 3)

    def test_the_price_table_gives_the_names(self):
        self.assertIn(OPUS, metricspricing._DEFAULT_PRICES)

    def test_a_large_message_is_believed_and_an_impossible_one_not(self):
        for cached, found in ((99999999, 99999999), (100000000, 0)):
            chat = self.chat(user("Hello"), answer("a", new=1),
                             answer("b", "10:02:00", cached=cached))
            self.assertEqual(chat.tokens[OPUS]["cached"], found)

    def test_the_start_text(self):
        """The input side of the first answer that has tokens."""
        chat = self.chat(user("Hello"), answer("z", model="<synthetic>"),
                         line("assistant", "10:01:00", id="y", model=OPUS),
                         answer("a", new=1, saved=20, cached=300, written=4000),
                         answer("b", new=9999))
        self.assertEqual(chat.start_text, 321)

    def test_the_start_text_is_the_one_of_the_main_chat(self):
        self.log(user("Hello"), answer("a", new=5))
        self.log(answer("b", "10:00:01", new=7), file="subagents/agent-1.jsonl")
        self.assertEqual(self.chat().start_text, 5)


class LookBackTest(ChatsTestCase):
    """Older chats, of which only those are read in whose files a name stands."""

    def older(self, chat, written, *files):
        """A chat last written at `written`; each file is (its name, a word in it)."""
        for name, word in files:
            self.log(user(word, written), chat=chat, file=name)
        path = os.path.join(self.kdir, "logs", "sessions", chat, "main.jsonl")
        if os.path.exists(path):
            os.utime(path, (moment(written).timestamp(),) * 2)

    def looked(self, *names, begin="2026-12-10T00:00:00", end="2026-12-20T00:00:00"):
        """(the chats that were read, the logs that were read) for these names."""
        collector = usagefailures.Collector()
        with mock.patch.object(usagechats, "log_lines", wraps=usagechats.log_lines) as read:
            usagechats.look_back(self.kdir, moment(begin), moment(end), set(names),
                                 moment("2026-12-30T00:00:00"), collector)
        logs = [os.path.relpath(call.args[0], os.path.join(self.kdir, "logs", "sessions"))
                .replace("\\", "/") for call in read.call_args_list]
        return [chat.folder for chat in collector.chats], logs

    def test_only_chats_of_that_time(self):
        for chat, written in (("before", "2026-12-09T23:59:59"), ("a", "2026-12-10T00:00:00"),
                              ("b", "2026-12-19T23:59:59"), ("walk", "2026-12-20T00:00:00")):
            self.older(chat, written, ("main.jsonl", "see x.md"))
        self.assertEqual(self.looked("x.md"),
                         (["a", "b"], ["a/main.jsonl", "b/main.jsonl"]))

    def test_only_chats_with_one_of_the_names(self):
        at = "2026-12-15T10:00:00"
        self.older("a", at, ("main.jsonl", "C:\\kb\\learnings\\x.md"))
        self.older("b", at, ("main.jsonl", "nothing"))
        self.older("c", at, ("main.jsonl", "nothing"), ("subagents/h.jsonl", "y.md"))
        self.assertEqual(self.looked("x.md", "y.md"), (
            ["a", "c"], ["a/main.jsonl", "c/main.jsonl", "c/subagents/h.jsonl"]))
        self.assertEqual(self.looked("z.md"), ([], []))

    def test_no_logs_and_a_chat_that_died_before_its_log_was_copied(self):
        self.assertEqual(self.looked("x.md"), ([], []))
        self.older("a", "2026-12-15T10:00:00", ("subagents/h.jsonl", "x.md"))
        self.assertEqual(self.looked("x.md"), ([], []))

    def test_both_chats_have_the_name_of_the_folder(self):
        self.log(user("Hello"), answer("a", new=1), chat="some-name")
        collector = usagefailures.Collector()
        [chat] = usagechats.chats(self.kdir, moment("2026-12-01T00:00:00"),
                                  moment("2026-12-30T00:00:00"), collector)
        self.assertEqual((chat.folder, collector.chats[0].folder), ("some-name",) * 2)


if __name__ == "__main__":
    unittest.main()
