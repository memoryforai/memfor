"""agentware_lib.ops.metrics.usageday — what memfor counted on one day (layer: ops).

Owns: summary(), which adds up the lines, the notes, the plans, the loops, the models, the
failures, the use of the memory and what it did for the loops of one day, with the cards of
the loops that did not finish, into the form of the daily message; which line is damaged,
and which belongs to the memory; when a day is complete; how long a plan took without the
breaks; which notes of a memory a person saved on a day; how far back the logs of the chats
are read.
Does NOT own: writing the lines (the sibling usagecount); whether anything is counted,
the folder and state.json (the sibling usageswitch); the option `metrics --summary`
and its text (the CLI module of the metrics); the files of a chat (the sibling
usagechats); how a loop went and what a model did (the sibling usageloops); what became
of a plan (the sibling usageplans); what an agent did and what failed (the sibling
usagefailures); which notes and skills it used (the sibling usagenotes); the numbers that
need two of these (the sibling usagejoined); what stands on a card (the sibling usagecards);
sending, which does not exist.
Layer deps: ops -> core (frontmatter, routing) and knowledge.index, DOWNWARD;
ops.sessionparse and the siblings usagecards, usagechats, usagecount, usagefailures,
usagejoined, usageloops, usagenotes, usageplans and usageswitch, same layer.
Fan-in: 3 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A summary is about ONE memory. The lines of all memories of the PC lie in one folder, and
each names its own; a line that names none (a crash where no memory is set up) counts in
none of them, and summary(day, None) gives these alone.

It only reads. A summary holds numbers and words from fixed lists: never the id of a
chat, a fingerprint, a path, a name, or anything a line should not have held.

TWO CLOCKS. The lines are in UTC. The header of a note has only a date, from the
clock of the PC. A note counts for the day with the same date, so a day is over when
it is over in both. Loops, chats and models are in UTC only, and nothing that happened
after the day is looked at, so a finished day stays the same. Only a note that is
deleted or renamed later is missing in it: the index has the notes of today.

A PERSON WITH TWO COMPUTERS has all notes on both, because a save brings them. So a note counts
only where a command has left a line about it. Whoever writes the file of a note by hand has to
register it with `index add`, as the rules say; after an `index rebuild` alone it does not count.
"""

import collections
import datetime
import functools
import json
import os
import re

import agentware_lib.core.frontmatter as frontmatter
import agentware_lib.core.routing as routing
import agentware_lib.knowledge.index as index
import agentware_lib.ops.metrics.usagecards as usagecards
import agentware_lib.ops.metrics.usagechats as usagechats
import agentware_lib.ops.metrics.usagecount as usagecount
import agentware_lib.ops.metrics.usagefailures as usagefailures
import agentware_lib.ops.metrics.usagejoined as usagejoined
import agentware_lib.ops.metrics.usageloops as usageloops
import agentware_lib.ops.metrics.usagenotes as usagenotes
import agentware_lib.ops.metrics.usageplans as usageplans
import agentware_lib.ops.metrics.usageswitch as usageswitch
import agentware_lib.ops.sessionparse as sessionparse

#: A longer time between two lines of a chat is a break.
BREAK_SECONDS = 5 * 60
#: So long after its end a day waits for an answer that is still open.
WAIT = datetime.timedelta(days=3)

_UTC = datetime.timezone.utc
_ZONE = None  # the clock of the PC; a test puts another one here

_CHAT = re.compile(r"[0-9A-Za-z_-]{1,64}")
_FINGERPRINT = re.compile(r"[0-9a-f]{16}")
_PLACE = re.compile(r"[\w.]+(:[\w<>]+)?")
_ERROR = re.compile(r"\w+")

#: Skills are counted by their own lines, and a proposed one is in the index too.
_SKILL_FOLDERS = ("skills/", index.SKILLS_PROPOSED_DIR + "/")
_KINDS = {"learnings": "learning", "decisions": "decision"}


# --- the two clocks ----------------------------------------------------------
def _now():
    return datetime.datetime.now(_UTC)


def _date(moment):
    return moment.date().isoformat()


def _date_here(moment):
    return _date(moment.astimezone(_ZONE))


def today():
    """The day whose file is being written now."""
    return _date(_now())


def _moment(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_UTC)


# --- the lines ---------------------------------------------------------------
def _has(line, field, pattern):
    return pattern.fullmatch(line[field]) is not None


#: The event -> are its own fields what the counter writes?
_FITS = {
    "search": lambda line: True,
    "plan-new": lambda line: _has(line, "plan", _FINGERPRINT),
    "plan-check": lambda line: (_has(line, "plan", _FINGERPRINT)
                                and isinstance(line["passed"], bool)),
    "loop-start": lambda line: _has(line, "plan", _FINGERPRINT),
    "loop-note": lambda line: _has(line, "note", _FINGERPRINT),
    "note": lambda line: _has(line, "note", _FINGERPRINT),
    "skill": lambda line: line["what"] in ("proposed", "approved"),
    "crash": lambda line: (_has(line, "place", _PLACE)
                           and _has(line, "error", _ERROR)),
}


