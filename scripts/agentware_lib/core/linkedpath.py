"""agentware_lib.core.linkedpath — does this name lead to another place? (layer: core).

Owns: is_link(), for a link and for a junction of Windows.
Does NOT own: where it leads, and whether that is allowed (core.mayuse).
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


_EXPORTS = [
    "is_link",
]

__all__ = list(_EXPORTS)
