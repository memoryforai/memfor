"""Owning unit file for `agentware_lib.core.livingprocs` (R-MOD-06).

The table of processes is asked about real ones: a child that lives, one that has
ended, and the same one seen from a program with another time zone and language. What
the three systems answer is also read from fixed text, so that each reader is tested
on every system.
"""

from tests.unit.core._session_support import HomeTestCase, Session, in_own_process_list

import concurrent.futures
import ctypes
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

import agentware_lib.core.livingprocs as livingprocs  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "/bin/bash"
SCRIPTS = os.path.dirname(os.path.dirname(os.path.dirname(livingprocs.__file__)))

LINUX = livingprocs.SYSTEM == "linux"
PS = """    1     0 Ss   Tue Dec  1 07:05:09 2026
  300     1 S    Mon Dec 28 20:25:01 2026
  301   300 Z    Mon Dec 28 20:25:02 2026
  302   300 S+   garbage
"""


class ProcessesTest(unittest.TestCase):

    def test_a_child_is_there_with_its_parent_and_goes_when_it_ends(self):
        session = Session(self)
        seen = livingprocs.processes()
        child = seen[session.pid]
        self.assertEqual(child.parent, os.getpid())
        self.assertGreaterEqual(child.began, seen[os.getpid()].began)
        self.assertEqual(livingprocs.processes()[session.pid], child)
        session.process.kill()
        # Not waited for yet: on macOS and Linux its number is still taken.
        deadline = time.monotonic() + 10
        while session.pid in livingprocs.processes() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertNotIn(session.pid, livingprocs.processes())

    def test_whoever_has_ended_is_gone_at_once(self):
        """Also while its parent still holds it, as this test does here: a session that has
        ended would bind a terminal else."""
        for _ in range(10):
            child = Session(self).process
            child.kill()
            child.wait()
            self.assertNotIn(child.pid, livingprocs.processes())

    def test_the_lineage_leads_from_a_grandchild_to_this_process(self):
        said = Session(self).run(
            "print([p.pid for p in livingprocs.lineage(livingprocs.processes())])")
        self.assertIn(os.getpid(), eval(said))
        self.assertEqual(livingprocs.lineage(livingprocs.processes())[0].pid, os.getpid())

    def test_the_lineage_leads_through_scripts_that_bash_starts(self):
        """As a hook calls a script, and that one Python. In Git Bash each `$(...)` whose
        last command is a program takes one Windows process out of the chain."""
        script = ('if [ "$2" = 0 ]; then x=$("$PYTHON" -c "$ASK"); '
                  'else x=$("$1" -c "$SCRIPT" - "$1" $(($2 - 1))); fi; printf %s "$x"')
        env = {"SCRIPT": script, "PYTHON": sys.executable.replace(os.sep, "/"), "ASK":
               "import sys; sys.path.insert(0, %r)\n"
               "import agentware_lib.core.livingprocs as l\n"
               "print([p.pid for p in l.lineage(l.processes())])" % SCRIPTS}
        for deep in range(3):
            done = subprocess.run(
                [BASH, "-c", script, "-", BASH.replace(os.sep, "/"), str(deep)],
                env=dict(os.environ, **env), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, encoding="utf-8")
            with self.subTest(deep=deep):
                self.assertIn(os.getpid(), eval(done.stdout))

    def test_a_later_process_has_another_start_time(self):
        first = Session(self)
        time.sleep(1.1)  # macOS tells whole seconds
        second = Session(self)
        table = livingprocs.processes()
        self.assertLess(table[first.pid].began, table[second.pid].began)

    def test_time_zone_and_language_change_nothing(self):
        session = Session(self)
        want = livingprocs.processes()[session.pid].began
        self.assertIs(type(want), int)
        for zone, language in (("Asia/Kolkata", "de_DE.UTF-8"), ("XYZ+11:30", "ja_JP.UTF-8")):
            said = session.run(
                "import locale, os\n"
                "try: locale.setlocale(locale.LC_ALL, '')\n"
                "except locale.Error: pass\n"
                "print(livingprocs.processes()[%d].began)" % session.pid,
                {"TZ": zone, "LC_ALL": language, "LANG": language})
            self.assertEqual(said, str(want), (zone, language))

    def test_a_list_that_is_hidden_is_no_list(self):
        def broken(*_):
            raise PermissionError("a sandbox")

        for system, way, others in (("windows", "_from_windows", {}), ("macos", "_ask", PS),
                                    ("linux", "_from_proc", {})):
            with mock.patch.object(livingprocs, "SYSTEM", system):
                with mock.patch.object(livingprocs, way, broken):
                    self.assertIsNone(livingprocs.processes(), system)
                with mock.patch.object(livingprocs, way, lambda *_, o=others: o):
                    self.assertIsNone(livingprocs.processes(), "this program is not in it")

    def test_macos_hides_the_others_if_process_1_is_missing(self):
        line = "%d 1 S Mon Dec 28 20:25:01 2026\n" % os.getpid()
        with mock.patch.object(livingprocs, "SYSTEM", "macos"):
            for text, there in ((line, False), (PS + line, True)):
                with mock.patch.object(livingprocs, "_ask", lambda *_, t=text: t):
                    self.assertEqual(livingprocs.processes() is not None, there)