def _event(raw, day):
    """The event of a line, or None if the line is damaged."""
    try:
        line = json.loads(raw)
        line["t"] = _moment(line["t"])
        if (_date(line["t"]) == day and _FITS[line["e"]](line)
                and ("chat" not in line or _has(line, "chat", _CHAT))
                and ("memory" not in line or _has(line, "memory", _FINGERPRINT))):
            return line
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    return None


def _read(path, day):
    """The events of a file, and whether it holds everything that happened."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return [], False
    found = [_event(line, day) for line in raw.splitlines()]
    events = [event for event in found if event is not None]
    return events, len(events) == len(found) and len(raw) < usagecount.DAY_BYTES


def _events_until(day, since):
    """All events up to the end of `day`, and whether the file of `day` is whole.

    The days before it are read too: a plan may have begun there.
    """
    events, whole = [], True
    for path in sorted(usageswitch.day_files()):
        name = os.path.basename(path)[:10]
        if name <= day:
            more, whole_file = _read(path, name)
            events += [event for event in more if event["t"] >= since]
            if name == day:
                whole = whole_file
    return events, whole


def _of_memory(events, kdir, state):
    """Only the events of the memory `kdir`; for None those that name no memory."""
    own = usagecount._fingerprint(kdir, state["key"]) if kdir and state else None
    return [event for event in events if event.get("memory") == own]


def _can_be_whole(day, since, now):
    """Was `day` counted at all, is it over, and is its file still kept?"""
    oldest = _date(now - datetime.timedelta(days=usagecount.KEEP_DAYS))
    return (max(_date(since), oldest) <= day
            and day < min(_date(now), _date_here(now)))


def _counted(state, kdir, day):
    """Was this memory counted on the whole `day`? Not if something ran under a no: its chat
    lies there too. And not before the day after its first line: under another name it can
    have sent those days already."""
    place = state or {}
    if kdir:
        place = place.get("memories", {}).get(
            usagecount._fingerprint(kdir, state["key"]) if state else None, {})
    return day not in place.get("off", ()) and day > place.get("first", "")


def waits(day, kdir):
    """Can the numbers of `day` still grow, because an answer that worked on it is not over?
    Not for ever: a chat that died looks the same."""
    begin = _moment(day + "T00:00:00Z")
    end = begin + datetime.timedelta(days=1)
    return kdir is not None and _now() < end + WAIT and usagechats.is_open(kdir, begin, end)


def _is_complete(day, since, now, state, kdir, holes):
    """Is nothing of `day` missing, and can nothing of it still come? Around each of the
    `holes` something is missing."""
    return (_can_be_whole(day, since, now) and _counted(state, kdir, day)
            and not any(_date(begin) <= day <= _date(end) for begin, end in holes)
            and not waits(day, kdir))


# --- the notes ---------------------------------------------------------------
def _is_row(row):
    return (isinstance(row, dict) and isinstance(row.get("path"), str) and row["path"] != ""
            and isinstance(row.get("created"), (str, type(None))))


def _rows(kdir):
    """(the rows of the index, is none of them missing?)"""
    try:
        data, _error = index.load_index(kdir, _allow_rebuild=False)
        rows = data["entries"]
        good = [row for row in rows if _is_row(row)]
    except (ValueError, KeyError, TypeError, RecursionError):
        rows, good = None, []
    if isinstance(rows, list) and len(good) == len(rows):
        return rows, True
    # Missing or damaged: the same rows from the notes, and nothing is written.
    try:
        return index.build_index_from_frontmatter(kdir)[0]["entries"], True
    except ValueError:  # one note has a byte that is no text
        return good, False


def _entries(kdir):
    """({path of a note: when it was made, None if nobody knows}, is none of them missing?)"""
    rows, whole = _rows(kdir)
    return {row["path"].replace("\\", "/"): row.get("created") for row in rows}, whole


def _header(path):
    """The header of a note; {} if there is none. One odd byte in the text of a note does not
    change what stands in its header."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except (OSError, ValueError):  # ValueError: a path that no file can have
        return {}
    fields, _text = frontmatter.split_frontmatter(text)
    return frontmatter._parse_legacy_header(text) if fields is None else fields


def _saved_here(kdir, state, day):
    """(the fingerprints of the notes that were saved on this PC on `day`, by its own clock, is
    no line missing?). In UTC a part of that day is the day before or after."""
    noon, found, whole = _moment(day + "T12:00:00Z"), [], True
    near = {_date(noon + datetime.timedelta(days=days)) for days in (-1, 0, 1)}
    for path in usageswitch.day_files():
        name = os.path.basename(path)[:10]
        if name in near:
            events, whole_file = _read(path, name)
            found, whole = found + events, whole and whole_file
    return {event["note"] for event in _of_memory(found, kdir, state)
            if event["e"] in ("note", "loop-note") and _date_here(event["t"]) == day}, whole


