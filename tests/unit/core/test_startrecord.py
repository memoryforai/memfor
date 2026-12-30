"""Owning unit file for `agentware_lib.core.startrecord` (R-MOD-06).

The record is tried with real processes: a small program stands for the harness, and
its children, what it leaves behind and an outsider ask whose session it is.
"""

from tests._paths import CAN_SYMLINK, HAS_MODE_BITS
from tests.unit.core._record_support import ASK, CHAT, ComputerTestCase
from tests.unit.core._session_support import IMPORTS, in_own_process_list

import concurrent.futures
import json
import os
import stat
import subprocess
import sys
import time
import types
import unittest
import uuid
from unittest import mock

import agentware_lib.core.livingprocs as livingprocs  # noqa: E402
import agentware_lib.core.startrecord as startrecord  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402

Refused = startrecord.Refused
WINDOWS = os.name == "nt"


class RecordTestCase(ComputerTestCase):

    def live(self, record):
        """The note of the process that this record names."""
        return record.beside(".live-%(PID)s-%(BEGAN)s" % record)

    def refused(self, situation, function, *args, **kwargs):
        with self.assertRaises(Refused) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.situation, situation, args)
        self.assertRegex(str(caught.exception), "^memfor: ")
        return caught.exception


class WriteTest(RecordTestCase):

    def test_what_is_written_is_read(self):
        given = self.given(PROJECT=os.path.join(self.tmp, "über = $(x) 'y'"))
        written = startrecord.write(given)
        got = startrecord.read(written.path)
        self.assertEqual(got, written)
        self.assertEqual({k: got[k] for k in given}, given)
        self.assertEqual(got["PID"], str(os.getpid()))
        self.assertEqual(int(got["BEGAN"]), livingprocs.processes()[os.getpid()].began)
        self.assertEqual((got["PARENT"], got["SWITCHES"]), ("", ""))
        self.assertLess(abs(got.written - time.time()), 60)
        with open(written.path, "rb") as f:
            data = f.read()
        self.assertTrue(data.startswith(b"FORMAT=1\nID=" + got["ID"].encode() + b"\n"))
        self.assertTrue(data.endswith(b"\nEND=1\n"))
        self.assertNotIn(b"\r", data)

    def test_the_files_are_private(self):
        record = startrecord.write(self.given())
        self.assertTrue(os.path.samefile(os.path.dirname(record.path), startrecord.starts()))
        startrecord.note_chat(CHAT, record)
        modes = [stat.S_IMODE(os.stat(p).st_mode) for p in (
            startrecord.home(), startrecord.starts(), startrecord.chats(), record.path,
            self.live(record), os.path.join(startrecord.chats(), CHAT))]
        if HAS_MODE_BITS:
            self.assertEqual(modes[1:], [0o700, 0o700, 0o600, 0o600, 0o600])

    def test_a_record_without_what_it_needs_is_not_written(self):
        for change in ({"TEAM_ID": ""}, {"MEMORY": ""}, {"KIND": "talk"},
                       {"HARNESS": "codx"}, {"COLOUR": "red"}, {"PLAN": "x"}):
            with self.assertRaises(ValueError, msg=change):
                startrecord.write(self.given(**change))
        self.assertFalse(os.path.exists(startrecord.starts()))

    def test_only_a_run_has_a_plan_and_targets(self):
        got = startrecord.write(self.given(KIND="run", PLAN="261226-x", FOLDER_1="/a",
                                           FOLDER_2="/b"))
        got = startrecord.read(got.path)
        self.assertEqual((got["PLAN"], got["FOLDER_1"], got["FOLDER_2"]),
                         ("261226-x", "/a", "/b"))
        with self.assertRaises(ValueError):
            startrecord.write(self.given(KIND="run", FOLDER_X="/a"))

    def test_control_character_is_refused(self):
        """R4. Such a name is one value here, whether or not a system can hold it."""
        for sign in ("\n", "\r", "\t", "\x00", "\x7f", "\x1b"):
            refused = self.refused("bad value", startrecord.write,
                                   self.given(PROJECT="/a" + sign + "TEAM_ID=other"))
            self.assertIn("PROJECT", str(refused))
            self.assertIn("Nothing was started.", str(refused))
            self.assertNotIn(sign + "TEAM_ID", str(refused))
        self.assertFalse(os.path.exists(startrecord.starts()))
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "https://ana:secret@x\nEND=1"}):
            self.assertNotIn("secret", str(self.refused(
                "bad value", startrecord.write, self.given())))

    def test_git_gets_what_the_calling_shell_had(self):
        shell = {"PATH": "/a:/b", "HTTPS_PROXY": "http://p", "no_proxy": "x",
                 "GIT_DIR": "/evil", "XDG_CONFIG_HOME": "/evil", "ALL_PROXY": "",
                 "XDG_RUNTIME_DIR": "/run/user/7"}
        got = startrecord.write(self.given(), environ=shell)
        passed = {k: v for k, v in got.items() if k.startswith("GIT_")}
        want = {"GIT_PATH": "/a:/b", "GIT_PASS_HTTPS_PROXY": "http://p",
                "GIT_PASS_no_proxy": "x"}
        if sys.platform.startswith("linux"):
            want["GIT_PASS_XDG_RUNTIME_DIR"] = "/run/user/7"
        self.assertEqual(passed, want)
        for name in ("GIT_DIR", "XDG_CONFIG_HOME"):
            self.assertNotIn(name, gitenv.environment(shell))
        # Windows does not tell `no_proxy` from `NO_PROXY`, so git gets each name once there.
        spelled = str.upper if os.name == "nt" else str
        self.assertEqual({k: v for k, v in gitenv.environment(shell).items() if k in (
            "HTTPS_PROXY", spelled("no_proxy"), "XDG_RUNTIME_DIR")},
            {spelled(k[len("GIT_PASS_"):]): v for k, v in want.items() if k != "GIT_PATH"})

    def test_ten_records_at_once_are_all_whole(self):
        def one(n):
            return startrecord.write(self.given(PROJECT="/p%d" % n * 500))

        with concurrent.futures.ThreadPoolExecutor(10) as pool:
            got = list(pool.map(one, range(10)))
        self.assertEqual(len({r["ID"] for r in got}), 10)
        read = startrecord.records()
        self.assertEqual({r["PROJECT"] for r in read}, {"/p%d" % n * 500 for n in range(10)})
        names = os.listdir(startrecord.starts())
        self.assertEqual(sorted(n.split(".")[1].split("-")[0] for n in names), ["env"] * 10 + ["live"] * 10)

    def test_the_handover_leads_to_the_same_memory(self):
        record = startrecord.write(self.given())
        given = startrecord.handover(record)
        self.assertEqual(given, {
            "MEMFOR_START": record.path, "AGENTWARE_KNOWLEDGE_DIR": self.ops,
            "AGENTWARE_ORG_ROOT": record["REPO"], "AGENTWARE_TEAM": "ops",
            "AGENTWARE_USER_HANDLE": "ana", "AGENTWARE_CLI": "claude"})
        with mock.patch.dict(os.environ, given):
            self.assertEqual(startrecord.current(), record)
        self.assertEqual(startrecord.handover(startrecord.write(
            self.given(SWITCHES="/s")))["AGENTWARE_CONFIG_HOME"], "/s")


