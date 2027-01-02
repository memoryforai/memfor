"""With which options, variables and files a harness is opened.

What the real programs make of them: tests/integration/test_start_harness.py.
"""

from tests.unit.ops._start_support import StartTestCase

import argparse
import json
import os
import shlex
import stat
import unittest
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.aftercommand as aftercommand
import agentware_lib.ops.closedplaces as closedplaces
import agentware_lib.ops.harnessopts as harnessopts


class OptionsTestCase(StartTestCase):

    def options(self, *words, role="work", project=None, **change):
        project = self.shop if project is None else project
        self.made = self.record(ROLE=role, PROJECT=project, **change)
        return harnessopts.options(self.made, project, role, words)

    def refused(self, *words, **change):
        with self.assertRaises(startrecord.Refused) as caught:
            self.options(*words, **change)
        self.assertEqual(caught.exception.doing, saystart.START)
        self.assertIn("Nothing was started.", str(caught.exception))
        self.assertEqual(caught.exception.parts["alone"], not hasattr(self, "flat"),
                         "a person with one memory never reads the word team")
        return caught.exception.situation


class ClaudeTest(OptionsTestCase):

    def file(self, *words, **change):
        done = self.options(*words, **change)
        with open(done.files[0], encoding="utf-8") as f:
            return json.load(f)

    def test_one_team(self):
        done = self.options("-p", "hi", "--resume", "x")
        path = self.made.beside(".claude.json")
        self.assertEqual(done.argv, ["--settings", path, "--agent", "agentware-execution",
                                     "-p", "hi", "--resume", "x"])
        self.assertEqual((done.files, done.says), ([path, self.made.beside(".lock.json")], []))
        self.assertEqual(done.environ, dict(startrecord.handover(self.made),
                                            AGENTWARE_INVOKED_FROM=self.shop))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        del data["hooks"]       # test_the_gate
        env = data.pop("env")
        for name, value in startrecord.handover(self.made).items():
            self.assertEqual(env.pop(name), value)
        self.assertEqual(env, {"BASH_ENV": "", "MEMFOR_TEAM": "", "MEMFOR_REPO": "",
                               "MEMFOR_HARNESS": "", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})
        self.assertEqual(data, {
            "autoMemoryEnabled": False,
            "permissions": {"additionalDirectories": [self.shop, self.ops]},
            "sandbox": {"excludedCommands": [w + " *" for w in harnessopts.SAVING_WORDS],
                        "filesystem": {"denyWrite": [self.engine]}}})

    def test_a_run_may_write_into_its_engine(self):
        self.assertEqual(self.file(KIND="run")["sandbox"]["filesystem"], {"denyWrite": []})

    def test_no_project_and_the_role_plan(self):
        done = self.options(role="plan", project="")
        self.assertIn("agentware-planner", done.argv)
        self.assertIsNone(done.environ["AGENTWARE_INVOKED_FROM"])
        shared = self.folder("work", "shared")
        self.assertEqual(self.file(project="")["permissions"],
                         {"additionalDirectories": [self.ops, shared]})

    def test_another_memory(self):
        self.more_memories()
        theirs = self.skill("theirs")
        data = self.file()
        places = closedplaces.closed(self.made, self.loaded()) + [theirs] + [
            os.path.join(self.home, *names) for names in (
                (".codex", "sessions"), (".codex", "archived_sessions"),
                (".codex", "history.jsonl"), (".claude", "history.jsonl"))]
        fixed = closedplaces.unchanging(self.made, self.shop)
        rules = [(tool, place) for place in places for tool in ("Read", "Edit")]
        rules += [("Edit", place) for place in fixed]
        self.assertEqual(sorted(data["permissions"]["deny"]), sorted(
            "%s(%s)" % (tool, harnessopts.claude_path(place)) for tool, place in rules))
        self.assertEqual(data["skillOverrides"], {"theirs": "off"})
        self.assertEqual(data["crossSessionInbound"], "refuse")

    def test_the_gate(self):
        """One that is too slow or broken stops nobody who has one memory."""
        gate = (self.engine + "/scripts/hooks/gate.sh").replace(os.sep, "/")
        for mode, events in (("open", ["SessionStart", "UserPromptSubmit"]),
                             ("locked", ["PreToolUse", "SessionStart", "UserPromptSubmit"])):
            hooks = self.file()["hooks"]
            self.assertEqual(sorted(hooks), events)
            for event, (entry,) in hooks.items():
                (hook,) = entry["hooks"]
                self.assertEqual(list(entry), ["hooks"])  # no matcher: every tool, every way
                self.assertEqual(shlex.split(hook["command"]),
                                 [gate, event, mode, self.made.path])
                self.assertEqual(hook["timeout"], 10)
                stops = mode == "locked" and event != "SessionStart"
                self.assertEqual(hook.get("onFailure"), "block" if stops else None)
            self.more_memories()

    def test_a_chat_cannot_switch_the_hooks_off(self):
        """Claude Code reads the settings of the person again while it runs. What the
        person has chosen before the start stays."""
        self.assertNotIn("disableAllHooks", self.file())
        self.more_memories()
        self.assertIs(self.file()["disableAllHooks"], False)
        for path in (self.home + "/.claude/settings.json",
                     self.engine + "/.claude/settings.local.json"):
            for text, want in (('{"disableAllHooks": true}', None), ("[]", False),
                               ("{", False), ('{"disableAllHooks": false}', False)):
                self.write(path, text)
                self.assertEqual(self.file().get("disableAllHooks"), want, (path, text))

    def test_a_sandbox_that_the_person_has_chosen_holds(self):
        """memfor never switches it on. If it is a wall, the chat cannot take it off."""
        own = "Edit(%s)" % harnessopts.claude_path(harnessopts.shelllock.own_file())
        with mock.patch.object(harnessopts.shelllock, "look", lambda _: ("wall", {})):
            self.assertNotIn("enabled", self.file()["sandbox"])
            self.more_memories()
            data = self.file()
        self.assertEqual([data["sandbox"][n] for n in (
            "enabled", "allowUnsandboxedCommands", "failIfUnavailable")], [True, False, True])
        self.assertIn(own, data["permissions"]["deny"])
        with mock.patch.object(harnessopts.shelllock, "look", lambda _: ("guard, shell", {})):
            data = self.file()
        self.assertNotIn("enabled", data["sandbox"])
        self.assertNotIn(own, data["permissions"]["deny"])

    def test_words_that_are_not_passed_on(self):
        for word in ("--settings", "--settings=x.json", "--bare", "--safe-mode",
                     "--setting-sources=user", "--restricted"):
            self.assertEqual(self.refused("-p", "hi", word), "word not passed on", word)
        self.options("--fork-session")
        self.options("--cloud", "hi")
        self.options("--", "--settings")
        self.more_memories()
        self.assertEqual(self.refused("--resume", "x", "--fork-session"), "chat of nobody")
        for word in ("--cloud", "--cloud=hi", "--teleport", "--desktop", "--environment"):
            self.assertEqual(self.refused(word), "word not passed on", word)
        for words in (["--resume", "x"], ["-c"], ["--continue"], ["-r"]):
            self.assertEqual(self.options(*words).argv[4:], words)

    def test_settings_that_cannot_be_read(self):
        record = self.record()
        self.write(os.path.join(startrecord.home(), "settings.json"), "{")
        with self.assertRaises(startrecord.Refused):
            harnessopts.options(record, self.shop, "work")
        self.assertFalse(os.path.exists(record.beside(".claude.json")))

    def test_a_project_in_another_memory(self):
        self.more_memories()
        self.assertEqual(self.refused(project=self.ui), "other memory")


