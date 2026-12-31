"""The CI workflow, the stage table, and the one documented bootstrap command.

Feature 260813-modular-core-adoption, task 78.

WHAT THIS GATE IS FOR
---------------------
A CI workflow is the single easiest artifact in a repository to make LOOK like
verification while measuring nothing. Task 78 found three separate ways that had
already happened here, before a line of YAML existed:

  * `python3 tests/_ceiling_gate.py` and `python3 tests/_modularity_rules.py` --
    both named in CONTRIBUTING.md as "the structural checkers", both named in
    docs/architecture.md's gate table, both named in the modular-development
    skill's finish-line list -- had NO `if __name__` dispatch. Running either
    imported a module, defined its functions and exited 0. Seven task worklogs
    recorded "rc=0" for them as evidence.
  * `python3 tests/_manifest_gen.py --check` ignored the flag entirely and fell
    through to the branch that prints the manifest, also exiting 0. It agreed
    with the committed file on the day it was measured, by luck.

Wiring those into a workflow as they stood would have produced a green CI badge
backed by three commands that could not fail. So this gate does not ask "is
there a workflow"; it asks the four questions that make a workflow mean
something, and every arm is proven to bite on a scratch copy.

  A. The workflow is well-formed and its supply chain is bounded -- explicit
     triggers, a timeout on every job, least-privilege permissions, and every
     `uses:` a first-party `actions/*` with an explicit ref.
  B. **The workflow runs the entrypoint and NOTHING else.** No `run:` line may
     name a gate command other than `tests/_ci_gate.py`. This is what makes the
     task's criterion -- "the workflow runs green via the same entrypoint
     locally" -- a mechanical property instead of a promise.
  C. **Every gate task 78 names is actually a stage**, matched through
     `_ci_gate.TASK_COVERAGE`, which maps the task's own words onto stage ids so
     a dropped stage fails by NAME rather than by silence.
  (Arms D/E/F live in the sibling `test_ci_gate_stages.py`; the shared reader
  lives in `_ci_workflow_support.py`.)

  D. **Every stage is EFFECTIVE, not vacuous.** Each harness a stage names must
     have a real `__main__` dispatch, and the three ratchet commands must go RED
     on a planted defect. This is the arm that would have caught the three
     no-op checkers, and it is behavioural: it runs the commands.
  E. **The one documented command is documented, once.** The bytes in
     `_bootstrap_gate.BOOTSTRAP_COMMAND` must appear in CONTRIBUTING.md and in
     the workflow, and the bootstrap profile must not contain the stage that
     clones -- which is the recursion guard, not a style rule.

Stdlib only (INV-6): the workflow is parsed with a small purpose-built reader
rather than PyYAML, which is not installed on a stock clone. The reader is
deliberately shallow -- it extracts the keys these arms assert on and nothing
else -- because a gate that needs a full YAML implementation to run is a gate
that stops running the day the dependency is unavailable.
"""


import itertools
import json
import os
import re
import unittest

from tests.gates._ci_workflow_support import (  # noqa: F401
    ENTRYPOINT_REL, GATE_COMMAND_PATTERNS, REPO_ROOT, START_REL, WORKFLOW,
    WORKFLOW_REL,
    _block, _read, _uncommented, bg, cg, job_bodies, job_names, run_lines, sg,
    top_level_keys, trigger_events, uses_refs)


