"""agentware_lib.core.refusals — why a session or a start does not go on, word for word (layer: core).

Owns: refused(), the table _REFUSED and the names of the harnesses as a person reads
them: what is said if a command may not use a memory (core.mayuse) or a start record
is no good (core.startrecord).
Does NOT own: which refusal is true; the answers after a save and suggest(), which
builds a line to type (core.say). It stands beside core.say because that file is
nearly full, and because these sentences have a rule of their own: each ends with what
did not happen.
Layer deps: core -> core only (say).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

For a person with one memory no sentence holds the word "team": they have never heard
of one. And no sentence names another team than the word that was just typed.
"""

import re

import agentware_lib.core.say as say

#: What did not happen, by what was asked for. Every refusal says one of these.
_NOTHING = {"start": "Nothing was started.", "save": "Nothing was saved.",
            "read": "Nothing was read.", "ask": "The model was not asked."}
HARNESS_NAMES = {"claude": "Claude Code", "codex": "Codex"}
_IN_AN_EDITOR = ("In an editor: close it completely and open it again from the Dock or "
                 "the start menu.\n")

_PART = re.compile(r"\{(\w+)\}")

#: Why a command is refused in a session, or a start. {nothing} is a sentence of
#: _NOTHING, {again} the line that opens this memory anew, {another} the words
#: "another team", or "another memory" for a person who is alone.
_REFUSED = {
    "lost start": "this chat has lost its start record. Close it and start again:  "
                  "{again}\n{nothing}",
    "newer record": "the start record of this session was made by a newer memfor. Close "
                    "this chat and start again:  {again}\n{nothing}",
    "bad value": "{field} holds a sign that cannot be seen, for example a line break: "
                 "{value}\nGive it another name.\n{nothing}",
    "ended": "this terminal was opened by a session that has ended.\nSay which team you "
             "mean:  {again}\nOr open a new terminal.\n" + _IN_AN_EDITOR + "{nothing}",
    "elsewhere": "this terminal belongs to another session that is still open, or to a "
                 "job it left behind.\nOpen a new terminal.\n" + _IN_AN_EDITOR
                 + "In tmux: close this window, type  tmux set-environment -gu "
                 "MEMFOR_START  and open a new window.\n{nothing}",
    "id gone": "the folder of {team} at {path} does not carry the id of {team} any "
               "more.\nClose this chat and start again:  {again}\n{nothing}",
    "other chat": "this chat ({chat}) belongs to {another}.\nClose it. Go on with it in a "
                  "terminal of that {kind}.\n{nothing}",
    "chat not noted": "memfor cannot note that this chat ({chat}) belongs to {team}: "
                      "{reason}.\n{nothing}",
    "no hook": "the hook of memfor did not run in this chat. {nothing} Open it with "
               "memfor, not with {program}.",
    "no hook, run": "the hook of memfor did not run in Claude Code. No task was "
                    "started.\nLook for \"disableAllHooks\" in your settings, or ask who "
                    "manages this computer.",
    "variable": "{variable} is set inside this session, but the session belongs to "
                "{team}.\nIt was probably set in ~/.zshenv or a project file. Remove it "
                "there and open the chat again.\n{nothing}",
    "locked": "this session is locked to {team}, {harness}.\nYou asked for {asked}. Open "
              "a new terminal and type this line there:\n  {typed}\n{nothing}",
    "other engine": "this command belongs to another copy of memfor. This session uses "
                    "the one in {engine}.\n{nothing}",
    "other memory": "{path} belongs to {another}. This session is locked to {team}.\n"
                    "{nothing}",
    "no member": "you are no longer a member of {team}. Ask who has changed the member "
                 "list.\n{nothing}",
    "member list": "{path} cannot be read: {reason}. Other repositories go on working.\n"
                   "{nothing}",
    "memory locked": "{team} is locked by {who} ({computer}) since {since}: \"{why}\".\n"
                     "{nothing} A person can end it in a terminal:  {unlock}",
}


def _asked_for(typed, alone):
    """`team "ops", Codex`: what somebody has typed, in words."""
    out = []
    for kind, word in typed.items():
        name = HARNESS_NAMES.get(word) if kind == "harness" else None
        before = {"team": "" if alone else "team ", "repo": "repository "}.get(kind, "")
        out.append(name or '%s"%s"' % (before, say.shown(word)))
    return ", ".join(out)


def refused(situation, doing, team=None, alone=False, typed=None, **parts):
    """A command does not run, or nothing is opened: why, and the way out.

    `doing` is a word of _NOTHING. `team` is the name of the session's memory, None if
    nobody knows it. `alone`: a person with one memory never reads the word "team".
    `typed` is what they have typed, {"team"|"repo"|"harness": word}.
    """
    named = ["--team", team] if team and not alone else []
    parts.update(nothing=_NOTHING[doing], team=team or "?",
                 another="another memory" if alone else "another team",
                 kind="memory" if alone else "team")
    parts["harness"] = HARNESS_NAMES.get(parts.get("harness"), parts.get("harness"))
    lines = {"again": say.suggest(["memfor"] + named),
             "unlock": say.suggest(["agentware", "memory", "unlock"])}
    if typed:
        parts["asked"] = _asked_for(typed, alone)
        lines["typed"] = say.suggest(["memfor"] + [
            word for kind, value in typed.items() for word in ("--" + kind, value)])
    # A line to type is quoted already; made visible once more it would be another one.
    text = _PART.sub(lambda m: lines[m.group(1)] if m.group(1) in lines
                     else say.shown(parts[m.group(1)]), _REFUSED[situation])
    return "memfor: " + text.replace("\n", "\n      ")


_EXPORTS = [
    "HARNESS_NAMES",
    "refused",
]

__all__ = list(_EXPORTS)
