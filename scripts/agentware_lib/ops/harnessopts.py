"""agentware_lib.ops.harnessopts — how a harness is opened for one session (layer: ops).

Owns: options(), the arguments, variables and files with which a start opens its harness;
the settings file of Claude Code beside the start record, with the lines of our hook in
it; lock_of(), what closes the other memories to a chat, a wall or which guard; the words of the person that no
harness gets; SAVING_WORDS, the one list of commands that may write a note from inside a
sandbox.
Does NOT own: the arguments of Codex (ops.codexopts); whether the sandbox of Claude Code
closes anything (ops.shelllock); what the hook decides (ops.gate);
which places are closed (ops.closedplaces); the start itself, the program and the
variables of the calling shell that are dropped (ops.startcmd).
Layer deps: ops -> core (config.mysettings, mayuse, orgkeys, saystart, startrecord,
wholefile), ops.closedplaces, ops.codexopts, ops.codexrules and ops.shelllock.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Nothing here changes a file of the person. All that memfor wants stands in the options of
this one start, and what the person has set goes on counting beside it.

What it closes is a wall for the file tools of Claude Code and only a guard for its shell:
the rules also stop `cat` and `cp`, but a small program that opens the file gets through.
"""

import collections
import json
import os
import re
import shlex

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.closedplaces as closedplaces
import agentware_lib.ops.codexopts as codexopts
import agentware_lib.ops.codexrules as codexrules
import agentware_lib.ops.shelllock as shelllock

#: argv: every argument for the harness, without the program. environ: {name: text}, or
#: None for a name that has to go. files: what was written; it lies beside the record and
#: goes with it. says: lines for the person, below the start line.
Options = collections.namedtuple("Options", "argv environ files says")

PERSONAS = {"work": "agentware-execution", "plan": "agentware-planner"}

#: What an agent types to save or to look up. They run outside the sandbox of a harness:
#: the rule file of Codex and `excludedCommands` of Claude Code are made from this list.
#: The other commands that save stand in tests/unit/ops/test_harnessopts.py, each with why
#: it does not. Whoever adds a word looks first at which paths it takes: it reads and writes
#: there for a chat that may not (`prefer mine` reads the chats of all teams).
#: Bare names only. `scripts/agentware` would let a project run its own program of that
#: name without a question.
SAVING_WORDS = tuple("agentware " + words for words in (
    "learn", "decide", "relate", "prefer capture", "prefer list", "prefer digest",
    "prefer forget", "index add", "index remove", "worklog scan",
    "plan new", "plan add-task", "plan set-status", "plan set-state", "plan claim",
    "index sync", "work stamp", "graph new", "graph add-node", "graph rm-node",
    "graph add-edge", "graph rm-edge", "recall", "query")) + ("memfor status",)

_ONE_FILE = "memfor hands over a settings file, and only the last one counts"
_NO_HOOKS = "the hooks of memfor would not run, and nothing would be recorded"
#: Words that take away from Claude Code what a start needs.
_CLAUDE_NEVER = {"--settings": _ONE_FILE, "--bare": _NO_HOOKS, "--safe-mode": _NO_HOOKS,
                 "--setting-sources": _NO_HOOKS, "--restricted": _NO_HOOKS}
#: And with another memory these: they open the chat somewhere else.
_CLAUDE_ELSEWHERE = ("--cloud", "--environment", "--teleport", "--desktop")


def options(record, project, role, words=(), persona=None):
    """How to open the harness of `record` for this project (a folder or "") and role
    (`work` or `plan`), with the `words` that the person typed behind `--`. `persona`:
    the helper that it shall be, if it is not that of the role.

    Refused if a word would undo the lock, or if the settings cannot be read: what they
    do not say cannot be closed.
    """
    try:
        settings = mysettings.load() or {}
    except mysettings.Unusable as exc:
        raise startrecord.Refused(mysettings.situation(exc, None), **exc.parts) from None
    others = mayuse.others(record, settings)
    environ = _handed(record, project)
    try:
        make = {"claude": _claude, "codex": _codex}[record["HARNESS"]]
        argv, files, says = make(record, project, role, list(words),
                                 settings if others else None, persona or PERSONAS[role])
    except startrecord.Refused as refused:
        refused.doing = saystart.START
        refused.parts.setdefault("team", record["TEAM"])
        refused.parts.setdefault("alone", not others)
        raise
    return Options(argv, environ, files, says)