class WorkflowIsWellFormedTest(unittest.TestCase):
    """Arm A — shape, triggers, timeouts, permissions, supply chain."""

    def setUp(self):
        self.text = _read(WORKFLOW_REL)

    def test_ciwf_the_workflow_file_exists_and_is_not_a_stub(self):
        self.assertTrue(os.path.isfile(WORKFLOW),
                        "%s is missing" % WORKFLOW_REL)
        self.assertGreater(len(self.text), 800,
                           "the workflow is a stub; a CI file nobody can read "
                           "is one nobody maintains")

    def test_ciwf_it_declares_a_name_triggers_and_jobs(self):
        keys = top_level_keys(self.text)
        for key in ("name", "on", "permissions", "jobs"):
            self.assertIn(key, keys, "the workflow declares no top-level %r" % key)

    def test_ciwf_it_runs_on_push_and_pull_request(self):
        events = trigger_events(self.text)
        for event in ("push", "pull_request"):
            self.assertIn(event, events,
                          "the workflow does not run on %s; declared events are "
                          "%s" % (event, events))

    def test_ciwf_every_job_carries_a_timeout(self):
        jobs = job_names(self.text)
        self.assertTrue(jobs, "no job found under jobs:")
        timeouts = re.findall(r"^\s*timeout-minutes:\s*(\d+)",
                              "\n".join(_block(self.text, "jobs")), re.M)
        self.assertEqual(len(timeouts), len(jobs),
                         "every job needs timeout-minutes and %d of %d have one "
                         "(%s): a hung step at 0.0%% CPU is the failure mode "
                         "this suite documents, and without a timeout it burns "
                         "the runner instead of reporting"
                         % (len(timeouts), len(jobs), ", ".join(jobs)))

    def test_ciwf_permissions_are_least_privilege(self):
        self.assertIn("contents: read",
                      "\n".join(_block(self.text, "permissions")),
                      "the workflow does not drop its token to contents: read")

    def test_ciwf_the_block_reader_does_not_confuse_on_keys_with_jobs(self):
        """The reader's own regression: `on:` and `jobs:` share an indent.

        A first draft of this gate scanned `^  (\\w+):` over the whole file,
        counted `push:` as a job, and reported "1 of 2 jobs have a timeout" —
        a failure message that was a lie about the file. Scoping is asserted
        here so the reader cannot silently regress to that.
        """
        self.assertEqual(job_names(self.text), list(cg.PARTS) + ["gate"])
        self.assertNotIn("push", job_names(self.text))
        self.assertIn("push", trigger_events(self.text))
        self.assertNotIn("gate", trigger_events(self.text))

    def test_ciwf_every_action_is_first_party_and_carries_an_explicit_ref(self):
        refs = uses_refs(self.text)
        self.assertTrue(refs, "the workflow uses no actions at all — if that is "
                              "deliberate, delete this assertion with a reason")
        for ref in refs:
            self.assertIn("@", ref, "%s has no version ref — an unpinned action "
                                    "is whatever its author pushed today" % ref)
            self.assertTrue(ref.startswith("actions/"),
                            "%s is a third-party action; this workflow is "
                            "first-party only, and the package installs no "
                            "dependencies to compromise" % ref)

    def test_ciwf_the_checkout_is_not_shallow(self):
        for part in cg.PARTS:
            self.assertRegex(job_bodies(self.text)[part], r"fetch-depth:\s*0\b",
                             "%s: the portability gate reasons about git "
                             "metadata and the branch commit range; a shallow "
                             "clone makes it under-report rather than fail" % part)


