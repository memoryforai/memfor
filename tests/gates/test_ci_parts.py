"""The full test in parts: `PARTS`, `--part` and `--verdict` of `tests/_ci_gate.py`.

GitHub runs the full test in five parts, three at a time, and a last job is green only if
every part is. What must never happen: a stage that stands in no part, or a part that did
not run and is taken for a green one. That the workflow has a job for each part is held
by `tests/gates/test_ci_workflow.py`. The same for a tier that runs in shares (`SHARES` of
`tests/_suite_gate.py`), for the sweep (`SHARES` of `tests/_parity_sweep.py`) and for the jobs of the profile `start` on
Windows. And that both workflows together never ask for more Macs than there are.
"""

import contextlib
import io
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.gates._ci_workflow_support import (
    REPO_ROOT, START_REL, WORKFLOW_REL, _read, cg, job_bodies, sg)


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
                ({"wide-rest": tuple(x for x in cg.PARTS["wide-rest"]
                                     if not x.endswith("-rest"))},
                 "suite-integration-rest stands in 0"),
                ({"wide-rest": cg.PARTS["wide-rest"] + ("parity-sweep-rest",)},
                 "parity-sweep-rest stands in 2"),
                ({"sweep-first": ("parity-sweep-first",) * 2},
                 "parity-sweep-first stands in 2"),
                ({"sweep-rest": ("parity-sweep-rest", "parity-sweep-first")},
                 "parity-sweep-first stands in 2"),
                ({"wide-rest": cg.PARTS["wide-rest"] + ("clone-health",)},
                 "clone-health is no stage"),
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

    def test_ciwf_an_incomplete_table_or_a_mixed_call_runs_nothing(self):
        for argv in (("--part", "none"), ("--part", "unit", "--stage", "parity"),
                     ("--part", "unit", "--profile", cg.START), ("--part", "saver"),
                     ("--part", "saver", "--profile", cg.START, "--stage", "parity")):
            self.assertEqual(self.main(*argv)[::2], (2, []), argv)
        saved, cg.PARTS = cg.PARTS, dict(cg.PARTS, **{"wide-rest": ("suite-gates",)})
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
        for broken in ("", "{}", "null", "[]", "success", '{"unit": "success"}'):
            self.assertEqual(self.main("--verdict", broken)[0], 1, broken)

    def test_start_the_parts_are_together_the_whole_profile(self):
        for system in cg.SYSTEMS:
            with self.subTest(system), mock.patch.object(cg, "system_name", lambda: system):
                ran = [self.main("--profile", cg.START, "--part", part)[2]
                       for part in cg.START_PARTS]
                self.assertTrue(all(ran), "a job without a stage")
                self.assertEqual(sorted(sum(ran, [])), sorted(
                    cg._start_id(module) for module, systems, _why in cg.START_MODULES
                    if system in systems))
        programs, modules, saver, setup = ran
        self.assertIn("start-wall_trial", modules)  # the job `start (windows)` has its answer
        self.assertIn("start-two_clones", saver)
        self.assertIn("start-setup_before", setup)
        self.assertIn("start-first_start_e2e", setup)   # with the programs the job took too long
        self.assertEqual(set(programs) | {"start-wall_trial", "start-first_start_e2e"},
                         {cg._start_id(module) for module in cg.NEEDS_REAL_PROGRAMS
                          if module != "tests.integration.test_start_terminal"})


class FiveMacsTest(unittest.TestCase):
    """An account gets five Macs at once. A sixth job waits, and after 15 minutes GitHub
    cancels it: one push after the other was red for that alone."""

    MACS = 5

    @staticmethod
    def at_once(*texts):
        """The most Mac jobs of these workflows of which none waits for another."""
        waits, macs = {}, []
        for number, text in enumerate(texts):
            for job, body in job_bodies(text).items():
                needs = re.search(r"(?m)^    needs: \[?([^\]\n]*)", body)
                waits[number, job] = [(number, name.strip()) for name in
                                      (needs.group(1).split(",") if needs else ())]
                if re.search(r"(?m)^    runs-on: macos", body):
                    macs.append((number, job))

        def before(job):
            return {one for name in waits[job] for one in {name} | before(name)}

        return max(size for size in range(len(macs) + 1)
                   for some in itertools.combinations(macs, size)
                   if not any(before(job) & set(some) for job in some))

    def test_both_workflows_together_never_ask_for_a_sixth_mac(self):
        self.assertLessEqual(self.at_once(_read(WORKFLOW_REL), _read(START_REL)), self.MACS)

    def test_a_sixth_mac_is_seen(self):
        ci, start = _read(WORKFLOW_REL), _read(START_REL)
        for waits in ("    needs: [macos]\n", "    needs: [macos-saver]\n"):
            self.assertEqual(start.count(waits), 1)
            self.assertEqual(self.at_once(ci, start.replace(waits, "")), 6)
        self.assertEqual(self.at_once(ci, start.replace(waits, "    needs: [linux]\n")), 6)
        # through a job of another system it is still one after the other
        self.assertEqual(self.at_once(ci, start.replace(waits, "    needs: [linux]\n").replace(
            "    name: start (linux)\n", "    name: start (linux)\n" + waits)), 5)
        # and in ci.yml: a second half that does not wait asks for one more
        for part in ("unit", "sweep-first"):
            self.assertEqual(self.at_once(ci.replace("needs: [%s]" % part, ""), start), 6)


