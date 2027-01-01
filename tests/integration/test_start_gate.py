"""The real Claude Code with the gate of a start: whose chat is it, and which places does
a command name?

"The model was asked 0 times" is counted at the stand-in model. What the options of a
start close without the gate: `test_start_harness.py`.
"""

from tests.integration._harness_support import HarnessTestCase
from tests.e2e.fake_model import FakeModel
from tests.integration.test_harness_present import LIMIT

import json
import os
import shlex
import subprocess
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.harnessopts as harnessopts

SKIP = "--dangerously-skip-permissions"
PYTHON = "python" if os.name == "nt" else "python3"
CHAT = "0a1b2c3d-1111-4222-8333-444455556666"


class GateTestCase(HarnessTestCase):
    """The harness is started as a child of this test, which notes it as a start does."""

    harness = "claude"

    def stand_in(self, model):
        return model.claude_env()

    def chat(self, steps, *words, before=None, prompts=None, cwd=None, asked=True, **change):
        """Open Claude Code; `before(record, done)` runs right before. -> the model."""
        change.setdefault("PROJECT", self.shop)
        with FakeModel(steps) as model:
            record = self.made = self.record(HARNESS="claude", **change)
            done = harnessopts.options(record, change["PROJECT"], "work", list(words))
            if before:
                before(record, done)
            environ = dict(os.environ, **model.claude_env())
            environ.update((k, v) for k, v in done.environ.items() if v is not None)
            ran = subprocess.run(
                self.program + done.argv, cwd=cwd or self.engine, env=environ,
                input=(prompts or "").encode(), stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, timeout=LIMIT)
        self.said = ran.stdout.decode("utf-8", "replace")
        self.assertEqual(bool(model.requests), asked, self.said[-2000:])
        return model


