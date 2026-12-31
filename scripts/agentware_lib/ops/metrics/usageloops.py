"""agentware_lib.ops.metrics.usageloops — how the loops of a memory went (layer: ops).

Owns: runs(), which puts the starts that were counted together with what the loop wrote
into logs/metrics.jsonl and with the chats: when each loop began, when it ended and how,
its steps, and which chat belongs to which of them; work(), which says what the steps of
a run achieved: tasks with their tries, tries without a result, steps around the tasks
and empty ones; loops(), times(), models(), around(), unfinished(), start_text() and
reviews(), which add them up for one day; which files the review of a run wrote; which start belongs to this memory; and _read_log(), the
ONE function that knows the form of the loop's log.
Does NOT own: counting a start (the sibling usagecount) and reading those lines (the
sibling usageday); whether anything is counted (the sibling usageswitch); what became of
a plan (the sibling usageplans); the words for the end of a loop (ops.fleet) and for a
finding (ops.reviewschema); reading the log itself (the sibling metricsemit); which chat
is a step or a review, its tokens and the names of the models (the sibling usagechats).
Layer deps: ops -> core (kblayout: the log of one memory can lie in two places), DOWNWARD;
ops.fleet, ops.reviewschema, ops.sessionparse and the siblings metricsemit, metricspricing,
usagechats and usagecount, same layer.
Fan-in: 5 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It only reads, and no run changes by what happened at or after the moment `until`. So the
numbers of a day that is over stay the same when more is written later. Only the names of
the plans are taken from the whole log.
"""

import collections
import datetime
import glob
import json
import os
import re

import agentware_lib.core.kblayout as kblayout
import agentware_lib.ops.fleet as fleet
import agentware_lib.ops.metrics.metricsemit as metricsemit
import agentware_lib.ops.metrics.metricspricing as metricspricing
import agentware_lib.ops.metrics.usagechats as usagechats
import agentware_lib.ops.metrics.usagecount as usagecount
import agentware_lib.ops.reviewschema as reviewschema
import agentware_lib.ops.sessionparse as sessionparse

#: A loop without an end is given up this long after its last sign of life. A laptop can
#: sleep over a long weekend.
GIVEN_UP = datetime.timedelta(days=4)

#: The loop ended before it claimed its plan, so the counter saw no start.
REFUSED = ("pre_hook_abort", "premise_falsified")

INTERRUPTED = "interrupted"

#: The model of a step without a chat, and what stands in place of its tokens. Codex
#: writes no chats that memfor can read.
UNKNOWN, NO_TOKENS = "unknown", "none"

_PARTS = ("pre", "main", "post")
#: The names agentware.sh accepts, without the folder `auto/`: the log leaves it out.
_NAME = re.compile(r"[a-zA-Z0-9_-]+")
_AUTO = "auto"

#: The line of a step is written a little later than the step ended, so its beginning,
#: worked out from its seconds, is a little too late.
_LATE = datetime.timedelta(seconds=20)
#: A longer silence in the chats of a step is a PC asleep.
SLEEP_SECONDS = 60 * 60
_EVER = datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)

#: A step without a chat that took less did nothing: at the usage limit no chat is copied. A
#: longer one was a try, because Codex writes no chats at all.
_EMPTY_SECONDS = 60
#: More seconds than a step takes, and more tasks than a plan has. Such a number in the log
#: is damaged.
_TOO_LONG, _TOO_MANY = 10 ** 6, 10 ** 4

#: `plan` is the name of the plan as _plan() writes it, and `at` when the step ended.
#: `total` and `done` are the tasks of the whole plan after it. `finished` is how many of
#: them this step finished. `repairs` is above 0 if it only promotes learnings.
#: A step of a Run has its `chats`, and its `seconds` are without a sleeping PC.
Step = collections.namedtuple(
    "Step", "plan at part seconds total done finished repairs chats")
