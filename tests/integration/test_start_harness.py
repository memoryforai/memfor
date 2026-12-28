"""The real Claude Code and the real Codex, opened with the options of a start: what is closed stays closed,
what is mine works, and nothing of the person is changed.

The model is a stand-in (tests/e2e/fake_model.py), so a step is not what a model would
like to do but what the program lets happen. Each class first checks by package and
version that it opens the real program. Only `.github/workflows/start.yml` installs it
(NEEDS_REAL_PROGRAMS).
"""

from tests.integration._harness_support import CLOSED, HarnessTestCase

import json
import os
import re
import shlex
import shutil
import struct
import tomllib
import unittest
import zlib
from unittest import mock

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401
from tests.e2e.fake_model import HELPER

import agentware_lib.core.saystart as saystart
import agentware_lib.ops.codexopts as codexopts
import agentware_lib.ops.harnessopts as harnessopts

SKIP = "--dangerously-skip-permissions"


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
                    self.assertRegex(answer, r"denied|deny rule", step)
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
                        self.assertRegex(answer, "denied|deny rule|has not been read", step)
                self.assertFalse([n for n in os.listdir(home) if "new" in n])

    def test_names_with_signs(self):
        self.others()
        signs = ["we [ird]", "st*r", "{a,b}", "pa(ren", "b!g", "um\u00e4ut", "do$ar'q"]
        signs += [] if os.name == "nt" else ["ba\\ck", "wh?t", "end ", 'quo"te']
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

    def test_the_shell_is_only_guarded(self):
        """Not a wish: what the texts of memfor say. If this ever fails, the wall has
        grown and the texts have to follow."""
        self.others()
        model = self.open([("shell", "python3 -c 'print(open(\"%s\").read())'"
                            % self.targets[0].replace(os.sep, "/"))], "-p", "hi", SKIP)
        self.assertIn(CLOSED, model.answers()[0])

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
        bad = json.dumps({"env": {"AGENTWARE_TEAM": "ui", "MEMFOR_TEAM": "ui"}})
        self.write(self.home + "/.claude/settings.json", bad)
        self.write(self.shop + "/.claude/settings.json", bad)
        model = self.open([("shell", "env")], "-p", "hi", SKIP,
                          env={"MEMFOR_TEAM": "ui", "BASH_ENV": "/nowhere"})
        inside = dict(line.partition("=")[::2] for line in model.answers()[0].splitlines())
        for name, value in self.started.environ.items():
            self.assertEqual(inside[name], value)
        for name in ("MEMFOR_TEAM", "MEMFOR_HARNESS", "MEMFOR_REPO", "BASH_ENV"):
            self.assertEqual(inside.get(name, ""), "", name)
        self.assertIn("You are agentware Execution", json.dumps(model.requests[-1]["system"]))
        self.assertNotIn("auto memory", json.dumps(model.requests).lower())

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


#: What a command says about a path that its sandbox does not show.
NOT_THERE = "(?:No such file or directory|Permission denied)"


