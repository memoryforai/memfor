#!/usr/bin/env python3
"""THE CI ENTRYPOINT -- one command that runs every gate CI runs, in CI's order
(feature 260813-modular-core-adoption, task 78).

    python3 tests/_ci_gate.py                      # everything CI runs
    python3 tests/_ci_gate.py --part unit          # what one Mac of CI runs of it
    python3 tests/_ci_gate.py --profile bootstrap  # "does this clone work?"
    python3 tests/_ci_gate.py --profile start      # on macOS, Linux and Windows
    python3 tests/_ci_gate.py --stage portability  # one stage
    python3 tests/_ci_gate.py --list               # the declared stage table

WHY AN ENTRYPOINT AND NOT A YAML SCRIPT
---------------------------------------
Task 78's acceptance criterion is *"the workflow runs green via the same
entrypoint locally"*, and the only way to make that mechanically true rather
than aspirational is for the workflow to contain no gate commands at all. A
`.github/workflows/*.yml` that inlines `python3 -m unittest discover ...` is a
second, unversioned definition of "the checks", runnable only inside GitHub, and
it drifts the first time a gate is added: the contributor updates CONTRIBUTING.md
and forgets the YAML, or updates the YAML and nobody can reproduce the red
locally. So the stage table lives HERE, in Python, under the same review as the
gates it runs, and `.github/workflows/ci.yml` calls exactly this file.
`tests/gates/test_ci_workflow.py` arm B enforces that -- it FAILS if any `run:`
line in the workflow names a gate command other than this entrypoint.

WHY A STAGE IS A DECLARED ROW AND NOT A FUNCTION
------------------------------------------------
Each stage names the shell command an operator would type, so the CI log and the
local terminal print the same line, and a red stage is reproduced by copying one
line out of the output. Nothing here wraps a gate in a Python API that could
diverge from the command a contributor is told to run.

THE VACUOUS-COMMAND PROBLEM THIS TABLE EXISTS TO AVOID
------------------------------------------------------
Task 78 found that three of the five commands CONTRIBUTING.md documented as "the
structural checkers" measured NOTHING: `tests/_ceiling_gate.py` and
`tests/_modularity_rules.py` had no `if __name__` dispatch, so running them
imported a module and exited 0; `tests/_manifest_gen.py --check` ignored the flag
and dumped the manifest to stdout, also exiting 0. Wiring those into CI as they
stood would have produced a workflow that was green by construction. They were
fixed in the same change, and `test_ci_workflow.py` arm D now proves every
harness a stage names has a real `__main__` dispatch AND that the ratchet
commands go red on a planted defect -- because "the gate ran" and "the gate could
have failed" are different claims and only the second one is worth anything.

WHY THE SUITE IS ONE RUN FOR EACH TIER, OR FOR EACH SHARE OF IT
---------------------------------------------------------------
`unittest discover -s tests` over the whole tree collects `tests/fixtures/`
(fixture DATA, including SWE task repos carrying their own graders) and
INTERMITTENTLY HANGS -- observed repeatedly, each time stalling 40+ minutes at
0.0% CPU with a static log, which is the worst shape a CI step can take because a
hang is indistinguishable from a slow pass until someone checks CPU. The
tier-scoped runs collect the same corpus and none of the fixture data
(`tests/README.md`). Children also inherit `AGENTWARE_NESTED_UNITTEST=1` so no
verb under test re-spawns the suite inside itself.

Read-only with respect to the repository. No network. Standard library only.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.realpath(__file__))
REPO_ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from _start_profile import (  # noqa: E402,F401  (handed on)
    ALONE_ON_WINDOWS, NEEDS_REAL_PROGRAMS, START_MODULES, START_PARTS, SYSTEMS,
    leave_to_start_yml, part_of, runs_beside, system_name)
from _parity_sweep import SHARES as SWEEP_SHARES  # noqa: E402
from _suite_gate import SHARES  # noqa: E402

#: The profiles a stage can belong to. `full` is what CI and a contributor run;
#: `bootstrap` is the fast subset that answers only "is this clone WORKING?" and
#: is what a fresh clone runs (see `tests/_bootstrap_gate.py`). Keeping the
#: bootstrap set small is not an optimisation -- it is what stops the fresh-clone
#: stage from re-entering the full gate inside the clone it just made.
FULL = "full"
BOOTSTRAP = "bootstrap"
#: What must hold on macOS, Linux AND Windows, with the real harness programs:
#: `.github/workflows/start.yml` runs it, on macOS and Windows in several jobs.
START = "start"
PROFILES = (FULL, BOOTSTRAP, START)

#: So many long stages run side by side at most. GitHub's computers have three or
#: four cores, and one after the other they went over the time limit of the job.
LANES = 4

#: The tiers of the test corpus, in the order CI runs them: cheapest and most
#: localising first, so a broken build fails in two minutes rather than ten.
SUITE_TIERS = ("unit", "gates", "integration", "e2e")


#: THE PARTS OF THE PROFILE `full`, one Mac for each: `ci.yml` has one job with
#: the id of each part and a last job that asks `verdict`. Every stage of `full`
#: stands in exactly one part, or `--part` runs nothing (`part_errors`). On one Mac
#: the sweep shared three cores with the tiers, and a limit inside a test fell.
#: Sweep and wide are two parts each since 31 December 2026, when they took 41 and 43 of
#: the 45 minutes. `ci.yml` lets the second one wait, so three Macs are still enough.
PARTS = {
    "sweep-first": ("parity-sweep-first",),
    "unit": ("steering-lint", "module-manifest", "ceilings", "layer-direction",
             "test-ownership", "parity", "parity-probes", "portability", "object-store",
             "neutrality-redaction", "body-differ", "constant-differ", "solo-parity",
             "commit-series", "modularity-negative", "bootstrap", "suite-unit-saving",
             "suite-unit-rest"),
    "wide-first": ("suite-integration-table", "suite-integration-saving"),
    "sweep-rest": ("parity-sweep-rest",),
    "wide-rest": ("suite-gates", "suite-integration-typed", "suite-integration-rest",
                  "suite-e2e"),
}


def _stage(sid, title, argv, profiles, why, systems=SYSTEMS, show=False,
           beside=False):
    """One CI stage. `argv` is the command an operator would type, verbatim.

    `show`: print the output while it comes, also when it is green, because it is
    a measurement and a job that is cut off at its time limit must not lose it.
    `beside`: a long one. It runs beside others, in a home of its own.
    """
    return {"id": sid, "title": title, "argv": list(argv),
            "profiles": tuple(profiles), "why": why,
            "systems": tuple(systems), "show": show, "beside": beside}


def _start_id(module):
    return "start-" + module.rsplit(".", 1)[1][len("test_"):]


def _start_stages():
    """One stage per module, so a red one is named and timed by itself."""
    return [
        _stage(_start_id(module),
               "start profile: %s" % module,
               ("python3", "tests/_suite_gate.py", "--module", module), (START,),
               "%s must hold on %s; a red, a skipped or a missing test ends the "
               "job. %s" % (module, ", ".join(systems), reason),
               systems, module in NEEDS_REAL_PROGRAMS,
               runs_beside(module, system_name()))
        for module, systems, reason in START_MODULES
    ]


def _sweep_stages():
    """The parity sweep, one stage for each share of its rows (`SHARES` there)."""
    return [
        _stage("parity-sweep-" + share, "parity mutation sweep (share %s)" % share,
               ("python3", "tests/_parity_sweep.py", "--share", share, "--jobs", "4"),
               (FULL,),
               "THE proof behind the parity ledger: each row's mutation is "
               "applied in a throwaway clone and its named test must go RED. "
               "The first run of this stage found eight rows whose named test "
               "could not observe the capability at all and one capability "
               "nothing guarded. All shares together hold every curated row.",
               beside=True)
        for share in SWEEP_SHARES
    ]


def _suite_stages():
    """The full suite as tier-scoped runs -- never a whole-tree discover. A tier that is
    too long for one run is one stage for each of its shares (`SHARES`).

    Each tier goes through `tests/_suite_gate.py` rather than straight to
    `unittest`, because this repository's definition of green is "no worse than
    the recorded baseline", never "all pass" (`tests/baselines/README.md`, and
    the plan's Constraints). Reading unittest's exit code implements the other
    definition and would make CI red on day one for the one declared
    pre-existing failure that plan task 89 already owns. The ledger it applies
    is shrink-only and bites in both directions.
    """
    return [
        _stage("-".join(("suite", tier) + share),
               "test suite: %s tier" % ", ".join((tier,) + share),
               ("python3", "tests/_suite_gate.py", "--tier", tier)
               + (("--share",) + share if share else ()), (FULL,),
               "the %s tier of the corpus, gated against the declared "
               "known-failure ledger; tier-scoped runs rather than one "
               "whole-tree discover, which collects tests/fixtures/ and "
               "intermittently hangs" % tier, beside=True)
        for tier in SUITE_TIERS
        for share in ([(name,) for name in SHARES[tier]] if tier in SHARES else [()])
    ]


#: THE STAGE TABLE. Order is execution order: first the stages that run alone, then
#: those that run beside others begin in this order. Every row is a command; nothing is
#: a Python call, so the CI log and a local terminal print the same thing.
STAGES = tuple(
    [
        _stage("steering-lint", "steering lint (--strict)",
               ("python3", "scripts/agentware", "steering", "lint", "--strict"),
               (FULL, BOOTSTRAP),
               "R-PKG-04: every steering rule is atomic, id'd and within the "
               "character budget. Runs first because it is seconds and a "
               "malformed rule file breaks every agent session."),
        _stage("module-manifest", "module manifest is current",
               ("python3", "tests/_manifest_gen.py", "--check"),
               (FULL, BOOTSTRAP),
               "R-MOD-07: catalog/modules.json is byte-identical to a "
               "regeneration, so a file cannot be added without being claimed."),
        _stage("ceilings", "modularity ratchet: ceilings",
               ("python3", "tests/_ceiling_gate.py"), (FULL, BOOTSTRAP),
               "R-MOD-03/04: no file over its layer cap, no function over 120 "
               "lines or 12 branches, residual declared and shrink-only."),
        _stage("layer-direction", "modularity ratchet: layer direction",
               ("python3", "tests/_modularity_rules.py"), (FULL, BOOTSTRAP),
               "R-MOD-02/05: no module-level upward import across the layer "
               "order, no grab-bag module name; residual shrink-only."),
        _stage("test-ownership", "modularity ratchet: test ownership",
               ("python3", "tests/_test_ownership.py"), (FULL, BOOTSTRAP),
               "R-MOD-06: every agentware_lib module is owned by "
               "tests/unit/<layer>/test_<stem>.py; residual shrink-only."),
        _stage("parity", "parity gate",
               ("python3", "tests/_parity_manifest.py", "--check"),
               (FULL, BOOTSTRAP),
               "R-MOD-08: every declared capability carries a manifest row with "
               "its status, and every excluded row carries a passing absence "
               "probe."),
        # `--debt` is REQUIRED, not optional tuning: without it the gate reports
        # the six declared, pre-existing donor-fixture findings and CI is red on
        # day one for something no contributor introduced. The ledger is
        # shrink-only and may never forgive an `operator_product` finding, so
        # running under it subtracts history without weakening the rule.
        _stage("parity-probes", "parity mutation probes are runnable",
               ("python3", "tests/_parity_sweep.py", "--check"),
               (FULL, BOOTSTRAP),
               "Task 79: every curated row's mutation is a spec over the closed "
               "grammar, addressed at a path the tree still has and not at the "
               "row's own test. Milliseconds, no clone -- it catches a probe "
               "gone stale from a rename before the sweep spends five minutes "
               "reporting the same thing as a no-op."),
        _stage("portability", "portability gate (under the debt ratchet)",
               ("python3", "tests/_portability_gate.py", "--debt"), (FULL,),
               "The shipped tree is vendor- and operator-neutral across all "
               "five surfaces (working tree, filenames, empty dirs, git "
               "metadata, commit range)."),
        _stage("object-store", "object store gained only local authorship",
               ("python3", "tests/_portability_store.py"), (FULL,),
               "Task 83: every commit the object store holds beyond the base "
               "ref, classified by the weakest `git push` that could publish "
               "it. The commit-RANGE surface walks reachability from the branch "
               "and stops; a store keeps every abandoned rewrite and fetched "
               "tip, and `push --all` publishes by REF, not by what the branch "
               "reaches. It is how task 82's pre-rewrite identity was found "
               "still sitting on a refs/heads/ backup after the branch itself "
               "was proven clean."),
        _stage("neutrality-redaction", "committed captures carry no vendor token",
               ("python3", "tests/_neutrality_redact.py"), (FULL, BOOTSTRAP),
               "Task 83: the WRITE side of the portability gate. Three frozen "
               "captures (a donor test-run baseline and two node-id freezes) "
               "committed a vendor token no wave could clear, because a capture "
               "cannot be regenerated at a moved head. This runs the same "
               "needle set the scan uses over every capture artifact, so the "
               "redactor and the gate that grades it cannot drift. Cheap enough "
               "for the bootstrap profile; the builtin zero-tolerance class "
               "runs even where the private needle file is absent."),
        _stage("body-differ", "body differ",
               ("python3", "tests/_body_differ.py", "--check"), (FULL,),
               "No ported definition landed with a body THINNER than its "
               "adjudicated winner -- the loss class no surface gate can see."),
        _stage("constant-differ", "constant differ",
               ("python3", "tests/_constant_differ.py", "--check"), (FULL,),
               "No module constant silently took the other tree's literal; the "
               "16 divergent-value constants stay pinned to their decided side."),
        _stage("solo-parity", "solo parity against aw-pre-merge (team unset)",
               ("python3", "tests/_solo_parity.py", "--verify"), (FULL,),
               "Task 81: with team mode UNSET, a fresh clone of the merged "
               "tree behaves identically to aw-pre-merge -- no parser node or "
               "action lost, no help string silently rewritten, and a scripted "
               "read-only session byte-identical on both sides. The only gate "
               "that RUNS both CLIs; it is how the `config` report's dropped "
               "skill_promote line was found. Skips (rc 0) where the tag is "
               "absent, which is the state of a shallow checkout."),
        _stage("commit-series", "commit series is publishable",
               ("python3", "tests/_commit_series.py"), (FULL,),
               "Task 82: the published series carries ONE operator identity in "
               "the author field, the committer field and every trailer; every "
               "date sits inside the declared window; every subject describes "
               "an engineering change; and the series is linear and never "
               "shorter than its floor. The portability gate scans the commit "
               "range for vendor TOKENS -- nothing scanned the SHAPE of the "
               "series, which is where a second identity and a tool's "
               "attribution line survive a perfectly scrubbed working tree. "
               "Commits merged after the series are graded by its "
               "`contributions` arm, which admits other authors and merges."),
        _stage("modularity-negative", "modularity negative test",
               ("python3", "-m", "unittest",
                "tests.gates.test_modularity_negative", "-v"), (FULL,),
               "The anti-monolith rules REJECT a violating change -- run "
               "explicitly as well as via the gates tier, because a rule with "
               "no proof that it can fail is an allowlist with better prose."),
        _stage("bootstrap", "fresh-clone bootstrap (from an empty directory)",
               ("python3", "tests/_bootstrap_gate.py", "--from-empty"), (FULL,),
               "A brand-new clone reaches a working state with ONE documented "
               "command, no dependency install and no network. Runs the "
               "bootstrap profile INSIDE the clone -- which is why that profile "
               "must not contain this stage."),
        _stage("clone-health", "clone health (hermetic init + audit)",
               ("python3", "tests/_bootstrap_gate.py", "--health"),
               (BOOTSTRAP,),
               "The health sequence itself: --help renders, init scaffolds, "
               "index validate passes, recall answers, audit is clean -- all "
               "against a temp HOME so the operator's real config is untouched."),
    ] + _sweep_stages() + _suite_stages() + _start_stages()
)

#: TASK 78's OWN WORDS -> the stages that discharge them. The task names eight
#: things the workflow must run plus the fresh-clone proof; this table is how a
#: reviewer checks the workflow still runs all nine WITHOUT re-reading the plan,
#: and how `test_ci_workflow.py` arm C fails by NAME when a stage is dropped.
#: A phrase with no stage, or a stage id that does not exist, is a gate failure.
TASK_COVERAGE = (
    ("the full suite", tuple(s["id"] for s in _suite_stages())),
    # TASK 83 widened this phrase rather than adding a tenth row: the task-12
    # gate, the object-store surface and the write-side redactor are three
    # halves of ONE claim (this tree is publishable), and listing them here is
    # what makes dropping any of them fail by name instead of by silence.
    ("the portability gate",
     ("portability", "object-store", "neutrality-redaction")),
    ("the parity gate", ("parity", "parity-probes", *(s["id"] for s in _sweep_stages()))),
    ("the body differ", ("body-differ",)),
    ("the constant differ", ("constant-differ",)),
    ("the modularity ratchet",
     ("ceilings", "layer-direction", "test-ownership", "module-manifest")),
    ("the negative test", ("modularity-negative",)),
    ("steering lint", ("steering-lint",)),
    ("a fresh clone reaches a working state with one documented command",
     ("bootstrap",)),
)


def part_errors(parts=None, stages=None):
    """What is wrong with PARTS: a stage of `full` in no part or in two, say."""
    parts = PARTS if parts is None else parts
    full = [s["id"] for s in (STAGES if stages is None else stages)
            if FULL in s["profiles"]]
    placed = [sid for ids in parts.values() for sid in ids]
    return (["stage %s stands in %d parts, not in one" % (sid, placed.count(sid))
             for sid in full if placed.count(sid) != 1]
            + ["%s is no stage of the profile full" % sid
               for sid in sorted(set(placed) - set(full))]
            + ["part %s has no stage" % name for name in parts if not parts[name]])


def verdict(needs):
    """The last job of ci.yml: print each job of GitHub's `needs` (JSON); 0 or 1.

    Only the word `success` is green. A part that is missing, failed, cancelled or
    skipped is not, and neither is any further job that the last one waits for.
    """
    try:
        said = {job: row.get("result") for job, row in json.loads(needs).items()}
    except (ValueError, AttributeError):
        said = {}
    said = dict({name: "not in `needs`" for name in PARTS}, **said)
    ok = all(word == "success" for word in said.values())
    sys.stdout.write("".join("%s: %s\n" % row for row in said.items())
                     + "ci gate: %s\n" % ("every part is green" if ok else "NOT green"))
    return 0 if ok else 1


def _ids_of(profile, only, part):
    """The ids of the stages in a part. ValueError if the call does not fit together."""
    names = {FULL: tuple(PARTS), START: START_PARTS}.get(profile, ())
    wrong = part_errors() if profile == FULL else []
    if only:
        wrong.append("--part goes with no --stage")
    if part not in names:
        wrong.append("the profile %s has no part %s" % (profile, part))
    if wrong:
        raise ValueError("nothing was run: " + "; ".join(wrong))
    if profile == FULL:
        return PARTS[part]
    return [_start_id(m) for m, _systems, _why in START_MODULES if part_of(m) == part]


def stages_for(profile=FULL, only=(), part=None):
    """The stages to run, in table order, for a profile, a part or some ids."""
    of_it = None if part is None else _ids_of(profile, only, part)
    chosen = [s for s in STAGES if profile in s["profiles"]
              and system_name() in s["systems"]
              and (part is None or s["id"] in of_it)]
    if only:
        wanted = set(only)
        unknown = sorted(wanted - set(s["id"] for s in STAGES))
        if unknown:
            raise ValueError("unknown stage(s): %s" % ", ".join(unknown))
        chosen = [s for s in STAGES if s["id"] in wanted]
    return chosen


def child_env(env=None):
    """Environment for a stage child.

    `AGENTWARE_NESTED_UNITTEST=1` is not a speed knob: two verbs measure a test
    pass-rate by shelling `unittest discover -s tests` over the WHOLE tree, and a
    suite run that reaches one of them re-enters the hanging collection inside
    itself (`tests/gates/test_suite_recursion_guard.py`). CI sets it on the
    parent so no stage can start unguarded.
    """
    out = dict(os.environ if env is None else env)
    out["AGENTWARE_NESTED_UNITTEST"] = "1"
    out.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return out


def _bash():
    if os.name != "nt":
        return "bash"
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))
    from agentware_lib.core.gitio import git_bash
    return git_bash()                     # a bare `bash` may be the WSL launcher


def own_home(argv, env):
    """(argv, env) of the same command in a home and a temporary folder of its own.

    Two stages that run side by side would else write into one home. The new folder
    lies beside the one of this process, not in it: a socket and a path on Windows
    must stay short. `clean.sh` hands nothing on, so what `child_env` sets goes along.
    """
    work = os.path.dirname(env.get("AGENTWARE_TESTS_CLEAN") or "")
    if os.path.basename(work).startswith("aw-clean-"):
        env = dict(env, TMPDIR=os.path.dirname(work))
    keep = ["%s=%s" % (k, env[k]) for k in
            ("AGENTWARE_NESTED_UNITTEST", "PYTHONDONTWRITEBYTECODE")]
    return [_bash(), os.path.join(HERE, "clean.sh"), "env"] + keep + argv, env


def run_stage(stage, root=None, env=None, echo=True):
    """Run one stage as a subprocess. Returns a result dict; never raises."""
    root = root or REPO_ROOT
    argv, env = list(stage["argv"]), child_env(env)
    if argv and argv[0] == "python3":
        argv[0] = sys.executable          # honour the interpreter we run under
    if stage["beside"]:
        argv, env = own_home(argv, env)
    started, live = time.monotonic(), echo and stage["show"]
    sys.stdout.flush()
    proc = subprocess.run(argv, cwd=root, env=env, stdin=subprocess.DEVNULL,
                          stdout=None if live else subprocess.PIPE,
                          stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    output = proc.stdout or ""
    result = {"id": stage["id"], "title": stage["title"],
              "command": " ".join(stage["argv"]), "returncode": proc.returncode,
              "ok": proc.returncode == 0,
              "seconds": round(time.monotonic() - started, 1),
              "output": output}
    if echo:
        # One write, or the lines of two stages that end together get mixed.
        sys.stdout.write("%s %-34s %6.1fs  %s\n%s"
                         % ("PASS" if result["ok"] else "FAIL", stage["id"],
                            result["seconds"], result["command"],
                            "" if result["ok"] else _tail(output)))
        sys.stdout.flush()
    return result


def _tail(output, lines=25):
    """The last few lines of a failed stage, indented, so CI logs stay readable."""
    kept = [ln for ln in output.splitlines() if ln.strip()][-lines:]
    return "".join("     | %s\n" % ln for ln in kept)


def run(profile=FULL, only=(), fail_fast=False, echo=True, part=None):
    """Run a profile. Returns (results in the order of the table, ok).

    The stages that run alone come first, one by one; then the long ones, side by
    side. A line is printed when its stage has ended.
    """
    planned, done = stages_for(profile, only, part), {}

    def one(stage):
        if not (fail_fast and any(not r["ok"] for r in list(done.values()))):
            done[stage["id"]] = run_stage(stage, echo=echo)

    for stage in planned:
        if not stage["beside"]:
            one(stage)
    with ThreadPoolExecutor(max(1, min(LANES, os.cpu_count() or 1))) as pool:
        list(pool.map(one, [s for s in planned if s["beside"]]))
    results = [done[s["id"]] for s in planned if s["id"] in done]
    return results, all(r["ok"] for r in results)


def _summary(results, profile, seconds):
    failed = [r for r in results if not r["ok"]]
    head = ("ci gate (%s): %d stage(s), %d failed, %.1fs\n"
            % (profile, len(results), len(failed), seconds))
    if not failed:
        return head
    return head + "".join("  FAILED %s: %s\n" % (r["id"], r["command"])
                          for r in failed)


def is_clean(env=None):
    """Was this process started by `tests/clean.sh`, and is its home still that one?

    Both are asked, because a stage may give its child another home: the mark
    alone would then speak for a folder that nobody has checked.
    """
    env = os.environ if env is None else env
    mark, home = env.get("AGENTWARE_TESTS_CLEAN"), env.get("HOME")
    try:
        return bool(mark and home and os.path.samefile(mark, home))
    except OSError:
        return False


def through_wrapper(argv):
    """Run this file again inside `tests/clean.sh`; returns its exit code.

    So the full gate gives the same result in a chat, in a terminal and in CI,
    and no stage can reach the settings of the person who started it.
    """
    bash = _bash()
    if not bash:
        sys.stderr.write("ci gate: Git Bash is missing, nothing was run\n")
        return 2
    return subprocess.call([bash, os.path.join(HERE, "clean.sh"), sys.executable,
                            os.path.abspath(__file__)] + list(argv))


def print_list(as_json):
    rows = [{"id": s["id"], "title": s["title"], "profiles": s["profiles"],
             "systems": s["systems"], "command": " ".join(s["argv"]), "why": s["why"]}
            for s in STAGES]
    if as_json:
        sys.stdout.write(json.dumps(rows, indent=2) + "\n")
        return 0
    for row in rows:
        sys.stdout.write("%-22s %-12s %s\n"
                         % (row["id"], ",".join(row["profiles"]), row["command"]))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="tests/_ci_gate.py",
        description="Run every gate CI runs, in CI's order, from one command.")
    ap.add_argument("--profile", choices=PROFILES, default=FULL,
                    help="which set of stages to run (default: full)")
    ap.add_argument("--stage", action="append", default=[], metavar="ID",
                    help="run only this stage (repeatable)")
    ap.add_argument("--part", choices=tuple(PARTS) + START_PARTS,
                    help="run only this part: of the profile full %s, of start %s"
                         % (", ".join(PARTS), ", ".join(START_PARTS)))
    ap.add_argument("--verdict", metavar="JSON",
                    help="run nothing: 0 only if each part ended with success in "
                         "GitHub's `needs` (the last job of ci.yml)")
    ap.add_argument("--list", action="store_true",
                    help="print the declared stage table and exit")
    ap.add_argument("--fail-fast", action="store_true",
                    help="stop at the first red stage (default: run them all, "
                         "so one failure does not hide four others)")
    ap.add_argument("--json", action="store_true", help="emit JSON results")
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))

    if args.verdict is not None:
        return verdict(args.verdict)
    if args.list:
        return print_list(args.json)
    try:
        planned = stages_for(args.profile, tuple(args.stage), args.part)
    except ValueError as exc:
        sys.stderr.write("%s\n" % exc)
        return 2
    name = args.profile + (", part %s" % args.part if args.part else "")
    if not args.json:
        sys.stdout.write("ci gate: profile=%s, %d stage(s)\n"
                         % (name, len(planned)))
        if any(s["id"].startswith("suite-") for s in planned):
            sys.stdout.write("".join(
                "left to start.yml, needs the real programs: %s\n" % m
                for m in NEEDS_REAL_PROGRAMS))
    started = time.monotonic()
    results, ok = run(args.profile, tuple(args.stage), args.fail_fast,
                      echo=not args.json, part=args.part)
    if args.json:
        sys.stdout.write(json.dumps(
            {"profile": args.profile, "ok": ok, "stages": results},
            indent=2) + "\n")
    else:
        sys.stdout.write(_summary(results, name, time.monotonic() - started))
    return 0 if ok else 1


if __name__ == "__main__":
    if os.name == "nt":     # a stage prints signs that the code page lacks
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main() if is_clean() else through_wrapper(sys.argv[1:]))
