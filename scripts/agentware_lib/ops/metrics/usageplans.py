"""agentware_lib.ops.metrics.usageplans — what became of the plans of a memory (layer: ops).

Owns: plans(), which gives for one day the tasks of the plans whose first loop step was on
it, the tasks that were added while a loop ran, and how many plans were decided on it:
finished, stopped, dropped, done without a loop or never started; the status a plan had
at a moment.
Does NOT own: the loops themselves, the form of their log and which plan belongs to this
memory (the sibling usageloops); counting a new plan and the time it took (the siblings
usagecount and usageday); the form of a plan (ops.planmarkers, ops.planauthor.planstate).
Layer deps: ops.planmarkers, ops.planauthor.planstate, ops.sessionparse and the sibling
usageloops, same layer; nothing upward.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It only reads. Each plan is decided once, and what comes later does not change that day.
Two things are read as they are now, because no time is written with them: the tasks of a
plan no loop ever worked on, and a status that was typed into its header by hand.
"""

import collections
import datetime
import os
import re

import agentware_lib.ops.metrics.usageloops as usageloops
import agentware_lib.ops.planauthor.planstate as planstate
import agentware_lib.ops.planmarkers as planmarkers
import agentware_lib.ops.sessionparse as sessionparse

#: So long nothing happens before a plan counts as stopped or as never started.
QUIET = datetime.timedelta(days=14)

_STATUS_LOG = "\n%s\n" % planstate._PLAN_STATUS_LOG_HEADING
#: A line that `plan set-state` wrote.
_STATUS_LINE = re.compile(r"^- (\S+) (\S+) -> (\S+) by ", re.M)


# --- a plan without a loop ---------------------------------------------------
def _status(text, moment):
    """The status of the plan `text` at `moment`. The header has the one of today."""
    changes = []
    for time, old, new in _STATUS_LINE.findall(text.partition(_STATUS_LOG)[2]):
        at = sessionparse._parse_iso(time)
        if at is not None and at.tzinfo is not None:
            changes.append((at, old, new))
    changes.sort(key=lambda change: change[0])
    before = [new for at, _old, new in changes if at < moment]
    if before:
        return before[-1]
    return changes[0][1] if changes else planstate._read_plan_status(text)[0]


def _has_done_task(text):
    tasks = map(planmarkers._PLAN_TASK_LINE_RE.match, text.splitlines())
    return any(task and task.group(1) == "\u2705" for task in tasks)


def _without_loop(kdir, plan, moment, later):
    """What had become of `plan` at `moment`, or None if its file is gone. `later` is the
    first step of a loop that came after it, or None."""
    try:
        with open(os.path.join(kdir, "work", plan, "plan.md"), encoding="utf-8",
                  errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    status = _status(text, moment)
    if status in ("cancelled", "superseded"):
        return "dropped"
    # The tasks that were done before that loop, not those it finished itself.
    done = later.done > later.finished if later else _has_done_task(text)
    return "withoutLoop" if done or status == "done" else "neverStarted"


# --- a plan with loops -------------------------------------------------------
def _with_loops(runs, lines, since, until):
    """(when, what) was decided about the plan of these `runs`, or None.

    `lines` are all of this plan in the log. They show a pause also when the counter has
    already deleted the start before it.
    """
    signs = sorted([line.at for line in lines if line.at >= since]
                   + [run.start for run in runs] + [run.end for run in runs if run.end])
    decided = [(a + QUIET, "stopped") for a, b in zip(signs, signs[1:] + [until])
               if b - a >= QUIET and a + QUIET < until]
    decided += [(line.at, "finished") for line in lines if line.at < until
                and isinstance(line, usageloops.End) and line.outcome == "completed"]
    first = min(decided, default=None)
    # Decided before the first loop that was counted: it does not count any more.
    return first if first and first[0] >= runs[0].start else None


def _decided(kdir, plan, new, runs, lines, since, until):
    """(when, what) was decided about `plan`, or None. `new` is when it was made, or None
    if that was not counted."""
    later = [line for line in lines if new and line.at >= new]
    if new and not any(sign.at < new + QUIET for sign in later) and not any(
            run.start < new + QUIET for run in runs):
        steps = [line for line in later if isinstance(line, usageloops.Step)]
        what = new + QUIET < until and _without_loop(
            kdir, plan, new + QUIET, steps[0] if steps else None)
        return (new + QUIET, what) if what else None
    return _with_loops(runs, lines, since, until) if runs else None


# --- the day -----------------------------------------------------------------
def _added(run, day):
    """The tasks that were added from one step of `run` to the next."""
    return sum(max(0, step.total - before.total)
               for before, step in zip(run.steps, run.steps[1:])
               if usageloops._on(step.at, day))


def plans(kdir, made, found, since, until, key, day):
    """The numbers of the plans of the memory `kdir` for `day` (YYYY-MM-DD, UTC).

    `made` are the lines `plan-new` of the counter, their time as a datetime, `found` the
    runs that usageloops worked out with the same `since`, `until` and `key`.
    """
    steps, ends = usageloops._read_log(kdir)
    lines_of, runs_of = collections.defaultdict(list), collections.defaultdict(list)
    for line in steps + ends:
        lines_of[line.plan].append(line)
    for run in found:
        runs_of[run.plan].append(run)
    new = usageloops._begun(kdir, [line for line in made if line["t"] >= since],
                            set(lines_of), key)
    ended = [_decided(kdir, plan, min(new.get(plan, []), default=None), runs_of[plan],
                      lines_of[plan], since, until) for plan in set(new) | set(runs_of)]
    first = {}
    for step in steps:
        first.setdefault(step.plan, step)
    return {
        # Once for each plan: with its first step ever, if that loop was counted.
        "tasks": sum(run.steps[0].total for run in found
                     if run.steps and run.steps[0].at == first[run.plan].at
                     and usageloops._on(run.steps[0].at, day)),
        "tasksAddedMidway": sum(_added(run, day) for run in found),
        "ended": dict(collections.Counter(
            what for when, what in filter(None, ended) if usageloops._on(when, day)))}


_EXPORTS = [
    "QUIET",
    "plans",
]
__all__ = list(_EXPORTS)
