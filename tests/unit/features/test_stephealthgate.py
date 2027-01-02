"""Owning unit file for `agentware_lib.features.dreamsteps.stephealthgate` (R-MOD-06)."""

import os
import unittest

from tests.unit.features._dreamnight_support import NightTestCase, mock

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
from agentware_lib.features.dreamsteps import stephealthgate  # noqa: E402

SETTINGS = ("AGENTWARE_KNOWLEDGE_DIR=~/memory/teams/ops\nAGENTWARE_KB_MODE=power\n"
            "AGENTWARE_CLI=claude\nAGENTWARE_KB_AUTOCOMMIT=1\nAGENTWARE_KB_PUSH=1\n"
            "AGENTWARE_RETRIEVAL_MODE=deterministic\n")


class HealthGateTest(NightTestCase):

    def setUp(self):
        super().setUp()
        os.environ["AGENTWARE_DREAM"] = "0"  # no line of this computer's cron is read
        self.settings = os.path.join(self.home, "config.env")
        self.write(self.settings, SETTINGS)
        for name, value in (("HOME_CONFIG", self.settings),
                            ("CONFIG_PATHS", (self.settings,))):
            patch = mock.patch.object(config, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.note("ops", ".initialized", "Handle: ana\n")
        self.note("ops", "MAIN.md")
        self.note("ops", "index.json", '{"entries": [{"id": "learn-a"}]}')

    def step(self):
        return stephealthgate._dream_step_health_gate(self.ops, False)

    def said(self):
        with open(self.settings, encoding="utf-8") as f:
            return f.read()

    def test_all_is_well(self):
        self.assertEqual(self.step(), {"status": "ok", "fixes_applied": 0,
                                       "issues_found": 0})

    def test_the_night_never_chooses_a_memory(self):
        """The settings name one folder and the night works in another one: that is a
        person's choice, and it stays as it was written."""
        for text in (SETTINGS, SETTINGS.replace("~/memory/teams/ops", "/elsewhere")):
            self.write(self.settings, text)
            self.assertEqual(self.step()["status"], "ok")
            self.assertEqual(self.said(), text)

    def test_a_memory_that_is_named_as_a_team(self):
        """No folder stands in config.env then, and nothing is missing."""
        text = SETTINGS.replace("KNOWLEDGE_DIR=~/memory/teams/ops", "TEAM=ops")
        self.write(self.settings, text)
        self.assertEqual(self.step()["issues"],
                         ["config missing: AGENTWARE_KNOWLEDGE_DIR (knowledge dir)"])
        self.write(self.settings, text + "AGENTWARE_ORG_ROOT=~/memory\n")
        self.assertEqual(self.step()["status"], "ok")
        self.write(self.settings, text)
        with mock.patch.object(mysettings, "is_there", return_value=True):
            self.assertEqual(self.step()["status"], "ok")

    def test_a_missing_setting_gets_its_default(self):
        self.write(self.settings, SETTINGS.replace("AGENTWARE_KB_PUSH=1\n", ""))
        result = self.step()
        self.assertEqual(result["fixes"],
                         ["config AGENTWARE_KB_PUSH missing, set to default '1'"])
        self.assertEqual(sorted(self.said().split()), sorted(SETTINGS.split()))

    def test_an_open_rebase_is_no_matter_of_this_step(self):
        """Its advice was to give the rebase up, and that threw away every line which
        was written into a known note since. The steps that wait name it."""
        self.open_rebase()
        self.assertNotIn("rebase", str(self.step()))
        self.assertTrue(os.path.isdir(self.path(".git/rebase-merge")))

    def test_what_is_missing_is_named(self):
        for name in (".initialized", "MAIN.md", "index.json"):
            os.unlink(self.path("teams/ops/" + name))
        result = self.step()
        self.assertEqual((result["status"], result["issues_found"]), ("degraded", 3))

    def test_a_plan_does_nothing(self):
        self.write(self.settings, "")
        self.assertEqual(stephealthgate._dream_step_health_gate(self.ops, True)["status"],
                         "planned")
        self.assertEqual(self.said(), "")


if __name__ == "__main__":
    unittest.main()