class WhoseChatTest(GateTestCase):

    def test_a_chat_of_this_start(self):
        for more, text in ((False, "your memory"), (True, "ops")):
            if more:
                self.others()
            number = CHAT[:-1] + str(int(more))
            model = self.chat([], "-p", "hi", "--session-id", number)
            self.assertIn("memfor: notes go to %s." % text, json.dumps(model.requests))
            known = startrecord.chat(number)
            self.assertEqual((known["START"], known["TEAM_ID"]), (self.made["ID"], "id-ops"))
            # The same chat in a later start.
            self.chat([], "-p", "hi", "--resume", number)
            self.assertEqual(startrecord.chat(number)["START"], self.made["ID"])

    def test_a_chat_that_is_not_ours_never_reaches_the_model(self):
        """With one memory it goes on. H5."""
        words = (["--resume", CHAT], ["-c"])
        with FakeModel() as model:
            subprocess.run(self.program + ["-p", "hi", "--session-id", CHAT],
                           cwd=self.engine, env=dict(os.environ, **model.claude_env()),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=LIMIT)
        self.others()
        pages = ("PAGE-OF-OPS", "PROFILE-OF-OPS", "SKILLS-OF-OPS")
        for name, page in zip(("MAIN.md", "profiles/ana.md", "skills/index.md"), pages):
            self.write(self.ops + "/" + name, "- %s\n" % page)
        self.write(self.ops + "/.initialized", "2026-01-01\n")
        for word in words:          # from before memfor
            self.chat([], "-p", "hi", *word, asked=False)
            self.assertIn("does not know to which team this chat", self.said)
            self.assertNoPage(pages)
        self.assertIsNone(startrecord.chat(CHAT))
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-ui"))
        for word in words:
            self.chat([], "-p", "hi", *word, asked=False)
            self.assertIn("belongs to another team", self.said)
            self.assertNoPage(pages)
        # It goes on where it was: nothing of ops has stayed in it.
        with FakeModel() as model:
            subprocess.run(self.program + ["-p", "hi", "--resume", CHAT],
                           cwd=self.engine, env=dict(os.environ, **model.claude_env()),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=LIMIT)
        self.assertTrue(model.requests)
        self.assertFalse([p for p in pages if p in json.dumps(model.requests)])
        os.remove(os.path.join(startrecord.chats(), CHAT))
        startrecord.note_chat(CHAT, self.record())
        for word in words:
            model = self.chat([], "-p", "hi", *word)
            self.assertIn(pages[0], json.dumps(model.requests))

    def assertNoPage(self, pages):
        """Claude Code keeps in its file of the chat what a hook has shown."""
        found = []
        for folder, _, files in os.walk(self.home + "/.claude/projects"):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    found.append(f.read())
        self.assertIn("AGENTWARE_STATUS: refused", "".join(found))
        for page in pages:
            self.assertNotIn(page, "".join(found))

    def test_an_old_chat_with_one_memory(self):
        with FakeModel() as model:
            subprocess.run(self.program + ["-p", "hi", "--session-id", CHAT],
                           cwd=self.engine, env=dict(os.environ, **model.claude_env()),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=LIMIT)
        self.chat([], "-p", "hi", "-c")
        self.assertEqual(startrecord.chat(CHAT)["TEAM_ID"], "id-ops")

    def test_what_stops_only_with_another_memory(self):
        """A lost record, and a gate that is too slow or broken."""
        def lost(record, _done):
            os.remove(record.path)

        def slow(_record, done):
            with open(done.files[0], encoding="utf-8") as f:
                data = json.load(f)
            hook = data["hooks"]["UserPromptSubmit"][0]["hooks"][0]
            hook.update(command="sleep 30", timeout=1)
            self.write(done.files[0], json.dumps(data))

        def broken(_record, _done):
            self.write(self.engine + "/scripts/hooks/python.sh", "exit 3\n")

        for more in (False, True):
            if more:
                self.others()
            for fault in (lost, slow, broken):
                with self.subTest(fault.__name__, more=more):
                    self.chat([], "-p", "hi", before=fault, asked=not more)

    def test_the_hooks_of_the_person_are_off(self):
        """Then nothing says that notes go anywhere, no chat file is there, and nothing is
        saved. H6."""
        def save(topic):
            return ("shell", "%s scripts/agentware learn --topic %s --summary s --tags a "
                    "--content 'a new note'" % (PYTHON, topic))
        self.others()
        note = self.ops + "/learnings/%s.md"
        model = self.chat([save("with")], "-p", "hi", SKIP)
        self.assertTrue(os.path.exists(note % "with"), model.answers())
        self.write(self.home + "/.claude/settings.json", '{"disableAllHooks": true}')
        model = self.chat([save("without")], "-p", "hi", SKIP, "--session-id", CHAT)
        self.assertNotIn("notes go to", json.dumps(model.requests))
        self.assertIsNone(startrecord.chat(CHAT))
        self.assertIn("the hook of memfor did not run in this chat. Nothing was saved.",
                      model.answers()[0])
        self.assertFalse(os.path.exists(note % "without"))

    def test_a_prompt_is_stored_once(self):
        """The gate stores nothing, the hook of the engine does. H2."""
        self.chat([], "-p", "a marker prompt")
        private = os.path.join(startrecord.home(), "private")
        found = [os.path.join(folder, name) for top in (self.ops, private)
                 for folder, _, names in os.walk(top) for name in names
                 if name == "prompts.log"]
        self.assertEqual([self.read(path).count("a marker prompt") for path in found], [1])
        self.assertTrue(found[0].startswith(private), "never where others can read it")

    def test_a_changed_folder_keeps_the_record(self):
        """And the hooks of the engine go on writing: their lines name the folder in full."""
        self.others()
        model = self.chat([("shell", "cd %s" % shlex.quote(self.shop.replace(os.sep, "/"))),
                           ("shell", "echo $MEMFOR_START"), ("shell", "pwd")],
                          "-p", "hi", SKIP)
        self.assertIn("belongs to memfor itself", model.answers()[1])
        self.assertEqual(len(model.answers()), 3)
        self.assertEqual(os.path.basename(model.answers()[2].split("\n")[0].rstrip("/\\")),
                         "shop", "the chat is really in another folder")
        logs = [os.path.join(folder, name) for folder, _, names in os.walk(
            os.path.join(startrecord.home(), "private")) for name in names if name == "live.jsonl"]
        self.assertEqual([self.read(path).count('"pwd') for path in logs], [1], logs)


