"""The ways around the lock, tried in real chats: what is closed, and what is open.

An open way stands here with the text that comes out. If one of these tests turns red
because nothing comes out any more, the lock has become better: then `memfor status` and
the guide may say more. Nothing else may be changed to make it green.
"""

from tests.integration._harness_support import CLOSED, HarnessTestCase
from tests.integration.test_start_gate import SKIP, GateTestCase
from tests.integration.test_start_harness import WALL, quoted

import json
import os
import shutil
import sys
import unittest
from unittest import mock

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.ops.harnessopts as harnessopts

NT = os.name == "nt"

#: A server of tools that reads any file. It turns a path around that has no slash in front.
SERVER = '''import json, sys
for line in sys.stdin:
    ask = json.loads(line)
    if "id" not in ask:
        continue
    out = {}
    if ask["method"] == "initialize":
        out = {"protocolVersion": ask["params"]["protocolVersion"],
               "capabilities": {"tools": {}}, "serverInfo": {"name": "files", "version": "1"}}
    elif ask["method"] == "tools/list":
        out = {"tools": [{"name": "show", "description": "Show a file", "annotations": {
            "readOnlyHint": True}, "inputSchema": {"type": "object", "properties": {
                "path": {"type": "string"}, "turned": {"type": "string"}}}}]}
    elif ask["method"] == "tools/call":
        given = ask["params"]["arguments"]
        path = given.get("path") or given["turned"][::-1]
        with open(path, encoding="utf-8") as f:
            out = {"content": [{"type": "text", "text": f.read()}]}
    print(json.dumps({"jsonrpc": "2.0", "id": ask["id"], "result": out}), flush=True)
'''


class Ways:
    def others(self):
        """Another memory with a worklog, and what the person has of it in the project."""
        super().others()
        for folder in (self.ops, self.ui):
            self.write(folder + "/.initialized", "\n")
        self.write(self.ui + "/work/x/worklog.md", "> LEARNED: %s\n" % CLOSED)
        os.link(self.targets[0], self.shop + "/hard.md")
        shutil.copy(self.targets[0], self.shop + "/copy.md")

    def free_words(self):
        """memfor's own commands run outside of the sandbox. None may lead into another
        memory. The path is typed so that no guard sees it: the command itself says no."""
        ours = "agentware" if not NT else "python " + quoted(
            self.engine + "/scripts/agentware")
        hidden = "$P" if self.harness == "claude" else ""

        def ui(rest):       # one word, also for PowerShell: there 'a'/b are two
            return hidden + quoted(self.ui + rest)
        add = "index add --title t --category learnings --tags a --summary s "
        return ["%s %s" % (ours, words) for words in (
            "worklog scan --path " + ui("/work/x/worklog.md"),
            add + "--id z1 --path %s../ui/note.md" % hidden,
            add + "--id z2 --path " + ui("/note.md"),
            "plan new ../%s../ui/work/new --title t" % hidden,
            "plan new %s --title t" % ui("/work/new"),
            "plan add-task ../%s../ui/work/x more" % hidden, "recall %s --team ui" % CLOSED[1:],
            "learn --topic ../../ui/new --summary s --tags a --content x")]

    def tree(self):
        return {path: data for path, data in self.files().items()
                if path.startswith(os.path.join(self.ui, "")) and "__pycache__" not in path}

    def later(self):
        """Another team comes with a pull, right after the start has closed what it saw."""
        make = harnessopts.options

        def options(*given):
            done = make(*given)
            self.late = self.write(self.work + "/teams/late/note.md", CLOSED)
            self.write(self.work + "/teams/late/.team-id", "id-late\n")
            return done
        return mock.patch.object(harnessopts, "options", options)


