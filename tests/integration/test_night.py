"""One real night on a computer with several memories: each step of `dream` and `tick` runs
in a process of its own, with real teams, a real chat beside them, and git.
"""

from tests._paths import REPO_ROOT
from tests.unit.ops._start_support import StartTestCase

import json
import os
import subprocess
import sys
import unittest

import agentware_lib.core.startrecord as startrecord

CLI = os.path.join(REPO_ROOT, "scripts", "agentware")
ENTRY = {"id": "learn-pot", "title": "pot", "category": "learnings", "path": "learnings/pot.md",
         "tags": ["pot"], "summary": "the pot is hot", "created": "2026-12-01",
         "last_verified": "2026-12-01"}
INDEX = json.dumps({"version": 1, "entries": [ENTRY], "tags": {"pot": ["learn-pot"]}})
NOTE = """---
id: learn-pot
title: pot
category: learnings
tags: [pot]
summary: the pot is hot
created: 2026-12-01
last_verified: 2026-12-01
---
# pot
The pot is hot.
"""
#: A name that stands nowhere: the audit looks for that of the person in the engine.
ME = "kim-" + os.urandom(4).hex()


class NightTest(StartTestCase):

    def setUp(self):
        super().setUp()
        self.more_memories()
        for row in self.settings["repositories"].values():
            row["me"] = ME
        self.save_settings()
        self.write(self.home + "/.gitconfig",
                   "[user]\n\tname = ana\n\temail = ana@example.invalid\n")
        self.mine = [self.other, self.ops, self.ui]
        for folder in self.mine + [self.flat]:
            self.write(folder + "/.initialized", "2026-01-01T00:00:00Z ana\nHandle: ana\n")
            self.write(folder + "/MAIN.md", "# main\n")
            self.write(folder + "/learnings/pot.md", NOTE)
            self.write(folder + "/index.json", INDEX)
        for root in (self.work, os.path.join(self.tmp, "home"), self.flat):
            for words in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "begin")):
                self.git(root, *words)
        os.environ.update(AGENTWARE_DREAM="1", AGENTWARE_NESTED_UNITTEST="1",
                          AGENTWARE_DREAM_SCHEDULE="03:30")

    def registry(self, root, rows):
        super().registry(root, [dict(row, user=ME) for row in rows])

    def cli(self, *words, code=0, **env):
        done = subprocess.run([sys.executable, CLI, *words], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              env=dict(os.environ, **env))
        said = done.stdout.decode("utf-8", "replace")
        self.assertEqual(done.returncode, code, said)
        return said

    def night(self, *words, code=0, **env):
        """{memory: {step: its result}} of one night."""
        said = json.loads(self.cli("dream", "--format", "json", "--force", *words,
                                   code=code, **env))["memories"]
        return {visit["memory"]: visit["answer"] and {
            step["label"]: step for step in visit["answer"]["steps"]} for visit in said}

    def git(self, root, *words):
        return subprocess.run(["git", "-C", root, *words], check=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE).stdout

    def test_it_visits_every_memory(self):
        """No default, a different one, or a chat beside it: nothing of that matters."""
        for number, default in enumerate(({}, {"team_id": "id-ui"})):
            self.settings["default"] = default
            self.save_settings()
            for folder in self.mine + [self.flat]:
                self.write("%s/work/new-%d/worklog.md" % (folder, number), "a line\n")
            chat, _record = self.session(ME=ME)
            with self.subTest(default=default):
                night = self.night()
                self.assertEqual(sorted(night), sorted(["own", "ops", "ui", self.flat]))
                for name, steps in night.items():
                    self.assertGreater(len(steps), 10, name)
                    self.assertEqual({step["status"] for step in steps.values()} - {
                        "ok", "skipped"}, set(), (name, steps))
                    self.assertEqual(steps["kb-git-commit"]["status"], "ok", (name, steps))
                for root in (self.work, os.path.join(self.tmp, "home"), self.flat):
                    self.assertEqual(self.git(root, "status", "--porcelain", "--", "*work*"),
                                     "")
            chat.end()
        for folder in self.mine:    # what a night says of itself is private too
            self.assertFalse(os.path.exists(folder + "/logs"), folder)
        self.assertTrue(os.path.exists(self.private("id-ui") + "/logs/dream-journal.md"))
        self.assertEqual([r["KIND"] for r in startrecord.records()], ["chat", "chat"])

    def test_a_named_team_is_the_only_one(self):
        said = json.loads(self.cli("--team", "ui", "dream", "--dry-run", "--format", "json"))
        self.assertTrue(said["dry_run"])
        chat, record = self.session(ME=ME)
        said = chat.run(
            "import subprocess, sys\n"
            "sys.stdout.write(subprocess.run([sys.executable, %r, 'dream', '--dry-run',"
            " '--format', 'json'], stdout=subprocess.PIPE, encoding='utf-8').stdout)"
            % CLI, startrecord.handover(record))
        self.assertIn('"dry_run": true', said)
        self.assertNotIn('"memories"', said)

    def test_a_memory_that_is_gone(self):
        """It is said, and all the others have their night."""
        os.rename(os.path.join(self.tmp, "home"), os.path.join(self.tmp, "away"))
        said = self.cli("dream", "--dry-run", code=125)
        self.assertIn('"home" is not at', said)
        self.assertEqual(said.count("DREAM"), 3, said)

    def test_the_line_of_the_scheduler(self):
        """It is for all, so no team has to be named, and no visit writes it anew."""
        for command in ("dream", "tick"):
            self.cli(command, "--install-schedule")
        lines = [text.decode() for path, text in self.files().items()
                 if path.endswith(("dream.cron", "tick.cron", ".plist"))]
        self.assertEqual(len(lines), 2)
        logs = self.private(".night")
        self.assertTrue(os.path.isdir(logs))
        for line in lines:
            self.assertIn(logs, line)
        crontab = self.write(os.path.join(self.tmp, "cron", "crontab"),     # Windows: none
                             "#!/bin/sh\ncat ~/.agentware/dream.cron\n")
        os.chmod(crontab, 0o755)
        path = os.path.dirname(crontab) + os.pathsep + os.environ["PATH"]
        self.night("--steps", "2", PATH=path)       # it notes settings of the old kind
        self.assertEqual({steps["health-gate"]["fixes_applied"] for steps in
                          self.night("--steps", "2", PATH=path).values()}, {0})

    def test_no_update_under_a_chat(self):
        """The chat is of ui; the tick, in its turn in ops and in the others, leaves memfor
        as it is. So does `update` in a terminal, for one of them. A run from before or in
        the memory of the old kind has no record, and counts too."""
        def updates():
            dispatched = [visit["answer"]["dispatched"][0]["result"] for visit in json.loads(
                self.cli("tick", "--format", "json", AGENTWARE_UPDATE="1",
                         AGENTWARE_DREAM="0"))["memories"]]
            return {(r["status"], r["detail"].partition(" is open")[0]) for r in dispatched}

        chat, _record = self.session(ME=ME, TEAM_ID="id-ui", TEAM="ui", MEMORY=self.ui)
        self.assertEqual(updates(), {("deferred", "a chat of team ui")})
        self.assertIn("not now — a chat of team ui is open", self.cli("--team", "ops", "update"))
        chat.end()
        for folder in (self.flat, self.ui):
            log = self.write(folder + "/work/261201-pot/.loop/live-stream.log", "x\n")
            with self.subTest(folder=folder):
                run = "the run 261201-pot in " + folder
                self.assertIn(run + " is open", self.cli("--team", "ops", "update"))
                self.assertEqual({said for _status, said in updates()}, {
                    run, "loop session active — deferring apply to a later tick"})
            os.remove(log)

    def test_the_tick(self):
        """`dream` is due in each memory for itself. A night on a busy machine waits, and it
        may not matter here how busy this one is."""
        calm = self.write(self.tmp + "/calm/sitecustomize.py",
                          "import os\nos.getloadavg = lambda: (0.0, 0.0, 0.0)\n")
        os.environ["PYTHONPATH"] = os.path.dirname(calm)
        said = json.loads(self.cli("tick", "--format", "json"))["memories"]
        self.assertEqual([[job["status"] for job in visit["answer"]["dispatched"]]
                          for visit in said], [["disabled", "ran", "disabled"]] * 4)
        said = json.loads(self.cli("tick", "--format", "json"))["memories"]
        self.assertEqual([[job["status"] for job in visit["answer"]["dispatched"]]
                          for visit in said], [["disabled", "not-due", "disabled"]] * 4)


if __name__ == "__main__":
    unittest.main()
