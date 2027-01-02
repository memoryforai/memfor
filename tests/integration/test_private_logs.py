"""The logs of a session lie in the private files of its team, and no number is lost.

A pushed `.gitignore` or a pushed link publishes logs that lie in the memory. So with a
start record not one byte more is written below the memory; and every report that reads
logs finds the new ones and those of before, or a number would break without a word.
"""

from tests.integration import test_session_lookup as lookup
from tests.integration import test_session_shell as shell
from tests.integration._twin_support import BASH
from tests.integration.test_session_lookup import CHAT, CLI, OLD
from tests.integration.test_session_shell import HOOKS, RESOLVER
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import startrecord

import contextlib
import io
import json
import os
import shutil
import stat
import sys
import unittest
from unittest import mock

import agentware_lib.core.config as config
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.teamid as teamid
import agentware_lib.features.dream as dream
import agentware_lib.features.dreamjournal as dreamjournal
import agentware_lib.features.dreamsched as dreamsched
import agentware_lib.ops.checkupcmd as checkupcmd
import agentware_lib.ops.checkupconfig as checkupconfig
import agentware_lib.ops.checkuphealth as checkuphealth
import agentware_lib.ops.deriveretrieval as deriveretrieval
import agentware_lib.ops.looptrace as looptrace
import agentware_lib.ops.metrics as metrics
import agentware_lib.ops.preferclassify as preferclassify
import agentware_lib.ops.prefercapture as prefercapture
import agentware_lib.ops.prefercmd as prefercmd
import agentware_lib.ops.preferqueue as preferqueue
import agentware_lib.ops.premisecheck as premisecheck
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.saver as saver
import agentware_lib.ops.sessionparse as sessionparse
import agentware_lib.ops.sessionparse.minerscan as minerscan
import agentware_lib.ops.sessionparse.minerstate as minerstate
import agentware_lib.ops.tickcmd as tickcmd
from agentware_dashboard import readruns


class PrivateLogsTestCase(lookup.LookupTestCase):

    def setUp(self):
        super().setUp()
        self.ops = self.ready(self.memory("work", "ops"))
        self.write(os.path.join(self.ops, "MAIN.md"), "# ops\n")
        self.old = os.path.join(self.ops, "logs")
        self.new = os.path.join(startrecord.home(), "private", teamid.read(self.ops), "logs")

    def below(self):
        return {p: d for p, d in self.everything().items()
                if p.startswith(os.path.join(self.tmp, "work"))}

    def turn(self, words, at, tool="agentware recall x"):
        """The lines of a chat of a harness."""
        return "".join(json.dumps(line) + "\n" for line in (
            {"type": "user", "sessionId": "x", "timestamp": at + "00Z",
             "message": {"role": "user", "content": words}},
            {"type": "assistant", "sessionId": "x", "timestamp": at + "05Z",
             "message": {"id": "m" + at, "role": "assistant", "model": "claude-opus-5-6",
                         "content": [{"type": "text", "text": "yes"}],
                         "usage": {"input_tokens": 10, "output_tokens": 5}}}))