class WorkflowRunsOnlyTheEntrypointTest(unittest.TestCase):
    """Arm B — no gate command may live in the YAML. The drift-proof property."""

    def setUp(self):
        self.text = _read(WORKFLOW_REL)

    def test_ciwf_the_workflow_invokes_the_entrypoint(self):
        for job, body in job_bodies(self.text).items():
            self.assertTrue(
                any(ENTRYPOINT_REL in line for line in run_lines(body)),
                "no run: line of the job %s invokes %s — it runs something else"
                % (job, ENTRYPOINT_REL))

    def test_ciwf_no_run_line_names_a_gate_command_other_than_the_entrypoint(self):
        offenders = self._offenders(self.text)
        self.assertEqual(offenders, [],
                         "the workflow inlines gate command(s) instead of "
                         "calling %s: %s. A gate that exists only in YAML "
                         "cannot be run locally and drifts from CONTRIBUTING.md "
                         "the first time either side changes."
                         % (ENTRYPOINT_REL, offenders))

    def test_ciwf_arm_b_bites_on_an_inlined_suite_run(self):
        """Behavioural: plant the exact drift this arm exists to forbid."""
        planted = self.text.replace(
            "      - name: Run the gate",
            "      - name: Run the tests\n"
            "        run: python3 -m unittest discover -s tests/unit -t .\n"
            "      - name: Run the gate")
        self.assertNotEqual(planted, self.text, "the mutation did not apply")
        offenders = self._offenders(planted)
        self.assertTrue(offenders,
                        "arm B did not notice an inlined `-m unittest` run step")

    def test_ciwf_arm_b_bites_on_an_inlined_checker(self):
        planted = self.text.replace(
            "        run: python3 tests/_ci_gate.py",
            "        run: |\n"
            "          python3 tests/_ceiling_gate.py\n"
            "          python3 tests/_ci_gate.py")
        self.assertNotEqual(planted, self.text, "the mutation did not apply")
        self.assertTrue(self._offenders(planted),
                        "arm B did not notice an inlined structural checker "
                        "inside a block scalar")

    def test_ciwf_arm_b_does_not_fire_on_the_sanctioned_entrypoint(self):
        """The twin: the allowed command must stay LEGAL, or the arm bans CI."""
        self.assertEqual(
            self._offenders("jobs:\n  g:\n    steps:\n"
                            "      - run: python3 tests/_ci_gate.py\n"), [])

    def test_ciwf_setup_commands_are_not_mistaken_for_gates(self):
        """`git config` is setup. An arm that banned it would ban working CI."""
        self.assertEqual(
            self._offenders('jobs:\n  g:\n    steps:\n      - run: |\n'
                            '          git config --global user.name "x"\n'), [])

    @staticmethod
    def _offenders(text):
        found = []
        for line in run_lines(text):
            if ENTRYPOINT_REL in line:
                continue
            for pattern in GATE_COMMAND_PATTERNS:
                if re.search(pattern, line):
                    found.append(line)
                    break
        return found


