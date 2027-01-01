"""agentware_lib.ops.runstart — the record of one run, and how a run opens a harness (layer: ops).

Owns: called(), behind `scripts/loop/record.sh`: `begin` decides which team, harness and
memory `./agentware.sh` works with, writes the record (KIND=run) and says to bash which
variables go and come; `open` and `show`, one harness for one step; `check`, did our hook
run in Claude Code; `forget`, for a run that never began. helper(), the line with which a
command of the run (the review) opens its harness.
Does NOT own: which team is meant (agentware_lib.core.config.whichteam); the options of
each harness (ops.harnessopts); its variables, and the one place that opens it
(ops.startcmd); the steps themselves and their models (scripts/loop/*.sh).
Layer deps: ops -> core, ops (gitenv, harnessopts, startcmd).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A run belongs to one memory from its start to its end, also when the chat that has started
it is gone. Without `~/.memfor/settings.json`, and in a memory of the old kind, there is no
record, `begin` says nothing, and the run is the one of before.
"""

import os
import re
import shlex
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.startcmd as startcmd

Refused = startrecord.Refused

#: What the loop does without a question. Today's loop has the same words (spawn.sh).
_ALONE = {"claude": ["-p", "--dangerously-skip-permissions"],
          "codex": ["exec", "--dangerously-bypass-approvals-and-sandbox"]}
#: Such a model is one of Claude Code; Codex works with its own then.
_OF_CLAUDE = re.compile(r"haiku|sonnet|opus|fable|claude|anthropic", re.I)
_REFUSED = ".refused"


def called(argv):
    """Do one of the words above and return its exit code; 125 for a refusal."""
    word, rest = argv[0], argv[1:]
    try:
        return {"begin": _begin, "open": _open, "show": _show, "check": _check,
                "forget": _forget}[word](*rest)
    except Refused as refused:
        refused.doing = saystart.RUN
        text = str(refused)
        if word == "open":
            _note(text)
        sys.stderr.write(text + "\n")
        return refused.code


# --- the start -----------------------------------------------------------------------
def _begin(pid, plan, team, repo, harness):
    """`pid`: the process of the loop, whose end is the end of the run. The answer is for
    `eval`: nothing if this run has no record."""
    typed = whichteam.Typed(team, repo, harness)
    line = ["./agentware.sh", plan] + [word for option, value in zip(
        ("--team", "--repo", "--harness"), typed) if value for word in (option, value)]
    # Before `memfor setup` a folder without a note is the loop's own business, as ever.
    choice = whichteam.decide(whichteam.RUN, typed, line,
                              makes=not os.path.exists(mysettings.path()))
    wanted = harness or os.environ.get("MEMFOR_HARNESS", "").strip()
    if choice.team_id is None:
        _print(_without_record(wanted))
        return 0
    project = _project()
    given = whichteam.for_record(choice, KIND="run", ROLE="work", PROJECT=project, PLAN=plan)
    if choice.way == "session":
        given["PARENT"] = startrecord.current()["ID"]
    mayuse.may_start(given)
    startcmd.programs_are_there(choice)
    try:
        startrecord.clean_up()
    except OSError:     # what is old can go at the next start
        pass
    try:
        record = startrecord.write(given, pid=int(pid))
    except OSError as exc:
        raise Refused("no record", reason=exc.strerror or str(exc)) from None
    try:
        if record["HARNESS"] == "claude" and harnessopts.hooks_are_off(record):
            raise Refused("no hook, run")
        _print(_for_bash(record, wanted))
        startcmd.say_start(choice, record)
    except BaseException:
        startrecord.forget(record)
        raise
    return 0


def _without_record(wanted):
    """As before. Only a harness that somebody has named holds here too, for all steps."""
    if not wanted or mysettings.load() is None:
        return []
    if wanted not in saystart.HARNESSES:
        raise Refused("no harness", word=wanted,
                      each=[{"--harness": name} for name in saystart.HARNESSES])
    return ["export AGENTWARE_CLI=" + wanted, "RUN_HARNESS=" + wanted]


def _project():
    """The folder from which somebody has called the loop, "" for none."""
    folder = os.environ.get("AGENTWARE_INVOKED_FROM", "").strip()
    try:
        return startcmd.project_of(folder) if folder else ""
    except Refused:     # it is gone: a run needs none
        return ""


def _for_bash(record, wanted):
    """The loop and all that it starts get what a harness gets, but for the PATH: there a
    program that only the settings know comes last, so that `command -v` finds it."""
    env = startcmd.environment(record, record["PROJECT"])
    lines = ["unset " + name for name in sorted(os.environ)
             if name not in env and re.fullmatch(r"[A-Za-z_]\w*", name)]
    lines += ["export %s=%s" % (name, shlex.quote(value)) for name, value in sorted(env.items())
              if value != os.environ.get(name) and name not in ("PATH", "PWD")]
    lines += ["RUN_RECORD=" + record["ID"], "RUN_CLOUD=" + record["HARNESS"],
              "RUN_HARNESS=" + shlex.quote(wanted)]
    for name in saystart.HARNESSES:
        program = _set_up(name)
        if program and not gitenv.find_program(name, os.environ):
            lines.append("run_finds " + shlex.quote(os.path.dirname(program)))
    return lines


def _set_up(name):
    """The program of this harness by the settings, or None."""
    row = (mysettings.load() or {}).get("harnesses", {}).get(name)
    program = row.get("program") if isinstance(row, dict) else None
    return program if os.path.isfile(str(program or "")) else None


def _print(lines):
    """Bash reads it: LF on every system, and the names of folders sign for sign."""
    sys.stdout.flush()
    sys.stdout.buffer.write(os.fsencode("".join(line + "\n" for line in lines)))
    sys.stdout.buffer.flush()


