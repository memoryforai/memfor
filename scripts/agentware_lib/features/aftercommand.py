"""agentware_lib.features.aftercommand — a command that has written a note saves and sends it (layer: features).

Owns: after(), the one save and the one send behind every command that writes into the
memory, with what is said and the exit code; cut(), the same for one that was refused half way;
before(), which puts a cut move right
before such a command reads a note; and NOT_BY_ITSELF, the commands that never do this,
with the reason of each.
Does NOT own: which commands write (agentware_lib.features.migratecmd); the list of
the written files (agentware_lib.core.wholefile); the save and the send themselves
(agentware_lib.ops.savewritten).
Layer deps: features -> core (config, config.sessionplace, notenames, orgkeys, say, saystart,
startrecord, teamid, wholefile),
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
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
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


def _saves(func):
    return (func in migratecmd._kb_writer_funcs()
            and func not in migratecmd._resolve_targets(NOT_BY_ITSELF)
            and config.resolve_kb_autocommit() != "0")


def before(func):
    """A command that writes begins: it must not read half of a cut move.

    -> the memory that the settings name now. after() wants it back.
    """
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
    """The teams that this session may not write into. No command writes there; if one
    did, its files stay as they are, no save of this session takes them along, and the
    person hears it."""
    out = []
    for team in filter(None, teams):
        try:
            sessionplace.may_write(os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team))
        except startrecord.Refused as refused:
            if not _has_left(refused, folder, team):
                out.append(team)
    return out


def _has_left(refused, folder, team):
    """Is it the session's own team, which has a new name since the command has written?
    What is left of its folder has no id. The save follows that id, so the note goes to
    the same team (ops.savehome)."""
    at = os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team)
    return (refused.situation == "id gone"
            and os.path.realpath(refused.parts["path"]) == os.path.realpath(at)
            and not os.path.lexists(os.path.join(at, teamid.FILE)))


def _new_name(refused, begun):
    """Is that all that is refused, for the memory with which the command has begun?"""
    if refused is None or not begun:
        return False
    folder, team, _area = staging._memory_of(begun)
    return bool(team) and _has_left(refused, folder, team)


def _named_now(begun):
    """The memory that the settings name now."""
    try:
        return config.resolve_knowledge_dir()
    except startrecord.Refused as refused:
        if not _new_name(refused, begun):
            raise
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
    for team in _closed(folder, teams):
        lines.append(say.saved("left out", file=_note_first(teams.pop(team)), why=_CLOSED))
        code = code or 1
    for team in sorted(teams, key=lambda name: (name == mine, name or "")):
        more, code = savewritten.Save(folder, team, teams[team]).run(code)
        lines += more
    return lines, code


def after(func, code, begun=None):
    """The command has ended with `code` -> the exit code, once its notes are saved.

    begun: what before() has answered.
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
    if command is not None and _new_name(command.refused, begun):
        # The note is written. That the team has moved since is an answer to the next one.
        command.refused = refused
    if lines:
        sys.stderr.write("\n".join(dict.fromkeys(lines)) + "\n")
    return code


def cut(func, refused, begun):
    """A refusal has ended the command. If it has written a note before that, and the team
    has got its new name meanwhile, "Nothing was saved" is not so: the note is saved, and
    the exit code is 1, for nobody knows what else the command had to do.
    """
    if not wholefile.written() or not _saves(func) or not _new_name(refused, begun):
        raise refused
    sessionplace.answered()
    after(func, 1, begun)
    refused.doing = saystart.HALF
    sys.stderr.write("%s\n" % refused)
    return 1


_EXPORTS = [
    "NOT_BY_ITSELF",
    "ASIDE",
    "before",
    "after",
    "cut",
]

__all__ = list(_EXPORTS)