class ReadTest(RecordTestCase):
    """R3, `test_record_is_complete_and_mine`: half, foreign, wrong mode, planted."""

    def setUp(self):
        super().setUp()
        self.record = startrecord.write(self.given())
        self.path = self.record.path
        with open(self.path, "rb") as f:
            self.data = f.read()

    def put(self, data):
        with open(self.path, "wb") as f:
            f.write(data)

    def test_without_the_variable_there_is_none(self):
        self.assertIsNone(startrecord.current())
        with mock.patch.dict(os.environ, {startrecord.VARIABLE: " "}):
            self.assertIsNone(startrecord.current())

    def test_a_half_one_is_refused_at_every_length(self):
        for length in list(range(0, len(self.data), 7)) + [len(self.data) - 1]:
            self.put(self.data[:length])
            self.refused("lost start", startrecord.read, self.path)
        self.put(self.data)
        self.assertEqual(startrecord.read(self.path), self.record)

    def test_changed_lines_are_refused(self):
        number = self.record["ID"].encode()
        for old, new in (
                (b"END=1\n", b"END=1\nTEAM_ID=other\n"),
                (b"END=1\n", b"END=1\nCOLOUR=red\n"), (b"END=1\n", b"END=2\n"),
                (b"TEAM_ID=id-ops\n", b"TEAM_ID=id-ops\nTEAM_ID=other\n"),
                (b"TEAM_ID=id-ops\n", b"TEAM_ID=\n"), (b"TEAM_ID=id-ops\n", b""),
                (b"SWITCHES=\n", b""), (b"TEAM=ops\n", b"TEAM\n"),
                (b"TEAM=ops\n", b"TEAM=o\x1bps\n"), (b"TEAM=ops\n", b"TEAM=ops\r\n"),
                (b"KIND=chat\n", b"KIND=talk\n"), (b"PID=", b"PID=x"),
                (b"FORMAT=1\n", b"FORMAT=0\n"), (b"FORMAT=1\n", b""),
                (b"ID=" + number, b"ID=261226-000000000000")):
            self.assertIn(old, self.data)
            self.put(self.data.replace(old, new, 1))
            self.refused("lost start", startrecord.read, self.path)

    def test_an_unknown_line_is_no_fault(self):
        self.put(self.data.replace(b"END=1\n", b"COLOUR=red\nEND=1\n"))
        self.assertEqual(startrecord.read(self.path)["COLOUR"], "red")

    def test_a_higher_format_is_refused_as_newer(self):
        self.put(b"FORMAT=2\nWHATEVER\n")
        refused = self.refused("newer record", startrecord.read, self.path)
        self.assertIn("made by a newer memfor", str(refused))

    def test_another_mode_is_refused(self):
        for mode in (0o644, 0o640, 0o602, 0o400):
            os.chmod(self.path, mode)
            if HAS_MODE_BITS:
                self.refused("lost start", startrecord.read, self.path)
            else:  # Windows knows only "read only"
                self.assertEqual(startrecord.read(self.path), self.record)
        os.chmod(self.path, 0o600)

    def test_a_folder_that_others_can_write_into_is_refused(self):
        os.chmod(startrecord.starts(), 0o777)
        if HAS_MODE_BITS:
            self.refused("lost start", startrecord.read, self.path)
        else:
            self.assertEqual(startrecord.read(self.path), self.record)

    def test_a_file_of_somebody_else_is_refused(self):
        """Windows has no numbers for persons; there the place alone decides."""
        me = getattr(os, "getuid", lambda: 0)()
        for uid, mode, mine in ((me, 0o600, True), (me + 1, 0o600, False), (me, 0o640, False)):
            with mock.patch.object(startrecord.os, "getuid", lambda: me, create=True):
                self.assertEqual(startrecord._private(
                    types.SimpleNamespace(st_uid=uid, st_mode=0o100000 | mode)), mine)
        with mock.patch.object(startrecord.os, "getuid", lambda: me + 1, create=True):
            self.refused("lost start", startrecord.read, self.path)

    def test_a_planted_place_is_refused(self):
        name = os.path.basename(self.path)
        planted = os.path.join(self.folder("shop", "starts"), name)
        with open(planted, "wb") as f:
            f.write(self.data)
        os.chmod(planted, 0o600)
        os.chmod(os.path.dirname(planted), 0o700)  # so only its place is wrong
        other = os.path.join(startrecord.starts(), "261226-3a0c07f00019.env")
        os.link(self.path, other)  # a whole record of mine under another name
        short = os.path.join(startrecord.starts(), "2.env")  # it would name others too
        with open(short, "wb") as f:
            f.write(self.data.replace(self.record["ID"].encode(), b"2"))
        os.chmod(short, 0o600)
        for path in (planted, other, short, self.path + ".gone", self.path[:-4], name,
                     os.path.join(startrecord.starts(), "x", "..", "..", "shop", name),
                     startrecord.starts()):
            self.refused("lost start", startrecord.read, path)
        self.assertEqual(startrecord.read(
            os.path.join(startrecord.starts(), "..", "starts", name)), self.record)

    def test_a_link_or_a_folder_in_its_place_is_refused(self):
        kept = os.path.join(self.shop, "kept.env")
        os.replace(self.path, kept)
        if CAN_SYMLINK and not WINDOWS:
            os.symlink(kept, self.path)
            self.refused("lost start", startrecord.read, self.path)
            os.unlink(self.path)
        if hasattr(os, "mkfifo"):  # it would wait for a writer for ever
            os.mkfifo(self.path, 0o600)
            self.refused("lost start", startrecord.read, self.path)
            os.unlink(self.path)
        os.mkdir(self.path)
        self.refused("lost start", startrecord.read, self.path)


