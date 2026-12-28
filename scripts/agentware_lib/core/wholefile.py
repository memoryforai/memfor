"""agentware_lib.core.wholefile — a file is written whole, or not at all (layer: core).

Owns: write_whole(), the one way a note, a list or a settings file gets onto the
disk: side file, flush to the drive, move; and is_side_file(), the one name
pattern of all side files, so that no save takes one along.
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


def write_whole(path, text, mode=None):
    """Write `text` (str as UTF-8, or bytes) to `path`, whole or not at all.

    Line ends are written as they stand in `text`. `mode` are the permission bits;
    without it a file that is there keeps its own, and a new one gets what the
    file mask of the person gives. A link at `path` gives way to the file: nothing
    is ever written through it. If this raises, the old file is as it was and no
    side file stays.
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
        bits = _mode_of(path) if mode is None else mode
        if bits is not None:
            os.chmod(side, bits)
        # Readers take no lock, and on Windows any of them blocks the move.
        filelock.retry_busy(lambda: os.replace(side, path))
    except BaseException:
        try:
            os.unlink(side)
        except OSError:
            pass
        raise


_EXPORTS = [
    "is_side_file",
    "write_whole",
]

__all__ = list(_EXPORTS)
