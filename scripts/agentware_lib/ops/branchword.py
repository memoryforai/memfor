"""agentware_lib.ops.branchword — a person says on which branch the memory is kept (layer: ops).

Owns: branch(), the function behind `kb-git branch [NAME]`; the notes that lie only
on another branch (unsent) and whether they can be brought over without bringing
back what somebody has taken out (holds_all); another(), the question when git now
sends the branch to another place than the one noted, with the lines that lead back.
Does NOT own: the note itself and what is obvious without it
(agentware_lib.ops.savebranch); the terminal and the exit of the command
(agentware_lib.ops.kbsync); the sentences (agentware_lib.core.say). It commits,
moves and sends nothing.
Layer deps: ops -> ops (gitenv, gitobjects, savebranch).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A printed `git merge` can bring back a password that a colleague has taken out of
the history. So that line is printed only if the new branch holds every state of a
server that the old one has had. Else the notes are named, and no line of git.
"""

import os
import re

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
from agentware_lib.ops.savebranch import HEADS, SERVER, known, short

WAIT = 45
REFUSED = 125

#: How the notes of another branch come over, and the end of its situation's name.
_BRING, _PURPOSE, _BEGINNINGS = "", ", on purpose", ", two beginnings"

#: git's own log of a branch: everything but these counts as received.
_OWN = re.compile(r"commit( \((initial|amend|memfor \w+)\))?:|Branch: renamed ")
_MERGE = re.compile(r"merge (\S+): ")


# --- where it goes -----------------------------------------------------------
def another(clone, data):
    """git sends the noted branch to another place than memfor has noted: a fork that
    is called origin now, `push -u`, a new address. A person says which one is meant.
    -> a NotYet, or None if it is the same place.
    """
    goes = savebranch.follows(clone).get(data["branch"]) or []
    if not data["remote"] or savebranch.leads_on(clone, data, goes):
        return None
    remote, ways = _stay(clone, data, goes)
    parts = dict(branch=short(data["branch"]), goal=short(data["goal"]),
                 old=data["place"], folder=savebranch.where(clone), remote=remote,
                 ways=ways)
    if not goes:
        return gitenv.NotYet("two places, nowhere now", **parts)
    parts.update(new=savebranch.lead(clone, goes[0]), main=short(goes[1]))
    return gitenv.NotYet(
        "two places" if ways else "two places, a setting", **parts)


def _stay(clone, data, goes):
    """The way back to the noted place -> (remote, the names of the lines).

    By a remote that still leads there. If none does, the address is typed again:
    for the same remote if that has got a new one, else for a new remote, so that no
    other address is lost. No line: a setting `insteadOf` has turned the address.
    """
    spot, name = savebranch.spot, data["remote"]
    have = [r for r in gitenv.line(clone.top, "remote").split("\n") if r]
    old = [r for r in have
           if spot(savebranch.lead(clone, r)) == spot(data["place"])]
    changed = bool(goes) and goes[0] == name
    if old:
        to = name if name in old else old[0]
    elif changed:
        to = name
        address = gitenv.asked(clone.top, "config", "remote.%s.url" % name) or ""
        if spot(address) == spot(data["place"]):
            return to, []
    else:
        to = _free_name(name, have)
    ways = [] if old else ["set_address" if changed else "add_remote"]
    if goes[:1] != [to]:
        ways.append("stay")
    if goes[1:] != [data["goal"]]:
        ways.append("stay_goal")
    return to, ways


def _free_name(name, have):
    """A name for a new remote: the noted one if no remote is called so."""
    free = [name, "memory"] + ["memory%d" % i for i in range(2, len(have) + 3)]
    return next(r for r in free if r not in have)


def _goes(clone, data, word):
    """`word` is "kept on" or "is kept on"."""
    branch = short(data["branch"])
    if not data["remote"]:
        return word + ", no server", dict(branch=branch)
    return word, dict(branch=branch, remote=data["remote"], goal=short(data["goal"]),
                      address=savebranch.lead(clone, data["remote"]))


