"""The shell side of a session: `scripts/aw-knowledge-dir`, the hooks and the loop.

They have to say what `config.resolve_knowledge_dir()` says: the same folder, or the same
refusal. Nobody would notice a difference: a hook would log into another memory than the
one in which the chat works. After a refusal no hook writes a file, not even into the
engine, and no run begins.
"""

from tests._paths import REPO_ROOT, link_folder
from tests.integration._twin_support import BASH
from tests.integration.test_session_lookup import CHAT, CLI, OLD, LookupTestCase
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import startrecord

import json
import os
import sys
import threading
import unittest
from unittest import mock

import agentware_lib.core.config as config
import agentware_lib.core.livingprocs as livingprocs
import agentware_lib.core.teamid as teamid

RESOLVER = os.path.join(REPO_ROOT, "scripts", "aw-knowledge-dir").replace("\\", "/")
HOOKS = os.path.join(REPO_ROOT, "scripts", "hooks").replace("\\", "/")
ALL_HOOKS = ("log-prompt.sh", "log-tool.sh", "log-stop.sh", "log-subagent.sh",
             "retrieval-state.sh", "session-start.sh")


class ShellTestCase(LookupTestCase):

    def python(self, env):
        """(exit code, folder, refusal) of the lookup in Python."""
        here = os.getcwd()
        os.chdir(self.shop)
        try:
            with mock.patch.dict(os.environ, env):
                found = config.resolve_knowledge_dir()
        except startrecord.Refused as refused:
            return 125, "", str(refused)
        finally:
            os.chdir(here)
        return (0, found, "") if found else (1, "", "")

    def both(self, want, **env):
        """Bash and Python say `want`: the folder, None, or a part of the refusal. No file
        changes. Returns what they say."""
        before = self.everything()
        code, folder, refusal = self.python(env)
        done, out, said = self.run_it([BASH, RESOLVER], env)
        self.assertEqual((done, out), (code, folder.replace(os.sep, "/") + "\n" * bool(folder)),
                         said + refusal)
        self.assertEqual(said.split(), refusal.split())
        self.assertEqual(self.everything(), before)
        if want is not Ellipsis:
            if code == 125:
                self.assertIn(want, refusal)
            else:
                self.assertEqual(folder or None, want)
        return code, folder, refusal

    @staticmethod
    def repo_local():
        """The logs of somebody who has no memory yet."""
        return [(at, os.path.getsize(os.path.join(at, name))) for at, _, names in os.walk(
            os.path.join(REPO_ROOT, ".agentware-logs")) for name in sorted(names)]