class AliveTest(RecordTestCase):
    """R5 and R6: real processes give the four answers."""

    def test_alive_four_answers(self):
        harness, record = self.session()
        env = startrecord.handover(record)
        self.assertEqual(harness.run(ASK, env), "mine")
        self.assertEqual(startrecord.alive(record), "elsewhere", "I am its parent, no child")
        hidden = startrecord.look()._replace(processes=None)
        self.assertEqual(startrecord.alive(record, hidden), "unknown")
        harness.end()
        self.assertEqual(startrecord.alive(record), "ended")

    def test_any_start_alive(self):
        """The updater asks it: is somebody at work, in whatever team? The job that asks is
        nobody, and whoever cannot be seen may be there."""
        self.assertIsNone(startrecord.any_start_alive())
        startrecord.write(self.given(KIND="job"), pid=os.getpid())
        self.assertIsNone(startrecord.any_start_alive())
        harness, record = self.session(TEAM_ID="id-ui", TEAM="ui")
        self.assertEqual(startrecord.any_start_alive(), record)
        harness.end()
        self.assertIsNone(startrecord.any_start_alive())
        with mock.patch.object(startrecord, "alive", return_value=startrecord.UNKNOWN):
            self.assertEqual(startrecord.any_start_alive(), record)

    def test_a_run_in_a_memory(self):
        """The night waits for it, and `memfor setup` names it, however quiet it is."""
        ui = self.team("work", "ui", "id-ui")
        self.session()
        run, record = self.session(KIND="run", PLAN="pot")
        self.assertEqual(startrecord.living_run(self.ops + os.sep), record)
        self.assertIsNone(startrecord.living_run(ui))
        with mock.patch.object(startrecord, "alive", return_value=startrecord.UNKNOWN):
            self.assertIsNone(startrecord.living_run(self.ops))
        run.end()
        self.assertIsNone(startrecord.living_run(self.ops))

    def test_the_harness_itself_is_mine(self):
        record = startrecord.write(self.given())
        self.assertEqual(startrecord.alive(record), "mine")
        os.unlink(self.live(record))
        self.assertEqual(startrecord.alive(record), "mine", "the record names it too")
        record["BEGAN"] = str(int(record["BEGAN"]) - 1)
        self.assertEqual(startrecord.alive(record), "ended", "my number, another process")

    def test_leftover_terminal(self):
        """R6: a program without a parent in the session, like a shell in tmux."""
        first, record = self.session()
        env = startrecord.handover(record)
        self.assertEqual(first.run(ASK, env, way="left behind"), "elsewhere")
        out, done = json.loads(first.run(
            "import time\nwhile %d in livingprocs.processes(): time.sleep(0.05)\n"
            % first.pid + ASK, env, way="later"))
        first.end()
        deadline = time.monotonic() + 30
        while not os.path.exists(done) and time.monotonic() < deadline:
            time.sleep(0.05)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "ended")
        second, _ = self.session()
        self.assertEqual(second.run(ASK, env), "ended", "it asks for the first one")

    def test_a_program_that_names_no_record_is_found_by_its_parents(self):
        """Somebody has taken MEMFOR_START away."""
        ask = ("import agentware_lib.core.startrecord as startrecord\n"
               "print(startrecord.current(), startrecord.has_parent())")
        self.assertFalse(startrecord.has_parent(), "there is no folder yet")
        first, record = self.session()
        second, other = self.session()
        self.assertEqual(first.run(ask), "None True")
        self.assertEqual(first.run(ask, way="left behind"), "None False")
        self.assertFalse(startrecord.has_parent(), "I am its parent, no child")
        with mock.patch.object(livingprocs, "processes", lambda: None):
            self.assertFalse(startrecord.has_parent(), "nobody can see it")
        os.unlink(other.path)
        self.assertEqual(second.run(ask), "None True", "it lives, and its record is gone")
        with mock.patch.object(livingprocs, "computer", lambda *_, **__: "0" * 16):
            startrecord.add_living(record, os.getpid(),
                                   livingprocs.processes()[os.getpid()].began)
            self.assertFalse(startrecord.has_parent(), "a home that was copied")

    def test_sandboxed_shell_counts_as_inside(self):
        """R7. Only Linux gives a sandbox a process list of its own."""
        _, record = self.session()
        with mock.patch.dict(os.environ, startrecord.handover(record)):
            if sys.platform.startswith("linux"):
                self.assertEqual(in_own_process_list(ASK), "unknown")
            else:
                self.assertEqual(record["NS"], "")
        there = startrecord.look()._replace(namespace="pid:[1]")
        self.assertEqual(startrecord.alive(record, there), "unknown")
        self.assertEqual(startrecord.alive(record, there._replace(namespace=None)), "unknown")

    def test_time_zone_and_language_change_nothing(self):
        harness, record = self.session()
        env = dict(startrecord.handover(record), TZ="Asia/Kolkata", LC_ALL="de_DE.UTF-8")
        self.assertEqual(harness.run(ASK, env), "mine")

    def test_a_copied_home_is_another_computer(self):
        _, record = self.session()
        there = startrecord.look()._replace(computer="0" * 16)
        self.assertEqual(startrecord.alive(record, there), "ended")
        self.assertEqual(startrecord.alive(record, there._replace(namespace="pid:[1]")),
                         "ended", "the computer is asked first")

    def test_a_computer_without_a_number(self):
        with mock.patch.object(livingprocs, "_own_number", lambda: None):
            record = startrecord.write(self.given())
            self.assertEqual(startrecord.alive(record), "mine")
            with mock.patch.object(livingprocs.platform, "node", lambda: "other"):
                self.assertEqual(startrecord.alive(record), "ended")
            os.unlink(os.path.join(startrecord.home(), livingprocs.FILE))
            self.assertEqual(startrecord.alive(record), "mine", "nobody can tell")

    def test_a_computer_that_does_not_say_which_one_it_is(self):
        """It has a number and could not be asked: a person reads a sentence, and a session
        that is open already is not taken for one of another computer."""
        record = startrecord.write(self.given())
        before = self.files()
        with mock.patch.object(livingprocs, "_own_number", side_effect=PermissionError):
            said = str(self.refused("no record", startrecord.write, self.given()))
            self.assertEqual(startrecord.alive(record), "mine")
        self.assertIn("Nothing was started.", said)
        self.assertEqual(self.files(), before)

    def test_a_number_that_is_used_again_is_another_process(self):
        harness, record = self.session()
        os.unlink(self.live(record))
        record["BEGAN"] = str(int(record["BEGAN"]) - 1)
        startrecord.add_living(record, int(record["PID"]), int(record["BEGAN"]))
        self.assertEqual(startrecord.alive(record), "ended")
        self.assertIsNone(harness.process.poll())

    def test_a_start_time_that_nobody_tells_is_no_end(self):
        _, record = self.session()
        sight = startrecord.look()
        pid = int(record["PID"])
        nameless = dict(sight.processes)
        nameless[pid] = nameless[pid]._replace(began=None)
        self.assertEqual(startrecord.alive(record, sight._replace(processes=nameless)),
                         "unknown")
        with mock.patch.object(livingprocs, "processes", lambda: None):
            blind = startrecord.write(self.given(), pid=pid)  # begun in a sandbox
        self.assertEqual(blind["BEGAN"], "0")
        self.assertEqual(startrecord.alive(startrecord.read(blind.path)), "unknown")
        del nameless[pid]
        self.assertEqual(startrecord.alive(blind, sight._replace(processes=nameless)), "ended")

    def test_a_chat_that_moves_to_another_process_stays_mine(self):
        first, record = self.session()
        second, _ = self.session()
        env = startrecord.handover(record)
        self.assertEqual(second.run(ASK, env), "elsewhere")
        startrecord.add_living(record, second.pid,
                               livingprocs.processes()[second.pid].began)
        first.end()
        self.assertEqual(second.run(ASK, env), "mine")
        second.end()
        self.assertEqual(startrecord.alive(record), "ended")

    def test_twenty_new_processes_at_once_all_stand_there(self):
        record = startrecord.write(self.given())
        other = startrecord.write(self.given())
        with concurrent.futures.ThreadPoolExecutor(10) as pool:
            list(pool.map(lambda n: startrecord.add_living(record, n, n), range(1, 21)))
        startrecord.add_living(other, 99, 99)
        for ending in (".live-77", ".live-77-", ".live-77-77.tmp", ".live-x-77", ".livex"):
            self.write(record.beside(ending), "")  # none of these is a note
        me = (os.getpid(), int(record["BEGAN"]))
        self.assertEqual(startrecord.living(record), {(n, n) for n in range(1, 21)} | {me})
        self.assertEqual(startrecord.living(other), {(99, 99), me})

    def test_twenty_real_processes_note_themselves_in_one_moment(self):
        """Each its own program, held back until all are there, ten notes each."""
        record = startrecord.write(self.given())
        go = os.path.join(self.tmp, "go")
        code = IMPORTS + (
            "import os, time\nimport agentware_lib.core.startrecord as startrecord\n"
            "record = startrecord.read(%r)\nprint('ready', flush=True)\n"
            "while not os.path.exists(%r): time.sleep(0.001)\n"
            "for n in range(10): startrecord.add_living(record, os.getpid(), n + 1)\n"
            % (record.path, go))
        writers = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
                   for _ in range(20)]
        for writer in writers:
            self.addCleanup(writer.stdout.close)
            self.addCleanup(writer.wait)
            self.addCleanup(writer.kill)
        self.assertEqual({w.stdout.readline().strip() for w in writers}, {b"ready"})
        self.write(go, "")
        self.assertEqual({w.wait() for w in writers}, {0})
        self.assertEqual(startrecord.living(record),
                         {(w.pid, n + 1) for w in writers for n in range(10)}
                         | {(os.getpid(), int(record["BEGAN"]))})