class PathTest(unittest.TestCase):

    def test_a_path_in_a_rule(self):
        for path, want in (
                ("/home/ana/work", "//home/ana/work"),
                ("/a/work [new]/x", "//a/work ?new?/x"),
                ("/a/b\\c/d?/e*!", "//a/b?c/d?/e??"),
                ("/a/end /b c/d ", "//a/end?/b c/d?"),
                ("/a/{b,c}/(d)", "//a/{b,c}/(d)"),
                ("C:\\Users\\ana\\work", "//c/Users/ana/work")):
            self.assertEqual(harnessopts.claude_path(path), want)


#: These save too, and an agent does not get them without the sandbox and the question.
STAY_INSIDE = {
    "skill add": "it reads a folder that is typed, and an agent would follow the skill",
    "skill remove": "it deletes, in the folder of the harness too",
    "ingest": "it reads the files that are typed",
    "review-report": "it reads the folders that are typed",
    "prefer approve": "a person does that", "prefer reject": "a person does that",
    "prefer scan-queue": "a hook runs it, with a file that is typed",
    "prefer seed-cursor": "a hook runs it, with a file that is typed",
    "prefer mine": "it reads the chats of all teams",
    "prefer": "alone it does nothing",
    "graph run": "it starts programs", "graph resume": "it starts programs",
    "graph checkpoint": "it is the yes of a person",
    "graph cancel": "it ends programs",
    "index rebuild": "it can start a program, and each save makes the lists anew",
    "index migrate-frontmatter": "once in the life of a memory",
    "plan state-backfill": "once in the life of a memory",
    "features": "its file stays on this computer",
    "bench scorecard": "it measures the engine",
}


class SavingWordsTest(unittest.TestCase):

    def test_each_command_that_saves_is_in_one_of_the_two_lists(self):
        """A new one that is forgotten would save inside of the sandbox, where git does not
        come to its folder nor to the server."""
        saves = set()

        def look(parser, words):
            func = parser._defaults.get("func")
            if func and aftercommand._saves(func):
                saves.add(" ".join(words))
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    for word, below in action.choices.items():
                        look(below, words + [word])
        with mock.patch.dict(os.environ, AGENTWARE_KB_AUTOCOMMIT="1"):
            look(cli.build_parser(), [])
        outside = {w.partition(" ")[2] for w in harnessopts.SAVING_WORDS}
        self.assertEqual(saves - outside, set(STAY_INSIDE))
        self.assertFalse(outside & set(STAY_INSIDE))

    def test_only_words_that_save_or_look_up(self):
        """Never a program by its path, and none of these: they reach other people or
        change the lock itself."""
        for word in harnessopts.SAVING_WORDS:
            self.assertRegex(word, r"\A(agentware|memfor) [a-z -]+\Z")
        for word in ("plan e2e", "plan approve", "kb-git", "team", "setup", "config"):
            self.assertFalse([w for w in harnessopts.SAVING_WORDS
                              if w.partition(" ")[2].startswith(word)], word)


if __name__ == "__main__":
    unittest.main()