# --- bash and Python -------------------------------------------------------------------
class TwinLookupTest(ShellTestCase):
    """R8 for the lookup."""

    def test_every_case_of_the_model(self):
        """The variables, the settings and the session of each case; what was typed in it
        belongs to its command, and a lookup hears nothing of that."""
        seen, codes = set(), set()
        for name, world, state, _line, env, _want in cases.JUDGED:
            key = (world, state, tuple(sorted(env.items())))
            if key in seen:
                continue
            seen.add(key)
            with self.subTest(case=name):
                self.tearDown()
                self.doCleanups()
                super().setUp()
                self.world(world)
                inside = {} if state == cases.NONE else self.session(state)
                env = {k: v.replace("{tmp}", self.tmp) for k, v in env.items()}
                codes.add(self.both(..., **dict(inside, **env))[0])
        self.assertEqual(codes, {0, 125} | ({1} & codes))
        self.assertGreater(len(seen), 25)

    def test_a_plain_terminal(self):
        notes = self.folder("odd 'na\"me' $(touch x)" if os.name != "nt" else "odd $(x) 'n'")
        self.write(os.path.join(notes, "learnings", "one.md"), "x")
        self.both(self.memory("memories", "personal"))
        self.both(self.memory("work", "ops"), MEMFOR_TEAM="ops")
        self.both(self.memory("client", "ui"), MEMFOR_REPO="client")
        self.both(notes, **{OLD[0]: notes})
        self.both("no team", MEMFOR_TEAM="opz")
        self.both("there is no memory at", **{OLD[0]: notes + "x"})

    def test_a_session(self):
        inside = self.session(cases.ALIVE)
        self.both(self.memory("work", "ops"), **inside)
        self.both("belongs to ops", **dict(inside, AGENTWARE_TEAM="ui"))
        self.both("lost its start record", MEMFOR_START=inside["MEMFOR_START"] + "x")
        self.both("lost its start record")
        self.both("lost its start record",
                  **{OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"), OLD[2]: "ui"})
        self.new_terminal()
        self.both("a session that has ended", **self.session(cases.ENDED))

    def test_a_chat_without_its_record(self):
        startrecord.note_chat(CHAT, startrecord.read(self.session(cases.ALIVE)["MEMFOR_START"]))
        self.new_terminal()
        self.both(self.memory("memories", "personal"))
        self.both("lost its start record", CLAUDE_CODE_SESSION_ID=CHAT)

    def test_what_began_before_the_record_goes_on(self):
        ui = self.memory("work", "ui")
        self.both(ui, AGENTWARE_ORIGIN="loop", **{OLD[0]: ui})
        self.both(ui, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=CHAT, **{OLD[0]: ui})

    def test_a_memory_that_has_moved(self):
        """The old folder stays as a backup, and nobody works in it by mistake."""
        old = self.folder("notes")
        self.write(os.path.join(old, "learnings", "one.md"), "x")
        data = json.loads(self.read(os.path.join(startrecord.home(), "settings.json")))
        data["repositories"]["memories"]["moved_from"] = [old]
        self.settings(**data)
        for more in ({}, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": CHAT}):
            self.both("moved", **dict(more, **{OLD[0]: old}))

    def test_nobody_has_set_up_anything(self):
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        self.both(None)
        notes = self.folder("notes")
        self.both(notes, **{OLD[0]: notes})
        self.both("nothing is set up", MEMFOR_TEAM="ops")

    def test_records_without_settings(self):
        """The settings are gone, and a session lives on: its programs are still inside."""
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        inside = self.session(cases.ALIVE)
        self.both(self.memory("work", "ops"), **inside)
        self.both("lost its start record")
        self.both("lost its start record", **{OLD[0]: self.memory("work", "ui")})
        self.new_terminal()
        self.assertTrue(os.path.isdir(startrecord.starts()))
        self.both(None)
        self.both(self.shop, **{OLD[0]: self.shop})

    def test_without_python_the_answer_is_no(self):
        words, env = [BASH, "-c", 'command() { return 1; }; . "$0"', RESOLVER], {}
        if os.name == "nt":
            words, env = [BASH, RESOLVER], {"AW_PYTHON_MISSING": "1", "AW_PYTHON": ""}
        code, out, said = self.run_it(words, env)
        self.assertEqual((code, out), (125, ""), said)
        self.assertIn("Python 3 does not start here", said)


# --- the hooks ----------------------------------------------------------------------------
class HookTest(ShellTestCase):

    def hook(self, name, env, **event):
        """`source` always stands there when a chat begins: without it nobody knows whether
        the chat is an older one, and with two teams it would not see the page."""
        event = dict({"session_id": CHAT, "source": "startup", "prompt": "marker",
                      "tool_name": "Bash",
                      "tool_input": {"command": "agentware recall x"},
                      "transcript_path": self.write(os.path.join(self.shop, "t.jsonl"),
                                                    "{}\n"), "cwd": self.shop}, **event)
        code, out, said = self.run_it([BASH, HOOKS + "/" + name], env,
                                      json.dumps(event).encode())
        self.assertEqual(code, 0, said)
        return out

    def stream(self, env):
        """What the loop pipes the events of Codex through."""
        code, _out, said = self.run_it(
            [sys.executable, os.path.join(HOOKS, "codex-stream.py")], env,
            b'{"type": "item.completed", "item": {"type": "command_execution"}}\n')
        self.assertEqual(code, 0, said)

    def test_after_a_refusal_no_hook_writes_anything_anywhere(self):
        inside = self.session(cases.ALIVE)
        self.write(os.path.join(self.shop, "t.jsonl"), "{}\n")
        engine, before = self.repo_local(), self.everything()
        for env in (dict(inside, AGENTWARE_KNOWLEDGE_DIR=self.memory("work", "ui")),
                    dict(inside, MEMFOR_START=inside["MEMFOR_START"] + "x"), {}):
            for name in ALL_HOOKS:
                with self.subTest(hook=name, env=env):
                    said = self.hook(name, env)
                    self.assertEqual(self.everything(), before)
                    if name == "session-start.sh":
                        self.assertIn("AGENTWARE_STATUS: refused", said)
                        self.assertIn("memfor: ", said)
                        self.assertNotIn("FIRST_RUN", said)
            with self.subTest(hook="codex-stream.py", env=env):
                self.stream(env)
                self.assertEqual(self.everything(), before)
        self.assertEqual(self.repo_local(), engine)

    def test_a_chat_in_the_background_waits_for_the_gate(self):
        """Claude Code opens it in a process of its own and runs both hooks side by side:
        this one asked before the gate had noted that process. The chat then began without
        its memory and told the person "refused", without a reason."""
        self.ready(self.memory("work", "ops"))
        began = livingprocs.processes()[os.getpid()].began
        for noted in (True, False):
            with self.subTest(noted=noted):
                inside = self.session(cases.ALIVE, pid=Session(self).pid)
                record = startrecord.read(inside["MEMFOR_START"])
                gate = threading.Timer(1.5, startrecord.add_living, (
                    record, os.getpid(), began))
                if noted:
                    gate.start()
                    self.addCleanup(gate.join)
                said = self.hook("session-start.sh", inside)
                self.assertEqual("STATUS: initialized" in said, noted, said)
                self.assertEqual("STATUS: refused \\u2014 memfor: this terminal belongs to "
                                 "another session that is still open" in json.dumps(
                                     json.loads(said)), not noted, said)

    def test_a_chat_from_before_is_told_once_how_to_start_anew(self):
        """M17: to the person, not to the model, and only at the start of the chat."""
        ops = self.ready(self.memory("work", "ops"))
        old = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": CHAT, OLD[0]: ops}
        said = json.loads(self.hook("session-start.sh", old))
        self.assertIn("old start. Notes go to %s. New start:  " % ops, said["systemMessage"])
        self.assertTrue(said["systemMessage"].endswith(" --team ops"), said["systemMessage"])
        context = said["hookSpecificOutput"]["additionalContext"]
        self.assertIn("AGENTWARE_STATUS: initialized", context)
        self.assertNotIn("old start", context)
        self.assertNotIn("old start", self.hook("log-prompt.sh", old))
        self.assertNotIn("systemMessage", self.hook(
            "session-start.sh", dict(old, AGENTWARE_ORIGIN="loop-exec")))
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        self.assertNotIn("systemMessage", self.hook("session-start.sh", old))

    def test_a_chat_makes_no_second_memory_beside_the_one_that_is_set_up(self):
        """A chat that memfor did not open, and nothing of before leads it to a memory. It
        was FIRST_RUN: the chat made another memory, and the later notes went there. A person
        in a terminal may make one, and where nothing is set up all is as before."""
        second = os.path.join(self.tmp, "second")
        init = [sys.executable, CLI, "init", "--knowledge-dir", second]
        learn = [sys.executable, CLI, "learn", "--topic", "t", "--summary", "s", "--tags", "a",
                 "--content", "c"]
        for mark in ({"CLAUDECODE": "1"}, {"CODEX_THREAD_ID": CHAT}):
            context = json.loads(self.hook("session-start.sh", mark))[
                "hookSpecificOutput"]["additionalContext"]
            self.assertIn("AGENTWARE_STATUS: refused", context)
            self.assertIn("your memory is set up, at ", context)
            self.assertIn("In a terminal:  ", context)
            self.assertNotIn("FIRST_RUN", context)
            before = self.everything()
            for words, end in ((init + ["--force"], "changed"), (learn, "saved")):
                code, _, said = self.run_it(words, mark)
                self.assertEqual(code, 125, said)
                self.assertIn("your memory is set up, at ", said)
                self.assertIn("Nothing was %s." % end, said)
            self.assertEqual(self.everything(), before)
        code, _, said = self.run_it(init)
        self.assertEqual(code, 0, said)
        self.assertTrue(os.path.isfile(os.path.join(second, "index.json")))

    def test_where_nothing_is_set_up_a_chat_is_sent_into_the_onboarding(self):
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        mark, second = {"CLAUDECODE": "1"}, os.path.join(self.tmp, "second")
        self.assertIn("FIRST_RUN", self.hook("session-start.sh", mark))
        code, _, said = self.run_it([sys.executable, CLI, "init", "--knowledge-dir", second],
                                    mark)
        self.assertEqual(code, 0, said)
        self.assertTrue(os.path.isfile(os.path.join(second, "index.json")))

    def test_on_windows_a_chat_hears_how_a_text_is_saved(self):
        """There the model types into PowerShell, which starts our .cmd files. Any other
        chat hears what it did before, and a refused one that it is refused."""
        ops, line = self.ready(self.memory("work", "ops")), "agentware learn --args-file FILE"
        said = self.hook("session-start.sh", {OLD[0]: ops, "OSTYPE": "cygwin"})
        self.assertIn("STATUS: initialized", said)
        self.assertNotIn(line, said)
        inside = self.session(cases.ALIVE)      # from now on we are the program of a chat
        gone = dict(inside, MEMFOR_START=inside["MEMFOR_START"] + "x")
        for system, env in (("cygwin", inside), ("cygwin", gone), ("linux-gnu", inside)):
            if os.name == "nt" and system != "cygwin":
                continue
            with self.subTest(system=system, env=env):
                said = self.hook("session-start.sh", dict(env, OSTYPE=system))
                self.assertEqual("STATUS: initialized" in said, env is inside, said)
                self.assertEqual(line in said, env is inside and system == "cygwin", said)

    def test_with_one_memory_the_page_comes_whatever_the_event_holds(self):
        """An older Claude Code names no `source`, and its chats can have another number."""
        ops, place = self.ready(self.memory("work", "ops")), startrecord.home()
        self.write(os.path.join(ops, "MAIN.md"), "the page of ops\n")
        inside = self.session(cases.ALIVE)
        with open(os.path.join(place, "settings.json"), encoding="utf-8") as f:
            data = json.load(f)
        row = data["repositories"]["work"]
        row["teams"] = {n: t for n, t in row["teams"].items() if t == "ops"}
        data["repositories"] = {"work": row}
        self.write(os.path.join(place, "settings.json"), json.dumps(data))
        teams = os.path.dirname(ops)
        for other in set(os.listdir(teams)) - {"ops"}:
            os.rename(os.path.join(teams, other), os.path.join(self.shop, other))
        self.assertIn("the page of ops", self.hook(
            "session-start.sh", inside, source="", session_id="s1"))

    def test_a_page_that_leads_into_another_memory_is_not_shown(self):
        """A pull can bring a link. The start of a chat shows three files of the memory."""
        ops, ui = (self.ready(self.memory("work", team)) for team in ("ops", "ui"))
        for memory, word in ((ui, "a word that only ui knows"), (ops, "a word of ops")):
            for name in ("skills/index.md", "profiles/a.miller.md"):
                self.write(os.path.join(memory, name), "- %s\n" % word)
        self.write(os.path.join(ops, "MAIN.md"), "the page of ops\n")
        inside = self.session(cases.ALIVE)
        said = self.hook("session-start.sh", inside)
        self.assertEqual((said.count("a word of ops"), said.count("the page of ops")), (2, 1))
        for name in ("skills", "profiles"):
            os.rename(os.path.join(ops, name), os.path.join(self.shop, name))
            link_folder(os.path.join(ui, name), os.path.join(ops, name))
        said = self.hook("session-start.sh", inside)
        self.assertNotIn("only ui knows", said)
        self.assertEqual(said.count("leads into another memory, so it is not shown"), 2, said)
        self.assertIn("the page of ops", said)
        if os.name != "nt":     # there a link to one file needs rights
            self.write(os.path.join(ui, "MAIN.md"), "a word that only ui knows\n")
            os.remove(os.path.join(ops, "MAIN.md"))
            os.symlink(os.path.join(ui, "MAIN.md"), os.path.join(ops, "MAIN.md"))
            said = self.hook("session-start.sh", inside)
            self.assertNotIn("only ui knows", said)
            self.assertEqual(said.count("so it is not shown"), 3, said)

    def test_a_session_logs_for_its_own_team(self):
        """Not for the default, and not where a variable of the shell pointed before. The
        log lies in the private files of the team, and no memory gets a byte."""
        for team in ("ops", "ui"):
            self.ready(self.memory("work", team))
        self.ready(self.memory("memories", "personal"))
        chat = Session(self)
        inside = self.session(cases.ALIVE, pid=chat.pid)
        ops = self.memory("work", "ops")
        memories = [ops, self.memory("work", "ui"), self.memory("memories", "personal")]
        self.write(os.path.join(self.shop, "t.jsonl"), "{}\n")
        before = {p: d for p, d in self.everything().items()
                  if any(p.startswith(memory) for memory in memories)}
        event = json.dumps({"session_id": CHAT, "prompt": "marker", "cwd": self.shop})
        said = chat.run(
            "import subprocess\nsys.stdout.write(subprocess.run(%r, input=%r, stdout="
            "subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode())"
            % ([BASH, HOOKS + "/log-prompt.sh"], event.encode()), inside)
        private = os.path.join(startrecord.home(), "private")
        self.assertEqual(os.listdir(private), [teamid.read(ops)], said)
        self.assertIn(b"marker", self.read(os.path.join(
            private, teamid.read(ops), "logs", "prompts.log")), said)
        self.assertEqual({p: d for p, d in self.everything().items()
                          if any(p.startswith(memory) for memory in memories)}, before)


# --- the loop -----------------------------------------------------------------------------
class LoopTest(ShellTestCase):

    def test_a_loop_does_not_begin_after_a_refusal(self):
        code, out, said = self.run_it(
            [BASH, "-c", 'cd "$1"; LOOP_LIB_DIR=$1/scripts/loop; usage() { :; }; set -- x; '
             '. scripts/loop/args.sh; echo ran', "loop", REPO_ROOT.replace("\\", "/")],
            {"MEMFOR_TEAM": "opz"})
        self.assertEqual(code, 125, out + said)
        self.assertIn("memfor: ", said)
        self.assertNotIn("ran", out)


if __name__ == "__main__":
    unittest.main()
