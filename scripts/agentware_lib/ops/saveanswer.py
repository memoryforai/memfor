"""agentware_lib.ops.saveanswer — what a person reads after a save (layer: ops).

Owns: lines(), all that is said of one save and the send after it, with the files that
the command has written; faults(), what is said when memfor itself has failed, with the
trace in the log of the memory; aside(), whether one of these files lost to the
server's text; and me(), who asks.
Does NOT own: the sentences (agentware_lib.core.say); what became of the note
(agentware_lib.ops.saver, agentware_lib.ops.savesend); when a command saves
(agentware_lib.features.aftercommand); the words of `kb-git`
(agentware_lib.ops.typedword).
Layer deps: ops -> core (dates, kblayout, orgkeys, routing, say, startrecord) and ops (fetchedlook, gitenv,
gitobjects, savebranch, savehome, saver).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Three words decide everything here: "written" is on this disk, "saved" is in git on
this computer, "sent" is on the server. None of them is said before it is true, and
none is taken back by something that went wrong afterwards.
"""

import os
import platform
import sys

import agentware_lib.core.dates as dates
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.routing as routing
import agentware_lib.core.say as say
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savehome as savehome
import agentware_lib.ops.saver as saver

#: Only on this computer: no log ever goes into git (core.kblayout says where it lies).
LOG_REL = "logs/memfor-errors.log"
#: The server's text stands, and mine lies on the shelf.
_ASIDE = ("lost a conflict", "cut move, kept", "no text", "name taken", "team gone",
          "plan held", "plan changed", "lost then")


def me(name=None):
    """Who asks: for a locked team and for the member list. None if nobody knows. In a
    chat it is the chat: another one of the same person may have locked the team. `name`:
    who it is in this memory, if the caller knows it better than the settings."""
    record = startrecord.current()
    try:
        name = name or routing.resolve_user_handle()
    except startrecord.Refused:
        if record is None:
            raise
        name = record["ME"]  # its team has a new name since, or it has ended
    name = name or routing._normalize_user_handle(
        os.environ.get("USER") or os.environ.get("USERNAME"))
    return fetchedlook.Me(name, platform.node(), record["ID"] if record else "") \
        if name else None


def is_fault(situation, parts):
    return saver.FAULT in str(parts.get("reason", ""))


def _with_files(situation, parts, files):
    """The sentence begins with the files of the command, if it has a place for them."""
    if files and say.names_files(situation) and parts.get("file") is None:
        return situation, dict(parts, file=list(files))
    return situation, parts


def _what_became(answer, sent, files):
    """The one sentence about the files that the command has written, or None.

    `sent` None: sending is switched off.
    """
    here = [f for f in files if f not in answer.out]
    if not here or answer.state == "folder" and answer.commit is None:
        return None  # the notes of the save say why
    if sent is None or sent.state in ("alone", "refused"):
        return "no server", dict(file=here)
    if sent.state == "sent":
        laid = _laid_aside(answer, sent)  # the server has the text of somebody else
        gone = [f for f in here if f not in sent.out and f not in laid]
        return ("sent", dict(file=gone)) if gone else None
    return None  # sent.why says it, with these files


def without_member_row(folder, notes):
    """A memory without a member list asks nobody to be in it."""
    listed = os.path.exists(os.path.join(folder, orgkeys.ORG_TEAMS_DIR, "registry.json"))
    return [row for row in notes if listed or row[0] != "no member row"]


def _in_order(folder, answer, sent, files):
    """[(situation, parts)] of all that is to be said, the reason first."""
    said = [_with_files(s, p, files) for s, p in answer.notes]
    main = _what_became(answer, sent, files)
    said += [main] if main else []
    if sent is not None:
        here = [f for f in files if f not in answer.out | sent.out]
        said += [_with_files(*sent.why, here)] if sent.why else []
        said += sent.notes + ([sent.news] if sent.news else [])
    return without_member_row(folder, said)