End = collections.namedtuple("End", "plan at outcome")
#: `end` and `outcome` are None while the loop is running. `lost` are the steps whose line
#: is missing because the loop stopped in them: known by their chat, once the run is over.
#: `reviews` are the chats of its review.
Run = collections.namedtuple("Run", "plan start end outcome steps lost reviews")
#: `count` tasks that one step finished, and all the steps it took, that one included.
Task = collections.namedtuple("Task", "at count tries")
Work = collections.namedtuple("Work", "tasks unfinished around empty")


# --- the log of the loop -----------------------------------------------------
def _plan(name):
    """One spelling for a plan: on Windows a loop can be started in other letters."""
    return os.path.normcase(name)


def _outcome(word):
    if word == "unknown":  # what the loop writes if nothing better is known
        return "stopped"
    return word if word in fleet.LOOP_OUTCOME_ENUM else "other"


def _numbers(line):
    """The numbers in the line of a step, or None if one of them is damaged."""
    found = [line.get(name) for name in (
        "phase_wall_s", "tasks_total", "tasks_remaining", "tasks_done_delta",
        "self_heal_count")]
    if all(type(number) is int and 0 <= number < most for number, most in zip(
            found, (_TOO_LONG,) + (_TOO_MANY,) * 4)):
        return found
    return None


def _lines(path, holes):
    """The lines of the log with a time. Around the damaged ones something is missing, and
    these times go to `holes`. An empty log has lost everything: it begins with a line."""
    try:
        if os.path.getsize(path) == 0:
            holes.append((_EVER, usagechats._written(path)))
            return
        for line, at in usagechats.without_damaged(path, holes, "ts"):
            if at is not None:
                yield line, at
    except OSError:  # no loop ran yet
        return


def _read_log(kdir):
    """The steps and the ends in the log, by time, and the holes() in it. Every other line
    is left out. A loop of a session writes another file than one of a plain terminal."""
    logs = [sessionparse._cached_by_key(
        ("usage_loops", path), sessionparse._file_key(path), lambda path=path: _read_lines(path))
        for path in kblayout.log_files(kdir, metricsemit.METRICS_REL)]
    steps, ends, holes = (sum(parts, []) for parts in zip(*logs))
    return (sorted(steps, key=lambda step: step.at),
            sorted(ends, key=lambda end: end.at), holes)


def _read_lines(path):
    steps, ends, holes = [], [], []
    for line, at in _lines(path, holes):
        name = line.get("feature")
        if not all(isinstance(line.get(field), (str, type(None)))
                   for field in ("feature", "event", "phase")):
            holes.append((at, at))
            continue
        if name is None or not _NAME.fullmatch(name):
            continue
        if line.get("event") == "terminal":
            ends.append(End(_plan(name), at, _outcome(line.get("outcome"))))
        elif not line.get("event") and line.get("phase") in _PARTS:
            numbers = _numbers(line)
            if numbers is None:
                holes.append((at, at))
                continue
            seconds, total, still_open, finished, repairs = numbers
            steps.append(Step(_plan(name), at, line["phase"], seconds, total,
                              total - still_open, finished, repairs, []))
    return steps, ends, holes


def holes(kdir):
    """[(from when, until when)]: something of the log is missing there."""
    return _read_log(kdir)[2]


# --- whose start it is -------------------------------------------------------
def _names(path):
    try:
        return set(os.listdir(path))
    except OSError:
        return set()


def _fingerprints(kdir, logged, key):
    """The fingerprint of each plan this memory knows -> its name.

    A name anywhere in the log is enough: the folder of the plan may be gone by now. The
    log does not say whether the plan lay in `auto/`, so both places are tried.
    """
    work = os.path.join(kdir, "work")
    paths = [(name, (name,)) for name in _names(work) | logged]
    paths += [(name, (_AUTO, name)) for name in _names(os.path.join(work, _AUTO)) | logged]
    return {usagecount._fingerprint(os.path.join(work, *parts, "plan.md"), key):
            _plan(name) for name, parts in paths}


