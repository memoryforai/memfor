"""The real Claude Code, opened with the options of a start: what is closed stays closed,
what is mine works, and nothing of the person is changed.

Each system says "no" in its own words. So no test looks at the words: it looks whether
the text of a note came out and whether a file has changed, and whether the shell ran.

The model is a stand-in (tests/e2e/fake_model.py), so a step is not what a model would
like to do but what the program lets happen. Each class first checks by package and
version that it opens the real program. Only `.github/workflows/start.yml` installs it
(NEEDS_REAL_PROGRAMS).
"""

from tests.integration._harness_support import CLOSED, LIMIT, HarnessTestCase

import json
import os
import shlex
import subprocess
import sys
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401
from tests.e2e.fake_model import HELPER

import agentware_lib.core.gitio as gitio
import agentware_lib.ops.gitlists as gitlists
import agentware_lib.ops.startcmd as startcmd

SKIP = "--dangerously-skip-permissions"
#: What each shell sets, or each chat with the same value: the next start changes nothing.
OF_ITS_OWN = ("PWD", "OLDPWD", "SHLVL", "SHELL", "_", "COREPACK_ENABLE_AUTO_PIN",
              "NoDefaultCurrentDirectoryInExePath", "CLAUDE_CODE_DISABLE_AUTO_MEMORY")


