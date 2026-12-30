"""agentware_lib.features.usagesend — the daily messages: made, checked, handed over (layer: features).

Owns: send_due(), which hands over what is due, one message for each memory and day, and
remembers the answers; messages(), the exact messages of one day for a person to look at; what
stands in a message beside the numbers: the id, the version and system, the size of the team.
Does NOT own: the numbers (agentware_lib.ops.metrics.usageday); what a message may hold
(agentware_lib.ops.metrics.usagemessage); which day is due, sent.json and the start in the
background (agentware_lib.ops.metrics.usagedue); the switches (agentware_lib.ops.metrics.
usageswitch); the record of the installation and the program that sends. installrecord calls
this module, so it gives both of them and is not imported here.
Layer deps: features -> ops.metrics (usageday, usagedue, usagemessage, usageswitch), DOWNWARD.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A day takes seconds to work out and to send, and the person can say no at any moment. So the
lock is held only while an answer is written, and right before each message everything is
asked again: the switches, and whether the id of the message still exists.
"""

import functools
import os

import agentware_lib.ops.metrics.usageday as usageday
import agentware_lib.ops.metrics.usagedue as usagedue
import agentware_lib.ops.metrics.usagemessage as usagemessage
import agentware_lib.ops.metrics.usageswitch as usageswitch

#: The most messages of one start.
MOST = 14

#: The answers after which a day never comes again.
_DONE = ("stored", "rejected")

#: The most people of a team -> the word for its size; more than that is the last word.
_TEAMS = ((1, "1"), (5, "2-5"), (20, "6-20"))
_LARGEST_TEAM = "21+"


def _team(kdir):
    """The size of the team as a range: one profile for each person."""
    try:
        people = sum(name.endswith(".md")
                     for name in os.listdir(os.path.join(kdir, "profiles")))
    except OSError:
        people = 0
    return next((word for most, word in _TEAMS if people <= most), _LARGEST_TEAM)


def _client(record):
    return {"version": record["packageVersion"], "platform": record["platform"],
            "architecture": record["architecture"], "harness": record["harnessInstalled"]}


def _message(own_id, kdir, day, record):
    """(message, None), or (None, word) if the day does not go: `incomplete`, `empty`, or
    `refused` by the closed form."""
    found = usageday.summary(day, kdir)
    if not found["complete"]:
        return None, "incomplete"
    if not found.keys() - {"day", "complete"}:
        return None, "empty"
    message = dict(usagemessage.with_known_names(found), schema=1, type="daily",
                   id=own_id, client=_client(record()))
    if kdir is not None:
        message["team"] = _team(kdir)
    return (message, None) if usagemessage.allowed(message) else (None, "refused")


def send_due(record, give):
    """Hand over what is due. (how many days the server took, why it ended)

    `record` gives the record of the installation, and `give` hands a message to the sender
    and says its answer. A day that cannot be worked out holds up no other one; its error is
    raised at the end, so that it is counted as a crash like any other.
    """
    state = usageswitch.state_to_send()
    if state is None:
        return 0, "nothing"
    record = functools.lru_cache(maxsize=None)(record)
    given = taken = 0
    broken = None
    for own_id, kdir, day in usagedue.waiting(state):
        if given == MOST:
            return taken, "enough"
        if not usageswitch.sending():
            return taken, "no-consent"
        try:
            message, word = _message(own_id, kdir, day, record)
        except Exception as exc:  # noqa: BLE001 - raised below
            broken = broken or exc
            continue
        if message is not None:
            if not (usageswitch.sending() and usagedue.known(own_id)):
                return taken, "no-consent"
            word = give(message)
            given += 1
            if word == usageswitch.STOP:
                usagedue.note(own_id, day, word)
            if word not in _DONE:
                return taken, word  # this day again tomorrow, and the others wait too
            taken += word == "stored"
        usagedue.note(own_id, day, word)
    if broken is not None:
        raise broken
    return taken, "done"


def messages(day, record):
    """What `day` sends: ([message], [(folder of the memory or None, why it does not go)])."""
    state = usageswitch.state_to_send()
    if state is None:
        return [], []
    record = functools.lru_cache(maxsize=None)(record)
    going, staying = [], []
    for own_id, kdir in usagedue.sources(state):
        message, word = (_message(own_id, kdir, day, record)
                         if day >= usagedue.first_day(state).isoformat()
                         else (None, "incomplete"))
        if message is not None:
            going.append(message)
        else:
            staying.append((kdir, word))
    return going, staying


_EXPORTS = [
    "MOST",
    "send_due",
    "messages",
]
__all__ = list(_EXPORTS)
