"""agentware_lib.ops.statuscmd — `memfor status`: where this chat stands (layer: ops).

Owns: called(), its words; look(), what it knows, as one dict; what is in git here and not
on the server yet, and which files stay out of git.
Does NOT own: the decision for a team (agentware_lib.core.config.whichteam); what waits,
here and of the others, and what lies aside (agentware_lib.ops.kbgit.what_waits); on which branch a
memory is kept (ops.savebranch) and whether git sends it elsewhere now (ops.branchword);
what is a wall (ops.harnessopts.lock_of); the sentences (core.saystart and core.say).
Layer deps: ops -> core (config.mysettings, config.whichteam, mayuse, say, saystart,
startrecord) and ops (branchword, gitenv, harnessopts, kbgit, savebranch, savehidden, savelist,
staging, startcmd).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It asks no server, takes no lock and changes nothing. In a session it says nothing about
other teams, and a person with one memory never reads the word "team".
"""

import json
import os
import sys

import agentware_lib.core.cmdline as cmdline
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.kbgit as kbgit
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.staging as staging
import agentware_lib.ops.startcmd as startcmd

HELP = """usage: memfor [--team TEAM] [--repo REPO] status [--json]

Says where your notes go, what is not in git or not sent yet and why, and what closes
the other memories of this computer to your chat.
"""
_OPTIONS = ("--team", "--repo", "--harness")


