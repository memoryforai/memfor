"""agentware_lib.core.teamid — the id of a team: read, make or calculate it (layer: core).

Owns: the file `.team-id` in the folder of a team (FILE, read()), the random id of a
new team (new()), the id of one that was made before there were ids (calculate()), and
folder_name(), what the folder with its private files is called.
Does NOT own: git; the caller asks it for the first commits and says whether the
clone is complete. Not the member list, and not when a team gets an id.
Layer deps: core -> core only (notenames).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A team is known by its id, never by its name: two people can give one name to two
teams. The id of an older team is a hash over the first commit of its repository
and its name, so two computers write the same line without asking each other.
"""

import hashlib
import os
import re
import secrets

import agentware_lib.core.notenames as notenames

#: In the folder of the team, one line, committed like every note.
FILE = ".team-id"
LENGTH = 20
_PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
#: What completes a clone that was made with `git clone --depth`.
COMPLETE = ("git", "fetch", "--unshallow")


class Shallow(ValueError):
    """The first commit is missing here, so every computer would get another id."""

    def __init__(self):
        super().__init__("this clone has no full history, so the id of a team cannot "
                         "be calculated. This completes it:  %s" % " ".join(COMPLETE))


def first_line(data):
    """The id in the bytes of a `.team-id`, or None if there is none."""
    if not data:
        return None
    # Bytes, as `scripts/aw-record` reads it: U+0085 and U+00A0 are no space there.
    return data.strip().split(b"\n")[0].strip().decode("utf-8", "replace") or None


def read(folder):
    """The id of the team in this folder, or None if it has none yet.

    A file that is there and cannot be read raises OSError: that is no team
    without an id.
    """
    try:
        with open(os.path.join(folder, FILE), "rb") as f:
            return first_line(f.read())
    except (FileNotFoundError, NotADirectoryError):
        return None


def new():
    """The id of a team that is made now: every computer would make another one."""
    return secrets.token_hex(LENGTH // 2)


def calculate(first_commits, name, shallow=False):
    """The id of a team that was made before there were ids.

    `first_commits`: the answer of `git rev-list --max-parents=0 HEAD`, a list.
    Two histories that were joined have two; the last one git names is the oldest.
    """
    if shallow:
        raise Shallow()
    if not first_commits:
        raise ValueError("nothing is in git here yet, so there is no first commit")
    text = "%s/%s" % (first_commits[-1], name)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:LENGTH]


def folder_name(number):
    """The name of the folder below `~/.memfor/private/` for the team with this id.

    A colleague can write anything into a `.team-id`, `../..` too.
    """
    if _PLAIN.fullmatch(number) and not notenames.bad_name(number):
        return number
    return hashlib.sha256(number.encode("utf-8", "surrogatepass")).hexdigest()[:LENGTH]


_EXPORTS = [
    "FILE",
    "COMPLETE",
    "Shallow",
    "first_line",
    "read",
    "new",
    "calculate",
    "folder_name",
]

__all__ = list(_EXPORTS)
