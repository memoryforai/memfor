"""agentware_lib.ops.saveindex — git's own lock is held while memfor works on the index (layer: ops).

Owns: held(), in which every git call of a save or a move works in a copy of the index,
under the lock that git itself takes; alone(), whether that lock is still there;
Held.keep(), which puts the copy in the person's place; and what a kill in there leaves behind, which the next held() clears up.
Does NOT own: which index a git call uses (agentware_lib.ops.gitindex); the lock file of
a dead git and what a person has open (agentware_lib.ops.saverundo); the save lock, which
the caller holds; a merge of the person's that has met the lock
(agentware_lib.ops.emptymerge); what goes into the index (agentware_lib.ops.saver, savemove, saveadded).
Layer deps: ops -> core (filelock, wholefile) and ops (emptymerge, gitenv, gitindex,
gitobjects, savelist, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A look for the person's open work is only true for the moment at which it is made. With
the lock held no `git pull`, `merge`, `stash` or `rm --cached` can begin behind it: git
refuses them with its own words. And whatever goes wrong in here, the person's index has
never had anything of it, so no `merge --abort` or `reset --hard` of his takes a note along.

Nothing in here asks a server.
"""

import contextlib
import json
import math
import os
import shutil
import signal
import threading

import agentware_lib.core.filelock as filelock
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.emptymerge as emptymerge
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitindex as gitindex
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo

#: The lock file begins with it if it is ours; git writes nothing into its own at first.
_SIGN = b"memfor"
_COPY, _NOTE = "/memfor/index", "/memfor/index-held"
_LOOKS = 4


def _identity(path):
    try:
        s = os.stat(path)
    except FileNotFoundError:
        return None
    return s.st_ino, s.st_mtime_ns, s.st_size


def _gone(path):
    with contextlib.suppress(FileNotFoundError):
        filelock.retry_busy(os.unlink, path)


