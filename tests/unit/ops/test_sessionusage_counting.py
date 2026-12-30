"""MessageCountingTest, SubagentCountingTest, PriceSplitTest, LoopLabelTest — the COUNTING half of the
`agentware_lib.ops.sessionparse.sessionusage` owning suite.

Split by ADDITION from `test_sessionusage.py`, which is near the 600-line
`tests/**` cap. The seam is the module's own two obligations: the file it left
behind asserts what each fold does with ONE line, and this one asserts how many
times a MESSAGE that stands in several lines counts. Ownership is unaffected: a
module is owned by exactly one file, and that file is still
`test_sessionusage.py`.

The transcript writes one line for each content block of a message, and every one
of those lines repeats the usage of the whole message. So:

  ONCE      — usage and the turn count once for each message id.
  LAST      — if a later line of the same id has other numbers, the later one
              counts, for the peak too, also when it is the smaller one. A number
              that the later line leaves out stays.
  NO-ID     — a line without a usable id is a message of its own.
  EVERY     — what a line CARRIES (tool calls, edits, the promise) is still read
              from every line, because each line holds another part.
  PER-FILE  — a subagent's file is counted on its own.
  SPLIT     — what has another price (cache writes for one hour, prompts above
              100,000 tokens) is sorted out for each message, stays a PART of the
              four counts, and survives when files are put together.
  LABEL     — a chat is a step of the loop only if its FIRST message says so; what
              stands before or after that message labels nothing.

Hermetic: tempdirs and made-up transcripts; no CLI, no network, stdlib only.
"""

from tests._paths import TESTS_DIR

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = TESTS_DIR
REPO = os.path.dirname(HERE)
if os.path.join(REPO, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "scripts"))

from agentware_lib.ops.metrics.metricspricing import (  # noqa: E402
    _DEFAULT_PRICES, apply_pricing)
from agentware_lib.ops.sessionparse.sessionread import parse_session  # noqa: E402
from agentware_lib.ops.sessionparse.sessionusage import (  # noqa: E402
    aggregate_jsonl)


def _usage(inp=0, out=0, write=0, read=0):
    return {"input_tokens": inp, "output_tokens": out,
            "cache_creation_input_tokens": write,
            "cache_read_input_tokens": read}


def _line(mid=None, usage=None, model="claude-x", content=None):
    """One assistant line; `mid=None` leaves the id out."""
    message = {"model": model, "content": content or []}
    if mid is not None:
        message["id"] = mid
    if usage is not None:
        message["usage"] = usage
    return json.dumps({"type": "assistant", "message": message})


def _tool(name, **inp):
    return [{"type": "tool_use", "name": name, "input": inp}]


class _TranscriptCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="aw_count_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _write(self, lines, *parts):
        path = os.path.join(self.dir, *(parts or ("t.jsonl",)))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        return path

    def _agg(self, *lines):
        return aggregate_jsonl(self._write(lines))


