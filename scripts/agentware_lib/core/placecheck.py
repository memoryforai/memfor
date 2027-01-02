"""agentware_lib.core.placecheck — does the setting lead to a memory at all? (layer: core).

Owns: look(), whether the folder that the settings name is a place where nothing may
be written: it is not there, or it is the folder of a team that nobody has made;
line(), the same in one line for the start of a chat; is_memory(), the question for one
folder; teams_here(), the teams of a memory that can be used on this computer;
still_there(), asked by a writer that has waited for its lock: is the folder that look()
has found still that of a team.
Does NOT own: which folder the settings name (agentware_lib.core.config); the sentences
for a person (agentware_lib.core.sayteam); which commands go on all the same
(agentware_lib.cli); who is a member (agentware_lib.ops.team).
Layer deps: core -> core only (config, filelock, kblayout, linkedpath, notenames, orgkeys,
teamid, wholefile).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A wrong name makes nothing. One misspelled team name used to become a folder with a
log, then a memory with a note, and at last a team on the server. The hooks ask here
too (`scripts/hooks/place.sh`), so there is one answer.
"""

import collections
import contextlib
import json
import os

import agentware_lib.core.config as config
import agentware_lib.core.filelock as filelock
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile

#: A setting that leads nowhere. folder: where it leads. team: the name of the team
#: that is not there, None if the folder of the whole memory is missing; then `missing`
#: is that folder. root: the memory. key, by_env: the setting that is wrong, and
#: whether it is a variable of this terminal or stands in config.env. No key: no setting
#: is wrong, the next command finds the team.
Wrong = collections.namedtuple("Wrong", "folder team root missing key by_env")

_SURE = (kblayout.MAIN_REL, kblayout.SENTINEL_REL)
#: The folders of teams that look() has found for this process, and what named each: see
#: _setting(); no key: a session, or what `memfor setup` has entered.
_FOUND = {}


class Gone(filelock.NoLock):
    """The team has left its folder while a writer was waiting for the lock there. Whoever
    knows only NoLock is refused all the same. `wrong`: a Wrong."""

    def __init__(self, wrong):
        super().__init__("no folder", wrong.folder)
        self.wrong = wrong


# --- what stands in a memory -------------------------------------------------
def _listed(root):
    """The names in the member list; None if it is there and cannot be read."""
    try:
        with open(os.path.join(root, *orgkeys.ORG_REGISTRY_REL.split("/")),
                  encoding="utf-8") as f:
            rows = json.load(f)["teams"]
        return {row.get("name") for row in rows if isinstance(row, dict)}
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, KeyError, TypeError):
        return None


def holds_something(folder):
    """Does a file lie in here that git would keep? Logs, caches, lock files, lists
    that are made anew and `.gitignore` are none: a look into a folder leaves them.
    """
    if any(os.path.isfile(os.path.join(folder, name)) for name in _SURE):
        return True
    try:
        return _keeps_a_file(folder)
    except OSError:  # part of it cannot be read: nobody may call it empty
        return True


def _raise(exc):
    raise exc


def _keeps_a_file(folder):
    for where, folders, files in os.walk(folder, onerror=_raise):
        inside = os.path.relpath(where, folder).replace(os.sep, "/")
        front = "" if inside == "." else inside + "/"
        folders[:] = [d for d in folders if not notenames.local(front + d + "/x")]
        links = [d for d in folders if linkedpath.is_link(os.path.join(where, d))]
        for name in files + links:
            if (name != kblayout.GITIGNORE_REL and not wholefile.is_side_file(name)
                    and not notenames.local(front + name)):
                return True
    return False


def _is_team(root, name, listed):
    folder = os.path.join(root, orgkeys.ORG_TEAMS_DIR, name)
    if not os.path.isdir(folder):
        return False
    return listed is None or holds_something(folder) or (
        name in listed and not _renamed(root, listed))


def _renamed(root, listed):
    """Has a team another name here than in the member list? Somebody has renamed its
    folder by hand, and the empty one with the old name is no team any more.
    """
    teams = os.path.join(root, orgkeys.ORG_TEAMS_DIR)
    with contextlib.suppress(OSError):
        return any(teamid.read(os.path.join(teams, name))
                   for name in os.listdir(teams) if name not in listed)
    return False


