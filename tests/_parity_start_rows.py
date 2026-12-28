"""The parity rows of ONE START: which processes live, the record, may a folder be used.

Rows and probes in one file, as in `_parity_saving_rows.py`, whose words on the
grammar and on the number 22 hold here too. This file imports nothing.
"""

LOCAL = ["local"]

START_ROWS = (
    ("kb:a-process-is-its-number-and-its-start", "kb_integrity",
     "Every living process with its parent and a start time that no time zone, no "
     "language and no clock changes (`core.livingprocs`), and one number for this "
     "computer that a copied home folder does not bring along",
     LOCAL, 22, "tests.unit.core.test_livingprocs",
     "take a program that has ended and is not cleared away for a living one: an "
     "ended session looks like somebody else's, and every command is refused"),
)

START_PROBES = {
    "kb:a-process-is-its-number-and-its-start": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/livingprocs.py",
        "find": "    if words[0] in (b\"Z\", b\"X\", b\"x\"):",
        "replace": "    if False:"
    },
}