def _handed(record, project):
    return dict(startrecord.handover(record), AGENTWARE_INVOKED_FROM=project or None)


# --- Claude Code -------------------------------------------------------------------
def _claude(record, project, _role, words, settings, persona):
    """`settings` is None if there is no other memory."""
    before = words[:words.index("--")] if "--" in words else words
    for word in before:     # behind a bare `--` all is text for the model
        name = word.partition("=")[0]
        if name in _CLAUDE_NEVER:
            raise startrecord.Refused("word not passed on", word=name, harness="Claude Code",
                                      reason=_CLAUDE_NEVER[name])
        if name in _CLAUDE_ELSEWHERE and settings is not None:
            raise startrecord.Refused("word not passed on", word=name, harness="Claude Code",
                                      reason=codexopts.NO_LOCK)
        if name == "--fork-session" and settings is not None:
            raise startrecord.Refused("chat of nobody", word=name,
                                      way=[("memfor", "--", "--resume", "NUMBER")])
    path = record.beside(".claude.json")
    wholefile.write_whole(path, json.dumps(
        _claude_settings(record, project, settings), indent=1) + "\n", 0o600)
    files = [path] + _note_lock(record, settings, shelllock.look(record["ENGINE"])[0])
    return ["--settings", path, "--agent", persona] + words, files, []


def _codex(record, project, role, words, settings, persona):
    argv, says, lock = codexopts.argv(record, project, role, words, settings, persona,
                                      _handed(record, project))
    if not codexrules.fits(SAVING_WORDS) and not codexopts.never_asks(words, role):
        says = says + [saystart.told("Codex asks")]
    return argv, _note_lock(record, settings, lock), says


# --- what closes the other memories ------------------------------------------------
def _note_lock(record, settings, lock):
    """Note with what this chat is opened, for `memfor status`: later nobody can see it."""
    path = record.beside(".lock.json")
    wholefile.write_whole(path, json.dumps(
        {"lock": lock if settings is not None else None}) + "\n", 0o600)
    return [path]


def lock_of(record, noted=True):
    """What closes the other memories to the chat of this record: "wall" or the name of a
    guard in saystart.told(), with its parts; (None, {}) if it was opened without any
    lock. `noted=False`: to a chat that would be opened now.
    """
    lock = "wall"
    if noted:
        try:
            with open(record.beside(".lock.json"), encoding="utf-8") as f:
                lock = json.load(f)["lock"]
        except (OSError, ValueError, KeyError, TypeError):  # not opened by this code
            return "guard, unknown", {}
        if lock is None:
            return None, {}
        if record["KIND"] == "run":     # it may change the hooks and commands that it runs
            return "guard, run", {}
    if record["HARNESS"] == "codex":
        return (lock if noted else codexopts.lock_of(record)), {}
    now, parts = shelllock.look(record["ENGINE"])       # it reads its settings while it runs
    if now == "wall" and lock != "wall":
        now, parts = "guard, reason", {"reason": "this chat was opened before that"}
    return now, parts


# --- the settings file of Claude Code ----------------------------------------------