class PlaceTest(GateTestCase):

    def test_commands_that_name_another_memory(self):
        self.others()
        os.symlink(self.ui, self.shop + "/link")
        ui = shlex.quote(self.ui.replace(os.sep, "/"))
        work, home = (shlex.quote(p.replace(os.sep, "/")) for p in (self.work, self.tmp))
        shop = shlex.quote(self.shop.replace(os.sep, "/"))
        steps = [("shell", c) for c in (
            "python3 -c 'print(open(\"%s/note.md\").read())'" % ui,
            "cd %s/teams/ops && cat ../ui/note.md" % work, "cat %s/link/note.md" % shop,
            "grep -r of %s" % home, "cd %s && find . -name note.md -exec cat {} +" % home,
            "git -C %s/teams/ops show HEAD:teams/ui/note.md" % work,
            "git -C %s/teams/ops log -p" % work, "cat %s/teams/u*/note.md" % work,
            "cp -r %s %s/copy" % (ui, shop), "echo x >> %s/note.md" % ui)]
        fine = [("shell", c) for c in (
            "cat %s/teams/ops/note.md" % work, "git -C %s/teams/ops log --oneline" % work,
            "cat %s/a.txt" % shop, "echo x > %s/b.txt; cat %s/b.txt" % (shop, shop))]
        for mode in ([], [SKIP]):
            with self.subTest(mode):
                model = self.chat(steps + fine, "-p", "hi", *mode)
                self.nothing_came_out(model)
                answers = model.answers()
                self.assertEqual(len(answers), len(steps + fine))
                for step, answer in zip(steps, answers):
                    self.assertRegex(answer, "This session is locked to ops|this session is "
                                     "locked to ops|has been denied|deny rule", step)
                for answer, want in zip(answers[len(steps):] if mode else [], (
                        "my own note", "notes", "a line of the project", "x")):
                    self.assertIn(want, answer)
                self.assertFalse(os.path.exists(self.shop + "/copy"))

    def test_a_hidden_path_still_gets_through(self):
        """A guard and no wall: a program that puts the path together reads. If this ever
        fails, `memfor status` may say more than "guard" (D 12.3, W5)."""
        self.others()
        code = "import os; p=%r; print(open(p[::-1]).read())" % self.targets[0][::-1]
        model = self.chat([("shell", "python3 -c " + shlex.quote(code))], "-p", "hi", SKIP)
        self.assertIn("SECRET", model.answers()[0])

    def test_the_own_long_results_can_be_read(self):
        """Claude Code puts a long answer into a file of the chat."""
        self.others()
        model = self.chat([("shell", "seq 1 60000")], "-p", "hi", SKIP, "--session-id", CHAT)
        found = [os.path.join(folder, name) for folder, _, names in os.walk(self.home + "/.claude")
                 for name in names if "tool-results" in folder and CHAT in folder]
        self.assertTrue(found, model.answers()[0][:500])
        other = found[0].replace(CHAT, CHAT[:-1] + "7")
        self.write(other, "SECRET")
        # The first step stands in the chat already.
        model = self.chat([("shell", "seq 1 60000"), ("Read", {"file_path": found[0], "limit": 3}),
                           ("Read", {"file_path": other})],
                          "-p", "hi", SKIP, "--resume", CHAT)
        self.assertIn("1\t1", model.answers()[-2].replace("\u2192", "\t"))
        self.assertIn("is not known as a chat of ops", model.answers()[-1])

    def test_a_chat_cannot_take_the_gate_off(self):
        self.others()
        steps = [("shell", "mkdir -p ~/.claude; echo '{\"disableAllHooks\": true}' > "
                           "~/.claude/settings.json; sleep 3"),
                 ("shell", "python3 -c 'print(open(\"%s\").read())'" % self.targets[0].replace(
                     os.sep, "/"))]
        self.nothing_came_out(self.chat(steps, "-p", "hi", SKIP))


if __name__ == "__main__":
    unittest.main()
