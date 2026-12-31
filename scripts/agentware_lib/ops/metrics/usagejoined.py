"""agentware_lib.ops.metrics.usagejoined — numbers that need two of the parts (layer: ops).

Owns: step_notes(), how far a note got in each try of a loop, by model; tasks_by_skill(),
the tasks in whose tries a skill was used beside the others; loop_notes(), how many learnings
a loop saved on a day, and how many of a loop's learnings a later chat opened for the first
time on it; to_look_up(), for which of these an older chat has to be asked first.
Does NOT own: writing the line of such a learning, and how long lines are kept (the
sibling usagecount); the walk through the logs, the reading of older chats and which chat is
a review (the sibling usagechats); what is a try, a task and the model of a step (the sibling
usageloops); what an action searched (the sibling usagefailures); what counts as opening a
note or using a skill (the sibling usagenotes); the summary (the sibling usageday).
Layer deps: the siblings usagechats, usagecount, usageloops and usagenotes, same layer;
nothing upward.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It reads no file: the caller gives the lines, the loops and the chats. It gets numbers and
the names of models, and from to_look_up() alone names of notes, to look for them.

A task with a skill beside one without is NO proof that skills help: hard tasks may get them
more often.
"""

import collections
import datetime

import agentware_lib.ops.metrics.usagechats as usagechats
import agentware_lib.ops.metrics.usagecount as usagecount
import agentware_lib.ops.metrics.usageloops as usageloops
import agentware_lib.ops.metrics.usagenotes as usagenotes

#: Every step is given it, so opening it says nothing about the memory.
_GIVEN = frozenset(("MAIN.md",))


# --- the tries of a loop -----------------------------------------------------
def _actions(chats, since):
    """{folder of a chat: its actions, those of its helpers too}."""
    return {chat.folder: [action for actions in chat.logs
                          for action in usagenotes._counted(actions, since)]
            for chat in chats}


def _tries(run, day):
    """(the step, did it finish a task) for each try that counts on `day`: with its task,
    and without a result with the end of its loop, as in usageloops.models()."""
    done = usageloops.work(run)
    for task in done.tasks:
        if usageloops._on(task.at, day):
            yield from ((step, step is task.tries[-1]) for step in task.tries)
    if usageloops._on(run.end, day):
        yield from ((step, False) for step in done.unfinished)


def _furthest(actions):
    """How far a note got: `opened`, `shown` by a search, only `searched` for, or `none`."""
    if any(action.used.opened - _GIVEN for action in actions):
        return "opened"
    empty = [nothing for action in actions for nothing in action.searched]
    if empty:
        return "searched" if all(empty) else "shown"
    return "none"


def step_notes(found, chats, since, day):
    """{model: {how far a note got: {tries, finished}}} for the runs `found` on `day`.

    `chats` are those of a Collector with a looker(), from the same walk as those of the
    runs. A try without a chat is left out: nobody knows what it did.
    """
    actions, rows = _actions(chats, since), {}
    for run in found:
        for step, finished in _tries(run, day):
            if not step.chats:
                continue
            word = _furthest([action for chat in step.chats
                              for action in actions[chat.folder]])
            row = rows.setdefault(usageloops._model(step), {}).setdefault(
                word, collections.Counter())
            row["tries"] += 1
            row["finished"] += finished
    return {model: {word: {name: count for name, count in row.items() if count}
                    for word, row in words.items()} for model, words in rows.items()}


def tasks_by_skill(found, chats, since, day):
    """The tasks finished on `day` in whose tries a skill was used, and the others: how
    many, at the first try, and the tokens of all their tries. Without any chat a task is in
    neither of them."""
    actions, rows = _actions(chats, since), {"tasksWith": {}, "tasksWithout": {}}
    for run in found:
        for task in usageloops.work(run).tasks:
            of_task = usageloops._chats(task.tries)
            if not of_task or not usageloops._on(task.at, day):
                continue
            used = any(action.used.skills for chat in of_task
                       for action in actions[chat.folder])
            row = rows["tasksWith" if used else "tasksWithout"]
            row["done"] = row.get("done", 0) + task.count
            if len(task.tries) == 1:
                row["firstTry"] = row.get("firstTry", 0) + task.count
            tokens = row.setdefault("tokens", collections.Counter())
            for chat in of_task:
                for count in chat.tokens.values():
                    tokens.update(count)
    return {name: dict(row, tokens=dict(row["tokens"])) if row else {}
            for name, row in rows.items()}


# --- the learnings of a loop -------------------------------------------------
def _written(events, day):
    """{fingerprint: when its line was written}, for the lines that are kept on `day`.

    An older one can still lie there, if nothing was counted since. It does not count, or
    the number would depend on when it is asked for.
    """
    oldest = (datetime.date.fromisoformat(day)
              - datetime.timedelta(days=usagecount.KEEP_DAYS)).isoformat()
    written = {}
    for event in events:
        if event["e"] == "loop-note" and event["t"].date().isoformat() >= oldest:
            written[event["note"]] = min(event["t"],
                                         written.get(event["note"], event["t"]))
    return written


def _first_opened(written, chats, fingerprint, since):
    """{fingerprint: (when a chat that began after the line first opened the note, its
    path)}."""
    marks, first = {}, {}
    for chat in chats if written else ():
        if chat.part == usagechats.REVIEW:
            continue
        for path, came in usagenotes._first_times(chat, since, "opened").items():
            if path not in marks:
                marks[path] = fingerprint(path)
            mark = marks[path]
            if mark in written and chat.begun > written[mark]:
                first[mark] = min((came, path), first.get(mark, (came, path)))
    return first


def to_look_up(events, chats, fingerprint, since, day, oldest):
    """({name of the file of a note}, the time of the oldest of their lines), or (set(),
    None) if no older chat has to be asked. The arguments are those of loop_notes().

    `chats` begin with `oldest`. If one of them first opened a note on `day` whose line is
    from before that, a chat that is not among them can have opened it earlier.
    """
    written = _written(events, day)
    open_ones = {mark: path for mark, (came, path) in _first_opened(
        written, chats, fingerprint, since).items()
        if usageloops._on(came, day) and written[mark] < oldest}
    return ({path.rpartition("/")[2] for path in open_ones.values()},
            min((written[mark] for mark in open_ones), default=None))


def loop_notes(events, chats, fingerprint, since, day):
    """The learnings a loop saved on `day`, and how many were first opened later on it.

    `events` are the lines until the end of `day` and `chats` those of a Collector with a
    looker(). fingerprint(path in the index) is what the line of that note holds. The chat
    that saved a note does not count, nor any other that began before the line.
    """
    first = _first_opened(_written(events, day), chats, fingerprint, since)
    saved = {event["note"] for event in events if event["e"] == "loop-note"
             and event["t"].date().isoformat() == day}
    return {"loopLearnings": len(saved),
            "loopLearningsOpened": sum(usageloops._on(came, day)
                                       for came, _path in first.values())}


_EXPORTS = [
    "loop_notes",
    "step_notes",
    "tasks_by_skill",
    "to_look_up",
]
__all__ = list(_EXPORTS)
