"""agentware_lib.ops.saveindex — git's own lock is held while memfor works on the index (layer: ops).

Owns: held(), in which every git call of a save or a move works in a copy of the index,
under the lock that git itself takes; alone(), whether that lock is still there; place()
and for_a_move(), which put the copy in the person's place right before the branch moves,
and Held.keep(), which does it at the end; and what a kill in there leaves behind, which the
next held() clears up.
Does NOT own: which index a git call uses (agentware_lib.ops.gitindex); the lock file of
a dead git and what a person has open (agentware_lib.ops.saverundo); the save lock, which
the caller holds; a merge of the person's that has met the lock
(agentware_lib.ops.emptymerge); what goes into the index (agentware_lib.ops.saver, savemove, saveadded).
Layer deps: ops -> core (filelock, wholefile) and ops (emptymerge, gitenv, gitindex,
gitobjects, savelist, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A look for the person's open work is only true for the moment at which it is made. With
the lock held no `git pull`, `merge`, `stash` or `rm --cached` can begin behind it: git
refuses them with its own words.

The order is: files, index, branch. A commit that the index knows nothing of looks to git
like files that a person has taken out, and his next commit deletes them for everybody. So
a kill at any moment leaves at most something staged that is not committed yet. If memfor
itself fails, the person gets the index back that he had.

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
_COPY, _NOTE, _HOOKS = "/memfor/index", "/memfor/index-held", "/memfor/move-hooks"
#: The commit at which the lock was taken. It goes after the lock: whoever takes the lock of
#: a dead memfor away, as git tells people to, does not take this away.
_TAKEN = "/memfor/index-taken"
#: git calls it with each step of a change of a branch and names the branches; "prepared" is
#: the last moment at which the branch is still the old one. It never says no.
_HOOK = b"""#!/bin/sh
[ "$1" = prepared ] || exit 0
while read -r _ _ name; do
  case $name in
    HEAD|refs/heads/*)
      cp -p "$MEMFOR_COPY" "$MEMFOR_COPY.new" &&
        mv -f "$MEMFOR_COPY.new" "$MEMFOR_INDEX" && rm -f "$MEMFOR_NOTE" ;;
  esac
done
exit 0
"""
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


class Open(gitenv.NotYet):
    """A person has something open that git does step by step, and each needs the lock."""


class Held:
    """The lock of the index of one worktree, and the copy in which memfor works.

    was     the commit that the person's index belongs to, as long as memfor's note about it
            is there: what has been committed since, the index may lack. Without the note
            it lacks nothing, and what is not in it a person has taken out
    """

    def __init__(self, clone):
        self.clone, self.was = clone, None
        self.index, self.lock = clone.own + "/index", clone.own + "/index.lock"
        self.copy, self._note = clone.own + _COPY, clone.own + _NOTE
        self._taken = clone.own + _TAKEN
        self._back, self._placed = self.copy + "-before", False
        self._sign = b"%s %s\n" % (_SIGN, os.urandom(8).hex().encode())
        self._seen = self._made = None

    # --- the lock
    def take(self):
        """The lock is ours, and the copy is there. NotYet if a git is at work."""
        emptymerge.ended(self.clone)  # one that has met the lock of a moment ago
        old = self._left_behind()
        work = saverundo.in_steps(self.clone)
        if work and work.work != "merge":  # its next step would meet the lock and break off
            raise Open(work.refusal.situation, **work.refusal.parts)
        self._lock(old)
        try:
            if old and "taken" in old:
                emptymerge.committed(self.clone, old["taken"], old["since"])
            # Nobody can commit any more, so this is the commit that the index belongs to.
            now = self.clone.head()
            wholefile.write_whole(self._taken, json.dumps(now))
            self.was = old.get("was", now) if old else now
            emptymerge.begin(self.clone, self.was, min(
                old["since"] if old else math.inf, os.stat(self.lock).st_mtime_ns))
            emptymerge.ended(self.clone)
            self._behind(self.was)
            self._fresh()
        except BaseException:
            self.free("was" not in (old or ()))
            raise

    def _lock(self, old):
        """`old`: what a killed save has left here; then its note of the commit stays."""
        if not old:
            wholefile.write_whole(self._taken, json.dumps(self.clone.head()))
        for _ in range(_LOOKS):
            try:
                self._create()
                return
            except FileExistsError:
                if not saverundo.free(self.clone, self.lock):
                    break
        if not old:
            _gone(self._taken)
        raise gitenv.NotYet("not in git", reason=saverundo.BUSY)

    def _behind(self, was):
        """From now on, also after a kill, the index may lack what comes after `was`."""
        self.was = was
        wholefile.write_whole(self._note, json.dumps(dict(was=was)))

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
        """{"since": when the lock was taken, "taken": at which commit, "was": the commit of
        the note; the last two only if they are known} of a save that was killed in here, or
        None. The lock file alone says it too: a merge can have met it. It goes, and no
        other one: the save lock is ours, so nobody of us can be at work.
        """
        text, taken = savelist.read(self._note), savelist.read(self._taken)
        ours = (savelist.read(self.lock) or b"").startswith(_SIGN)
        if text is None and taken is None and not ours:
            return None
        saverundo.wait_for_git(self.clone)  # one that has outlived it writes into the copy
        out = dict(since=min([os.stat(path).st_mtime_ns for path, there in (
            (self.lock, ours), (self._taken, taken is not None)) if there] or [math.inf]))
        if ours:
            _gone(self.lock)
        for name, said in (("was", text), ("taken", taken)):
            with contextlib.suppress(ValueError, TypeError, KeyError):  # none, or it is lost
                at = json.loads(said or b"")
                at = at["was"] if name == "was" else at
                if at is None or isinstance(at, str):
                    out[name] = at
        return out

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
        if (now in (None, self.was) or not os.path.exists(self._note)
                or not gitobjects.contains(self.clone.top, now, self.was or now)):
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
        if _identity(self.index) != self._seen:
            if savelist.read(self.index) == savelist.read(self.copy):  # see for_a_move()
                self._seen, self._made = _identity(self.index), _identity(self.copy)
            else:  # by a program that knows no lock
                self._fresh()
                self.catch_up()
        self._put()
        self._placed, now = False, self.clone.head()
        if now != self.was or not os.path.exists(self._note):
            self._behind(now)
        emptymerge.based(self.clone, now)
        return True

    def _put(self):
        if _identity(self.copy) != self._made:
            step = self.copy + ".new"
            shutil.copy2(self.copy, step)
            with open(step, "r+b") as f:
                wholefile._flush(f.fileno())
            filelock.retry_busy(os.replace, step, self.index)
            self._seen, self._made = _identity(self.index), _identity(self.copy)

    def place(self):
        """The copy, which holds the next commit already, takes the place of the person's
        index; give_up() can take that back. NotYet if he was at work in between.
        """
        if not self._ours() or _identity(self.index) != self._seen:
            raise gitenv.NotYet("not in git", reason=saverundo.BUSY)
        if not self._placed:
            _gone(self._back)
            if self._seen:
                filelock.retry_busy(shutil.copy2, self.index, self._back)
            self._placed = True
        self._put()
        _gone(self._note)

    def give_up(self):
        """Something went wrong. What was committed all the same is in the index, and
        nothing else of this save.
        """
        if self._placed and _identity(self.index) == self._seen:
            self._behind(self.was)
            _gone(self.copy)
            if os.path.exists(self._back):
                filelock.retry_busy(shutil.copy2, self._back, self.copy)
            else:  # he had none
                gitenv.git(self.clone.top, "read-tree", "--empty")
            self._made = None
        else:
            self._fresh()
        self.catch_up()
        return self.keep()

    def free(self, done):
        """The lock goes. `done`: the index is up to date, so nothing is left to do."""
        with contextlib.suppress(gitenv.GitError, gitenv.NotYet, OSError):
            emptymerge.ended(self.clone)
        for path in (self.copy, self.copy + ".lock", self.copy + ".new", self._back):
            _gone(path)
        if self._ours():
            _gone(self.lock)
        _gone(self._taken)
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


def place(clone):
    """The copy takes the place of the person's index now: to be called when it holds all
    of a commit, right before the branch gets that commit.
    """
    at = _open.get(clone.top)
    if at:
        at.place()


def for_a_move(clone):
    """-> (words for the front of a `git merge --ff-only`, its environment). git writes the
    files, the copy and the branch in one command; before the last step it calls this hook.
    Where it does not (a git before 2.28, a disk that runs no hooks), the caller's keep()
    comes right after it.
    """
    folder = clone.own + _HOOKS
    os.makedirs(folder, exist_ok=True)
    path = folder + "/reference-transaction"
    if savelist.read(path) != _HOOK:
        wholefile.write_whole(path, _HOOK)
    os.chmod(path, 0o755)
    at = _open[clone.top]
    return ("-c", "core.hooksPath=" + folder), dict(
        gitenv.environment(), MEMFOR_COPY=at.copy, MEMFOR_INDEX=at.index,
        MEMFOR_NOTE=at._note)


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
    "Open",
    "Held",
    "alone",
    "place",
    "for_a_move",
    "held",
]

__all__ = list(_EXPORTS)