class PartsAndLastJobTest(unittest.TestCase):
    """`ci.yml`: one job for each part, and one last job that `main` requires.

    GitHub takes a SKIPPED required check for a passed one, and it skips a job
    whose `needs` failed. So the last job must run whatever happened, wait for
    every part, and hand their results to `_ci_gate.verdict`
    (`test_ci_gate_stages.py` proves what that answers).
    """

    SETUP = ('git config --global user.name "agentware ci"',
             'git config --global user.email "ci@agentware.invalid"')
    LAST = {"name": "gate (tests/_ci_gate.py)", "runs-on": "ubuntu-24.04",
            "if": "${{ always() }}", "timeout-minutes": "5",
            "needs": "[%s]" % ", ".join(cg.PARTS), "steps": ""}
    LAST_STEP = """\
      - name: Every part ended with success
        if: ${{ always() }}
        env:
          NEEDS: ${{ toJSON(needs) }}
        run: python3 tests/_ci_gate.py --verdict "$NEEDS\""""

    #: These wait for another part, so that three Macs are enough (see StartWorkflowTest).
    WAITS = {"sweep-rest": "unit", "wide-rest": "sweep-first"}

    def setUp(self):
        self.text = _read(WORKFLOW_REL)

    @staticmethod
    def keys(body):
        """The job's own keys: a new one (`strategy`, `continue-on-error`) shows."""
        return dict(re.findall(r"(?m)^    ([a-z-]+): *(.*?) *$", body))

    def part_problems(self, part, body):
        bad = []
        want = {"name": "part (%s)" % part, "steps": "", "runs-on": "macos-latest",
                "timeout-minutes": "45"}
        if part in self.WAITS:
            want.update({"needs": "[%s]" % self.WAITS[part], "if": "${{ !cancelled() }}"})
        if self.keys(body) != want:
            bad.append("%s has the keys %s" % (part, self.keys(body)))
        if tuple(run_lines(body)) != self.SETUP + (
                "python3 tests/_ci_gate.py --part " + part,):
            bad.append("%s runs %s" % (part, run_lines(body)))
        if uses_refs(body) != ["actions/checkout@v4", "actions/setup-python@v5"] \
                or not re.search(r"(?m)^          fetch-depth: 0$", body) \
                or not re.search(r"(?m)^          python-version: '3\.13'$", body):
            bad.append("%s has another checkout or Python" % part)
        if re.search(r"(?m)^ *-? *(if|env|shell|continue-on-error):",
                     body.partition("\n    steps:")[2]):
            bad.append("a step of %s has a condition" % part)
        return bad

    def last_problems(self, body):
        bad = []
        if self.keys(body) != self.LAST:
            bad.append("the last job has the keys %s" % self.keys(body))
        if not body.rstrip().endswith("\n" + self.LAST_STEP) \
                or len(run_lines(body)) != 1 \
                or uses_refs(body) != ["actions/checkout@v4"] \
                or re.search(r"(?m)^ *-? *(shell|continue-on-error):", body):
            bad.append("the last job runs %s" % run_lines(body))
        return bad

    def problems(self, text):
        jobs, bad = job_bodies(text), []
        if list(jobs) != list(cg.PARTS) + ["gate"]:
            bad.append("the jobs are %s" % list(jobs))
        if set(top_level_keys(text)) != {"name", "on", "permissions",
                                         "concurrency", "jobs"}:
            bad.append("another key at the top: %s" % top_level_keys(text))
        for part in cg.PARTS:
            bad += self.part_problems(part, jobs.get(part, ""))
        return bad + self.last_problems(jobs.get("gate", ""))

    def test_ciwf_each_part_has_its_job_and_the_last_one_waits_for_all(self):
        self.assertEqual(self.problems(self.text), [])

    def test_ciwf_a_planted_fault_in_the_jobs_is_red(self):
        entry, always = "python3 tests/_ci_gate.py", "    if: ${{ always() }}\n"
        unit = self.text[self.text.index("  unit:\n"):self.text.index("  wide-first:\n")]
        needs, waits = ("needs: [%s]" % ", ".join(cg.PARTS),
                        "    needs: [unit]\n    if: ${{ !cancelled() }}\n")
        for old, new in (
                # a part that the last job does not wait for, or that is gone
                (needs, needs.replace(", wide-rest", "")),
                ("    " + needs + "\n", ""),
                # a second half that begins at once, or is skipped after a red part
                (waits, ""),
                (waits, "    needs: [unit]\n"),
                (waits, waits.replace("unit", "sweep-first")),
                (unit, ""),
                (unit, unit + unit.replace("unit", "more")),
                # the last job is skipped, or takes cancelled for green
                ("\n" + always, "\n"),
                ("\n" + always, "\n    if: ${{ !cancelled() }}\n"),
                ("\n" + always, "\n    if: ${{ !contains(needs.*.result, 'failure') }}\n"),
                ("    " + always, ""),
                ("${{ toJSON(needs) }}", "${{ toJSON(needs.unit) }}"),
                ("name: gate (tests/_ci_gate.py)", "name: gate"),
                # a red that does not count
                ('--verdict "$NEEDS"', '--verdict "$NEEDS" || true'),
                ("--part unit", "--part unit || true"),
                ("    name: part (unit)\n",
                 "    name: part (unit)\n    continue-on-error: true\n"),
                (entry + " --part unit", entry + " --part unit\n"
                 "        continue-on-error: true"),
                (entry + " --part unit", entry + " --part unit\n"
                 "        if: ${{ github.event_name == 'push' }}"),
                ("jobs:\n", "defaults:\n  run:\n    shell: bash {0} || true\njobs:\n"),
                # other commands, also behind the one that is allowed
                ("--part unit", "--part wide-rest"),
                ("--part unit", "--stage suite-unit-rest"),
                ("--part unit", "--part unit && python3 -m unittest tests.x"),
                ("run: " + entry + " --part unit",
                 "run: |\n          " + entry + " --part unit\n          true"),
                # no history, no limit, another machine in one job only
                (unit, unit.replace("fetch-depth: 0", "fetch-depth: 1")),
                (unit, unit.replace("    timeout-minutes: 45\n", "")),
                (unit, unit.replace("timeout-minutes: 45", "timeout-minutes: 90")),
                (unit, unit.replace("macos-latest", "ubuntu-24.04")),
                (unit, unit.replace("'3.13'", "'3.12'"))):
            self.assertEqual(self.text.count(old), 1, old)
            planted = self.text.replace(old, new)
            self.assertNotEqual(planted, self.text, old)
            self.assertTrue(self.problems(planted), "%r went unseen" % new)