# --- notes on another branch -------------------------------------------------
def unsent(clone, old, branch):
    """The files of the branch in the note `old` that are not on the server, as far
    as this clone knows, and that `branch` does not have.
    """
    has, place = [], savebranch.spot
    if old["remote"]:
        has.append(SERVER)
        if place(savebranch.lead(clone, old["remote"])) == place(old["place"]):
            has.append(savebranch.tracking(old))
    # The server first: what was sent is not named, although `branch` lacks it.
    has = [rev for rev in [*has, branch] if known(clone, rev)]
    mine = old["branch"]
    if not known(clone, mine) or not gitenv.line(
            clone.top, "rev-list", "-n", "1", mine, *["^" + rev for rev in has]):
        return []
    base = next(filter(None, (gitenv.asked(clone.top, "merge-base", mine, rev)
                              for rev in has)), None)
    there = gitobjects.entries(clone.top, branch) if known(clone, branch) else {}
    return sorted(path for path, (_, at)
                  in gitobjects.changed(clone.top, base, mine).items()
                  if there.get(path) != at)


def holds_all(clone, old, branch, looked=False):
    """Does `branch` hold every state of a server that `old` has had?

    By memfor's note, by git's names for the server's branches, and by git's log of
    `old`. If not, somebody may have taken it out of the history. A branch whose
    server branch git here no longer has may have received all that it holds.
    `looked`: the caller has asked about that for `old` already, and a merge of
    another branch here is no news from a server.
    """
    def rows(*words):
        return (gitenv.asked(clone.top, *words) or "").split("\n")

    note = savebranch.written(clone)
    states = list((note.get("had") or {}).values()) + [note.get("state")]
    refs = rows("for-each-ref", "--format=%(refname)", "refs/remotes")
    here = savebranch.follows(clone)
    gone = [b for b, goes in here.items() if goes and not (looked and b == old)
            and savebranch.tracking(dict(remote=goes[0], goal=goes[1])) not in refs]
    new = set(rows("rev-list", old, "^" + branch))  # what a merge would bring
    for row in rows("reflog", "show", "--format=%H %gs", old, "--"):
        commit, _, said = row.partition(" ")
        merged = _MERGE.match(said) if looked else None
        own = _OWN.match(said) or merged and HEADS + merged.group(1) in here
        if said and commit in new and not own:
            return False
    return not any(gitenv.asked(clone.top, "merge-base", old, rev) in new
                   for rev in filter(None, states + refs + gone))


def _way(clone, old, branch):
    """How the notes of branch `old` come to `branch`."""
    if not gitenv.asked(clone.top, "merge-base", old, branch):
        return _BEGINNINGS
    if not holds_all(clone, old, branch):
        return _PURPOSE
    look = savebranch.written(clone).get("look")
    if look and not (known(clone, look) and gitenv.asked(
            clone.top, "merge-base", look, branch) == known(clone, look)):
        return _PURPOSE
    return _BRING


def _parts(clone, old, branch, files):
    return dict(other=short(old), branch=short(branch), notes=files,
                folder=savebranch.where(clone))


def _left_behind(clone, every, branch):
    """What is told of the other branches here that hold the memory alone, with notes
    that are neither on the server nor on `branch`. An older engine, or a hand, has
    committed them there. Only the word says it, no save.
    """
    rows = []
    for other, goes in every.items():
        if (other != branch and savebranch.holds(clone, other)
                and not savebranch.beside(clone, other)):
            files = unsent(clone, savebranch.now(clone, other, goes), branch)
            if files:
                rows.append((other, files))
    if not rows:
        return []
    other, files = rows[0]
    way, parts = _way(clone, other, branch), _parts(clone, other, branch, files)
    if rows[1:]:
        return [("other notes wait in several" + way,
                 dict(parts, branches=[short(b) for b, _ in rows[1:]]))]
    return [("other notes wait" + way, parts)]


