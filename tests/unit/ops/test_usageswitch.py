"""Owning unit file for `agentware_lib.ops.metrics.usageswitch` (R-MOD-06).

The two switches and the folder of the counted numbers. What must never happen:
something is counted as shipped, without a yes, or because of a file in a project;
and deleting the numbers touches a file that memfor did not make.
"""

import errno
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests.unit.ops._usage_support import (
    SCRIPTS, UsageHomeTestCase, config, link_folder, usageswitch)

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
        self.write(self.home_config, CHOICE + "=yes\n")
        with mock.patch.object(usageswitch, "MAIN_SWITCH", True):
            self.assertTrue(usageswitch.counting())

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
            self.write(self.home_config, "# a note\n%s = %s\n" % (CHOICE, word))
            self.assertEqual(usageswitch.choice(), meaning, word)
        os.remove(self.home_config)
        self.assertEqual(usageswitch.choice(), "not-asked")

    def test_the_environment_goes_before_the_file(self):
        self.write(self.home_config, CHOICE + "=yes\n")
        with mock.patch.dict(os.environ, {CHOICE: "no"}):
            self.assertEqual(usageswitch.choice(), "no")
        with mock.patch.dict(os.environ, {CHOICE: "noo"}):
            self.assertEqual(usageswitch.choice(), "not-asked",
                             "a slip of the pen must not fall back to a yes")
        with mock.patch.dict(os.environ, {CHOICE: " "}):
            self.assertEqual(usageswitch.choice(), "yes")
        with mock.patch.dict(os.environ, {CHOICE: "yes"}):
            self.write(self.home_config, "")
            self.assertEqual(usageswitch.choice(), "yes", "nobody was asked yet")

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

    def test_who_is_still_to_be_asked(self):
        for text, given, asked in (
                (GATE + "=1\n", {}, True), ("", {GATE: "1"}, True),
                ("%s=1\n%s=perhaps\n" % (GATE, CHOICE), {}, True),
                ("", {}, False), ("%s=1\n%s=0\n" % (GATE, EMIT), {}, False),
                (GATE + "=1\n", {EMIT: "0"}, False),
                ("%s=1\n%s=yes\n" % (GATE, CHOICE), {}, False),
                ("%s=1\n%s=no\n" % (GATE, CHOICE), {}, False),
                (GATE + "=1\n", {CHOICE: "no"}, False),
                # The answer stands in the file: a slip in a variable asks nobody again.
                ("%s=1\n%s=yes\n" % (GATE, CHOICE), {CHOICE: "perhaps"}, False)):
            self.write(self.home_config, text)
            with mock.patch.dict(os.environ, given):
                self.assertIs(usageswitch.to_ask(), asked, (text, given))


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

    def test_another_folder_for_the_settings_sends_nothing(self):
        other = self.write(os.path.join(self.base, "project", "config.env"),
                           "%s=1\n%s=yes\n%s=http://127.0.0.1:9/\n"
                           % (GATE, CHOICE, usageswitch.SERVER_KEY))
        self.write(self.home_config, CHOICE + "=no\n")
        with mock.patch.object(config, "HOME_CONFIG", other):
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

    def test_switching_on_makes_a_state(self):
        self.write(self.home_config, GATE + "=1\n")
        before = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        usageswitch.switch_on()
        saved = json.loads(self.read(os.path.join(self.usage, "state.json")))
        self.assertEqual(sorted(saved), ["id", "key", "memories", "since"])
        self.assertRegex(saved["id"], r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
        self.assertLessEqual(before, saved["since"])
        self.assertLessEqual(saved["since"],
                             time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        self.assertEqual(saved["memories"], {}, "the first line of a memory adds it")
        self.assertRegex(saved["key"], r"^[0-9a-f]{64}$")
        self.assertIn(CHOICE + "=yes", self.read(self.home_config))
        self.assertEqual(usageswitch.saved_state(), saved)

    def test_the_folder_and_its_files_are_for_this_person_only(self):
        asked = {}
        really_open, really_makedirs = os.open, os.makedirs

        def watch_open(path, flags, mode=0o777, **kwargs):
            asked[os.path.basename(path)] = mode
            return really_open(path, flags, mode, **kwargs)

        def watch_makedirs(path, mode=0o777, exist_ok=False):
            asked[os.path.basename(path)] = mode
            return really_makedirs(path, mode, exist_ok)

        self.both_on()
        with mock.patch.object(os, "open", watch_open), \
                mock.patch.object(os, "makedirs", watch_makedirs):
            self.state()
        self.assertEqual(asked.pop("usage"), 0o700)
        self.assertEqual(set(asked.values()), {0o600}, asked)
        if os.name != "nt":  # Windows keeps rights in the home folder's own list
            for name, mode in (("", 0o700), ("state.json", 0o600), (".lock", 0o600)):
                found = os.stat(os.path.join(self.usage, name)).st_mode & 0o777
                self.assertEqual(found, mode, name)

    def test_on_twice_changes_nothing_and_on_again_begins_anew(self):
        self.write(self.home_config, GATE + "=1\n")
        usageswitch.switch_on()
        first = usageswitch.saved_state()
        usageswitch.switch_on()
        self.assertEqual(usageswitch.saved_state(), first)
        self.assertTrue(usageswitch.switch_off())
        self.assertFalse(os.path.exists(self.usage))
        self.assertIn(CHOICE + "=no", self.read(self.home_config))
        usageswitch.switch_on()
        second = usageswitch.saved_state()
        self.assertNotEqual(second["key"], first["key"])

    def test_a_no_written_by_hand_and_then_on_begins_anew(self):
        self.both_on()
        first = self.state()
        old = self.write(os.path.join(self.usage, "2026-12-01.jsonl"), "{}\n")
        self.write(self.home_config, "%s=1\n%s=no\n" % (GATE, CHOICE))
        usageswitch.switch_on()
        self.assertNotEqual(usageswitch.saved_state()["key"], first["key"])
        self.assertFalse(os.path.exists(old))

    def test_on_while_the_main_switch_is_off_only_saves_the_choice(self):
        usageswitch.switch_on()
        self.assertEqual(usageswitch.choice(), "yes")
        self.assertFalse(os.path.exists(self.usage))
        with mock.patch.dict(os.environ, {GATE: "1"}):
            self.assertIsNotNone(self.state())

    def test_a_missing_or_damaged_state_begins_anew_and_drops_the_old_lines(self):
        kept = {"path": "/home/x/kb", "id": "0f0e1c52-0f43-4f0c-9d55-1f6c1d5a7a11"}
        good = {"since": "2026-12-29T03:20:11Z", "key": "ab" * 32,
                "memories": {"1" * 16: kept}}
        path = os.path.join(self.usage, "state.json")
        self.both_on()
        self.write(path, json.dumps(good))
        self.assertEqual(self.state(), good, "a good one stays")
        more = dict(good, another="field")
        self.write(path, json.dumps(more))
        self.assertEqual(self.state(), more, "one with a field of a later version too")
        damaged = [None, "", "{", "[]", "\x00\x00"] + [
            json.dumps(dict(good, **{field: value}))
            for field in good for value in ("", None, 7, "x")] + [
            json.dumps(dict(good, memories={"1" * 16: memory}))
            for memory in (None, "x", [], {}, {"id": kept["id"]}, {"path": "/x"},
                           dict(kept, id="x"), dict(kept, id=7), dict(kept, path=7))] + [
            json.dumps(dict(good, memories=[kept])), json.dumps(dict(good, id="x")),
            json.dumps({"since": good["since"], "key": good["key"], "id": kept["id"]})]
        for text in damaged:
            old = self.write(os.path.join(self.usage, "2026-12-29.jsonl"), "{}\n")
            if text is None:
                os.remove(path)
            else:
                self.write(path, text)
            fresh = self.state()
            self.assertNotEqual(fresh["key"], good["key"], text)
            self.assertEqual(usageswitch.saved_state(), fresh)
            self.assertFalse(os.path.exists(old), text)

    def test_a_state_of_an_earlier_version_gets_the_id_that_it_lacks(self):
        self.both_on()
        first = self.state()
        self.assertEqual(usageswitch.state_to_send(), first, "a whole one stays")
        old = {name: first[name] for name in ("since", "key", "memories")}
        self.write(os.path.join(self.usage, "state.json"), json.dumps(old))
        self.assertEqual(self.state(), old, "an event leaves it as it is")
        found = usageswitch.state_to_send()
        self.assertEqual(dict(found, id=None), dict(old, id=None))
        self.assertNotEqual(found["id"], first["id"])
        self.assertEqual(usageswitch.saved_state(), found)
        usageswitch.switch_off()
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

    def test_two_processes_at_the_first_event_make_one_state(self):
        self.both_on()
        program = (
            "import os, sys, time\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.ops.metrics.usageswitch as u\n"
            "u.LOCK_SECONDS = 30\n"
            "open(sys.argv[2] + '.' + sys.argv[3], 'w').close()\n"
            "while not os.path.exists(sys.argv[2]): time.sleep(0.001)\n"
            "with u.held() as ours:\n"
            "    print(ours and u.current_state()['key'])\n")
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

    def test_a_memory_is_added_once_with_an_id_of_its_own(self):
        self.both_on()
        one, two = "1" * 16, "2" * 16
        self.state()
        with usageswitch.held(), mock.patch.object(
                usageswitch, "_write_state", wraps=usageswitch._write_state) as written:
            for name, path in ((one, "/x/one"), (one, "/x/one"), (two, "/x/\u00e4"),
                               (one, "/x/one")):
                usageswitch.add_memory(usageswitch.current_state(), name, path)
        self.assertEqual(written.call_count, 2)
        saved = usageswitch.saved_state()["memories"]
        self.assertEqual({name: saved[name]["path"] for name in saved},
                         {one: "/x/one", two: "/x/\u00e4"})
        for memory in saved.values():
            self.assertRegex(memory["id"], r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
        self.assertNotEqual(saved[one]["id"], saved[two]["id"])
        self.assertTrue(usageswitch.switch_off())
        usageswitch.switch_on()
        self.assertEqual(usageswitch.saved_state()["memories"], {}, "a no forgets them")


class FolderTest(UsageHomeTestCase):

    def test_off_deletes_only_what_memfor_made(self):
        self.both_on()
        self.state()
        for name in ("2026-12-28.jsonl", "2026-12-29.jsonl", "state.json.77.new", "sent.json",
                     "sent.json.77.new"):
            self.write(os.path.join(self.usage, name), "{}\n")
        kept = [self.write(os.path.join(self.usage, *name), "mine\n") for name in (
            ("notes.txt",), ("2026-12-29.jsonl.bak",), ("old", "2026-12-29.jsonl"),
            ("2026-12-30.jsonl", "a folder with such a name"))]
        beside = self.write(os.path.join(self.settings, "install.json"), "{}\n")
        self.assertTrue(usageswitch.switch_off())
        self.assertEqual(sorted(os.listdir(self.usage)),
                         ["2026-12-29.jsonl.bak", "2026-12-30.jsonl", "notes.txt",
                          "old"])
        for path in kept:
            self.assertEqual(self.read(path), "mine\n")
        self.assertTrue(os.path.exists(beside))

    def test_off_never_follows_a_link_out_of_the_folder(self):
        outside = os.path.join(self.base, "outside")
        victim = self.write(os.path.join(outside, "2026-12-29.jsonl"), "theirs\n")
        self.both_on()
        self.state()
        link_folder(outside, os.path.join(self.usage, "2026-12-29.jsonl"))
        self.assertTrue(usageswitch.switch_off())
        self.assertEqual(self.read(victim), "theirs\n")

    def test_a_folder_that_is_itself_a_link_is_not_used_and_not_emptied(self):
        outside = os.path.join(self.base, "outside")
        victim = self.write(os.path.join(outside, "state.json"), "theirs\n")
        self.both_on()
        link_folder(outside, self.usage)
        with usageswitch.held() as ours:
            self.assertFalse(ours)
        usageswitch.switch_off()
        self.assertEqual(os.listdir(outside), ["state.json"])
        self.assertEqual(self.read(victim), "theirs\n")

    def test_off_without_a_folder_is_fine(self):
        self.assertTrue(usageswitch.switch_off())
        self.assertEqual(usageswitch.choice(), "no")
        self.assertFalse(os.path.exists(self.usage))

    def test_off_says_so_if_numbers_are_left(self):
        self.both_on()
        self.state()
        with mock.patch.object(usageswitch.filelock, "BUSY_WAITS", ()), \
                mock.patch.object(os, "remove", side_effect=PermissionError):
            self.assertFalse(usageswitch.switch_off())
        self.assertEqual(usageswitch.choice(), "no", "nothing more is counted")
        self.assertTrue(usageswitch.switch_off())

    def test_who_waited_while_it_was_switched_off_writes_nothing(self):
        self.both_on()
        with usageswitch.held():
            self.write(self.home_config, "%s=1\n%s=no\n" % (GATE, CHOICE))
            self.assertIsNone(usageswitch.current_state())
        self.assertFalse(os.path.exists(os.path.join(self.usage, "state.json")))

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
        self.both_on()
        self.write(self.usage, "a file where the folder should be")
        with usageswitch.held(0.05) as ours:
            self.assertFalse(ours)


if __name__ == "__main__":
    unittest.main()
