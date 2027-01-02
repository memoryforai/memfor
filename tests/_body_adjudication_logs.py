"""ADJUDICATIONS — the bodies that no longer know where the logs of a memory lie.

The shared reason: the logs of a session are private, those of before stay where they
are. So no body builds the path `<memory>/logs` any more: `core.kblayout.log_file` says
where to write and makes the folder, `sessionread.session_dirs` walks the sessions of
both places. The lines that did this in each body are gone, and the bodies fell below
the length they were adjudicated at. `tests/gates/test_one_logs_dir.py` holds that no
body builds the path, `tests/integration/test_private_logs.py` that every one of them
writes to the one place and reads both. The mechanics live in `_body_differ`, the roster
in `_body_adjudication_siblings`.
"""

_WRITES = ("`kblayout.log_file(kdir, rel)` says where the line goes and makes the folder; "
           "the body no longer joins the path and calls makedirs itself. The event and "
           "the way it is appended are unchanged.")
_READS = ("`sessionread.session_dirs(kdir)` walks the sessions, for every report and in "
          "both places, sorted by name as before; the body no longer lists the folder and "
          "asks of each name whether it is one. What it does with a session is unchanged.")
_NIGHT = ("`ops.nightround.log_folder` says the folder, for this line and for that of `tick`: "
          "where `memfor setup` was typed it is one private folder, the same whichever memory "
          "is visited, so that no visit writes the line anew. Before that it is the folder of "
          "before. tests/integration/test_night.py and tests/unit/ops/test_nightround.py hold "
          "where the log goes.")

LOG_ROWS = {
    name: {"adjudication": "superseded", "floor_chars": chars, "rationale": why}
    for name, chars, why in (("_append_graph_health_metric", 626, _WRITES),
                             ("_ingest_emit_metric", 551, _WRITES),
                             ("emit_onboarding_metric", 683, _WRITES),
                             ("_trace_session_dirs", 472, _READS),
                             ("build_session_index", 1143, _READS),
                             ("_dream_scheduler_log_path", 483, _NIGHT))
}
