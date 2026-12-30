"""ADJUDICATIONS — the bodies that stopped writing a file themselves.

Owns the rows of `_body_differ` whose one reason is `core.wholefile`: a handler
ended in `with open(path, "w") as f: f.write(text)`, which leaves half a file
when the computer stops there, and now ends in `wholefile.write_whole(path,
text)`. The call is shorter than the block, so the body fell below the length it
was adjudicated at. Where a body changed elsewhere too, its row says so.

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
           "one. %sThe row ratchets against the shorter "
           "body; tests/unit/core/test_wholefile.py holds that every writer "
           "goes through that one function.")

_ONLY = "Only that block changed. "
_LOCKED = "It also writes under the memory's lock now. "

#: name -> (length of the body that replaced the winner's, what it writes, what else)
_REPLACED = {
    "_dream_step_bench_redact": (719, "scorecard", _LOCKED),
    "cmd_bench_redact": (1111, "scorecard", _LOCKED + "Its two writes are in "
                         "`_redact_and_render`. "),
    "redact_ledger_gold_paths": (1611, "ledger", _ONLY),
    "write_scorecard": (404, "scorecard", _LOCKED),
}

WHOLE_FILE_ROWS = {
    name: {"adjudication": "superseded", "floor_chars": chars,
           "rationale": _REASON % (what, more)}
    for name, (chars, what, more) in _REPLACED.items()
}
