"""agentware_lib.features.aftercommand — a command that has written a note saves and sends it (layer: features).

Owns: after(), the one save and the one send behind every command that writes into the
memory, with what is said and the exit code; refused(), how a refused command ends, by what is
true of its notes; before(), which puts a cut move right before such a command reads a
note; and NOT_BY_ITSELF, the commands that never do this, with the reason of each.
Does NOT own: which commands write (agentware_lib.features.migratecmd); the list of
the written files (agentware_lib.core.wholefile); the save and the send themselves
(agentware_lib.ops.savewritten).
Layer deps: features -> core (config, config.sessionplace, filelock, notenames, orgkeys,
placecheck, say, saystart, sayteam, startrecord, teamid, wholefile),
ops (gitenv, saveanswer, saver, savesend, savewritten, staging, typedword) and features
(migratecmd).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A writer is in no way different from today: it writes its file and ends. Only cli.main
calls this module, so no command can forget it. The lock of the lists is not held here:
a send may take as long as the server does, and the next writer waits ten seconds.
"""

import os
import sys

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.filelock as filelock
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.sayteam as sayteam
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.features.migratecmd as migratecmd
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.saver as saver
import agentware_lib.ops.savesend as savesend  # noqa: F401 — its tests reach it here
import agentware_lib.ops.savewritten as savewritten
import agentware_lib.ops.staging as staging
import agentware_lib.ops.typedword as typedword

_WORD = "it is itself the word that saves, sends or receives"
#: These write into the memory and save nothing by themselves.
NOT_BY_ITSELF = {
    ("agentware_lib.ops.staging", "cmd_kb_git_commit"): _WORD,
    ("agentware_lib.ops.kbpull", "cmd_kb_git_pull"): _WORD,
    ("agentware_lib.ops.kbsync", "cmd_kb_git_push"): _WORD,
    ("agentware_lib.ops.fleet.fleetshard", "cmd_fleet_emit"):
        "the loop calls it at its end, and saves this one folder itself",
    ("agentware_lib.features.dream", "cmd_dream"):
        "it runs at night over the whole memory and has a commit and a push of its own",
    ("agentware_lib.ops.checkupcmd", "cmd_checkup"):
        "it only looks, and what it writes is a report that the next save takes along",
    ("agentware_lib.ops.team", "cmd_team"):
        "it saves and sends itself, with the member list, and looks whether the team is "
        "its own on the server",
}
_BESIDE = ("it lies beside the teams of this memory, and each save takes only what lies in "
           "one of them. The setting of this terminal leads to the memory, not to a team")
_CLOSED = "this session may not write into that memory. The file is there and not in git"
ASIDE = savewritten.ASIDE
_note_first = savewritten.note_first
#: What a new version of the engine has written into the memory before the command began.
_EARLIER = set()


def _saves(func):
    return (func in migratecmd._kb_writer_funcs()
            and func not in migratecmd._resolve_targets(NOT_BY_ITSELF)
            and config.resolve_kb_autocommit() != "0")


def before(func):
    """A command that writes begins: it must not read half of a cut move.

    -> the memory that the settings name now. after() wants it back.
    """
    _EARLIER.clear()
    _EARLIER.update(wholefile.written())
    if not _saves(func):
        return None  # it asks for no memory here: a server says a refusal to each question
    kdir = config.resolve_knowledge_dir()
    if kdir and os.path.isdir(kdir):
        typedword.finish_move(kdir)
    return kdir


# --- the files ---------------------------------------------------------------
def _inner(clone, path):
    """The path inside its team, `shared/` or a flat memory; None: beside them."""
    if clone.known:
        return clone.inner(path)
    parts = path.split("/")
    if parts[0] == orgkeys.ORG_TEAMS_DIR:
        return "/".join(parts[2:]) or None
    return path


def _by_team(clone, files):
    """{team, None for a flat memory: {file: text}}, the files for all teams, and the notes
    that lie beside the teams: a setting leads to the top of a memory that has some.
    """
    teams, shared, beside = {}, [], []
    for path, text in files.items():
        inner = _inner(clone, path)
        name = path[len(clone.pre):] if clone.known else ""
        if inner is None and notenames.own_place(name) and not notenames.local(name):
            beside.append(path)
        if not inner or notenames.local(inner) or wholefile.is_side_file(path):
            continue
        team = clone.team_of(path) if clone.known else None
        if clone.known and not clone.flat and team is None:
            shared.append(path)
        else:
            teams.setdefault(team, {})[path] = text
    return teams, shared, beside


# --- the save ----------------------------------------------------------------
def _closed(folder, teams):
    """{team: why} for those that this session may not write into, or not any more. Their
    files stay as they are, and no save of this session takes them along."""
    out = {}
    for team in filter(None, teams):
        try:
            sessionplace.may_write(os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team))
        except startrecord.Refused as refused:
            if not _has_left(refused, folder, team):
                out[team] = refused
    return out


