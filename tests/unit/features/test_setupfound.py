"""Tests of `agentware_lib.features.setupfound`: what was there before is found, and
nothing of it is touched. All of it is invented; it has the form of real installations."""

from tests.unit.core._record_support import ComputerTestCase
from tests.unit.features._setup_support import SetupTestCase

import os
import subprocess
import time
import unittest
from unittest import mock

import agentware_lib.core.config as config_
import agentware_lib.core.say as say
import agentware_lib.features.dreamsched as dreamsched
import agentware_lib.features.setupfound as setupfound
from agentware_lib.core.gitio import git_bash

BASH = git_bash() if os.name == "nt" else "bash"


class LookTest(SetupTestCase):

    def test_nothing(self):
        self.assertEqual(setupfound.look(), ([], [], [], None))

    def test_all_that_is_named_is_found(self):
        root = self.memory()
        flat = self.folder("home", "notes")
        self.write(flat + "/MAIN.md", "mine\n")
        self.write(self.old_config, 'AGENTWARE_KNOWLEDGE_DIR="%s"\nAGENTWARE_ORG_ROOT=%s\n'
                   "AGENTWARE_TEAM=ops\n" % (flat, root))
        self.assertEqual(setupfound.look(), ([flat], [root], [], None))
        # The variable of a team folder, and one that leads nowhere.
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = root + "/teams/ops"
        os.environ["AGENTWARE_ORG_ROOT"] = gone = os.path.join(self.tmp, "gone")
        self.assertEqual(setupfound.look(), ([flat], [root], [gone], None))

    def test_a_team_that_is_gone_from_a_memory_that_is_there(self):
        root = self.memory()
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s/teams/ui\n" % root)
        self.assertEqual(setupfound.look(), ([], [root], [], None))

    def test_a_folder_without_a_note_is_no_memory(self):
        flat = self.folder("home", "notes")
        self.write(flat + "/.gitignore", "x\n")
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % flat)
        self.assertEqual(setupfound.look().flat, [])

    def test_a_folder_of_settings(self):
        config = self.folder("home", "cfg")
        os.environ["AGENTWARE_CONFIG_HOME"] = config
        self.assertIsNone(setupfound.look().switches)   # nothing in it
        self.write(config + "/config.env", "AGENTWARE_KB_PUSH=off\n")
        self.write(self.old_config, "AGENTWARE_ORG_ROOT=%s\n" % self.memory())
        with mock.patch.object(config_, "CONFIG_PATHS", (config + "/config.env",)):
            found = setupfound.look()
        self.assertEqual(found.switches, config)
        self.assertEqual(len(found.roots), 1)           # the file in the home counts too
        os.environ["AGENTWARE_CONFIG_HOME"] = os.path.dirname(self.old_config)
        self.assertIsNone(setupfound.look().switches)   # that is where they are always

    def test_approved_skills_alone(self):
        config = self.folder("home", "cfg")
        os.environ["AGENTWARE_CONFIG_HOME"] = config
        self.write(config + "/skills.lock.json", "{}")
        self.assertEqual(setupfound.look().switches, config)


class AliasTest(SetupTestCase):

    def test_what_stands_in_the_shell_files(self):
        path = self.write(os.path.join(self.home, ".zshrc"), (
            "# WORK_AW is mine\nexport A=1\n"
            "alias WORK_AW='(cd ~/aw && claude --agent x --dangerously-skip-permissions)'\n"
            "alias PLAN_AW='(cd ~/aw && claude --agent y)'\n"))
        files, lines = setupfound.aliases()
        self.assertEqual(files, [path])
        self.assertTrue(lines[0].startswith("alias WORK_AW="))
        self.assertIn("--role work -- --dangerously-skip-permissions", lines[0])
        self.assertIn("--role plan", lines[1])
        self.assertNotIn("dangerously", lines[1])

    def test_a_function(self):
        self.write(self.home + "/.bashrc", (
            "WORK_AW() {\n  cd ~/aw\n  claude --dangerously-skip-permissions\n}\n"
            "PLAN_AW() {\n  claude\n}\nclaude --dangerously-skip-permissions\n"))
        lines = setupfound.aliases()[1]
        self.assertIn("dangerously", lines[0])
        self.assertNotIn("dangerously", lines[1])

    def test_the_new_lines_are_not_named_again(self):
        self.write(self.home + "/.zshrc", setupfound.alias("WORK_AW") + "\n")
        self.assertEqual(setupfound.aliases(), ([], []))
        self.assertEqual(len(setupfound.aliases(always=True)[1]), 2)

    def test_a_shell_understands_the_line(self):
        path = self.write(self.home + "/a b/it's/memfor", "#!/bin/sh\necho \"$@\"\n")
        os.chmod(path, 0o755)
        with mock.patch.object(say, "place", lambda name: path):
            line = setupfound.alias("WORK_AW", True)
        said = subprocess.run(
            [BASH, "-c", "shopt -s expand_aliases\n%s\nWORK_AW hi" % line],
            stdout=subprocess.PIPE, check=True).stdout.decode()
        self.assertEqual(said, "--role work -- --dangerously-skip-permissions hi\n")


class BesideTest(SetupTestCase):

    def test_an_older_engine_in_the_nightly_job(self):
        old = self.folder("home", "my engine")
        self.write(old + "/scripts/agentware", "x")
        for path, text in (
                (dreamsched._dream_launchd_plist_path(),
                 dreamsched._dream_launchd_plist("03:00", old + "/scripts/agentware")),
                (self.home + "/.agentware/dream.cron", "0 3 * * * nice -n 10 "
                 + old + "/scripts/agentware dream >> /x 2>&1\n")):
            with self.subTest(path=path):
                self.write(path, text)
                self.assertEqual(setupfound.old_engine(), old)
                self.write(old + "/scripts/memfor", "x")   # it has been updated
                self.assertIsNone(setupfound.old_engine())
                os.unlink(old + "/scripts/memfor")
                os.unlink(path)
        self.assertIsNone(setupfound.old_engine())

    def test_a_running_plan(self):
        folder = self.folder("notes")
        self.assertIsNone(setupfound.running(folder))
        self.write(folder + "/work/x/.loop/live-stream.log", "x")
        self.assertEqual(setupfound.running(folder), "x")
        hour = time.time() - 7 * 24 * 3600
        os.utime(folder + "/work/x/.loop/live-stream.log", (hour, hour))
        self.assertIsNone(setupfound.running(folder))


class RunTest(ComputerTestCase):

    def test_a_run_that_has_said_nothing_yet(self):
        """It has a start record, so its process counts, and not the age of a file."""
        run, _record = self.session(KIND="run", PLAN="pot")
        self.assertEqual(setupfound.running(self.ops), "pot")
        run.end()
        self.assertIsNone(setupfound.running(self.ops))


if __name__ == "__main__":
    unittest.main()
