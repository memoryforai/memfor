"""agentware_lib.core.notenames — what the name of a file in a memory says (layer: core).

Owns: local(), the files that never leave this computer; own_place(), those that memfor
sends by itself; readable(), is it UTF-8; bad_name(), the names that another system
cannot hold; same_name(), the key under which two names are one file on some system.
Does NOT own: the ignore rules a memory is made with (core.kblayout, read here);
side files of a writer (core.wholefile); types and sizes that stay out
(agentware_lib.ops.kbstage).
Layer deps: core -> core only (kblayout, for the lists).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Pure: a name in, an answer out. Nothing here looks at the disk, so the answer is
the same on every computer.
"""

import os
import re
import unicodedata

import agentware_lib.core.kblayout as kblayout

#: Working files of other programs. They can hold text that nobody has saved yet:
#: vim's and Kate's swap file, Word's `~$` and `~WR` files, LibreOffice, emacs, the
#: side files of GNOME's, JetBrains' and the Mac's editors, a deleted file that somebody
#: still has open, the old copy of many editors, and what the Mac lays beside a file.
_WORKING = re.compile(
    r"^\..+\.(sw[a-z]|kate-swp)$|^\.sw[a-p]$|^~\$|^\.~lock\..*#$|^#.*#$|^\.#|~$|^~WR.+\.tmp$"
    r"|^\.(goutputstream-|fuse_hidden|nfs[0-9a-f]{8})|___jb_(tmp|old|bak)___$"
    r"|\.sb-[0-9a-f]{8}-\w{6}$|^\._|^Icon\r$")

#: A folder of this name is local wherever it lies. `logs` is not among them: it
#: counts only directly below the memory, `learnings/logs/keep.md` is a note.
_LOCAL_FOLDERS = frozenset(
    [d for d in kblayout.KB_GITIGNORE_DIR_RULES if d != "logs"] + ["__pycache__"])
_LOCAL_FILES = frozenset(
    kblayout.KB_DERIVED_GITIGNORE_RELS + (kblayout.KB_INDEX_LOCK_REL,))

#: git on Windows refuses these, and with them every commit that holds one.
_NOT_ON_WINDOWS = re.compile(
    r'[<>:"|?*\\\x00-\x1f]|[. ]$'
    r"|^(con|prn|aux|nul|com[1-9]|lpt[1-9]|conin\$|conout\$)(?=[. ]|$)", re.I)
_LONGEST = 255  # bytes, on Linux; a Mac counts letters


def local(inner):
    """True if memfor never sends this file.

    `inner` is its path inside its team, `shared/` or the flat memory, None for a
    file beside the memory.
    """
    if inner is None:
        return False
    *folders, name = inner.split("/")
    return (bool(_LOCAL_FOLDERS.intersection(folders))
            or folders[:1] == ["logs"]
            or name == ".DS_Store"
            or inner in _LOCAL_FILES
            or _WORKING.search(name) is not None)


def own_place(inner):
    """Does this name lie where memfor itself writes (kblayout.OWN_DIRS, OWN_FILES)? Then a
    new file goes by itself. `inner` as for local(); None is not asked about.
    """
    if inner is None:
        return True
    first, below, _ = inner.partition("/")
    return first in (kblayout.OWN_DIRS if below else kblayout.OWN_FILES)


def readable(name):
    """Is this name UTF-8? One from an old archive may not be, and a list that names it
    cannot be written.
    """
    return not any("\ud800" <= sign <= "\udfff" for sign in name)


def bad_name(inner):
    """Why another system cannot hold this name, or None."""
    parts = inner.split("/")
    if not readable(inner):
        return "its name is not written in UTF-8: rename it"
    if any(_NOT_ON_WINDOWS.search(p) for p in parts):
        return "Windows cannot hold this name: rename it"
    if any(len(os.fsencode(p)) > _LONGEST for p in parts):
        return ("Linux cannot hold a name of more than %d bytes: make it shorter"
                % _LONGEST)
    return None


def same_name(path):
    """Two paths with one key cannot lie side by side on every system.

    They differ only in upper and lower case, or in the form of an accent.
    """
    return unicodedata.normalize("NFC", path).casefold()


_EXPORTS = [
    "local",
    "own_place",
    "readable",
    "bad_name",
    "same_name",
]

__all__ = list(_EXPORTS)