def _has_left(refused, folder, team):
    """Is it the session's own team, which has a new name since the command has written?
    What is left of its folder has no id. The save follows that id, so the note goes to
    the same team (ops.savehome)."""
    at = os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team)
    return (refused.situation == "id gone"
            and os.path.realpath(refused.parts["path"]) == os.path.realpath(at)
            and not os.path.lexists(os.path.join(at, teamid.FILE)))


def _named_now(begun):
    """The memory that the settings name now, or if they name none any more, the one with
    which the command has begun: there it has written."""
    try:
        return config.resolve_knowledge_dir()
    except startrecord.Refused:
        return begun


def _written_into(places):
    """Of the memories that the settings named, before the command and after it, the one
    into which it has written. Somebody may have changed them meanwhile, or it did.
    """
    begun, kdir = places[0], places[-1]
    if begun == kdir:
        return kdir
    folder = staging._memory_of(begun)[0]
    return begun if savewritten.files_for_git(gitenv.Clone(folder), folder) else kdir


def _all(kdir, code):
    """Save what the command has written, team by team, the caller's last."""
    folder, mine, _area = staging._memory_of(kdir)
    clone = gitenv.Clone(folder)
    teams, shared, beside = _by_team(clone, savewritten.files_for_git(clone, folder))
    lines = [say.saved("left out", file=_note_first(beside), why=_BESIDE)] if beside else []
    lines += [say.saved("shared", file=_note_first(shared), shared=os.path.join(
        folder, orgkeys.ORG_SHARED_DIR))] if shared else []
    for team, why in _closed(folder, teams).items():
        files, code = teams.pop(team), code or 1
        if team == mine:
            lines += [savewritten.stopped(folder, files), _half(why)]
        else:  # no command writes there; if one did, the person hears it
            lines.append(say.saved("left out", file=_note_first(files), why=_CLOSED))
    for team in sorted(teams, key=lambda name: (name == mine, name or "")):
        more, code = savewritten.Save(folder, team, teams[team]).run(code)
        lines += more
    return lines, code


def after(func, code, begun=None, told=None):
    """The command has ended with `code` -> the exit code, once its notes are saved.

    begun: what before() has answered. told: what the caller says himself.
    0 written, 1 saved but laid aside; what the command has refused stays refused.
    """
    if not wholefile.written() or not _saves(func):
        return code
    command = sessionplace.Command.now
    refused = command.refused if command is not None else None
    places = [p for p in (begun, _named_now(begun)) if p and os.path.isdir(p)]
    if not places:
        return code
    kdir = places[-1]
    try:
        kdir = _written_into(places)
        lines, code = _all(kdir, code)
    except Exception as exc:  # a program error here is no error of the command
        saver.reason_of(exc)
        lines = saveanswer.faults(kdir, "the note is written")
    if command is not None:
        # Whatever was refused since is said, or is an answer to the next command.
        command.refused = refused
    lines = [line for line in dict.fromkeys(lines) if line != told]
    if lines:
        sys.stderr.write("\n".join(lines) + "\n")
    return code


def _notes(begun):
    """(the memory, {file: text} of what the command has written there, without the lists)."""
    try:
        folder = staging._memory_of(begun)[0]
        clone = gitenv.Clone(folder)
        files = savewritten.files_for_git(clone, folder)
        teams, shared, beside = _by_team(clone, files)
    except Exception:  # git itself fails, and the files lie there all the same
        return begun, {os.path.relpath(path, begun).replace(os.sep, "/"): text
                       for path, text in wholefile.written().items()}
    names = {name for team in teams.values() for name in team}.union(shared, beside)
    return folder, {name: files[name] for name in names}


def _half(exc, half=saystart.HALF_DONE):
    """What a refusal says; `half`: its last sentence, if something was written before it."""
    if isinstance(exc, placecheck.Gone):
        return sayteam.wrong_place(exc.wrong, half or True)
    if isinstance(exc, filelock.NoLock):
        return say.no_lock(exc.situation, half, folder=exc.folder, seconds=exc.seconds,
                           reason=exc.reason)
    if half:
        exc.doing = saystart.HALF
    return str(exc)


def refused(exc, func=None, begun=None):
    """A refusal has ended the command -> the exit code. The one place that says how it ends:
    if it has written notes before, they are saved as after any other command, and what is
    true of them is said, with exit code 1. Only else is "Nothing was saved" so.
    """
    begun = begun or _named_now(None)
    wrote = begun and set(wholefile.written()) - _EARLIER
    folder, notes = _notes(begun) if wrote else (begun, {})
    ending = _half(exc, saystart.HALF_DONE if notes else None)
    sessionplace.answered()  # said here, and not once more at the end of the line
    if notes and _saves(func):
        after(func, 1, begun, ending)
    elif notes:
        sys.stderr.write(savewritten.stopped(folder, notes) + "\n")
    sys.stderr.write(ending + "\n")
    return 1 if notes else getattr(exc, "code", 125)


_EXPORTS = [
    "NOT_BY_ITSELF",
    "ASIDE",
    "before",
    "after",
    "refused",
]

__all__ = list(_EXPORTS)