class SharesTest(unittest.TestCase):
    """A tier that is too long for one run: each module runs in exactly one share."""

    TIER = "integration"

    def broken(self, **change):
        table = {name: modules for name, modules in
                 dict(sg.SHARES[self.TIER], **change).items() if modules != ()}
        return mock.patch.dict(sg.SHARES, {self.TIER: table})

    def test_every_module_of_the_tier_runs_in_exactly_one_share(self):
        self.assertEqual(sg.share_errors(), [])
        ran = [module for share in sg.SHARES[self.TIER]
               for module in sg.share_modules(self.TIER, share)]
        self.assertEqual(sorted(ran), sorted(
            "tests.integration." + name[:-3]
            for name in os.listdir(os.path.join(REPO_ROOT, "tests", self.TIER))
            if name.startswith("test") and name.endswith(".py")))

    def test_each_share_is_a_stage_and_together_they_are_the_tier(self):
        for tier in sg.SHARES:
            shares = [s["argv"][-1] for s in cg.STAGES
                      if s["argv"][1:4] == ["tests/_suite_gate.py", "--tier", tier]]
            self.assertEqual(shares, list(sg.SHARES[tier]))

    def test_two_files_of_one_name_run_once_and_in_one_share(self):
        """`unit` has folders in it, and a share finds its modules by the names of files."""
        two = [m for m in sg.share_modules("unit", "rest") if m.endswith(".test_gate")]
        self.assertEqual(len(two), 2)
        self.assertEqual(sg._files(two), ["test_gate.py"])
        table = dict(sg.SHARES["unit"], saving=sg.SHARES["unit"]["saving"] + (two[0],))
        with mock.patch.dict(sg.SHARES, {"unit": table}):
            self.assertEqual(sg.share_errors(), [
                "test_gate.py: files of this name in the tier unit stand in two shares"])

    def test_a_module_in_none_or_in_two_is_named_and_nothing_runs(self):
        table = sg.SHARES[self.TIER]
        twice = table["saving"][0]
        unknown = "tests.integration.test_no_such_module"
        rest = sg.share_modules(self.TIER, "rest")
        for change, said in (
                ({"rest": tuple(rest[1:])}, [rest[0] + " stands in 0 shares, not in one"]),
                ({"table": table["table"] + (twice,)},
                 [twice + " stands in 2 shares, not in one"]),
                ({"table": table["table"] * 2},
                 [table["table"][0] + " stands in 2 shares, not in one"]),
                ({"saving": table["saving"] + (unknown,)},
                 [unknown + " stands in a share, but is no module of the tier integration"]),
                ({"more": []}, ["the share more of the tier integration has no module"])):
            with self.subTest(said), self.broken(**change), \
                    mock.patch.object(sg, "run_tier") as run:
                self.assertEqual(sg.share_errors(), said)
                problems, ran, _failures, _cmd, _out = sg.gate_tier(self.TIER, share="table")
                self.assertEqual([(p[2], ran) for p in problems], [(x, 0) for x in said])
                run.assert_not_called()
        with self.broken(rest=()):
            self.assertEqual(len(sg.share_errors()), len(rest))

    def test_a_share_runs_its_own_modules_only_and_a_red_one_is_red(self):
        """A real run over a small tree, with a module that nobody has placed."""
        with tempfile.TemporaryDirectory(prefix="aw-shares-") as top:
            folder = os.path.join(top, "tests", self.TIER)
            os.makedirs(os.path.join(top, "tests", "fixtures"))
            os.makedirs(folder)
            for name in ("tests/__init__.py", "tests/%s/__init__.py" % self.TIER):
                open(os.path.join(top, *name.split("/")), "w").close()
            named = [m for modules in sg.SHARES[self.TIER].values() for m in modules or ()]
            for module in named + ["tests.integration.test_brand_new"]:
                name = module.rsplit(".", 1)[1]
                with open(os.path.join(folder, name + ".py"), "w", encoding="utf-8") as f:
                    f.write("import unittest\n\n\nclass T(unittest.TestCase):\n"
                            "    def test_x(self):\n        self.assertNotIn('new', %r)\n" % name)
            for rel in ("_suite_gate.py", "fixtures/suite-known-failures.json"):
                with open(os.path.join(REPO_ROOT, "tests", *rel.split("/")), "rb") as src, \
                        open(os.path.join(top, "tests", *rel.split("/")), "wb") as copy:
                    copy.write(src.read())
            said = {}
            for share in sg.SHARES[self.TIER]:
                done = subprocess.run(
                    [sys.executable, "tests/_suite_gate.py", "--tier", self.TIER,
                     "--share", share], cwd=top, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                said[share] = (done.returncode, done.stdout)
        for share, modules in sg.SHARES[self.TIER].items():
            code, text = said[share]
            self.assertEqual(code, 1 if modules is None else 0, text)
            self.assertIn("ran %d" % 1 if modules is None else "%d test(s) ran" % len(modules),
                          text)
        self.assertIn("UNDECLARED tests.integration.test_brand_new.T.test_x", said["rest"][1])

    def test_a_declared_failure_is_asked_only_of_its_own_share(self):
        """Else the other shares would call its row stale."""
        node = sg.SHARES[self.TIER]["table"][0] + ".T.test_x"
        ledger = {"schema": sg.LEDGER_SCHEMA, "rows": [
            {"node_id": node, "tier": self.TIER, "owner": "task 1", "reason": "x" * 90}]}
        green = {"ran": 3, "failures": [], "errors": []}
        with mock.patch.object(sg, "load_ledger", return_value=ledger), \
                mock.patch.object(sg, "run_tier", return_value=(green, "", "")):
            codes = {share: [p[0] for p in sg.gate_tier(self.TIER, share=share)[0]]
                     for share in sg.SHARES[self.TIER]}
        self.assertEqual(codes, {"table": ["STALE"], "saving": [], "typed": [],
                                 "rest": []})


if __name__ == "__main__":
    unittest.main()
