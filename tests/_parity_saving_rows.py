"""The parity rows of SAVING: a note is written whole, git is asked in one way.

Rows and probes in one file, because `_parity_mutation_rows.py` is nearly full
and these grow together. `_parity_curated.py` makes the rows with `_row(*r)`,
`_parity_mutation_rows.py` merges the probes into `MUTATION_PROBES`. Same
grammar, same rule: `python3 tests/_parity_sweep.py --row <id>` must print
`PASS`. This file imports nothing, so neither of the two makes a circle.

The number 22 is the task of the merge that landed the durable index write; these
rows widen the same promise to every note.
"""

LOCAL = ["local"]

SAVING_ROWS = (
    ("kb:every-note-is-written-whole", "kb_integrity",
     "One writer for every note, list and plan (`core.wholefile`): side file with "
     "a short name of its own, flush to the drive, move. A name of 250 bytes has "
     "room, a killed writer leaves the old file, and one pattern knows all side "
     "files, so that no save takes one along",
     LOCAL, 22, "tests.unit.core.test_wholefile",
     "call the side file like the note plus an ending: a note with a long name can "
     "never be written again"),
    ("kb:git-gets-only-the-listed-variables", "kb_integrity",
     "One door to git for a memory (`ops.gitenv`): an environment of its own, "
     "answers in files, real flushes, no lock handed on, a login that needs more "
     "is named",
     LOCAL, 22, "tests.unit.ops.test_gitenv",
     "hand on the whole environment: a project's XDG_CONFIG_HOME then decides where "
     "the notes go"),
    ("kb:one-table-of-sentences", "kb_integrity",
     "One table for every answer after a save (`core.say`), and one function that "
     "builds a line to type, quoted for the shell",
     LOCAL, 22, "tests.unit.core.test_say",
     "do not quote the words of a suggested line: a folder with a space becomes two "
     "words in the person's terminal"),
    ("kb:no-lock-no-write", "kb_integrity",
     "A command whose file goes into git has the memory's lock within ten seconds or "
     "is refused with exit code 125; so is one on a drive without locks",
     LOCAL, 22, "tests.unit.knowledge.test_indexlock",
     "go on without a lock where there is none: two saves at once lose one of the "
     "two notes, and both are told that it is saved"),
)

SAVING_PROBES = {
    "kb:every-note-is-written-whole": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/wholefile.py",
        "find": "    side = os.path.join(folder, \".tmp-\" + uuid.uuid4().hex[:8])",
        "replace": "    side = \"%s.tmp-%s\" % (path, uuid.uuid4().hex[:8])"
    },
    "kb:git-gets-only-the-listed-variables": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitenv.py",
        "find": "    env = {n: look(n) for n in names if look(n) is not None}",
        "replace": "    env = dict(source)"
    },
    "kb:one-table-of-sentences": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/say.py",
        "find": "    return \" \".join(quote(w) for w in words)",
        "replace": "    return \" \".join(words)"
    },
    "kb:no-lock-no-write": {
        "kind": "replace",
        "path": "scripts/agentware_lib/knowledge/index/indexlock.py",
        "find": "        raise filelock.NoLock(\"no locks\", folder, "
                "reason=\"this Python has none\")",
        "replace": "        return None"
    },
}
