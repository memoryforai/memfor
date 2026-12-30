"""agentware_lib.ops.shelf — my text that git does not have, kept on this computer (layer: ops).

Owns: where the shelf of a team lies (place), laying a text there under a number
that nobody else gets (lay), what lies there for a team (entries), the one
sentence about it (lies), and taking an entry away (clear).
Does NOT own: when a copy is made and when it is no longer needed
(agentware_lib.ops.shelfcopy); the word `kb-git aside` (agentware_lib.ops.asideword);
the sentences (agentware_lib.core.say).
Layer deps: ops -> core (notenames, teamid, wholefile) and ops (gitenv, gitobjects).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The shelf lies outside every git folder, below the id of the team, so no push and
no .gitignore can publish it. An entry is a folder with a number: each text lies in
it under its path in the repository. An entry that is a copy of open work says so
itself, in its file `.copy`; there is no list anywhere else.
"""

import collections
import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import time

import agentware_lib.core.notenames as notenames
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects

#: What a copy says about itself, with the type of each part.
SLIP = ".copy"
_SLIP_PARTS = {"clone": str, "of": str, "what": str, "files": dict, "lost": list,
               "past": list, "closed": bool, "stops": dict, "in": dict}
#: What is on its way out; a kill can leave it behind.
_GONE = "gone-"
_NUMBER = re.compile(r"[0-9]+")
_PLAIN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
#: A text whose path does not fit here, and the file beside it with that path.
_SHORT = re.compile(r"text-[0-9a-f]{8}")
_PATH = re.compile(r"text-[0-9a-f]{8}\.path")
#: Nothing lies there under this name. Every other error is no "gone".
_NOT_THERE = (errno.ENOENT, errno.ENOTDIR, errno.EISDIR, errno.ENAMETOOLONG, errno.EINVAL)

#: folder, number: where it lies. files: the real paths of its texts. why: what it
#: is. lost: those of the files that lie nowhere else. slip: {} if it is no copy.
Entry = collections.namedtuple("Entry", "folder number files why lost slip")


# --- where it lies -----------------------------------------------------------
def private():
    """The private folder of this person. Asked at each call: the home can change."""
    return os.path.join(os.path.expanduser("~"), ".memfor", "private")


def _id_of(clone, team, rev):
    """The id of the team, as it stands in `rev` or else in the folder or in git.

    Without one it is calculated as in core.teamid; in a clone without its first
    commit from the clone's own path, until the team has an id.
    """
    if team:
        name = clone.folder(team) + teamid.FILE
        known = None if rev else teamid.read(clone.on_disk(clone.folder(team)))
        known = known or teamid.first_line(
            gitobjects.texts(clone.top, rev or clone.head(), [name])[name])
        if known:
            return known
    first = []
    if gitenv.line(clone.top, "rev-parse", "--is-shallow-repository") != "true" \
            and clone.head():
        first = gitenv.line(clone.top, "rev-list", "--max-parents=0", "HEAD").split("\n")
    return teamid.calculate(first or [os.path.realpath(clone.top)], team or "shared")


def place(clone, path, rev=None, gone=None):
    """The folder in which the entries with this file lie.

    What belongs to no team (`shared/`, the member list, a flat memory) lies below
    the id that a team of the name `shared` would have. `gone`: a commit in which the
    team is not there any more. If another one has its name there, it is the one that
    sees the entry, for nobody asks for the old id again.
    """
    team = clone.team_of(path)
    name = clone.folder(team) + teamid.FILE
    heir = teamid.first_line(gitobjects.texts(clone.top, gone, [name])[name]) if (
        gone and team) else None
    number = heir or _id_of(clone, team, rev)
    # A colleague can write anything into a `.team-id`, `../..` too.
    if not _PLAIN_ID.fullmatch(number) or notenames.bad_name(number):
        number = hashlib.sha256(number.encode("utf-8")).hexdigest()[:teamid.LENGTH]
    return os.path.join(private(), number, "aside")


