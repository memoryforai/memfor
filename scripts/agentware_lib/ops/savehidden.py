"""agentware_lib.ops.savehidden — what is to stay on this computer stays here (layer: ops).

Owns: taken_out() and leaving(), which files a person has taken out of git by hand, and
which only half; the note of what git ignores here (note, gone_to); and held(), the files
that git ignored until now and that no person has released.
Does NOT own: which files go into git otherwise (agentware_lib.ops.savelist); the commit
(agentware_lib.ops.saver); the move of the folder (agentware_lib.ops.savemove).
Layer deps: ops -> core (notenames, wholefile) and ops (gitenv, gitobjects, savelist,
savemerge).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A line of .gitignore keeps a private file here. The news of the others can end that: the
line goes, or the folder of the team gets another name. By hand a person would see the
file in `git status`. memfor adds by itself, so it leaves such a file out and names it,
until somebody adds it with git, or takes the line out of .gitignore here.
"""

import json
import os

import agentware_lib.core.notenames as notenames
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.savemerge as savemerge

WHY = ("git has ignored it here until now. If it is for everybody, type  git add  and its "
       "name, then the next save takes it along")
_NOTE = "/memfor/ignored"  # below the git folder of this one worktree


# --- taken out of git by hand -------------------------------------------------
def taken_out(clone, gone):
    """The files that a person has taken out of git by hand, among `gone` -> (those that
    git ignores, those that it does not ignore yet).

    `git rm --cached` and a line in .gitignore: the last commit has them, the index
    does not, they lie here and git ignores them. Between the two steps they are half
    out: nobody puts them back, or what is written there later goes to everybody.
    Without an index file nobody has taken out anything.
    """
    def here(path):  # not behind a link: there git gives no answer at all
        full = clone.on_disk(path)
        folder = os.path.join(os.path.realpath(clone.top), os.path.dirname(path))
        return (os.path.isfile(full) and os.path.realpath(os.path.dirname(full))
                == os.path.normpath(folder))

    out = [f for f in gone if here(f)]
    if not out or not os.path.exists(clone.own + "/index"):
        return [], []
    have = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
    out = [f for f, spelled in zip(out, clone.spelled(out, have))
           if f == spelled and not notenames.local(clone.inner(f))]
    if not out:
        return [], []
    done = gitenv.git(clone.top, "check-ignore", "-z", "--stdin", inp=gitenv.feed(out),
                      ok=False)
    if done.returncode not in (0, 1):  # no answer is no "no"
        raise gitenv.GitError(gitenv.why(done))
    ignored = [os.fsdecode(f) for f in done.stdout.split(b"\0") if f]
    return ignored, [f for f in out if f not in ignored]


def leaving(clone, commit):
    """All files that `commit` has and that a person has taken out of git since, half or
    whole.
    """
    ignored, half = taken_out(clone, gitenv.names(
        clone.top, "diff-index", "--cached", "-z", "--name-only", "--no-renames",
        "--diff-filter=D", commit, "--", *clone.mem) if commit else [])
    return {*ignored, *half}


# --- what git ignores here ----------------------------------------------------
def _read(clone):
    """(what git ignored at the last look, the files that wait for a person)."""
    try:
        data = json.loads(savelist.read(clone.own + _NOTE) or b"{}")
    except ValueError:
        data = {}
    lists = [data.get(key) if isinstance(data, dict) else None for key in ("ignored", "held")]
    return tuple({f for f in names if isinstance(f, str)} if isinstance(names, list)
                 else set() for names in lists)


def _write(clone, before, ignored, held):
    if (ignored, held) != before:
        wholefile.write_whole(clone.own + _NOTE, json.dumps(
            {"ignored": sorted(ignored), "held": sorted(held)}))


def _ignored(clone):
    """What git ignores in the memory now; a folder that is ignored whole ends with `/`."""
    return {f for f in gitenv.names(
        clone.top, "ls-files", "-z", "-o", "-i", "--exclude-standard", "--directory", "--",
        *clone.mem) if clone.inner(f) and not notenames.local(
            clone.inner(f) + ("x" if f.endswith("/") else ""))}


def _in(names, path):
    """Is this file among the names, or in a folder that is?"""
    parts = path.split("/")
    return path in names or any("/".join(parts[:n]) + "/" in names
                                for n in range(1, len(parts)))


def _opened_here(clone):
    """Has the person taken a line out of a .gitignore here, or added one with `!`?"""
    changed = gitenv.names(clone.top, "diff", "-z", "--name-only", "--no-renames", "HEAD",
                           "--", ":(top,glob)**/.gitignore") if clone.head() else []
    old = gitobjects.texts(clone.top, "HEAD", changed)
    for path, before in old.items():
        now = savelist.read(clone.on_disk(path)) or b""
        more = set(gitobjects.lines(now)) - set(gitobjects.lines(before))
        if not savemerge.only_added(before, now) or any(
                line.lstrip().startswith(b"!") for line in more):
            return True
    return False


def held(clone, files, known, free=()):
    """The new files among `files` that git ignored until now and that nobody has released.

    `known`: all that git has of the memory. `free`: those that a person has added with
    git, or that the command that saves has written itself.
    """
    ignored, waiting = _read(clone)
    if not ignored and not waiting:
        return []
    out = set(known) | set(free)
    new = [f for f in files if f not in out and os.path.lexists(clone.on_disk(f))]
    once = {f for f in new if f not in waiting and _in(ignored, f)}
    if once and _opened_here(clone):
        once = set()
    return sorted(once | waiting.intersection(new))


def note(clone, area=None, waiting=()):
    """Write down what git ignores here now. `area`: the folder that has just been looked
    at, and `waiting` what held() has found in it. None: nobody has looked, all stays.
    """
    before = ignored, old = _read(clone)

    def stays(path):  # nobody has asked about it, and it still lies here
        return (area is None or not path.startswith(area)) and os.path.lexists(
            clone.on_disk(path))

    _write(clone, before, _ignored(clone) | set(filter(stays, ignored)),
           set(waiting) | set(filter(stays, old)))


def gone_to(clone, path):
    """An ignored file is about to get this name: there it is as private as before."""
    before = ignored, waiting = _read(clone)
    _write(clone, before, ignored | {path}, waiting)


_EXPORTS = [
    "WHY",
    "taken_out",
    "leaving",
    "held",
    "note",
    "gone_to",
]

__all__ = list(_EXPORTS)