# --- whose chat it is --------------------------------------------------------
def _second(moment):
    """`moment` as the log would have it: a chat has fractions, the log whole seconds, so
    a chat in the second in which its loop ended would seem to come after the end."""
    return moment.replace(microsecond=0)


def _step_of(chat, steps, until):
    """The place in `steps` of the one with which `chat` shares the most time, or None.

    The loop writes the line of a step when its agent is done, and starts the next one a
    few seconds later. So a chat that began after the line is never of that step.
    """
    first = _second(chat.times[0])
    last = _second(max(moment for moment in chat.times if moment < until))

    def shared(number):
        begin = steps[number].at - datetime.timedelta(seconds=steps[number].seconds)
        return min(last, steps[number].at) - max(first, begin - _LATE)

    fitting = [number for number, step in enumerate(steps)
               if step.part == chat.part and shared(number) >= datetime.timedelta()]
    return max(fitting, key=shared, default=None)


def _waits_for_review(step):
    """The greatest of these is the last step of the loop that is in its review: one that
    ended its part "after", which can be left out, before any other."""
    return step.part == "post", step.at


def _reviewed(chat, lines):
    """The plan that was in its review when `chat` began. `lines` are all steps and ends, by
    time: a plan whose last line before it is an end was over."""
    last = {line.plan: line for line in lines if line.at <= chat.times[0]}
    waiting = [line for line in last.values() if isinstance(line, Step)]
    return max(waiting, key=_waits_for_review).plan if waiting else None


def _awake(begin, end, chats):
    """The seconds from `begin` to `end` without those of a sleeping PC. Without a chat
    nobody knows of any."""
    times = sorted(moment for chat in chats for moment in chat.times
                   if begin < moment < end)
    times = [begin] + times + [end]
    pauses = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    return sum(pause for pause in pauses if not chats or pause <= SLEEP_SECONDS)


def _with_steps(run, steps, chats, until):
    """`run` with its steps, and with the chats of the loop that began in it."""
    def in_run(moment):
        """The second in which the next run began is already of that one."""
        return run.start <= moment < until and (
            run.end is None or moment < run.end
            or (moment == run.end and run.outcome != INTERRUPTED))

    steps = [step for step in steps if in_run(step.at)]
    owned, lost = [[] for _step in steps], []
    for chat in chats:
        if chat.part not in _PARTS or not in_run(_second(chat.times[0])):
            continue
        number = _step_of(chat, steps, until)
        if number is not None:
            owned[number].append(chat)
        elif run.end:  # until then its line can still come
            lost.append(Step(run.plan, run.end, chat.part, 0, None, None, 0,
                             int(chat.promotes), [chat]))
    before = None
    for number, step in enumerate(steps):
        begin = step.at - datetime.timedelta(seconds=step.seconds)
        steps[number] = step._replace(
            chats=owned[number], seconds=_awake(begin, step.at, owned[number]),
            finished=step.finished if before is None else max(0, step.done - before))
        before = step.done
    return run._replace(steps=steps, lost=lost)


def _with_reviews(found, chats):
    """Give each chat of a review to the run that was in its review: all of its steps were
    over, and it was not."""
    for chat in chats:
        if chat.part != usagechats.REVIEW:
            continue
        begun = _second(chat.times[0])
        fitting = [(_waits_for_review(run.steps[-1]), number)
                   for number, run in enumerate(found) if run.steps
                   and run.steps[-1].at <= begun and (run.end is None or begun <= run.end)]
        if fitting:
            found[max(fitting)[1]].reviews.append(chat)
    return found


