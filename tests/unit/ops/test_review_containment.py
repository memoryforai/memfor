"""DeadlineClassContainmentTests, BlackholeFanoutContainmentTests, NonUtf8DiffResolutionTests -- split from `test_review_orchestrator` (task 58).
StdinDeadlineContainmentTests -- the deadline of a prompt that rides stdin.

See `tests.unit.ops._review_orchestrator_support` for the
shared header.
"""

import hashlib
import sys
import time
import types
from unittest import mock

from tests.unit.ops._review_orchestrator_support import (  # noqa: F401
    argparse, contextlib, io, json, load_cli, os, pinned_review_env,
    shutil, tempfile, unittest)


class DeadlineClassContainmentTests(unittest.TestCase):
    """Remediation round 4 (novel-input-edge-cases) — the blackhole breaker
    must observe DEADLINE expiries the claude CLI resolves ITSELF (connect
    ETIMEDOUT / internal request timeout exiting nonzero after burning most of
    the deadline), not only subprocess-level TimeoutExpired. Without this, the
    most common real 'Opus unreachable' shape (CLI stalls ~600s, exits 1 with
    'fetch failed ... ETIMEDOUT', never hitting the 900s subprocess deadline)
    classified as a FAST stderr transient and re-paid the full 3-attempt
    schedule per agent with no process-wide memory — hours of wall-clock
    instead of the documented ~one extra deadline total."""

    def setUp(self):
        self.mod = load_cli()
        self._orig_spawn = self.mod._review_spawn_once
        self._orig_sleep = self.mod.REVIEW_SLEEP
        self.sleeps = []
        self.mod.REVIEW_SLEEP = self.sleeps.append
        self.mod._REVIEW_TIMEOUT_BREAKER["tripped"] = False
        self.cfg = {"model": "opus", "effort": "max"}

    def tearDown(self):
        self.mod._review_spawn_once = self._orig_spawn
        self.mod.REVIEW_SLEEP = self._orig_sleep
        self.mod._REVIEW_TIMEOUT_BREAKER["tripped"] = False

    def _slow_etimedout(self, duration):
        # The live-reproduced shape: nonzero exit, ETIMEDOUT stderr, wall-clock
        # measured by _review_spawn_once — NOT a subprocess timeout.
        return {"stdout": "", "returncode": 1,
                "stderr_tail": "TypeError: fetch failed: connect ETIMEDOUT",
                "stderr_transient": True, "timed_out": False, "oserror": None,
                "duration": duration}

    def _install_always(self, result):
        calls = []

        def fake(cmd, env, cwd, timeout):
            calls.append({"timeout": timeout})
            return dict(result)

        self.mod._review_spawn_once = fake
        return calls

    def _invoke(self, role="reviewer:security"):
        stream = io.StringIO()
        out = self.mod._review_invoke_agent(
            role, "agentware-adversarial-reviewer", "PROMPT", self.cfg,
            stream=stream)
        return out, stream.getvalue()

    def test_slow_cli_resolved_hang_gets_timeout_policy_not_full_schedule(self):
        # duration ~600s of a 900s deadline: this IS a deadline expiry — one
        # second chance, then terminal + breaker, never the full 3x schedule.
        slow = self._slow_etimedout(
            self.mod.REVIEW_SLOW_FAILURE_FRACTION
            * self.mod.REVIEW_AGENT_TIMEOUT + 1.0)
        calls = self._install_always(slow)
        out, _ = self._invoke()
        self.assertEqual(out, "")
        self.assertEqual(len(calls),
                         self.mod.REVIEW_SPAWN_TIMEOUT_RETRIES + 1,
                         "a CLI-self-resolved hang must get the capped "
                         "timeout schedule, not the full transient schedule")
        self.assertEqual(self.sleeps, [self.mod.REVIEW_SPAWN_BACKOFF_BASE])
        self.assertTrue(self.mod._REVIEW_TIMEOUT_BREAKER["tripped"],
                        "two full-deadline-class expiries in one invocation "
                        "must trip the process-wide breaker")

    def test_breaker_contains_slow_hangs_across_the_rest_of_the_fanout(self):
        slow = self._slow_etimedout(
            self.mod.REVIEW_SLOW_FAILURE_FRACTION
            * self.mod.REVIEW_AGENT_TIMEOUT + 1.0)
        self._install_always(slow)
        self._invoke()  # trips the breaker (asserted above)
        calls = self._install_always(slow)
        del self.sleeps[:]
        out, _ = self._invoke(role="reviewer:perf")
        self.assertEqual(out, "")
        self.assertEqual(len(calls), 1,
                         "after the breaker trips, a later agent's slow hang "
                         "is terminal on its FIRST attempt")
        self.assertEqual(self.sleeps, [])

    def test_fast_etimedout_blip_keeps_the_full_transient_schedule(self):
        # Guard against over-containment: a FAST connection blip (seconds, not
        # a burned deadline) stays on the ordinary transient schedule and
        # never touches the breaker.
        calls = self._install_always(self._slow_etimedout(2.0))
        out, _ = self._invoke()
        self.assertEqual(out, "")
        self.assertEqual(len(calls), self.mod.REVIEW_SPAWN_RETRIES + 1)
        base = self.mod.REVIEW_SPAWN_BACKOFF_BASE
        self.assertEqual(self.sleeps, [base * 1, base * 2])
        self.assertFalse(self.mod._REVIEW_TIMEOUT_BREAKER["tripped"])

    def test_classifier_deadline_class_is_pure_and_bounded(self):
        is_dc = self.mod._review_is_deadline_class
        frac = self.mod.REVIEW_SLOW_FAILURE_FRACTION
        self.assertTrue(is_dc({"timed_out": True}, 900))
        self.assertTrue(is_dc({"duration": frac * 900}, 900))
        self.assertFalse(is_dc({"duration": frac * 900 - 1}, 900))
        # Hand-built stub results without a duration are NEVER deadline-class
        # (existing hermetic suites must keep their fast-transient semantics).
        self.assertFalse(is_dc({"returncode": 1}, 900))
        self.assertFalse(is_dc({}, 900))
        self.assertFalse(is_dc(None, 900))
        # bool is an int subclass — True must not read as a 1-second duration.
        self.assertFalse(is_dc({"duration": True}, 900))