class ReadersTest(unittest.TestCase):

    def test_the_answer_of_ps(self):
        P = livingprocs.Process
        self.assertEqual(livingprocs._from_ps(PS), {
            1: P(1, 0, 1796108709), 300: P(300, 1, 1798489501), 302: P(302, 300, None)})
        for n, month in enumerate(livingprocs._MONTHS, 1):
            want = time.strftime("%Y-%m-%d", time.gmtime(livingprocs._seconds(
                ("Mon", month, "2", "00:00:00", "2026"))))
            self.assertEqual(want, "2026-%02d-02" % n)

    def test_the_real_ps_is_asked_and_not_one_of_a_project(self):
        """Linux has a ps with the same columns, so its answer is read there too."""
        if os.name == "nt":
            with self.assertRaises(OSError):
                livingprocs._ask("/bin/ps", "-axo", "pid=,ppid=,stat=,lstart=")
            return
        child = Session(self).pid
        with mock.patch.dict(os.environ, {"PATH": "/nowhere", "TZ": "Asia/Kolkata"}):
            table = livingprocs._from_ps(
                livingprocs._ask("/bin/ps", "-axo", "pid=,ppid=,stat=,lstart="))
        self.assertEqual(table[child].parent, os.getpid())
        self.assertLess(abs(time.time() - table[child].began), 600, "it is UTC")

    def test_a_number_that_is_used_again_is_another_process(self):
        """The system gives the number of an ended process to a later one."""
        rest = "42 (a) S 7 " + " ".join(str(n) for n in range(5, 22)) + " %d 0"
        linux = [livingprocs._from_stat((rest % n).encode(), 1000) for n in (22, 23, 22)]
        macos = [livingprocs._from_ps("42 7 S Mon Dec 28 20:25:0%d 2026" % n)[42]
                 for n in (1, 2, 1)]
        for first, later, again in (linux, macos):
            self.assertEqual((first.pid, first.parent), (later.pid, later.parent))
            self.assertNotEqual(first, later)
            self.assertEqual(first, again)

    def test_the_line_of_linux(self):
        rest = " ".join(str(n) for n in range(5, 53)).encode()
        self.assertEqual(livingprocs._from_stat(b"42 (a) b (c)) S 7 " + rest, 1000),
                         livingprocs.Process(42, 7, 1000 + 22))
        for ended in (b"Z", b"X"):
            self.assertIsNone(livingprocs._from_stat(b"42 (a) " + ended + b" 7 " + rest, 0))


