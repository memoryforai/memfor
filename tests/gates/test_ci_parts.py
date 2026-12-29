"""The full test in parts: `PARTS`, `--part` and `--verdict` of `tests/_ci_gate.py`.

GitHub runs the full test on three Macs side by side, and a last job is green only if
every part is. What must never happen: a stage that stands in no part, or a part that did
not run and is taken for a green one. That the workflow has a job for each part is held
by `tests/gates/test_ci_workflow.py`.
"""

import contextlib
import io
import json
import unittest
from unittest import mock

from tests.gates._ci_workflow_support import cg

import _start_profile as table


class PartsTest(unittest.TestCase):
    """The parts that `ci.yml` runs side by side are together the full profile."""

    @staticmethod
    def main(*argv):
        """(exit code, what it printed, the stages it would have run)"""
        saved, asked, out = cg.run_stage, [], io.StringIO()
        cg.run_stage = lambda stage, **k: asked.append(stage["id"]) or {
            "id": stage["id"], "ok": True, "seconds": 0.0, "command": ""}
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = cg.main(list(argv))
        except SystemExit as stop:
            code = stop.code
        finally:
            cg.run_stage = saved
        return code, out.getvalue(), asked

    def test_ciwf_every_full_stage_stands_in_exactly_one_part(self):
        self.assertEqual(cg.part_errors(), [])

    def test_ciwf_a_stage_in_no_part_or_in_two_is_named(self):
        new = cg._stage("brand-new", "t", ("true",), (cg.FULL,), "w")
        self.assertEqual(cg.part_errors(stages=cg.STAGES + (new,)),
                         ["stage brand-new stands in 0 parts, not in one"])
        for change, said in (
                ({"wide": ("suite-gates", "suite-e2e")}, "suite-integration stands in 0"),
                ({"wide": cg.PARTS["wide"] + ("parity-sweep",)}, "parity-sweep stands in 2"),
                ({"sweep": ("parity-sweep",) * 2}, "parity-sweep stands in 2"),
                ({"wide": cg.PARTS["wide"] + ("clone-health",)}, "clone-health is no stage"),
                ({"more": ()}, "part more has no stage")):
            broken = dict(cg.PARTS, **change)
            self.assertEqual(len(cg.part_errors(broken)), 1, broken)
            self.assertIn(said, cg.part_errors(broken)[0])

    def test_ciwf_no_option_runs_everything_and_the_parts_run_the_same(self):
        # Long stages run side by side, so the order in which they begin is open.
        everything = sorted(s["id"] for s in cg.STAGES if cg.FULL in s["profiles"])
        code, _said, ran = self.main()
        self.assertEqual((code, sorted(ran)), (0, everything))
        parts = {part: sorted(self.main("--part", part)[2]) for part in cg.PARTS}
        self.assertEqual(sorted(sum(parts.values(), [])), everything)
        for part, ids in parts.items():
            self.assertEqual(ids, sorted(cg.PARTS[part]))

    def start_parts(self):
        """{part of the profile `start`: the stages that this part would run}"""
        return {part: self.main("--profile", cg.START, "--part", part)[2]
                for part in cg.START_PARTS}

    def test_start_the_parts_are_together_the_whole_profile(self):
        self.assertEqual(cg.start_part_errors(), [])
        for system in cg.SYSTEMS:       # Windows is the one that has the parts
            with self.subTest(system), mock.patch.object(cg, "system_name", lambda: system):
                ran = self.start_parts()
                self.assertEqual(sorted(sum(ran.values(), [])),
                                 sorted(cg._start_id(module) for module, systems, _why
                                        in cg.START_MODULES if system in systems))
                self.assertTrue(all(ran.values()), "a job without a stage")
        for part, stage in (("programs", "run_record"), ("modules", "setup"),
                            ("modules", "read_wall"), ("saver", "two_clones")):
            self.assertIn("start-" + stage, ran[part])
        # Those that open the real programs run one after the other in whatever part.
        self.assertFalse(any(cg.runs_beside(module, "windows")
                             for module in cg.NEEDS_REAL_PROGRAMS))

    def test_start_a_new_module_stands_in_a_part_by_itself(self):
        for new, real, want in (("tests.unit.ops.test_brand_new", (), "modules"),
                                ("tests.e2e.test_brand_new", ("tests.e2e.test_brand_new",),
                                 "programs")):
            rows = cg.START_MODULES + ((new, cg.SYSTEMS, ""),)
            stage = cg._stage("start-brand_new", "t", ("true",), (cg.START,), "w")
            with mock.patch.object(cg, "START_MODULES", rows), \
                    mock.patch.object(table, "START_MODULES", rows), \
                    mock.patch.object(cg, "STAGES", cg.STAGES + (stage,)), \
                    mock.patch.object(table, "NEEDS_REAL_PROGRAMS",
                                      cg.NEEDS_REAL_PROGRAMS + real):
                ran = self.start_parts()
            self.assertEqual([p for p in ran if "start-brand_new" in ran[p]], [want])

    def test_start_a_wrong_place_is_named_and_nothing_runs(self):
        for change, said in (
                ({"modules": table.PLACED["modules"] + ("tests.unit.ops.test_saver",)},
                 "tests.unit.ops.test_saver is placed 2 times"),
                ({"saver": table.PLACED["saver"] + ("tests.unit.ops.test_savre",)},
                 "tests.unit.ops.test_savre is placed, but is no module of the profile"),
                ({"savre": ()}, "no part is called savre")):
            with self.subTest(said), \
                    mock.patch.object(table, "PLACED", dict(table.PLACED, **change)):
                self.assertEqual(cg.start_part_errors(), [said])
                code, told, ran = self.main("--profile", cg.START, "--part", "modules")
                self.assertEqual((code, ran), (2, []))
                self.assertIn(said, told)

    def test_ciwf_an_incomplete_table_or_a_mixed_call_runs_nothing(self):
        for argv in (("--part", "none"), ("--part", "unit", "--stage", "parity"),
                     ("--part", "unit", "--profile", cg.START), ("--part", "programs"),
                     ("--part", "programs", "--profile", cg.START, "--stage", "parity")):
            self.assertEqual(self.main(*argv)[::2], (2, []), argv)
        saved, cg.PARTS = cg.PARTS, dict(cg.PARTS, wide=("suite-gates",))
        try:
            code, said, ran = self.main("--part", "unit")
        finally:
            cg.PARTS = saved
        self.assertEqual((code, ran), (2, []))
        self.assertIn("suite-e2e stands in 0 parts", said)

    def test_ciwf_the_last_job_is_green_only_if_every_part_is(self):
        green = {part: {"result": "success", "outputs": {}} for part in cg.PARTS}
        self.assertEqual(self.main("--verdict", json.dumps(green, indent=2))[0], 0)
        for job in list(cg.PARTS) + ["one-more"]:
            for word in ("failure", "cancelled", "skipped", "", None, "Success"):
                needs = dict(green, **{job: {"result": word}})
                code, said, ran = self.main("--verdict", json.dumps(needs))
                self.assertEqual((code, ran), (1, []), (job, word))
                self.assertIn("%s: %s\n" % (job, word), said)
        for part in cg.PARTS:
            needs = {k: v for k, v in green.items() if k != part}
            code, said, _ran = self.main("--verdict", json.dumps(needs))
            self.assertEqual(code, 1, part)
            self.assertIn(part + ": not in `needs`", said)
        for broken in ("", "{}", "null", "[]", "success", '{"sweep": "success"}'):
            self.assertEqual(self.main("--verdict", broken)[0], 1, broken)


if __name__ == "__main__":
    unittest.main()