class Held:
    """The lock of the index of one worktree, and the copy in which memfor works.

    was     the commit that was open when the lock was taken; after a kill, the one of
            the save that was killed: until keep(), the index knows nothing of what
            has been committed since
    """

    def __init__(self, clone):
        self.clone, self.was = clone, None
        self.index, self.lock = clone.own + "/index", clone.own + "/index.lock"
        self.copy, self._note = clone.own + _COPY, clone.own + _NOTE
        self._sign = b"%s %s\n" % (_SIGN, os.urandom(8).hex().encode())
        self._seen = self._made = None

    # --- the lock
    def take(self):
        """The lock is ours, and the copy is there. NotYet if a git is at work."""
        emptymerge.ended(self.clone)  # one that has met the lock of a moment ago
        old = self._left_behind()
        for _ in range(_LOOKS):
            try:
                self._create()
                break
            except FileExistsError:
                if not saverundo.free(self.clone, self.lock):
                    raise gitenv.NotYet("not in git", reason=saverundo.BUSY) from None
        else:
            raise gitenv.NotYet("not in git", reason=saverundo.BUSY)
        try:
            # Nobody can commit any more, so this is the commit that the index belongs to.
            now = self.clone.head()
            self.was = old["was"] if old else now
            emptymerge.begin(self.clone, self.was, min(
                old["since"] if old else math.inf, os.stat(self.lock).st_mtime_ns))
            emptymerge.ended(self.clone)
            wholefile.write_whole(self._note, json.dumps(dict(was=self.was)))
            self._fresh()
        except BaseException:
            self.free(not old)
            raise

    def _create(self):
        fd = os.open(self.lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(self._sign)
        except OSError:  # a full disk
            _gone(self.lock)
            raise

    def _ours(self):
        """Nobody has taken the lock file away, as git tells people to."""
        return (savelist.read(self.lock) or b"") == self._sign

    def _left_behind(self):
        """The note of a save that was killed in here, or None. Its lock file goes, and no
        other one: the save lock is ours, so nobody of us can be at work.
        """
        text = savelist.read(self._note)
        ours = (savelist.read(self.lock) or b"").startswith(_SIGN)
        if text is None and not ours:
            return None
        saverundo.wait_for_git(self.clone)  # one that has outlived it writes into the copy
        since = os.stat(self.lock).st_mtime_ns if ours else math.inf
        if ours:
            _gone(self.lock)
        try:
            was = json.loads(text or b"null")["was"]
            return dict(was=was, since=since) if was is None or isinstance(was, str) else None
        except (ValueError, TypeError, KeyError):  # the disk has lost its text
            return None

    # --- the copy
    def _fresh(self):
        """The copy is as the person's index is now."""
        _gone(self.copy + ".lock")
        _gone(self.copy)
        self._seen = _identity(self.index)
        if self._seen:
            # With its time: by that git knows which files it has to compare anew.
            filelock.retry_busy(shutil.copy2, self.index, self.copy)
        self._made = _identity(self.copy)

    def catch_up(self):
        """What was committed since `was` and has not reached the index yet does so now. An
        entry that is not as it was then, a person has changed: it stays.
        """
        now = self.clone.head()
        if now == self.was or not now or not gitobjects.contains(
                self.clone.top, now, self.was or now):
            return
        have = {}
        for row in gitenv.names(self.clone.top, "ls-files", "-s", "-z"):
            entry, path = row.split("\t", 1)
            mode, number, stage = entry.split()
            have[path] = (mode, number) if stage == "0" else stage
        saverundo.unstage(self.clone, [
            path for path, (old, new) in gitobjects.changed(
                self.clone.top, self.was, now).items() if have.get(path) == old != new])

    def keep(self):
        """The copy takes the place of the person's index, in one step -> True. The lock
        stays ours. If somebody has taken the lock file away, as git tells people to, it is
        taken anew. False if another git has it now: then the index is not ours to write,
        and the next save brings it up to date.
        """
        if not self._ours():
            try:
                self._create()
            except FileExistsError:
                return False
        if _identity(self.index) != self._seen:  # by a program that knows no lock
            self._fresh()
            self.catch_up()
        if _identity(self.copy) != self._made:
            step = self.copy + ".new"
            shutil.copy2(self.copy, step)
            with open(step, "r+b") as f:
                wholefile._flush(f.fileno())
            filelock.retry_busy(os.replace, step, self.index)
            self._seen, self._made = _identity(self.index), _identity(self.copy)
        emptymerge.based(self.clone, self.clone.head())
        return True

    def give_up(self):
        """Something went wrong. What was committed all the same is in the index, and
        nothing else of this save.
        """
        self._fresh()
        self.catch_up()
        return self.keep()

    def free(self, done):
        """The lock goes. `done`: the index is up to date, so nothing is left to do."""
        with contextlib.suppress(gitenv.GitError, gitenv.NotYet, OSError):
            emptymerge.ended(self.clone)
        for path in (self.copy, self.copy + ".lock", self.copy + ".new"):
            _gone(path)
        if self._ours():
            _gone(self.lock)
        emptymerge.over(self.clone)
        if done:
            _gone(self._note)


def alone(clone):
    """NotYet if somebody has taken our lock file away, as git tells people to: what he
    types then, for instance `git rm --cached`, the copy knows nothing of. To be asked
    right before a commit and a move.
    """
    at = _open.get(clone.top)
    if at and not at._ours():
        raise gitenv.NotYet("not in git", reason=saverundo.BUSY)


def _end_well(number, _frame):
    raise SystemExit(128 + number)


@contextlib.contextmanager
def _no_lock_stays():
    """Whoever ends memfor in a friendly way (a harness whose time is up, a closed window)
    does not leave the person with a git that says "File exists" from then on.
    """
    mine = []
    if threading.current_thread() is threading.main_thread():
        for name in ("SIGTERM", "SIGHUP"):
            number = getattr(signal, name, None)
            if number and signal.getsignal(number) is signal.SIG_DFL:
                signal.signal(number, _end_well)
                mine.append(number)
    try:
        yield
    finally:
        for number in mine:
            signal.signal(number, signal.SIG_DFL)


@contextlib.contextmanager
def held(clone):
    """The person's index is ours, and each git call of this thread in this clone works in
    a copy of it -> Held. The caller holds the save lock. In another held() it is that one.

    If it ends without an error, the copy takes the place of the index; else it is
    thrown away. NotYet if another git is at work for too long.
    """
    at = _open.get(clone.top)
    if at and gitindex.of(clone.top) == at.copy:
        yield at
        return
    at, done = Held(clone), False
    with _no_lock_stays():
        at.take()
        _open[clone.top] = at
        try:
            with gitindex.instead(clone.top, at.copy):
                at.catch_up()
                try:
                    yield at
                except BaseException:
                    with contextlib.suppress(gitenv.GitError, gitenv.NotYet, OSError):
                        done = at.give_up()  # else the next one does it, by the note
                    raise
                done = at.keep()
        finally:
            del _open[clone.top]
            at.free(done)


#: {the top folder of a clone: its Held}, in this process.
_open = {}


_EXPORTS = [
    "Held",
    "alone",
    "held",
]

__all__ = list(_EXPORTS)