def _where_it_lies(folder, said, files):
    """The send can have brought a new name of the team, and the files lie there now."""
    clone = gitenv.Clone(folder)
    if not clone.known:
        return said
    now = savehome.paths_now(clone, files)
    went = {clone.team_of(old): clone.team_of(new) for old, new in now.items() if old != new}
    out = []
    for situation, parts in said:
        named = parts.get("file")
        if isinstance(named, list):
            parts = dict(parts, file=[now.get(f, f) for f in named])
        out.append((situation, parts))
    return out + [("team renamed", savehome.renamed(clone, old, new)) for old, new in went.items()]


def lines(folder, team, answer, sent, files):
    """All that is said of this save, ready to be printed, each sentence once.

    folder, team  as for saver.save
    answer, sent  the saver.Answer, the savesend.Sent (None: sending is switched off)
    files         the files that the command has written, as git names them
    """
    said = _where_it_lies(folder, _in_order(folder, answer, sent, files), files)
    out = [say.saved(s, **p) for s, p in said if not is_fault(s, p)]
    out += faults(memory_of(folder, team), true_of(folder, answer, sent, files), files)
    last = saver.lies(folder, team)
    return list(dict.fromkeys(out)) + ([say.saved(last[0], **last[1])] if last else [])


def true_of(folder, answer, sent, files):
    """The word that is true of these files, whatever has failed. git is asked, for an
    answer that was cut says less than is so.
    """
    if (sent is not None and sent.state == "sent"
            and not (sent.out | _laid_aside(answer, sent)).intersection(files)):
        return "saved and sent"
    if answer is None or not answer.wrote:
        return "written"
    return in_git(folder, {f: answer.wrote.get(f) for f in files})


def in_git(folder, wrote):
    """The same for {file: its text}, by git alone."""
    try:
        clone = gitenv.Clone(folder)
        now = savehome.paths_now(clone, wrote)
        for rev, word in ((savebranch.SERVER, "saved and sent"), ("HEAD", "saved")):
            there = gitobjects.texts(clone.top, rev, now.values())
            if all(gitobjects.same(there[now[f]]) == gitobjects.same(wrote[f]) for f in wrote):
                return word
    except Exception:  # git itself fails: then only what is on the disk is sure
        pass
    return "written"


def memory_of(folder, team):
    return os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team) if team else folder


def faults(memory, done, files=()):
    """memfor itself has failed: the traces go into the log of `memory` -> the sentences.

    `done`: what is true of the files, or of the word that was typed without one.
    """
    found, saver.FAULTS[:] = list(saver.FAULTS), []
    if not found:
        return []
    text = "".join("%s %s\n" % (dates.utc_now_iso(), trace) for _, trace in found)
    try:
        log = kblayout.log_file(memory, LOG_REL)
        with open(log, "a", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except (OSError, startrecord.Refused):  # here, or nobody ever sees the trace
        sys.stderr.write(text)
        log = "the lines above"
    parts = dict(done=done, reason=", ".join(dict.fromkeys(k for k, _ in found)), log=log)
    if files:
        return [say.saved("own fault", file=list(files), **parts)]
    return [say.saved("own fault, no file", **parts)]


def _laid_aside(answer, sent):
    """The files whose text lies on the shelf, and not on the server."""
    out = set()
    for situation, parts in answer.notes + (sent.notes if sent is not None else []):
        if situation in _ASIDE:
            named = parts["file"]
            out.update([named] if isinstance(named, str) else named)
    return out


def aside(answer, sent, files):
    """Does the text of one of these files lie on the shelf, and not on the server?"""
    return bool(_laid_aside(answer, sent).intersection(files))


_EXPORTS = [
    "LOG_REL",
    "me",
    "lines",
    "true_of",
    "in_git",
    "without_member_row",
    "faults",
    "aside",
    "is_fault",
    "memory_of",
]

__all__ = list(_EXPORTS)
