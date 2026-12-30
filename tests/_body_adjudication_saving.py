"""ADJUDICATIONS — the words of `kb-git` and the steps of the night that save, send and
receive in the new way.

The shared reason: memfor no longer rebases. It merges beside the folder and pushes
exactly that commit (`ops.savesend`), so no word stops half-way, none is continued, and
the handlers only find the memory and print. What a person can rely on is held by
`tests/integration/test_writers_save.py`, which types every word, and by
`tests/integration/test_two_clones.py`. The mechanics live in `_body_differ`, the roster
in `_body_adjudication_siblings`.
"""

_GUARDS = ("The refusal of the engine's own repository and the local-only skip stay in "
           "`_resolve_sync_target`, with their order pinned by "
           "tests/unit/ops/test_kbsync_handlers.py. ")

SAVING_ROWS = {
    "cmd_kb_git_push": {
        "adjudication": "superseded",
        "floor_chars": 895,
        "rationale": "The rounds of rebase, resolve and push are gone: "
                     "`ops.typedword.push` sends, and what could not be sent is said and "
                     "is no error. " + _GUARDS,
    },
    "cmd_kb_git_pull": {
        "adjudication": "superseded",
        "floor_chars": 952,
        "rationale": "No fast-forward of a clean tree any more: `ops.typedword.receive` "
                     "merges the news beside unsent notes, and unsaved text only holds "
                     "them up. The refusal of the engine's own repository, the two "
                     "guards and the skill list after a pull stay here; "
                     "tests/unit/ops/test_kbpull.py holds them.",
    },
    "cmd_kb_git_merge_continue": {
        "adjudication": "superseded",
        "floor_chars": 405,
        "rationale": "Nothing is ever left to continue. The word still answers with 0, "
                     "for a loop script of an older day calls it. " + _GUARDS,
    },
    "kb_git_merge_continue": {
        "adjudication": "superseded",
        "successor": "scripts/agentware_lib/ops/savemerge.py::join",
        "floor_chars": 867,
        "rationale": "It finished a rebase after an agent had joined two texts by hand. "
                     "No rebase and no mark of a clash is left: two texts are joined "
                     "line by line beside the folder, and where both changed one line "
                     "the server's stands and mine lies on the shelf. "
                     "tests/unit/ops/test_savemerge.py holds that no text is lost.",
    },
    "kb_git_push_once": {
        "adjudication": "superseded",
        "successor": "scripts/agentware_lib/ops/saveserver.py::push",
        "floor_chars": 788,
        "rationale": "One push, and a rebase of the open folder if it was refused. Now "
                     "exactly one commit goes out, merged beside the folder, and "
                     "`_answer` says what the server's answer means: sent, faster, "
                     "refused, a hook, no answer. The nothing-lost gate still stands "
                     "before it (`ops.savesend`). tests/unit/ops/test_saveserver.py "
                     "holds each answer, tests/unit/ops/test_savesend.py what follows.",
    },
    "kb_git_push_synced": {
        "adjudication": "superseded",
        "successor": "scripts/agentware_lib/ops/savesend.py::_rounds",
        "floor_chars": 1068,
        "rationale": "The bounded retry with a growing wait. `_rounds` holds the lock for "
                     "sending and the end of the time, and `_Send.go` waits a little "
                     "longer after each round, up to a limit. "
                     "tests/unit/ops/test_savesend.py holds the end, "
                     "tests/integration/test_adopted_capabilities.py the wait.",
    },
    "kb_entry_ids": {
        "adjudication": "superseded",
        "successor": "scripts/agentware_lib/ops/staging.py::git_entry_ids_at_ref",
        "floor_chars": 1480,
        "rationale": "It read the entry ids of the open folder after a rebase, for the "
                     "nothing-lost gate. Nothing is merged in the folder any more: the gate "
                     "reads the ids of the merged commit before it is sent. tests/unit/ops/test_savesend.py holds that a merge "
                     "which would lose an entry is not sent.",
    },
    "_dream_step_kb_pull": {
        "adjudication": "superseded",
        "floor_chars": 1068,
        "rationale": "The night had a merge and a rebase of its own, with an autostash "
                     "that threw away open text in a clash. `ops.typedword.received` "
                     "receives for it now, with the same five minutes. The two clean "
                     "skips and the result of the step stay here; "
                     "tests/unit/features/test_stepkbpull.py holds them.",
    },
    "_dream_step_kb_git": {
        "adjudication": "superseded",
        "floor_chars": 1251,
        "rationale": "The commit moved to `_dream_commit` in the same file and the "
                     "sending to `_dream_send`, and `pushed` "
                     "is what the sender says and no longer its exit code, which is 0 "
                     "also when nothing went out. The two gates and the skips stay here; "
                     "tests/unit/features/test_stepkbgit.py holds them.",
    },
    "_dream_step_index_rebuild": {
        "adjudication": "superseded",
        "floor_chars": 732,
        "rationale": "The guard for an open rebase asks the saver (`_dream_open_work`), "
                     "which also knows a merge, a cherry-pick and a clash; the rebuild "
                     "is the same. tests/unit/features/test_stepindexrebuild.py holds "
                     "both.",
    },
}
