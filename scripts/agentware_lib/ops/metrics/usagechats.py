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
Layer deps: ops -> core (kblayout: the logs of one memory can lie in two places), DOWNWARD;
ops.sessionparse, ops.reviewprompts and the sibling metricspricing, same layer.
Fan-in: 6 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It only reads. A Chat holds the names of a plan and a folder, so it is never part of a
summary itself.
"""

import collections
import datetime
import json
import os
import re

import agentware_lib.core.kblayout as kblayout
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


_UTC = datetime.timezone.utc
_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=_UTC)
#: The head of a prompt in the log of all prompts (scripts/hooks/log-prompt.sh writes it).
_PROMPT = re.compile(rb"\[([0-9TZ:-]{20})\] \[session ([\w.-]+)\] ")
#: The years a time in a log can have. Any other one is damaged, and Windows cannot say
#: which date it had on the clock of the PC.
_YEARS = range(2020, 2100)
#: More tokens than one message can have. Such a number is damaged, like one below 0.
_TOO_MANY = 10 ** 8


# --- the lines of a log ------------------------------------------------------
def moment_of(text):
    """The time that stands in a log, in UTC, or None if it is none that can be right."""
    moment = sessionparse._parse_iso(text)
    if moment is None or not moment.tzinfo or moment.year not in _YEARS:
        return None
    return moment.astimezone(_UTC) if moment.utcoffset() else moment


def _written(path):
    """When a file was last written. OSError if there is none."""
    return _EPOCH + datetime.timedelta(seconds=os.path.getmtime(path))


def log_lines(path, field="timestamp"):
    """(line, its time or None) for each line, and (None, None) for a damaged one: a line that
    was cut, or whose time cannot be right. OSError if there is no such file. `field` is the
    one that has the time."""
    with open(path, "rb") as f:
        for raw in f:
            if raw.isspace():
                continue
            try:
                line = json.loads(raw)
                text = line.get(field)
            except (ValueError, AttributeError, RecursionError):
                yield None, None
                continue
            moment = moment_of(text)
            yield (line, moment) if moment is not None or text is None else (None, None)


def without_damaged(path, holes, field="timestamp"):
    """The log_lines() that are not damaged. Around each of the others something is missing:
    (from when, until when) goes to the list `holes`."""
    before, damaged = None, os.path.getsize(path) == 0
    for line, moment in log_lines(path, field):
        if line is None:
            damaged = True
            continue
        if moment is not None:
            if damaged:
                holes.append((min(before or moment, moment), max(before or moment, moment)))
            before, damaged = moment, False
        yield line, moment
    if damaged:
        end = _written(path)
        holes.append((min(before or end, end), end))


# --- the files of one chat ---------------------------------------------------
def folder_of(kdir, chat, folders=None):
    """The folder of this chat; where it would lie if there is none. `folders`: those that
    are there, for whoever asks for many."""
    folders = dict(sessionparse.session_dirs(kdir)) if folders is None else folders
    place = kblayout.log_files(kdir, sessionparse.LOGS_SESSIONS_REL)[0]
    return folders.get(chat, os.path.join(place, chat))


def log_files(folder):
    """The logs of the chat in `folder`: its own first, then those of its helpers."""
    helpers = [os.path.join(base, name)
               for base, _folders, names in os.walk(os.path.join(folder, "subagents"))
               for name in names if name.endswith(".jsonl")]
    return [os.path.join(folder, "main.jsonl")] + sorted(helpers)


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


def _tokens(message):
    """{key: tokens} of a message."""
    return {key: sessionusage._usage_int(message.get("usage") or {}, key) or 0
            for key in sessionusage._USAGE_KEYS}


def _is_sound(message):
    """Can its id and its tokens be right?"""
    return (isinstance(message.get("id"), (str, type(None)))
            and isinstance(message.get("usage"), (dict, type(None)))
            and all(0 <= number < _TOO_MANY for number in _tokens(message).values()))


def _used(messages):
    """[(model, tokens)] of the messages that have tokens, in their order."""
    found = []
    for message in messages:
        count = _tokens(message)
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


def _hand_on(collector, line, moment):
    try:
        collector.line(line, moment)
    except RecursionError:  # as deep as Python can just read
        collector.holes.append((moment, moment))


def _note_answer(messages, message, moment, holes):
    if _is_sound(message):
        sessionusage._remember_message(messages, message)
    elif moment is not None:
        holes.append((moment, moment))


def _read(path, until, messages, times, collector):
    """Put the answers and the times of one log to those of the chat, and return the
    text of its first message. The `collector` gets the lines from before `until`, and the
    times around the damaged ones."""
    first, holes = None, [] if collector is None else collector.holes
    for line, moment in without_damaged(path, holes):
        if moment is not None:
            times.append(moment)
            if collector is not None and moment < until:
                _hand_on(collector, line, moment)
        message = line.get("message")
        if first is None and line.get("type") == "user":
            first = text_of(message)
        if (line.get("type") == "assistant" and isinstance(message, dict)
                and (moment is None or moment < until)):
            _note_answer(messages, message, moment, holes)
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
    for _name, folder in sessionparse.session_dirs(kdir):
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


def _prompts(kdir, begin, end):
    """{chat: when its last prompt between `begin` and `end` was sent}, from the log of all
    prompts: a head for each, then its text."""
    found = {}
    for path in kblayout.log_files(kdir, "logs/prompts.log"):
        try:
            with open(path, "rb") as f:
                for head in filter(None, map(_PROMPT.match, f)):
                    moment = moment_of(head[1].decode())
                    if moment is not None and begin <= moment < end:
                        chat = head[2].decode()
                        found[chat] = max(moment, found.get(chat, moment))
        except OSError:
            continue
    found.pop("unknown", None)  # the hook could not read which one
    return found


def is_open(kdir, begin, end):
    """Is there an answer that worked between `begin` and `end` and is not over yet?

    The log of a chat is copied when an answer is over. Until then its actions stand only in
    live.jsonl, where each that went well has a line, and before the first one there is only
    the prompt. A chat that died in an answer looks the same.
    """
    def missing(folder, prompt):
        live = os.path.join(folder, "live.jsonl")
        try:
            copied = _written(os.path.join(folder, "main.jsonl"))
        except OSError:
            copied = _EPOCH
        try:
            return copied < end and (prompt > copied or _written(live) >= begin and any(
                moment is not None and moment > copied and begin <= moment < end
                for _line, moment in log_lines(live, "ts")))
        except OSError:
            return False

    prompts = _prompts(kdir, begin, end)
    folders = dict(sessionparse.session_dirs(kdir))
    return any(missing(folder_of(kdir, name, folders), prompts.get(name, _EPOCH))
               for name in set(folders).union(prompts))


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
    "folder_of",
    "is_open",
    "log_files",
    "log_lines",
    "look_back",
    "moment_of",
    "text_of",
    "without_damaged",
]
__all__ = list(_EXPORTS)
