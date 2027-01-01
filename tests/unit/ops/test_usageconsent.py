"""Owning unit file for `agentware_lib.ops.metrics.usageconsent` (R-MOD-06).

What a yes and a no do. A no has to hold in every case: wherever it stands, whatever goes
wrong while it is saved, and however old the yes is. And nothing is ever written or deleted
in a folder that memfor did not make.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import unittest
import uuid
from unittest import mock

from tests.unit.ops._usage_support import (
    SCRIPTS, UsageHomeTestCase, config, link_folder, usageconsent, usageswitch)

GATE, CHOICE, EMIT = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                      usageswitch.EMIT_KEY)
OPEN = GATE + "=1\n"
YES, NO = CHOICE + "=yes\n", CHOICE + "=no\n"
NAMES = ("2026-12-28.jsonl", "2026-12-29.jsonl", ".tmp-0a1b2c3d", "sent.json",
         ".tmp-4e5f6071")


class ConsentTestCase(UsageHomeTestCase):

    def file(self, *name):
        return os.path.join(self.usage, *name)

    def numbers(self):
        """Both on, and numbers of two days."""
        self.both_on()
        for name in NAMES:
            self.write(self.file(name), '{"t": "x"}\n' if name[:2] == "20" else "{}\n")

    def raw(self, content):
        os.makedirs(self.settings, exist_ok=True)
        with open(self.home_config, "wb") as f:
            f.write(content)

    def assertOff(self):
        self.assertFalse(usageswitch.counting())
        self.assertFalse(usageswitch.sending())
        self.assertFalse(os.path.exists(self.usage))


class YesTest(ConsentTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usageconsent.__doc__)

    def test_switching_on_makes_the_proof(self):
        self.write(self.home_config, OPEN)
        before = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.assertEqual(usageconsent.switch_on(), "")
        saved = json.loads(self.read(self.file("state.json")))
        self.assertEqual(sorted(saved), ["folder", "id", "key", "memories", "since"])
        self.assertRegex(saved["id"], r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
        self.assertLessEqual(before, saved["since"])
        self.assertLessEqual(saved["since"],
                             time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        self.assertEqual(saved["memories"], {}, "the first line of a memory adds it")
        self.assertRegex(saved["key"], r"^[0-9a-f]{64}$")
        self.assertIn(CHOICE + "=yes", self.read(self.home_config))
        self.assertEqual(usageswitch.saved_state(), saved)
        self.assertTrue(usageswitch.counting())

    def test_on_twice_changes_nothing_and_on_again_begins_anew(self):
        self.write(self.home_config, OPEN)
        usageconsent.switch_on()
        first = usageswitch.saved_state()
        self.assertEqual(usageconsent.switch_on(), "")
        self.assertEqual(usageswitch.saved_state(), first)
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertOff()
        self.assertIn(CHOICE + "=no", self.read(self.home_config))
        usageconsent.switch_on()
        second = usageswitch.saved_state()
        self.assertNotEqual(second["key"], first["key"])
        self.assertNotEqual(second["id"], first["id"])

    def test_whatever_was_no_yes_before_begins_anew(self):
        """A no, a slip or a missing line in the file; or a yes without its proof."""
        for text, damaged in ((OPEN + NO, False), (OPEN + CHOICE + "=perhaps\n", False),
                              (OPEN, False), (OPEN + YES, True)):
            with self.subTest(text=text, damaged=damaged):
                self.numbers()
                first = usageswitch.saved_state()
                if damaged:
                    self.write(self.file("state.json"), "{")
                self.write(self.home_config, text)
                self.assertEqual(usageconsent.switch_on(), "")
                self.assertNotEqual(usageswitch.saved_state()["key"], first["key"])
                self.assertEqual(sorted(os.listdir(self.usage)), [".lock", "state.json"])

    def test_on_while_the_main_switch_is_off_saves_the_word_and_makes_no_proof(self):
        self.assertEqual(usageconsent.switch_on(), "")
        self.assertEqual(usageswitch.own_choice(), "yes")
        self.assertEqual(usageswitch.choice(), "not-asked")
        self.assertFalse(os.path.exists(self.usage))
        with mock.patch.dict(os.environ, {GATE: "1"}):
            self.assertFalse(usageswitch.counting(), "nobody saw yet what is counted")
            self.assertTrue(usageconsent.to_ask())

    def test_on_says_so_if_another_line_says_no(self):
        for no in (b"\xef\xbb\xbf" + NO.encode(), b"export " + NO.encode()):
            self.raw(no + OPEN.encode())
            self.assertIn("another line", usageconsent.switch_on())
            self.assertOff()

    def test_on_says_so_if_the_file_or_the_folder_cannot_be_written(self):
        self.raw(OPEN.encode() + b"NAME=\xff\n")
        self.assertIn(self.home_config, usageconsent.switch_on())
        self.assertOff()
        self.write(self.home_config, OPEN)
        with mock.patch.object(usageswitch, "_take", return_value=None):
            self.assertIn(self.usage, usageconsent.switch_on())
        self.assertFalse(usageswitch.counting())
        with mock.patch.object(usageswitch, "_write_state", side_effect=OSError(28, "full")):
            self.assertIn(self.usage, usageconsent.switch_on())
        self.assertFalse(usageswitch.counting())

    def test_a_new_yes_ends_the_stop_of_the_server_and_says_if_it_cannot(self):
        self.both_on()
        self.write(self.file("sent.json"), '{"stop": true, "days": {}}')
        with mock.patch.object(usageswitch, "_take", return_value=None):
            self.assertIn(self.usage, usageconsent.switch_on())
        self.assertFalse(usageswitch.sending())
        self.assertEqual(usageconsent.switch_on(), "")
        self.assertTrue(usageswitch.sending())


class NoTest(ConsentTestCase):

    def test_a_no_typed_anywhere_into_the_file_deletes_with_the_next_command(self):
        utf16 = ("\r\n" + NO).replace("\n", "\r\n").encode("utf-16-le")
        for name, content in (
                ("at the end", (OPEN + YES + NO).encode()),
                ("at the beginning", (NO + OPEN + YES).encode()),
                ("behind a mark", b"\xef\xbb\xbf" + (NO + YES + OPEN).encode()),
                ("with export", (OPEN + YES + "export " + NO).encode()),
                ("by >> of PowerShell", (OPEN + YES).encode() + utf16),
                ("another word", (OPEN + YES + CHOICE + " = 'off'\n").encode())):
            with self.subTest(name):
                self.numbers()
                self.raw(content)
                self.assertEqual(usageswitch.own_choice(), "no")
                self.assertFalse(usageswitch.counting())
                usageconsent.clean_up()
                self.assertOff()
                self.write(self.home_config, OPEN + YES)
                self.assertFalse(usageswitch.counting(), "the yes that comes back is none")
                self.assertTrue(usageconsent.to_ask())

    def test_only_a_clear_no_deletes(self):
        self.numbers()
        before = sorted(os.listdir(self.usage))
        for text in (OPEN, OPEN + CHOICE + "=perhaps\n", OPEN + YES + CHOICE + "=noo\n",
                     "%s%s%s=0\n" % (OPEN, YES, EMIT), OPEN + YES + "# " + NO):
            self.write(self.home_config, text)
            usageconsent.clean_up()
        self.write(self.home_config, OPEN + NO)
        with mock.patch.object(usageswitch, "open", create=True, side_effect=PermissionError):
            usageconsent.clean_up()
        self.assertEqual(sorted(os.listdir(self.usage)), before)

    def test_off_that_was_stopped_half_way_is_finished_by_the_next_command(self):
        self.numbers()
        really, removed = os.remove, []

        def remove(path):
            if len(removed) == 2:
                raise KeyboardInterrupt
            removed.append(os.path.basename(path))
            really(path)

        with mock.patch.object(os, "remove", remove), self.assertRaises(KeyboardInterrupt):
            usageconsent.switch_off()
        self.assertNotIn("state.json", removed)
        self.assertFalse(usageswitch.counting())
        self.assertTrue(usageconsent.numbers_left())
        usageconsent.clean_up()
        self.assertOff()

    def test_commands_that_run_while_off_deletes_bring_nothing_back(self):
        program = (
            "import argparse, sys, time\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.ops.metrics.usagecount as c\n"
            "import agentware_lib.ops.metrics.usageswitch as u\n"
            "print('ready', flush=True)\n"
            "until = time.monotonic() + 20\n"
            "while time.monotonic() < until and u.counting():\n"
            "    c.ended(argparse.Namespace(command='recall', query='x'), 0)\n"
            "for _ in range(20):\n"
            "    c.ended(argparse.Namespace(command='recall', query='x'), 0)\n")
        self.both_on()
        env = dict(os.environ, AGENTWARE_CONFIG_HOME=self.settings)
        running = [subprocess.Popen([sys.executable, "-c", program, SCRIPTS], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                   for _ in range(2)]
        for one in running:
            self.assertEqual(one.stdout.readline().strip(), b"ready")
        until = time.monotonic() + 10
        while not usageswitch.day_files() and time.monotonic() < until:
            time.sleep(0.01)
        self.assertTrue(usageswitch.day_files(), "they count, so this test means something")
        self.assertEqual(usageconsent.switch_off(), "")
        for one in running:
            _out, err = one.communicate(timeout=60)
            self.assertEqual((one.returncode, err), (0, b""))
        self.assertOff()

    def test_a_no_that_cannot_be_written_deletes_the_proof_first(self):
        self.numbers()
        self.raw((OPEN + YES).encode() + b"NAME=\xff\n")
        removed, really = [], os.remove
        with mock.patch.object(os, "remove", lambda path: (
                removed.append(os.path.basename(path)), really(path))):
            said = usageconsent.switch_off()
        self.assertEqual(removed[0], "state.json")
        self.assertIn(self.home_config, said)
        self.assertEqual(usageswitch.own_choice(), "yes", "so this test means something")
        self.assertOff()

    def test_a_yes_that_another_program_writes_back_is_no_yes(self):
        self.numbers()
        before = self.read(self.home_config)
        self.assertEqual(usageconsent.switch_off(), "")
        self.write(self.home_config, before)  # it had read the file before the no
        self.assertOff()
        self.assertTrue(usageconsent.to_ask())

    def test_off_says_so_if_numbers_are_left(self):
        self.numbers()
        with mock.patch.object(usageconsent.filelock, "BUSY_WAITS", ()), \
                mock.patch.object(os, "remove", side_effect=PermissionError):
            self.assertIn(self.usage, usageconsent.switch_off())
        self.assertEqual(usageswitch.choice(), "no", "nothing more is counted")
        self.assertTrue(usageconsent.numbers_left())
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertFalse(usageconsent.numbers_left())

    def test_off_without_a_folder_is_fine(self):
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertEqual(usageswitch.choice(), "no")
        self.assertFalse(os.path.exists(self.usage))


class FolderTest(ConsentTestCase):

    def test_off_deletes_only_what_memfor_made(self):
        self.numbers()
        kept = [self.write(self.file(*name), "mine\n") for name in (
            ("notes.txt",), ("2026-12-29.jsonl.bak",), ("old", "2026-12-29.jsonl"),
            ("2026-12-30.jsonl", "a folder with such a name"))]
        beside = self.write(os.path.join(self.settings, "install.json"), "{}\n")
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertEqual(sorted(os.listdir(self.usage)),
                         ["2026-12-29.jsonl.bak", "2026-12-30.jsonl", "notes.txt", "old"])
        for path in kept:
            self.assertEqual(self.read(path), "mine\n")
        self.assertTrue(os.path.exists(beside))

    def test_off_never_follows_a_link_out_of_the_folder(self):
        outside = os.path.join(self.base, "outside")
        victim = self.write(os.path.join(outside, "2026-12-29.jsonl"), "theirs\n")
        self.both_on()
        link_folder(outside, self.file("2026-12-29.jsonl"))
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertEqual(self.read(victim), "theirs\n")

    def foreign(self, files):
        for name, text in files.items():
            self.write(self.file(name), text)
        return {name: self.read(self.file(name)) for name in files}

    def assertUntouched(self, files, word):
        """Neither on nor off nor a command touches it, and both say why."""
        for text in (OPEN, OPEN + YES, OPEN + NO, ""):
            self.write(self.home_config, text)
            self.assertFalse(usageconsent.to_ask(), "a yes could not be saved")
            for answer in (usageconsent.switch_on, usageconsent.switch_off):
                self.assertIn(word, answer())
                self.assertFalse(usageswitch.counting())
            usageconsent.clean_up()
            self.assertEqual({name: self.read(self.file(name)) for name in files}, files)
            self.assertEqual(sorted(os.listdir(self.usage)), sorted(files))
        self.assertEqual(usageswitch.own_choice(), "no", "a no is saved all the same")

    def test_a_folder_of_somebody_else_is_never_touched(self):
        for files in (
                {"2026-01-05.jsonl": '{"customer": 1}\n', "state.json": '{"mine": true}',
                 "sent.json": '{"mine": true}', "notes.txt": "keep"},
                {"2026-01-05.jsonl": '{"t": "x"}\n'},  # the names of ours, and no lock of ours
                {"2026-01-05.jsonl": '{"customer": 1}\n', ".lock": ""},
                {"state.json": "{", ".lock": "", "notes.txt": "keep"},
                # Only names of ours, and what stands in them is not.
                {"state.json": '{"version": 3, "jobs": ["theirs"]}', ".lock": ""},
                {"state.json": '{"id": "theirs", "key": "x"}', ".lock": ""},
                {"state.json": '{"since": "2026-01-01T00:00:00Z", "theirs": 1}', ".lock": ""},
                {"state.json": '{"id": "%s", "jobs": []}' % uuid.uuid4(), ".lock": ""},
                {"state.json": '["theirs"]', ".lock": ""},
                {"sent.json": '{"mail": "theirs"}', ".lock": ""},
                {"sent.json": '{"days": {"monday": "theirs"}}', ".lock": ""},
                {".tmp-0a1b2c3d": '{"version": 3}', ".lock": ""},
                {".tmp-theirs": "", ".lock": ""},
                {"2026-01-05.jsonl": '{"t": "2026', ".lock": "4711"}):
            with self.subTest(sorted(files)):
                self.assertUntouched(self.foreign(files), "was not made by memfor")
                for name in files:
                    os.remove(self.file(name))

    def test_what_a_power_cut_left_is_still_ours(self):
        """Without a state that can be read: empty files, files of zeros, and whole ones."""
        self.numbers()
        usageswitch.write_sent({"days": {}, "next": "2026-12-31T06:30:00Z"})
        wholes = {name: self.read(self.file(name)) for name in ("state.json", "sent.json")}
        for name, whole in wholes.items():
            for days in ("", "\0" * 40):
                for text in ("", "\0" * 40, whole, whole[:1], whole[:30], whole[:-9],
                             "\ufeff" + whole, json.dumps(json.loads(whole), indent=2)):
                    self.write(self.home_config, OPEN + NO)
                    self.write(self.file(".lock"), "")
                    self.write(self.file("2026-12-29.jsonl"), days)
                    self.write(self.file(name), text)
                    self.assertEqual(usageswitch.trouble(), "", (name, text))
                    self.assertEqual(usageconsent.switch_off(), "", (name, text))
                    self.assertFalse(os.path.exists(self.usage))

    def test_a_folder_that_became_a_link_at_the_last_moment_is_not_emptied(self):
        self.numbers()
        outside = os.path.join(self.base, "outside")
        victim = self.write(os.path.join(outside, "2026-12-29.jsonl"), "theirs\n")
        os.rename(self.usage, self.usage + "-before")
        link_folder(outside, self.usage)
        with mock.patch.object(usageswitch, "trouble", return_value=""):
            usageconsent.switch_off()
        self.assertEqual(self.read(victim), "theirs\n")

    def test_a_command_waits_only_shortly_to_delete(self):
        self.numbers()
        self.write(self.home_config, OPEN + NO)
        seen = []
        held = usageswitch.held
        with mock.patch.object(usageswitch, "held",
                               lambda seconds=None, make=False: seen.append(seconds)
                               or held(seconds, make)):
            usageconsent.clean_up()
        self.assertEqual(seen, [usageswitch.LOCK_SECONDS])
        self.assertOff()

    def test_a_command_waits_only_shortly_for_a_file_that_is_busy(self):
        """A yes and a no wait longer: they are what the person has asked for."""
        self.numbers()
        seen = []
        with mock.patch.object(usageconsent.filelock, "retry_busy",
                               lambda _do, *_args, waits=None: seen.append(waits)):
            usageconsent._forget(patient=False)
            self.assertEqual(set(seen), {usageconsent.filelock.SHORT_WAITS})
            seen.clear()
            usageconsent._forget()
            self.assertEqual(set(seen), {None})

    def test_a_file_in_place_of_the_folder_is_never_touched(self):
        self.write(self.usage, "a file")
        for answer in (usageconsent.switch_on, usageconsent.switch_off):
            self.assertIn("was not made by memfor", answer())
        self.assertEqual(self.read(self.usage), "a file")

    def test_a_folder_that_is_itself_a_link_is_not_used_and_not_emptied(self):
        outside = os.path.join(self.base, "outside")
        self.both_on()
        os.rename(self.usage, outside)
        before = {name: self.read(os.path.join(outside, name)) for name in os.listdir(outside)}
        link_folder(outside, self.usage)
        with usageswitch.held() as ours:
            self.assertFalse(ours)
        for answer in (usageconsent.switch_on, usageconsent.switch_off):
            self.assertIn("is a link", answer())
        usageconsent.clean_up()
        self.assertEqual({name: self.read(os.path.join(outside, name))
                          for name in os.listdir(outside)}, before)

    def test_an_empty_folder_is_used_by_a_yes_and_left_by_a_no(self):
        os.makedirs(self.usage)
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertEqual(os.listdir(self.usage), [])
        self.write(self.home_config, OPEN)
        self.assertEqual(usageconsent.switch_on(), "")
        self.assertTrue(usageswitch.counting())

    def copy_of_the_home(self, name):
        """Another home folder with a copy of everything; what its settings are called."""
        shutil.copytree(self.settings, os.path.join(self.base, name, ".agentware"))
        return mock.patch.object(config, "HOME_CONFIG", os.path.join(
            self.base, name, ".agentware", "config.env"))

    def test_a_copy_of_the_home_folder_is_no_yes_and_the_old_one_goes_on(self):
        """Another computer, or another person, and nobody there was asked."""
        self.numbers()
        first = usageswitch.saved_state()
        with self.copy_of_the_home("new"):
            self.assertEqual(usageswitch.own_choice(), usageswitch.YES, "the word came along")
            self.assertEqual(usageswitch.choice(), usageswitch.NOT_ASKED)
            self.assertFalse(usageswitch.counting())
            self.assertIsNone(usageswitch.state_to_send())
            self.assertTrue(usageconsent.to_ask())
            self.assertEqual(usageconsent.switch_on(), "")
            second = usageswitch.saved_state()
            self.assertTrue(usageswitch.counting())
            self.assertEqual(sorted(os.listdir(usageswitch.folder())), [".lock", "state.json"],
                             "the numbers of the other one are gone")
            for field in ("id", "key", "folder"):
                self.assertNotEqual(second[field], first[field], field)
            self.assertEqual(second["memories"], {})
        self.assertEqual(usageswitch.saved_state(), first)
        self.assertTrue(usageswitch.counting())

    def test_a_no_in_a_copy_deletes_what_came_along(self):
        self.numbers()
        with self.copy_of_the_home("new"):
            self.assertEqual(usageconsent.switch_off(), "")
            self.assertFalse(os.path.exists(usageswitch.folder()))
        self.assertTrue(usageswitch.counting(), "the other one goes on")

    def test_a_copy_without_the_lock_file_is_still_ours(self):
        self.numbers()
        with self.copy_of_the_home("new"):
            os.remove(os.path.join(usageswitch.folder(), ".lock"))
            self.assertEqual(usageswitch.trouble(), "")
            self.assertEqual(usageconsent.switch_on(), "")

    def test_a_folder_that_was_moved_or_renamed_keeps_its_yes(self):
        self.numbers()
        first, moved = usageswitch.saved_state(), os.path.join(self.base, "moved")
        os.rename(self.settings, moved)
        with mock.patch.object(config, "HOME_CONFIG", os.path.join(moved, "config.env")):
            self.assertEqual(usageswitch.saved_state(), first)
            self.assertTrue(usageswitch.counting())

    def test_a_folder_inside_a_memory_takes_no_yes_and_every_no(self):
        """Git would bring the numbers to everybody who has the memory."""
        team = os.path.join(self.base, "org", "teams", "red")
        for memory, settings, inside in (
                (self.base, "", True), (self.settings, "", True),
                (os.path.join(self.base, "kb"), "", False),
                (os.path.join(self.base, "kb"), "kb-2", False),
                (team, os.path.join("org", "teams", "red", "x"), True),
                (team, os.path.join("org", "teams", "blue"), True),
                (team, os.path.join("org", "x"), True), (team, "other", False)):
            settings = os.path.join(self.base, settings, ".agentware", "config.env")
            self.write(settings, OPEN)
            with self.subTest(memory=memory, settings=settings), \
                    mock.patch.object(config, "HOME_CONFIG", settings), \
                    mock.patch.dict(os.environ, {"AGENTWARE_KNOWLEDGE_DIR": memory}):
                self.assertIs(usageconsent.to_ask(), not inside)
                answer = usageconsent.switch_on()
                self.assertEqual("lies in a memory" in answer, inside, answer)
                self.assertIs(usageswitch.counting(), not inside)
                self.assertEqual(usageconsent.switch_off(), "")
                self.assertEqual(usageswitch.own_choice(), usageswitch.NO)
                self.assertFalse(os.path.exists(usageswitch.folder()))

    def test_without_a_full_path_nothing_is_written_anywhere(self):
        project = os.path.join(self.base, "project")
        os.makedirs(project)
        before = os.getcwd()
        os.chdir(project)
        try:
            with mock.patch.object(config, "HOME_CONFIG",
                                   os.path.join("~", ".agentware", "config.env")):
                self.write(os.path.join("~", ".agentware", "config.env"), OPEN + YES)
                self.write(os.path.join("~", ".agentware", "usage", "state.json"), json.dumps(
                    {"since": "2026-12-01T00:00:00Z", "key": "ab" * 32, "memories": {},
                     "id": str(uuid.uuid4()), "folder": usageswitch.place()}))
                text = self.read(config.HOME_CONFIG)
                self.assertFalse(usageswitch.own_file())
                self.assertFalse(usageswitch.counting())
                self.assertFalse(usageconsent.to_ask())
                with mock.patch.object(usageswitch, "MAIN_SWITCH", True):
                    self.assertFalse(usageswitch.counting() or usageswitch.sending())
                    self.assertFalse(usageconsent.to_ask())
                for answer in (usageconsent.switch_on, usageconsent.switch_off):
                    self.assertIn("no full path", answer())
                self.assertEqual(self.read(config.HOME_CONFIG), text)
        finally:
            os.chdir(before)


if __name__ == "__main__":
    unittest.main()
