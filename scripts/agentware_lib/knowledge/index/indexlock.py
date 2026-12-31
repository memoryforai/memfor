"""agentware_lib.knowledge.index.indexlock — the same-host index mutation lock (layer: knowledge).

Owns: the gitignored lockfile path helper (_index_lock_path) and the reentrant,
thread-safe, cross-process critical section (_index_lock) that every mutating
verb wraps around its whole `load_index -> mutate -> save_index`, plus the
process-wide state it needs (_INDEX_LOCK_GUARD / _INDEX_LOCK_STATE), the
guarded `fcntl` import (_fcntl, on Windows the msvcrt stand-in),
memory_writer(), which runs a whole command handler under the lock,
lock_if_there(), for a folder that may be missing, and wait_for_turn(), which only
looks whether the lock is to be had.
Does NOT own: the Windows stand-in for flock, the wait with a time limit and the
refusal itself (NoLock) -> agentware_lib.core.filelock; its sentence -> core.say;
the atomic index writer (save_index) -> agentware_lib.knowledge.index.indexwrite; the READ primitives + the lockfile's
relative name (KB_INDEX_LOCK_REL lives with the rest of the KB layout in
agentware_lib.core.kblayout, which also gitignores it) -> indexread / core;
the rebuild orchestrators that TAKE this lock -> indexrebuild.
Layer deps: knowledge -> core (module-level core.kblayout for KB_INDEX_LOCK_REL,
core.filelock for the lock, core.config for the memory a command writes and
core.config.sessionplace for whether it may, core.placecheck for whether the team is
still in its folder), all DOWNWARD. This module is a SINK of the index package: it imports no sibling,
so it can never participate in an index-internal cycle.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

## Why a lock exists at all, when the writer is already atomic

`save_index` is ATOMIC (tempfile + fsync + os.replace), but atomicity alone does
NOT prevent a LOST UPDATE: two same-host agents that each `load_index -> mutate
-> save_index` will have the SECOND silently overwrite the FIRST (this project
runs 2+ execution agents concurrently, plus a nightly dream and a self-updater).
Atomicity protects a READER from seeing a half-written file; it does nothing for
two WRITERS. The lost-update window opens at the READ, which is why the lock must
live in the CALLER, wrapping the whole read-modify-write, and NOT inside
`save_index` — by the time `save_index` is entered the stale read already
happened.

## The three properties, and why each is separately necessary

  * cross-PROCESS via `fcntl.flock` (`msvcrt.locking` on Windows) — two agent
    processes on one host serialize;
  * cross-THREAD via a per-knowledge-dir `threading.RLock` — `flock` is per-OPEN-
    FILE-DESCRIPTION, so two threads in ONE process holding two different fds on
    the same file BOTH get the lock and neither blocks. The workflow harness and
    the test suite both run writers as threads, so flock alone is not enough. The
    RLock is keyed by knowledge dir rather than global so a thread writing team
    A's KB does not block a thread writing team B's;
  * RE-ENTRANT within one call stack — a holder that calls `rebuild_kb` (itself
    lock-wrapped) through `load_index`'s auto-rebuild would take a second LOCK_EX
    on a NEW fd and block on itself forever. A depth counter takes the flock only
    on the OUTERMOST acquisition.

## No lock, no write

Whoever has not got the lock within LOCK_WAIT_SECONDS is refused: `_index_lock`
raises core.filelock.NoLock before the first write, and `cli.main` turns that into
a sentence and exit code 125. The same where there are no locks at all (some
network drives), where the lockfile cannot be opened, and where the memory folder
is missing: it is not made on the way. Going on without the lock was the old way,
and it loses notes without a word: of 448 saves beside a git merge 145 were wrong.
The cross-HOST serialization point remains `git push` (out of scope here).

Stdlib only, no network.
"""

import contextlib
import functools
import os
import threading
import time

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.filelock as filelock
import agentware_lib.core.placecheck as placecheck
from agentware_lib.core.kblayout import KB_INDEX_LOCK_REL

#: So long a writer waits for the one before it, then it is refused. A save takes
#: the lock for less than a second.
LOCK_WAIT_SECONDS = 10

# Guarded so a non-POSIX host still imports the package; Windows gets a stand-in
# with the same names. `None` is a system without either: the one acquisition site
# below refuses there.
try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover - non-POSIX
    _fcntl = filelock.windows_flock()

# Process-wide, module-level state. `_INDEX_LOCK_GUARD` is a SHORT-HELD mutex over
# the state MAP alone (get-or-create must be atomic, or two threads racing on a
# never-before-seen knowledge dir would each build a record and then serialize
# against nothing). The RLock that actually guards a critical section is PER
# KNOWLEDGE DIR, inside the record — a single global one would make a thread
# writing team A's KB block a thread writing team B's, which is pure lost liveness
# for zero safety (they contend for nothing; their lockfiles differ).
_INDEX_LOCK_GUARD = threading.RLock()
# (device, number) of the folder -> {"rlock": <RLock>, "file": <fileobj|None>,
# "depth": int}. Not its name: a link, or `Ops` and `ops` on a Mac, are two names of
# one folder, and whoever holds the lock under one would wait for himself.
_INDEX_LOCK_STATE = {}


def _index_lock_path(kdir):
    """Absolute path to the gitignored same-host index mutation lockfile.

    ABSOLUTE and normalized: two callers reaching one knowledge dir by different
    relative paths must map to the SAME state-map key, or they would each take a
    private lock and serialize against nothing.
    """
    return os.path.abspath(os.path.join(kdir, KB_INDEX_LOCK_REL))


