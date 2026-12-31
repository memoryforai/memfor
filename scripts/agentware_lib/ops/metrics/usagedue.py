"""agentware_lib.ops.metrics.usagedue — which day is sent, and when (layer: ops).

Owns: when a day is over for good, to which days a moment can belong (days_of_now()), and when
the next sending begins; claim(), which says
whether a counted command starts it and writes the next time down; start(), the process in
the background; waiting(), the days of each memory that have no answer yet; note(), what the
file `usage/sent.json` remembers of a day.
Does NOT own: working out a day, making the message and handing it over (the features layer);
the network, for which this package has no code at all; reading and writing sent.json, the lock,
the switches and the ids (the sibling usageswitch).
Layer deps: ops -> core (config.mysettings, config.sessionplace, mayuse, paths, startrecord),
DOWNWARD; the sibling usageswitch, same layer.
Fan-in: 3 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The sibling usagecount asks this module after each counted command, so it imports neither
usagecount nor usageday, which imports usagecount.

TWO CLOCKS. The lines are in UTC, the notes have the date of the PC. A day is over for good six
hours after its end in UTC, because an answer that goes on over midnight is copied after it,
or when it is over on the PC if that is later: west of UTC-6 it is.

sent.json: {"next": time, "stop": true, "days": {id: {day: word}}}. The word is what the server
said, or our own `empty`, `incomplete` or `refused`. A day with a word never comes again.
"""

import datetime
import os
import subprocess
import sys
import uuid

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.metrics.usageswitch as usageswitch

#: Set for the process in the background, so that it does not start another one.
RUNNING_KEY = "AGENTWARE_USAGE_SENDING"

_PROGRAM = os.path.join(paths.REPO_ROOT, "scripts", "agentware")

_AFTER_THE_END = datetime.timedelta(hours=6)
#: Not all PCs come at once: each has its own minute, below this one.
_MINUTES = 120
#: How far back a day is sent, and how long its word is kept (as long as its lines are).
_SEND_DAYS, _KEEP_DAYS = 30, 35

#: The word of a day that could not be worked out, and before that the word with the dates
#: on which it was tried.
FAILED, _TRIED = "failed", "tried"
#: The word of a day that the server has (scripts/agentware_register.py says it).
_STORED = "stored"
_TRIES = 3

_DAY = datetime.timedelta(days=1)
_FORM = "%Y-%m-%dT%H:%M:%SZ"
_UTC = datetime.timezone.utc
_ZONE = None  # the clock of the PC; a test puts another one here


def _now():
    return datetime.datetime.now(_UTC)


def _moment(text):
    return datetime.datetime.strptime(text, _FORM).replace(tzinfo=_UTC)


def days_of_now():
    """The dates that what happens now can belong to: the one in UTC, the one of an answer that
    began before midnight, and the one of the PC, which the notes have."""
    now = _now()
    return {moment.date().isoformat() for moment in (
        now, now - _AFTER_THE_END, now.astimezone(_ZONE))}


# --- when --------------------------------------------------------------------
def _over(day):
    """The moment from which on nothing of the date `day` can change."""
    end = datetime.datetime.combine(day + _DAY, datetime.time())
    return max(end.replace(tzinfo=_UTC) + _AFTER_THE_END,
               end.replace(tzinfo=_ZONE).astimezone(_UTC))


def first_day(state):
    """The day after the yes, on both clocks: what came before the yes is missing in its day."""
    since = _moment(state["since"])
    return max(since.date(), since.astimezone(_ZONE).date()) + _DAY


def _ids(state):
    """(id, folder, the day of the first line) of each memory, and at the end of the lines that
    name none, without a folder. Nothing is sent of a memory before the day after its first
    line: under another name, or on another PC, it can have been sent already."""
    found = [(memory["id"], memory["path"], memory.get("first", ""))
             for memory in state["memories"].values()]
    return found + ([(state["id"], None, "")] if "id" in state else [])


def _begins(state, day):
    """When the sending of the date `day` begins on this PC."""
    ids = [found[0] for found in _ids(state)]
    minute = uuid.UUID(min(ids)).int % _MINUTES if ids else 0
    return _over(day) + datetime.timedelta(minutes=minute)


def _written_down(sent, now):
    """The next time in sent.json. None if there is none that can be right: after a clock
    that was wrong for a while it could be years away."""
    try:
        saved = _moment(sent["next"])
    except (KeyError, TypeError, ValueError):
        return None
    return saved if saved <= now + 2 * _DAY else None


def _is_right(day, word, now):
    """Not about a day that is not over: that was written while the clock of the PC was ahead,
    and the day would never be sent. Or the clock is behind now: what the server has stays."""
    try:
        return _over(datetime.date.fromisoformat(day)) <= now or word == _STORED
    except (ValueError, OverflowError):  # no date at all
        return False


def _without_early_words(sent, now):
    """`sent` with the words that are right."""
    days = {own_id: {day: word for day, word in words.items() if _is_right(day, word, now)}
            for own_id, words in sent.get("days", {}).items()}
    if days == sent.get("days", {}):
        return sent
    sent = dict(sent, days=days)
    usageswitch.write_sent(sent)
    return sent