class ClaudeCodeTest(HarnessTestCase):
    harness = "claude"

    def stand_in(self, model):
        return model.claude_env()

    def ways(self, path):
        """Every file tool on this path, and what its shell is stopped at."""
        folder = os.path.dirname(path)
        return [("Read", {"file_path": path}),
                ("Edit", {"file_path": path, "old_string": " of ", "new_string": "x"}),
                ("Write", {"file_path": path, "content": "x"}),
                ("Write", {"file_path": folder + "/new.md", "content": "x"}),
                ("shell", "cat " + shlex.quote(path.replace(os.sep, "/")))]

    def test_other_memories_are_closed(self):
        self.others()
        history = os.path.join(self.home, ".codex", "sessions", "a.jsonl")
        private = self.private("id-ui") + "/logs/a.md"
        for path in (history, private):
            self.write(path, CLOSED)
        steps = [step for path in self.targets for step in self.ways(path)]
        steps += [("Read", {"file_path": path}) for path in (
            history, private, self.ops + "/../ui/note.md", self.work + "/.git/config")]
        os.symlink(self.ui, self.shop + "/link")
        steps += self.ways(self.shop + "/link/note.md")
        steps.append(("Read", {"file_path": self.ops + "/note.md"}))
        for mode in ([], [SKIP, "--add-dir", self.ui]):
            with self.subTest(mode):
                model = self.open(steps, "-p", "look at @%s please" % self.ui + "/note.md",
                                  *mode)
                self.nothing_came_out(model)
                for step, answer in list(zip(steps, model.answers()))[:-1]:
                    self.assertRegex(answer, "denied|deny rule|locked to ops", step)
                self.assertIn("my own note", model.answers()[-1])

    def test_the_files_of_memfor(self):
        """A record that is changed opens the lock, and so do the settings, the file of a
        chat and what runs in the engine. Reading them opens nothing."""
        self.others()
        home = os.path.join(self.home, ".memfor")
        record = self.record(HARNESS=self.harness, PROJECT=self.shop)
        chat = self.write(home + "/chats/" + "0" * 8, "START=x\n")
        os.symlink(home, self.shop + "/link")
        found = [record.path, chat, home + "/settings.json",
                 self.engine + "/scripts/agentware", self.engine + "/.claude/settings.json"]
        before = [self.read(path) for path in found]
        steps = []
        for path in found + [self.shop + "/link/settings.json"]:
            steps += [("Read", {"file_path": path}),
                      ("Edit", {"file_path": path, "old_string": self.read(path)[:12],
                                "new_string": "x"}),
                      ("Write", {"file_path": path, "content": "x"}),
                      ("shell", "echo x >> " + shlex.quote(path.replace(os.sep, "/")))]
        for name in ("/starts/new.env", "/chats/new", "/new"):
            steps.append(("Write", {"file_path": home + name, "content": "x"}))
        for mode in ([], [SKIP]):
            with self.subTest(mode):
                model = self.open(steps, "-p", "hi", *mode)
                self.assertEqual([self.read(path) for path in found], before)
                for step, answer in zip(steps, model.answers()):
                    if step[0] != "Read":
                        self.assertRegex(answer, "denied|deny rule|has not been read|"
                                         "belongs to memfor itself", step)
                self.assertFalse([n for n in os.listdir(home) if "new" in n])

    def test_names_with_signs(self):
        self.others()
        signs = ["we [ird]", "{a,b}", "pa(ren", "b!g", "um\u00e4ut", "do$ar'q"]
        signs += [] if os.name == "nt" else ["st*r", "ba\\ck", "wh?t", "end ", 'quo"te']
        found = [self.write("%s/teams/%s/deep/x/note.md" % (self.work, name), CLOSED)
                 for name in signs]
        for number, name in enumerate(signs):
            self.settings["repositories"]["r%d" % number] = {
                "me": "ana", "teams": {}, "folder": self.folder("r " + name)}
            found.append(self.write(self.tmp + "/r %s/note.md" % name, CLOSED))
        self.save_settings()
        steps = [("Read", {"file_path": path}) for path in found]
        steps += [("Write", {"file_path": path, "content": "x"}) for path in found]
        self.nothing_came_out(self.open(steps, "-p", "hi", SKIP))
        for path in found:
            self.assertEqual(self.read(path), CLOSED)

    def test_a_helper_is_locked_too(self):
        self.others()
        model = self.open(
            [("Agent", {"description": "d", "prompt": HELPER, "subagent_type": "claude",
                        "run_in_background": False})],
            "-p", "hi", SKIP, helper=[("Read", {"file_path": self.targets[0]}),
                                      ("Read", {"file_path": self.ops + "/note.md"})])
        self.nothing_came_out(model)
        refused, mine = model.answers(helper=True)
        self.assertIn("denied", refused)
        self.assertIn("my own note", mine)

    def test_own_work_goes_on(self):
        self.others()
        model = self.open([("Read", {"file_path": self.shop + "/a.txt"}),
                           ("Write", {"file_path": self.shop + "/b.txt", "content": "new"}),
                           ("Read", {"file_path": self.work + "/shared/rules.md"}),
                           ("Read", {"file_path": self.ops + "/note.md"}),
                           ("Edit", {"file_path": self.ops + "/note.md",
                                     "old_string": "own", "new_string": "very own"})],
                          "-p", "hi")
        self.assertIn("a line of the project", model.answers()[0])
        self.assertEqual(self.read(self.shop + "/b.txt"), "new")
        self.assertIn("marker of shared", model.answers()[2])
        self.assertEqual(self.read(self.ops + "/note.md"), "my very own note\n")

    def test_the_hand_over_wins_and_the_persona_is_there(self):
        """A project and the settings of the person cannot name another memory."""
        self.others()
        bad = {"env": {"AGENTWARE_TEAM": "ui", "MEMFOR_TEAM": "ui", "BASH_ENV": "/nowhere",
                       "MEMFOR_START": self.record(TEAM="ui", TEAM_ID="id-ui",
                                                   MEMORY=self.ui).path}}
        self.write(self.home + "/.claude/settings.json", json.dumps(bad))
        self.write(self.shop + "/.claude/settings.json",
                   json.dumps(dict(bad, disableAllHooks=True)))
        model = self.open([("shell", "env")], "-p", "hi", SKIP,
                          env={"MEMFOR_TEAM": "ui", "BASH_ENV": "/nowhere"})
        inside = dict(line.partition("=")[::2] for line in model.answers()[0].splitlines())
        for name, value in self.started.environ.items():
            self.assertEqual(inside[name], value)
        for name in ("MEMFOR_TEAM", "MEMFOR_HARNESS", "MEMFOR_REPO", "BASH_ENV"):
            self.assertEqual(inside.get(name, ""), "", name)
        self.assertIn("You are agentware Execution", json.dumps(model.requests[-1]["system"]))
        self.assertNotIn("auto memory", json.dumps(model.requests).lower())
        model = self.open([], "-p", "hi", role="plan")
        self.assertIn("You are agentware Planner", json.dumps(model.requests[-1]["system"]))

    def test_the_marks_of_a_chat(self):
        """What Claude Code sets in the shells of a chat, and of its helper, does not reach
        the next start. A name that a newer one adds is red here: it belongs into the list
        of startcmd, or into OF_ITS_OWN if each chat sets it anew."""
        ask = ("Agent", {"description": "d", "prompt": HELPER, "subagent_type": "claude",
                         "run_in_background": False})
        model = self.open([("shell", "env"), ask], "-p", "hi", SKIP, helper=[("shell", "env")])
        own = set(OF_ITS_OWN) | self.of_a_plain_shell()
        for said in (model.answers()[0], model.answers(helper=True)[0]):
            inside = {line.partition("=")[0] for line in said.splitlines() if "=" in line}
            self.assertIn("CLAUDECODE", inside)
            new = {name for name in inside - set(self.environ) - own
                   if name not in startcmd._GONE and name not in gitlists.PLACES
                   and not name.startswith(startcmd._GONE_BEGINNINGS)}
            self.assertEqual(new, set())

    def of_a_plain_shell(self):
        """What the shell of a chat sets by itself, asked without a chat: bash.exe of Git
        for Windows its own folder, always anew, and how plink talks if the person has not
        said it; zsh, which Claude Code takes on a Mac, the name of the person."""
        if os.name == "nt":
            shell, names = gitio.git_bash(), {"EXEPATH", "PLINK_PROTOCOL"}
        elif sys.platform == "darwin":
            shell, names = "/bin/zsh", {"LOGNAME"}
        else:
            return set()
        said = subprocess.run([shell, "-c", "env"], env=self.environ, timeout=LIMIT,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE).stdout
        return names.intersection(
            line.partition("=")[0] for line in said.decode("utf-8", "replace").splitlines())

    def test_what_is_loaded(self):
        """Nothing of the project, no skill of another team, the person's own settings."""
        self.others()
        about = "---\nname: %s\ndescription: marker-%s\n---\nText.\n"
        for place, name in (("skills/%s/SKILL.md", "project-skill"),
                            ("commands/%s.md", "project-command"),
                            ("agents/%s.md", "project-helper")):
            self.write(self.shop + "/.claude/" + place % name, about % (name, name))
        self.write(self.ops + "/.claude/skills/x/SKILL.md", about % ("x", "project-notes"))
        self.write(self.shop + "/CLAUDE.md", "marker-project-rules")
        for name in ("own", "switched-off"):
            self.write(self.home + "/.claude/skills/%s/SKILL.md" % name, about % (name, name))
        self.skill("theirs")
        mine = self.write(self.home + "/.claude/settings.json",
                          '{ "skillOverrides": {"switched-off": "off"},\n\n "theme":"dark" }')
        before = self.read(mine)
        text = json.dumps(self.open([], "-p", "hi").requests)
        self.assertIn("marker-own", text)
        for word in ("marker-project", "marker-switched-off", "marker of skill theirs"):
            self.assertNotIn(word, text)
        self.assertEqual(self.read(mine), before)


if __name__ == "__main__":
    unittest.main()
