"""agentware_lib.features.aftercommand — a command that has written a note saves and sends it (layer: features).

Owns: after(), the one save and the one send behind every command that writes into the
memory, with what is said and the exit code; before(), which puts a cut move right
before such a command reads a note; and NOT_BY_ITSELF, the commands that never do this,
with the reason of each.
Does NOT own: which commands write (agentware_lib.features.migratecmd); the list of
the written files (agentware_lib.core.wholefile); the save, the send and the sentences
(agentware_lib.ops.saver, agentware_lib.ops.savesend, agentware_lib.ops.saveanswer).
Layer deps: features -> core (config, kblayout, notenames, orgkeys, say, startrecord,
wholefile), ops (gitenv, saveanswer, savelists, saver, savesend, staging, typedword) and features
(migratecmd).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A writer is in no way different from today: it writes its file and ends. Only cli.main
calls this module, so no command can forget it. The lock of the lists is not held here:
a send may take as long as the server does, and the next writer waits ten seconds.
"""

import argparse
import os
import sys

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.say as say
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.wholefile as wholefile
import agentware_lib.features.migratecmd as migratecmd
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.savelists as savelists
import agentware_lib.ops.saver as saver
import agentware_lib.ops.savesend as savesend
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
}
ASIDE = 1  # the exit code: saved, but this text lies on the shelf


def _saves(func):
    return (func in migratecmd._kb_writer_funcs()
            and func not in migratecmd._resolve_targets(NOT_BY_ITSELF)
            and config.resolve_kb_autocommit() != "0")


def before(func):
    """A command that writes begins: it must not read half of a cut move."""
    if not _saves(func):
        return  # it asks for no memory here: a server says a refusal to each question
    kdir = config.resolve_knowledge_dir()
    if kdir and os.path.isdir(kdir):
        typedword.finish_move(kdir)


# --- the files ---------------------------------------------------------------
def _in_git(clone, folder):
    """{the name git has for it: its text} of all that the command wrote for git."""
    top = os.path.realpath(clone.top if clone.known else folder)
    out = {}
    for path, text in wholefile.written().items():
        above, name = os.path.split(path)
        full = os.path.join(os.path.realpath(above), name)
        if full.startswith(top.rstrip(os.sep) + os.sep):
            out[os.path.relpath(full, top).replace(os.sep, "/")] = text
    return out


def _inner(clone, path):
    """The path inside its team, `shared/` or a flat memory; None: beside them."""
    if clone.known:
        return clone.inner(path)
    parts = path.split("/")
    if parts[0] == orgkeys.ORG_TEAMS_DIR:
        return "/".join(parts[2:]) or None
    return path


def _by_team(clone, files):
    """{team, None for a flat memory: {file: text}}, and the files for all teams."""
    teams, shared = {}, []
    for path, text in files.items():
        inner = _inner(clone, path)
        if not inner or notenames.local(inner) or wholefile.is_side_file(path):
            continue
        team = clone.team_of(path) if clone.known else None
        if clone.known and not clone.flat and team is None:
            shared.append(path)
        else:
            teams.setdefault(team, {})[path] = text
    return teams, shared


def _note_first(files):
    """It is what the person has just written; the lists of the memory come after it."""
    return sorted(files, key=lambda path: (
        os.path.basename(path).startswith("."),
        path.split("/")[-2:][0] not in kblayout.KNOWLEDGE_SUBDIRS, path))


# --- the save ----------------------------------------------------------------
def _title(clone):
    def title(files):
        return staging._kb_commit_subject(
            argparse.Namespace(), [clone.inner(f) or f for f in files]
            if clone.known else files) or "chore(kb): save"
    return title


class _Save:
    """One save and one send. What is known of them stays here if either fails."""

    def __init__(self, folder, team, wrote):
        self.folder, self.team, self.wrote = folder, team, wrote
        self.answer, self.sent = None, None

    def go(self):
        clone = gitenv.Clone(self.folder)
        self.answer = saver.save(self.folder, self.team, wrote=self.wrote,
                                 title=_title(clone))
        self.answer.notes += savelists.renew(
            clone, savelists.touched(clone, self.answer.came))
        # A save that has made no commit says why. Then there is nothing to send.
        if config.resolve_kb_push() != "0" and not (
                self.answer.failed and self.answer.commit is None):
            self.sent = savesend.send(self.folder, self.team, self.answer,
                                      saveanswer.me())

    def files(self):
        return _note_first(self.answer and self.answer.wrote or self.wrote)

    def run(self, code):
        """-> (the lines for the person, the exit code)."""
        try:
            self.go()
            lines = saveanswer.lines(self.folder, self.team, self.answer, self.sent,
                                     self.files())
            laid = saveanswer.aside(self.answer, self.sent, self.files())
            return lines, ASIDE if laid and not code else code
        except Exception as exc:  # the note is written, and the command has done its work
            saver.reason_of(exc)
            return saveanswer.faults(
                saveanswer.log_of(self.folder, self.team), saveanswer.true_of(
                    self.folder, self.answer, self.sent, self.files()),
                self.files()), code


def _closed(folder, teams):
    """The teams that this session may not write into. No command writes there; if one
    did, its files stay as they are, and no save of this session takes them along."""
    out = []
    for team in filter(None, teams):
        try:
            sessionplace.may_write(os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team))
        except startrecord.Refused:
            out.append(team)
    return out


def _all(kdir, code):
    """Save what the command has written, team by team, the caller's last."""
    folder, mine, _area = staging._memory_of(kdir)
    clone = gitenv.Clone(folder)
    teams, shared = _by_team(clone, _in_git(clone, folder))
    lines = [say.saved("shared", file=_note_first(shared), shared=os.path.join(
        folder, orgkeys.ORG_SHARED_DIR))] if shared else []
    for team in _closed(folder, teams):
        teams.pop(team)
    for team in sorted(teams, key=lambda name: (name == mine, name or "")):
        more, code = _Save(folder, team, teams[team]).run(code)
        lines += more
    return lines, code


def after(func, code):
    """The command has ended with `code` -> the exit code, once its notes are saved.

    0 written, 1 saved but laid aside; what the command has refused stays refused.
    """
    if not wholefile.written() or not _saves(func):
        return code
    kdir = config.resolve_knowledge_dir()
    if not kdir or not os.path.isdir(kdir):
        return code
    try:
        lines, code = _all(kdir, code)
    except Exception as exc:  # a program error here is no error of the command
        saver.reason_of(exc)
        lines = saveanswer.faults(os.path.join(kdir, *saveanswer.LOG_REL.split("/")),
                                  "the note is written")
    if lines:
        sys.stderr.write("\n".join(dict.fromkeys(lines)) + "\n")
    return code


_EXPORTS = [
    "NOT_BY_ITSELF",
    "ASIDE",
    "before",
    "after",
]

__all__ = list(_EXPORTS)