def _claude_settings(record, project, settings):
    env = dict(startrecord.handover(record), BASH_ENV="", MEMFOR_TEAM="", MEMFOR_HARNESS="",
               MEMFOR_REPO="", CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
    events = ["SessionStart", "UserPromptSubmit"]
    data = {
        "env": env,
        "autoMemoryEnabled": False,
        "permissions": {"additionalDirectories": _open_folders(record, project)},
        "sandbox": {"excludedCommands": [word + " *" for word in SAVING_WORDS],
                    "filesystem": {"denyWrite": (
                        [] if record["KIND"] == "run" else [record["ENGINE"]])}}}
    if settings is not None:
        events.append("PreToolUse")
        skills = closedplaces.foreign_skills(record)
        places = closedplaces.closed(record, settings, (record["ENGINE"], project))
        # Not the chats of Claude Code: it reads its own long results from there.
        places += closedplaces.chat_texts("codex") + closedplaces.chat_texts("claude")[1:]
        places += sorted(skills.values())
        data["permissions"]["deny"] = ["%s(%s)" % (tool, claude_path(place))
                                       for place in places for tool in ("Read", "Edit")]
        data["permissions"]["deny"] += [
            "Edit(%s)" % claude_path(place)
            for place in closedplaces.unchanging(record, project)]
        if shelllock.look(record["ENGINE"])[0] == "wall":
            # The sandbox holds until the end of this chat. The chat cannot take it off in
            # the person's settings, nor write a hook there, which runs outside of it.
            data["sandbox"].update(enabled=True, allowUnsandboxedCommands=False,
                                   failIfUnavailable=True)
            data["permissions"]["deny"].append("Edit(%s)" % claude_path(shelllock.own_file()))
        if not hooks_are_off(record):
            # Else a chat could switch the gate off by itself: Claude Code reads the
            # settings of the person again while it runs.
            data["disableAllHooks"] = False
        data["skillOverrides"] = {name: "off" for name in sorted(skills)}
        data["crossSessionInbound"] = "refuse"
    data["hooks"] = {event: [{"hooks": [_hook(record, event, settings is not None)]}]
                     for event in events}
    return data


def hooks_are_off(record):
    """Has the person switched all hooks off before this start? Then it stays so, and
    memfor saves nothing in this chat."""
    for path in (os.path.join(closedplaces.harness_home("claude"), "settings.json"),
                 os.path.join(record["ENGINE"], ".claude", "settings.local.json")):
        try:
            with open(path, encoding="utf-8-sig") as f:
                if json.load(f).get("disableAllHooks") is True:
                    return True
        except (OSError, ValueError, AttributeError):   # none, or not to be read
            pass
    return False


def _hook(record, event, locked):
    """`onFailure`: a gate that is too slow or broken stops the chat, but only with
    another memory. Claude Code cannot stop at the start of a chat."""
    gate = os.path.join(record["ENGINE"], "scripts", "hooks", "gate.sh")
    words = [gate.replace(os.sep, "/"), event, "locked" if locked else "open", record.path]
    hook = {"type": "command", "timeout": 10, "command": " ".join(map(shlex.quote, words))}
    return dict(hook, onFailure="block") if locked and event != "SessionStart" else hook


def _open_folders(record, project):
    """Folders beside the engine in which the file tools work without a question. The own
    notes are among them: the engine's rule `Read` alone does not open them (Claude Code
    2.1.358). Not by --add-dir, which also loads the skills, commands and helpers of a
    project.
    """
    shared = os.path.join(record["REPO"], orgkeys.ORG_SHARED_DIR)
    return [f for f in (project, record["MEMORY"], shared) if f and os.path.isdir(f)]


def claude_path(path):
    """A path in a permission rule. The rule holds for the folder and all below it.

    `?` stands for any one sign. With a backslash in front, as the manual has it, a rule
    does not find a name with a backslash, a question mark or a space at its end (Claude
    Code 2.1.358). So such a rule can also close a neighbour that differs in this sign.
    """
    if re.match(r"[A-Za-z]:[\\/]", path):      # C:\\notes is /c/notes there
        path = "/" + path[0].lower() + path[2:].replace("\\", "/")
    return "/" + re.sub(r"[\\\[\]*?!]| (?=/|$)", "?", path)


_EXPORTS = [
    "Options",
    "PERSONAS",
    "SAVING_WORDS",
    "options",
    "lock_of",
    "hooks_are_off",
    "claude_path",
]

__all__ = list(_EXPORTS)
