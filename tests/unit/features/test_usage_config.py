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
from tests.unit.ops._usage_support import UsageHomeTestCase, usageswitch

GATE, CHOICE, EMIT = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                      usageswitch.EMIT_KEY)
OPTION = "--set-usage-metrics"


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
        self.assertEqual(self.saved(), [CHOICE + "=yes"])
        self.assertIn("Nothing is counted in this version", out)
        self.assertFalse(os.path.exists(self.usage))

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
        with mock.patch.object(usageswitch, "_forget", return_value=False):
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
        self.assertIn(OPTION, self.help(**{GATE: "1"}))


if __name__ == "__main__":
    unittest.main()
