"""agentware_lib.core.teamname — which name a new team may have (layer: core).

Owns: why_not(), the one answer to "may a new team be called this?"; RESERVED, the
one list of the words that memfor keeps for itself.
Does NOT own: names that are there already, they stay valid; the id of a team
(agentware_lib.core.teamid); the names of files (agentware_lib.core.notenames).
Layer deps: core -> core only (notenames, for the names Windows cannot hold).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A team is a folder on every system, a word on the command line and a part of an
address. So a new name is plain, and none is a word that a command begins with.
"""

import re

import agentware_lib.core.notenames as notenames

LONGEST = 40
RESERVED = ("status", "setup", "loop", "resume", "settings", "approve", "doctor",
            "update", "uninstall", "version", "help")

_SHAPE = re.compile(r"[a-z][a-z0-9-]*")


def why_not(name):
    """Why no new team may have this name, in one line, or None if it may."""
    if not _SHAPE.fullmatch(name) or len(name) > LONGEST:
        return ("a name has only a-z, 0-9 and -, begins with a letter and has at most "
                "%d characters" % LONGEST)
    if name in RESERVED:
        return "this word is a command of memfor"
    if notenames.bad_name(name):
        return "Windows cannot have a folder of this name"
    return None


_EXPORTS = [
    "LONGEST",
    "RESERVED",
    "why_not",
]

__all__ = list(_EXPORTS)
