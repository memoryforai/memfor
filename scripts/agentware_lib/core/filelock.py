"""agentware_lib.core.filelock — file locks with a time limit, and busy-file retries (layer: core).

Owns: the `msvcrt`-backed stand-in for the slice of `fcntl` this package uses —
LOCK_EX / LOCK_NB / LOCK_UN / flock() — and windows_flock(), which a caller's
guarded `import fcntl` falls back to; flock_within(), which waits for a lock at most
so long, on every system; NoLock, what a writer that got no lock raises; and
retry_busy(), for a file another process has open.
Does NOT own: any lock's scope, path or reentrancy (the index lock lives in
agentware_lib.knowledge.index.indexlock); POSIX locking, which stays on `fcntl`.
Layer deps: core -> stdlib only (imports nothing from agentware_lib).
Fan-in: 13 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Shaped like `fcntl` so a call site keeps one code path: only its import fallback
changes, and POSIX runs the lines it always ran.

Two `msvcrt.locking` differences are absorbed here:
  * its blocking mode gives up after about ten seconds, which a caller would read
    as "no lock available" and carry on unlocked. flock() polls the non-blocking
    mode instead and waits as long as `fcntl.flock` would, or not at all with
    LOCK_NB;
  * it locks bytes at the CURRENT file position, so every call seeks to 0 first.

The OS drops the lock when its holder exits, so a crash cannot strand a waiter.
"""

import errno
import os
import sys
import time

try:
    import msvcrt as _msvcrt
except ImportError:  # POSIX
    _msvcrt = None

#: The `fcntl` operation names, with values private to this module.
LOCK_EX = 2
LOCK_NB = 4
LOCK_UN = 8

#: Seconds between attempts while another process holds the lock.
_POLL_SECONDS = 0.02

#: What `msvcrt.locking` raises for "someone else holds it", and nothing else.
_CONTENDED = (errno.EACCES, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK))

#: The same for either system: `fcntl.flock` says EWOULDBLOCK, and EACCES where a
#: network drive makes the lock out of another kind.
_HELD = _CONTENDED + (errno.EAGAIN, errno.EWOULDBLOCK)

#: Waits between attempts at a busy file, about 2 s in all. Windows refuses to
#: replace a file while any process has it open, and to open it while it is being
#: replaced; both pass in milliseconds. Many short waits, because a file under
#: constant use is free only briefly. POSIX refuses neither, so a PermissionError
#: there is real and is raised at once.
BUSY_WAITS = (0.01,) * 150 if os.name == "nt" else ()
#: The same for whoever can do without the file: about 50 ms, with the clock of Windows.
SHORT_WAITS = BUSY_WAITS[:3]


class NoLock(Exception):
    """A writer got no lock, so it must not write.

    `situation` names the sentence (core.say.no_lock), `folder` the memory. Not an
    OSError on purpose: many places take an OSError for "this extra did not work"
    and go on, and going on without the lock is what this refuses.
    """

    def __init__(self, situation, folder, seconds=None, reason=None):
        super().__init__("no lock in %s: %s" % (folder, reason or situation))
        self.situation = situation
        self.folder = folder
        self.seconds = seconds
        self.reason = reason


def retry_busy(operation, *args, waits=None, **kwargs):
    """operation(*args, **kwargs), retried on Windows while the file is busy, with these
    `waits` between the attempts, else BUSY_WAITS."""
    for wait in BUSY_WAITS if waits is None else waits:
        try:
            return operation(*args, **kwargs)
        except PermissionError:
            time.sleep(wait)
    return operation(*args, **kwargs)


def flock(fd, operation):
    """Take (LOCK_EX, waiting for as long as it is held) or drop (LOCK_UN) the lock.

    With LOCK_NB it does not wait: a lock that is held raises OSError. Anything
    other than contention raises OSError in any case, as `fcntl.flock` does.
    """
    if operation == LOCK_UN:
        os.lseek(fd, 0, os.SEEK_SET)
        _msvcrt.locking(fd, _msvcrt.LK_UNLCK, 1)
        return
    while True:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            _msvcrt.locking(fd, _msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if exc.errno not in _CONTENDED or operation & LOCK_NB:
                raise
        time.sleep(_POLL_SECONDS)


def flock_within(locks, fd, seconds):
    """Take the lock of `fd`, waiting at most `seconds`: True if it is ours.

    `locks` is `fcntl`, or this module on Windows. False: somebody else still holds
    it. OSError: there are no locks here, for instance on some network drives.
    """
    end = time.monotonic() + seconds
    while True:
        try:
            locks.flock(fd, locks.LOCK_EX | locks.LOCK_NB)
            return True
        except OSError as exc:
            if exc.errno not in _HELD:
                raise
        if time.monotonic() >= end:
            return False
        time.sleep(_POLL_SECONDS)


def windows_flock():
    """This module where `msvcrt` exists, else None (the callers' "no lock" value)."""
    return sys.modules[__name__] if _msvcrt is not None else None


_EXPORTS = [
    "BUSY_WAITS",
    "SHORT_WAITS",
    "NoLock",
    "retry_busy",
    "LOCK_EX",
    "LOCK_NB",
    "LOCK_UN",
    "flock",
    "flock_within",
    "windows_flock",
]