class HooksTest(PrivateLogsTestCase, shell.HookTest):
    """What the hooks write, as a chat calls them."""

    # They run in their own file.
    test_after_a_refusal_no_hook_writes_anything_anywhere = None
    test_a_session_logs_for_its_own_team = None

    def log(self, env, chat=CHAT, prompt="From now on please use tabs"):
        path = self.write(os.path.join(self.shop, "t.jsonl"),
                          self.turn(prompt, "2026-12-28T10:00:"))
        for name in ("log-prompt.sh", "log-tool.sh", "retrieval-state.sh", "log-stop.sh"):
            self.hook(name, env, session_id=chat, prompt=prompt, transcript_path=path,
                      tool_response={"success": True, "stdout": "a"})

    def test_a_session_writes_not_one_byte_below_the_memory(self):
        inside = self.session(cases.ALIVE)
        before = self.below()
        self.hook("session-start.sh", inside)
        self.log(inside)
        self.run_it([sys.executable, os.path.join(HOOKS, "codex-stream.py")], inside,
                    b'{"type": "item.completed", "item": {"type": "command_execution"}}\n')
        self.assertEqual(self.below(), before)
        for name in ("prompts.log", "activity.log", "sessions/%s/live.jsonl" % CHAT,
                     "sessions/%s/main.jsonl" % CHAT, ".retrieval-state"):
            self.assertTrue(os.path.exists(os.path.join(self.new, name)), name)
        self.assertEqual(len(os.listdir(os.path.join(self.new, "sessions"))), 2)
        if os.name != "nt":
            folder = self.new
            while os.path.basename(folder) != ".memfor":
                self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700, folder)
                folder = os.path.dirname(folder)

    def test_codex_when_the_resolver_gives_no_answer(self):
        """A session logs nothing then: nobody has said that it may. Without one the
        variable of before still counts."""
        cut = self.write(os.path.join(self.shop, "cut.py"), """
import runpy, subprocess, sys
real = subprocess.run
def run(words, *rest, **more):      # the question to `ps` on macOS goes through
    if any("aw-knowledge-dir" in str(word) for word in words):
        raise OSError("no answer")
    return real(words, *rest, **more)
subprocess.run = run
sys.argv = sys.argv[1:]
sys.path.insert(0, %r)
runpy.run_path(sys.argv[0], run_name="__main__")
""" % HOOKS)
        def stream(env):
            code, _, said = self.run_it(
                [sys.executable, cut, os.path.join(HOOKS, "codex-stream.py")], env,
                b'{"type": "item.completed", "item": {"type": "command_execution"}}\n')
            self.assertEqual(code, 0, said)
        inside, before = self.session(cases.ALIVE), self.everything()
        stream(inside)
        self.assertEqual(self.everything(), before)
        self.new_terminal()
        stream({OLD[0]: self.ops})
        self.assertTrue(os.path.isfile(os.path.join(self.old, "activity.log")))

    def test_without_a_start_as_before(self):
        self.new_terminal()
        self.log({OLD[0]: self.ops})
        self.assertFalse(os.path.exists(self.new))
        self.assertIn(b"use tabs", self.read(os.path.join(self.old, "prompts.log")))
        self.assertTrue(os.path.isfile(os.path.join(self.old, "sessions", CHAT, "main.jsonl")))

    def test_an_older_chat_that_goes_on_here_is_one_chat(self):
        self.new_terminal()
        self.log({OLD[0]: self.ops})
        sub = self.write(os.path.join(self.old, "sessions", CHAT, "subagents", "a.jsonl"),
                         self.turn("sub", "2026-12-28T10:00:"))
        before = self.below()
        self.log(self.session(cases.ALIVE))
        self.assertEqual(self.below(), before)
        dirs = sessionparse.session_dirs(self.ops)
        self.assertEqual([name for name, _ in dirs], [CHAT])
        self.assertEqual(os.path.realpath(dirs[0][1]),
                         os.path.realpath(os.path.join(self.new, "sessions", CHAT)))
        self.assertEqual(len(self.read(os.path.join(dirs[0][1], "live.jsonl")).splitlines()), 2)
        self.assertEqual(self.read(os.path.join(dirs[0][1], "subagents", "a.jsonl")),
                         self.read(sub))
        self.assertEqual(len(sessionparse.collect_sessions(self.ops)), 1)
        self.log(self.session(cases.ALIVE))      # it is copied once, not at each prompt
        self.assertEqual(len(self.read(os.path.join(dirs[0][1], "live.jsonl")).splitlines()), 3)

    def test_bash_and_python_say_one_folder(self):
        def both(want, **env):
            with mock.patch.dict(os.environ, env):
                memory = config.resolve_knowledge_dir()
                self.assertEqual(kblayout.logs_dir(memory), want)
                code, out, said = self.run_it([BASH, RESOLVER, "logs"])
            self.assertEqual((code, out.splitlines()),
                             (0, [w.replace(os.sep, "/") for w in (memory, want)]), said)
        both(self.new, **self.session(cases.ALIVE))
        self.new_terminal()
        notes = self.folder("notes")
        self.write(os.path.join(notes, "learnings", "one.md"), "x")
        both(os.path.join(notes, "logs"), **{OLD[0]: notes})
        both(os.path.join(self.memory("memories", "personal"), "logs"))
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        shutil.rmtree(os.path.join(startrecord.home(), "starts"))
        both(os.path.join(notes, "logs"), **{OLD[0]: notes})   # bash alone

    def test_an_id_of_another_form(self):
        """Bash knows only the ids that memfor makes; for any other it asks Python."""
        for number in ("0123456789abcdef0123", "My_team", "nul"):
            with self.subTest(number=number):
                code, out, said = self.run_it([BASH, "-c", """
                    WANT=logs AW_WINDOWS=
                    SCRIPT_DIR=${1%/*} AW_RECORD_TEAM_ID=$2
                    aw_native() { printf %s "$1"; }
                    aw_slashes() { printf %s "$1"; }
                    aw_ask_python() { printf 'memory\\nasked'; }
                    eval "$(sed -n '/^aw_private_logs()/,/^}/p' "$1")"
                    cd "$3" && aw_private_logs && printf %s "$LOGS"
                """, "-", RESOLVER, number, self.shop])
                self.assertEqual(code, 0, said)
                self.assertEqual(out == "asked", number != "0123456789abcdef0123", out)


