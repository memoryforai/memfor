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

_RECORD = ("The body no longer builds the path of the ledger: "
           "`append_to_memory(kdir, row)` does, under the memory's lock, for all "
           "four places that record a row. Only that call changed. "
           "tests/unit/retrieval/test_ledger.py holds that a row without the lock "
           "is not written.")

LOCK_ROWS = {
    "cmd_kb_git_commit": {
        "adjudication": "superseded",
        "floor_chars": 2121,
        "rationale": "The handler no longer looks at the changes, stages and commits: "
                     "`ops.saver.save` does, for this verb and for every save to come. "
                     "What stays here is the refusal of the engine's own repository, "
                     "the subject (`_kb_commit_subject`, unchanged, locked by "
                     "`KbCommitSubjectContractTest`) and the lines that are printed. The "
                     "two other receivers of the old row, `_git_add_batched` and "
                     "`_commit_changes`, are gone with that way; "
                     "tests/unit/ops/test_saver.py holds what goes into git, and "
                     "tests/unit/ops/test_staging.py what the command says.",
    },
}
LOCK_ROWS.update({
    name: {"adjudication": "superseded", "floor_chars": chars, "rationale": _RECORD}
    for name, chars in (("record_ledger", 557), ("record_ledger_suite", 718),
                        ("record_acr_gate", 679))
})
