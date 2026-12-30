"""agentware_lib.ops.metrics.usagecards — the card of a loop that did not finish (layer: ops).

Owns: cards(), which gives for each loop that ended on a day without finishing how it ended,
in which part, with how many open tasks, after how many tries and empty steps, with which
model, and its last failed action if the loop ended right after it; program(), which says
which of the PROGRAMS a command calls, and that list.
Does NOT own: when a loop ended and how, and what is a try or an empty step (the sibling
usageloops); what an action is, whether it failed and its exit code (the sibling
usagefailures, whose Collector is given program()); how a command is cut into its pieces
(the sibling usagenotes); the summary (the sibling usageday).
Layer deps: the siblings usagefailures, usageloops and usagenotes, same layer; nothing
upward.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It reads no file and writes none: the caller gives the loops and the chats. A card holds
numbers and words from fixed lists, never a text.

THE LAST FAILED ACTION IS NO PROOF of why a loop ended, only what was last. And `program` is
the first known one of the command, which need not be the one that failed.
"""

import re

import agentware_lib.ops.metrics.usagefailures as usagefailures
import agentware_lib.ops.metrics.usageloops as usageloops
import agentware_lib.ops.metrics.usagenotes as usagenotes

#: The programs a card may name. Any other one can say where somebody works.
PROGRAMS = ("git", "npm", "npx", "node", "python", "python3", "pip", "bash", "sh", "gh",
            "docker", "make", "cargo", "go", "java", "mvn", "gradle", "pytest", "ruff",
            "eslint", "tsc", "agentware", "powershell")

#: The most cards of one day, and the most actions between a failed one and the end.
MOST, NEAR = 20, 3

_FINISHED, _BLOCKED = "completed", "adversarial_review_blocked"
_PARTS = {"pre": "before", "main": "tasks", "post": "after"}
#: `NAME=value`, which can stand in front of a program.
_VALUE = re.compile(r"[A-Za-z_]\w*=")


# --- the program -------------------------------------------------------------
def _first_word(piece):
    """The word of a piece of a command where its program stands. What is in quotes is
    only `""` here, so nothing from in there can be a name."""
    for word in piece.bare.split():
        word = word.lstrip("(&")
        if word and not _VALUE.match(word):
            return word.rstrip(")")
    return ""


def program(command):
    """The first of the PROGRAMS that `command` calls, or OTHER."""
    for piece in usagenotes._pieces(command):
        name = re.split(r"[/\\]", _first_word(piece))[-1].lower()
        name = name.rpartition(".")[0] or name
        if name in PROGRAMS:
            return name
    return usagefailures.OTHER


# --- the steps ---------------------------------------------------------------
def _in_order(run):
    """All steps of a run. One without a line has only the beginning of its chat."""
    lost = {id(step) for step in run.lost}
    return sorted(run.steps + run.lost, key=lambda step: (
        step.chats[0].times[0] if id(step) in lost else step.at))


def _part(run, steps):
    """The last part that had begun."""
    if run.outcome in usageloops.REFUSED:
        return "start"
    if run.reviews or run.outcome == _BLOCKED:
        return "review"
    return _PARTS[steps[-1].part] if steps else "before"


def _empty_at_the_end(steps, empty):
    """How many of the last `steps` are `empty`. Two steps can hold the same values, so
    they are compared by what they are. The step at which a loop gives up has no line."""
    empty, count = {id(step) for step in empty}, 0
    for step in reversed(steps):
        if id(step) not in empty:
            break
        count += 1
    return count


# --- the last failed action --------------------------------------------------
def _last_chat(run, steps):
    """The chat that was over last before the end of the run, or None."""
    chats = [chat for step in steps for chat in step.chats] + run.reviews
    return max(chats, default=None, key=lambda chat: (
        usageloops._over(chat, run), chat.times[0], chat.folder))


def _last_failure(logs, end):
    """The last action in the `logs` of a chat that failed before `end`, or None if more
    than NEAR others came after it: then the loop went on well without it.

    An action without an answer came after it, the loop can have been killed in it. What
    somebody did with the chat after the loop does not count.
    """
    def in_time(moment):
        return moment is None or usageloops._second(moment) <= end

    actions = [action for of_log in logs for action in of_log if in_time(action.asked)]
    answered = sorted(
        (action for action in actions if action.came is not None and in_time(action.came)),
        key=lambda action: action.came)
    after = sum(action.came is None for action in actions)
    for action in reversed(answered):
        if after > NEAR:
            break
        if action.kind is not None:
            return action
        after += 1
    return None


def _failure(action):
    """The fields of a card about the failed `action`; {} for None."""
    if action is None:
        return {}
    code, name = action.ended or (None, None)
    fields = {"tool": action.tool, "kind": action.kind, "exitCode": code, "program": name}
    return {field: value for field, value in fields.items() if value is not None}


# --- the card ----------------------------------------------------------------
def _card(run, logs):
    """What is known about one run that ended. `logs` are {folder of a chat: its logs}."""
    steps, done = _in_order(run), usageloops.work(run)
    card = {"outcome": run.outcome, "part": _part(run, steps)}
    if run.steps:
        card["openTasks"] = run.steps[-1].total - run.steps[-1].done
    card.update(tries=len(done.unfinished),
                emptySteps=_empty_at_the_end(steps, done.empty))
    chat = _last_chat(run, steps)
    if chat is not None:
        card.update(_failure(_last_failure(logs[chat.folder], run.end)))
        if chat.model:
            card["model"] = chat.model
    return card


def cards(found, chats, day):
    """A card for each of the runs `found` that ended on `day` without finishing, in the
    order of their end: the latest MOST, and how many others there are.

    `chats` are those of a Collector with program(), from the same walk as those of the runs.
    """
    ended = sorted((run for run in found if usageloops._on(run.end, day)
                    and run.outcome != _FINISHED), key=lambda run: run.end)
    logs = {chat.folder: chat.logs for chat in chats}
    return {"failedLoops": [_card(run, logs) for run in ended[-MOST:]],
            "failedLoopsLeftOut": len(ended[:-MOST])}


_EXPORTS = [
    "MOST",
    "NEAR",
    "PROGRAMS",
    "cards",
    "program",
]
__all__ = list(_EXPORTS)