class CleanUpTest(RecordTestCase):

    def test_only_old_records_of_ended_sessions_go(self):
        ended, old = self.session()
        self.write(old.beside(".claude.json"), "{}")
        startrecord.note_chat(CHAT, old)
        _, living = self.session()
        ended.end()
        newer = os.path.join(startrecord.starts(), "261226-3a0c07f00019.env")
        self.write(newer, "FORMAT=2\n")
        os.chmod(newer, 0o600)
        day = 24 * 3600
        self.assertEqual(startrecord.clean_up(time.time() + 59 * day), [])
        self.assertEqual(startrecord.clean_up(time.time() + 61 * day), [old["ID"]])
        left = {n for n in os.listdir(startrecord.starts())}
        self.assertEqual(left, {os.path.basename(newer), living["ID"] + ".env",
                                os.path.basename(self.live(living))})
        self.assertEqual(startrecord.chat(CHAT)["START"], old["ID"], "chat files stay")

    def test_after_a_cut_the_record_is_still_there(self):
        harness, old = self.session()
        harness.end()
        real = os.unlink

        def cut(path):
            if ".live-" in path:
                raise OSError("cut")
            real(path)

        later = time.time() + 61 * 24 * 3600
        with mock.patch.object(startrecord.os, "unlink", cut):
            self.assertEqual(startrecord.clean_up(later), [])
        self.assertEqual(startrecord.read(old.path), old)
        self.assertEqual(startrecord.clean_up(later), [old["ID"]])
        self.assertEqual(os.listdir(startrecord.starts()), [])

    def test_a_start_that_opened_nothing_leaves_nothing(self):
        one, other = startrecord.write(self.given()), startrecord.write(self.given())
        self.write(one.beside(".claude.json"), "{}")
        self.assertTrue(startrecord.forget(one))
        left = os.listdir(startrecord.starts())
        self.assertIn(other["ID"] + ".env", left)
        self.assertEqual([n for n in left if not n.startswith(other["ID"])], [])
        self.assertTrue(startrecord.forget(one), "gone already")

    def test_without_a_folder_there_is_nothing(self):
        self.assertEqual((startrecord.records(), startrecord.clean_up()), ([], []))


