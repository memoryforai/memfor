"""ADJUDICATIONS — the bodies that stopped writing a file themselves.

Owns the rows of `_body_differ` whose one reason is `core.wholefile`: a handler
ended in `with open(path, "w") as f: f.write(text)`, which leaves half a file
when the computer stops there, and now ends in `wholefile.write_whole(path,
text)`. The call is shorter than the block, so the body fell below the length it
was adjudicated at. Nothing else of these bodies changed.

Three bodies that lost the same block were split earlier and keep their row where
that split is told (`cmd_learn` and `cmd_decide` in
`_body_adjudication_curationwrite`, `_ensure_kb_gitignore` in
`_body_adjudication_shimretirement`); they name `write_whole` as one receiver
more. The mechanics live in `_body_differ`, the roster in
`_body_adjudication_siblings`.
"""

_REASON = ("The body no longer opens the file and writes into it: "
           "`core.wholefile.write_whole` does, with a side file, a flush and a "
           "move, so that a crash leaves the old %s and not half of the new "
           "one. Only that block changed. The row ratchets against the shorter "
           "body; tests/unit/core/test_wholefile.py holds that every writer "
           "goes through that one function.")

#: name -> (length of the body that replaced the winner's, what it writes)
_REPLACED = {
    "_dream_step_bench_redact": (719, "scorecard"),
    "cmd_bench_redact": (1319, "scorecard"),
    "redact_ledger_gold_paths": (1611, "ledger"),
    "write_scorecard": (459, "scorecard"),
}

WHOLE_FILE_ROWS = {
    name: {"adjudication": "superseded", "floor_chars": chars,
           "rationale": _REASON % what}
    for name, (chars, what) in _REPLACED.items()
}