class ReadersTest(PrivateLogsTestCase):
    """One log in each place. In a plain terminal and in a session, every report counts
    both."""

    def setUp(self):
        super().setUp()
        for folder, sid, at in ((self.old, "s-old", "2026-12-27T10:00:"),
                                (self.new, "s-new", "2026-12-28T10:00:")):
            session = os.path.join(folder, "sessions", sid)
            self.write(os.path.join(session, "main.jsonl"),
                       self.turn("work/f please", at))
            self.write(os.path.join(session, "live.jsonl"), "".join(json.dumps(
                {"ts": at + "0%dZ" % n, "tool": "Bash", "status": status,
                 "input": '{"command": "make x"}', "response": "[a1] learnings/a.md"}) + "\n"
                for n, status in enumerate(("ERR", "ok"))))
            self.write(os.path.join(folder, "metrics.jsonl"), "".join(
                json.dumps(event) + "\n" for event in (
                    {"event": "dream", "ts": at + "00Z", "steps": [], "of": sid},
                    {"event": "terminal", "ts": at + "09Z", "feature": "f", "of": sid})))
            self.write(os.path.join(folder, "prompts.log"),
                       "[%s00Z] [session %s] [cwd /x] [origin=human] [turn=t-%s]\n"
                       "From now on always use tabs in %s\n\n" % (at, sid, sid, sid))
            self.write(os.path.join(folder, "dream-journal.md"),
                       "## dream %s00Z\n\n- step a (b): ok n=1\n" % at + (
                           "\n## dream 2026-12-29T10:00:00Z\n" if sid == "s-old" else ""))
            self.write(os.path.join(folder, "steering", "prefer-queue.jsonl"), json.dumps(
                {"ts": at + "00Z", "sid": sid, "turn_id": "q", "text": "Use tabs " + sid,
                 "status": "proposed", "workorder": "auto/pref-" + sid}) + "\n")
            self.write(os.path.join(folder, "steering", "prefer-queue.archive.jsonl"),
                       json.dumps({"ts": at, "sid": sid, "turn_id": "a", "text": "Old " + sid,
                                   "status": "approved", "workorder": "auto/done-" + sid})
                       + "\n")

    def everywhere(self):
        """In a plain terminal, and in a session."""
        inside = self.session(cases.ALIVE)
        sessionparse._reset_read_cache()
        yield
        with mock.patch.dict(os.environ, inside):
            yield

    def test_the_usage_reports(self):
        for _ in self.everywhere():
            rows = sessionparse.collect_sessions(self.ops, feature="f")
            self.assertEqual([r["session_id"] for r in rows], ["s-old", "s-new"])
            self.assertEqual(metrics.aggregate_metrics(rows)["session_count"], 2)
            index = metrics.build_session_index(self.ops, ["f"])
            self.assertEqual([len(index["rows"]["f"]), len(index["dirs"]["f"])], [2, 2])
            found = deriveretrieval.derive_retrieval(self.ops)
            self.assertEqual([s["session"] for s in found["sessions"]], ["s-new", "s-old"])
            self.assertEqual(premisecheck._premise_corpus_metric_value(
                "claude-error-records", self.ops), 2)
            for sid in ("s-old", "s-new"):
                self.assertTrue(looptrace.derive_trace(self.ops, session=sid)["step_count"])
                with mock.patch.object(readruns, "kdir_of", lambda request: self.ops):
                    self.assertTrue(readruns.api_trace(None, sid)[1]["step_count"], sid)

    def test_the_log_of_the_loop_and_of_the_night(self):
        for _ in self.everywhere():
            events = metrics._read_metrics_jsonl(self.ops)
            self.assertEqual([(e["event"], e["of"]) for e in events], [
                ("dream", "s-old"), ("terminal", "s-old"),
                ("dream", "s-new"), ("terminal", "s-new")])
            self.assertEqual(len(metrics._read_metrics_jsonl(self.ops, feature="f")), 2)
            self.assertEqual(dream._dream_last_cycle(self.ops)["of"], "s-new")
            cycles = checkuphealth._checkup_parse_journal(self.ops)
            self.assertEqual([c["ts"][8:10] for c in cycles], ["27", "28", "29"])

    def test_events_of_two_logs_stand_in_the_order_of_time(self):
        self.write(os.path.join(self.old, "metrics.jsonl"), "".join(
            json.dumps(e) + "\n" for e in ({"ts": "2026-12-28T10:00:01Z", "n": 1}, {"n": 2},
                                           {"ts": "2026-12-29T00:00:00Z", "n": 3})))
        sessionparse._reset_read_cache()
        self.assertEqual([e.get("n", e.get("event"))
                          for e in metrics._read_metrics_jsonl(self.ops)],
                         ["dream", 1, 2, "terminal", 3])

    def test_candidates_of_both_queues_are_seen_and_answered(self):
        for _ in self.everywhere():
            seen = [r["text"] for r in prefercmd._prefer_review_records(self.ops)]
            self.assertEqual(seen, ["Old s-old", "Use tabs s-old", "Old s-new", "Use tabs s-new"])
            for sid in ("s-old", "s-new"):
                self.assertEqual(len(prefercapture._workorder_queue_hits(
                    self.ops, "auto/done-" + sid)[0]), 1)
                self.assertEqual(len(prefercapture._workorder_queue_hits(
                    self.ops, "auto/pref-" + sid)[0]), 1)
                path = preferqueue._prefer_queue_of(self.ops, "auto/pref-" + sid)
                self.assertIn(sid.encode(), self.read(path))
        code, out, said = self.run_it([sys.executable, CLI, "prefer", "approve",
                                       "auto/pref-s-old"], self.session(cases.ALIVE))
        self.assertEqual(code, 0, said)
        self.assertIn(b'"approved"', self.read(
            os.path.join(self.old, "steering", "prefer-queue.jsonl")))

    def test_the_answer_goes_where_the_candidate_waits(self):
        self.write(os.path.join(self.old, "steering", "prefer-queue.jsonl"), json.dumps(
            {"text": "x", "status": "rejected", "workorder": "auto/pref-s-new"}) + "\n")
        self.assertEqual(preferqueue._prefer_queue_of(self.ops, "auto/pref-s-new"),
                         os.path.join(self.new, "steering", "prefer-queue.jsonl"))

    def test_nothing_is_queued_twice(self):
        """Neither by the hook nor by the miner, in whichever place it was queued."""
        known = {preferqueue._prefer_cand_fp(sid, turn, text + sid)
                 for sid in ("s-old", "s-new") for turn, text in (("q", "Use tabs "),
                                                                  ("a", "Old "))}
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            queue = kblayout.log_file(self.ops, preferqueue.PREFER_QUEUE_REL)
            self.assertLessEqual(known, preferqueue._queue_seen_fingerprints(self.ops, queue))
            with mock.patch.object(minerscan, "_mine_new_lines", return_value=[]) as new:
                minerscan._transcript_mine(self.ops)
            self.assertLessEqual(known, new.call_args.args[1])

    def test_a_habit_is_counted_over_both_places(self):
        for folder, sid in ((self.old, "s-old"), (self.new, "s-new")):
            self.write(os.path.join(folder, "prompts.log"),
                       "[2026-12-28T10:00:00Z] [session %s] [cwd /x] [origin=human] [turn=t]\n"
                       "Run the slow tests too\n\n" % sid)
        with mock.patch.object(premisecheck, "MINER_RECURRENCE_N", 2), \
                mock.patch.object(premisecheck, "_transcript_recurrence_relevant",
                                  lambda key, gate: True):
            self.assertEqual(premisecheck._premise_corpus_metric_value(
                "recurrence-keys-at-n", self.ops), 1)

    def test_the_nightly_answer_goes_through_both_queues(self):
        for folder, sid in ((self.old, "s-old"), (self.new, "s-new")):
            self.write(os.path.join(folder, "steering", "prefer-queue.jsonl"), json.dumps(
                {"ts": "x", "sid": sid, "turn_id": "q", "text": "maybe " + sid,
                 "status": "queued"}) + "\n")
        said = preferclassify._prefer_classify_drain(self.ops)
        self.assertEqual(said["status"], "ok", said)
        for folder in (self.old, self.new):
            self.assertNotIn(b'"queued"', self.read(
                os.path.join(folder, "steering", "prefer-queue.jsonl")))
        report = self.read(os.path.join(self.ops, said["report"]))
        self.assertIn(b"s-old", report)
        self.assertIn(b"s-new", report)

    def test_the_miner_reads_both_and_each_line_once(self):
        path = os.path.join(self.old, "metrics.jsonl")   # longer than the private one
        self.write(path, self.read(path).decode() * 2)
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            state = minerstate._transcript_default_state()
            minerstate._transcript_write_state(self.ops, state)
            read = minerscan._transcript_mine_read(self.ops, state, False, 10)
            self.assertEqual([p[0] for p in read["prompts"]], ["s-old", "s-new"])
            self.assertEqual(len(read["metrics"]), 6)
            self.assertEqual([s[0] for s in read["scanned"]], ["s-new", "s-old"])
            minerscan._transcript_mine(self.ops)
        # A plain terminal goes on where the session has stopped.
        state, fresh = minerstate._transcript_load_state(self.ops)
        self.assertFalse(fresh)
        self.assertEqual(state["processed_sessions"], ["s-new", "s-old"])
        read = minerscan._transcript_mine_read(self.ops, state, False, 10)
        self.assertEqual((read["prompts"], read["metrics"], read["scanned"]), ([], [], []))

    def test_the_stop_hook_queues_from_its_own_place(self):
        before = self.below()
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            self.assertEqual(preferqueue._prefer_queue_scan(self.ops, "s-new", "/x"), 1)
            self.assertEqual(preferqueue._prefer_queue_scan(self.ops, "s-new", "/x"), 0)
        self.assertEqual(self.below(), before)
        self.new_terminal()
        self.assertEqual(preferqueue._prefer_queue_scan(self.ops, "s-old", "/x"), 1)

    def test_a_report_that_is_written_anew(self):
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            checkupconfig._checkup_write_last_run(self.ops)
        self.assertTrue(checkupconfig._checkup_last_run_ts(self.ops))
        self.assertFalse(os.path.exists(os.path.join(self.old, "checkup")))

    def test_the_line_about_a_report_says_where_it_lies(self):
        def line():
            said = io.StringIO()
            with mock.patch.object(checkupcmd, "resolve_checkup", lambda: "1"), \
                    contextlib.redirect_stdout(said):
                checkupcmd._checkup_status_line(self.ops)
            return said.getvalue()
        name = os.path.join("checkup", "checkup-latest.md")
        self.write(os.path.join(self.old, name), "one")
        self.assertIn(" see logs/checkup/checkup-latest.md (run", line())
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            path = self.write(checkupconfig._checkup_report_path(self.ops), "two")
            self.assertEqual(path, os.path.join(self.new, name))
            os.utime(os.path.join(self.old, name), (1000, 1000))
            self.assertIn(" see %s (run" % path, line())
            self.assertEqual(line(), "")

    def test_what_a_session_notes_itself(self):
        cycle = {"started": "2026-12-29T01:00:00Z", "finished": "x", "duration_s": 1,
                 "force": False, "steps": []}
        before = self.below()
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            dreamjournal._dream_emit_metric(self.ops, cycle)
            dreamjournal._dream_write_journal(self.ops, cycle)
            self.assertTrue(os.path.isfile(dreamjournal._dream_write_failure_capture(
                self.ops, cycle["started"], "a", "text")))
            self.assertTrue(metrics.emit_onboarding_metric(self.ops, "team", "ana"))
        self.assertEqual(self.below(), before)
        self.assertEqual(dream._dream_last_cycle(self.ops)["ts"], cycle["started"])

    def fault(self, env):
        """The sentence, and what stands on the error output."""
        saver.FAULTS[:] = [("KeyError", "the trace\n")]
        errors, root = io.StringIO(), os.path.dirname(os.path.dirname(self.ops))
        with mock.patch.dict(os.environ, env), contextlib.redirect_stderr(errors):
            said = saveanswer.faults(saveanswer.memory_of(root, "ops"), "written")
        return "".join(said), errors.getvalue()

    def test_what_memfor_notes_about_its_own_fault(self):
        before = self.below()
        path = os.path.join(self.new, "memfor-errors.log")
        self.assertIn(path, self.fault(self.session(cases.ALIVE))[0])
        self.assertIn(b"the trace", self.read(path))
        said, shown = self.fault({})     # a program of the chat that has lost its record
        self.assertIn("the lines above", said)
        self.assertIn("the trace", shown)
        self.assertEqual(self.below(), before)
        self.new_terminal()
        path = os.path.join(self.old, "memfor-errors.log")
        self.assertIn(path, self.fault({})[0])
        self.assertIn(b"the trace", self.read(path))

    def test_the_folder_for_the_log_of_a_schedule(self):
        """Both make the one of the night, open to nobody else, and schedule nothing here."""
        night = os.path.join(os.path.dirname(os.path.dirname(self.new)), kblayout.NIGHT_LOGS)
        inside = dict(self.session(cases.ALIVE), AGENTWARE_NESTED_UNITTEST="1")
        for module, install, name in (
                (dreamsched, lambda: dreamsched._dream_install_schedule(self.ops, True),
                 dreamsched._dream_scheduler_log_path),
                (tickcmd, lambda: tickcmd._tick_install_schedule(self.ops, True),
                 tickcmd._tick_scheduler_log_path)):
            shutil.rmtree(os.path.dirname(night))
            with mock.patch.dict(os.environ, inside), \
                    mock.patch.object(module, "_refuse_without_crontab", lambda: False), \
                    mock.patch.object(dreamsched.routing, "resolve_dream", lambda: "1"), \
                    mock.patch.object(dreamsched.routing, "resolve_dream_schedule",
                                      lambda: "03:00"), \
                    mock.patch.object(tickcmd, "_tick_any_job_enabled", lambda jobs=None: True), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(install(), 0, module.__name__)
                self.assertEqual(os.path.dirname(name()), night)
            self.assertTrue(os.path.isdir(night))
            if os.name != "nt":
                for folder in (night, os.path.dirname(night)):
                    self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700, folder)