# --- laying something there --------------------------------------------------
def new_entry(clone, path, rev=None, gone=None):
    """A new folder in the place() of this file, under a number that nobody else gets.

    The number is the time, so it counts up and a cleared one never comes back;
    also if the clock of this computer was set back. mkdir decides between two.
    """
    aside, team = place(clone, path, rev, gone), clone.team_of(path)
    if team and not clone.flat:  # tomorrow the team can have another id, or none
        with contextlib.suppress(OSError):  # the text counts, not this note
            _met(clone, team, aside)
    for folder in (private(), os.path.dirname(aside), aside):
        os.makedirs(folder, mode=0o700, exist_ok=True)
    number = max([time.time_ns(), *(int(n) + 1 for n in _numbers(aside))])
    while True:
        try:
            os.mkdir(os.path.join(aside, str(number)), 0o700)
            return os.path.join(aside, str(number))
        except FileExistsError:
            number += 1


def _long_name(folder, path):
    return os.path.join(folder, *path.split("/"))


def _short_name(folder, path):
    return os.path.join(folder, "text-" + hashlib.sha256(
        os.fsencode(path)).hexdigest()[:8])


def lay(clone, path, text, rev=None, into=None, gone=None):
    """Lay the text of this file on the shelf of its team -> the folder of the entry.

    `rev`: the commit in which the team is called so, `gone`: see place(). `into`: an
    entry that is there. A path that the shelf cannot hold, because it is longer there,
    stops nobody: the text gets a short name, and its real path stands beside it.
    GitError names the file if nothing can be written at all.
    """
    folder = into
    try:
        folder = folder or new_entry(clone, path, rev, gone)
        short = _short_name(folder, path)
        try:
            # An older text may stand under the short name: there is only one place.
            if path == SLIP or os.path.exists(short):
                raise OSError(errno.EEXIST, "that name is taken")
            wholefile.write_whole(_long_name(folder, path), text)
        except OSError:
            wholefile.write_whole(short + ".path", os.fsencode(path) + b"\n")
            wholefile.write_whole(short, text)
        return folder
    except OSError as exc:
        if folder and not into:
            shutil.rmtree(folder, ignore_errors=True)
        raise gitenv.GitError("%s cannot be laid on the shelf: %s"
                              % (path, exc.strerror or exc))


def _read(path):
    """The bytes of a file, None if nothing is there. "Access denied" is raised."""
    if os.path.isdir(path):
        return None
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as exc:
        if exc.errno in _NOT_THERE:
            return None
        raise


def text_of(folder, path):
    """The text of this file in an entry, None if it has none."""
    text = _read(_short_name(folder, path))
    if text is None and path != SLIP:
        text = _read(_long_name(folder, path))
    return text


# --- what lies there ---------------------------------------------------------
def _names(folder):
    try:
        return os.listdir(folder)
    except (FileNotFoundError, NotADirectoryError):
        return []


def _numbers(aside):
    return [n for n in _names(aside) if _NUMBER.fullmatch(n)]


def _met(clone, team, aside):
    """All ids that this team has had here, with that of `aside`: this clone writes down
    each one that it meets.
    """
    note = clone.memfor + "/team-ids"
    try:
        known = json.loads(_read(note) or b"{}")
        ids = [n for n in known.get(team) or () if isinstance(n, str)]
    except (ValueError, AttributeError, TypeError):
        known, ids = {}, []
    number = os.path.basename(os.path.dirname(aside))
    if number not in ids:
        ids.append(number)
        wholefile.write_whole(note, json.dumps(dict(known, **{team: ids})))
    return ids


def _earlier(clone, team, now):
    """The asides of this team under an id that it had before, `now` is the one that it
    has. Somebody has made the team anew, and nobody asks for the old id again. A team
    that has only got another name still has its id, and sees its entries itself.
    """
    ids, number = _met(clone, team, now), os.path.basename(os.path.dirname(now))
    old = [os.path.join(private(), n, "aside") for n in ids if n != number]
    old = [aside for aside in old if _numbers(aside)]
    if not old:
        return []
    teams = clone.on_disk(clone.pre + "teams")
    others = {place(clone, clone.folder(name) + "x") for name in _names(teams)
              if os.path.isdir(os.path.join(teams, name))}
    return [aside for aside in old if aside not in others]


