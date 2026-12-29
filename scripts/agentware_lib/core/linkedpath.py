"""agentware_lib.core.linkedpath — does this name lead to another place? (layer: core).

Owns: is_link(), for a link and for a junction of Windows; walk(), `os.walk` that goes
into neither and says what it left out.
Does NOT own: where it leads, and what is done about it (ops.savelist for a save,
core.config.sessionplace for a session, which no link may lead into another memory).
Layer deps: none.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Everybody may make a junction, a link only an administrator, so there it is what people
have. Python says of it that it is no link, and `os.walk` and git go into it as into an
ordinary folder: a note of another team would be read, written or saved as one of mine.
"""

import os
import stat

_JUNCTION = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT, which `stat` names on Windows only


def is_link(path):
    """A link, wherever it leads, or a junction."""
    try:
        found = os.lstat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISLNK(found.st_mode) or getattr(found, "st_reparse_tag", 0) == _JUNCTION


def walk(top, left_out=None, **how):
    """As os.walk, from the top down. A folder that leads to another place is not among
    the folders: os.walk goes into a junction. `left_out` is called with the path of each,
    before the rest of its folder comes: it may refuse the whole walk.
    """
    for here, folders, files in os.walk(top, **how):
        away = [name for name in folders if is_link(os.path.join(here, name))]
        for name in away if left_out else ():
            left_out(os.path.join(here, name))
        folders[:] = [name for name in folders if name not in away]
        yield here, folders, files


_EXPORTS = [
    "is_link",
    "walk",
]

__all__ = list(_EXPORTS)