# --- the word ----------------------------------------------------------------
def branch(folder, name=None, limit=WAIT):
    """`kb-git branch [NAME]`, typed by a person -> (exit code, [(situation, parts)]).

    Without a name it says on which branch this memory is kept and where that goes,
    with a name it notes it.
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        return REFUSED, [("branch, git fails", dict(reason=clone.broken))
                         if clone.broken else ("branch, no repository", {})]
    try:
        # A save that is sending keeps the note in mind and writes it once more.
        with gitenv.Lock(clone.send_lock, limit), gitenv.Lock(clone.save_lock, limit):
            every = savebranch.follows(clone)
            if clone.flat and not os.path.isdir(clone.on_disk(clone.pre + "teams")) and any(
                    known(clone, rev + ":teams") for rev in [*every, *savebranch.mains(clone)]):
                # The open branch holds no memory, another one does.
                clone.flat, clone.mem = False, [clone.pre + "teams", clone.pre + "shared"]
            if name is None:
                return _said(clone, every)
            return _noted(clone, every, HEADS + name)
    except gitenv.Busy as exc:
        return REFUSED, [("branch, save at work", dict(holder=str(exc).strip()))]
    except gitenv.NotYet as exc:
        return REFUSED, [(exc.situation, exc.parts)]
    except gitenv.GitError as exc:
        return REFUSED, [("branch, git fails", dict(reason=str(exc)))]
    except OSError as exc:
        return REFUSED, [("branch, git fails", dict(reason=exc.strerror or str(exc)))]


def _said(clone, every):
    more = savebranch.larger(clone)
    if more and clone.flat and not clone.pre:
        raise savebranch.not_sent(clone, more)
    if more:
        return REFUSED, [("branch, larger repository", dict(path=more))]
    data = savebranch.home(clone)
    bad = another(clone, data) if data else savebranch.unknown(clone)
    if bad:
        raise bad
    return 0, [_goes(clone, data, "is kept on"),
               *_left_behind(clone, every, data["branch"])]


def _noted(clone, every, new):
    data = savebranch.home(clone)
    if new not in every:
        return REFUSED, [("no such branch", dict(
            branch=short(new), branches=sorted(short(b) for b in every)))]
    more = savebranch.beside(clone, new, word=True) if known(clone, new) else None
    if more:
        return _beside_other_work(clone, every, new, data, more)
    others = [b for b in [*every, *savebranch.mains(clone)] if b != new]
    if not savebranch.holds(clone, new) and any(
            savebranch.holds(clone, b) for b in others):
        return REFUSED, [("branch without memory", dict(branch=short(new)))]
    told = []
    if data and data["branch"] != new:
        code, told = _what_the_old_one_has(clone, data, new)
        if code:
            return code, told
    now = savebranch.now(clone, new, every[new])
    if any(data.get(k) != v for k, v in now.items()) or not savebranch.note(clone):
        savebranch.begin(clone, now)
    return 0, [_goes(clone, now, "kept on"), *(told or _left_behind(clone, every, new))]


def _beside_other_work(clone, every, new, data, more):
    """The branch that was named holds other work beside the memory."""
    if data and data["branch"] != new:
        return REFUSED, [("branch with other work", dict(branch=short(new), path=more))]
    if not data and savebranch.holds(clone, new) and savebranch.alone(clone, more):
        # An old branch holds the memory alone, and a person says it is this one.
        savebranch.begin(clone, savebranch.now(clone, new, every[new]))
        return 0, [("kept on, larger", dict(branch=short(new), path=more))]
    if savebranch.written(clone) and not data:
        # It was a memory's own repository once, and that branch is gone.
        os.unlink(clone.branch_note)
    return REFUSED, [("branch, larger repository", dict(path=more))]


def _what_the_old_one_has(clone, data, new):
    """The notes that lie only on the branch noted before -> (exit code, notes).

    Those that were never sent come first. If they can come over, a person brings
    them first, and nothing is noted yet.
    """
    only = unsent(clone, dict(data, remote=""), new)
    if not only:
        return 0, []
    left, way = unsent(clone, data, new), _way(clone, data["branch"], new)
    parts = _parts(clone, data["branch"], new, left + [f for f in only if f not in left])
    if left and way != _PURPOSE:
        return REFUSED, [("branch refused, " + ("two beginnings" if way else "notes wait"),
                          dict(parts, notes=left))]
    return 0, [("other notes" + way, parts)]


_EXPORTS = [
    "another",
    "unsent",
    "holds_all",
    "branch",
]

__all__ = list(_EXPORTS)
