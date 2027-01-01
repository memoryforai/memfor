"""Owning unit file for `agentware_lib.ops.metrics.usageswitch` (R-MOD-06).

The two switches and the folder of the counted numbers. What must never happen:
something is counted as shipped, without a yes, or because of a file in a project;
and deleting the numbers touches a file that memfor did not make.
"""

import errno
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests.unit.ops._usage_support import (
    SCRIPTS, UsageHomeTestCase, config, usageconsent, usageswitch)

import agentware_lib.core.wholefile as wholefile  # noqa: E402

GATE, CHOICE, EMIT = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                      usageswitch.EMIT_KEY)


class SwitchTest(UsageHomeTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usageswitch.__doc__)

    def test_it_is_shipped_off(self):
        self.assertIs(usageswitch.MAIN_SWITCH, False)
        self.assertFalse(usageswitch.gate_open())
        self.assertFalse(usageswitch.counting())
        self.write(self.home_config, CHOICE + "=yes\n")
        self.assertFalse(usageswitch.counting())
        self.assertIsNone(self.state_without_lock())
        self.assertFalse(os.path.exists(self.usage))

    def state_without_lock(self):
        return usageswitch.current_state()

    def test_both_switches_together_count(self):
        self.both_on()
        self.assertTrue(usageswitch.counting())

    def test_the_constant_opens_it_for_everybody(self):
        self.both_on()
        self.write(self.home_config, CHOICE + "=yes\n")
        self.assertFalse(usageswitch.counting())
        with mock.patch.object(usageswitch, "MAIN_SWITCH", True):
            self.assertTrue(usageswitch.counting())

    def test_a_yes_without_its_proof_counts_nothing(self):
        self.both_on()
        path = os.path.join(self.usage, "state.json")
        for text in (None, "", "{", '{"since": "2026-12-01T00:00:00Z"}'):
            self.write(path, text or "")
            if text is None:
                os.remove(path)
            self.assertEqual(usageswitch.choice(), "not-asked", text)
            self.assertFalse(usageswitch.counting() or usageswitch.sending(), text)
            self.assertTrue(usageconsent.to_ask(), text)
            self.assertIsNone(self.state_without_lock())
            self.assertEqual(os.path.exists(path), text is not None, "no event makes it")

    def test_each_switch_alone_keeps_it_off(self):
        for name, value in ((GATE, "0"), (GATE, "yes"), (CHOICE, "no"),
                            (CHOICE, "off"), (EMIT, "0")):
            self.both_on()
            with mock.patch.dict(os.environ, {name: value}):
                self.assertFalse(usageswitch.counting(), (name, value))
        self.write(self.home_config, GATE + "=1\n")
        self.assertFalse(usageswitch.counting(), "not asked yet")
        self.write(self.home_config, "%s=1\n%s=yes\n%s=0\n" % (GATE, CHOICE, EMIT))
        self.assertFalse(usageswitch.counting(), "metrics off in config.env")

    def test_a_file_in_the_checkout_switches_nothing_on(self):
        self.write(self.checkout_config, "%s=1\n%s=yes\n" % (GATE, CHOICE))
        self.assertEqual(config._read_config_key(CHOICE), "yes",
                         "the usual reader does look there, so this test means something")
        self.assertFalse(usageswitch.gate_open())
        self.assertEqual(usageswitch.choice(), usageswitch.NOT_ASKED)
        self.write(self.home_config, GATE + "=1\n")
        self.assertFalse(usageswitch.counting())
        self.write(self.home_config, CHOICE + "=yes\n")
        self.assertFalse(usageswitch.counting())

    def test_the_words_of_the_choice(self):
        for word, meaning in (("yes", "yes"), ("on", "yes"), ("1", "yes"),
                              ('"yes"', "yes"), ("no", "no"), ("OFF", "no"),
                              ("0", "no"), ("", "not-asked"), ("yess", "not-asked")):
            self.both_on()
            self.write(self.home_config, "# a note\n%s = %s\n" % (CHOICE, word))
            self.assertEqual(usageswitch.choice(), meaning, word)
        os.remove(self.home_config)
        self.assertEqual(usageswitch.choice(), "not-asked")

    def test_a_variable_can_only_say_no(self):
        self.both_on()
        with mock.patch.dict(os.environ, {CHOICE: "no"}):
            self.assertEqual(usageswitch.choice(), "no")
        with mock.patch.dict(os.environ, {CHOICE: "noo"}):
            self.assertEqual(usageswitch.choice(), "not-asked",
                             "a slip of the pen must not fall back to a yes")
        with mock.patch.dict(os.environ, {CHOICE: " "}):
            self.assertEqual(usageswitch.choice(), "yes")
        for word in ("yes", "on", "1"):
            with mock.patch.dict(os.environ, {CHOICE: word}):
                self.assertEqual(usageswitch.choice(), "yes")
                for text in ("", CHOICE + "=perhaps\n", CHOICE + "=\n"):
                    self.write(self.home_config, GATE + "=1\n" + text)
                    self.assertEqual(usageswitch.choice(), "not-asked", "nobody was asked yet")
                    self.assertFalse(usageswitch.counting())
                    self.assertTrue(usageconsent.to_ask(), "and it does not stop the question")
                self.both_on()

    def test_a_no_in_the_file_holds_whatever_the_environment_says(self):
        self.write(self.home_config, "%s=1\n%s=no\n" % (GATE, CHOICE))
        for word in ("yes", "on", "1", "noo", " "):
            with mock.patch.dict(os.environ, {CHOICE: word}):
                self.assertEqual(usageswitch.choice(), "no", word)
                self.assertFalse(usageswitch.counting(), word)

    def test_a_file_that_cannot_be_read_is_no_yes(self):
        os.makedirs(self.home_config)
        self.assertEqual(usageswitch.choice(), "not-asked")
        os.rmdir(self.home_config)
        with open(self.home_config, "wb") as f:  # Notepad: a mark, and a wrong byte
            f.write(b"\xef\xbb\xbf" + CHOICE.encode() + b"=no\r\nNAME=\xff\r\n")
        self.assertEqual(usageswitch.choice(), "no")

    def test_every_line_about_it_is_read(self):
        """A no wins wherever it stands, and a yes needs that no line says anything else."""
        self.both_on()
        for words, meaning in ((("yes", "no"), "no"), (("no", "yes"), "no"),
                               (("yes", "no", "yes"), "no"), (("yes", "on"), "yes"),
                               (("yes", "yess"), "not-asked"), (("", "yes"), "not-asked")):
            self.write(self.home_config, GATE + "=1\n" + "".join(
                "%s=%s\n" % (CHOICE, word) for word in words))
            self.assertEqual(usageswitch.choice(), meaning, words)
        self.both_on()
        for more in (EMIT + "=1\n%s=0\n" % EMIT, GATE + "=0\n"):
            self.write(self.home_config, "%s=1\n%s=yes\n%s" % (GATE, CHOICE, more))
            self.assertFalse(usageswitch.counting(), more)
            with mock.patch.dict(os.environ, {EMIT: "1"}):
                self.assertFalse(usageswitch.counting(), more)

    def test_a_no_in_the_words_of_another_program_is_a_no(self):
        """And a line about it that nobody understands is at least no yes."""
        self.both_on()
        yes = "%s=1\n%s=yes\n" % (GATE, CHOICE)
        for form in ("set %s=no", "$env:%s = \"no\";", "%s: no", "setx %s off", "  export %s='0'",
                     "%s=off # stop it", "%s=no;", "A=1; %s=no", "set A=1&& set %s=no",
                     "export A=1 %s=no",
                     "[Environment]::SetEnvironmentVariable(\"%s\", \"no\")"):
            for name in (CHOICE, CHOICE.lower()):
                self.write(self.home_config, yes + form % name + "\n")
                self.assertEqual(usageswitch.own_choice(), "no", form)
            self.write(self.home_config, yes + form % EMIT + "\n")
            self.assertFalse(usageswitch.counting(), form)
        for line in ("unset " + CHOICE, "set %s=noo" % CHOICE, CHOICE + "=yes no",
                     CHOICE.lower() + "=yes", CHOICE + ": yes", "set %s=" % CHOICE, "A=1; %s: yes" % CHOICE):
            self.write(self.home_config, yes + line + "\n")
            self.assertEqual(usageswitch.own_choice(), "not-asked", line)
            self.assertFalse(usageswitch.counting(), line)
        for line in ("; %s=no" % CHOICE, "\ufeff // %s=no" % CHOICE, "NOTE=about " + CHOICE,
                     "NAME=x#" + CHOICE, "NOTE=%s: yes" % CHOICE,
                     "# %s=no" % CHOICE, "\ufeff# set %s=no" % CHOICE, "X_%s=no" % CHOICE,
                     CHOICE + "_X=no", "OTHER=1  # not %s" % CHOICE, "#%s: no" % CHOICE):
            self.write(self.home_config, yes + line + "\n")
            self.assertTrue(usageswitch.counting(), line)

    def test_a_file_that_is_busy_now_is_no_yes_and_no_no(self):
        self.both_on()
        with mock.patch.object(usageswitch, "open", create=True,
                               side_effect=PermissionError(errno.EACCES, "busy")):
            self.assertEqual(usageswitch.own_choice(), "not-asked")
            self.assertFalse(usageswitch.counting())
        self.assertTrue(usageswitch.counting())

    def test_who_is_still_to_be_asked(self):
        for text, given, asked in (
                (GATE + "=1\n", {}, True), ("", {GATE: "1"}, True),
                ("%s=1\n%s=perhaps\n" % (GATE, CHOICE), {}, True),
                ("", {}, False), ("%s=1\n%s=0\n" % (GATE, EMIT), {}, False),
                (GATE + "=1\n", {EMIT: "0"}, False),
                ("%s=1\n%s=yes\n" % (GATE, CHOICE), {}, True),
                ("%s=1\n%s=no\n" % (GATE, CHOICE), {}, False),
                (GATE + "=1\n", {CHOICE: "no"}, False),
                (GATE + "=1\n", {CHOICE: "yes"}, True)):
            self.write(self.home_config, text)
            with mock.patch.dict(os.environ, given):
                self.assertIs(usageconsent.to_ask(), asked, (text, given))
        self.both_on()
        for given in ({}, {CHOICE: "no"}, {CHOICE: "perhaps"}, {EMIT: "0"}):
            with mock.patch.dict(os.environ, given):  # the answer stands in the file
                self.assertIs(usageconsent.to_ask(), False, given)


