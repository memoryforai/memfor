"""`memfor setup harness` with the real Claude Code and the real Codex, typed as a person
types it. The model is a stand-in (tests/e2e/fake_model.py).

What a person has set stays byte for byte. The rule file of Codex lets our own words out of
the sandbox, and no program that only has our name.
"""

from tests.e2e.fake_model import FakeModel
from tests.integration._harness_support import HarnessTestCase
from tests.integration.test_harness_present import LIMIT

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.codexrules as codexrules
import agentware_lib.ops.harnessopts as harnessopts

NT = os.name == "nt"
#: As somebody writes it who cares for neither order nor form.
CLAUDE = """{
  "zeta": 1,   "model": "sonnet",
      "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]}%s
}"""


class SetupHarnessTestCase(HarnessTestCase):

    def setUp(self):
        super().setUp()
        self.git(self.work, "init", "-q")
        self.settings.pop("harnesses", None)
        self.settings["default"] = {"team_id": "id-ops"}
        self.save_settings()
        self.own_folder = os.path.join(self.home, "." + self.harness)

    def typed(self, *words, code=0, env=None, folder=None):
        line = [os.path.join(self.engine, "scripts", "memfor")]
        ran = subprocess.run(
            ([sys.executable] if NT else []) + line + list(words), cwd=folder or self.tmp,
            env=dict(os.environ, **(env or {})), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
            errors="replace", timeout=LIMIT)
        self.assertEqual(ran.returncode, code, ran.stdout[-2000:] + ran.stderr[-2000:])
        return ran.stderr

    def entered(self):
        with open(mysettings.path(), encoding="utf-8") as f:
            return json.load(f).get("harnesses", {}).get(self.harness, {}).get("program")

    def notes(self):
        """Every file of my team but its own logs, which no save takes along."""
        return sorted(os.path.join(top, name) for top, _, names in os.walk(self.ops)
                      for name in names if os.path.join(self.ops, "logs") not in top)

    def nothing_left(self):
        """The test chat leaves no record and no chat file."""
        for folder in (startrecord.starts(), startrecord.chats()):
            self.assertEqual(os.listdir(folder) if os.path.isdir(folder) else [], [])


class ClaudeCodeTest(SetupHarnessTestCase):
    harness = "claude"

    def set_up(self, more="", code=0, **env):
        """`memfor setup harness claude` beside settings of the person."""
        path = self.write(self.own_folder + "/settings.json", CLAUDE % more)
        before = self.notes()
        with FakeModel() as model:
            said = self.typed("setup", "harness", "claude", code=code,
                              env=dict(model.claude_env(), **env))
        self.assertEqual(self.notes(), before)
        self.assertEqual(self.read(path), CLAUDE % more)
        self.assertTrue(self.entered().endswith(("claude", "claude.exe")))
        self.nothing_left()
        return model, said

    def test_a_chat_is_tried(self):
        model, said = self.set_up()
        self.assertIn("Claude Code's own memory is off there", said)
        self.assertIn("the one word ok", json.dumps(model.requests))
        self.assertNotIn("not", said)
        found = [n for _, _, names in os.walk(self.own_folder + "/projects") for n in names
                 if n.endswith(".jsonl")]
        self.assertEqual(found, [])

    def test_hooks_that_are_switched_off(self):
        _, said = self.set_up(', "disableAllHooks": true', code=125)
        self.assertIn("disableAllHooks", said)
        self.assertIn("allowManagedHooksOnly", said)

    def test_nobody_has_signed_in(self):
        model, said = self.set_up(code=125, ANTHROPIC_API_KEY="")
        self.assertIn("Claude Code is not signed in. Type claude once, sign in, and repeat",
                      said)
        self.assertEqual(model.requests, [])


