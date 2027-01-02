#!/usr/bin/env python3
"""Run ONE test tier and gate it against the declared known-failure ledger.

Feature 260813-modular-core-adoption, task 78.

    python3 tests/_suite_gate.py --tier unit
    python3 tests/_suite_gate.py --tier gates --ledger <path>
    python3 tests/_suite_gate.py --tier integration --share rest
    python3 tests/_suite_gate.py --module tests.gates.test_clean_wrapper

With `--share` it runs a part of a tier that is too long for one run (`SHARES`).

With `--module` it runs one module of the profile `start` (`tests/_ci_gate.py`).
No ledger there: a red test, a SKIPPED test or no test at all is a failure.

WHY THIS EXISTS
---------------
`tests/baselines/README.md` states this repository's definition of green in bold:
**"Green means 'no worse than the recorded baseline', never 'all pass'."** The
plan's Constraints section says the same thing. A CI stage that shells
`python3 -m unittest discover -s tests/<tier> -t .` and reads its exit code
implements the OTHER definition, and the difference is not academic: the suite
carries one declared pre-existing failure (owned by plan task 89), so such a
stage is red on day one for something no contributor introduced. A CI that is
permanently red is one everybody learns to scroll past, which costs more than
having no CI at all — the first real regression arrives into a red build and
nobody notices.

So the tier runner subtracts the DECLARED red and nothing else, exactly as
`_ceiling_gate`, `_modularity_rules`, `_test_ownership` and `_portability_debt`
subtract their declared residuals. The ledger is
`tests/fixtures/suite-known-failures.json` and it is a RATCHET, not an
allowlist — it bites in both directions:

  * a failure with no row is a gate failure. A new break cannot hide behind an
    old one, which is the property that makes subtraction safe at all.
  * a declared failure that has started PASSING is ALSO a gate failure, naming
    the row to delete. Without this half, a row outlives its defect and the
    ledger silently becomes a list of tests nobody notices are excused.

There is no flag to skip the ledger and no flag to widen it at runtime.

WHY IT DOES NOT PARSE THE TIER'S STDOUT
----------------------------------------
The obvious implementation shells `unittest discover` and scrapes its
`FAIL:`/`ERROR:` header lines. That was the first cut here and it is WRONG, which
this tree proves within one run: `tests/gates/test_modularity_negative.py` plants
violations in a scratch tree and runs sub-suites over it, and their output —
including their own `FAIL:` headers and a `FAILED (failures=1)` summary — lands in
the parent's stdout. A scraper attributes a CHILD's deliberate, expected red to
the PARENT tier and reports a phantom undeclared failure. A gate that
misattributes is worse than one that under-reports, because the name it prints
sends the reader somewhere real and wrong.

So the tier still runs in a SUBPROCESS — `discover` imports every module in the
tier and several mutate process-global state, so an in-process run would make the
result depend on which tier ran first — but the child reports through
`TestResult` and `test.id()`, written as JSON to a file descriptor of its own.
Nested output cannot reach that channel, and a node id from `test.id()` is exact
rather than reconstructed.

Read-only. No network. Standard library only.
"""

import argparse
import json
import os
import re
import tempfile
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
REPO_ROOT = os.path.dirname(HERE)

LEDGER_SCHEMA = "agentware/suite-known-failures@1"
DEFAULT_LEDGER = os.path.join(HERE, "fixtures", "suite-known-failures.json")

TIERS = ("unit", "gates", "integration", "e2e")

