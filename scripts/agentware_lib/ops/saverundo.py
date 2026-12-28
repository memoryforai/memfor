"""agentware_lib.ops.saverundo — what stands in the way of a save in git's own folder (layer: ops).

Owns: living(), whether a git runs in this clone; run(), a git call that gets past
the lock file of a dead git; opened(), stop() and stopped(), what a person has open
in git here and why nobody may commit now.
Does NOT own: the person's open work itself, which nothing here ends or changes;
the copy of what is written meanwhile (agentware_lib.ops.saver); how git is called
(agentware_lib.ops.gitenv).
Layer deps: ops -> ops.gitenv only.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

memfor leaves no open merge behind. So whatever is open here belongs to the person
and is never touched, whatever its message says.
"""

import collections
import os
import re
import subprocess
import sys
import time

import agentware_lib.ops.gitenv as gitenv

#: The signs that git leaves in its folder, the more exact ones first.
OPEN = (("rebase-merge", "rebase"), ("rebase-apply/applying", "am"),
        ("rebase-apply", "rebase"), ("MERGE_HEAD", "merge"),
        ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"),
        ("sequencer", "cherry-pick"))
_LOCKED = re.compile(r"Unable to create '(.+?\.lock)': File exists")
BUSY = "another git command is running in this folder"
WAIT = 10       # seconds for a git that is at work
LEFT_OVER = 1.5  # so long a lock file must stay the same before it counts as one

#: refusal: why nobody may commit now (gitenv.NotYet). work: its name, None for a
#: clash. sign: tells this open work from the next one.
Opened = collections.namedtuple("Opened", "refusal work sign")


# --- the lock file of a dead git ---------------------------------------------
def living(clone):
    """Does a git process run in this clone? If nobody can say, then yes.

    Linux: /proc. macOS: lsof. Windows cannot read the folder of another process,
    so every git.exe counts there.
    """
    root = os.path.realpath(clone.top) + os.sep
    if os.path.isdir("/proc/self"):
        return any(_works_in(number, root)
                   for number in os.listdir("/proc") if number.isdigit())
    command = (["tasklist", "/FI", "IMAGENAME eq git.exe", "/FO", "CSV", "/NH"]
               if os.name == "nt" else
               ["lsof", "-w", "-a", "-c", "git", "-d", "cwd", "-Fn"])
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return True
    if os.name == "nt":
        return done.returncode != 0 or b"git.exe" in done.stdout.lower()
    return done.returncode not in (0, 1) or any(
        (os.fsdecode(row[1:]) + os.sep).startswith(root)
        for row in done.stdout.splitlines() if row[:1] == b"n")


def _works_in(number, root):
    """Linux: is process `number` a git whose folder lies below `root`?"""
    try:
        with open("/proc/%s/comm" % number, "rb") as f:
            if not f.read().startswith(b"git"):
                return False
        return (os.readlink("/proc/%s/cwd" % number) + "/").startswith(root)
    except OSError:  # it has ended meanwhile, or belongs to another person
        return False


def _identity(path):
    try:
        s = os.stat(path)
    except OSError:
        return None
    return s.st_ino, s.st_mtime_ns


def _clear(clone, lock):
    """True if git's lock file is out of the way.

    While a git lives in this clone it is waited for. Without one, a file that
    stays the same is what a dead git has left behind, and goes.
    """
    first, start = _identity(lock), time.monotonic()
    while time.monotonic() - start < WAIT:
        if _identity(lock) != first:
            return True  # gone, or already another one: just try again
        if time.monotonic() - start > LEFT_OVER and not living(clone):
            try:
                if _identity(lock) == first:
                    os.unlink(lock)
            except FileNotFoundError:  # gone at this very moment
                pass
            return True
        time.sleep(0.1)
    return False


def run(clone, *words, **how):
    """git in this clone, never raising for a failure of git.

    If it stumbles over a lock file, that one is judged and git runs once more.
    """
    for _ in range(4):
        done = gitenv.git(clone.top, *words, ok=False, **how)
        said = done.stderr.decode("utf-8", "replace") if done.returncode else ""
        lock = _LOCKED.search(said)
        if lock is None:
            return done
        if not _clear(clone, lock.group(1)):
            break
    done.stderr = BUSY.encode() + b"\n"
    return done


def is_busy(done):
    """Has this answer of run() failed because another git is at work?"""
    return bool(done.returncode) and BUSY.encode() in done.stderr


# --- what a person has open ---------------------------------------------------
def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return b""


def _sign(clone, path, work):
    """What tells this open work from the next: time and number of its first file."""
    places = [path + "/orig-head", path + "/head"]
    if work in ("cherry-pick", "revert"):  # one sign for all commits of a list
        places.append(clone.own + "/sequencer/head")
    for place in [p for p in places if os.path.exists(p)] + [path]:
        try:
            s = os.stat(place)
        except OSError:  # it has just been closed
            continue
        return "%s %d %d" % (os.path.relpath(place, clone.own).replace(os.sep, "/"),
                             s.st_mtime_ns, s.st_ino)
    return None


def _open_work(work, sign):
    return Opened(gitenv.NotYet(
        "not in git", reason="you have an open %s in this folder" % work), work, sign)


def opened(clone):
    """What a person has open in git here, or None.

    git's usual way out of it can throw away text that was written meanwhile.
    """
    for name, work in OPEN:
        path = "%s/%s" % (clone.own, name)
        if not os.path.exists(path):
            continue
        # Between two commits git keeps only its list of what is left.
        if name == "sequencer" and _read(path + "/todo").startswith(b"revert"):
            work = "revert"
        sign = _sign(clone, path, work)
        if sign:
            return _open_work(work, sign)
    if os.path.isdir(clone.common + "/reftable"):  # there these two are no files
        for name, work in OPEN[4:6]:
            commit = gitenv.asked(clone.top, "rev-parse", "-q", "--verify", name)
            if commit:
                return _open_work(work, commit)
    # `stash pop`, `pull --autostash` and `merge --squash` leave both texts in a
    # file and none of the signs above.
    clash = gitenv.names(clone.top, "ls-files", "-u", "-z")
    if clash:
        return Opened(gitenv.NotYet("a clash", clash=clash[0].split("\t", 1)[1]),
                      None, clash[0])
    return None


def stop(clone):
    """At which stop of the open work we are, beginning with the id of HEAD.

    `--continue`, `--skip` and a commit by hand change it.
    """
    at = [clone.head() or "-"]
    at += [gitenv.asked(clone.top, "rev-parse", "-q", "--verify", name) or "-"
           for name in ("REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "MERGE_HEAD")]
    at += [_read("%s/%s" % (clone.own, name)).decode("ascii", "replace").strip() or "-"
           for name in ("rebase-merge/msgnum", "rebase-apply/next")]
    return " ".join(at)


def stopped(clone):
    """Why nobody may commit here now (a NotYet), or None. It only looks."""
    work = opened(clone)
    if work:
        return work.refusal
    if clone.branch() is None:
        return gitenv.NotYet("not in git", reason="no branch is open in this folder")
    return None


_EXPORTS = [
    "BUSY",
    "Opened",
    "living",
    "run",
    "is_busy",
    "opened",
    "stop",
    "stopped",
]

__all__ = list(_EXPORTS)