class CodexTest(SetupHarnessTestCase):
    harness = "codex"

    def setUp(self):
        super().setUp()
        if NT:      # it asks the system for the home folder, no variable
            os.environ["CODEX_HOME"] = self.own_folder
        self.rules = os.path.join(self.own_folder, "rules", "memfor.rules")
        self.write(self.own_folder + "/rules/default.rules",
                   '# mine\nprefix_rule( pattern=["ls"], decision="allow" )')
        self.write(self.own_folder + "/config.toml", "# mine\n[tui]\n  notifications = false")

    def files(self):
        """Every file of the person in the folder of Codex. Its own come and go."""
        return {name: self.read(os.path.join(self.own_folder, name))
                for name in ("config.toml", "rules/default.rules")}

    def test_one_file_and_the_way_back(self):
        before = self.files()
        said = self.typed("setup", "harness", "codex")
        for part in ("without a question in every Codex chat on this computer",
                     "agentware learn", "memfor status",
                     "keeps the notes you save, not the conversation"):
            self.assertIn(part, said)
        self.assertEqual(self.files(), before)
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.rules))),
                         ["default.rules", "memfor.rules"])
        first = os.stat(self.rules)
        self.typed("setup", "harness", "codex")
        self.assertEqual(os.stat(self.rules).st_mtime_ns, first.st_mtime_ns)
        os.unlink(self.rules)
        self.assertEqual(self.files(), before)

    def test_rules_that_would_let_another_program_out(self):
        """The check asks for a program of our name elsewhere, and Codex would run it."""
        text = codexrules.text
        with mock.patch.object(codexrules, "text", lambda words: "".join(
                ln for ln in text(words).splitlines(True)
                if not ln.startswith("host_executable"))):
            with self.assertRaisesRegex(codexrules.NotTried, "would not ask before .*learn"):
                codexrules.write(harnessopts.SAVING_WORDS, self.program[0])
        self.assertFalse(os.path.exists(self.rules))

    def chat(self, steps):
        """A chat in Codex on ./shop. What the model got."""
        with FakeModel(steps) as model:
            self.write(self.own_folder + "/config.toml", model.codex_toml())
            self.said = self.typed("--team", "ops", "./shop", "--", "exec", "--json", "hi")
        self.assertEqual(len(model.answers()), len(steps))
        return model.answers()

    def test_our_words_and_no_program_that_has_our_name(self):
        """A program of a project with the name `agentware` stays in the sandbox."""
        self.others()       # so that the folder for passing files is closed, too
        self.typed("setup", "harness", "codex")
        out = os.path.join(self.home, "outside.txt")
        note = ["--topic", "wall", "--summary", "s", "--tags", "a", "--content", "n"]
        if os.name == "nt":     # the words of a note come from a file there
            own = self.write(self.shop + "/agentware.cmd", '@echo x> "%s"\n' % out)
            fd, path = tempfile.mkstemp(prefix="memfor-args-", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(note, f)
            note = ["--args-file", path.replace(os.sep, "/")]
        else:
            own = self.write(self.shop + "/agentware", "#!/bin/sh\necho x > '%s'\n" % out)
            os.chmod(own, 0o755)
        steps = [("shell", " ".join(["agentware", "learn"] + note)),
                 ("shell", own.replace(os.sep, "/") + " learn"),
                 ("shell", "cd '%s'; ./agentware learn" % self.shop)]
        answers = self.chat(steps)
        self.assertTrue(os.path.isfile(self.ops + "/learnings/wall.md"), answers[0])
        self.assertFalse(os.path.exists(out))
        self.assertNotIn("Codex will ask before each save", self.said)
        # The same without our two lines: so it is they that close it.
        text = self.read(self.rules)
        self.write(self.rules, "".join(ln for ln in text.splitlines(True)
                                       if not ln.startswith("host_executable")))
        answers = self.chat(steps[1:2])
        self.assertTrue(os.path.exists(out), answers)
        self.assertIn("Codex will ask before each save", self.said)


if __name__ == "__main__":
    unittest.main()