# --- the runs ----------------------------------------------------------------
def _ending(start, following, signs, ends, until):
    """When the run that began at `start` ended, and how; None, None if it still runs.

    `following` is the next start of the same plan, `signs` and `ends` are of this plan.
    """
    stop = following or until
    end = next((end for end in ends if start <= end.at < stop), None)
    last = start
    for sign in [at for at in signs if start < at < (end.at if end else stop)] + (
            [end.at] if end else []):
        if sign - last > GIVEN_UP:
            break  # given up before this sign came
        last = sign
    else:
        if end:
            return end.at, end.outcome
    given_up = last + GIVEN_UP
    if following:
        given_up = min(given_up, following)
    return (given_up, INTERRUPTED) if given_up < until else (None, None)


def _begun(kdir, starts, logged, key):
    """The times at which each plan of this memory was started, by its name."""
    plans = _fingerprints(kdir, logged, key) if starts else {}
    times = collections.defaultdict(list)
    for line in sorted(starts, key=lambda line: line["t"]):
        if line["plan"] in plans:
            times[plans[line["plan"]]].append(line["t"])
    return times


def runs(kdir, starts, since, until, key, chats=()):
    """The loops of the memory `kdir` that began from `since` on, by their start.

    `starts` are the lines `loop-start` of the counter, their time as a datetime, and
    `key` is the one of their fingerprints. `chats` are those of usagechats, read with
    the same `until`; without them a run has no chats, and its lines are its only signs
    of life.
    """
    steps, ends, _holes = _read_log(kdir)
    found = [Run(end.plan, end.at, end.at, end.outcome, [], [], []) for end in ends
             if end.outcome in REFUSED and since <= end.at < until]
    starts = [line for line in starts if since <= line["t"] < until]
    begun = _begun(kdir, starts, {line.plan for line in steps + ends}, key)
    chats_of = collections.defaultdict(list)
    lines = sorted(steps + ends, key=lambda line: line.at)
    for chat in chats:
        if chat.part is not None:
            chats_of[_reviewed(chat, lines) if chat.part == usagechats.REVIEW
                     else _plan(chat.plan)].append(chat)
    for plan, times in begun.items():
        own_steps = [step for step in steps if step.plan == plan]
        own_ends = [end for end in ends
                    if end.plan == plan and end.outcome not in REFUSED]
        for start, following in zip(times, times[1:] + [None]):
            signs = sorted([step.at for step in own_steps] + [
                moment for chat in chats_of[plan] if chat.times[0] >= start
                for moment in chat.times])
            end, outcome = _ending(start, following, signs, own_ends, until)
            found.append(_with_steps(Run(plan, start, end, outcome, [], [], []),
                                     own_steps, chats_of[plan], until))
    return _with_reviews(sorted(found, key=lambda run: run.start), chats)


# --- what they achieved ------------------------------------------------------
def work(run):
    """What became of the steps of `run`: the tasks they finished, the tries without a
    result, the steps around the tasks, and the empty ones."""
    tasks, tries, around, empty = [], [], [], []
    for step in run.steps + run.lost:
        if step.part != "main" or (step.repairs and not step.finished):
            around.append(step)
        elif step.finished:
            tasks.append(Task(step.at, step.finished, tries + [step]))
            tries = []
        elif not step.chats and step.seconds < _EMPTY_SECONDS:
            empty.append(step)
        else:
            tries.append(step)
    return Work(tasks, tries, around, empty)


def _part_seconds(run):
    """The seconds of each part of a run that wrote its end, or None."""
    if run.end is None or run.outcome == INTERRUPTED or run.outcome in REFUSED:
        return None
    seconds = {name: sum(step.seconds for step in run.steps if step.part == part)
               for name, part in (("before", "pre"), ("tasks", "main"),
                                  ("after", "post"))}
    if run.reviews or (run.steps and run.steps[-1].part == "post"):
        # The review writes no time of its own.
        seconds["review"] = _awake(run.steps[-1].at, run.end, run.reviews)
    return seconds


# --- the day -----------------------------------------------------------------
def _on(moment, day):
    return moment is not None and moment.date().isoformat() == day


