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
    ("kb:a-record-is-whole-and-mine-or-refused", "kb_integrity",
     "One file says what a start has decided (`core.startrecord`): written whole, "
     "never changed, refused if it is half, planted, somebody else's or from a newer "
     "memfor; `alive` tells the own session from another one and from an ended one",
     LOCAL, 22, "tests.unit.core.test_startrecord",
     "take a record that others can write: another user of this computer then chooses "
     "where the notes go"),
    ("kb:a-refusal-says-what-did-not-happen", "kb_integrity",
     "One table for every reason why a session or a start does not go on "
     "(`core.refusals`); a person with one memory never reads the word \"team\"",
     LOCAL, 22, "tests.unit.core.test_refusals",
     "print a value as it is: a folder name with a line break writes a sentence of "
     "ours into the terminal"),
    ("kb:a-session-uses-one-memory", "kb_integrity",
     "One question before every read and write (`core.mayuse`): record, session, id of "
     "the team, chat, variables, typed words, engine, place, and for writing the "
     "member list and the lock of the team",
     LOCAL, 22, "tests.unit.core.test_mayuse",
     "do not compare the id in the folder: after a rename the notes of one team go "
     "into the folder of another"),
)

START_PROBES = {
    "kb:a-process-is-its-number-and-its-start": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/livingprocs.py",
        "find": "    if words[0] in (b\"Z\", b\"X\", b\"x\"):",
        "replace": "    if False:"
    },
    "kb:a-record-is-whole-and-mine-or-refused": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/startrecord.py",
        "find": "            if not _private(about):",
        "replace": "            if False:"
    },
    "kb:a-refusal-says-what-did-not-happen": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/refusals.py",
        "find": "else say.shown(parts[m.group(1)])",
        "replace": "else str(parts[m.group(1)])"
    },
    "kb:a-session-uses-one-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/mayuse.py",
        "find": "    if known != record[\"TEAM_ID\"]:",
        "replace": "    if False:"
    },
}
