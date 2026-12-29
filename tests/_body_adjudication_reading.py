"""ADJUDICATIONS — the bodies that changed because a session reads one memory only.

`cmd_mcp` no longer finds the memory and loads its index itself: `_mcp_memory` does, and
says also why there is none, so that a session that is over still gets a server, which
answers each question with the refusal. The loop over the lines of the client stays in
the body, unchanged except for `_mcp_answer`, which asks for the record first.
tests/integration/test_lock_reading.py holds both. The mechanics live in `_body_differ`,
the roster in `_body_adjudication_siblings`.
"""

READING_ROWS = {
    "cmd_mcp": {
        "adjudication": "superseded",
        "floor_chars": 973,
        "rationale": "Finding the memory and loading its index went to `_mcp_memory`, the "
                     "question for the record before each answer to `_mcp_answer`. The "
                     "frames, the parse error and the clean end stay here.",
    },
}
