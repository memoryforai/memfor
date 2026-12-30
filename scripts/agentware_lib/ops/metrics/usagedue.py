"""agentware_lib.ops.metrics.usagedue — which day is sent, and when (layer: ops).

Owns: when a day is over for good and when the next sending begins; claim(), which says
whether a counted command starts it and writes the next time down; start(), the process in
the background; waiting(), the days of each memory that have no answer yet; note(), what the
file `usage/sent.json` remembers of a day.
Does NOT own: working out a day, making the message and handing it over (the features layer);
the network, for which this package has no code at all; reading and writing sent.json, the lock,
the switches and the ids (the sibling usageswitch).
Layer deps: ops -> core (paths), DOWNWARD; the sibling usageswitch, same layer.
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

import agentware_lib.core.paths as paths
import agentware_lib.ops.metrics.usageswitch as usageswitch

#: Set for the process in the background, so that it does not start another one.
RUNNING_KEY = "AGENTWARE_USAGE_SENDING"

_PROGRAM = os.path.join(paths.REPO_ROOT, "scripts", "agentware")

_AFTER_THE_END = datetime.timedelta(hours=6)
#: Not all PCs come at once: each has its own minute, below this one.
_MINUTES = 120
#: How far back a day is sent, and how long its word is kept (as long as its lines are).
_SEND_DAYS, _KEEP_DAYS = 30, 35

_DAY = datetime.timedelta(days=1)
_FORM = "%Y-%m-%dT%H:%M:%SZ"
_UTC = datetime.timezone.utc
_ZONE = None  # the clock of the PC; a test puts another one here


def _now():
    return datetime.datetime.now(_UTC)


def _moment(text):
    return datetime.datetime.strptime(text, _FORM).replace(tzinfo=_UTC)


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
    """(id, folder) of each memory, and at the end of the lines that name none, with None."""
    found = [(memory["id"], memory["path"]) for memory in state["memories"].values()]
    return found + ([(state["id"], None)] if "id" in state else [])


def _begins(state, day):
    """When the sending of the date `day` begins on this PC."""
    ids = [own_id for own_id, _path in _ids(state)]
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


def claim():
    """Does this command start the sending? Then the next time is written down already, so
    that it starts only once, also if it fails. Only inside usageswitch.held()."""
    state = usageswitch.saved_state()
    if state is None or os.environ.get(RUNNING_KEY):
        return False
    sent, now = usageswitch.read_sent(), _now()
    if now < (_written_down(sent, now) or _begins(state, first_day(state))):
        return False
    if not usageswitch.sending():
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
    begun = subprocess.Popen(
        [sys.executable, _PROGRAM, "register-install", "--usage-numbers"],
        # Who reads the output of the command to its end would wait for an open one.
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        close_fds=True, cwd=os.path.expanduser("~"),
        env=dict(os.environ, **{RUNNING_KEY: "1"}), **how)
    begun.returncode = 0  # else Python warns that nobody waited for it


# --- which -------------------------------------------------------------------
def sources(state):
    """[(id, folder)] of what has a message of its own: each memory whose folder is there, and
    the lines that name none, with None as their folder."""
    return [(own_id, path) for own_id, path in _ids(state)
            if path is None or os.path.isdir(path)]


def waiting(state):
    """[(id, folder, day)] of all days of the sources() without a word, the oldest first."""
    now, answered = _now(), usageswitch.read_sent().get("days", {})
    day = max(first_day(state), now.date() - _SEND_DAYS * _DAY)
    there, found = sources(state), []
    while _over(day) <= now:
        found += [(own_id, path, day.isoformat()) for own_id, path in there
                  if day.isoformat() not in answered.get(own_id, {})]
        day += _DAY
    return found


def known(own_id):
    """Does the state still hold this id? After a no it is gone, also if a new yes came."""
    state = usageswitch.saved_state()
    return state is not None and own_id in [found for found, _path in _ids(state)]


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
    "RUNNING_KEY",
    "first_day",
    "claim",
    "start",
    "sources",
    "waiting",
    "known",
    "note",
]
__all__ = list(_EXPORTS)