class MessageCountingTest(_TranscriptCase):
    def test_three_lines_of_one_message_count_once(self):
        """ONCE: tokens, tokens for each model, peak and turns alike."""
        one = _usage(10, 5, 20, 70)
        agg = self._agg(*[_line("msg_a", one)] * 3)
        self.assertEqual(agg["usage"], one)
        self.assertEqual(agg["models"], {"claude-x": one})
        self.assertEqual(agg["peak_input_tokens"], 100)
        self.assertEqual(agg["turns"], 1)
        self.assertEqual(agg["lines"], 3)

    def test_two_ids_count_twice(self):
        agg = self._agg(_line("msg_a", _usage(10, 5)),
                        _line("msg_b", _usage(10, 5)))
        self.assertEqual(agg["usage"], _usage(20, 10))
        self.assertEqual(agg["turns"], 2)

    def test_the_lines_of_two_messages_may_be_mixed(self):
        """An id is remembered for the whole file, not only from line to line."""
        agg = self._agg(_line("msg_a", _usage(1)), _line("msg_b", _usage(10)),
                        _line("msg_a", _usage(1)), _line("msg_b", _usage(10)))
        self.assertEqual(agg["usage"], _usage(11))
        self.assertEqual(agg["turns"], 2)

    def test_a_later_line_with_other_numbers_wins(self):
        agg = self._agg(_line("msg_a", _usage(10, 1)),
                        _line("msg_a", _usage(12, 40)))
        self.assertEqual(agg["usage"], _usage(12, 40))
        self.assertEqual(agg["models"]["claude-x"], _usage(12, 40))
        self.assertEqual(agg["peak_input_tokens"], 12)

    def test_a_smaller_later_line_lowers_the_peak_again(self):
        """LAST: adding at once and taking back later would leave 500 here."""
        agg = self._agg(_line("msg_a", _usage(500)),
                        _line("msg_a", _usage(80)),
                        _line("msg_b", _usage(90)))
        self.assertEqual(agg["peak_input_tokens"], 90)
        self.assertEqual(agg["usage"], _usage(170))

    def test_a_later_line_names_the_model_too(self):
        """The earlier model must not stay behind with a second share."""
        agg = self._agg(_line("msg_a", _usage(10), model="claude-old"),
                        _line("msg_a", _usage(10), model="claude-new"))
        self.assertEqual(agg["models"], {"claude-new": _usage(10)})

    def test_a_later_line_without_usage_does_not_erase_it(self):
        agg = self._agg(_line("msg_a", _usage(10, 5)), _line("msg_a"))
        self.assertEqual(agg["usage"], _usage(10, 5))
        self.assertEqual(agg["turns"], 1)

    def test_a_later_line_replaces_only_the_numbers_it_has(self):
        first = _usage(100, 1, 20, 30)
        for later in ({}, {k: None for k in first}):
            with self.subTest(later=later):
                agg = self._agg(_line("msg_a", first), _line("msg_a", later))
                self.assertEqual(agg["usage"], first)
        agg = self._agg(_line("msg_a", first),
                        _line("msg_a", {"output_tokens": 50}, model=None))
        self.assertEqual(agg["models"], {"claude-x": _usage(100, 50, 20, 30)})
        self.assertEqual(agg["peak_input_tokens"], 150)

    def test_a_number_without_end_is_not_a_count(self):
        """`json` reads 1e999, Infinity and NaN; one such line must not end the
        report for every session."""
        for bad in (float("inf"), float("-inf"), float("nan")):
            usage = dict(_usage(5, 1, 9), cache_creation={
                "ephemeral_1h_input_tokens": bad})
            with self.subTest(bad=bad):
                agg = self._agg(_line("msg_a", usage),
                                _line("msg_b", dict(_usage(0, 2), input_tokens=bad)))
                self.assertEqual(agg["usage"], _usage(5, 3, 9))

    def test_a_line_without_a_usable_id_counts_as_its_own_message(self):
        """NO-ID: absent, empty or not a string; none of them is one message."""
        for mid in (None, "", 7, ["msg_a"]):
            with self.subTest(mid=mid):
                agg = self._agg(*[_line(mid, _usage(10, 5))] * 2)
                self.assertEqual(agg["usage"], _usage(20, 10))
                self.assertEqual(agg["turns"], 2)

    def test_lines_with_and_without_an_id_add_up(self):
        agg = self._agg(_line(None, _usage(1)), _line("msg_a", _usage(10)),
                        _line("msg_a", _usage(10)), _line(None, _usage(100)))
        self.assertEqual(agg["usage"], _usage(111))
        self.assertEqual(agg["turns"], 3)

    def test_each_model_gets_only_its_own_messages(self):
        agg = self._agg(_line("msg_a", _usage(10), model="m1"),
                        _line("msg_a", _usage(10), model="m1"),
                        _line("msg_b", _usage(7), model="m2"))
        self.assertEqual(agg["models"], {"m1": _usage(10), "m2": _usage(7)})

    def test_every_line_still_gives_its_own_part_of_the_message(self):
        """EVERY: one usage, two tool calls, one edit and the promise."""
        one = _usage(10, 5)
        agg = self._agg(
            _line("msg_a", one, content=_tool("Bash", command="ls")),
            _line("msg_a", one, content=_tool("Edit", file_path="/repo/a.py")),
            _line("msg_a", one, content=[
                {"type": "text", "text": "<promise>DONE</promise>"}]))
        self.assertEqual(agg["usage"], one)
        self.assertEqual(agg["turns"], 1)
        self.assertEqual(agg["tool_calls"], 2)
        self.assertEqual(agg["tools"], {"Bash": 1, "Edit": 1})
        self.assertEqual(agg["code_edits"], 1)
        self.assertIs(agg["promise_emitted"], True)