class CommandTest(PrivateLogsTestCase):
    """`scripts/agentware` itself, in a session: what lies below `logs` lies outside."""

    def agentware(self, *words):
        code, out, said = self.run_it([sys.executable, CLI, *words], self.session(cases.ALIVE))
        self.assertEqual(code, 0, out + said)
        self.assertEqual([p for p, data in self.everything().items()
                          if p.startswith(self.old) and data is not None], [], words)
        return out

    def test_texts_that_nobody_has_chosen_yet(self):
        self.write(os.path.join(self.shop, "docs", "one.md"), "# One\n\nA text.\n")
        said = json.loads(self.agentware("ingest", "--source", "docs", "--path",
                                         os.path.join(self.shop, "docs"), "--format", "json"))
        self.assertEqual(said["staging_dir"], os.path.join(self.new, "ingest-docs"))
        self.assertTrue(os.path.isfile(os.path.join(said["staging_dir"], "candidates.jsonl")))

    def test_a_preference_that_is_taken_back(self):
        self.agentware("prefer", "capture", "Always use tabs in this project")
        with open(os.path.join(self.ops, "index.json"), encoding="utf-8") as f:
            entry = json.load(f)["entries"][0]
        said = self.agentware("prefer", "forget", entry["id"])
        path = os.path.join(self.new, "steering", "forgotten", os.path.basename(entry["path"]))
        self.assertIn("archived to %s (" % path, said)
        self.assertIn(b"use tabs", self.read(path))


class LoopTest(PrivateLogsTestCase):

    def test_the_loop_logs_where_the_hooks_do(self):
        self.write(os.path.join(self.ops, "work", "f", "plan.md"), "# f\n")
        script = ('cd "$1"; LOOP_LIB_DIR=$1/scripts/loop; usage() { :; }; set -- f; '
                  '. scripts/loop/args.sh; . scripts/loop/metrics.sh; echo "$METRICS_LOG"')
        old = {OLD[0]: self.ops}
        # From a chat, and with the old variable in a new terminal: a run of its own. Only
        # a computer without settings has none.
        for env, want in ((self.session(cases.ALIVE), self.new), (old, self.new),
                          (old, self.old)):
            if env is old:
                self.new_terminal()
            if want == self.old:
                os.unlink(os.path.join(startrecord.home(), "settings.json"))
            code, out, said = self.run_it(
                [BASH, "-c", script, "loop", kblayout.paths.REPO_ROOT.replace("\\", "/")], env)
            self.assertEqual((code, out.strip()), (
                0, os.path.join(want, "metrics.jsonl").replace(os.sep, "/")), said)


if __name__ == "__main__":
    unittest.main()
