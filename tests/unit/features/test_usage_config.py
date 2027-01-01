"""`config --set-usage-metrics on|off`: the person's choice about the usage numbers.

Beside test_checkup_config, whose form it follows. The switch itself is tested in
tests/unit/ops/test_usageswitch.py; here: what the command saves, deletes, says and
answers, and that nobody is told of it while the main switch is off.
"""

import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests._paths import REPO_ROOT
from tests.unit.ops._usage_support import (
    UsageHomeTestCase, config, usageconsent, usageswitch)

import agentware_lib.features.configcmd.cfgsettings as cfgsettings  # noqa: E402
import agentware_lib.features.installrecord as installrecord  # noqa: E402
import agentware_lib.features.usagenotice as usagenotice  # noqa: E402

GATE, CHOICE, EMIT = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                      usageswitch.EMIT_KEY)
OPTION = "--set-usage-metrics"
RECORD = '{"record": {"installId": "5f0c9c1e-7d1e-4a55-9a53-0d3c0b7f2a11"}}'


class UsageConfigTest(UsageHomeTestCase):

    def set(self, word, *more):
        return run_cli(["config", OPTION, word, *more],
                       os.path.join(self.base, "kb"))

    def saved(self):
        return [line for line in self.read(self.home_config).splitlines()
                if line.startswith(CHOICE)]

    def open_gate(self):
        self.write(self.home_config, GATE + "=1\n")

    # --- as shipped: the main switch is off ----------------------------------
    def test_on_is_saved_and_says_that_this_version_counts_nothing(self):
        code, out, err = self.set("on")
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("sends", out, "nothing is sent, so nothing speaks of it")
        self.assertEqual(self.saved(), [CHOICE + "=yes"])
        self.assertIn("Nothing is counted in this version", out)
        self.assertFalse(os.path.exists(self.usage))

    def test_as_shipped_a_yes_starts_no_program_and_leaves_the_record_alone(self):
        path = self.write(os.path.join(os.path.dirname(self.home_config), "install.json"), RECORD)
        with mock.patch.object(installrecord.subprocess, "run", side_effect=AssertionError):
            self.assertEqual(self.set("on")[0], 0)
        self.assertEqual(self.read(path), RECORD)

    def test_off_after_on_is_saved_once(self):
        self.set("on")
        code, out, err = self.set("off")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.saved(), [CHOICE + "=no"])
        self.assertIn("Nothing is counted", out)
        self.assertFalse(os.path.exists(self.usage))

    def test_other_settings_stay(self):
        self.write(self.home_config, "# mine\nAGENTWARE_CHECKUP=1\n")
        self.set("on")
        self.assertEqual(self.read(self.home_config),
                         "# mine\nAGENTWARE_CHECKUP=1\n%s=yes\n" % CHOICE)

    def test_only_the_file_of_the_person_is_written(self):
        self.write(self.checkout_config, "AGENTWARE_CHECKUP=1\n")
        self.set("on")
        self.assertEqual(self.read(self.checkout_config), "AGENTWARE_CHECKUP=1\n")

    # --- both switches on ----------------------------------------------------
    def test_on_begins_and_a_second_on_changes_nothing(self):
        self.open_gate()
        code, out, _err = self.set("on")
        self.assertEqual(code, 0)
        self.assertNotIn("Nothing is counted", out)
        self.assertIn(self.usage, out)
        first = usageswitch.saved_state()
        self.assertIsNotNone(first)
        self.set("yes")
        self.assertEqual(usageswitch.saved_state(), first)

    def test_on_shows_what_is_sent_before_anything_goes(self):
        """Who types the option may never have seen the question."""
        self.open_gate()
        words = usagenotice.NOTICE + "\n\n"
        for more, screen in (((), 1), (("--format", "json"), 2)):
            order = []
            with mock.patch.object(usageconsent, "switch_on",
                                   side_effect=lambda: order.append("yes") or ""), \
                    mock.patch.object(cfgsettings, "print", create=True,
                                      side_effect=lambda text, **_how: order.append(text)):
                self.set("on", *more)
            self.assertEqual(order[:2], [usagenotice.NOTICE + "\n", "yes"], more)
            answer = self.set("on", *more)
            self.assertEqual(answer[0], 0)
            self.assertTrue(answer[screen].startswith(words), answer)
            self.assertNotIn(words, answer[3 - screen])
            self.assertNotIn("makers", "".join(self.set("off", *more)[1:]), "a no needs none")
        self.assertIn(", and sends the numbers of each day.", self.set("on")[1])

    def test_only_a_yes_that_holds_lets_the_record_of_the_installation_go(self):
        self.open_gate()
        with mock.patch.object(installrecord, "register_later") as later:
            plain = self.set("on")
            later.assert_called_once_with()
            self.set("off")
            with mock.patch.object(usageconsent, "switch_on", return_value="It went wrong."):
                self.assertEqual(self.set("on")[0], 1)
                self.assertEqual(self.set("on", "--format", "json")[0], 1)
            later.assert_called_once_with()
        self.set("off")
        self.write(os.path.join(os.path.dirname(self.home_config), "install.json"), RECORD)
        for state in ("registered", "failed", "off"):
            with mock.patch.object(installrecord, "_ask_sender", return_value=state) as asked:
                self.assertEqual(self.set("on"), plain, "the same words, whatever it did")
            asked.assert_called_once()
            self.set("off")
            self.write(os.path.join(os.path.dirname(self.home_config), "install.json"), RECORD)

    def test_off_deletes_the_numbers(self):
        self.open_gate()
        self.set("on")
        self.write(os.path.join(self.usage, "2026-12-29.jsonl"), "{}\n")
        code, out, _err = self.set("off")
        self.assertEqual(code, 0)
        self.assertIn("no numbers are left", out)
        self.assertFalse(os.path.exists(self.usage))
        self.assertFalse(usageswitch.counting())

    def test_off_says_so_if_numbers_are_left(self):
        self.open_gate()
        self.set("on")
        self.write(os.path.join(self.usage, "2026-12-29.jsonl"), "{}\n")
        with mock.patch.object(usageconsent, "_forget", return_value=False):
            code, out, err = self.set("off")
            as_json = self.set("off", "--format", "json")
        self.assertEqual(code, 1)
        self.assertEqual(self.saved(), [CHOICE + "=no"], "the no counts all the same")
        self.assertNotIn("no numbers are left", out + err)
        self.assertIn(self.usage, err)
        self.assertEqual(as_json[0], 1)
        answer = json.loads(as_json[1])
        self.assertFalse(answer["ok"])
        self.assertTrue(answer["numbers_left"])
        self.assertIn(self.usage, answer["problem"])

    def test_off_says_that_a_message_on_its_way_can_still_arrive(self):
        self.open_gate()
        self.assertNotIn("on its way", self.set("off")[1], "nothing can have been sent")
        self.set("on")
        self.assertIn("A message that was just on its way can still arrive", self.set("off")[1])

    def test_a_no_that_cannot_be_written_is_said_and_holds(self):
        self.open_gate()
        self.set("on")
        with open(self.home_config, "ab") as f:
            f.write(b"NAME=\xff\n")
        code, out, err = self.set("off")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("%s could not be written" % self.home_config, err)
        self.assertNotIn("goes on counting", err)
        self.assertFalse(usageswitch.counting())
        self.assertFalse(os.path.exists(self.usage))

    def test_if_nothing_works_it_says_that_it_goes_on(self):
        self.open_gate()
        self.set("on")
        with mock.patch.object(config, "_set_config_value", side_effect=OSError), \
                mock.patch.object(usageconsent, "_forget", return_value=False):
            code, out, err = self.set("off")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("memfor goes on counting", err)

    # --- another folder for the settings, and one that is not ours ---------------
    def test_with_another_folder_it_says_that_the_own_settings_are_unchanged(self):
        self.both_on()
        other = os.path.join(self.base, "project", "config.env")
        for word in ("off", "on"):
            with mock.patch.object(config, "HOME_CONFIG", other):
                code, out, err = self.set(word)
                as_json = json.loads(self.set(word, "--format", "json")[1])
            self.assertEqual((code, out), (1, ""), word)
            self.assertIn("This concerns only %s" % other, err)
            self.assertIn("AGENTWARE_CONFIG_HOME", err)
            self.assertFalse(as_json["ok"])
        self.assertTrue(usageswitch.counting())

    def test_a_folder_of_somebody_else_is_left_alone_and_named(self):
        """Also as shipped, with the main switch off."""
        theirs = self.write(os.path.join(self.usage, "2026-01-05.jsonl"), "theirs\n")
        for word in ("on", "off"):
            code, out, err = self.set(word)
            self.assertEqual((code, out), (1, ""), word)
            self.assertIn("%s was not made by memfor" % self.usage, err)
            self.assertEqual(self.read(theirs), "theirs\n")
        self.assertEqual(self.saved(), [CHOICE + "=no"], "the no counts all the same")

    # --- a wrong value -------------------------------------------------------
    def test_a_wrong_value_is_refused_and_changes_nothing(self):
        self.open_gate()
        self.set("on")
        before, state = self.read(self.home_config), usageswitch.saved_state()
        for word in ("maybe", "", "noo"):
            code, out, err = self.set(word)
            self.assertEqual((code, out), (2, ""), word)
            self.assertIn("invalid " + OPTION, err)
        self.assertEqual(self.read(self.home_config), before)
        self.assertEqual(usageswitch.saved_state(), state)

    # --- the environment goes before the file ---------------------------------
    def test_it_says_so_if_the_environment_decides_otherwise(self):
        self.open_gate()
        for word, name, value, said in (
                ("on", CHOICE, "no", CHOICE + "=no in the environment"),
                ("on", EMIT, "0", EMIT + "=0"),
                # A no holds, whatever the environment says.
                ("off", CHOICE, "yes", "Nothing is counted, and no numbers are left")):
            with mock.patch.dict(os.environ, {name: value}):
                code, out, _err = self.set(word)
                self.assertFalse(usageswitch.counting())
            self.assertEqual(code, 0)
            self.assertIn(said, out, (word, name))
            self.assertIn("Nothing is counted", out)
        self.assertFalse(os.path.exists(self.usage))

    def test_metrics_switched_off_in_the_file_are_named_too(self):
        self.write(self.home_config, "%s=1\n%s=0\n" % (GATE, EMIT))
        self.assertIn(EMIT + "=0", self.set("on")[1])

    # --- for scripts ---------------------------------------------------------
    def test_json(self):
        code, out, _err = self.set("on", "--format", "json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {
            "ok": True, "usage_metrics": "yes", "counting": False,
            "numbers_left": False, "config": self.home_config})
        self.open_gate()
        self.assertTrue(json.loads(self.set("on", "--format", "json")[1])["counting"])

    # --- nobody is told of it while the main switch is off ----------------------
    def help(self, **more):
        env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTWARE_")}
        done = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"),
             "config", "--help"], capture_output=True, text=True, encoding="utf-8",
            env=dict(env, PYTHONUTF8="1", **more), check=True)
        return done.stdout

    def test_help_does_not_name_it_while_the_main_switch_is_off(self):
        text = self.help()
        self.assertIn("--set-checkup", text)
        self.assertNotIn("usage-metrics", text)
        text = " ".join(self.help(**{GATE: "1"}).split())
        self.assertIn(OPTION, text)
        self.assertIn("send the numbers to its makers once a day", text)


if __name__ == "__main__":
    unittest.main()