def called(argv=None):
    """Run `memfor status` and return its exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    line = (cmdline.called("memfor"), "status") + tuple(argv)
    try:
        chosen, as_json = _words(argv)
        if chosen is None:
            sys.stdout.write(HELP)
            return 0
        found = look(whichteam.Typed(*[chosen.get(o) for o in _OPTIONS]), line)
    except startrecord.Refused as refused:
        refused.parts.setdefault("line", line)
        sys.stderr.write("%s\n" % refused)
        return refused.code
    sys.stdout.write(json.dumps(found, ensure_ascii=False, indent=2) + "\n" if as_json
                     else "".join(text + "\n" for text in found["said"]))
    return 0


def _words(argv):
    """({option: value}, is it for a program); (None, _) asks for the help."""
    chosen, as_json, rest = {}, False, list(argv)
    while rest:
        option, is_, value = rest.pop(0).partition("=")
        if option in ("-h", "--help"):
            return None, False
        if option == "--json" and not is_:
            as_json = True
        elif option in _OPTIONS:
            value = value if is_ else rest.pop(0) if rest else ""
            if not value.strip():
                raise startrecord.Refused("no name", option=option)
            chosen[option] = value
        else:
            raise startrecord.Refused("no option", option=option + is_ + value)
    return chosen, as_json


# --- what it knows -------------------------------------------------------------------
def look(typed, line):
    """All of it. `said` are the lines for a person; a part that does not hold for this
    person is None, so nothing about teams for one with a single memory."""
    choice = whichteam.decide(whichteam.READ, typed, line)
    if not choice.memory:
        raise startrecord.Refused("nothing set up")
    record = None
    if choice.way == "session":
        record = mayuse.may_use(choice.memory, False)
    given, stopped = (record, None) if record else _would_open(typed, line)
    several = _several(choice, given)
    out = _who(choice, record, given, several, stopped)
    more, notes = _in_git(choice)
    out.update(more)
    out["said"] += notes
    out["said"] += _lock(record, given, out) if several and given else []
    return out


def _would_open(typed, line):
    """(the record that `memfor` would write here now, or None if it would refuse; the
    program that is missing for it, as a refusal)."""
    try:
        choice = whichteam.decide(whichteam.START, typed, line)
        given = whichteam.for_record(choice, KIND="chat", ROLE="work", ENGINE=paths.REPO_ROOT,
                                     PROJECT=startcmd.project_of(None))
    except (startrecord.Refused, ValueError):
        return None, None
    try:
        startcmd.programs_are_there(choice)
    except startrecord.Refused as refused:
        refused.doing = saystart.WOULD
        refused.parts.setdefault("line", line)
        return given, refused
    return given, None


def _several(choice, given):
    try:
        settings = mysettings.load() or {}
    except mysettings.Unusable:
        settings = None
    if given is None and choice.team_id is None:      # a memory of before, no settings
        return bool(settings is None or mysettings.teams(settings))
    return mayuse.others(given or {"TEAM_ID": choice.team_id, "REPO": choice.root,
                                   "MEMORY": choice.memory}, settings)


def _who(choice, record, given, several, stopped):
    """Which chat, which memory. `given`: the record of a chat, this one or a new one;
    `stopped`: why no new one opens."""
    why = record["WHY"] if record else choice.why
    found = {"chat": bool(record), "project": None, "harness": None,
             "team": choice.team if several else None,
             "repository": choice.repository if several else None,
             "memory": choice.memory, "why": why,
             "me": choice.me or os.environ.get("AGENTWARE_USER_HANDLE") or None}
    if given:
        found.update(project=given["PROJECT"] or None, harness=given["HARNESS"])
    return dict(found, said=_chat(choice, given, found, stopped) + [_place(found)])


def _chat(choice, given, found, stopped):
    """The start line of this chat, or of a new one and whether that would open."""
    said = []
    if given:
        unnamed = found["why"] == "variable" and not choice.by   # a record names none
        said.append(saystart.start_line(given["PROJECT"], given["HARNESS"], found["team"],
                                        None if unnamed else found["why"], by=choice.by))
    if found["chat"]:
        return said
    if given and not stopped:
        return said + [saystart.told("no chat", line=say.suggest(("memfor",)))]
    return said + [saystart.told("no chat, no start")] + ([str(stopped)] if stopped else [])


def _place(found):
    kind = "place, nobody" if not found["me"] else (
        "place, several" if found["repository"] else "place")
    return saystart.told(kind, **{n: found[n] for n in ("memory", "me", "repository")})


def _lock(record, given, out):
    """What closes the other memories: a wall or a guard. `closed` of the answer is None
    if this chat was opened before there was another one."""
    kind, parts = harnessopts.lock_of(given, noted=record is not None)
    out["closed"] = None if kind is None else kind.partition(",")[0]
    run = record is not None and record["KIND"] == "run"
    if kind is None:
        return [saystart.told("lock missing, run" if run else "lock missing", team=out["team"])]
    return [saystart.told(kind, chat="this run" if run else "this chat" if record
                          else "a chat opened here", **parts)]


# --- git -----------------------------------------------------------------------------
def _in_git(choice):
    """What is not in git, not sent or left out, and the branch of the memory."""
    folder, team, area = staging._memory_of(choice.memory)
    clone = gitenv.Clone(folder)
    out = {"waits": [], "not_sent": [], "left_out": [], "branch": None, "second_copy": None,
           "closed": None}
    notes = kbgit.what_waits(choice.memory)
    out["waits"] = [situation for situation, _ in notes]
    if not clone.known:
        out["second_copy"] = False if clone.broken is None else None
    else:
        try:
            notes += _kept(clone, clone.folder(team) or ".", out)
        except (gitenv.GitError, OSError) as exc:
            notes.append(("branch, git fails", dict(reason=str(exc).strip())))
    if out["second_copy"] is False and choice.repository:
        notes.append(("no second copy", dict(repository=choice.repository)))
    return out, [say.saved(situation, **parts) for situation, parts in notes]


def _kept(clone, area, out):
    savebranch.narrow(clone)
    known = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
    files, out["left_out"] = savelist.listed(clone, area, known)
    out["left_out"] += sorted(savehidden.Waits(clone).hold(files).items())
    notes = [("left out", dict(file=path, why=why)) for path, why in out["left_out"]]
    beside = savebranch.larger(clone)
    if beside:
        asks = savebranch.not_sent(clone, beside)
        return notes + [(asks.situation, asks.parts) if clone.flat and not clone.pre else
                        ("branch, larger repository", dict(path=beside))]
    kept = savebranch.home(clone)
    if not kept:
        if not any(s.startswith("which branch") for s in out["waits"]):
            asks = savebranch.unknown(clone)
            notes.append((asks.situation, asks.parts))
        return notes
    out["branch"] = savebranch.short(kept["branch"])
    out["second_copy"] = bool(kept["remote"])
    if not kept["remote"]:
        return notes + [("is kept on, no server", dict(branch=out["branch"]))]
    elsewhere = branchword.another(clone, kept)
    notes.append((elsewhere.situation, elsewhere.parts) if elsewhere else (
        "is kept on", dict(branch=out["branch"], remote=kept["remote"],
                           goal=savebranch.short(kept["goal"]), address=kept["place"])))
    astray = [(why, dict(folder=savebranch.where(clone))) for why in _astray(clone, kept)]
    notes += astray
    server = [ref for ref in (savebranch.SERVER, savebranch.tracking(kept))
              if savebranch.known(clone, ref)]
    out["not_sent"] = _unsent(clone, kept["branch"], area, server)
    if out["not_sent"] and not elsewhere and not astray:  # else the next save sends nothing
        notes.append(("unsent", dict(n=len(out["not_sent"]), file=out["not_sent"])))
    return notes


def _astray(clone, kept):
    """Why a save would send nothing, although a server is noted: the settings of git."""
    other = savebranch.pushes(clone, kept["remote"])
    if other and other == (kept.get("elsewhere") or [""])[0]:
        return ["pushes elsewhere"]
    return ["pushes astray"] if savebranch.astray(clone, kept) else []


def _unsent(clone, branch, area, server):
    """The files in the commits of this memory that were never seen on the server."""
    if not savebranch.known(clone, branch):
        return []
    return sorted(set(gitenv.names(
        clone.top, "log", "--format=", "--name-only", "-z", "--no-renames", branch,
        *(["--not"] + server if server else []) + ["--", area])))


_EXPORTS = [
    "called",
    "look",
]

__all__ = list(_EXPORTS)
