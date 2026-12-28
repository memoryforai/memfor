"""ADJUDICATIONS — the bodies whose write moved under the lock of the memory.

The shared reason: no lock, no write. The lock is held around the write and not
around the whole command, so the writing part of a body that also asks a server,
runs an evaluation or checks its options became a function of its own, and the body
fell below the length it was adjudicated at. Nothing left the package:
`tests/integration/test_no_lock_no_write.py` runs every command with a free lock and
sees it write, and with a held one and sees it refuse.

`_dream_step_kb_pull`, `kb_git_push_once`, `cmd_bench_swe`, `cmd_bench_redact` and
`write_scorecard` changed for the same reason and keep their rows where their earlier
split is told. The mechanics live in `_body_differ`, the roster in
`_body_adjudication_siblings`.
"""

_STAGING = "scripts/agentware_lib/ops/staging.py"
_KBCOMMIT_RECEIVERS = [_STAGING + "::" + n for n in (
    "_kb_commit_subject",   # the whole conventional-commit subject derivation
    "_git_add_batched",     # the staging call, now argv-batched
    "_commit_changes")]     # look, stage and commit, under the lock

_RECORD = ("The body no longer builds the path of the ledger: "
           "`append_to_memory(kdir, row)` does, under the memory's lock, for all "
           "four places that record a row. Only that call changed. "
           "tests/unit/retrieval/test_ledger.py holds that a row without the lock "
           "is not written.")

LOCK_ROWS = {
    "cmd_kb_git_commit": {
        "adjudication": "decomposed",
        "host": _STAGING,
        "floor_chars": 1396,
        "absorbs": list(_KBCOMMIT_RECEIVERS),
        "rationale": "Task 57 widened the de-commit sweep from the nine derived "
                     "artifacts to the whole declared ignore contract, which "
                     "pushed this handler further past caps it was already over "
                     "(the ceiling fixture named it at 20 branches). Its densest "
                     "branch cluster was subject derivation -- a pure function of "
                     "(args, changed paths) with no git state in it -- so that "
                     "became `_kb_commit_subject`, and the three-statement "
                     "`git add` tail became `_git_add_batched` when the path list "
                     "stopped being bounded. Every statement that left the "
                     "handler is accounted for in one of the two receivers; the "
                     "extraction was verified statement-by-statement against the "
                     "pre-move body, not by eye. The move CREATED a contract no "
                     "gate can see -- the refusal is now signalled by returning "
                     "None -- and that CLI-unreachable defensive branch is locked "
                     "behaviourally by `KbCommitSubjectContractTest` in "
                     "`tests/unit/ops/test_kb_git.py`, whose three cases were each proven "
                     "to redden (drop the handler's None arm; make the helper "
                     "fall back instead of refusing; give the handler its own "
                     "diverging copy of one branch). The four derivation branches "
                     "keep their pre-existing end-to-end coverage, untouched. "
                     "Then the part that looks at the changes, stages and "
                     "commits them became `_commit_changes`: it runs under the "
                     "memory's lock, the checks before it do not.",
    },
}
LOCK_ROWS.update({
    name: {"adjudication": "superseded", "floor_chars": chars, "rationale": _RECORD}
    for name, chars in (("record_ledger", 557), ("record_ledger_suite", 718),
                        ("record_acr_gate", 679))
})