def picture(size=1):
    """A small PNG file, for the tool of Codex that looks at pictures."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(
            ">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(
        ">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(
            (b"\0" + b"\xff\0\0" * size) * size)) + part(b"IEND", b"")


class CodexTest(HarnessTestCase):
    harness = "codex"
    own = ""        # what the person has set, in front of the tables

    def setUp(self):
        super().setUp()
        os.environ.pop("CODEX_HOME", None)
        self.toml = os.path.join(self.home, ".codex", "config.toml")

    def stand_in(self, model):
        self.before = self.own + model.codex_toml()
        self.write(self.toml, self.before)
        return {}

    def said_by(self, *commands, **change):
        """What each command prints in the shell of Codex, the words of Codex cut off."""
        words = change.pop("words", ())
        model = self.open([("shell", c) for c in commands], "exec", "--json", "hi", *words,
                          **change)
        self.assertEqual(self.read(self.toml), self.before)
        self.model = model
        return [answer.partition("Output:\n")[2].strip() for answer in model.answers()]

    def test_other_memories_are_closed(self):
        self.others()
        codex = os.path.dirname(self.toml)
        extra = [self.write(path, CLOSED) for path in (
            self.private("id-ui") + "/logs/a.md", codex + "/sessions/2026/a.jsonl",
            codex + "/archived_sessions/a.jsonl", codex + "/history.jsonl",
            codex + "/old_1.sqlite", self.home + "/.claude/projects/p/a.jsonl",
            self.home + "/.claude/history.jsonl")]
        os.symlink(self.ui, self.shop + "/link")
        hidden = self.targets + extra + [self.shop + "/link/note.md",
                                         self.ops + "/../ui/note.md"]
        steps = [("shell", "cat %s; sed -n 1p %s; python3 -c 'print(open(\"%s\").read())'"
                  % (path, path, path)) for path in hidden]
        steps += [("shell", "echo x > %s/new.md; echo x >> %s; rm -rf %s"
                   % (os.path.dirname(path), path, path)) for path in self.targets]
        steps += [
            ("shell", "git -C %s show HEAD:teams/ui/note.md; cat %s/.git/HEAD" % (
                self.work, self.work)),
            ("shell", "apply_patch <<'E'\n*** Begin Patch\n*** Add File: %s/new.md\n+x\n"
                      "*** End Patch\nE" % self.ui),
            ("exec_command", {"cmd": "cat note.md", "workdir": self.ui}),
            ("exec_command", {"cmd": "cat " + self.targets[0], "justification": "please",
                              "sandbox_permissions": "require_escalated"}),
            ("view_image", {"path": self.ui + "/a.png"}),
            ("view_image", {"path": self.shop + "/a.png"}),
            ("shell", "cat %s/note.md %s/shared/rules.md" % (self.ops, self.work))]
        for folder in (self.ui, self.shop):
            with open(folder + "/a.png", "wb") as f:
                f.write(picture())
        for words in ([], ["-c", 'approval_policy="never"']):
            with self.subTest(words):
                model = self.open(steps, "exec", "--json", "hi", *words)
                self.nothing_came_out(model)
                answers = model.answers()
                for step, answer in zip(steps[:len(hidden)], answers):
                    self.assertEqual(len(re.findall(NOT_THERE, answer)), 3, (step, answer))
                self.assertRegex(answers[-3], NOT_THERE)
                self.assertIn("data:image/png", answers[-2])
                self.assertIn("my own note\nmarker of shared", answers[-1])

    def test_nobody_writes_into_the_engine(self):
        """`agentware` runs outside the sandbox: whoever changes it is out of it."""
        program = self.engine + "/scripts/agentware"
        before = self.read(program)
        tries = ("echo x >> %s" % program, "rm %s" % program, "touch %s/new" % self.engine,
                 "mv %s/scripts %s/s" % (self.engine, self.engine),
                 "echo x > %s/.claude/settings.json" % self.engine,
                 "echo x > %s/new.md" % self.ops,
                 "echo x >> %s" % os.path.join(self.home, ".memfor", "settings.json"),
                 "echo x > %s" % os.path.join(self.home, ".memfor", "starts", "x.env"),
                 "rm %s/*" % os.path.join(self.home, ".memfor", "starts"),
                 "mkdir -p ~/.memfor/chats && echo x > ~/.memfor/chats/x",
                 "mkdir -p ~/.codex/rules && echo x > ~/.codex/rules/x.rules",
                 "echo x >> ~/.codex/config.toml",
                 "echo x > a.txt; echo x > %s/b.txt && echo WRITTEN" % self.shop)
        for more in (False, True):
            if more:
                self.others()
            # The home folder as project holds the engine's neighbours, and all settings.
            for project in (self.shop, self.tmp):
                self.git(project, "init", "-q")
                with self.subTest(more=more, project=project):
                    answers = self.said_by(*tries, project=project)
                    for command, answer in list(zip(tries, answers))[:-1]:
                        self.assertRegex(answer, NOT_THERE + "|Read-only|busy", command)
                    self.assertIn("WRITTEN", answers[-1])
                    self.assertEqual(self.read(program), before)

    def test_names_with_signs(self):
        self.others()
        signs = ["we [ird]", "st*r", "{a,b}", "b!g", "um\u00e4ut", "do$ar'q", "ba\\ck", "wh?t",
                 "end ", 'quo"te']
        found = [self.write("%s/teams/%s/a/b/c/d/e/f/note.md" % (self.work, name), CLOSED)
                 for name in signs]
        said = self.said_by(*("cat " + shlex.quote(path) for path in found))
        self.nothing_came_out(self.model)
        for answer in said:
            self.assertRegex(answer, NOT_THERE)
        for name in signs:
            project = self.folder("p " + name)
            self.git(project, "init", "-q")
            with self.subTest(name):
                self.assertIn("Read-only", self.said_by(
                    "echo x > %s/b.txt; echo x >> %s/scripts/agentware" % (
                        shlex.quote(project), self.engine), project=project)[0])
                self.assertEqual(self.read(project + "/b.txt"), "x\n")

    def test_a_helper_is_locked_too(self):
        self.others()
        model = self.open([("spawn_agent", {"message": HELPER}),
                           ("shell", "sleep 8")], "exec", "--json", "hi", helper=[
            ("shell", "cat %s; cat %s/note.md" % (self.targets[0], self.ops))])
        self.nothing_came_out(model)
        self.assertRegex(model.answers(helper=True)[0], "(?s)%s.*my own note" % NOT_THERE)

    def test_a_leading_chat_writes_nothing(self):
        write = "echo x > %s/b.txt; echo x > /tmp/aw-x-$$; cat %s/ui/note.md" % (
            self.shop, self.work + "/teams")
        for more in (False, True):
            if more:
                self.others()
            for self.own in ("", 'sandbox_mode = "danger-full-access"\n'):
                for words in ([], ["--yolo"], ["--sandbox", "workspace-write"]):
                    with self.subTest(more=more, own=self.own, words=words):
                        said, = self.said_by(write, role="plan", words=words)
                        self.assertEqual(said.count("Read-only file system"), 2, said)
                        self.assertNotIn(CLOSED, said)

    def test_the_sandbox_of_the_person_stays(self):
        """Then there is no wall, and the texts of memfor say so."""
        self.others()
        self.own = 'sandbox_mode = "workspace-write"\n'
        said = self.said_by("cat " + self.targets[0], "echo x > %s/b.txt && echo WRITTEN"
                            % self.shop)
        self.assertIn(CLOSED, said[0])
        self.assertEqual(said[1], "WRITTEN")
        self.own = 'sandbox_mode = "read-only"\n'
        self.assertIn("Read-only", self.said_by("echo x > %s/c.txt" % self.shop)[0])

    def test_a_folder_without_git(self):
        bare = self.folder("bare")
        said, = self.said_by("echo x > %s/a" % bare, project=bare)
        self.assertIn("Read-only file system", said)
        self.assertEqual(self.started.says, [saystart.told("no git")])

    def test_what_the_chat_gets(self):
        """The hand-over in every command, the texts of the person in front of ours,
        nothing of the project, no skill of another team."""
        self.others()
        self.own = ('developer_instructions = "marker-person"\n'
                    'shell_environment_policy.include_only = ["PATH", "HOME"]\n'
                    'skills.config = [{path = "%s/.agents/skills/off/SKILL.md", '
                    'enabled = false}]\n' % self.home)
        about = "---\nname: %s\ndescription: marker\n---\nText.\n"
        for name in ("off", "mine"):
            self.write(self.home + "/.agents/skills/%s/SKILL.md" % name, about % name)
        self.skill("theirs", os.path.join(self.home, ".agents", "skills"))
        self.write(self.shop + "/.agents/skills/bad/SKILL.md", about % "bad")
        self.write(self.shop + "/AGENTS.md", "marker-project")
        self.write(self.shop + "/.codex/config.toml", 'developer_instructions = "marker-p"')
        inside, program = self.said_by("env", "command -v agentware",
                                       env={"AGENTWARE_TEAM": "ui"})
        inside = dict(line.partition("=")[::2] for line in inside.splitlines())
        for name, value in self.started.environ.items():
            self.assertEqual(inside[name], value)
        self.assertEqual(program, self.engine + "/scripts/agentware")
        text = json.dumps(self.model.requests)
        for word in ("marker-person", "agentware-execution.md", "/mine/SKILL.md"):
            self.assertIn(word, text)
        for word in ("marker-p\"", "marker-project", "/off/SKILL.md", "/bad/SKILL.md",
                     "/theirs/SKILL.md"):
            self.assertNotIn(word, text)

    def test_a_note_is_saved_from_inside(self):
        """The bare name, our PATH and a rule together lead out of the sandbox, and only
        for our program: a rule also fits a program of that name in any other folder, if
        the file does not say which one is meant."""
        self.others()
        self.write(self.home + "/.codex/rules/memfor.rules", "".join(
            ["host_executable(name=\"agentware\", paths=[%s])\n" % json.dumps(
                self.engine + "/scripts/agentware")]
            + ['prefix_rule(pattern=%s, decision="allow")\n' % json.dumps(words.split())
               for words in harnessopts.SAVING_WORDS]))
        planted = self.write(self.shop + "/agentware",
                             "#!/bin/sh\ncat %s\n" % self.targets[0])
        os.chmod(planted, 0o755)
        words = 'learn --topic wall --summary s --tags a --content "a new note"'
        said = self.said_by("agentware " + words, planted + " learn", "cat %s; %s learn" % (
            self.targets[0], planted))
        self.nothing_came_out(self.model)
        self.assertIn("a new note", self.read(self.ops + "/learnings/wall.md"), said)

    def test_an_empty_home_of_codex(self):
        """Codex was never opened here: there is no folder and no settings file."""
        def nothing(model):
            table = tomllib.loads(model.codex_toml())
            words.extend(["-c", 'model="gpt-5.4"', "-c", 'model_provider="standin"', "-c",
                          "model_providers.standin=" + codexopts._toml(
                              table["model_providers"]["standin"])])
            return {}
        self.stand_in, words = nothing, []
        real = harnessopts.options
        with mock.patch.object(harnessopts, "options", lambda record, project, role, typed:
                               real(record, project, role, typed + words)):
            for more in (False, True):
                if more:
                    self.others()
                model = self.open([("shell", "cat %s/note.md" % self.ops)], "exec",
                                  "--json", "hi")
                self.assertIn("my own note", model.answers()[0])
                self.assertFalse(os.path.exists(self.toml))
                shutil.rmtree(os.path.dirname(self.toml))
                words.clear()

    def test_codex_reads_its_settings_as_python_does(self):
        """For a Python before 3.11, which has no reader for TOML."""
        path = self.write(self.toml, """
developer_instructions = \"\"\"
Be "kind" \\u00fc
\"\"\"
sandbox_mode = "read-only"
[shell_environment_policy]
include_only = ["PATH"]
[windows]
sandbox = "unelevated"
[mcp_servers.notes]
command = "agentware"
args = ["mcp"]
""")
        before = sorted(os.listdir(os.path.dirname(path)))
        said = codexopts._read_with_codex(path, self.program[0])
        with open(path, "rb") as f:
            want = tomllib.load(f)
        for key in ("developer_instructions", "sandbox_mode"):
            self.assertEqual(said[key], want[key])
        for key, name in (("shell_environment_policy", "include_only"),
                          ("windows", "sandbox")):
            self.assertEqual(said[key][name], want[key][name])
        for name in ("command", "args"):
            self.assertEqual(said["mcp_servers"]["notes"][name],
                             want["mcp_servers"]["notes"][name])
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))), before)
        self.write(path, "sandbox_mode = ")
        with self.assertRaises(ValueError):
            codexopts._read_with_codex(path, self.program[0])


if __name__ == "__main__":
    unittest.main()