class StartWorkflowTest(unittest.TestCase):
    """The same rules for `start.yml`, the workflow with the real programs.

    It installs something, so what it may install is written down here word for
    word: a new package, another version or a third-party action is red.
    """

    PYTHON = "python3 tests/_ci_gate.py --profile start"
    PROGRAMS = ("npm install --global --no-fund --no-audit "
                "@anthropic-ai/claude-code@2.1.358 @openai/codex@0.180.0")
    VERSIONS = "claude --version && codex --version"
    LINUX = ("sudo apt-get update -q && sudo apt-get install --yes -q "
             "bubblewrap socat",
             "printf '%s\\n' 'abi <abi/4.0>,' 'include <tunables/global>' "
             "'profile bwrap /usr/bin/bwrap flags=(unconfined) {' '  userns,' '}' "
             "| sudo tee /etc/apparmor.d/bwrap",
             "sudo apparmor_parser -r /etc/apparmor.d/bwrap")
    #: Every shell line of each job, in order.
    LINES = {
        "macos": (PROGRAMS, VERSIONS, PYTHON + " --part modules"),
        "macos-programs": (PROGRAMS, VERSIONS, PYTHON + " --part programs"),
        "macos-saver": (PROGRAMS, VERSIONS, PYTHON + " --part saver"),
        "linux": LINUX + (PROGRAMS, VERSIONS, PYTHON),
        "windows": (PROGRAMS, VERSIONS, PYTHON + " --part modules"),
        "windows-programs": (PROGRAMS, VERSIONS, PYTHON + " --part programs"),
        "windows-saver": (PROGRAMS, VERSIONS, PYTHON + " --part saver"),
    }
    #: GitHub asks for a check by its name. With another one here, a pull request waits
    #: for a job that never comes.
    NAMES = {
        "macos": "start (macos)",
        "macos-programs": "start (macos, the real programs)",
        "macos-saver": "start (macos, the saver)",
        "linux": "start (linux)",
        "windows": "start (windows)",
        "windows-programs": "start (windows, the real programs)",
        "windows-saver": "start (windows, the saver)",
    }

    def setUp(self):
        self.text = _read(START_REL)

    def jobs(self, text=None):
        return job_bodies(self.text if text is None else text)

    def problems(self, text):
        """What is wrong with the shell lines, the actions and the rights."""
        bad = []
        for job, want in self.LINES.items():
            lines = tuple(run_lines(self.jobs(text).get(job, "")))
            if lines != want:
                bad.append("%s runs %s" % (job, lines))
        bad += [r for r in uses_refs(text)
                if not re.match(r"^actions/[a-z-]+@v\d+$", r)]
        rights = [ln.strip() for ln in _block(text, "permissions") if ln.strip()]
        if rights != ["contents: read"] or re.search(
                r"^ +permissions:", _uncommented(text), re.M):
            bad.append("permissions: %s" % rights)
        return bad

    def test_start_the_jobs_of_each_system(self):
        self.assertEqual(sorted(self.jobs()), sorted(self.LINES))
        self.assertEqual({job: re.findall(r"(?m)^    name: (.+)$", body)
                          for job, body in self.jobs().items()},
                         {job: [name] for job, name in self.NAMES.items()})
        self.assertEqual({job.split("-")[0] for job in self.jobs()}, set(cg.SYSTEMS))
        for job, body in self.jobs().items():
            system = job.split("-")[0]
            self.assertRegex(body, r"(?m)^    timeout-minutes: \d+$")
            self.assertRegex(body, r"(?m)^    runs-on: %s-" % {
                "linux": "ubuntu"}.get(system, system))
            self.assertRegex(body, r"python-version: '3\.13'")
            self.assertRegex(body, r"fetch-depth: 0\b")

    def test_start_runs_after_a_push_and_for_a_pull_request(self):
        for event in ("push", "pull_request"):
            self.assertIn(event, trigger_events(self.text))

    def test_no_job_may_run_longer_than_45_minutes(self):
        """The limit holds; a job that gets too long is divided (`PARTS`, `SHARES`)."""
        for rel in (WORKFLOW_REL, START_REL):
            for job, body in job_bodies(_read(rel)).items():
                limit = re.findall(r"(?m)^    timeout-minutes: (\d+)$", body)
                self.assertEqual(len(limit), 1, job)
                self.assertLessEqual(int(limit[0]), 45, job)

    def test_start_each_part_runs_once_on_macos_and_on_windows(self):
        """A part without a job would be stages that never run there."""
        for system in ("macos", "windows"):
            parts = [re.findall(r"--part (\S+)", line) for job, body in self.jobs().items()
                     for line in run_lines(body) if job.split("-")[0] == system
                     and "_ci_gate.py" in line]
            self.assertEqual(sorted(parts), sorted([part] for part in cg.START_PARTS), system)
        self.assertNotIn("--part", _uncommented(self.jobs()["linux"]))

    def test_start_runs_exactly_these_lines_and_nothing_else(self):
        self.assertEqual(self.problems(self.text), [])

    def test_start_a_changed_line_action_or_right_is_red(self):
        for old, new in (
                ("codex@0.180.0", "codex@latest"),
                ("codex@0.180.0", "codex@0.180.0 left-pad@1.3.0"),
                ("--profile start", "--profile bootstrap"),
                ("actions/setup-python@v5", "someone/setup-python@v5"),
                ("actions/checkout@v4", "actions/checkout@main"),
                ("contents: read", "contents: write"),
                ("contents: read", "contents: read\n  packages: write"),
                ("    timeout-minutes: 45", "    permissions: write-all"),
                ("run: " + self.VERSIONS, "run: |\n          " + self.VERSIONS
                 + "\n          python3 -m unittest tests.x")):
            planted = self.text.replace(old, new)
            self.assertNotEqual(planted, self.text, old)
            self.assertTrue(self.problems(planted), "%r went unseen" % new)

    #: The one job that waits for another, so that five Macs are enough. With `success()`,
    #: which GitHub puts there by itself, a red saver would skip it.
    WAITS = "    needs: [macos-saver]\n    if: ${{ !cancelled() }}\n"

    def test_start_no_step_is_conditional_or_may_fail(self):
        """`if:` is a skip in YAML, `continue-on-error` a red that looks green."""
        text = _uncommented(self.text)
        self.assertEqual(text.count(self.WAITS), 1)
        self.assertIn(self.WAITS, _uncommented(self.jobs()["macos-programs"]))
        self.assertNotRegex(text.replace(self.WAITS, ""),
                            r"(?m)^\s*-?\s*(if|needs|continue-on-error):")
        self.assertNotIn("secrets.", _uncommented(self.text))

    def test_start_installs_the_versions_that_the_rows_expect(self):
        with open(os.path.join(REPO_ROOT, "tests", "fixtures",
                               "harness-present.json"), encoding="utf-8") as f:
            rows = json.load(f)["programs"]
        self.assertEqual(sorted(self.PROGRAMS.split()[5:]), sorted(
            "%s@%s" % (r["package"], r["version"]) for r in rows.values()))

    def test_start_ci_yml_still_installs_nothing(self):
        self.assertNotRegex(_uncommented(_read(WORKFLOW_REL)),
                            r"npm|pip|brew|apt-get|--profile")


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
        waits = "    needs: [macos-saver]\n"
        self.assertEqual(start.count(waits), 1)
        self.assertEqual(self.at_once(ci, start.replace(waits, "")), 6)
        self.assertEqual(self.at_once(ci, start.replace(waits, "    needs: [linux]\n")), 6)
        # through a job of another system it is still one after the other
        self.assertEqual(self.at_once(ci, start.replace(waits, "    needs: [linux]\n").replace(
            "    name: start (linux)\n", "    name: start (linux)\n" + waits)), 5)
        # and in ci.yml: a second half that does not wait asks for one more
        for part in ("unit", "sweep-first"):
            self.assertEqual(self.at_once(ci.replace("needs: [%s]" % part, ""), start), 6)


