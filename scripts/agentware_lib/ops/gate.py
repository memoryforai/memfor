"""agentware_lib.ops.gate — what the hook of a start says to Claude Code (layer: ops).

Owns: called(), behind `scripts/hooks/gate.sh EVENT open|locked RECORD`; no_page(), the same
answer for `scripts/hooks/session-start.sh`, before it shows the notes; the chat file of a
chat in Claude Code; the note of a harness process that a start did not open itself;
answer(), the decision for one event.
Does NOT own: the checks 1 to 9 (core.mayuse); which places a tool call names
(ops.namedplaces); the record and the chat files (core.startrecord); the sentences
(core.saystart); the line that names this hook (ops.harnessopts).
Layer deps: ops -> core (config.mysettings, livingprocs, mayuse, saystart, startrecord)
and ops.namedplaces.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A person with one memory is never stopped here: what is wrong is said to them, and the
prompt goes on. `strict` says whether there is another memory. It is asked anew at each
event, so a second team that arrives counts from then on.
"""

import collections
import json
import os
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.livingprocs as livingprocs
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.namedplaces as namedplaces

Refused = startrecord.Refused

START, PROMPT, TOOL = "SessionStart", "UserPromptSubmit", "PreToolUse"
_CHAT = "CLAUDE_CODE_SESSION_ID"
#: The sources of SessionStart with which a chat begins that holds nothing yet.
_BEGINS = ("startup", "clear")

#: One event. `locked`: another memory was there at the start. `settings`: None if they
#: cannot be read. `strict`: is there another memory now?
_Case = collections.namedtuple("_Case", "event given record settings locked strict")


def called(argv):
    """Read the event from the standard input, print the answer. Always 0: Claude Code
    reads the answer only then."""
    event, mode, path = argv
    try:
        given = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        said = answer(event, mode == "locked", path, given)
    except Exception as exc:  # noqa: BLE001 — whatever it is, a locked chat must not go on
        broken = Refused("gate broken", reason="%s: %s" % (type(exc).__name__, exc))
        said = _stopped(event, broken, mode == "locked")
    if said:
        sys.stdout.write(json.dumps(said) + "\n")
    return 0


def answer(event, locked, path, given):
    """What Claude Code gets for this event: a dict, or None for "go on"."""
    settings, strict = None, locked
    try:
        try:
            settings = mysettings.load() or {}
        except mysettings.Unusable:   # who has one memory is not stopped by that
            pass
        _same_start(path)
        record = startrecord.read(path)
        strict = locked or (settings is not None and mayuse.others(record, settings))
        case = _Case(event, given, record, settings, locked, strict)
        return {START: _start, PROMPT: _prompt, TOOL: _tool}[event](case)
    except Refused as refused:
        refused.parts.setdefault("alone", not strict)
        refused.parts.setdefault("team", _team(path, settings))
        return _stopped(event, refused, strict)


def _same_start(path):
    """Refused if the commands of this chat would find another record than its own."""
    found = os.environ.get(startrecord.VARIABLE, "").strip(startrecord.SPACE)
    if found != path:
        raise Refused("variable inside", name=startrecord.VARIABLE, value=found)


def _team(path, settings):
    try:
        return _name(startrecord.read(path), settings)
    except Refused:
        return None


def _name(record, settings):
    """What the team is called on the command line today."""
    for team in mysettings.teams(settings or {}):
        if team.id == record["TEAM_ID"]:
            return mysettings.short_name(settings, team)
    return record["TEAM"]


def _stopped(event, refused, strict):
    """A refusal, in the words that this event understands. That something did not happen
    stands there only if this answer stops it."""
    stops = {TOOL: saystart.TOOL, PROMPT: saystart.ASK} if strict else {}
    refused.doing = stops.get(event, saystart.WOULD)
    text = str(refused)
    if event == TOOL and strict:
        return {"hookSpecificOutput": {
            "hookEventName": TOOL, "permissionDecision": "deny",
            "permissionDecisionReason": text}}
    if event == PROMPT and strict:
        return {"decision": "block", "reason": text}
    # The start of a chat cannot be stopped; its first prompt is.
    return {"systemMessage": text}