class ChatTest(RecordTestCase):

    def test_a_chat_keeps_its_team_and_gets_a_new_start(self):
        first = startrecord.write(self.given())
        self.assertIsNone(startrecord.chat(CHAT))
        startrecord.note_chat(CHAT, first)
        self.assertEqual(startrecord.chat(CHAT), {
            "START": first["ID"], "TEAM_ID": "id-ops", "HARNESS": "claude",
            "PROJECT": self.shop})
        path = os.path.join(startrecord.chats(), CHAT)
        with open(path, "ab") as f:
            f.write(b"OPENED=/later\n")  # a line that a later memfor adds
        second = startrecord.write(self.given())
        startrecord.note_chat(CHAT, second)
        got = startrecord.chat(CHAT)
        self.assertEqual((got["START"], got["OPENED"]), (second["ID"], "/later"))
        other = startrecord.write(self.given(TEAM_ID="id-ui", TEAM="ui"))
        self.refused("other chat", startrecord.note_chat, CHAT, other)
        self.assertEqual(startrecord.chat(CHAT), got)

    def test_a_number_that_is_a_path_is_refused(self):
        record = startrecord.write(self.given())
        before = self.files()
        for number in ("../starts/%s.env" % record["ID"], "a/b", "..", "", "aux", "a" * 200,
                       "-" * 20, CHAT + "\n", "C:\\x\\y\\z\\1"):
            self.refused("other chat", startrecord.chat, number)
            self.refused("other chat", startrecord.note_chat, number, record)
        self.assertEqual(self.files(), before)

    def test_has_a_chat_a_file(self):
        self.assertFalse(startrecord.has_file(CHAT))
        startrecord.note_chat(CHAT, startrecord.write(self.given()))
        self.assertTrue(startrecord.has_file(CHAT))
        for number in ("", "..", "../chats/" + CHAT, CHAT + "\n"):
            self.assertFalse(startrecord.has_file(number), "a strange one is no refusal")

    def test_a_broken_file_belongs_to_nobody_we_know(self):
        path = os.path.join(startrecord.chats(), CHAT)
        for text in ("", "TEAM_ID=id-ops", "START=x\n", "TEAM_ID=\n", "TEAM_ID\n",
                     "TEAM_ID=id-ops\nTEAM_ID=id-ui\n"):
            self.write(path, text)
            self.refused("other chat", startrecord.chat, CHAT)

    def test_the_number_of_codex_tells_the_time(self):
        now = int(time.time() * 1000)
        number = str(uuid.UUID(int=now << 80 | 7 << 76 | 2 << 62 | 5))
        self.assertAlmostEqual(startrecord.chat_began(number), now / 1000, places=3)
        self.assertIsNone(startrecord.chat_began(CHAT), "version 4 is only random")
        self.assertIsNone(startrecord.chat_began("no-number-at-all"))


if __name__ == "__main__":
    unittest.main()