def _notes(kdir, entries, day, here):
    """(how many notes this person saved on `day`, by kind, and how many more are not among the
    notes saved `here`, a function). The header decides.
    """
    person = routing.resolve_user_handle() or frontmatter._operator_handle(kdir)
    kinds, others = collections.Counter(), 0
    for path, created in entries.items():
        if created != day or path.startswith(_SKILL_FOLDERS):
            continue
        header = _header(os.path.join(kdir, path))
        if header.get("created") == day and header.get("author") == person:
            if not here(path):
                others += 1
                continue
            tags, category = frontmatter._entry_list_field(header, "tags"), header.get("category")
            kinds["preference" if "preference" in tags else _KINDS.get(category, "other")
                  if isinstance(category, str) else "other"] += 1
    return dict(kinds), others


def _saved(kdir, state, day, since):
    """When each note was made, by its path, how many this person saved on `day` on this PC, and
    whether all notes are known."""
    entries, whole = _entries(kdir)
    # A header has no time, so on the day of switching on nobody knows which notes
    # were saved before it. No note is of tomorrow.
    if not _date_here(since) < day <= _date_here(_now()):
        return entries, {}, whole
    lines, no_line_missing = _saved_here(kdir, state, day)
    notes, others = _notes(kdir, entries, day, lambda path: usagecount._fingerprint(
        os.path.join(kdir, path), state["key"]) in lines)
    return entries, notes, whole and (no_line_missing or not others)


# --- the plans ---------------------------------------------------------------
def _times(kdir, chat):
    """The times in the logs of a chat and of its helpers. OSError if there is none."""
    folder = os.path.join(sessionparse.logs_sessions_dir(kdir), chat)
    return sorted(moment for path in usagechats.log_files(folder)
                  for _line, moment in usagechats.log_lines(path) if moment is not None)


def _seconds(kdir, chat, start, end):
    """The time from `start` to `end` without the breaks, or None if it is not known.

    A log that does not reach from the one to the other would give too little.
    """
    if chat is None or kdir is None:
        return None
    try:
        times = _times(kdir, chat)
    except OSError:
        return None
    if not times or times[0] > start or times[-1] < end:
        return None
    steps = [start] + [t for t in times if start < t < end] + [end]
    pauses = [(b - a).total_seconds() for a, b in zip(steps, steps[1:])]
    return sum(pause for pause in pauses if pause <= BREAK_SECONDS)


def _plans(events, day, kdir):
    """Plans made on `day`; time and failed checks of those that passed on it."""
    made, being_made, failed, seconds = set(), {}, 0, []
    for event in events:
        plan, on_day = event.get("plan"), _date(event["t"]) == day
        if event["e"] == "plan-new":
            # Made again before it passed: it began at the first time.
            being_made.setdefault(plan, {"start": event["t"], "failed": 0,
                                         "chat": event.get("chat")})
            if on_day:
                made.add(plan)
        elif event["e"] == "plan-check" and plan in being_made:
            if not event["passed"]:
                being_made[plan]["failed"] += 1
                continue
            begun = being_made.pop(plan)
            if on_day:
                failed += begun["failed"]
                seconds.append(_seconds(kdir, begun["chat"], begun["start"], event["t"]))
    known = [s for s in seconds if s is not None]
    return _happened(
        made=len(made),
        minutes=known and {"count": len(known), "total": round(sum(known) / 60),
                           "longest": round(max(known) / 60)},
        failedChecks=failed)


# --- the loops ---------------------------------------------------------------
def _runs(kdir, starts, since, midnight, until, key, collector):
    """The loops since the switching on, the chats that can matter for the day that begins
    at `midnight`, and the time from which on the logs were read.

    The logs are large. Older ones than of the day before are read only from the start of
    a loop that was not over when the day began: a task of the day can have begun there.
    A chat can keep a loop alive that its lines alone would give up, so it is asked again
    after each reading. The `collector` has the actions of the last one.
    """
    oldest = max(since, midnight - usageloops.GIVEN_UP)
    while True:
        chats = usagechats.chats(kdir, oldest, until, collector)
        found = usageloops.runs(kdir, starts, since, until, key, chats)
        first = min((run.start for run in found
                     if run.end is None or run.end >= midnight), default=oldest)
        if first >= oldest:
            return found, chats, oldest
        oldest = first


