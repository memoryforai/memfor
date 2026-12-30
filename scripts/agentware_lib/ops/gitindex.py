"""agentware_lib.ops.gitindex — in which index the git calls of this moment work (layer: ops).

Owns: instead(), from now on every git call in this folder works in another index file
than the person's; and of(), which one that is.
Does NOT own: the lock of git's index, the copy itself and when it takes the place of the
person's (agentware_lib.ops.saveindex); how git is called (agentware_lib.ops.gitenv, which
asks here for each call).
Layer deps: ops -> none.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It counts for this thread alone: another one, which only looks at the memory, goes on
reading the person's index.
"""

import contextlib
import contextvars
import os

_now = contextvars.ContextVar("memfor_index", default=(None, None))


def of(folder):
    """The index file for a git call in this folder, None for git's own."""
    top, path = _now.get()
    return path if folder and top and _one(folder) == _one(top) else None


def _one(folder):
    """On Windows git writes C:/notes, and Python C:\\notes."""
    return os.path.normcase(os.path.normpath(folder))


@contextlib.contextmanager
def instead(top, path):
    """In here each git call in the folder `top` works in the index file `path`."""
    before = _now.set((top, path))
    try:
        yield
    finally:
        _now.reset(before)


_EXPORTS = [
    "of",
    "instead",
]

__all__ = list(_EXPORTS)