def _lock_state(lockpath):
    """Get-or-create the per-knowledge-dir lock record, atomically."""
    try:
        folder = os.stat(os.path.dirname(lockpath))
        key = folder.st_dev, folder.st_ino
    except OSError:  # there is none; taking the lock says so
        key = lockpath
    with _INDEX_LOCK_GUARD:
        st = _INDEX_LOCK_STATE.get(key)
        if st is None:
            st = {"rlock": threading.RLock(), "file": None, "depth": 0}
            _INDEX_LOCK_STATE[key] = st
        return st


def _acquire_flock(lockpath, seconds):
    """Open + LOCK_EX the sidecar lockfile: the open file, or NoLock is raised.

    The one definition of "no lock, no write". It never makes the folder: a memory
    that is gone must not come back as an empty one.
    """
    folder = os.path.dirname(lockpath)
    if _fcntl is None:
        raise filelock.NoLock("no locks", folder, reason="this Python has none")
    try:
        f = filelock.retry_busy(open, lockpath, "a+")
    except FileNotFoundError:
        raise filelock.NoLock("no folder", folder) from None
    except OSError as exc:
        raise filelock.NoLock("not writable", folder,
                              reason=exc.strerror or str(exc)) from exc
    ours = False
    try:
        ours = filelock.flock_within(_fcntl, f.fileno(), seconds)
    except OSError as exc:
        raise filelock.NoLock("no locks", folder,
                              reason=exc.strerror or str(exc)) from exc
    finally:
        if not ours:
            f.close()
    if not ours:
        raise filelock.NoLock("held", folder, seconds=LOCK_WAIT_SECONDS)
    return f


def _release_flock(f):
    """LOCK_UN + close, best-effort. The mirror of `_acquire_flock`."""
    if f is None:
        return
    try:
        _fcntl.flock(f.fileno(), _fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        f.close()
    except OSError:
        pass


def _still_mine(kdir, st):
    """Asked under the lock and not before it: a git merge can put another team into
    the same folder, or take the team out of it. Whoever waited for that merge would else
    write into what is left."""
    try:
        sessionplace.may_write(kdir)
        placecheck.still_there(kdir)
    except BaseException:
        _release_flock(st["file"])
        st["file"] = None
        raise


@contextlib.contextmanager
def _index_lock(kdir, mine=True):
    """Serialize a `load_index -> mutate -> save_index` critical section.

    Re-entrant + thread-safe + cross-process (see the module note above). Acquire
    it around the WHOLE read-modify-write of a mutating verb — a lock only INSIDE
    `save_index` would NOT prevent a lost update, because the read already
    happened. Always paired via the context manager so an exception or an early
    return releases it. Raises NoLock, before the block has begun, if there is no
    lock to be had within LOCK_WAIT_SECONDS, and startrecord.Refused if this session may
    not write there. `mine=False`: see lock_for_git().
    """
    lockpath = _index_lock_path(kdir)
    st = _lock_state(lockpath)
    end = time.monotonic() + LOCK_WAIT_SECONDS
    # RLock: reentrant per-thread, serializes threads
    if not st["rlock"].acquire(timeout=LOCK_WAIT_SECONDS):
        raise filelock.NoLock("held", os.path.dirname(lockpath),
                              seconds=LOCK_WAIT_SECONDS)
    try:
        # Take the cross-process flock only on the OUTERMOST acquisition; a nested
        # (reentrant) acquisition just bumps the depth, so we never re-flock a fd
        # this process already holds — which would self-deadlock. Depth is only
        # ever read or written by the thread holding this record's RLock.
        if st["depth"] == 0:
            st["file"] = _acquire_flock(lockpath, end - time.monotonic())
            if mine:
                _still_mine(kdir, st)
        st["depth"] += 1
        try:
            yield
        finally:
            st["depth"] -= 1
            if st["depth"] == 0:
                _release_flock(st.get("file"))
                st["file"] = None
    finally:
        st["rlock"].release()


def lock_if_there(folder):
    """`_index_lock` for a folder that may be missing: then there is nothing to lock.

    What a missing folder means is for the command to say, not for the lock.
    """
    return _index_lock(folder) if os.path.isdir(folder) else contextlib.nullcontext()


def lock_for_git(folder):
    """The same for the saver, which brings the news of all teams into their folders, as
    git does: in a chat too, although the chat itself may write and read nothing there.
    """
    return _index_lock(folder, mine=False) if os.path.isdir(folder) \
        else contextlib.nullcontext()


def wait_for_turn(kdir):
    """Take the lock and give it back at once: NoLock if it is not to be had.

    For a command that works long before it writes, or that starts others: it is
    refused before it begins, not after half an hour. Each of its writes takes the
    lock again.
    """
    with lock_if_there(kdir):
        pass


def memory_writer(handler):
    """Run a command that writes the memory wholly under its lock.

    For a handler that only reads, changes and saves: two agents that edit one plan
    would else each save their own copy, the later one drops the earlier edit, and
    both are told that they did it. A command that starts others or waits for a
    server takes `_index_lock` itself, around its write alone.

    The lock is taken before the first line of the handler, so a refusal has
    changed nothing. A memory that is not set up or not there is left for the
    handler to report.
    """
    @functools.wraps(handler)
    def locked(args):
        kdir = config.resolve_knowledge_dir()
        if not kdir:
            return handler(args)
        with lock_if_there(kdir):
            return handler(args)
    return locked


# Explicit facade export list (public AND underscore-private) — the entrypoint
# binds these onto its own namespace via the re-export loop so external consumers
# (tests/_fixtures.load_cli, the dashboard sidecar) keep reaching them as CLI.<name>.
_EXPORTS = [
    "_index_lock",
    "_index_lock_path",
    "_lock_state",
    "LOCK_WAIT_SECONDS",
    "lock_if_there",
    "memory_writer",
    "wait_for_turn",
]