class StdinDeadlineContainmentTests(unittest.TestCase):
    """The per-agent deadline must also hold for a prompt that rides stdin.

    On Windows `Popen.communicate()` writes `input` to the pipe BEFORE it looks
    at the deadline. A child that never reads its prompt blocked that write as
    soon as the pipe was full, so the review gate waited for as long as the
    child lived. There the prompt is now a file, which nobody has to write
    while the child runs. The children here are REAL processes."""

    SLEEP = 15

    def setUp(self):
        self.mod = load_cli()
        import agentware_lib.features.reviewagent as reviewagent
        self.agent = reviewagent
        self.sleeps = []
        self._patch(reviewagent, "REVIEW_SLEEP", self.sleeps.append)
        self.mod._REVIEW_TIMEOUT_BREAKER["tripped"] = False
        self.addCleanup(self.mod._REVIEW_TIMEOUT_BREAKER.update, tripped=False)
        self.tmp = tempfile.mkdtemp(prefix="aw-stdin-deadline-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _as_on(self, os_name):
        """`reviewagent` sees another platform. Only ITS name `os` is replaced:
        a patched `os.name` would break pathlib and subprocess."""
        return mock.patch.object(self.agent, "os", types.SimpleNamespace(
            name=os_name, environ=os.environ))

    def _invoke(self, script, prompt, **kwargs):
        """Run the real wrapper with `script` in place of `claude` and the
        prompt on stdin. Returns (output, diagnostics, seconds)."""
        self._patch(self.agent, "_review_build_invocation",
                    lambda *a: ([sys.executable, "-c", script], prompt,
                                dict(os.environ)))
        stream = io.StringIO()
        start = time.monotonic()
        out = self.mod._review_invoke_agent(
            "reviewer:perf", "agentware-adversarial-reviewer", prompt, {},
            cwd=self.tmp, stream=stream, **kwargs)
        return out, stream.getvalue(), time.monotonic() - start

    def test_child_that_never_reads_its_prompt_is_cut_off(self):
        never_reads = "import time; time.sleep(%d)" % self.SLEEP
        for size in (20000, 200000):
            with self.subTest(size=size):
                self.mod._REVIEW_TIMEOUT_BREAKER["tripped"] = False
                out, diag, seconds = self._invoke(
                    never_reads, "x" * size, timeout=1)
                self.assertEqual(out, "")
                # The deadline fires on time, so the retry cap and the breaker
                # get to see it.
                self.assertEqual(
                    diag.count("reviewer:perf timed out after 1s"), 2, diag)
                self.assertTrue(self.mod._REVIEW_TIMEOUT_BREAKER["tripped"])
                self.assertLess(seconds, self.SLEEP)

    def test_child_that_hangs_after_reading_its_prompt_is_cut_off(self):
        reads_then_hangs = ("import sys, time; sys.stdin.buffer.read(); "
                            "time.sleep(%d)" % self.SLEEP)
        out, diag, seconds = self._invoke(
            reads_then_hangs, "x" * 200000, timeout=2, retries=0)
        self.assertEqual(out, "")
        self.assertIn("reviewer:perf timed out after 2s", diag)
        self.assertLess(seconds, self.SLEEP)

    def test_windows_prompt_is_a_file_and_every_byte_arrives(self):
        # Runs on every platform, so a CI without Windows locks the Windows
        # way too: no `input`, which is what blocks there. Elsewhere the pipe
        # stays.
        real_run = self.mod.subprocess.run
        seen = []

        def spy(cmd, **kwargs):
            seen.append(kwargs)
            return real_run(cmd, **kwargs)

        self._patch(self.mod.subprocess, "run", spy)
        digest = ("import hashlib, sys; "
                  "print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())")
        prompt = "\u00e9\r\n\x00\x1a\ud800" + "x\n" * 100000 + "\u20ac"
        data = prompt.encode("utf-8", "replace")
        for os_name in ("nt", "posix"):
            with self.subTest(os_name=os_name), self._as_on(os_name):
                res = self.mod._review_spawn_once(
                    [sys.executable, "-c", digest], dict(os.environ),
                    self.tmp, 60, prompt)
                self.assertEqual(res["returncode"], 0, res["stderr_tail"])
                self.assertEqual(res["stdout"].strip(),
                                 hashlib.sha256(data).hexdigest())
                if os_name == "nt":
                    self.assertNotIn("input", sorted(seen[-1]))
                    self.assertTrue(seen[-1]["stdin"].closed)
                else:
                    self.assertNotIn("stdin", sorted(seen[-1]))
                    self.assertTrue(seen[-1]["input"] == data)

    def test_windows_prompt_that_cannot_be_stored_is_named(self):
        # Python reports a missing temporary folder as FileNotFoundError: that
        # must not read as a missing agent, and a retry cannot help.
        def no_file(*args, **kwargs):
            raise FileNotFoundError(2, "No usable temporary directory found")

        self._patch(self.mod.subprocess, "run", mock.Mock())
        self._patch(tempfile, "TemporaryFile", no_file)
        with self._as_on("nt"):
            out, diag, _seconds = self._invoke("pass", "x" * 20000, timeout=30)
        self.assertEqual(out, "", "fail-closed: '' -> agent did NOT run")
        self.mod.subprocess.run.assert_not_called()
        self.assertEqual(self.sleeps, [])
        self.assertEqual(diag.count("spawn failed"), 1)
        self.assertNotIn("agent not found", diag)
        self.assertIn("could not be spawned", diag)
        self.assertIn("No usable temporary directory found", diag)

class BlackholeFanoutContainmentTests(unittest.TestCase):
    """Remediation round 4 (test-quality) — lock the HEADLINE containment
    guarantee at the level it is written about: a blackholed audit FAN-OUT
    (every spawn times out) costs ~one extra deadline TOTAL — the first
    invocation burns 2 deadlines (one second chance) and trips the breaker;
    every later agent in the same fan-out is terminal on its first attempt.
    Drives the REAL audit loop / cmd_review entrypoint with ONLY the raw
    `_review_spawn_once` seam stubbed, so a future refactor that resets or
    re-scopes `_REVIEW_TIMEOUT_BREAKER` per reviewer/round breaks THIS test
    instead of restoring 2-full-deadline cost per hung agent."""

    def setUp(self):
        self.mod = load_cli()
        self._orig_spawn = self.mod._review_spawn_once
        self._orig_sleep = self.mod.REVIEW_SLEEP
        self.sleeps = []
        self.mod.REVIEW_SLEEP = self.sleeps.append
        self.mod._REVIEW_TIMEOUT_BREAKER["tripped"] = False
        self.cfg = {"model": "opus", "effort": "max",
                    "fanout": len(self.mod.REVIEW_DIMENSION_KEYS),
                    "max_rounds": 3}

    def tearDown(self):
        self.mod._review_spawn_once = self._orig_spawn
        self.mod.REVIEW_SLEEP = self._orig_sleep
        self.mod._REVIEW_TIMEOUT_BREAKER["tripped"] = False

    def _install_blackhole(self):
        """Every spawn attempt hits the subprocess deadline."""
        calls = []

        def fake(cmd, env, cwd, timeout):
            calls.append({"timeout": timeout})
            return {"stdout": "", "returncode": None, "stderr_tail": "",
                    "stderr_transient": False, "timed_out": True,
                    "oserror": None}

        self.mod._review_spawn_once = fake
        return calls

    def test_blackholed_fanout_costs_one_extra_deadline_total(self):
        calls = self._install_blackhole()
        buf_err = io.StringIO()
        with contextlib.redirect_stderr(buf_err):
            result = self.mod._review_run_audit(
                "DIFF", "CRITERIA", self.cfg, stream=buf_err)
        total_agents = len(self.mod.REVIEW_DIMENSION_KEYS) + 1  # + critic
        # THE guarantee: agents + exactly ONE extra deadline (the first
        # invocation's single second chance) — not 2 deadlines per agent.
        self.assertEqual(len(calls), total_agents + 1,
                         "a blackholed fan-out must cost ~one extra deadline "
                         "TOTAL: %d attempts for %d agents"
                         % (len(calls), total_agents))
        # Exactly one backoff (the one retry) — zero real sleep either way.
        self.assertEqual(self.sleeps, [self.mod.REVIEW_SPAWN_BACKOFF_BASE])
        self.assertTrue(self.mod._REVIEW_TIMEOUT_BREAKER["tripped"])
        # And the gate still fails CLOSED.
        self.assertEqual(result["reviewers_ok"], 0)
        self.assertTrue(result["audit_incomplete"])

    def test_blackholed_fanout_blocks_exit3_with_containment_e2e(self):
        calls = self._install_blackhole()
        args = argparse.Namespace(
            adversarial=True, worklog=None, diff_file=None, diff_range=None,
            acceptance_file=None, format="json")
        buf_out, buf_err = io.StringIO(), io.StringIO()
        with pinned_review_env(), \
                contextlib.redirect_stdout(buf_out), \
                contextlib.redirect_stderr(buf_err):
            rc = self.mod.cmd_review(args)
        err = buf_err.getvalue()
        self.assertEqual(rc, 3, err)
        total_agents = len(self.mod.REVIEW_DIMENSION_KEYS) + 1
        self.assertEqual(len(calls), total_agents + 1)
        self.assertEqual(self.sleeps, [self.mod.REVIEW_SPAWN_BACKOFF_BASE])
        # The per-agent diagnostics name the hung reviewers on the stream.
        self.assertIn("timed out after", err)
        self.assertIn("INCOMPLETE", err)

class NonUtf8DiffResolutionTests(unittest.TestCase):
    """Remediation round 6 (novel-input-edge-cases) — the round-5 claim 'no
    strict text-mode decode can crash the gate' was refuted on the gate's
    PRIMARY untrusted input: `_review_resolve_diff` -> `_git(..., text=True)`
    whose STRICT decode raised UnicodeDecodeError inside communicate() for a
    diff touching any non-UTF-8 (latin-1) file — crashing cmd_review (exit 1,
    misread by the bash gate as 'confirmed blocking findings') BEFORE the
    audit started. `_git` now decodes with errors='replace', and the
    --diff-file/--acceptance-file reads are equally tolerant. Runs REAL git
    over a throwaway temp repo — never the operator's checkout."""

    def setUp(self):
        self.mod = load_cli()
        self._orig_invoke = self.mod._review_invoke_agent
        self.tmp = tempfile.mkdtemp(prefix="aw-nonutf8-")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        for args in (("init",), ("config", "user.email", "t@example.com"),
                     ("config", "user.name", "t")):
            cp = self.mod._git(self.repo, *args)
            self.assertEqual(cp.returncode, 0, cp.stderr)
        path = os.path.join(self.repo, "latin1.txt")
        with open(path, "wb") as f:
            f.write(b"caf\xe9 before\n")
        self.mod._git(self.repo, "add", "latin1.txt")
        self.mod._git(self.repo, "commit", "-m", "seed", "--no-gpg-sign")
        with open(path, "wb") as f:
            f.write(b"caf\xe9 after \xff\n")  # still no NUL: git diffs as text

    def tearDown(self):
        self.mod._review_invoke_agent = self._orig_invoke
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_resolve_diff_over_latin1_file_never_raises(self):
        # The live repro: this call used to raise UnicodeDecodeError out of
        # cmd_review before any reviewer spawned.
        diff = self.mod._review_resolve_diff("HEAD", cwd=self.repo)
        self.assertIn("latin1.txt", diff)
        self.assertIn("�", diff,
                      "undecodable bytes must degrade to U+FFFD, not crash")

    def test_git_helper_decodes_nonutf8_with_replacement(self):
        cp = self.mod._git(self.repo, "diff", "HEAD")
        self.assertEqual(cp.returncode, 0)
        self.assertIn("�", cp.stdout)

    def test_cmd_review_diff_file_with_latin1_bytes_never_crashes(self):
        # Entry-point lock: a --diff-file carrying a latin-1 byte used to
        # raise UnicodeDecodeError (a ValueError — NOT caught by the OSError
        # handler) out of cmd_review.
        diff_file = os.path.join(self.tmp, "diff.patch")
        with open(diff_file, "wb") as f:
            f.write(b"diff --git a/x b/x\n+caf\xe9\n")
        clean = json.dumps({"findings": [], "gaps": [],
                            "additional_findings": []})
        self.mod._review_invoke_agent = lambda *a, **k: clean
        args = argparse.Namespace(
            adversarial=True, worklog=None, diff_file=diff_file,
            diff_range=None, acceptance_file=None, format="json")
        buf_out, buf_err = io.StringIO(), io.StringIO()
        with pinned_review_env(), \
                contextlib.redirect_stdout(buf_out), \
                contextlib.redirect_stderr(buf_err):
            rc = self.mod.cmd_review(args)
        self.assertEqual(rc, 0, buf_err.getvalue())

    def test_cmd_review_acceptance_file_with_latin1_bytes_never_crashes(self):
        # Remediation round 7 (test-quality): the --acceptance-file read is a
        # PARALLEL errors='replace' site to the regression-locked --diff-file
        # one — un-locked, a revert to strict UTF-8 decode shipped green and
        # crashed cmd_review (UnicodeDecodeError, exit 1, misread by the bash
        # gate as 'confirmed blocking findings') on one latin-1 criteria byte.
        acc_file = os.path.join(self.tmp, "criteria.md")
        with open(acc_file, "wb") as f:
            f.write(b"# Crit\xe8res\n- the caf\xe9 path must not crash \xff\n")
        clean = json.dumps({"findings": [], "gaps": [],
                            "additional_findings": []})
        self.mod._review_invoke_agent = lambda *a, **k: clean
        args = argparse.Namespace(
            adversarial=True, worklog=None, diff_file=None,
            diff_range=None, acceptance_file=acc_file, format="json")
        buf_out, buf_err = io.StringIO(), io.StringIO()
        with pinned_review_env(), \
                contextlib.redirect_stdout(buf_out), \
                contextlib.redirect_stderr(buf_err):
            rc = self.mod.cmd_review(args)
        self.assertEqual(rc, 0, buf_err.getvalue())