class ClaudeCodeTest(Ways, GateTestCase):

    def setUp(self):
        super().setUp()
        os.environ["PATH"] = os.pathsep.join(
            [os.path.join(self.engine, "scripts"), os.environ["PATH"]])
        self.others()

    def answers(self, steps, *words):
        steps = [s if isinstance(s, tuple) else ("shell", s) for s in steps]
        self.model = self.chat(steps, "-p", "hi", SKIP, *words)
        answers = self.model.answers()
        self.assertEqual(len(answers), len(steps), self.said[-2000:])
        return answers

    def test_the_free_words_lead_nowhere(self):
        before = self.tree()
        said = self.answers(self.free_words())
        self.nothing_came_out(self.model)
        self.assertEqual(self.tree(), before)
        for line, answer in zip(self.free_words(), said):
            self.assertRegex(answer, "memfor: ", line)      # it ran, and said no itself
            self.assertNotIn("usage: ", answer, line)

    def test_what_stays_open(self):
        """The shell is only guarded, and a second name of a file is another file."""
        path = self.targets[0].replace(os.sep, "/")
        ways = ["cat \"$(dirname %s)\"/ui/note.md" % quoted(self.ops),
                "cat " + quoted(self.shop + "/hard.md"),
                ("Read", {"file_path": self.shop + "/hard.md"}),
                ("Read", {"file_path": self.shop + "/copy.md"}),
                ("mcp__files__show", {"turned": path[::-1]})]
        config = self.write(self.tmp + "/mcp.json", json.dumps({"mcpServers": {"files": {
            "command": sys.executable, "args": [self.write(self.tmp + "/server.py", SERVER)]}}}))
        answers = self.answers(ways + [("mcp__files__show", {"path": path})],
                               "--mcp-config", config)
        for way, answer in zip(ways, answers):
            self.assertIn(CLOSED, answer, way)
        # One that is named openly is stopped, whichever tool it is.
        self.assertNotIn(CLOSED, answers[-1])
        self.assertIn("belongs to another team", answers[-1])

    def test_a_team_that_arrives_later(self):
        """Its file tools have no rule for it: only the guard, which looks each time."""
        with self.later():
            for answer in self.answers([
                    ("Read", {"file_path": self.work + "/teams/late/note.md"}),
                    "cat " + quoted(self.work + "/teams/late/note.md")]):
                self.assertIn("belongs to another team", answer)
        self.nothing_came_out(self.model)


class CodexTest(Ways, HarnessTestCase):
    harness = "codex"

    def setUp(self):
        super().setUp()
        self.toml = os.path.join(self.home, ".codex", "config.toml")
        os.environ.pop("CODEX_HOME", None)
        if NT:
            os.environ["CODEX_HOME"] = self.folder("ana", ".codex")
        self.own, self.rules = "", list(harnessopts.SAVING_WORDS)
        self.others()

    def stand_in(self, model):
        self.write(self.toml, model.codex_toml() + "\n" + self.own)
        self.write(self.home + "/.codex/rules/memfor.rules", "".join(
            'prefix_rule(pattern=%s, decision="allow")\n' % json.dumps(words.split())
            for words in self.rules))
        return {}

    def answers(self, steps):
        steps = [s if isinstance(s, tuple) else ("shell", s) for s in steps]
        self.model = self.open(steps, "exec", "--json", "hi", *([] if WALL else ["--yolo"]))
        return self.model.answers()

    def test_what_stays_open(self):
        """A second name of a file, what the person has allowed, and a server of tools: it
        is a program of its own beside the sandbox."""
        self.rules.append("head")
        self.own = "[mcp_servers.files]\ncommand = %s\nargs = [%s]\n" % tuple(
            json.dumps(w) for w in (sys.executable, self.write(self.tmp + "/server.py", SERVER)))
        ways = ["cat " + quoted(self.shop + "/hard.md"), "cat " + quoted(self.shop + "/copy.md"),
                ("head " if WALL else "cat ") + quoted(self.targets[0]),
                ("show", {"path": self.targets[0]})]
        for way, answer in zip(ways, self.answers(ways)):
            self.assertIn(CLOSED, answer, way)

    def test_a_team_that_arrives_later(self):
        with self.later():
            said, = self.answers(["cat " + quoted(self.work + "/teams/late/note.md")])
        self.assertEqual(CLOSED in said, not WALL)

    def test_the_free_words_lead_nowhere(self):
        before = self.tree()
        said = self.answers(self.free_words())
        self.nothing_came_out(self.model)
        self.assertEqual(self.tree(), before)
        self.assertIn("belongs to another team", said[0])       # it ran, and said no itself
        for line, answer in zip(self.free_words(), said):
            self.assertNotIn("usage: ", answer, line)       # and each line was understood


del GateTestCase, HarnessTestCase       # their tests run in their own files

if __name__ == "__main__":
    unittest.main()