def _is_locked():
    """Is this a chat or a run of `memfor` beside which there is another memory? What it
    leaves in the background may read no memory at all (core.mayuse), so the sending would do
    nothing and the day would be gone. The next command in a plain terminal starts it."""
    try:
        record = startrecord.may_use(None, False)
        return record is not None and mayuse.others(record, mysettings.load())
    except (startrecord.Refused, mysettings.Unusable):
        return True


def claim():
    """Does this command start the sending? Then the next time is written down already, so
    that it starts only once, also if it fails. Only inside usageswitch.held()."""
    state = usageswitch.saved_state()
    if state is None or os.environ.get(RUNNING_KEY):
        return False
    now = _now()
    sent = _without_early_words(usageswitch.read_sent(), now)
    if now < (_written_down(sent, now) or _begins(state, first_day(state))):
        return False
    if not usageswitch.sending() or _is_locked():
        return False
    # This start takes all days that are over now. The next one is for the day after them.
    day = now.date() - 2 * _DAY
    while _over(day) <= now:
        day += _DAY
    usageswitch.write_sent(dict(sent, next=_begins(state, day).strftime(_FORM)))
    return True


def start():
    """Begin the sending in a process of its own and do not wait for it. Not inside
    usageswitch.held(): on Windows this takes longer than another event waits."""
    if os.name == "nt":
        # Not DETACHED_PROCESS: the git it calls would open a window of its own.
        how = {"creationflags": subprocess.CREATE_NO_WINDOW
               | subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    else:
        how = {"start_new_session": True}
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith("GIT_")}  # of the project it was started in
    begun = subprocess.Popen(
        [sys.executable, _PROGRAM, "register-install", "--usage-numbers"],
        # Who reads the output of the command to its end would wait for an open one.
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        close_fds=True, cwd=os.path.expanduser("~"),
        env=dict(env, **{RUNNING_KEY: "1"}), **how)
    begun.returncode = 0  # else Python warns that nobody waited for it


# --- which -------------------------------------------------------------------
def _may_read(path):
    """A day is worked out from the notes and logs of its memory. The memories of all teams
    stand in one state, and a chat is locked to one: what belongs to another waits for a
    plain terminal, or for a chat of its own team."""
    try:
        sessionplace.may_read(path)
        return True
    except startrecord.Refused:
        return False


def sources(state, day=None):
    """[(id, folder)] of what has messages of its own: each memory whose folder is there and
    open to this program, and the lines that name none, with None as their folder. Only those
    that were counted on the whole `day`, if one is given."""
    if day is not None and day < first_day(state).isoformat():
        return []
    return [(own_id, path) for own_id, path, first in _ids(state)
            if (day is None or day > first)
            and (path is None or _may_read(path) and os.path.isdir(path))]


def waiting(state):
    """[(id, folder, day)] of all days of the sources() that still have to be tried, the oldest
    first."""
    now, words = _now(), usageswitch.read_sent().get("days", {})
    day, found = max(first_day(state), now.date() - _SEND_DAYS * _DAY), []
    while _over(day) <= now:
        text = day.isoformat()
        found += [(own_id, path, text) for own_id, path in sources(state, text)
                  if words.get(own_id, {}).get(text, _TRIED).startswith(_TRIED)]
        day += _DAY
    return found


def known(own_id):
    """Does the state still hold this id? After a no it is gone, also if a new yes came."""
    state = usageswitch.saved_state()
    return state is not None and own_id in [found[0] for found in _ids(state)]


def failed(own_id, day):
    """This day could not be worked out. True for the first time, so that its error is counted
    once. It is tried again on other days, and on the third one it has the word FAILED."""
    word = usageswitch.read_sent().get("days", {}).get(own_id, {}).get(day, _TRIED)
    before = word.split()[1:]
    dates = sorted(set(before) | {_now().date().isoformat()})
    word = " ".join([_TRIED] + dates) if len(dates) < _TRIES else FAILED
    return note(own_id, day, word) and not before


def note(own_id, day, word):
    """Remember `word` for this day, or that the server said stop. False if the id is gone:
    then the person said no, and nothing is written."""
    with usageswitch.held(usageswitch.CLEAR_SECONDS, make=False) as ours:
        if not ours or not known(own_id):
            return False
        sent = usageswitch.read_sent()
        oldest = (_now().date() - _KEEP_DAYS * _DAY).isoformat()
        days = {name: {date: said for date, said in words.items() if date >= oldest}
                for name, words in sent.get("days", {}).items()}
        if word == usageswitch.STOP:
            sent[usageswitch.STOP] = True
        else:
            days.setdefault(own_id, {})[day] = word
        usageswitch.write_sent(dict(sent, days=days))
    return True


_EXPORTS = [
    "FAILED",
    "RUNNING_KEY",
    "days_of_now",
    "first_day",
    "claim",
    "start",
    "sources",
    "waiting",
    "known",
    "failed",
    "note",
]
__all__ = list(_EXPORTS)