def _loop_notes(events, day, kdir, key, since, oldest, until, collector):
    """The learnings a loop saved, and those opened later for the first time.

    The walk has the chats since `oldest`. An older one is read only if it can have opened
    such a note first, so that the note does not count a second time.
    """
    @functools.lru_cache(maxsize=None)
    def fingerprint(path):
        return usagecount._fingerprint(os.path.join(kdir, path), key)

    chats = collector.chats
    names, begin = usagejoined.to_look_up(events, chats, fingerprint, since, day, oldest)
    if names:
        older = usagefailures.Collector(collector.looker)
        usagechats.look_back(kdir, begin, oldest, names, until, older)
        chats = chats + older.chats
    return usagejoined.loop_notes(events, chats, fingerprint, since, day)


def _loop_numbers(events, day, kdir, state, now, collector):
    """The parts of the summary about loops, plans in loops, and models, what notes and
    skills did in loops, and the cards of the loops that did not finish. The `collector`
    is given each line of the chats on the way: they are read only once."""
    since, key = _moment(state["since"]), state["key"]
    midnight = _moment(day + "T00:00:00Z")
    until = min(now, midnight + datetime.timedelta(days=1))
    found, chats, oldest = _runs(kdir, [e for e in events if e["e"] == "loop-start"],
                                 since, midnight, until, key, collector)
    made = [event for event in events if event["e"] == "plan-new"]
    return {
        "plans": _happened(**usageplans.plans(kdir, made, found, since, until, key, day)),
        "loops": _happened(**usageloops.loops(found, day), **usageloops.times(found, day),
                           **usageloops.reviews(kdir, found, day)),
        "models": {model: _happened(**row)
                   for model, row in usageloops.models(found, day).items()},
        "aroundTasks": _happened(**usageloops.around(found, day)),
        "unfinished": usageloops.unfinished(found, day),
        "startText": usageloops.start_text(found, chats, since, day),
        **usagecards.cards(found, collector.chats, day),
        "memory": _happened(
            stepNotes=usagejoined.step_notes(found, collector.chats, since, day)),
        "skills": _happened(
            **usagejoined.tasks_by_skill(found, collector.chats, since, day),
            **_loop_notes(events, day, kdir, key, since, oldest, until, collector))}


# --- the actions -------------------------------------------------------------
def _action_numbers(chats, created, since, day):
    """(failures, use of the memory, used skills) from the `chats` of the collector."""
    return (usagefailures.failures(chats, since, day),
            usagenotes.memory(chats, created, since, day, _ZONE),
            usagenotes.skills(chats, since, day))


# --- the day -----------------------------------------------------------------
def _happened(**fields):
    """Only the fields that are not 0 and not empty."""
    return {name: value for name, value in fields.items() if value}


def _crashes(events):
    times = collections.Counter(
        (e["place"], e["error"]) for e in events if e["e"] == "crash")
    return [{"place": place, "error": error, "count": count}
            for (place, error), count in sorted(
                times.items(), key=lambda item: (-item[1], item[0]))]


def summary(day, kdir):
    """What was counted on `day` (YYYY-MM-DD) and saved in the memory `kdir`.

    None as `kdir`: only the lines that name no memory, and no file of one is read.
    `complete` is True only if nothing of the day is missing or can still come.
    """
    now = _now()
    state = usageswitch.saved_state()
    since = _moment(state["since"]) if state else now
    events, whole = _events_until(day, since)
    events = _of_memory(events, kdir, state)
    of_day = [event for event in events if _date(event["t"]) == day]
    searches = [event for event in of_day if event["e"] == "search"]
    created, notes, all_notes = _saved(kdir, state, day, since) if kdir else ({}, {}, True)
    collector = usagefailures.Collector(
        usagenotes.looker(created, usagenotes.SHIPPED), usagecards.program)
    counted = state and kdir and _date(since) <= day <= _date(now)
    loops = _loop_numbers(events, day, kdir, state, now, collector) if counted else {}
    failures, used, skills = _action_numbers(collector.chats, created, since, day)
    in_loops, with_skill = loops.pop("memory", {}), loops.pop("skills", {})
    holes = collector.holes + (usageloops.holes(kdir) if counted else [])
    return dict(
        day=day, complete=all((whole, all_notes, _is_complete(
            day, since, now, state, kdir, holes))),
        **_happened(
            memory=_happened(
                searches=len(searches),
                chatsWithSearch=len({e["chat"] for e in searches if "chat" in e}),
                notesSaved=notes, **used, **in_loops),
            plans=dict(_plans(events, day, kdir), **loops.pop("plans", {})),
            **loops,
            skills=_happened(new=dict(collections.Counter(
                e["what"] for e in of_day if e["e"] == "skill")), used=skills,
                **with_skill),
            failures=_happened(**failures, crashes=_crashes(of_day))))


_EXPORTS = [
    "BREAK_SECONDS",
    "WAIT",
    "summary",
    "today",
    "waits",
]
__all__ = list(_EXPORTS)