class SendingTest(UsageHomeTestCase):
    """What the sending asks for. The settings are the real file of a home folder of its own."""

    def setUp(self):
        super().setUp()
        self.both_on()

    def test_the_yes_in_the_own_file_is_enough_with_the_main_switch(self):
        self.assertTrue(usageswitch.sending())
        self.write(self.home_config, CHOICE + "=yes\n")
        self.assertFalse(usageswitch.sending())
        with mock.patch.object(usageswitch, "MAIN_SWITCH", True):
            self.assertTrue(usageswitch.sending())

    def test_no_variable_can_switch_it_on(self):
        for left, given in (("", {GATE: "1", CHOICE: "yes"}),
                            (GATE + "=1\n", {CHOICE: "yes"}),
                            (CHOICE + "=yes\n", {GATE: "1"}),
                            ("%s=1\n%s=no\n" % (GATE, CHOICE), {CHOICE: "yes"}),
                            ("%s=1\n%s=yes\n%s=0\n" % (GATE, CHOICE, EMIT), {EMIT: "1"})):
            self.write(self.home_config, left)
            with mock.patch.dict(os.environ, given):
                self.assertFalse(usageswitch.sending(), (left, given))

    def test_a_variable_can_switch_it_off(self):
        for name, value in ((GATE, "0"), (CHOICE, "no"), (CHOICE, "noo"), (EMIT, "0")):
            with mock.patch.dict(os.environ, {name: value}):
                self.assertFalse(usageswitch.sending(), (name, value))

    def test_what_the_server_said_cannot_be_read_now(self):
        self.assertTrue(usageswitch.sending())
        with mock.patch.object(usageswitch, "read_sent", side_effect=PermissionError):
            self.assertFalse(usageswitch.sending())

    def test_another_folder_for_the_settings_sends_nothing(self):
        other = self.write(os.path.join(self.base, "project", "config.env"),
                           "%s=1\n%s=yes\n%s=http://127.0.0.1:9/\n"
                           % (GATE, CHOICE, usageswitch.SERVER_KEY))
        self.write(self.home_config, CHOICE + "=no\n")
        self.assertTrue(usageswitch.own_file())
        with mock.patch.object(config, "HOME_CONFIG", other):
            self.assertEqual(usageconsent.switch_on(), "")
            self.assertFalse(usageswitch.own_file())
            self.assertTrue(usageswitch.counting(), "so this test means something")
            self.assertFalse(usageswitch.sending())
            self.assertEqual(usageswitch.trial_server(), "")
            with mock.patch.object(usageswitch, "MAIN_SWITCH", True):
                self.assertFalse(usageswitch.sending(), "also when it is on for everybody")

    def test_the_trial_address_comes_from_the_own_file_only(self):
        address = "http://192.168.1.5:8765/v1/reports"
        with mock.patch.dict(os.environ, {usageswitch.SERVER_KEY: address}):
            self.assertEqual(usageswitch.trial_server(), "")
        line = "%s=%s\n" % (usageswitch.SERVER_KEY, address)
        self.write(self.checkout_config, GATE + "=1\n" + line)
        self.assertEqual(usageswitch.trial_server(), "")
        self.write(self.home_config, GATE + "=1\n" + line)
        with mock.patch.dict(os.environ, {usageswitch.SERVER_KEY: "http://10.0.0.9:1/"}):
            self.assertEqual(usageswitch.trial_server(), address)

    def test_a_normal_installation_never_reads_the_trial_address(self):
        self.write(self.home_config, "%s=yes\n%s=http://127.0.0.1:9/\n"
                   % (CHOICE, usageswitch.SERVER_KEY))
        with mock.patch.dict(os.environ, {GATE: "1"}), \
                mock.patch.object(usageswitch, "MAIN_SWITCH", True):
            self.assertEqual(usageswitch.trial_server(), "")


