"""The logs of a session lie in the private files of its team, and no number is lost.

A pushed `.gitignore` or a pushed link publishes logs that lie in the memory. So with a
start record not one byte more is written below the memory; and every report that reads
logs finds the new ones and those of before, or a number would break without a word.
"""

from tests.integration import test_session_lookup as lookup
from tests.integration._twin_support import BASH
from tests.integration.test_session_lookup import CHAT, CLI, HOOKS, OLD, RESOLVER
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import startrecord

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
import agentware_lib.ops.sessionparse as sessionparse
import agentware_lib.ops.sessionparse.minerscan as minerscan
import agentware_lib.ops.sessionparse.minerstate as minerstate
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


class HooksTest(PrivateLogsTestCase, lookup.HookTest):
    """What the hooks write, as a chat calls them."""

    test_after_a_refusal_no_hook_writes_anything_anywhere = None
    test_a_loop_does_not_begin_after_a_refusal = None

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
