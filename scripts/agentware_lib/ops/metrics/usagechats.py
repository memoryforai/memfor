"""agentware_lib.ops.metrics.usagechats — which chat is what, and what it used (layer: ops).

Owns: chats(), which reads the logs of the chats of a memory and says of each one: a step
of a loop (with its part and the name of the plan), an agent of the review or an ordinary
chat; its times, its model, its tokens and the size of its start text; under which names
models are counted; log_files() and log_lines(), the walk through the files of one chat;
text_of(), the text of a message or an answer; handing each line on to a collector, so
that the large logs are read once; look_back(), which reads of the older chats only those in
whose files a name stands.
Does NOT own: how the prompts of the loop begin and how one message is remembered
(ops.sessionparse); the words of the review (ops.reviewprompts); the names of the models
(the sibling metricspricing); to which run a chat belongs, and the numbers of a day (the
siblings usageloops and usageday); what a collector keeps (the sibling usagefailures);
whether an older chat is needed at all (the siblings usagejoined and usageday).
Layer deps: ops.sessionparse, ops.reviewprompts and the sibling metricspricing, same
layer; nothing upward.
Fan-in: 6 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It only reads. A Chat holds the names of a plan and a folder, so it is never part of a
summary itself.
"""

import collections
import json
import os
import re

import agentware_lib.ops.metrics.metricspricing as metricspricing
import agentware_lib.ops.reviewprompts as reviewprompts
import agentware_lib.ops.sessionparse as sessionparse
import agentware_lib.ops.sessionparse.sessionusage as sessionusage

#: A model without a price of its own. Its name may be private.
OTHER = "other"

REVIEW = "review"

#: `part` is pre, main, post, REVIEW or None for an ordinary chat, and `plan` the name as
#: it stands in the prompt of the loop. `promotes`: it was only to promote learnings.
#: `times` are those of all lines, sorted, helpers included. `tokens` is {model: {new,
#: cached, written}}. `model` and `start_text` are None if only helpers answered. `folder`
#: is the name of its folder: the same chat has it in a collector too.
Chat = collections.namedtuple(
    "Chat", "part promotes plan times model tokens start_text folder", defaults=(None,))

#: Every prompt of the loop names a file of its plan; the first one is it. The memory
#: itself may lie in a folder `work/`, so the file has to follow the name.
_PLAN = re.compile(r"work/(?:auto/)?([a-zA-Z0-9_-]+)/(?:plan|worklog)\.md")
_PROMOTE = "All implementation tasks for "


# --- the files of one chat ---------------------------------------------------
def log_files(folder):
    """The logs of the chat in `folder`: its own first, then those of its helpers."""
    helpers = [os.path.join(base, name)
               for base, _folders, names in os.walk(os.path.join(folder, "subagents"))
               for name in names if name.endswith(".jsonl")]
    return [os.path.join(folder, "main.jsonl")] + sorted(helpers)


def log_lines(path):
    """(line, its time or None) for each line that is not damaged. OSError if there is
    no such file."""
    with open(path, "rb") as f:
        for raw in f:
            try:
                line = json.loads(raw)
                moment = sessionparse._parse_iso(line.get("timestamp"))
            except (ValueError, AttributeError):
                continue
            yield line, moment if moment is not None and moment.tzinfo else None


# --- what it is --------------------------------------------------------------
def _review_opening():
    """The sentence every prompt of the review begins with, for any word of effort."""
    before, after = reviewprompts._review_effort_preamble({"effort": "\n"}).split("\n")
    return re.compile(re.escape(before) + ".+?" + re.escape(after))


_REVIEW_OPENING = _review_opening()


def text_of(message):
    """The text of a message or an answer, whether it is one string or stands in blocks."""
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        content = "\n".join(block["text"] for block in content if isinstance(block, dict)
                            and isinstance(block.get("text"), str))
    return content if isinstance(content, str) else ""


def _kind(text):
    """(part, promotes, plan) of a chat that begins with `text`."""
    if _REVIEW_OPENING.match(text):
        return REVIEW, False, None
    label = sessionusage._first_message_stage({"message": {"content": text}})
    plan = _PLAN.search(text)
    if label is None or plan is None:  # a person can type the same first words
        return None, False, None
    return label[len("loop-"):], text.startswith(_PROMOTE), plan.group(1)


# --- what it used ------------------------------------------------------------
def _model_name(model):
    """The row of the BUILT-IN price table: a price file can hold private names."""
    prices = metricspricing._DEFAULT_PRICES
    if not isinstance(model, str) or metricspricing._is_unpriced(model, prices):
        return OTHER
    return metricspricing._price_key(model, prices)