# --- a chat begins or goes on ------------------------------------------------------
def _may_go_on(given, record, strict):
    """The number of the chat that begins or goes on here. Refused if it is of another
    memory, or an older one of which nobody knows whose it is.
    """
    number = given.get("session_id") or ""
    known = startrecord.chat(number)
    if known and known["TEAM_ID"] != record["TEAM_ID"]:
        raise Refused("other chat", chat=number)
    if not known and strict and given.get("source") not in _BEGINS:
        raise _unknown(number)
    return number


def no_page(given):
    """Why this chat must not see the page of the memory, or None. Claude Code keeps what
    it has seen in the chat, also if its prompt is stopped then, and a later start of
    another team would send it to the model. Both hooks run at the same time, so neither
    can wait for the other; `given` is what both are told.
    """
    settings = strict = record = None
    try:
        record = startrecord.current()
        if record is None:
            return None
        try:
            settings = mysettings.load() or {}
        except mysettings.Unusable:
            pass
        strict = mayuse.others(record, settings)
        if not strict:  # one memory: whatever Claude Code sends, there is no other page
            return None
        _may_go_on(json.loads(given), record, strict)
        return None
    except Exception as exc:  # noqa: BLE001 — as in called()
        refused = exc if isinstance(exc, Refused) else Refused(
            "gate broken", reason="%s: %s" % (type(exc).__name__, exc))
        refused.doing = saystart.WOULD
        refused.parts.update(alone=not strict, team=_name(record, settings) if record else None)
        return str(refused)


def _start(case):
    number = _may_go_on(case.given, case.record, case.strict)
    startrecord.note_chat(number, case.record)
    _note_process(case.record, number)
    said = saystart.notes_line(_name(case.record, case.settings) if case.strict else None)
    return {"systemMessage": said, "hookSpecificOutput": {
        "hookEventName": START, "additionalContext": said}}


def _unknown(number):
    return Refused("unknown chat", chat=number)


def _note_process(record, number):
    """Claude Code can move a chat into another process of its own, for example into the
    background. That one belongs to this start if the chat does.

    Not if it runs below the harness of another start: then a chat of that one has opened
    it, and it would read with our lock what its own lock closes.
    """
    known = startrecord.chat(number)
    if not known or known.get("START") != record["ID"]:
        return
    table = livingprocs.processes() or {}
    above = {(p.pid, p.began) for p in livingprocs.lineage(table)}
    if above & startrecord.living(record):
        return
    harness = os.environ.get("CLAUDE_PID", "")
    process = table.get(int(harness)) if harness.isdecimal() else None
    if process is None or (process.pid, process.began) not in above:
        return
    if any(above & startrecord.living(other) for other in startrecord.records()):
        return
    startrecord.add_living(record, process.pid, process.began)


# --- a prompt ----------------------------------------------------------------------
def _prompt(case):
    number = case.given.get("session_id") or ""
    os.environ[_CHAT] = number
    known = startrecord.chat(number)
    if not known and case.strict:
        raise _unknown(number)
    _note_process(case.record, number)
    startrecord.may_use(None, False, doing=saystart.ASK)
    if case.strict and case.settings is not None:
        namedplaces.check_prompt(str(case.given.get("prompt") or ""), case.given.get("cwd"),
                                 namedplaces.Lock.of(case.record, case.settings), number)
    if case.strict and not case.locked:
        return {"systemMessage": saystart.told(
            "lock missing", team=_name(case.record, case.settings))}
    return None


# --- a tool ------------------------------------------------------------------------
def _tool(case):
    """Only with another memory. The settings of the start name the event only then."""
    if not case.strict:
        return None
    if case.settings is None:
        raise Refused("gate broken", reason="settings.json")
    given = case.given
    namedplaces.check(given.get("tool_name", ""), given.get("tool_input") or {},
                      given.get("cwd"), namedplaces.Lock.of(case.record, case.settings),
                      given.get("session_id") or "")
    return None


_EXPORTS = [
    "START",
    "PROMPT",
    "TOOL",
    "called",
    "answer",
    "no_page",
]

__all__ = list(_EXPORTS)