#: A TIER THAT IS TOO LONG FOR ONE RUN, in shares that run side by side: {tier: {share:
#: its modules}}. None means every module that no other share names, so a new module has
#: its place by itself. `share_errors`: each module stands in exactly one, or nothing runs.
#: As one run `integration` took 38 minutes of GitHub's Mac on 29 December 2026 while the
#: other cores had nothing to do, more than half of it for one table, `test_private_stays`.
#: `unit` took 39 minutes on 31 December 2026; "saving" is half of that. "typed", what a
#: person types in real processes, is half of what was left of `integration` then.
SHARES = {
    "unit": {
        "saving": (
            "tests.unit.ops.test_saveadded",
            "tests.unit.ops.test_savehidden",
            "tests.unit.ops.test_savekeys",
            "tests.unit.ops.test_savelook",
            "tests.unit.ops.test_savemerge",
            "tests.unit.ops.test_saver",
            "tests.unit.ops.test_saver_stopped",
            "tests.unit.ops.test_savesend",
            "tests.unit.ops.test_shelfcopy",
            "tests.unit.ops.test_typedword",
        ),
        "rest": None,
    },
    "integration": {
        "table": ("tests.integration.test_private_stays",),
        "saving": (
            "tests.integration.test_day_of_change",
            "tests.integration.test_no_lock_no_write",
            "tests.integration.test_private_inside",
            "tests.integration.test_two_clones",
        ),
        "typed": (
            "tests.integration.test_lock_matrix",
            "tests.integration.test_older_engine",
            "tests.integration.test_own_places",
            "tests.integration.test_printed_lines",
            "tests.integration.test_refused_half_way",
            "tests.integration.test_renamed_team",
            "tests.integration.test_setup",
            "tests.integration.test_setup_before",
            "tests.integration.test_setup_old_memory",
            "tests.integration.test_setup_session",
            "tests.integration.test_writers_save",
            "tests.integration.test_wrong_place",
        ),
        "rest": None,
    },
}


def tier_modules(tier, root=None):
    """The test modules that a run by folder of this tier would collect."""
    top = root or REPO_ROOT
    return sorted(
        os.path.relpath(os.path.join(folder, name), top)[:-3].replace(os.sep, ".")
        for folder, _dirs, names in os.walk(os.path.join(top, "tests", tier))
        for name in names if name.startswith("test") and name.endswith(".py"))


def share_modules(tier, share, root=None):
    """The modules of one share."""
    shares = SHARES[tier]
    if shares[share] is not None:
        return list(shares[share])
    named = {module for modules in shares.values() for module in modules or ()}
    return [module for module in tier_modules(tier, root) if module not in named]


def _files(modules):
    """The names of their files, each once: two folders can have one of the same name."""
    return list(dict.fromkeys(module.rsplit(".", 1)[1] + ".py" for module in modules))


def share_errors(root=None, tiers=None):
    """What is wrong with SHARES, or with these tiers of it: a module in no share or in
    two, say."""
    errors = []
    for tier in tiers or SHARES:
        shares = SHARES[tier]
        there = tier_modules(tier, root)
        runs = {share: share_modules(tier, share, root) for share in shares}
        placed = [module for modules in runs.values() for module in modules]
        errors += ["%s stands in %d shares, not in one" % (module, placed.count(module))
                   for module in there if placed.count(module) != 1]
        errors += ["%s stands in a share, but is no module of the tier %s" % (module, tier)
                   for module in sorted(set(placed) - set(there))]
        errors += ["the share %s of the tier %s has no module" % (share, tier)
                   for share in shares if not runs[share]]
        # A share finds its modules by the names of their files, in every folder.
        where = {}
        for share, modules in runs.items():
            for module in modules:
                where.setdefault(_files([module])[0], {})[module] = share
        errors += ["%s: files of this name in the tier %s stand in two shares" % (name, tier)
                   for name, at in sorted(where.items()) if len(set(at.values())) > 1]
    return errors


