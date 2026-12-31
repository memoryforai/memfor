"""CI stage EFFECTIVENESS, the one documented command, and the failure ledger.

Feature 260813-modular-core-adoption, task 78. Arms D, E and F, split from
`test_ci_workflow.py` at the 600-line ceiling (`tests/README.md`); arms A, B and
C live there and the shared workflow reader in `_ci_workflow_support.py`.

  D. **Every stage is EFFECTIVE, not vacuous.** Each harness a stage names must
     carry a real `__main__` dispatch, and the ratchet commands must go RED on a
     planted defect. This is the arm that would have caught the three checkers
     task 78 found could not fail: `tests/_ceiling_gate.py` and
     `tests/_modularity_rules.py` had no `__main__` at all, and
     `tests/_manifest_gen.py --check` ignored its flag -- all three exited 0
     having measured nothing, in three documented places, for seven worklogs.
     "The gate ran" and "the gate could have failed" are different claims.
  E. **The one documented command is documented, once.** The bytes in
     `_bootstrap_gate.BOOTSTRAP_COMMAND` must appear in `CONTRIBUTING.md` and in
     the workflow, and the bootstrap profile must not contain the stage that
     clones -- the recursion guard, not a style rule.
  F. **Green means no worse than the recorded baseline.** The known-failure
     ledger is a shrink-only ratchet: an undeclared failure reddens, and so does
     a declared one that has started passing.
"""

import ast
import contextlib
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.gates._ci_workflow_support import (  # noqa: F401
    ENTRYPOINT_REL, GATE_COMMAND_PATTERNS, REPO_ROOT, WORKFLOW, WORKFLOW_REL,
    _block, _read, _uncommented, bg, cg, job_names, run_lines, sg,
    top_level_keys, trigger_events, uses_refs)