class SubagentCountingTest(_TranscriptCase):
    def test_a_subagents_file_is_counted_on_its_own(self):
        """PER-FILE: the same id in two files is two messages, and the lines of
        each file still count once."""
        self._write([_line("msg_a", _usage(10, 1))] * 2, "s", "main.jsonl")
        self._write([_line("msg_a", _usage(30, 2))] * 3,
                    "s", "subagents", "agent-1.jsonl")
        row = parse_session(os.path.join(self.dir, "s"))
        self.assertEqual(row["turns"], 2)
        self.assertEqual(row["main_turns"], 1)
        self.assertEqual(row["subagent_turns"], 1)
        self.assertEqual(row["tokens"], _usage(40, 3))
        self.assertEqual(row["models"], {"claude-x": _usage(40, 3)})
        self.assertEqual(row["peak_input_tokens"], 30)


def _hour(usage, one_hour):
    """The same usage with the split of its cache writes, as the log has it."""
    return dict(usage, cache_creation={
        "ephemeral_1h_input_tokens": one_hour,
        "ephemeral_5m_input_tokens":
            usage["cache_creation_input_tokens"] - one_hour})


class PriceSplitTest(_TranscriptCase):
    def _split(self, *usages):
        agg = self._agg(*[_line("msg_%d" % n, u) for n, u in enumerate(usages)])
        return agg["models"]["claude-x"].get("price_split")

    def test_nothing_special_leaves_no_field(self):
        self.assertIsNone(self._split(_usage(1, 2, 3, 4),
                                      _hour(_usage(1, 2, 3, 4), 0)))

    def test_one_hour_writes_add_up_over_the_messages(self):
        self.assertEqual(self._split(_hour(_usage(write=10), 4),
                                     _hour(_usage(write=10), 10)),
                         {"cache_1h": 14})

    def test_one_message_over_three_lines_is_split_once(self):
        agg = self._agg(*[_line("msg_a", _hour(_usage(write=10), 4))] * 3)
        self.assertEqual(agg["models"]["claude-x"]["price_split"],
                         {"cache_1h": 4})
        self.assertEqual(agg["usage"], _usage(write=10))

    def test_exactly_100000_prompt_tokens_is_not_long(self):
        self.assertIsNone(self._split(_usage(20_000, 9_999, 30_000, 50_000)))

    def test_cache_writes_and_reads_make_a_prompt_long(self):
        self.assertEqual(
            self._split(_usage(20_001, 7, 30_000, 50_000), _usage(5, 5)),
            {"long_input_tokens": 20_001, "long_output_tokens": 7,
             "long_cache_creation_input_tokens": 30_000,
             "long_cache_read_input_tokens": 50_000})

    def test_long_is_one_message_never_a_sum_of_several(self):
        self.assertIsNone(self._split(_usage(60_000), _usage(60_000)))

    def test_a_split_that_makes_no_sense_is_not_believed(self):
        """More one-hour tokens than cache writes would price what is not there."""
        self.assertEqual(self._split(_hour(_usage(write=10), 99)),
                         {"cache_1h": 10})
        for odd in ("x", None, [1], {"ephemeral_1h_input_tokens": "5"},
                    {"ephemeral_1h_input_tokens": -5}):
            with self.subTest(odd=odd):
                self.assertIsNone(
                    self._split(dict(_usage(write=10), cache_creation=odd)))

    def test_a_chat_and_its_subagent_are_priced_together(self):
        """Both modules together: log lines in, dollars out."""
        haiku = "claude-haiku-5-5"
        self._write([
            _line("msg_a", _hour(_usage(0, 0, 100_000), 40_000), model=haiku),
            _line("msg_b", _hour(_usage(100_000, 1_000, 100_000), 100_000),
                  model=haiku)], "s", "main.jsonl")
        self._write([
            _line("msg_c", _hour(_usage(0, 0, 50_000), 50_000), model=haiku),
            _line("msg_d", _usage(200_000), model=haiku)],
            "s", "subagents", "agent-1.jsonl")
        row = parse_session(os.path.join(self.dir, "s"))
        four = _usage(300_000, 1_000, 250_000)
        self.assertEqual(row["models"][haiku]["price_split"], {
            "cache_1h": 190_000, "long_input_tokens": 300_000,
            "long_output_tokens": 1_000,
            "long_cache_creation_input_tokens": 100_000,
            "long_cache_1h": 100_000})
        self.assertEqual(row["tokens"], four)
        agg = {"tokens": dict(four)}
        apply_pricing([row], agg, _DEFAULT_PRICES)
        # Normal: 60,000 at 0.125 and 90,000 at 0.20. Long: 300,000 at 0.50,
        # 1,000 at 2.50 and 100,000 at 1.
        self.assertAlmostEqual(row["cost_usd"], 0.0075 + 0.018 + 0.15
                               + 0.0025 + 0.1)
        self.assertEqual(row["models"][haiku]["tokens"], four)
        self.assertEqual(agg["by_model"][haiku]["tokens"], four)
        self.assertEqual(agg["unpriced_models"], [])