class StageTableCoversTheTaskTest(unittest.TestCase):
    """Arm C — every gate task 78 names resolves to a declared, runnable stage."""

    def test_ciwf_every_declared_coverage_phrase_maps_to_real_stages(self):
        ids = set(s["id"] for s in cg.STAGES)
        for phrase, stage_ids in cg.TASK_COVERAGE:
            self.assertTrue(stage_ids, "%r maps to no stage" % phrase)
            missing = [sid for sid in stage_ids if sid not in ids]
            self.assertEqual(missing, [],
                             "task 78 requires %r but stage(s) %s are not "
                             "declared" % (phrase, missing))

    def test_ciwf_the_coverage_table_names_every_gate_the_task_lists(self):
        """The task's own words, so a reviewer needs no second document."""
        required = ("the full suite", "the portability gate", "the parity gate",
                    "the body differ", "the constant differ",
                    "the modularity ratchet", "the negative test",
                    "steering lint")
        declared = [phrase for phrase, _ in cg.TASK_COVERAGE]
        for phrase in required:
            self.assertIn(phrase, declared,
                          "task 78 names %r and the coverage table does not"
                          % phrase)

    def test_ciwf_the_full_suite_is_a_run_for_each_tier_or_share(self):
        tiers = [s for s in cg.STAGES if s["id"].startswith("suite-")]
        self.assertEqual(sorted(s["id"] for s in tiers), sorted(
            "suite-" + t + share for t in cg.SUITE_TIERS
            for share in (["-" + name for name in cg.SHARES[t]] if t in cg.SHARES
                          else [""])))
        for stage in tiers:
            argv = stage["argv"]
            self.assertIn("tests/_suite_gate.py", argv,
                          "%s runs unittest directly, which implements 'all "
                          "pass' — this repository's definition of green is 'no "
                          "worse than the recorded baseline' "
                          "(tests/baselines/README.md)" % stage["id"])
            self.assertIn("--tier", argv)
            for word in stage["id"].split("-")[1:]:
                self.assertIn(word, argv)

    def test_ciwf_no_suite_stage_runs_a_whole_tree_discover(self):
        """The collection that intermittently hangs must not be reachable."""
        for stage in cg.STAGES:
            joined = " ".join(stage["argv"]) + " "
            self.assertNotIn("-s tests ", joined,
                             "%s collects tests/fixtures/ (tests/README.md)"
                             % stage["id"])
            self.assertNotIn("discover -s tests -t", joined)

    def test_ciwf_every_stage_belongs_to_at_least_one_profile(self):
        for stage in cg.STAGES:
            self.assertTrue(stage["profiles"],
                            "stage %s is in no profile, so nothing runs it"
                            % stage["id"])
            for profile in stage["profiles"]:
                self.assertIn(profile, cg.PROFILES)

    def test_ciwf_every_stage_states_why_it_exists(self):
        for stage in cg.STAGES:
            self.assertGreater(len(stage["why"]), 60,
                               "stage %s does not say what it protects; a gate "
                               "nobody can justify is one that gets deleted the "
                               "first time it is inconvenient" % stage["id"])

    def test_ciwf_stage_ids_are_unique(self):
        ids = [s["id"] for s in cg.STAGES]
        self.assertEqual(sorted(ids), sorted(set(ids)), "duplicate stage id")

    def test_ciwf_a_dropped_stage_is_reported_by_the_task_phrase(self):
        """Behavioural: remove a stage and confirm arm C names the task's words."""
        surviving = set(s["id"] for s in cg.STAGES if s["id"] != "portability")
        broken = [(p, ids) for p, ids in cg.TASK_COVERAGE
                  if any(i not in surviving for i in ids)]
        self.assertEqual([p for p, _ in broken], ["the portability gate"])


if __name__ == "__main__":
    unittest.main()
