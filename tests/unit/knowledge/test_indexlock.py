"""Task 3 (P1.7) — flock the save-index critical section (B2 lost-update guard).

Proves:
  (a) two concurrent load->add->save writers serialize and BOTH adds survive —
      across THREADS (the process-wide RLock) and across PROCESSES (fcntl.flock);
  (b) no lock, no write: whoever gets none within the time limit, on whatever
      ground, is refused before the first write, and no folder is made on the way;
  (c) save_index is still atomic + byte-canonical (no leftover temp files);
  (d) the lock is RE-ENTRANT — a lock holder whose load_index auto-rebuilds (which
      re-enters via rebuild_kb) does NOT self-deadlock.

Stdlib-only unittest; throwaway temp KB (R-LOC-03).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

try:
    from tests._fixtures import load_cli, run_cli, build_synthetic_kb, CLI_PATH
except ImportError:
    from _fixtures import load_cli, run_cli, build_synthetic_kb, CLI_PATH


CLI = load_cli()

import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.knowledge.index.indexlock as indexlock  # noqa: E402


class IndexLockTestCase(unittest.TestCase):
    def setUp(self):
        self.kdir = tempfile.mkdtemp(prefix="aw-indexlock-")
        self.addCleanup(shutil.rmtree, self.kdir, True)
        build_synthetic_kb(self.kdir)

    def _read_index(self):
        data, err = CLI.load_index(self.kdir)
        self.assertIsNone(err, err)
        return data


class MutualExclusionTest(IndexLockTestCase):
    def test_indexlock_serializes_thread_holders(self):
        # Two threads' critical sections must NOT interleave.
        order = []
        barrier = threading.Barrier(2)

        def worker(tag):
            barrier.wait()
            with CLI._index_lock(self.kdir):
                order.append((tag, "enter"))
                time.sleep(0.05)
                order.append((tag, "exit"))

        threads = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(order), 4)
        # enter/exit strictly paired per holder — no interleave.
        self.assertEqual(order[0][1], "enter")
        self.assertEqual(order[1][1], "exit")
        self.assertEqual(order[0][0], order[1][0])
        self.assertEqual(order[2][1], "enter")
        self.assertEqual(order[3][1], "exit")
        self.assertEqual(order[2][0], order[3][0])

    def test_indexlock_concurrent_thread_adds_all_survive(self):
        # N threads each do a full load->_do_add->save under the lock; a lost
        # update (unserialized) would drop some. All must survive.
        n = 12

        def add(i):
            eid = "learn-thread-%02d" % i
            rel = "learnings/thread-%02d.md" % i
            abs_path = os.path.join(self.kdir, rel)
            with open(abs_path, "w", encoding="utf-8") as f:
                f.write("---\nid: %s\ncategory: learnings\n---\nbody %d\n"
                        % (eid, i))
            with CLI._index_lock(self.kdir):
                data, err = CLI.load_index(self.kdir)
                assert err is None, err
                _e, aerr = CLI._do_add(self.kdir, data, eid, "T%d" % i,
                                       "learnings", rel, ["t"], "s")
                assert aerr is None, aerr
                CLI.save_index(self.kdir, data)

        threads = [threading.Thread(target=add, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        ids = {e["id"] for e in self._read_index()["entries"]}
        for i in range(n):
            self.assertIn("learn-thread-%02d" % i, ids,
                          "a concurrent add was lost (no serialization)")


class CrossProcessTest(IndexLockTestCase):
    def test_indexlock_concurrent_process_adds_all_survive(self):
        # Real-world scenario: N `learn` PROCESSES on one host concurrently. Each
        # is a separate interpreter (its own RLock), so cross-process
        # serialization rests SOLELY on the fcntl.flock. All adds must survive.
        n = 6
        env = dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.kdir)
        env.pop("AGENTWARE_DREAM", None)
        procs = []
        for i in range(n):
            procs.append(subprocess.Popen(
                [sys.executable, CLI_PATH, "learn",
                 "--topic", "proc-%02d" % i,
                 "--summary", "concurrent add %d" % i,
                 "--tags", "proc",
                 "--content", "distinct process body number %d qzx%d" % (i, i),
                 "--force"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True))
        errs = []
        for p in procs:
            _o, e = p.communicate()
            if p.returncode != 0:
                errs.append(e)
        self.assertEqual(errs, [], "a concurrent `learn` process failed: %s" % errs)
        ids = {e["id"] for e in self._read_index()["entries"]}
        for i in range(n):
            self.assertIn("learn-proc-%02d" % i, ids,
                          "a concurrent process add was lost (no flock)")


    def test_indexlock_has_a_cross_process_lock_on_this_host(self):
        # The race above passes most runs even with no lock at all, so also pin
        # that one is wired: `_fcntl is None` is the silent lost-update mode.
        import agentware_lib.knowledge.index.indexlock as _indexlock
        with CLI._index_lock(self.kdir):
            st = CLI._lock_state(CLI._index_lock_path(self.kdir))
            self.assertIsNotNone(_indexlock._fcntl)
            self.assertIsNotNone(st["file"])


class DegradeTest(IndexLockTestCase):
    def test_indexlock_degrades_without_fcntl(self):
        # A Python without file locks: refused with a sentence, and nothing written.
        # Until `one-start` the save went on without a lock.
        # Patch the OWNING module, not the CLI facade. `_index_lock` reads
        # `_fcntl` out of `indexlock`'s own globals, so rebinding the facade's
        # copy never reached it -- the harness now refuses that rebind outright
        # rather than letting the test pass while proving nothing.
        import agentware_lib.knowledge.index.indexlock as _indexlock
        real = _indexlock._fcntl
        _indexlock._fcntl = None
        try:
            with self.assertRaises(filelock.NoLock) as refused:
                with CLI._index_lock(self.kdir):
                    self.fail("the block ran without a lock")
            self.assertEqual(refused.exception.situation, "no locks")
            code, _o, err = run_cli(
                ["learn", "--topic", "nofcntl", "--summary", "s",
                 "--tags", "t", "--content", "no fcntl body zzz", "--force"],
                self.kdir)
            self.assertEqual(code, 125, err)
            self.assertIn("Nothing was saved.", err)
        finally:
            _indexlock._fcntl = real
        self.assertFalse(any(e["id"] == "learn-nofcntl"
                             for e in self._read_index()["entries"]))
        self.assertFalse(os.path.exists(
            os.path.join(self.kdir, "learnings", "nofcntl.md")))


class RefusedTest(IndexLockTestCase):
    """No lock, no write, whatever the reason; and what a refusal says."""

    def refused(self, kdir=None):
        with self.assertRaises(filelock.NoLock) as caught:
            with indexlock._index_lock(kdir or self.kdir):
                self.fail("the block ran without the lock")
        return caught.exception

    def held_by_another_thread(self):
        """Another thread has the lock until the end of the test."""
        held, done = threading.Event(), threading.Event()

        def hold():
            with indexlock._index_lock(self.kdir):
                held.set()
                done.wait(60)

        thread = threading.Thread(target=hold)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(done.set)
        self.assertTrue(held.wait(10))

    def test_indexlock_a_save_waits_ten_seconds_and_not_for_ever(self):
        self.assertEqual(indexlock.LOCK_WAIT_SECONDS, 10)
        self.held_by_another_thread()
        with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.2):
            start = time.monotonic()
            refused = self.refused()
        self.assertGreaterEqual(time.monotonic() - start, 0.2)
        self.assertEqual((refused.situation, refused.seconds, refused.folder),
                         ("held", 0.2, os.path.abspath(self.kdir)))

    def test_indexlock_both_waits_share_one_time_limit(self):
        # First the turn among the threads, then the lock of the file: together ten
        # seconds, not ten each.
        limits = []
        with mock.patch.object(filelock, "flock_within",
                               lambda _l, _f, seconds: limits.append(seconds) or True):
            with indexlock._index_lock(self.kdir):
                pass
        self.assertLessEqual(limits[0], indexlock.LOCK_WAIT_SECONDS)

    def test_indexlock_a_drive_without_locks_is_refused(self):
        def no_locks(_locks, _fd, _seconds):
            raise OSError(95, "Operation not supported")

        with mock.patch.object(filelock, "flock_within", no_locks):
            refused = self.refused()
        self.assertEqual((refused.situation, refused.reason),
                         ("no locks", "Operation not supported"))

    def test_indexlock_a_missing_folder_is_not_made(self):
        gone = os.path.join(self.kdir, "gone")
        self.assertEqual(self.refused(gone).situation, "no folder")
        self.assertFalse(os.path.exists(gone))

    def test_indexlock_a_lock_file_that_does_not_open_is_refused(self):
        os.mkdir(os.path.join(self.kdir, ".index.lock"))
        self.assertEqual(self.refused().situation, "not writable")

    def test_indexlock_a_refusal_leaves_the_next_save_free(self):
        with mock.patch.object(filelock, "flock_within", lambda *_a: False):
            self.refused()
        with indexlock._index_lock(self.kdir):
            self.assertEqual(
                indexlock._lock_state(indexlock._index_lock_path(self.kdir))["depth"], 1)

    def test_indexlock_lock_if_there_leaves_a_missing_folder_to_the_command(self):
        gone = os.path.join(self.kdir, "gone")
        with indexlock.lock_if_there(gone):
            self.assertFalse(os.path.exists(gone))
        with indexlock.lock_if_there(self.kdir):
            self.assertEqual(
                indexlock._lock_state(indexlock._index_lock_path(self.kdir))["depth"], 1)

    def test_indexlock_wait_for_turn_gives_the_lock_back_or_refuses(self):
        indexlock.wait_for_turn(self.kdir)
        self.held_by_another_thread()
        with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.1):
            with self.assertRaises(filelock.NoLock):
                indexlock.wait_for_turn(self.kdir)

    def test_indexlock_memory_writer_locks_before_the_first_line_of_the_handler(self):
        ran = []

        @indexlock.memory_writer
        def handler(args):
            """The help text of the handler."""
            ran.append(indexlock._lock_state(
                indexlock._index_lock_path(self.kdir))["depth"])
            return args

        self.assertEqual((handler.__name__, handler.__doc__),
                         ("handler", "The help text of the handler."))
        with mock.patch.object(indexlock.config, "resolve_knowledge_dir",
                               lambda: self.kdir):
            self.assertEqual(handler(7), 7)
            self.held_by_another_thread()
            with mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.1):
                with self.assertRaises(filelock.NoLock):
                    handler(8)
        self.assertEqual(ran, [1])

    def test_indexlock_memory_writer_lets_the_handler_say_that_no_memory_is_set(self):
        handler = indexlock.memory_writer(lambda args: "no memory: %s" % args)
        for memory in (None, os.path.join(self.kdir, "gone")):
            with mock.patch.object(indexlock.config, "resolve_knowledge_dir",
                                   lambda memory=memory: memory):
                self.assertEqual(handler("x"), "no memory: x")


class AtomicityTest(IndexLockTestCase):
    def test_indexlock_save_index_still_atomic_and_canonical(self):
        data = self._read_index()
        data["entries"][0]["summary"] = "touched for atomicity check"
        CLI.save_index(self.kdir, data)
        with open(os.path.join(self.kdir, "index.json"), encoding="utf-8") as f:
            raw = f.read()
        # Canonical: 2-space indent + trailing newline, round-trips.
        self.assertTrue(raw.endswith("\n"))
        self.assertEqual(json.loads(raw)["entries"][0]["summary"],
                         "touched for atomicity check")
        # No leftover temp files from the atomic tempfile+rename.
        leftover = [f for f in os.listdir(self.kdir)
                    if f.startswith(".index.") and f.endswith(".tmp")]
        self.assertEqual(leftover, [])


class ReentrancyTest(IndexLockTestCase):
    def test_indexlock_nested_acquire_no_deadlock(self):
        # Nested acquisition in one thread must not self-deadlock (depth counter).
        with CLI._index_lock(self.kdir):
            with CLI._index_lock(self.kdir):
                data, err = CLI.load_index(self.kdir)
                self.assertIsNone(err, err)

    def test_indexlock_two_names_of_one_folder_are_one_lock(self):
        # A link, or `Ops` and `ops` on a Mac: the holder must not wait for itself.
        with CLI._index_lock(self.kdir), \
                mock.patch.object(indexlock, "LOCK_WAIT_SECONDS", 0.2), \
                mock.patch.object(indexlock, "_index_lock_path",
                                  lambda kdir: os.path.join(kdir, ".", ".index.lock")):
            with CLI._index_lock(self.kdir):
                pass

    def test_indexlock_reentrant_rebuild_inside_writer_no_deadlock(self):
        # A `learn` whose load_index auto-rebuilds (missing index.json) re-enters
        # the lock via rebuild_kb WHILE the learn already holds it. Must complete.
        os.remove(os.path.join(self.kdir, "index.json"))
        code, _o, err = run_cli(
            ["learn", "--topic", "reentrant", "--summary", "s", "--tags", "t",
             "--content", "reentrant rebuild body zzz", "--force"], self.kdir)
        self.assertEqual(code, 0, err)
        ids = {e["id"] for e in self._read_index()["entries"]}
        self.assertIn("learn-reentrant", ids)
        # The pre-existing entries were recovered by the reentrant rebuild.
        self.assertIn("learn-geofence-reminders", ids)


if __name__ == "__main__":
    unittest.main()