def _user(content):
    return json.dumps({"type": "user", "message": {"content": content}})


def _hook(text):
    """What a start hook printed; it stands before the first message."""
    return json.dumps({"type": "attachment", "attachment": {
        "type": "hook_success", "stdout": text}})


def _loop_prompts():
    """name -> the prompt as the loop sends it, read out of the loop's own files.

    Read as text and never copied here, so that a changed prompt fails this suite
    instead of taking the label away from every new chat without a word.
    """
    prompts = {}
    for name in ("prompts.sh", "prompts-post.sh"):
        with open(os.path.join(REPO, "scripts", "loop", name),
                  encoding="utf-8") as f:
            for var, text in re.findall(r'^([A-Z]+_PROMPT)="([^"]*)', f.read(),
                                        re.M):
                prompts[var] = text.replace("$FEATURE_NAME", "260101-demo")
    return prompts


class LoopLabelTest(_TranscriptCase):
    MARKER = "AGENTWARE_STAGE=loop-main"
    STAGES = {"PRE_PROMPT": "loop-pre", "MAIN_PROMPT": "loop-main",
              "PROMOTE_PROMPT": "loop-main", "POST_PROMPT": "loop-post"}

    def _stage(self, *lines):
        return self._agg(*lines)["loop_stage"]

    def test_each_prompt_of_the_loop_gives_its_label(self):
        prompts = _loop_prompts()
        for var, stage in self.STAGES.items():
            with self.subTest(prompt=var):
                self.assertIn("260101-demo", prompts[var].splitlines()[0])
                self.assertEqual(self._stage(_user(prompts[var])), stage)

    def test_every_prompt_of_the_loop_is_known_here(self):
        """A new prompt needs a decision: a label, or none."""
        self.assertEqual(set(_loop_prompts()), set(self.STAGES))

    def test_the_merge_prompt_is_not_a_step(self):
        """The loop sends it no more, and older transcripts begin with it."""
        self.assertIsNone(self._stage(_user(
            "A knowledge-base git rebase has PAUSED on a same-entry prose\n"
            "conflict: the SAME knowledge entry was edited two different ways and git could not\n"
            "merge it automatically.")))

    def test_the_marker_at_the_beginning_gives_the_label(self):
        for stage in ("loop-pre", "loop-main", "loop-post"):
            with self.subTest(stage=stage):
                self.assertEqual(self._stage(
                    _user("AGENTWARE_STAGE=%s work/260101-demo" % stage)), stage)

    def test_a_later_quote_gives_no_label(self):
        prompt = _loop_prompts()["MAIN_PROMPT"]
        tool_result = [{"type": "tool_result", "content": self.MARKER}]
        self.assertIsNone(self._stage(
            _user("What is new?"),
            _line("msg_a", content=[{"type": "text", "text": self.MARKER}]),
            _user(self.MARKER), _user(prompt), _user(tool_result),
            "{broken " + self.MARKER))

    def test_a_quote_inside_the_first_message_gives_no_label(self):
        """The review step sends a whole diff, and a diff may quote anything."""
        prompt = _loop_prompts()["PRE_PROMPT"]
        for text in ("Review this diff:\n+" + self.MARKER,
                     "What does this do?\n" + prompt):
            with self.subTest(text=text[:20]):
                self.assertIsNone(self._stage(_user(text)))

    def test_the_output_of_the_start_hook_gives_no_label(self):
        """It holds the notes of the team, and a note may quote the marker."""
        for quote in (self.MARKER, _loop_prompts()["PRE_PROMPT"]):
            with self.subTest(quote=quote[:20]):
                self.assertIsNone(self._stage(_hook(quote), _user("Hello")))
        self.assertEqual(self._stage(
            _hook(self.MARKER), _user(_loop_prompts()["POST_PROMPT"])),
            "loop-post")

    def test_a_person_may_begin_with_similar_words(self):
        for text in ("You are implementing the login page",
                     "You are implementing the login feature. Be quick.",
                     "You are reviewing the plan for tomorrow",
                     "You are assessing the completed implementation of the "
                     "login page.",
                     "You are assessing the completed implementation of "
                     "AuthService. Tell me what you think",
                     "You are reviewing the plan for checkout before "
                     "implementation starts tomorrow",
                     "You are reviewing the plan for the login page before "
                     "implementation.",
                     "All implementation tasks for today are complete",
                     "All implementation tasks for today are complete, but the "
                     "tests fail"):
            with self.subTest(text=text):
                self.assertIsNone(self._stage(_user(text)))

    def test_a_first_message_made_of_text_blocks_works(self):
        blocks = [{"type": "image"}, "odd", {"type": "text", "text": None},
                  {"type": "text", "text": _loop_prompts()["MAIN_PROMPT"]},
                  {"type": "text", "text": "more"}]
        self.assertEqual(self._stage(_user(blocks)), "loop-main")

    def test_a_first_message_without_text_is_still_the_first(self):
        for content in (None, 7, [], [{"type": "image"}]):
            with self.subTest(content=content):
                self.assertIsNone(self._stage(_user(content),
                                              _user(self.MARKER)))
        self.assertIsNone(self._stage(json.dumps({"type": "user"}),
                                      _user(self.MARKER)))

    def test_a_broken_line_counts_until_the_first_message(self):
        broken = "{broken " + self.MARKER
        self.assertEqual(self._stage(broken, _user("Hello")), "loop-main")
        self.assertIsNone(self._stage(_user("Hello"), broken))
        self.assertEqual(self._stage(
            broken, _user(_loop_prompts()["POST_PROMPT"])), "loop-post")


if __name__ == "__main__":
    unittest.main()