def load_ledger(path=None):
    """Read the declared known-failure ledger."""
    with open(path or DEFAULT_LEDGER, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("schema") != LEDGER_SCHEMA:
        raise ValueError("known-failure ledger schema mismatch: %r"
                         % data.get("schema"))
    return data


def schema_errors(data):
    """Structural problems in the ledger itself, as human-readable strings."""
    errors = []
    seen = set()
    for row in data.get("rows", []):
        for field in ("node_id", "tier", "owner", "reason"):
            if not row.get(field):
                errors.append("row %r has no %s" % (row.get("node_id"), field))
        node_id = row.get("node_id")
        if node_id in seen:
            errors.append("duplicate row for %s" % node_id)
        seen.add(node_id)
        if row.get("tier") not in TIERS:
            errors.append("row %s names tier %r, which is not one of %s"
                          % (node_id, row.get("tier"), ", ".join(TIERS)))
        # A row must name a TASK, not a mood. An excused failure whose owner is
        # "flaky" or "known" is one nobody is going to fix.
        if row.get("owner") and not re.match(r"^task \d+$", row["owner"]):
            errors.append("row %s has owner %r; a row must name the plan task "
                          "that removes it" % (node_id, row["owner"]))
        if row.get("reason") and len(row["reason"]) < 80:
            errors.append("row %s states no diagnosis — a subtracted failure "
                          "needs a root cause, or it is an allowlist entry"
                          % node_id)
    return errors


def run_in_process(tier, module, emit_path, share=None):
    """CHILD ENTRY POINT. Run one tier, share or module here, write the result as JSON.

    Never called in the parent: this mutates the interpreter it runs in (every
    module in the tier gets imported). `emit_path` is a private channel — the
    tier's own stdout, and the stdout of any sub-suite it spawns, cannot reach
    it, which is the whole point.
    """
    import unittest as _ut
    loader = _ut.TestLoader()
    if module:
        sys.path.insert(0, os.getcwd())
        suite = loader.loadTestsFromName(module)
    else:
        # By folder also for a share: so a module that needs the real programs leaves
        # itself out (`leave_to_start_yml`), which it does not if it is named.
        patterns = _files(share_modules(tier, share, os.getcwd())) if share else ["test*.py"]
        suite = _ut.TestSuite(loader.discover(
            start_dir=os.path.join("tests", tier), pattern=pattern, top_level_dir=".")
            for pattern in patterns)
    runner = _ut.TextTestRunner(stream=sys.stderr, verbosity=1)
    result = runner.run(suite)
    payload = {
        "ran": result.testsRun,
        "skipped": len(result.skipped),
        "skipped_ids": [test.id() for test, _why in result.skipped],
        "failures": [("FAIL", test.id()) for test, _tb in result.failures],
        "errors": [("ERROR", test.id()) for test, _tb in result.errors],
        "unexpected": [test.id() for test in result.unexpectedSuccesses],
    }
    with open(emit_path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return 0 if result.wasSuccessful() else 1


def reconcile(failures, rows, tier):
    """Compare live failures to the declared rows for this tier.

    Returns (problems, clean). Two directions, both fatal:
    UNDECLARED — a failure with no row; STALE — a row whose test now passes.
    """
    declared = dict((r["node_id"], r) for r in rows if r.get("tier") == tier)
    live = set(node_id for _kind, node_id in failures)
    problems = []
    for kind, node_id in failures:
        if node_id not in declared:
            problems.append(("UNDECLARED", node_id,
                             "%s is not in the known-failure ledger" % kind))
    for node_id, row in sorted(declared.items()):
        if node_id not in live:
            problems.append(("STALE", node_id,
                             "declared as a known failure (%s) but it PASSES "
                             "now — delete the row" % row["owner"]))
    return problems, not problems


def run_tier(tier, root=None, env=None, module=None, share=None):
    """Run one tier, share or module, in a subprocess: (result, output, command).

    The equivalent hand-typed command is reported so the CI log still shows a
    line a human can copy; what is GATED on is the child's JSON, not its text.
    """
    root = root or REPO_ROOT
    child = dict(os.environ if env is None else env)
    # Two verbs measure a pass-rate by shelling `unittest discover -s tests`
    # over the WHOLE tree — the collection that intermittently hangs. Without
    # this the tier can re-enter it inside itself.
    child["AGENTWARE_NESTED_UNITTEST"] = "1"
    handle, emit = tempfile.mkstemp(prefix="agentware-suitegate-", suffix=".json")
    os.close(handle)
    what = ["--run-module", module] if module else ["--run-tier", tier]
    if share:
        what += ["--share", share]
    sys.stdout.flush()
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join("tests", "_suite_gate.py")] + what
            + ["--emit", emit],
            cwd=root, env=child, stdout=None if module else subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace")
        try:
            with open(emit, encoding="utf-8") as f:
                result = json.load(f)
        except (OSError, ValueError):
            # The child died before reporting — a crashed or killed tier must be
            # a FAILURE, never an empty result that reconciles to clean.
            result = {"ran": 0, "skipped": 0, "crashed": True,
                      "failures": [("ERROR", "<%s did not report: rc %d>"
                                    % (module or "tier " + tier,
                                       proc.returncode))], "errors": []}
    finally:
        if os.path.exists(emit):
            os.unlink(emit)
    equivalent = ("python3 -m unittest " + module if module else
                  "python3 -m unittest " + " ".join(share_modules(tier, share, root))
                  if share else
                  "python3 -m unittest discover -s tests/%s -t ." % tier)
    return result, proc.stdout or "", equivalent


def gate_tier(tier, ledger_path=None, root=None, share=None):
    """Run a tier or a share of it and reconcile it.
    Returns (problems, ran, failures, cmd, out)."""
    data = load_ledger(ledger_path)
    errors, rows = schema_errors(data), data.get("rows", [])
    if share:
        wrong = share_errors(root, [tier])
        if wrong:
            return [("SHARES", "nothing was run", e) for e in wrong], 0, [], "", ""
        mine = tuple(module + "." for module in share_modules(tier, share, root))
        rows = [row for row in rows if row["node_id"].startswith(mine)]
    result, output, cmd = run_tier(tier, root, share=share)
    failures = [tuple(x) for x in result.get("failures", [])] \
        + [tuple(x) for x in result.get("errors", [])]
    problems, _clean = reconcile(failures, rows, tier)
    if share and not result.get("ran") and not problems:
        problems.append(("EMPTY", share, "no test ran"))
    return ([("SCHEMA", "ledger", e) for e in errors] + problems,
            result.get("ran", 0), failures, cmd, output)


def gate_module(module, root=None):
    """Run one module of the profile `start`, its output goes straight to ours.
    Returns (problems, tests that ran, command)."""
    result, _output, cmd = run_tier(None, root, module=module)
    problems = [("RED", node_id, kind) for kind, node_id in
                result.get("failures", []) + result.get("errors", [])]
    problems += [("RED", node_id, "it should fail and did not")
                 for node_id in result.get("unexpected", [])]
    problems += [("SKIPPED", node_id, "the profile `start` skips nothing: check "
                  "what holds on this system instead")
                 for node_id in result.get("skipped_ids", [])]
    if not result.get("ran") and not problems:
        problems.append(("EMPTY", module, "no test ran"))
    return problems, result.get("ran", 0), cmd


def main_module(module):
    problems, ran, cmd = gate_module(module)
    for code, location, detail in problems:
        sys.stdout.write("%s %s: %s\n" % (code, location, detail))
    sys.stdout.write("suite gate %s (%s): %d test(s) ran, %d problem(s)\n  %s\n"
                     % ("FAILED" if problems else "OK", module, ran,
                        len(problems), cmd))
    return 1 if problems else 0


def verdict(name, problems, ran, failures, cmd, output, show=False):
    """Print what a tier or a share has given; returns the exit code."""
    if show or problems:
        sys.stderr.write(output)
    for code, location, detail in problems:
        sys.stderr.write("%s %s: %s\n" % (code, location, detail))
    if problems:
        sys.stderr.write("suite gate FAILED (%s): %d problem(s); ran %d\n"
                         % (name, len(problems), ran))
        return 1
    subtracted = len(failures)
    sys.stdout.write(
        "suite gate OK (%s): %d test(s) ran, %d declared failure(s) subtracted"
        "%s\n  %s\n"
        % (name, ran, subtracted,
           "" if not subtracted else
           " (%s)" % ", ".join(n.rsplit(".", 1)[-1] for _k, n in failures),
           cmd))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="tests/_suite_gate.py",
        description="Run one test tier and gate it against the declared "
                    "known-failure ledger (green = no worse than the baseline).")
    ap.add_argument("--tier", choices=TIERS)
    ap.add_argument("--share", default=None,
                    help="run only this share of the tier (SHARES)")
    ap.add_argument("--ledger", default=None, help="ledger fixture to apply")
    ap.add_argument("--root", default=None, help="tree to run against")
    ap.add_argument("--show-output", action="store_true",
                    help="echo the tier's own output as well as the verdict")
    ap.add_argument("--module", default=None,
                    help="run one module of the profile `start` instead")
    ap.add_argument("--run-tier", choices=TIERS, default=None,
                    help=argparse.SUPPRESS)   # child entry point; see run_tier
    ap.add_argument("--run-module", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--emit", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))

    if args.run_tier or args.run_module:
        if not args.emit:
            ap.error("--run-tier requires --emit")
        return run_in_process(args.run_tier, args.run_module, args.emit, args.share)
    if args.module:
        return main_module(args.module)
    if not args.tier:
        ap.error("--tier is required")
    if args.share and args.share not in SHARES.get(args.tier, ()):
        ap.error("the tier %s has no share %s" % (args.tier, args.share))

    problems, ran, failures, cmd, output = gate_tier(
        args.tier, args.ledger, args.root, args.share)
    name = args.tier + (", share %s" % args.share if args.share else "")
    return verdict(name, problems, ran, failures, cmd, output, args.show_output)


if __name__ == "__main__":
    if os.name == "nt":     # a test prints signs that the code page lacks
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