class StateTest(UsageHomeTestCase):

    def test_the_folder_and_its_files_are_for_this_person_only(self):
        asked = {}
        really_open, really_makedirs = os.open, os.makedirs

        def watch_open(path, flags, mode=0o777, **kwargs):
            asked[os.path.basename(path)] = mode
            return really_open(path, flags, mode, **kwargs)

        def watch_makedirs(path, mode=0o777, exist_ok=False):
            if not os.path.isdir(path):
                asked[os.path.basename(path)] = mode
            return really_makedirs(path, mode, exist_ok)

        self.write(self.home_config, GATE + "=1\n")
        with mock.patch.object(os, "open", watch_open), \
                mock.patch.object(os, "makedirs", watch_makedirs):
            self.assertEqual(usageconsent._prove(), "")
        self.assertEqual(asked.pop("usage"), 0o700)
        self.assertEqual(set(asked.values()), {0o600}, asked)
        if os.name != "nt":  # Windows keeps rights in the home folder's own list
            for name, mode in (("", 0o700), ("state.json", 0o600), (".lock", 0o600)):
                found = os.stat(os.path.join(self.usage, name)).st_mode & 0o777
                self.assertEqual(found, mode, name)

    def test_a_missing_or_damaged_state_is_no_proof(self):
        kept = {"path": "/home/x/kb", "id": "0f0e1c52-0f43-4f0c-9d55-1f6c1d5a7a11"}
        path = os.path.join(self.usage, "state.json")
        self.both_on()
        good = {"since": "2026-12-29T03:20:11Z", "key": "ab" * 32, "id": kept["id"],
                "folder": usageswitch.place(), "memories": {"1" * 16: kept}}
        for more in ({}, {"another": "field"}, {"off": ["2026-12-30"]},
                     {"memories": {"1" * 16: dict(kept, off=["2026-12-30"])}}):
            found = dict(good, **more)  # a field of a later version too
            self.write(path, json.dumps(found))
            self.assertEqual(self.state(), found, "a good one stays")
        damaged = [None, "", "{", "[]", "\x00\x00", "[" * 100000] + [
            json.dumps(dict(good, **{field: value}))
            for field in good for value in ("", None, 7, "x")] + [
            json.dumps(dict(good, memories={"1" * 16: memory}))
            for memory in (None, "x", [], {}, {"id": kept["id"]}, {"path": "/x"},
                           dict(kept, id="x"), dict(kept, id=7), dict(kept, path=7),
                           dict(kept, off=7), dict(kept, off=[7]))] + [
            json.dumps(dict(good, memories=[kept])), json.dumps(dict(good, id="x")),
            json.dumps(dict(good, off="2026-12-30")),
            json.dumps(dict(good, folder=good["folder"] + 1)),
            json.dumps(dict(good, folder=float(good["folder"]))),
            json.dumps(dict(good, folder=str(good["folder"])))] + [
            json.dumps({name: good[name] for name in good if name != field})
            for field in good]
        for text in damaged:
            old = self.write(os.path.join(self.usage, "2026-12-29.jsonl"), '{"t": "x"}\n')
            if text is None:
                os.remove(path)
            else:
                self.write(path, text)
            self.assertIsNone(usageswitch.saved_state(), text)
            self.assertFalse(usageswitch.counting(), text)
            self.assertIsNone(self.state(), text)
            self.assertEqual(usageconsent.switch_on(), "", text)
            self.assertNotEqual(self.state()["key"], good["key"], text)
            self.assertFalse(os.path.exists(old), "its lines do not fit the new key")

    def test_the_sending_gets_the_state_as_it_is_and_none_after_a_no(self):
        self.both_on()
        first = self.state()
        self.assertEqual(usageswitch.state_to_send(), first)
        self.assertEqual(usageswitch.saved_state(), first)
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertIsNone(usageswitch.state_to_send())
        self.assertFalse(os.path.exists(self.usage))

    def test_a_state_that_is_only_busy_is_not_damaged(self):
        self.both_on()
        first = self.state()
        old = self.write(os.path.join(self.usage, "2026-12-29.jsonl"), "{}\n")
        with mock.patch.object(usageswitch, "open", create=True,
                               side_effect=PermissionError(errno.EACCES, "busy")), \
                mock.patch.object(usageswitch, "counting", return_value=True), \
                usageswitch.held():
            self.assertRaises(PermissionError, usageswitch.current_state)
            self.assertIsNone(usageswitch.saved_state())
        self.assertEqual(self.state(), first)
        self.assertTrue(os.path.exists(old))

    def test_two_yes_at_the_same_moment_make_one_proof(self):
        self.write(self.home_config, GATE + "=1\n")
        program = (
            "import os, sys, time\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.ops.metrics.usageconsent as c\n"
            "import agentware_lib.ops.metrics.usageswitch as u\n"
            "open(sys.argv[2] + '.' + sys.argv[3], 'w').close()\n"
            "while not os.path.exists(sys.argv[2]): time.sleep(0.001)\n"
            "print(c._prove() + (u.saved_state() or {}).get('key', ''))\n")
        start = os.path.join(self.base, "start")
        environment = dict(os.environ, AGENTWARE_CONFIG_HOME=self.settings)
        running = [subprocess.Popen(
            [sys.executable, "-c", program, SCRIPTS, start, str(n)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=environment, cwd=self.base) for n in range(4)]
        until = time.monotonic() + 60
        while not all(os.path.exists("%s.%d" % (start, n)) for n in range(4)):
            self.assertLess(time.monotonic(), until, "the processes did not start")
            time.sleep(0.01)
        self.write(start, "")
        answers = [process.communicate(timeout=60) for process in running]
        self.assertEqual([err for _out, err in answers], [""] * 4)
        self.assertEqual({out.strip() for out, _err in answers},
                         {usageswitch.saved_state()["key"]})

    def test_a_day_with_a_no_is_noted_for_its_memory_once(self):
        self.both_on()
        one, two = "1" * 16, "2" * 16
        with usageswitch.held():
            for name in (one, two):
                usageswitch.add_memory(usageswitch.current_state(), name, "/x/" + name,
                                       "2026-12-27")
        with mock.patch.object(usageswitch, "_write_state",
                               wraps=usageswitch._write_state) as written:
            for name, days in ((one, {"2026-12-30"}), (one, {"2026-12-30"}),
                               (one, {"2026-12-29", "2026-12-30"}), (None, {"2026-12-28"}),
                               ("3" * 16, {"2026-12-28"}), (one, set())):
                usageswitch.add_pause(name, days)
        self.assertEqual(written.call_count, 3, "only what is new, and no unknown memory")
        saved = usageswitch.saved_state()
        self.assertEqual(saved["memories"][one]["off"], ["2026-12-29", "2026-12-30"])
        self.assertNotIn("off", saved["memories"][two])
        self.assertEqual(saved["off"], ["2026-12-28"])
        self.assertEqual(sorted(saved["memories"]), [one, two])
        usageswitch.add_pause(one, {"2025-01-%02d" % day for day in range(1, 32)}
                              | {"2025-03-%02d" % day for day in range(1, 32)})
        kept = usageswitch.saved_state()["memories"][one]["off"]
        self.assertEqual((len(kept), kept[-1]), (60, "2026-12-30"), "the latest ones stay")

    def test_a_folder_that_was_deleted_by_hand_does_not_come_back(self):
        """A state in it would be the proof of a yes."""
        self.both_on()
        state = self.state()
        shutil.rmtree(self.usage)
        for write, saved in ((usageswitch._write_state, state),
                             (usageswitch.write_sent, {"days": {}})):
            with self.assertRaises(FileNotFoundError):
                write(saved)
        self.assertFalse(os.path.exists(self.usage))

    def test_a_write_that_fails_leaves_the_file_as_it_was(self):
        self.both_on()
        state = self.state()
        before = sorted(os.listdir(self.usage))
        with mock.patch.object(wholefile, "_flush", side_effect=OSError(28, "full")), \
                self.assertRaises(OSError):
            usageswitch._write_state(dict(state, since="2020-01-01T00:00:00Z"))
        self.assertEqual(usageswitch.saved_state(), state)
        self.assertEqual(sorted(os.listdir(self.usage)), before)

    def test_only_the_patient_wait_for_a_file_that_is_busy(self):
        self.both_on()
        state, seen = self.state(), []
        with mock.patch.object(wholefile, "write_whole",
                               lambda *_args, waits, **_more: seen.append(waits)):
            for write, saved in ((usageswitch._write_state, state),
                                 (usageswitch.write_sent, {"days": {}})):
                write(saved)
                write(saved, patient=True)
        self.assertEqual(seen, [usageswitch.filelock.SHORT_WAITS, None] * 2)

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to replace an open file")
    def test_a_command_goes_on_while_another_program_has_a_file_open(self):
        self.both_on()
        state = self.state()
        usageswitch.write_sent({"days": {}})
        for name, write in (
                ("state.json", lambda: usageswitch.add_memory(
                    state, "1" * 16, "/x/one", "2026-12-30")),
                ("sent.json", lambda: usageswitch.write_sent({"days": {}}))):
            with open(os.path.join(self.usage, name), encoding="utf-8"):
                begin = time.monotonic()
                with usageswitch.held(), self.assertRaises(PermissionError):
                    write()
                self.assertLess(time.monotonic() - begin, 0.3, name)
        self.assertEqual(sorted(os.listdir(self.usage)), [".lock", "sent.json", "state.json"])

    def test_without_a_state_a_day_with_a_no_leaves_no_trace(self):
        usageswitch.add_pause(None, {"2026-12-28"})
        self.assertFalse(os.path.exists(self.usage))

    def test_a_memory_is_added_once_with_an_id_of_its_own(self):
        self.both_on()
        one, two = "1" * 16, "2" * 16
        self.state()
        with usageswitch.held(), mock.patch.object(
                usageswitch, "_write_state", wraps=usageswitch._write_state) as written:
            for name, path, day in (
                    (one, "/x/one", "2027-02-08"), (one, "/x/one", "2026-12-30"),
                    (two, "/x/\u00e4", "2026-12-30"), (one, "/x/one", "2026-12-31")):
                usageswitch.add_memory(usageswitch.current_state(), name, path, day)
        self.assertEqual(written.call_count, 3, "once more after a clock that was ahead")
        saved = usageswitch.saved_state()["memories"]
        self.assertEqual({name: (saved[name]["path"], saved[name]["first"]) for name in saved},
                         {one: ("/x/one", "2026-12-30"), two: ("/x/\u00e4", "2026-12-30")})
        for memory in saved.values():
            self.assertRegex(memory["id"], r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
        self.assertNotEqual(saved[one]["id"], saved[two]["id"])
        self.assertEqual(usageconsent.switch_off(), "")
        usageconsent.switch_on()
        self.assertEqual(usageswitch.saved_state()["memories"], {}, "a no forgets them")


class FolderTest(UsageHomeTestCase):

    def test_who_waited_while_it_was_switched_off_writes_nothing(self):
        self.both_on()
        with usageswitch.held() as ours:
            self.assertTrue(ours)
            self.assertIsNotNone(usageswitch.current_state())
            self.write(self.home_config, "%s=1\n%s=no\n" % (GATE, CHOICE))
            self.assertIsNone(usageswitch.current_state())

    def test_only_a_yes_makes_the_folder(self):
        self.write(self.home_config, "%s=1\n%s=yes\n" % (GATE, CHOICE))
        with usageswitch.held() as ours:
            self.assertFalse(ours)
        self.assertFalse(os.path.exists(self.usage), "who comes after a no brings nothing back")
        os.makedirs(self.usage)
        with usageswitch.held() as ours:
            self.assertFalse(ours)
        self.assertEqual(os.listdir(self.usage), [])

    def test_a_lock_file_that_somebody_deleted_comes_back(self):
        self.both_on()
        os.remove(os.path.join(self.usage, ".lock"))
        with usageswitch.held() as ours:
            self.assertTrue(ours)
        self.assertEqual(sorted(os.listdir(self.usage)), [".lock", "state.json"])

    def test_a_held_lock_is_waited_for_only_so_long(self):
        self.both_on()
        with usageswitch.held() as first:
            self.assertTrue(first)
            begin = time.monotonic()
            with usageswitch.held(0.1) as second:
                self.assertFalse(second)
            self.assertGreaterEqual(time.monotonic() - begin, 0.1)
        with usageswitch.held(0) as third:
            self.assertTrue(third, "free again")
        self.assertEqual(usageswitch.LOCK_SECONDS, 0.2)

    def test_the_lock_is_given_back_after_an_error(self):
        self.both_on()
        with self.assertRaises(KeyError):
            with usageswitch.held():
                raise KeyError("x")
        with usageswitch.held(0) as ours:
            self.assertTrue(ours)

    def test_a_folder_that_cannot_be_made_gives_no_lock_and_no_error(self):
        self.write(self.usage, "a file where the folder should be")
        for make in (False, True):
            with usageswitch.held(0.05, make) as ours:
                self.assertFalse(ours)


if __name__ == "__main__":
    unittest.main()
