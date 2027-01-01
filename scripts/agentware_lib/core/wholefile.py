"""agentware_lib.core.wholefile — a file is written whole, or not at all (layer: core).

Owns: write_whole(), the one way a note, a list or a settings file gets onto the
disk: side file, flush to the drive, move; is_side_file(), the one name pattern of all
side files, so that no save takes one along; and the list of the files that this
process has written, copied or removed, with their texts (written), for the save that
comes after a command. append(), copy(), remove(), remove_tree() and move_tree() are
the other ways to change a file of a memory: they keep that list too. stands_for()
puts a file on it that the command has only registered.
Does NOT own: any lock (two writers that load, change and save still need one,
agentware_lib.knowledge.index.indexlock); what is written, or where.
Layer deps: core -> core only (filelock, for a file that is busy on Windows).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A plain open(path, "w") empties the file first and fills it afterwards. Whoever
reads in between sees half a note, and a program that is killed in between leaves
half a note behind, which the next save would then send to everybody.

The side file is called `.tmp-` and eight signs, in the folder of the file. It is
never the file's own name plus an ending: a name may have 255 bytes, so a long
one has no room for an ending and could then never be written again.
"""

import os
import re
import shutil
import sys
import uuid

import agentware_lib.core.filelock as filelock

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

#: The side files of every writer: ours, and those of older engines, which may
#: work in the same folder: the index and its search cache (`.index.x1y2.tmp`),
#: plans, the member list and settings (`plan.md.tmp.4711`), links (`a.md.tmp`),
#: and our eight signs behind a whole name (`a.md.tmp-0a1b2c3d`).
_SIDE_FILE_RE = re.compile(
    r"\.tmp-[0-9a-f]{8}$|^\.(?:index|bm25)\..*\.tmp$|\.tmp\.\d+$|\.md\.tmp$")


#: {full path: the bytes that this process gave the file, None: it has removed it}.
_WRITTEN = {}
#: Those of them that were not there before this process wrote them.
_FRESH = set()


def begin():
    """A command begins: nothing is written yet."""
    _WRITTEN.clear()
    _FRESH.clear()


def written():
    """{full path: its bytes, or None for a removed file}, since begin().

    The folder may have changed since. Whoever has to say what became of a note
    compares with this text, not with what lies there now.
    """
    return dict(_WRITTEN)


def is_fresh(path):
    """Has this process made this file, where none was?"""
    return _real(path) in _FRESH


def _real(path):
    """The same for each way that leads to its folder. The file itself can be a link."""
    folder, name = os.path.split(os.path.abspath(path))
    return os.path.join(os.path.realpath(folder), name)


def _note(path, data):
    _WRITTEN[os.path.abspath(path)] = data


def _note_as_it_is(path):
    try:
        with open(path, "rb") as f:
            _note(path, f.read())
    except OSError:  # it is gone again, or nobody may read it: the save will say so
        pass


def stands_for(path):
    """The command says what is true of this file, which somebody else has written:
    then its save takes it along as if it had written it.
    """
    _note_as_it_is(path)


def _files_below(folder):
    return [os.path.join(where, name) for where, _, names in os.walk(folder)
            for name in names]


def is_side_file(name):
    """True if a file of this name is a side file that nobody has moved yet."""
    return _SIDE_FILE_RE.search(re.split(r"[/\\]", name)[-1]) is not None


def _flush(fd):
    """Everything written to `fd` is on the drive, not only on its way there.

    On macOS fsync() hands the data to the drive and does not wait for it; only
    F_FULLFSYNC does. A network drive may not know it, then fsync() has to do.
    """
    if sys.platform == "darwin":
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
            return
        except OSError:
            pass
    os.fsync(fd)


def _mode_of(path):
    """The permission bits of the file that is replaced, None if there is none."""
    try:
        return os.stat(path).st_mode & 0o7777
    except OSError:
        return None


def write_whole(path, text, mode=None, waits=None):
    """Write `text` (str as UTF-8, or bytes) to `path`, whole or not at all.

    Line ends are written as they stand in `text`. `mode` are the permission bits;
    without it a file that is there keeps its own, and a new one gets what the
    file mask of the person gives. A link at `path` gives way to the file: nothing
    is ever written through it. If this raises, the old file is as it was and no
    side file stays. `waits`: how long a file may be busy (filelock.SHORT_WAITS for
    whoever would rather go on without it); without them as long as for a note.
    """
    data = text if isinstance(text, bytes) else text.encode("utf-8")
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    side = os.path.join(folder, ".tmp-" + uuid.uuid4().hex[:8])
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    # A private file is private from its first moment, not only after the chmod.
    fd = os.open(side, flags, 0o666 if mode is None else mode & 0o666)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            _flush(f.fileno())
        fresh = not os.path.lexists(path)
        bits = _mode_of(path) if mode is None else mode
        if bits is not None:
            os.chmod(side, bits)
        # Readers take no lock, and on Windows any of them blocks the move.
        filelock.retry_busy(lambda: os.replace(side, path), waits=waits)
    except BaseException:
        try:
            os.unlink(side)
        except OSError:
            pass
        raise
    if fresh:
        _FRESH.add(_real(path))
    _note(path, data)


def append(path, text):
    """Add `text` to the end of a log. What stood there stays as it is."""
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(text)
    _note_as_it_is(path)


def copy(source, path):
    """Copy one file with its permission bits and its time."""
    shutil.copy2(source, path)
    _note_as_it_is(path)


def remove(path):
    """Remove one file; OSError as from os.remove."""
    os.remove(path)
    _note(path, None)


def remove_tree(folder, ignore_errors=False):
    """Remove a folder with all that is in it."""
    files = _files_below(folder)
    shutil.rmtree(folder, ignore_errors=ignore_errors)
    for path in files:
        if not os.path.lexists(path):
            _note(path, None)


def move_tree(source, folder):
    """Move a folder to a place where nothing is yet."""
    files = _files_below(source)
    shutil.move(source, folder)
    for path in files:
        _note(path, None)
    for path in _files_below(folder):
        _note_as_it_is(path)


_EXPORTS = [
    "append",
    "begin",
    "copy",
    "is_fresh",
    "is_side_file",
    "move_tree",
    "remove",
    "remove_tree",
    "stands_for",
    "write_whole",
    "written",
]

__all__ = list(_EXPORTS)