def loops(found, day):
    """How many of the runs `found` began on `day` (YYYY-MM-DD, UTC), and how many
    ended on it, by their outcome."""
    return {"started": sum(_on(run.start, day) for run in found),
            "ended": dict(collections.Counter(
                run.outcome for run in found if _on(run.end, day)))}


def _minutes(spans):
    """How many there are, all their minutes and the longest, of [(seconds, count)]."""
    if not spans:
        return {}
    return {"count": sum(count for _seconds, count in spans),
            "total": round(sum(seconds * count for seconds, count in spans) / 60),
            "longest": round(max(spans)[0] / 60)}


def times(found, day):
    """The minutes of the runs that ended on `day`, of their parts, and of the tasks that
    were finished on it; and its empty steps."""
    ended = [seconds for seconds in map(
        _part_seconds, (run for run in found if _on(run.end, day))) if seconds]
    done = [work(run) for run in found]
    parts = collections.Counter()
    for seconds in ended:
        parts.update(seconds)
    return {
        "minutes": _minutes([(sum(seconds.values()), 1) for seconds in ended]),
        "partMinutes": {part: round(seconds / 60) for part, seconds in parts.items()
                        if round(seconds / 60)},
        "taskMinutes": _minutes([
            (sum(step.seconds for step in task.tries) / task.count, task.count)
            for of_run in done for task in of_run.tasks if _on(task.at, day)]),
        "emptySteps": sum(_on(step.at, day) for of_run in done for step in of_run.empty)}


# --- the tokens --------------------------------------------------------------
def _model(step):
    """The model of a step. If a step did nothing, the loop can let another model do it
    again, so the last chat is the one that counts."""
    return next((chat.model for chat in reversed(step.chats) if chat.model), UNKNOWN)


def _tokens(chats, of_runs):
    """All tokens of `chats`, which are of `of_runs`; {} if there are none, NO_TOKENS if
    nobody knows them, because these runs have no chats at all."""
    total = collections.Counter()
    for chat in chats:
        for tokens in chat.tokens.values():
            total.update(tokens)
    if not of_runs or any(
            run.lost or run.reviews or any(step.chats for step in run.steps)
            for run in of_runs):
        return dict(total)
    return NO_TOKENS


def _chats(steps):
    return [chat for step in steps for chat in step.chats]


def models(found, day):
    """{model: what it did} for the tasks that were finished on `day`, with the tokens of
    all their tries, and for the tries without a result of the runs that ended on it."""
    rows = collections.defaultdict(lambda: {
        "done": 0, "firstTry": 0, "failedTries": 0, "tokens": collections.Counter()})
    for run in found:
        done = work(run)
        failed = done.unfinished if _on(run.end, day) else []
        for task in done.tasks:
            if not _on(task.at, day):
                continue
            row = rows[_model(task.tries[-1])]
            row["done"] += task.count
            row["firstTry"] += task.count * (len(task.tries) == 1)
            failed += task.tries[:-1]
            for chat in _chats(task.tries):
                for model, tokens in chat.tokens.items():
                    rows[model]["tokens"].update(tokens)
        for step in failed:
            rows[_model(step)]["failedTries"] += 1
    return {model: dict(row, tokens=NO_TOKENS if model == UNKNOWN else dict(row["tokens"]))
            for model, row in rows.items()}


def unfinished(found, day):
    """The tokens of the tries without a result, of the runs that ended on `day`."""
    tries = [(run, step) for run in found if _on(run.end, day)
             for step in work(run).unfinished]
    if not tries:
        return {}
    return {"tokens": _tokens(_chats(step for _run, step in tries),
                              [run for run, _step in tries]) or NO_TOKENS}


def _over(chat, run):
    """When a chat of the review was over. What somebody did with it after the loop does
    not count."""
    return max(at for at in chat.times if run.end is None or _second(at) <= run.end)


