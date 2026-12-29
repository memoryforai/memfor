"""agentware_lib.core.config.oldplace — where the names of before lead (layer: core).

Owns: find(), the folder that today's variables and config.env name, with the one
name that says it; every(), all of them, for `memfor setup`; and what tells a mistyped folder from a memory: holds_notes(),
repository_around(), team_names().
Does NOT own: the lookup that the commands of today use (agentware_lib.core.config.
configresolve; a test holds the two together); what follows from the answer
(…config.whichteam).
Layer deps: core -> core only (config, mysettings, notenames, orgkeys, wholefile).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

`AGENTWARE_KNOWLEDGE_DIR`, `AGENTWARE_ORG_ROOT` with `AGENTWARE_TEAM`, and
`AGENTWARE_CONFIG_HOME` go on for scripts and scheduled lines. A name that leads to
no memory makes none: the folder it would begin is never begun.
"""

import collections
import os

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.wholefile as wholefile

#: `by`: the name that says it; `is_set`: a variable really says it, not only the
#: config.env that every command reads.
OldPlace = collections.namedtuple("OldPlace", "folder by is_set")


def _said(name):
    return (os.environ.get(name) or "").strip()


def find():
    """Where today's lookup leads (configresolve.resolve_knowledge_dir), or None.

    The same order, name by name, because the answer has to say WHICH name leads
    there. A test holds the two together.
    """
    folder = _said(config.CONFIG_KEY)
    if folder:
        return OldPlace(_full(folder), config.CONFIG_KEY, True)
    for name in config.CONFIG_PATHS:
        for folder in filter(None, _lines_of(name, config.CONFIG_KEY)):
            return OldPlace(_full(folder), *_file_says(name))
    said = []
    for key in (orgkeys.ORG_ROOT_KEY, orgkeys.ORG_TEAM_KEY):
        if _said(key):
            said.append((_said(key), key, True))
            continue
        for name in config.CONFIG_PATHS:
            words = _lines_of(name, key)
            if words:  # an empty one counts here, as it does today
                said.append((words[0],) + _file_says(name))
                break
    if len(said) < 2 or not all(word for word, _by, _set in said):
        return None
    (root, _by, _set), (team, _by, _set) = said
    # The name of the team is the one that is mistyped; it speaks if both are set.
    by = next((name for _word, name, is_set in reversed(said) if is_set), said[1][1])
    return OldPlace(os.path.abspath(os.path.join(_full(root), orgkeys.ORG_TEAMS_DIR, team)),
                    by, any(is_set for _word, _name, is_set in said))


def every():
    """[(folder, is it a repository)]: all that the variables and each config.env name,
    also what another name hides; the one of find() is among them. The file in the home
    is read too if AGENTWARE_CONFIG_HOME names another one.
    """
    files = list(config.CONFIG_PATHS)
    usual = os.path.join(os.path.expanduser("~"), ".agentware", "config.env")
    if usual not in files:
        files.append(usual)
    out = []
    for key, is_root in ((config.CONFIG_KEY, False), (orgkeys.ORG_ROOT_KEY, True)):
        for folder in [_said(key)] + [w for name in files for w in _lines_of(name, key)]:
            if folder and (_full(folder), is_root) not in out:
                out.append((_full(folder), is_root))
    return out


def _full(folder):
    return os.path.abspath(os.path.expanduser(folder))


def _file_says(name):
    """(by, is_set) of a config.env: one that a variable names counts as set."""
    named = _said("AGENTWARE_CONFIG_HOME")
    if named and name == os.path.join(named, "config.env"):
        return "AGENTWARE_CONFIG_HOME", True
    return "config.env", False


def _lines_of(name, key):
    """Every value that one config.env has for `key`."""
    found = []
    try:
        with open(name, encoding="utf-8") as f:
            for text in f:
                word, is_, value = text.strip().partition("=")
                if is_ and not word.startswith("#") and word.strip() == key:
                    found.append(value.strip().strip('"').strip("'"))
    except OSError:
        pass
    return found


def holds_notes(folder):
    """True if a file lies there that git would keep. One `recall` in a mistyped
    folder leaves logs, caches, a lock and lists there: these do not count."""
    for here, folders, files in os.walk(folder):
        folders[:] = [d for d in folders if d != ".git"]
        inner = os.path.relpath(here, folder).replace(os.sep, "/")
        for name in files:
            place = name if inner == "." else inner + "/" + name
            if not (name == ".gitignore" or notenames.local(place)
                    or wholefile.is_side_file(name)):
                return True
    return False


def repository_around(folder):
    """The repository whose `teams/` holds this folder, or None: a flat memory."""
    above = os.path.dirname(os.path.abspath(folder))
    root = os.path.dirname(above)
    if (os.path.basename(above) == orgkeys.ORG_TEAMS_DIR
            and os.path.isfile(os.path.join(root, *orgkeys.ORG_REGISTRY_REL.split("/")))):
        return root
    return None


def team_names(root):
    """The names of all teams in the member list, [] if it cannot be read."""
    try:
        rows = mysettings.repository_in(root).registry()
        return [r.get("name") for r in rows.get("teams", []) if isinstance(r, dict)]
    except mysettings.Unusable:
        return []


_EXPORTS = [
    "OldPlace",
    "find",
    "every",
    "holds_notes",
    "repository_around",
    "team_names",
]

__all__ = list(_EXPORTS)