def _used(messages):
    """[(model, tokens)] of the messages that have tokens, in their order."""
    found = []
    for message in messages:
        count = {key: sessionusage._usage_int(message.get("usage") or {}, key) or 0
                 for key in sessionusage._USAGE_KEYS}
        if any(count.values()):
            found.append((_model_name(message.get("model")), {
                "new": count["input_tokens"] + count["cache_creation_input_tokens"],
                "cached": count["cache_read_input_tokens"],
                "written": count["output_tokens"]}))
    return found


def _add_up(used):
    """{model: tokens} of what _used() found."""
    tokens = {}
    for model, count in used:
        into = tokens.setdefault(model, dict.fromkeys(count, 0))
        for name in count:
            into[name] += count[name]
    return tokens


def _read(path, until, messages, times, collector):
    """Put the answers and the times of one log to those of the chat, and return the
    text of its first message. The `collector` gets the lines from before `until`."""
    first = None
    for line, moment in log_lines(path):
        if moment is not None:
            times.append(moment)
            if collector is not None and moment < until:
                collector.line(line, moment)
        message = line.get("message")
        if first is None and line.get("type") == "user":
            first = text_of(message)
        if (line.get("type") == "assistant" and isinstance(message, dict)
                and (moment is None or moment < until)):
            sessionusage._remember_message(messages, message)
    return first or ""


def _chat(folder, until, collector):
    """The Chat in `folder`, or None if no message in it has tokens before `until`.

    The collector gets a chat without tokens too: one that fails at the login has none.
    """
    messages, times, kind, main = {}, [], None, []
    name = os.path.basename(folder)
    for number, path in enumerate(log_files(folder)):
        if collector is not None:
            collector.log(own=number == 0)
        text = _read(path, until, messages, times, collector)
        if number == 0:
            kind, main = _kind(text), _used(messages.values())
    if collector is not None and times:
        collector.over(kind[0], min(times), name)
    tokens = _add_up(_used(messages.values()))
    if not tokens or not times:
        return None
    models = collections.Counter(model for model, _count in main).most_common(1)
    return Chat(*kind, sorted(times), models[0][0] if models else None,
                tokens, main[0][1]["new"] + main[0][1]["cached"] if main else None, name)


# --- all of them -------------------------------------------------------------
def _folders(kdir, begin, end=float("inf")):
    """The folders of the chats whose log was last written from `begin` until before
    `end`, both in seconds. One can die before its log was copied, or be deleted just now."""
    root = sessionparse.logs_sessions_dir(kdir)
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return
    for name in names:
        folder = os.path.join(root, name)
        try:
            written = os.path.getmtime(os.path.join(folder, "main.jsonl"))
        except OSError:
            continue
        if begin <= written < end:
            yield folder


def chats(kdir, since, until, collector=None):
    """The chats of the memory `kdir` that have tokens, by their beginning.

    Logs last written before `since` are not read. What a chat used from `until` on is
    left out, but its `times` are all there: they show whether it was over by then.
    A `collector` (the sibling usagefailures) is emptied first and then given each line.
    """
    if collector is not None:
        collector.empty()
    found = []
    for folder in _folders(kdir, since.timestamp()):
        try:
            found.append(_chat(folder, until, collector))
        except OSError:  # it was deleted just now
            continue
    return sorted((chat for chat in found if chat), key=lambda chat: chat.times[0])


def _names_one_of(folder, words):
    """Does one of `words` stand in a file of the chat in `folder`?"""
    for path in log_files(folder):
        with open(path, "rb") as f:
            text = f.read()
        if any(word in text for word in words):
            return True
    return False


def look_back(kdir, begin, end, names, until, collector):
    """Give the `collector` the chats last written from `begin` until before `end` in whose
    files one of `names` stands. chats() from `end` on reads none of these again.

    Give the name of a file without its folder: the log writes a path of Windows with two
    signs between them. Only to look for a name is fast, to read a log is not.
    """
    words = [name.encode() for name in names]
    for folder in _folders(kdir, begin.timestamp(), end.timestamp()):
        try:
            if _names_one_of(folder, words):
                _chat(folder, until, collector)
        except OSError:  # it was deleted just now
            continue


_EXPORTS = [
    "Chat",
    "OTHER",
    "REVIEW",
    "chats",
    "log_files",
    "log_lines",
    "look_back",
    "text_of",
]
__all__ = list(_EXPORTS)