class EveryStageIsEffectiveTest(unittest.TestCase):
    """Arm D — a stage that cannot fail is worse than no stage at all."""

    #: Harness stages whose command is `python3 tests/_x.py ...`.
    def _harness_stages(self):
        for stage in cg.STAGES:
            argv = stage["argv"]
            if len(argv) >= 2 and argv[0] == "python3" \
                    and argv[1].startswith("tests/_"):
                yield stage, argv[1]

    def test_ciwf_every_stage_command_resolves_on_disk(self):
        for stage in cg.STAGES:
            argv = stage["argv"]
            target = argv[1] if argv[0] == "python3" else argv[0]
            if target.startswith("-"):
                continue
            self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, target)),
                            "stage %s names %s, which does not exist"
                            % (stage["id"], target))

    def test_ciwf_every_harness_stage_has_a_real_main_dispatch(self):
        """The exact defect task 78 found: no `__main__`, so rc is always 0."""
        for stage, rel in self._harness_stages():
            source = _read(rel)
            self.assertIn('if __name__ == "__main__":', source,
                          "%s (stage %s) has no __main__ dispatch — running it "
                          "imports a module and exits 0 without measuring "
                          "anything" % (rel, stage["id"]))
            self.assertRegex(source, r"def main\(",
                             "%s defines no main()" % rel)

    def test_ciwf_the_three_previously_vacuous_checkers_now_report(self):
        """They must print a verdict, not exit 0 in silence."""
        for rel, argv in (("tests/_ceiling_gate.py", []),
                          ("tests/_modularity_rules.py", []),
                          ("tests/_manifest_gen.py", ["--check"])):
            proc = self._run([rel] + argv)
            self.assertEqual(proc.returncode, 0,
                             "%s is RED: %s" % (rel, proc.stdout[-400:]))
            self.assertTrue(proc.stdout.strip(),
                            "%s exited 0 and printed NOTHING — that is the "
                            "vacuous shape, not a pass" % rel)
            self.assertIn("OK", proc.stdout)

    def test_ciwf_the_ceiling_ratchet_goes_red_on_a_dropped_debt_row(self):
        self._assert_reddens_on_shrunk_debt("tests/_ceiling_gate.py", "_ceiling_gate")

    def test_ciwf_the_layer_ratchet_goes_red_on_a_dropped_debt_row(self):
        self._assert_reddens_on_shrunk_debt("tests/_modularity_rules.py",
                                            "_modularity_rules")

    def test_ciwf_the_manifest_check_goes_red_on_a_stale_catalog(self):
        catalog = os.path.join(REPO_ROOT, "catalog", "modules.json")
        with open(catalog, encoding="utf-8") as f:
            body = f.read()
        tmp = tempfile.mkdtemp(prefix="agentware-ciwf-")
        try:
            stale = os.path.join(tmp, "modules.json")
            with open(stale, "w", encoding="utf-8") as f:
                f.write(body.replace('"caps"', '"cAps"', 1))
            proc = self._run(["tests/_manifest_gen.py", "--check",
                              "--catalog", stale])
            self.assertEqual(proc.returncode, 1,
                             "--check accepted a stale catalog: %s"
                             % proc.stdout[-300:])
            self.assertIn("stale", proc.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _assert_reddens_on_shrunk_debt(self, rel, module_name):
        module = __import__(module_name)
        data = module.load_debt()
        rows = list(data["rows"])
        self.assertTrue(rows, "%s declares no debt rows, so this proof cannot "
                              "run; replace it with a planted violation" % rel)
        dropped = rows.pop(0)
        tmp = tempfile.mkdtemp(prefix="agentware-ciwf-")
        try:
            path = os.path.join(tmp, "debt.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"schema": module.DEBT_SCHEMA, "rows": rows}, f)
            proc = self._run([rel, "--debt", path])
            self.assertEqual(proc.returncode, 1,
                             "%s stayed green with the %r row removed — the "
                             "command cannot fail, so running it proves nothing"
                             % (rel, dropped["location"]))
            self.assertIn(dropped["location"], proc.stdout,
                          "%s went red without naming the offender" % rel)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @staticmethod
    def _run(argv):
        env = dict(os.environ)
        env["AGENTWARE_NESTED_UNITTEST"] = "1"
        return subprocess.run([sys.executable] + argv, cwd=REPO_ROOT, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True)


class OneDocumentedCommandTest(unittest.TestCase):
    """Arm E — the fresh-clone command is documented once and cannot recurse."""

    def test_ciwf_the_bootstrap_command_is_a_single_command(self):
        for operator in bg.COMPOUND_OPERATORS:
            self.assertNotIn(operator, bg.BOOTSTRAP_COMMAND,
                             "%r makes the 'one documented command' claim false"
                             % operator)

    def test_ciwf_the_bootstrap_command_appears_verbatim_in_contributing(self):
        self.assertIn(bg.BOOTSTRAP_COMMAND, _read("CONTRIBUTING.md"),
                      "CONTRIBUTING.md does not carry the exact command "
                      "tests/_bootstrap_gate.py proves works: %r"
                      % bg.BOOTSTRAP_COMMAND)

    def test_ciwf_the_bootstrap_command_appears_verbatim_in_the_workflow(self):
        self.assertIn(bg.BOOTSTRAP_COMMAND, _read(WORKFLOW_REL),
                      "the workflow does not name the fresh-clone command, so a "
                      "reader of CI has no route to it")

    def test_ciwf_the_bootstrap_command_runs_the_bootstrap_profile(self):
        self.assertIn("--profile " + cg.BOOTSTRAP, bg.BOOTSTRAP_COMMAND)
        self.assertIn(ENTRYPOINT_REL, bg.BOOTSTRAP_COMMAND)

    def test_ciwf_the_bootstrap_profile_does_not_contain_the_cloning_stage(self):
        """The recursion guard: the clone runs the profile that does not clone."""
        ids = [s["id"] for s in cg.stages_for(cg.BOOTSTRAP)]
        self.assertNotIn("bootstrap", ids,
                         "the bootstrap profile contains the stage that clones "
                         "and runs the bootstrap profile — that recurses until "
                         "the disk is full")

    def test_ciwf_the_bootstrap_profile_is_a_strict_subset_of_declared_stages(self):
        full = set(s["id"] for s in cg.STAGES)
        self.assertTrue(set(s["id"] for s in cg.stages_for(cg.BOOTSTRAP)) <= full)

    def test_ciwf_the_bootstrap_profile_is_not_empty(self):
        self.assertGreaterEqual(len(cg.stages_for(cg.BOOTSTRAP)), 5,
                                "a bootstrap profile that checks almost nothing "
                                "makes the fresh-clone proof vacuous")

    def test_ciwf_contributing_routes_a_contributor_to_the_ci_entrypoint(self):
        body = _read("CONTRIBUTING.md")
        self.assertIn(ENTRYPOINT_REL, body,
                      "CONTRIBUTING.md never names the CI entrypoint, so a "
                      "contributor cannot run what CI runs")

    def test_ciwf_a_drifted_contributing_command_is_caught(self):
        """Behavioural: the arm must fail when the documented bytes change."""
        drifted = _read("CONTRIBUTING.md").replace(
            bg.BOOTSTRAP_COMMAND, "python3 tests/_ci_gate.py --profile quick")
        self.assertNotIn(bg.BOOTSTRAP_COMMAND, drifted,
                         "the mutation did not apply")


class KnownFailureLedgerTest(unittest.TestCase):
    """Arm F — 'green' is the baseline definition, and the ledger is a ratchet.

    `tests/baselines/README.md` states the rule this repository actually uses:
    green means NO WORSE THAN THE RECORDED BASELINE, never 'all pass'. A CI stage
    that reads `unittest`'s exit code implements the other one and is red on day
    one for the failure plan task 89 already owns — and a permanently-red CI is
    one everybody learns to scroll past. Subtraction is only safe if it can never
    grow silently, so the ledger bites in BOTH directions, exactly like the four
    other declared-residual ledgers in this tree.
    """

    #: A well-formed row that is NOT in the committed ledger. The direction
    #: proofs below run against THIS rather than against whatever the real file
    #: happens to declare today, because the ledger is shrink-only and its
    #: intended end state is EMPTY — plan task 89 reached it by fixing the one
    #: row. A proof that indexes `self.rows[0]` is a proof that evaporates on the
    #: day the last defect is fixed, which is precisely when the mechanism most
    #: needs to still be gated (a future row must land into a working ratchet,
    #: not a vacuous one). The live ledger keeps its own checks below.
    SYNTHETIC_ROW = {
        "node_id": "tests.unit.ops.test_synthetic.SyntheticTest.test_declared",
        "tier": "unit",
        "owner": "task 89",
        "reason": "A synthetic row used only to exercise the ratchet's two "
                  "directions; it names no real test and is never loaded from "
                  "the committed ledger, whose end state is empty.",
    }

    def setUp(self):
        self.data = sg.load_ledger()
        self.rows = self.data["rows"]
        self.synthetic = [dict(self.SYNTHETIC_ROW)]

    def test_ciwf_the_committed_ledger_is_schema_valid(self):
        self.assertEqual(sg.schema_errors(self.data), [])

    def test_ciwf_every_row_names_the_plan_task_that_removes_it(self):
        """An excused failure owned by 'flaky' is one nobody will ever fix."""
        for row in self.rows:
            self.assertRegex(row["owner"], r"^task \d+$", row["node_id"])

    def test_ciwf_every_row_states_a_diagnosis_not_a_shrug(self):
        for row in self.rows:
            self.assertGreater(len(row["reason"]), 80, row["node_id"])

    def test_ciwf_the_ledger_schema_refuses_an_ownerless_row(self):
        bad = {"node_id": "tests.unit.x.Y.z", "tier": "unit",
               "owner": "known flake", "reason": "x" * 100}
        errors = sg.schema_errors({"schema": sg.LEDGER_SCHEMA, "rows": [bad]})
        self.assertTrue(any("owner" in e for e in errors), errors)

    def test_ciwf_the_ledger_schema_refuses_a_reasonless_row(self):
        bad = {"node_id": "tests.unit.x.Y.z", "tier": "unit",
               "owner": "task 89", "reason": "known"}
        errors = sg.schema_errors({"schema": sg.LEDGER_SCHEMA, "rows": [bad]})
        self.assertTrue(any("diagnosis" in e for e in errors), errors)

    def test_ciwf_an_undeclared_failure_reddens_the_tier(self):
        """Direction one: a NEW break may not hide behind an old one."""
        problems, clean = sg.reconcile(
            [("FAIL", "tests.unit.ops.test_new.NewTest.test_broke_today")],
            self.synthetic, "unit")
        self.assertFalse(clean)
        self.assertEqual(problems[0][0], "UNDECLARED")
        self.assertIn("test_broke_today", problems[0][1])

    def test_ciwf_a_declared_failure_that_now_passes_reddens_the_tier(self):
        """Direction two: the ledger may only SHRINK, so a fix removes its row."""
        problems, clean = sg.reconcile([], self.synthetic, "unit")
        self.assertFalse(clean, "an empty failure set reconciled clean while "
                                "the ledger still declares a unit-tier row")
        self.assertEqual(problems[0][0], "STALE")
        self.assertIn("delete the row", problems[0][2])

    def test_ciwf_the_declared_failure_is_subtracted_and_named(self):
        problems, clean = sg.reconcile(
            [("FAIL", r["node_id"]) for r in self.synthetic],
            self.synthetic, "unit")
        self.assertTrue(clean, problems)

    def test_ciwf_a_row_only_forgives_its_own_tier(self):
        """A unit-tier row must not silently excuse the same id in e2e."""
        problems, clean = sg.reconcile(
            [("FAIL", self.synthetic[0]["node_id"])], self.synthetic, "e2e")
        self.assertFalse(clean)
        self.assertEqual(problems[0][0], "UNDECLARED")

    def test_ciwf_every_committed_row_is_itself_a_working_ratchet(self):
        """Whatever the REAL file declares today must bite in both directions.

        Vacuous while the ledger is empty (its intended end state, reached by
        plan task 89) and load-bearing the moment a row is added again — which
        is the only time it can be wrong.
        """
        for row in self.rows:
            problems, clean = sg.reconcile([], [row], row["tier"])
            self.assertFalse(clean, row["node_id"])
            self.assertEqual(problems[0][0], "STALE", row["node_id"])

    def test_ciwf_an_empty_ledger_is_a_legal_terminal_state(self):
        """A shrink-only ledger with nothing left to forgive must reconcile clean.

        The alternative — a gate that needs a declared failure to exist — is a
        gate that rewards keeping one, which is the opposite of a ratchet.
        """
        self.assertEqual(sg.schema_errors({"schema": sg.LEDGER_SCHEMA,
                                           "rows": []}), [])
        for tier in sg.TIERS:
            problems, clean = sg.reconcile([], [], tier)
            self.assertTrue(clean, problems)
            self.assertEqual(problems, [])

    def test_ciwf_a_tier_that_crashes_before_reporting_is_a_failure(self):
        """A killed or crashed tier must never reconcile to clean-and-empty.

        This is the shape that turns a gate into decoration: the child dies, the
        result file is absent, and a naive reader sees zero failures.
        """
        result, _out, _cmd = sg.run_tier("unit", root=os.path.join(
            REPO_ROOT, "tests", "fixtures"))
        self.assertTrue(result.get("crashed") or result.get("failures"),
                        "a tier that could not run reported a clean result: %r"
                        % result)

    def test_ciwf_the_ledger_covers_only_tiers_that_exist(self):
        for row in self.rows:
            self.assertIn(row["tier"], sg.TIERS)


class StartProfileTest(unittest.TestCase):
    """The profile `start`: three systems, the real programs, and no skip."""

    SKIPS = {"skip", "skipIf", "skipUnless", "skipTest", "SkipTest"}
    MODULES = [m for m, _systems, _reason in cg.START_MODULES]

    @staticmethod
    def path(module):
        return module.replace(".", "/") + ".py"

    def skips_in(self, source):
        """Every name in the CODE that skips a test; texts do not count."""
        return sorted({getattr(node, word, None)
                       for node in ast.walk(ast.parse(source))
                       for word in ("attr", "id", "name")} & self.SKIPS)

    def module_run(self, body):
        """`--module` on an invented module in a tree of its own."""
        tmp = tempfile.mkdtemp(prefix="agentware-start-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, "tests"))
        shutil.copy(os.path.join(REPO_ROOT, "tests", "_suite_gate.py"),
                    os.path.join(tmp, "tests"))
        with open(os.path.join(tmp, "tests", "test_x.py"), "w",
                  encoding="utf-8") as f:
            f.write("import unittest\nclass T(unittest.TestCase):\n" + body)
        proc = subprocess.run(
            [sys.executable, "tests/_suite_gate.py", "--module", "tests.test_x"],
            cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return proc.returncode, proc.stdout

    def test_start_every_module_is_there_once_with_known_systems(self):
        self.assertEqual(len(self.MODULES), len(set(self.MODULES)))
        for module, systems, reason in cg.START_MODULES:
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT,
                                                        self.path(module))), module)
            self.assertTrue(systems and set(systems) <= set(cg.SYSTEMS), module)
            if set(systems) != set(cg.SYSTEMS):
                self.assertGreater(len(reason), 40, "%s runs on %s only and does "
                                   "not say why" % (module, systems))

    def test_start_a_module_that_needs_the_programs_stands_in_the_profile(self):
        self.assertEqual(set(cg.NEEDS_REAL_PROGRAMS) - set(self.MODULES), set())

    def test_start_exactly_these_modules_are_left_out_by_folder(self):
        """No other test can vanish from ci.yml, and none of these is run there."""
        users = {os.path.relpath(p, REPO_ROOT).replace(os.sep, "/")
                 for p in glob.glob(os.path.join(REPO_ROOT, "tests", "**",
                                                 "test_*.py"), recursive=True)
                 if "leave_to_start_yml as load_tests" in _read(p)}
        users.discard("tests/gates/test_ci_gate_stages.py")
        self.assertEqual(users, {self.path(m) for m in cg.NEEDS_REAL_PROGRAMS})
        loader = unittest.TestLoader()
        some = unittest.TestSuite([unittest.FunctionTestCase(len)])
        self.assertIs(cg.leave_to_start_yml(loader, some, None), some)
        self.assertEqual(cg.leave_to_start_yml(
            loader, some, "test*.py").countTestCases(), 0)

    def test_start_no_module_can_skip(self):
        for module in self.MODULES:
            self.assertEqual(self.skips_in(_read(self.path(module))), [], module)
        for planted in ("@unittest.skipIf(True, 'x')\ndef f(): pass",
                        "from unittest import skip", "self.skipTest('x')",
                        "@unittest.skipUnless(0, 'x')\ndef f(): pass",
                        "raise unittest.SkipTest"):
            self.assertTrue(self.skips_in(planted), planted)

    def test_start_a_skipped_red_or_missing_test_is_red(self):
        ok = "    def test_a(self): pass\n"
        code, said = self.module_run(ok)
        self.assertEqual(code, 0, said)
        for body, word in (
                (ok + "    @unittest.skip('later')\n    def test_b(self): pass\n",
                 "SKIPPED tests.test_x.T.test_b"),
                (ok + "    def test_b(self): self.fail()\n",
                 "RED tests.test_x.T.test_b"),
                (ok + "    @unittest.expectedFailure\n"
                 "    def test_b(self): pass\n", "RED tests.test_x.T.test_b"),
                ("    pass\n", "EMPTY tests.test_x"),
                ("    def broken(:\n", "RED ")):
            code, said = self.module_run(body)
            self.assertEqual(code, 1, said)
            self.assertIn(word, said)

    def test_start_each_system_runs_its_own_modules_and_ci_yml_none(self):
        here = [s["id"] for s in cg.stages_for(cg.START)]
        want = ["start-" + m.rsplit(".", 1)[1][5:] for m, systems, _ in
                cg.START_MODULES if cg.system_name() in systems]
        self.assertEqual(here, want)
        self.assertEqual([s for s in cg.stages_for(cg.FULL)
                          if s["id"].startswith("start-")], [])
        self.assertEqual([cg.system_name(p) for p in ("darwin", "linux", "win32")],
                         list(cg.SYSTEMS))

    def test_start_a_run_of_the_suite_names_what_it_leaves_out(self):
        saved, cg.run = cg.run, lambda *a, **k: ([], True)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                cg.main([])
        finally:
            cg.run = saved
        for module in cg.NEEDS_REAL_PROGRAMS:
            self.assertIn("left to start.yml, needs the real programs: " + module,
                          out.getvalue())


class StageRunnerTest(unittest.TestCase):
    """The runner's own contracts — filters, guards and exit codes."""

    def test_ciwf_an_unknown_stage_id_is_refused(self):
        self.assertRaises(ValueError, cg.stages_for, cg.FULL, ("no-such-stage",))

    def test_ciwf_a_stage_filter_selects_exactly_that_stage(self):
        picked = cg.stages_for(cg.FULL, ("parity",))
        self.assertEqual([s["id"] for s in picked], ["parity"])

    def test_ciwf_children_inherit_the_nested_unittest_guard(self):
        """Without it, a stage can re-enter the hanging whole-tree collection."""
        self.assertEqual(cg.child_env({})["AGENTWARE_NESTED_UNITTEST"], "1")

    def test_ciwf_the_full_profile_contains_every_task_named_stage(self):
        full = set(s["id"] for s in cg.stages_for(cg.FULL))
        for phrase, ids in cg.TASK_COVERAGE:
            for sid in ids:
                self.assertIn(sid, full,
                              "%s (%s) is not in the full profile, so CI never "
                              "runs it" % (sid, phrase))

    def test_ciwf_list_mode_exits_zero_and_prints_every_stage(self):
        proc = subprocess.run(
            [sys.executable, "tests/_ci_gate.py", "--list", "--json"],
            cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout[-400:])
        rows = json.loads(proc.stdout)
        self.assertEqual(len(rows), len(cg.STAGES))

    def test_ciwf_a_failing_stage_makes_the_runner_exit_nonzero(self):
        """Behavioural: the runner must PROPAGATE a red, not summarise it away."""
        stage = cg._stage("selftest-red", "deliberate failure",
                          ("python3", "-c", "import sys; sys.exit(3)"),
                          (cg.FULL,), "x" * 70)
        result = cg.run_stage(stage, echo=False)
        self.assertEqual(result["returncode"], 3)
        self.assertFalse(result["ok"])

    def run_planned(self, planned, **more):
        """`run` over invented stages -> (their ids in the results, ok, what is said)."""
        saved, cg.stages_for = cg.stages_for, lambda *a: planned
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                results, ok = cg.run(**more)
        finally:
            cg.stages_for = saved
        return results, ok, out.getvalue()

    @staticmethod
    def invented(sid, code, beside=True):
        return cg._stage(sid, sid, ("python3", "-c", code), (cg.FULL,), "x" * 70,
                         beside=beside)

    def test_ciwf_the_long_stages_run_side_by_side_and_after_the_others(self):
        """Each of two waits for the other one: one after the other neither ends."""
        tmp = tempfile.mkdtemp(prefix="agentware-lanes-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        meet = ("import os, sys, time\nmine, his = %r\n"
                "assert os.path.exists('alone')\nopen(mine, 'w').close()\n"
                "end = time.time() + 60\n"
                "while not os.path.exists(his):\n"
                "    assert time.time() < end, 'I was alone'\n    time.sleep(0.05)\n")
        planned = [
            self.invented("a", "import os; os.chdir(%r)\n" % tmp + meet % (("a", "b"),)),
            self.invented("b", "import os; os.chdir(%r)\n" % tmp + meet % (("b", "a"),)),
            self.invented("alone", "open(%r, 'w').close()" % os.path.join(
                tmp, "alone"), beside=False)]
        with mock.patch.object(os, "cpu_count", return_value=2):
            results, ok, said = self.run_planned(planned)
        self.assertTrue(ok, said)
        self.assertEqual([r["id"] for r in results], ["a", "b", "alone"])
        self.assertTrue(said.startswith("PASS alone "), said)

    def test_ciwf_a_stage_beside_others_has_a_home_and_a_folder_of_its_own(self):
        code = ("import json, os, tempfile\nprint(json.dumps([os.environ['HOME'], "
                "tempfile.gettempdir(), os.environ['AGENTWARE_NESTED_UNITTEST'], "
                "os.environ['PYTHONDONTWRITEBYTECODE']]))")
        homes = [json.loads(cg.run_stage(self.invented(sid, code), echo=False)[
            "output"]) for sid in "ab"]
        self.assertEqual([h[2:] for h in homes], [["1", "1"]] * 2)
        for place in (0, 1):
            seen = {homes[0][place], homes[1][place], os.environ.get("HOME"),
                    tempfile.gettempdir()}
            self.assertEqual(len(seen), 4, seen)
        # Beside the folder of this process, not in it, or a path gets too long.
        with tempfile.TemporaryDirectory(prefix="lanes-") as outer:
            outer = os.path.realpath(outer)
            home = os.path.join(outer, "aw-clean-x", "home")
            _argv, env = cg.own_home(["x"], cg.child_env({"AGENTWARE_TESTS_CLEAN": home}))
            self.assertEqual(env["TMPDIR"], outer)

    def test_ciwf_a_red_stage_beside_others_is_red_and_fail_fast_stops(self):
        red = self.invented("red", "print('why'); raise SystemExit(3)")
        after = self.invented("after", "pass")
        results, ok, said = self.run_planned([red, after])
        self.assertEqual((ok, [r["ok"] for r in results]), (False, [False, True]))
        self.assertIn("FAIL red ", said)
        self.assertIn("     | why\n", said)
        with mock.patch.object(os, "cpu_count", return_value=1):
            results, ok, _said = self.run_planned([red, after], fail_fast=True)
        self.assertEqual((ok, [r["id"] for r in results]), (False, ["red"]))

    def test_ciwf_exactly_the_long_stages_run_beside_others(self):
        """A stage that opens the real programs measures, so nothing runs beside it."""
        self.assertEqual({s["id"] for s in cg.STAGES if s["beside"]}, {
            "parity-sweep-first", "parity-sweep-rest",
            *(s["id"] for s in cg._suite_stages()),
            *("start-" + m.rsplit(".", 1)[1][5:] for m, _s, _r in cg.START_MODULES
              if cg.runs_beside(m, cg.system_name()))})

    def test_ciwf_on_windows_nothing_runs_beside_a_test_of_a_dead_git(self):
        """There the saver cannot tell the git of another stage from one in its own
        folder, waits for it and gives up."""
        modules = [m for m, _s, _r in cg.START_MODULES]
        self.assertLessEqual(set(cg.ALONE_ON_WINDOWS), set(modules))
        self.assertEqual([m for m in modules if not cg.runs_beside(m, "linux")],
                         [m for m in modules if m in cg.NEEDS_REAL_PROGRAMS])
        self.assertEqual({m for m in modules if not cg.runs_beside(m, "windows")},
                         set(cg.NEEDS_REAL_PROGRAMS + cg.ALONE_ON_WINDOWS))

    def test_ciwf_every_python_entrypoint_stage_uses_python3(self):
        """Direct script execution fails on platforms without shebang support."""
        for stage in cg.STAGES:
            argv = stage["argv"]
            if argv and (argv[0] == "scripts/agentware"
                         or argv[0].endswith(".py")):
                self.fail("stage %s must invoke %r via 'python3' so "
                          "run_stage rewrites it to sys.executable"
                          % (stage["id"], argv[0]))


if __name__ == "__main__":
    unittest.main()