def lying(clone, team):
    """The folders of all entries that this team sees, the oldest first: its own,
    and those of what lies in no team. No git is asked if this shelf is empty.
    """
    if not any(_numbers(os.path.join(private(), n, "aside")) for n in _names(private())):
        return []
    files = [clone.folder(team) + "x"] if team else []
    asides = dict.fromkeys(place(clone, f) for f in files + [clone.pre + "shared/x"])
    if team and not clone.flat:
        asides.update(dict.fromkeys(_earlier(clone, team, next(iter(asides)))))
    found = [os.path.join(aside, n) for aside in asides for n in _numbers(aside)]
    return sorted(found, key=lambda folder: int(os.path.basename(folder)))


def _raise(exc):
    raise exc


def held_in(folder):
    """The real paths of the texts in this entry, sorted."""
    out = []
    for at, _folders, files in os.walk(folder, onerror=_raise):
        inside = os.path.relpath(at, folder).replace(os.sep, "/")
        for name in files:
            # A kill in the middle of a write can leave a side file behind.
            if wholefile.is_side_file(name):
                continue
            if inside != ".":
                out.append(inside + "/" + name)
            elif _SHORT.fullmatch(name):
                real = _read(os.path.join(folder, name + ".path"))
                out.append(os.fsdecode(real).rstrip("\n") if real else name)
            elif name != SLIP and not _PATH.fullmatch(name):
                out.append(name)
    return sorted(out)


def slip(folder):
    """What a copy says about itself; {} if this entry is no copy, or if that cannot
    be read: then it counts like every other.

    clone   the folder of the clone for which it was made
    of      which open work it was, `what` says it in words
    files   {file: the marks of its new lines}
    stops   {file: the stop of the open work at which it was written}
    lost    the files that lie nowhere else
    past    those that were only a step on the way to a newer text
    closed  nothing more is written into this entry
    in      {file: an older commit of the branch that has it, or None}
    at      the commit that has all of it
    """
    try:
        data = json.loads(_read(os.path.join(folder, SLIP)) or b"{}")
    except (ValueError, RecursionError):
        return {}
    if not isinstance(data, dict) or not all(
            isinstance(data.get(k), kind) for k, kind in _SLIP_PARTS.items()):
        return {}
    return dict(data, folder=folder)


def put_slip(data):
    """Write down what this copy says about itself."""
    wholefile.write_whole(os.path.join(data["folder"], SLIP), json.dumps(
        {k: v for k, v in data.items() if k != "folder"}))


def is_there(folder):
    """Is this folder there? OSError if nobody can say: that is no "no"."""
    try:
        os.stat(folder)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return os.path.isdir(folder)


def _lost(data, files):
    """Those of the files that lie nowhere else. A copy knows it, unless the clone
    for which it was made is gone, and all that git had there with it.
    """
    if not data:
        return files
    try:
        return data["lost"] if is_there(data["clone"]) else files
    except OSError:
        return data["lost"]


def entries(clone, team):
    """What lies aside for this team: [Entry], the oldest first."""
    out = []
    for folder in lying(clone, team):
        files, data = held_in(folder), slip(folder)
        if files:
            out.append(Entry(
                folder, os.path.basename(folder), files,
                "written while " + data["what"] if data
                else "lost against the server's text", _lost(data, files), data))
    return out


def lies(clone, team):
    """The one sentence about the shelf, for every save, the status and the start of
    a chat: (situation, parts), or None if nothing lies there that is not elsewhere.
    """
    lost = [entry.lost for entry in entries(clone, team) if entry.lost]
    if not lost:
        return None
    return "aside", dict(n=sum(len(files) for files in lost), file=lost[-1][0])


def clear(folder):
    """Take an entry away; False if it was already gone.

    First it loses its number: a kill in between leaves no half entry in the list.
    """
    aside, number = os.path.split(folder)
    try:
        os.rename(folder, os.path.join(aside, _GONE + number))
    except FileNotFoundError:
        return False
    for name in _names(aside):
        if name.startswith(_GONE):
            shutil.rmtree(os.path.join(aside, name), ignore_errors=True)
    return True


_EXPORTS = [
    "SLIP",
    "Entry",
    "private",
    "place",
    "new_entry",
    "lay",
    "text_of",
    "lying",
    "held_in",
    "slip",
    "put_slip",
    "is_there",
    "entries",
    "lies",
    "clear",
]

__all__ = list(_EXPORTS)