def around(found, day):
    """The tokens and the minutes of the steps around the tasks that ended on `day`. The
    tokens of a review count when its chat was over, its time when the loop was."""
    of_runs, chats, seconds = [], [], 0
    for run in found:
        steps = [step for step in work(run).around if _on(step.at, day)]
        reviewing = [chat for chat in run.reviews if _on(_over(chat, run), day)]
        reviewed = ((_part_seconds(run) or {}).get("review", 0)
                    if _on(run.end, day) else 0)
        chats += _chats(steps) + reviewing
        seconds += sum(step.seconds for step in steps) + reviewed
        if steps or reviewed or reviewing:
            of_runs.append(run)
    return {"tokens": _tokens(chats, of_runs), "minutes": round(seconds / 60)}


def start_text(found, chats, since, day):
    """The middle size of what a chat that began on `day` had read before its first
    answer: apart for ordinary chats and for the steps of the runs `found`."""
    sizes = {"chats": [], "steps": []}
    for chat in chats:
        begun = _second(chat.times[0])
        if chat.start_text is None or not _on(begun, day) or begun < since:
            continue
        if chat.part is None:
            sizes["chats"].append(chat.start_text)
        elif chat.part in _PARTS and any(
                run.plan == _plan(chat.plan) and run.start <= begun
                and (run.end is None or begun <= run.end) for run in found):
            sizes["steps"].append(chat.start_text)
    return {kind: {"count": len(of_kind), "middle": round(metricspricing._median(of_kind))}
            for kind, of_kind in sizes.items() if of_kind}


# --- the review --------------------------------------------------------------
def _review_files(kdir, run):
    """The files that the review of `run` wrote, one for each round.

    The next run of the plan writes over them, so their time decides. The log has whole
    seconds, and the end is often written in the same second as the file.
    """
    if not run.steps:
        return []
    folders = [os.path.join(kdir, "work", *parts, ".loop")
               for parts in ((run.plan,), (_AUTO, run.plan))]
    return [path for folder in folders for path in glob.glob(
                os.path.join(glob.escape(folder), "adversarial-review-round-*.json"))
            if run.steps[-1].at.timestamp() <= int(os.path.getmtime(path))
            <= run.end.timestamp()]


def _read_review(path):
    """(did this round come to its end, [(area, severity)] of its confirmed findings).

    The loop makes the file before the review begins, so one that was stopped is empty.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            review = json.load(f)
        findings = [finding for finding in review["findings"]
                    if isinstance(finding, dict) and finding.get("verdict") == "confirmed"]
        return review["audit_incomplete"] is False, [
            (_known(finding.get("dimension"), reviewschema.REVIEW_DIMENSION_KEYS),
             _known(finding.get("severity"), reviewschema.REVIEW_SEVERITIES))
            for finding in findings]
    except (OSError, ValueError, KeyError, TypeError):
        return False, []


def _known(word, words):
    return word if word in words else "other"


def reviews(kdir, found, day):
    """The repairs of the runs that ended on `day`, and what their reviews found."""
    ended = [run for run in found if _on(run.end, day)]
    rounds = [_read_review(path) for run in ended for path in _review_files(kdir, run)]
    findings = collections.defaultdict(collections.Counter)
    for _whole, confirmed in rounds:
        for area, severity in confirmed:
            findings[area][severity] += 1
    return {
        # Not the number in the end of the loop: a new open task sets it back to 0.
        "selfRepairs": sum(step.repairs > 0 for run in ended
                           for step in run.steps + run.lost),
        "reviewRounds": len(rounds),
        "reviewsIncomplete": sum(not whole for whole, _confirmed in rounds),
        "reviewFindings": {area: dict(count) for area, count in findings.items()}}


_EXPORTS = [
    "GIVEN_UP",
    "INTERRUPTED",
    "NO_TOKENS",
    "REFUSED",
    "SLEEP_SECONDS",
    "UNKNOWN",
    "around",
    "holes",
    "loops",
    "models",
    "reviews",
    "runs",
    "start_text",
    "times",
    "unfinished",
    "work",
]
__all__ = list(_EXPORTS)
