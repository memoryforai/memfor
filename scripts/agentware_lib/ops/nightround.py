"""agentware_lib.ops.nightround — a scheduled line goes to each of my memories (layer: ops).

Owns: goes_round(), whether this command of the night is for all of them; go(), one visit
after the other: every team of settings.json with a start record of its own (KIND=job),
and a memory of the old kind without one; folders(), where they lie; log_folder() and
make_log_folder(), where the scheduler writes.
Does NOT own: what is done in a memory (features.dream, ops.tickcmd: each visit is that
same command in a process of its own); which teams there are (core.config.whichteam); the
record (core.startrecord).
Layer deps: ops -> core only.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A computer has one scheduled job, and it has no default: a team that nobody chose for the
terminal must not be left out every night. A process of its own for each, because a
session is locked to one memory, and because one that falls must not stop the others.
Without settings.json nobody goes round, and every line of a scheduler does what it did.
"""

import json
import os
import subprocess
import sys

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.jobrecord as jobrecord
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord

Refused = startrecord.Refused
#: Only a visit has it. Each one is told its memory as well; but if that were ever lost on the
#: way, every visit would begin the whole round again, without an end.
_VISIT = "MEMFOR_NIGHT_VISIT"


def goes_round():
    """Is there a memory in the settings, and has nobody said which one? A session, a
    typed word and a variable say it."""
    if os.environ.get(_VISIT) or not whichteam.nobody_says():
        return False
    data = mysettings.load()
    return bool(mysettings.teams(data) or data.get("flat"))


def go(args):
    """Do this command, `dream` or `tick`, once in each memory. -> the exit code: the first
    one that is not 0. What one memory refuses is said, and the next one has its turn."""
    data, line = mysettings.load(), _line(args)
    memories = _memories(data, line)
    several, answers, code = len(memories) > 1, [], 0
    for name, choice in memories:
        ended, said, wrong = _visit(choice, data, line)
        code = code or ended
        sys.stderr.write(wrong)
        if several and args.format == "json":
            answers.append({"memory": name, "code": ended, "answer": _answer(said)})
        else:
            sys.stdout.write(("%s:\n" % name if several else "") + said)
            sys.stdout.flush()
    if answers:
        json.dump({"memories": answers}, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    return code


def folders():
    """The folder of each memory that can be visited, for a question to them all. None
    without settings, or if nobody can read them: whoever needs a team hears of that."""
    try:
        data = mysettings.load()
        found = _memories(data, []) if data else []
    except (mysettings.Unusable, Refused):
        return []
    return [choice.memory for _name, choice in found if not isinstance(choice, Refused)]


def _line(args):
    """The words of this command once more."""
    words = [args.command]
    for name in ("dry_run", "force"):
        words += ["--" + name.replace("_", "-")] if getattr(args, name, False) else []
    if getattr(args, "steps", None):
        words += ["--steps", args.steps]
    return words + ["--format", args.format]


def _answer(said):
    try:
        return json.loads(said)
    except ValueError:
        return said or None


def _memories(data, line):
    """[(its name, its Choice or its Refused)], the memory of the old kind last."""
    found = [(mysettings.short_name(data, team), choice)
             for team, choice in whichteam.every(whichteam.READ, ["agentware"] + line)]
    flat = data.get("flat")
    if flat:
        found.append((flat, whichteam.Choice("flat", "default", memory=flat)
                      if os.path.isdir(flat) else _gone(flat)))
    return found


def _gone(folder):
    situation, parts = oldplace.gone(folder)
    return Refused(situation, **parts)


def _visit(choice, data, line):
    """(exit code, what it said, what it said was wrong)."""
    record = None
    try:
        if isinstance(choice, Refused):
            raise choice
        environ = {name: value for name, value in os.environ.items()
                   if name not in jobrecord.OF_A_CHAT}
        environ[_VISIT] = "1"
        if choice.way == "flat":
            environ[config.CONFIG_KEY] = choice.memory
        else:
            record = _record(choice, data)
            environ.update(startrecord.handover(record))
        done = subprocess.run([sys.executable, paths.CLI_SELF] + line, env=environ,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        return (done.returncode,) + tuple(
            text.decode("utf-8", "replace").replace("\r\n", "\n")
            for text in (done.stdout, done.stderr))
    except Refused as refused:
        return refused.code, "", "%s\n" % refused
    finally:
        jobrecord.forget(record)


def _record(choice, data):
    """No harness is opened at night. A record names one all the same, so it is the usual
    one of this person, or the first that is set up."""
    ready = data.get("harnesses", {})
    usual = [data.get("default", {}).get("harness")] + sorted(ready) + ["claude"]
    harness = next(h for h in usual if h in startrecord.ONE_OF["HARNESS"])
    row = ready.get(harness)
    return startrecord.write(whichteam.for_record(
        choice._replace(harness=harness, program=str(
            row.get("program") or "") if isinstance(row, dict) else ""),
        KIND="job", ROLE="work"))


def log_folder():
    """Where the one scheduled line writes what it says. With settings it is the same
    folder whoever is visited: the health step of `dream` compares the line, and would put
    in another one in each memory. It lies among the private files and has no id, so it is
    closed to the chats of every team: it tells of all of them."""
    if mysettings.is_there():
        return os.path.join(_private(), kblayout.NIGHT_LOGS)
    kdir = config.resolve_knowledge_dir()
    return kblayout.logs_dir(kdir) if kdir else os.path.join(
        os.path.expanduser("~"), ".agentware", "logs")


def make_log_folder():
    """Before the first run: launchd does not make it. A private one is open to nobody else."""
    folder = log_folder()
    if folder.startswith(_private() + os.sep):
        kblayout.make_private(folder)
    os.makedirs(folder, exist_ok=True)


def _private():
    return os.path.join(paths.memfor_home(), "private")


_EXPORTS = [
    "goes_round",
    "go",
    "folders",
    "log_folder",
    "make_log_folder",
]

__all__ = list(_EXPORTS)