# --- one step ------------------------------------------------------------------------
def _open(persona, harness, *words):
    """This program becomes the harness (on Windows it waits for it): startcmd."""
    record = _record_of(_mine(), harness)
    argv, env, says = _prepared(record, persona, words, os.environ)
    sys.stderr.write("".join(line + "\n" for line in says))
    return startcmd.open_harness(argv, env)


def _show(persona, harness, *words):
    """The line of _open(), for a dry run."""
    argv, _env, _says = _prepared(_record_of(_mine(), harness), persona, words, os.environ)
    _print([" ".join(map(shlex.quote, argv))])
    return 0


def _mine():
    record = startrecord.may_use(None, False)
    if record is None:
        raise Refused("lost start")
    return record


def _prepared(record, persona, words, environ):
    """(program and arguments, variables, lines for the person). `words` end with the
    text for the model, and may hold the option `--agent` of before."""
    words = list(words)
    if "--agent" in words[:-1]:
        at = words.index("--agent")
        del words[at:at + 2]
    if record["HARNESS"] == "codex":
        words.insert(len(words) - 1, "--")
    wanted = harnessopts.options(record, record["PROJECT"], record["ROLE"], words, persona)
    return ([record["PROGRAM"]] + list(wanted.argv),
            startcmd.environment(record, record["PROJECT"], wanted.environ, environ),
            wanted.says)


def _record_of(record, harness):
    """The record under which this harness works. A step of a run can belong to the other
    one: a setting for one phase, or a model in the plan. A chat of Codex cannot save under
    a record of Claude Code, so such a step gets a record of its own: the same run in all
    but the program, and it ends with it. So does what a chat starts by itself: the files
    beside its own record say how that chat was opened."""
    if harness == record["HARNESS"] and record["KIND"] != "chat":
        return record
    for one in startrecord.records():
        if one["PARENT"] == record["ID"] and one["HARNESS"] == harness \
                and one["PID"] == record["PID"] and one["BEGAN"] == record["BEGAN"]:
            return one
    program = _set_up(harness) or gitenv.find_program(harness, os.environ)
    if program is None:
        raise Refused("harness not set up", harness=saystart.HARNESSES[harness], word=harness)
    calling = {name[len("GIT_PASS_"):]: value for name, value in record.items()
               if name.startswith("GIT_PASS_")}
    given = {name: record[name] for name in startrecord.GIVEN + ("PLAN",) if name in record}
    if record["KIND"] == "chat":
        given["KIND"] = "job"
    return startrecord.write(dict(given, HARNESS=harness, PROGRAM=program, PARENT=record["ID"]),
                             pid=int(record["PID"]), environ=dict(calling, PATH=record["GIT_PATH"]))


def helper(persona, prompt, model, environ):
    """(program and arguments, variables) for a harness that a command of memfor starts
    and reads, None outside of a session. `prompt` None: it comes by the standard input.
    """
    record = startrecord.may_use(None, False)
    if record is None:
        return None
    record = _record_of(record, record["HARNESS"])
    words = list(_ALONE[record["HARNESS"]])
    if record["HARNESS"] == "codex":
        model = None if _OF_CLAUDE.search(str(model or "")) else model
        prompt = "-" if prompt is None else prompt
    words += ["--model", str(model)] if model else []
    if prompt is None:
        argv, env, _says = _prepared(record, persona, words + [""], environ)
        return argv[:-1], env
    argv, env, _says = _prepared(record, persona, words + [prompt], environ)
    return argv, env


# --- after a step --------------------------------------------------------------------
def _note(text):
    """The loop reads the output of a step only for its promise, so a refusal waits here
    until `check` says it."""
    path = os.environ.get(startrecord.VARIABLE, "").strip()
    if path.endswith(".env") and os.path.isfile(path):
        wholefile.write_whole(path[:-len(".env")] + _REFUSED, text + "\n", 0o600)


def _check(phase):
    """Was a step refused, or has Claude Code run without our hook? Then the run ends."""
    record = startrecord.current()
    if record is None:
        raise Refused("lost start")
    try:
        with open(record.beside(_REFUSED), encoding="utf-8") as f:
            sys.stderr.write(f.read())
        return Refused.code
    except FileNotFoundError:
        pass
    steps = [one for one in startrecord.records()
             if record["ID"] in (one["ID"], one["PARENT"]) and one["PID"] == record["PID"]]
    opened = [one for one in steps if os.path.exists(one.beside(".claude.json"))]
    if opened and not _has_a_chat({one["ID"] for one in opened}, record.written):
        raise Refused("no hook, run" if phase == "pre" else "no hook, run ends")
    return 0


def _has_a_chat(numbers, since):
    """Has the hook noted a chat of one of these starts?"""
    try:
        with os.scandir(startrecord.chats()) as found:
            names = [e.name for e in found if e.stat().st_mtime >= int(since)]
    except OSError:
        return False
    for name in names:
        try:
            known = startrecord.chat(name)
        except Refused:     # no chat file, or one that is written just now
            continue
        if known and known.get("START") in numbers:
            return True
    return False


def _forget():
    """The run has not begun (a dry run, a wrong option): nothing of it stays."""
    record = startrecord.current()
    if record is not None and record["KIND"] == "run":
        for one in startrecord.records():
            if one["PARENT"] == record["ID"] and one["PID"] == record["PID"]:
                startrecord.forget(one)
        startrecord.forget(record)
    return 0


_EXPORTS = [
    "called",
    "helper",
]

__all__ = list(_EXPORTS)