class GitBashTest(unittest.TestCase):
    """The answer of its `ps -e`, on every system read from a fixed text. Process 40 is
    the script that a hook (20) has called: Windows says that 30 was its parent, and that
    one has ended."""

    PS = """      PID    PPID    PGID     WINPID   TTY         UID    STIME COMMAND
     1207       1    1207         20  ?         197609 20:25:01 /usr/bin/bash
S    1210    1207    1207         40  ?         197609 20:25:02 /usr/bin/bash
     1211    1210    1207         50  ?         197609 20:25:03 /usr/bin/bash
     1300    1299    1207         60  ?         197609 20:25:03 /usr/bin/bash
"""

    def make(self):
        P = livingprocs.Process
        self.table = {row[0]: P(*row) for row in (
            (10, 0, 1), (20, 10, 2), (40, 30, 4), (50, 40, 5), (60, 30, 6),
            (os.getpid(), 50, 7))}

    def setUp(self):
        stale = mock.patch.object(livingprocs, "PARENTS_CAN_BE_STALE", True)
        stale.start()
        self.addCleanup(stale.stop)
        self.make()

    def test_a_lost_parent_comes_back(self):
        P = livingprocs.Process
        self.assertEqual(livingprocs._parents_again(self.table, self.PS), {40: P(40, 20, 4)})
        self.table[30] = P(30, 1, 9)    # a later program has got the number
        self.assertEqual(livingprocs._parents_again(self.table, self.PS), {40: P(40, 20, 4)})
        self.table[30] = P(30, 1, 3)    # it still lives, and has lost its own
        self.assertEqual(livingprocs._parents_again(self.table, self.PS), {30: P(30, 20, 3)})
        self.table[30] = P(30, 20, 3)   # a parent that Windows knows too
        self.assertEqual(livingprocs._parents_again(self.table, self.PS), {})

    def test_a_script_that_becomes_a_windows_program(self):
        """`$(scripts/agentware …)`: bash 41 has done `exec python`, waits for it and is in
        no list. The list names Python (50) under the number of the script."""
        P = livingprocs.Process
        self.table[40], self.table[41] = P(40, 1, 9), P(41, 40, 4)
        self.table[50] = P(50, 41, 5)
        said = self.PS.replace("         40  ?", "         50  ?").replace(
            "     1211    1210    1207         50  ?", "     1400       1    1400         77  ?")
        self.assertEqual(livingprocs._parents_again(self.table, said), {41: P(41, 20, 4)})

    def test_only_git_bash_is_asked(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(livingprocs, "_image",
                                  lambda pid: os.path.join(folder, "bash%d.exe" % pid)), \
                mock.patch.object(livingprocs, "SYSTEM", "windows"), \
                mock.patch.object(livingprocs, "PARENTS_CAN_BE_STALE", True), \
                mock.patch.object(livingprocs, "_from_windows", lambda: dict(self.table)), \
                mock.patch.object(livingprocs, "_ask") as ask:
            ask.return_value = self.PS

            def pids():
                return [p.pid for p in livingprocs.lineage(livingprocs.processes())][1:]
            self.assertEqual(pids(), [50, 40])
            ask.assert_not_called()
            open(os.path.join(folder, "msys-2.0.dll"), "w").close()
            self.assertEqual(pids(), [50, 40, 20, 10])
            ask.assert_called_with(os.path.join(folder, "ps.exe"), "-e")
            for trouble in (FileNotFoundError(), subprocess.TimeoutExpired("ps", 1)):
                ask.side_effect = trouble
                self.assertEqual(pids(), [50, 40])


class WindowsListTest(unittest.TestCase):

    def test_who_is_listed_and_has_ended(self):
        """What Windows answers, on every system from a stand-in for its library."""
        # number: (may I ask whether it has ended, may I ask at all, the error if not)
        asked = {10: (True, True, 0), 20: (True, True, 0), 30: (False, False, 87),
                 40: (False, False, 5), 50: (False, True, 0)}
        rows, error = [], [0]

        def following(_snapshot, entry):
            if rows:
                entry.pid, entry.parent = rows.pop(0), 1
                return 1
            return 0

        def first(snapshot, entry):
            rows[:] = asked
            return following(snapshot, entry)

        def open_process(rights, _inherit, pid):
            whether, at_all, error[0] = asked[pid]
            return pid if (whether if rights & 0x100000 else at_all) else None

        def times(handle, made, *_others):
            made.dwLowDateTime = 100 + handle
            return 1

        library = types.SimpleNamespace(
            CreateToolhelp32Snapshot=lambda *_: 7, Process32FirstW=first,
            Process32NextW=following, OpenProcess=open_process, GetProcessTimes=times,
            WaitForSingleObject=lambda handle, _ms: {20: 0, 50: 0xffffffff}.get(handle, 0x102),
            CloseHandle=lambda handle: 1)
        with mock.patch.object(ctypes, "WinDLL", lambda *_, **__: library, create=True), \
                mock.patch.object(ctypes, "get_last_error", lambda: error[0], create=True):
            table = livingprocs._from_windows()
        self.assertEqual({p.pid: p.began for p in table.values()}, {10: 110, 40: None, 50: 150})


class LinuxListTest(HomeTestCase):

    def test_another_start_of_the_computer_gives_other_numbers(self):
        rest = " ".join(str(n) for n in range(5, 53))
        got = []
        for boot in ("one", "two"):
            root = self.folder(boot)
            self.write(root + "/sys/kernel/random/boot_id", boot + "\n")
            self.write(root + "/42/stat", "42 (a) S 7 " + rest)
            self.write(root + "/43/other", "")  # it has ended meanwhile
            self.write(root + "/44/stat", "")   # and this one while it was read
            with mock.patch.object(livingprocs.os, "readlink", lambda _: str(os.getpid())):
                got.append(livingprocs._from_proc(root))
            self.assertEqual(list(got[-1]), [42])
        self.assertNotEqual(got[0][42].began, got[1][42].began)
        self.assertEqual({t[42].began % livingprocs._TICKS for t in got}, {22})
        with mock.patch.object(livingprocs.os, "readlink", lambda _: "1"):
            with self.assertRaises(ValueError, msg="the list of another sandbox"):
                livingprocs._from_proc(self.folder("one"))


class LineageTest(unittest.TestCase):

    def pids(self, *rows, stale):
        table = {row[0]: livingprocs.Process(*row) for row in rows}
        with mock.patch.object(livingprocs, "PARENTS_CAN_BE_STALE", stale):
            return [p.pid for p in livingprocs.lineage(table, 3)]

    def test_a_parent_that_is_younger_than_its_child_is_another_program(self):
        """Windows keeps the number of a dead parent, and gives it away again."""
        rows = (3, 2, 50), (2, 1, 40), (1, 0, 30)
        self.assertEqual(self.pids(*rows, stale=True), [3, 2, 1])
        for wrong in ((2, 1, 60), (2, 1, None)):
            self.assertEqual(self.pids(rows[0], wrong, rows[2], stale=True), [3])
            self.assertEqual(self.pids(rows[0], wrong, rows[2], stale=False), [3, 2, 1])

    def test_a_circle_and_a_missing_process_end_it(self):
        self.assertEqual(self.pids((3, 2, 5), (2, 3, 5), stale=False), [3, 2])
        self.assertEqual(self.pids((4, 2, 5), stale=False), [])


class SandboxTest(unittest.TestCase):

    def test_a_sandbox_has_a_process_list_of_its_own(self):
        """Only Linux has such lists; elsewhere all programs see the same one."""
        mine = livingprocs.namespace()
        self.assertEqual(mine, livingprocs.namespace())
        if not LINUX:
            self.assertEqual(mine, "")
            return
        self.assertRegex(mine, r"^pid:\[\d+\]$")
        said = in_own_process_list(
            "print(livingprocs.namespace(), len(livingprocs.processes()))").split()
        self.assertRegex(said[0], r"^pid:\[\d+\]$")
        self.assertNotEqual(said[0], mine)
        self.assertLess(int(said[1]), 5)


class ComputerTest(HomeTestCase):

    def setUp(self):
        super().setUp()
        self.memfor = os.path.join(self.home, ".memfor")
        self.file = os.path.join(self.memfor, livingprocs.FILE)

    def without_number(self):
        patch = mock.patch.object(livingprocs, "_own_number", lambda: None)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_own_number_of_a_computer_is_only_shown_as_a_hash(self):
        with mock.patch.object(livingprocs, "_own_number", lambda: "secret-7"):
            got = livingprocs.computer(self.memfor, make=True)
        self.assertEqual(got, "214a3aa0e5d5069f")
        self.assertFalse(os.path.exists(self.memfor), "nothing has to be made")

    def test_this_computer_answers_the_same_in_another_program(self):
        got = livingprocs.computer(self.memfor, make=True)
        self.assertRegex(got, r"^[0-9a-f]{16}$")
        said = subprocess.run(
            [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1])\n"
             "import agentware_lib.core.livingprocs as l; print(l.computer(sys.argv[2]))",
             os.path.dirname(os.path.dirname(os.path.dirname(livingprocs.__file__))),
             self.memfor], stdout=subprocess.PIPE, encoding="utf-8", check=True)
        self.assertEqual(said.stdout.strip(), got)

    def test_without_a_number_a_start_makes_one_and_a_reader_does_not(self):
        self.without_number()
        self.assertIsNone(livingprocs.computer(self.memfor))
        self.assertFalse(os.path.exists(self.memfor))
        got = livingprocs.computer(self.memfor, make=True)
        self.assertEqual({livingprocs.computer(self.memfor) for _ in range(3)}, {got})
        self.assertEqual(livingprocs.computer(self.memfor, make=True), got)
        with open(self.file, encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines()[1], livingprocs.platform.node())

    def test_a_home_that_is_copied_into_another_container_is_another_computer(self):
        self.without_number()
        got = livingprocs.computer(self.memfor, make=True)
        with mock.patch.object(livingprocs.platform, "node", lambda: "other"):
            self.assertNotEqual(livingprocs.computer(self.memfor), got)

    def test_a_half_written_number_is_no_number(self):
        self.without_number()
        self.write(self.file, "0123\n")
        self.assertIsNone(livingprocs.computer(self.memfor))
        self.assertRegex(livingprocs.computer(self.memfor, make=True), r"^[0-9a-f]{16}$")

    def test_ten_starts_at_once_get_one_number(self):
        self.without_number()
        with concurrent.futures.ThreadPoolExecutor(10) as pool:
            got = list(pool.map(lambda _: livingprocs.computer(self.memfor, make=True),
                                range(10)))
        self.assertEqual(len(set(got)), 1, got)

    def test_what_the_systems_say_without_a_number(self):
        look = livingprocs._own_number.__wrapped__
        for said, want in (("", None), ("uninitialized\n", None), ("abc\n", "abc")):
            with mock.patch.object(livingprocs, "SYSTEM", "linux"), \
                    mock.patch("builtins.open", mock.mock_open(read_data=said)):
                self.assertEqual(look(), want)
            with mock.patch.object(livingprocs, "SYSTEM", "macos"), \
                    mock.patch.object(livingprocs, "_ask", lambda *_, s=said: (
                        '  "IOPlatformUUID" = "%s"\n' % s.strip())):
                self.assertEqual(look(), want)
        for system, way in (("linux", "builtins.open"),
                            ("macos", livingprocs.__name__ + "._ask"),
                            ("windows", livingprocs.__name__ + "._windows_number")):
            with mock.patch.object(livingprocs, "SYSTEM", system), \
                    mock.patch(way, side_effect=FileNotFoundError):
                self.assertIsNone(look())

    def test_a_system_that_does_not_answer_is_not_one_without_a_number(self):
        """A number made then would be another one than the system tells the next time:
        a chat that lives would count as one of another computer."""
        livingprocs._own_number.cache_clear()
        self.addCleanup(livingprocs._own_number.cache_clear)
        for system, way, trouble in (
                ("linux", "builtins.open", PermissionError()),
                ("macos", livingprocs.__name__ + "._ask", subprocess.TimeoutExpired("a", 1)),
                ("macos", livingprocs.__name__ + "._ask", subprocess.CalledProcessError(1, "a")),
                ("windows", livingprocs.__name__ + "._windows_number", PermissionError())):
            with self.subTest(system=system, trouble=trouble), \
                    mock.patch.object(livingprocs, "SYSTEM", system):
                with mock.patch(way, side_effect=trouble):
                    self.assertIsNone(livingprocs.computer(self.memfor, make=True))
                self.assertFalse(os.path.exists(self.memfor), "nothing was made")
        with mock.patch.object(livingprocs, "SYSTEM", "windows"), \
                mock.patch.object(livingprocs, "_windows_number", lambda: "secret-7"):
            self.assertEqual(livingprocs.computer(self.memfor), "214a3aa0e5d5069f",
                             "it is asked again")


if __name__ == "__main__":
    unittest.main()
