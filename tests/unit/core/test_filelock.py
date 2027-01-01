"""Owning unit file for `agentware_lib.core.filelock` (R-MOD-06).

The logic arms drive flock() against a FAKE `msvcrt`, so they run on every host.
The real arms use the operating system's lock and need Windows.
"""

from tests._paths import REPO_ROOT

import errno
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.filelock as filelock  # noqa: E402


class FakeMsvcrt:
    """Raises each queued errno in turn, then succeeds; records (mode, offset)."""

    LK_NBLCK, LK_UNLCK = 2, 0

    def __init__(self, *errnos):
        self.errnos = list(errnos)
        self.calls = []

    def locking(self, fd, mode, nbytes):
        self.calls.append((mode, os.lseek(fd, 0, os.SEEK_CUR), nbytes))
        if self.errnos:
            code = self.errnos.pop(0)
            raise OSError(code, os.strerror(code))


class FlockLogicTest(unittest.TestCase):
    def setUp(self):
        fh = tempfile.TemporaryFile()
        self.addCleanup(fh.close)
        fh.write(b"not at offset zero")
        fh.flush()
        self.fd = fh.fileno()

    def run_flock(self, fake, operation=filelock.LOCK_EX):
        with mock.patch.object(filelock, "_msvcrt", fake), \
                mock.patch.object(filelock.time, "sleep") as sleep:
            filelock.flock(self.fd, operation)
        return sleep.call_count

    def test_contention_is_waited_out_past_msvcrts_own_ten_tries(self):
        fake = FakeMsvcrt(*[errno.EACCES] * 40)
        self.assertEqual(self.run_flock(fake), 40)
        self.assertEqual(len(fake.calls), 41)

    def test_any_other_error_is_raised_not_retried(self):
        fake = FakeMsvcrt(errno.EBADF)
        with self.assertRaises(OSError):
            self.run_flock(fake)
        self.assertEqual(len(fake.calls), 1)

    def test_without_waiting_a_held_lock_is_an_error_at_once(self):
        fake = FakeMsvcrt(errno.EACCES)
        with self.assertRaises(OSError):
            self.run_flock(fake, filelock.LOCK_EX | filelock.LOCK_NB)
        self.assertEqual(len(fake.calls), 1)

    def test_lock_and_unlock_name_the_same_byte(self):
        fake = FakeMsvcrt()
        self.run_flock(fake)
        os.lseek(self.fd, 5, os.SEEK_SET)
        self.run_flock(fake, filelock.LOCK_UN)
        self.assertEqual(fake.calls, [(fake.LK_NBLCK, 0, 1), (fake.LK_UNLCK, 0, 1)])

    def test_windows_flock_is_none_without_msvcrt(self):
        with mock.patch.object(filelock, "_msvcrt", None):
            self.assertIsNone(filelock.windows_flock())
        with mock.patch.object(filelock, "_msvcrt", FakeMsvcrt()):
            self.assertIs(filelock.windows_flock(), filelock)


class FakeLocks:
    """`fcntl`, as far as flock_within() uses it: raises each errno, then has it."""

    LOCK_EX, LOCK_NB = 2, 4

    def __init__(self, *errnos):
        self.errnos = list(errnos)
        self.operations = []

    def flock(self, _fd, operation):
        self.operations.append(operation)
        if self.errnos:
            code = self.errnos.pop(0)
            raise OSError(code, os.strerror(code))


class FlockWithinTest(unittest.TestCase):
    """The time limit, the same on every system."""

    def test_a_free_lock_is_ours_at_once_and_without_blocking(self):
        locks = FakeLocks()
        self.assertTrue(filelock.flock_within(locks, 3, 0))
        self.assertEqual(locks.operations, [locks.LOCK_EX | locks.LOCK_NB])

    def test_every_way_to_say_held_is_waited_out(self):
        locks = FakeLocks(errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, errno.EDEADLK)
        self.assertTrue(filelock.flock_within(locks, 3, 30))
        self.assertEqual(len(locks.operations), 5)

    def test_the_wait_ends_at_the_limit(self):
        locks = FakeLocks(*[errno.EAGAIN] * 100000)
        start = time.monotonic()
        self.assertFalse(filelock.flock_within(locks, 3, 0.2))
        self.assertGreaterEqual(time.monotonic() - start, 0.2)

    def test_a_drive_without_locks_is_not_waited_for(self):
        for code in (errno.ENOLCK, errno.EINVAL, getattr(errno, "ENOTSUP", errno.EINVAL)):
            locks = FakeLocks(code)
            with self.subTest(code=code), self.assertRaises(OSError):
                filelock.flock_within(locks, 3, 30)
            self.assertEqual(len(locks.operations), 1)

    def test_the_stand_in_for_windows_keeps_the_limit_too(self):
        fake = FakeMsvcrt(*[errno.EACCES] * 100000)
        with tempfile.TemporaryFile() as fh, \
                mock.patch.object(filelock, "_msvcrt", fake):
            self.assertFalse(filelock.flock_within(filelock, fh.fileno(), 0.2))

    def test_who_can_do_without_the_file_waits_shortly(self):
        for waits, tries in (((), 1), ((0, 0, 0), 4)):
            busy = mock.Mock(side_effect=PermissionError)
            with self.assertRaises(PermissionError):
                filelock.retry_busy(busy, "a", b=1, waits=waits)
            self.assertEqual(busy.mock_calls, [mock.call("a", b=1)] * tries)
        self.assertLessEqual(sum(filelock.SHORT_WAITS), 0.05)
        self.assertEqual(bool(filelock.SHORT_WAITS), os.name == "nt",
                         "only Windows refuses a file that is busy")

    def test_no_lock_is_no_oserror(self):
        # Many places take an OSError for "this extra did not work" and go on.
        refused = filelock.NoLock("held", "/m", seconds=10)
        self.assertNotIsInstance(refused, OSError)
        self.assertEqual((refused.situation, refused.folder, refused.seconds,
                          refused.reason), ("held", "/m", 10, None))


_HOLDER = (
    "import sys, time\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import agentware_lib.core.filelock as fl\n"
    "f = open(sys.argv[2], 'a+')\n"
    "fl.flock(f.fileno(), fl.LOCK_EX)\n"
    "print('held', flush=True)\n"
    "time.sleep(float(sys.argv[3]))\n"
)


@unittest.skipUnless(os.name == "nt", "the operating system's own lock: Windows only")
class RealLockTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "x.lock")

    def hold(self, seconds):
        """A separate process holding the lock; returns once it has it."""
        proc = subprocess.Popen(
            [sys.executable, "-c", _HOLDER, SCRIPTS, self.path, str(seconds)],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        return proc

    def acquire(self):
        """Seconds this process waited for the lock."""
        with open(self.path, "a+") as fh:
            start = time.monotonic()
            filelock.flock(fh.fileno(), filelock.LOCK_EX)
            waited = time.monotonic() - start
            filelock.flock(fh.fileno(), filelock.LOCK_UN)
        return waited

    def test_a_second_process_waits_for_the_first(self):
        self.hold(1.0)
        self.assertGreater(self.acquire(), 0.5)

    def test_a_killed_holder_does_not_strand_the_waiter(self):
        proc = self.hold(60)
        proc.kill()
        proc.wait()
        self.assertLess(self.acquire(), 10)


if __name__ == "__main__":
    unittest.main()
