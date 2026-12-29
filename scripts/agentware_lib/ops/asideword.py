"""agentware_lib.ops.asideword — the word `kb-git aside`: what lies on the shelf, and clearing it (layer: ops).

Owns: aside(), which lists what lies aside for a team or clears one entry or all;
the look at every clone of this computer before an answer; the question before a
text goes that lies nowhere else; and the handler cmd_kb_git_aside.
Does NOT own: the shelf (agentware_lib.ops.shelf) and its copies
(agentware_lib.ops.shelfcopy); what counts as a person's terminal
(agentware_lib.core.personterminal); the parser of `kb-git` (agentware_lib.ops.kbsync); the sentences
(agentware_lib.core.say).
Layer deps: ops -> core (config, personterminal, say) and ops (gitenv, saverundo, shelf, shelfcopy,
staging, for the memory that is meant).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Since the last save somebody may have given up a rebase, in another clone too. What
was only a copy then can be the only text today, so each answer looks again.
"""

import os
import sys

import agentware_lib.core.config as config
import agentware_lib.core.personterminal as personterminal
import agentware_lib.core.say as say
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.shelf as shelf
import agentware_lib.ops.shelfcopy as shelfcopy
import agentware_lib.ops.staging as staging

WAIT = 45       # seconds for a save that is at work
REFUSED = 125
ALL = "all"


def _look(clone, team, limit):
    """Bring the copies of every clone on this computer up to date.

    A clone that is gone, or in which git fails, is no reason to answer nothing: its
    copies stay as they are.
    """
    slips = [s for s in map(shelf.slip, shelf.lying(clone, team)) if s]
    for folder in dict.fromkeys(s["clone"] for s in slips):
        try:
            other = gitenv.Clone(folder) if shelf.is_there(folder) else None
            if other is None or not other.known:
                continue
            with gitenv.Lock(other.save_lock, limit):
                now = [s for s in map(shelf.slip, shelf.lying(clone, team))
                       if s and s["clone"] == folder]
                shelfcopy.look(other, team, lambda *_situation, **_parts: None, now)
        except (gitenv.GitError, OSError):
            continue


def _still_open(slip):
    """Why this copy must stay: something is open in its clone, so git can still
    throw the text away. None if nothing is.
    """
    if not slip:
        return None
    try:
        if not shelf.is_there(slip["clone"]):
            return None
        clone = gitenv.Clone(slip["clone"])
        if not clone.known:
            return clone.broken
        work = saverundo.opened(clone)
    except gitenv.GitError as exc:
        return str(exc)
    except OSError as exc:
        return "%s: %s" % (slip["clone"], exc.strerror or exc)
    if work is None:
        return None
    return ("you have an open %s in this folder" % work.work if work.work
            else "git has left both texts of a clash in %s" % work.refusal.parts["clash"])


def _done(clone, team, which, listed, sure):
    """Clear what was named -> (exit code, notes).

    `listed`: the folders that lay there when the person typed the line. `sure`: those
    of which he has said yes, although their texts lie nowhere else.
    """
    named = [e for e in shelf.entries(clone, team)
             if (e.folder in listed if which == ALL else e.number == which)]
    if not named:
        return ((0, [("aside, nothing", {})]) if which == ALL
                else (REFUSED, [("aside, no such entry", dict(number=which))]))
    cleared, only, waiting = 0, 0, []
    for entry in named:
        why = _still_open(entry.slip)
        if why:
            waiting.append((entry, why))
        elif which == ALL and entry.lost and entry.folder not in sure:
            only += len(entry.lost)
        else:
            cleared += shelf.clear(entry.folder)
    notes = []
    if waiting:
        entry, why = waiting[0]
        notes.append(("aside, git has them", dict(
            done=cleared, n=len(waiting), file=entry.files, why=why)))
    if only:
        notes.append(("aside, some stay", dict(done=cleared, n=only)))
    return (REFUSED, notes) if notes else (0, [("aside, cleared", dict(n=cleared))])


def _listed(entries):
    return [("aside, entry" if e.lost else "aside, only a copy", dict(
        number=e.number, branches=e.files, why=e.why, shelf=e.folder))
        for e in entries] or [("aside, nothing", {})]


def _answer(clone, team, which, ask, limit):
    _look(clone, team, limit)
    entries = shelf.entries(clone, team)
    if not which:
        return 0, _listed(entries)
    alone = [path for e in entries for path in e.lost]
    # No lock is held while a person thinks.
    yes = which == ALL and alone and ask is not None and ask(
        say.saved("aside, sure?", n=len(alone), file=alone) + " ") is True
    _look(clone, team, limit)
    with gitenv.Lock(clone.save_lock, limit):
        return _done(clone, team, which, {e.folder for e in entries},
                     {e.folder for e in entries if e.lost} if yes else ())


def aside(folder, team, which=None, ask=None, limit=WAIT):
    """`kb-git aside [--done N|all]` -> (exit code, [(situation, parts)]).

    which   None lists what lies there, a number clears that entry, "all" every one
            that lay there when it was typed
    ask     a function (question) -> True for a yes. None: there is no terminal, so
            nobody can say yes, and what lies nowhere else stays
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        return REFUSED, [("branch, git fails", dict(reason=clone.broken))
                         if clone.broken else ("branch, no repository", {})]
    try:
        return _answer(clone, team, which, ask, limit)
    except gitenv.Busy as exc:
        return REFUSED, [("branch, save at work", dict(holder=str(exc).strip()))]
    except gitenv.GitError as exc:
        return REFUSED, [("shelf fails", dict(reason=str(exc)))]
    except OSError as exc:
        return REFUSED, [("shelf fails", dict(reason=exc.strerror or str(exc)))]


def cmd_kb_git_aside(args):
    """List what lies on the shelf of the caller's team, or clear it.

    All of it are sentences to a person, so they go to the error output. Only a person
    in a terminal is asked. Without one, what lies nowhere else goes only by its number.
    """
    override = getattr(args, "path", None)
    target = (os.path.abspath(os.path.expanduser(override)) if override
              else config.require_knowledge_dir())
    if not target:
        return 1
    folder, team, _area = staging._memory_of(target)
    code, notes = aside(folder, team, getattr(args, "done", None),
                        personterminal.asked if personterminal.is_person_terminal()
                        else None)
    for situation, parts in notes:
        sys.stderr.write(say.saved(situation, **parts) + "\n")
    return code


_EXPORTS = [
    "aside",
    "cmd_kb_git_aside",
]

__all__ = list(_EXPORTS)
