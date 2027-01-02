"""agentware_lib.features.setupfound — what is on this computer from before `memfor setup` (layer: features).

Owns: look(), every memory that the names of before lead to, and the folder of settings
that AGENTWARE_CONFIG_HOME names; aliases(), the lines that open chats the old way and
what stands in their place; what a person has to know on that day: running plans, an older
engine in the nightly job.
Does NOT own: where the commands of today are led (agentware_lib.core.config.oldplace);
how a memory is entered (agentware_lib.features.setuprepo); the sentences
(agentware_lib.core.saysetup).
Layer deps: features -> core.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It reads and changes nothing: no shell file, no config.env, no scheduled job.
"""

import collections
import os
import re
import shlex

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.paths as paths
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.say as say
import agentware_lib.features.dreamgate as dreamgate
import agentware_lib.features.dreamsched as dreamsched
import agentware_lib.features.skilllock as skilllock

#: flat: the folders of memories without teams, the one that commands use today first.
#: roots: the repositories. gone: named, and not there. switches: a folder of settings.
Found = collections.namedtuple("Found", "flat roots gone switches")

#: Where a shell keeps the aliases that the onboarding has written.
_SHELL_FILES = (".zshrc", ".zprofile", ".zshenv", ".bashrc", ".bash_profile",
                ".bash_aliases", ".profile", os.path.join(".config", "fish", "config.fish"))
_ROLES = {"WORK_AW": "work", "PLAN_AW": "plan"}
_ALIAS = re.compile(r"^\s*(?:alias\s+|function\s+)?(WORK_AW|PLAN_AW)\b\s*(?:=|\(\)|\{|\s)")
#: The word that a person has typed to be asked nothing.
_ASK_NOTHING = "--dangerously-skip-permissions"
#: What a line of today opens.
_NEW = re.compile(r"scripts[/\\]memfor\b")
_ENGINE = re.compile(r"(?:<string>|\s)(/[^<>\n]*?|[A-Za-z]:[^<>\n]*?)[/\\]scripts[/\\]agentware\b")


def look():
    """Everything that config.env and the variables of before lead to -> Found."""
    flat, roots, gone = [], [], []
    for folder, is_root in oldplace.every():
        root = folder if is_root else oldplace.repository_around(folder)
        # A team that is not there is not a memory that is not there. And a drive that is not
        # connected leaves the empty folder on which it hangs.
        if root not in (None, folder):
            _add(roots, root)
        elif not os.path.isdir(folder) or not placecheck.holds_something(folder):
            _add(gone, folder)
        elif root:
            _add(roots, root)
        else:
            _add(flat, folder)
    return Found(flat, roots, gone, _switches())


def _add(folders, folder):
    folder = mysettings.real_folder(folder) if os.path.isdir(folder) else folder
    if folder not in folders:
        folders.append(folder)


def _switches():
    """The folder that AGENTWARE_CONFIG_HOME names, if settings or approved skills lie in
    it: they go on in every chat (D 7.1)."""
    folder = (os.environ.get("AGENTWARE_CONFIG_HOME") or "").strip()
    folder = os.path.expanduser(folder)
    usual = os.path.join(os.path.expanduser("~"), ".agentware")
    if not folder or not os.path.isdir(folder) or mysettings.same_folder(folder, usual):
        return None
    names = ("config.env", os.path.basename(skilllock._skill_lock_path()))
    if any(os.path.isfile(os.path.join(folder, name)) for name in names):
        return mysettings.real_folder(folder)
    return None


# --- the lines that open a chat ---------------------------------------------------------
def _old_lines():
    """{name of the alias: does it ask nothing?}, and the files in which they stand."""
    lines, files = {}, []
    for name in _SHELL_FILES:
        path = os.path.join(os.path.expanduser("~"), name)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                rows = f.read().splitlines()
        except OSError:
            continue
        for at, row in enumerate(rows):
            found = _ALIAS.match(row)
            text = _whole(rows, at) if found else ""
            if found and not _NEW.search(text):
                name = found.group(1)
                lines[name] = _ASK_NOTHING in text or lines.get(name, False)
                if path not in files:
                    files.append(path)
    return lines, files


def _whole(rows, at):
    """The alias that begins in this row; a function goes on to its end."""
    text = [rows[at]]
    if re.search(r"\(\)|\{\s*$|^\s*function\b", rows[at]) and "}" not in rows[at]:
        for row in rows[at + 1:at + 40]:
            text.append(row)
            if row.strip() in ("}", "end"):
                break
    return "\n".join(text)


def alias(name, asks_nothing=False):
    """`alias WORK_AW='<engine>/scripts/memfor --role work'`, for bash and zsh."""
    words = [say.place("memfor").replace(os.sep, "/"), "--role", _ROLES[name]]
    if asks_nothing:
        words += ["--", _ASK_NOTHING]
    return "alias %s=%s" % (name, shlex.quote(" ".join(shlex.quote(w) for w in words)))


def aliases(always=False):
    """(the files with old lines, the lines for their place). No lines if nothing of
    before is left; `always`: also if no file is known, for a launcher elsewhere."""
    old, files = _old_lines()
    names = [n for n in _ROLES if n in old] or (list(_ROLES) if always else [])
    return files, [alias(n, old.get(n, False)) for n in names]


# --- what goes on beside it ---------------------------------------------------------------
def running(folder):
    """The plan that is running in this memory now, or None."""
    return dreamgate.is_session_active(folder)


def old_engine():
    """The folder of another copy of memfor that the nightly job starts, if that copy is
    from before `memfor`; else None."""
    for path in (dreamsched._dream_launchd_plist_path(),
                 os.path.join(os.path.expanduser("~"), dreamsched.DREAM_CRON_REL)):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                found = _ENGINE.findall(f.read())
        except OSError:
            continue
        for folder in found:
            if os.path.isdir(folder) and not os.path.exists(
                    os.path.join(folder, os.path.relpath(say.place("memfor"),
                                                         paths.REPO_ROOT))):
                return folder
    return None


_EXPORTS = [
    "Found",
    "look",
    "alias",
    "aliases",
    "running",
    "old_engine",
]

__all__ = list(_EXPORTS)