def teams_here(root):
    """The names of the teams whose folder is on this computer, sorted."""
    try:
        names = os.listdir(os.path.join(root, orgkeys.ORG_TEAMS_DIR))
    except OSError:
        return []
    listed = _listed(root)
    return sorted(name for name in names if _is_team(root, name, listed))


def is_memory(folder):
    """Is a memory here? In `teams/` only a team that somebody has made is one."""
    above, name = os.path.split(folder)
    root = os.path.dirname(above)
    if os.path.basename(above) == orgkeys.ORG_TEAMS_DIR and os.path.isdir(root):
        return _is_team(root, name, _listed(root))
    return os.path.isdir(folder)


# --- the settings ------------------------------------------------------------
def _said_by_env(key):
    return bool((os.environ.get(key) or "").strip())


def _setting():
    """(the setting that names the folder, whether a variable says so)."""
    if _said_by_env(config.CONFIG_KEY):
        return config.CONFIG_KEY, True
    if config._read_config_key(config.CONFIG_KEY):
        return config.CONFIG_KEY, False
    return orgkeys.ORG_TEAM_KEY, _said_by_env(orgkeys.ORG_TEAM_KEY)


def look():
    """-> Wrong, or None: the settings lead to a memory, or there are none yet.

    A session, and what `memfor setup` has entered, was looked at before it gave an
    answer (core.config.sessionplace), and it has other ways out than these settings.
    startrecord.Refused from there.
    """
    place = config.session_place()
    if place is not None:
        if place.team:
            _FOUND.setdefault(place.memory, (None, False))
        return None
    folder = config.resolve_knowledge_dir()
    if not folder:
        return None
    above, name = os.path.split(folder)
    root = os.path.dirname(above)
    key, by_env = _setting()
    if is_memory(folder):
        if os.path.basename(above) == orgkeys.ORG_TEAMS_DIR and os.path.isdir(root):
            _FOUND[folder] = key, by_env
        return None
    of_team = os.path.basename(above) == orgkeys.ORG_TEAMS_DIR
    if of_team and os.path.isdir(root):
        return Wrong(folder, name, root, None, key, by_env)
    if key == orgkeys.ORG_TEAM_KEY:
        root = config.resolve_org_root()
        if os.path.isdir(root):  # the name of the team is a path that leads nowhere
            return Wrong(folder, config.resolve_team(), root, None, key, by_env)
        key, by_env = orgkeys.ORG_ROOT_KEY, _said_by_env(orgkeys.ORG_ROOT_KEY)
        return Wrong(folder, None, None, root, key, by_env)
    return Wrong(folder, None, None, folder, key, by_env)


def still_there(folder):
    """For whoever holds the lock in `folder`: Gone if look() has found a team there, and
    now another command, or git, has brought the new name of that team. What is left of the
    old folder, lists and the lock itself, would else take the note, and be sent as a team.
    """
    above, name = os.path.split(folder)
    root = os.path.dirname(above)
    if folder in _FOUND and not _is_team(root, name, _listed(root)):
        raise Gone(Wrong(folder, name, root, None, *_FOUND[folder]))


def line():
    """For the start of a chat: what is wrong, in one line, or ""."""
    wrong = look()
    if wrong is None:
        return ""
    where = ("the variable %s" if wrong.by_env else "%s in " + config.HOME_CONFIG
             ) % wrong.key
    if wrong.team is None:
        what = "'%s' does not exist. It may have moved or be on a drive that is not " \
               "connected" % wrong.missing
    else:
        what = "there is no team '%s' in '%s' (teams: %s)" % (
            wrong.team, wrong.root, ", ".join(teams_here(wrong.root)) or "none")
    return ("AGENTWARE_STATUS: NO_MEMORY — %s; %s says so. Nothing is read, saved or "
            "logged in this session. Tell the operator this first, and do not run "
            "onboarding: any agentware command names the way out." % (what, where))


_EXPORTS = [
    "Wrong",
    "Gone",
    "holds_something",
    "is_memory",
    "teams_here",
    "look",
    "still_there",
    "line",
]

__all__ = list(_EXPORTS)
