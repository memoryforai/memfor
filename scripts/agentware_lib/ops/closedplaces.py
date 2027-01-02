"""agentware_lib.ops.closedplaces — what a session may not read (layer: ops).

Owns: closed(), the paths of every other memory on this computer, and all_but(), the rest
of the computer; below(), is a path in a folder; foreign_skills() and own_skills(), the
approved skills in the folder of the harness; chat_texts(), where Claude Code and Codex
keep what was said; unchanging(), what a chat may read and must not write, because the
lock hangs on it.
Does NOT own: whose a skill is (features.skillowner); the words of a harness for "closed"
(ops.harnessopts, ops.codexopts); is there another memory at all (core.mayuse.others);
which repositories and teams there are
(core.config.mysettings).
Layer deps: ops -> core (config.configkeys, config.mysettings, linkedpath, orgkeys, paths,
startrecord, teamid), and inside two functions features (skilllock, skillowner).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Every path is a real one, without a link in it: Codex cannot close a link. A folder that
holds my own memory further down is never closed itself, only what else lies in it, item
by item. Codex 0.180.0 opens nothing for reading below a folder that is closed, so
"close the repository, open my team in it" would take the own notes away.

The price: what a later pull brings is not in the list before the next start.
"""

import os
import re
import string
import tempfile

import agentware_lib.core.config.configkeys as configkeys
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamid as teamid


def closed(record, settings, here=()):
    """The other memories, their private files and the history of my repository, sorted.

    `here`: folders that the session works in, the engine and the project. One that lies
    in another memory is refused: open and closed cannot both be true.
    """
    repo = linkedpath.real(record["REPO"])
    keep = [linkedpath.real(record["MEMORY"]), os.path.join(repo, orgkeys.ORG_SHARED_DIR),
            os.path.join(repo, *orgkeys.ORG_REGISTRY_REL.split("/"))]
    mine = keep + [linkedpath.real(f) for f in here if f]
    walk = _Walk(keep, mine)
    for root in [repo] + mysettings.roots(settings) + [settings.get("flat")]:
        if root:
            walk.close(linkedpath.real(root))
            walk.found.update(_history(root))
    walk.found.update(_private(record, settings))
    for folder in mine[len(keep):]:
        if any(below(folder, place) for place in walk.found):
            raise startrecord.Refused("other memory", path=folder)
    return sorted(walk.found)


class _Walk:
    """Everything in a folder except `keep`. A link leads to its target, unless a part of
    this session (`mine`) lies in there: a link to `/` would close the whole computer."""

    def __init__(self, keep, mine):
        self.keep, self.mine, self.found = keep, mine, set()

    def close(self, place):
        if place in self.keep:
            return
        if not any(below(k, place) for k in self.keep):
            self.found.add(place)
            return
        try:
            names = sorted(os.listdir(place))
        except OSError as exc:
            raise startrecord.Refused("file unreadable", path=place,
                                      reason=exc.strerror or str(exc)) from None
        for name in names:
            path = os.path.join(place, name)
            real = linkedpath.real(path)
            if real == path:
                self.close(path)
            elif not any(below(m, real) for m in self.mine):
                self.found.add(real)


def all_but(places):
    """Everything on this computer except `places`, as few paths as possible.

    A folder is named as a whole unless one of the places lies in it. A link is named
    only if it leads into none of them. What cannot be read is left out, and so is what
    comes later directly beside a closed place. In a folder for passing files only the way
    to a place is followed: the rest there may be gone in the next moment.
    """
    found, places = [], set(places)
    passing = {linkedpath.real(f) for f in ("/tmp", tempfile.gettempdir())}

    def look(folder):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return
        for name in names:
            path = os.path.join(folder, name)
            real = linkedpath.real(path)
            inner = any(below(place, real) for place in places)
            if path in _SECOND_NAMES or any(below(real, place) for place in places):
                continue
            if inner and real == path:
                look(path)
            elif not inner and folder not in passing and os.access(path, os.R_OK):
                found.append(path)

    for top in _tops():
        look(top)
    return found


#: On a Mac the whole drive lies in here a second time. The other two every sandbox makes.
_SECOND_NAMES = ("/System/Volumes/Data", "/proc", "/dev")


def _tops():
    if os.name != "nt":
        return ["/"]
    return [d for d in (c + ":\\" for c in string.ascii_uppercase) if os.path.isdir(d)]


def below(path, folder):
    """Is `path` this folder, or in it? Both are real paths."""
    path, folder = os.path.normcase(path), os.path.normcase(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _history(root):
    """The git folder of a repository, if it lies elsewhere: a clone made by
    `git worktree add` has only a file `.git`, and all notes of all teams lie there."""
    try:
        with open(os.path.join(root, ".git"), encoding="utf-8") as f:
            found = re.match(r"gitdir: (.+)", f.read())
    except (OSError, ValueError):   # a folder, as usual, or no git at all
        return []
    if not found:
        return []
    folder = os.path.join(root, found.group(1).rstrip("\r\n"))
    try:
        with open(os.path.join(folder, "commondir"), encoding="utf-8") as f:
            folder = os.path.join(folder, f.read().strip())
    except (OSError, ValueError):   # a submodule has all in one place
        pass
    return [linkedpath.real(folder)]


def _private(record, settings):
    """`~/.memfor/private/<id>` of every other team, also of one that has none yet, and
    what the scheduler writes about all of them."""
    folder = linkedpath.real(os.path.join(paths.memfor_home(), "private"))
    try:
        ids = set(os.listdir(folder))
    except OSError:
        ids = set()
    ids.update([kblayout.NIGHT_LOGS], (team.id for team in mysettings.teams(settings)))
    return [os.path.join(folder, i) for i in ids - {record["TEAM_ID"]}]


def unchanging(record, project):
    """What no tool may write while there is another memory: the folder of memfor with the
    start records, the chat files and the settings, its older settings and the list of
    approved skills, and what runs in the engine. A record that is changed opens the lock.

    A folder that holds my notes or the project is not named itself, only the rest of it.
    The engine of a run is open: a plan may be about memfor itself.
    """
    keep = [linkedpath.real(f) for f in (record["MEMORY"], project) if f]
    walk = _Walk(keep, keep)
    engine = linkedpath.real(record["ENGINE"])
    runs = [os.path.join(engine, name) for name in ("scripts", ".claude")]
    for folder in [paths.memfor_home()] + (runs if record["KIND"] != "run" else []):
        walk.close(linkedpath.real(folder))
    return sorted(walk.found | {linkedpath.real(f) for f in (
        configkeys.HOME_CONFIG, _skill_list())})


def _skill_list():
    import agentware_lib.features.skilllock as skilllock  # upward: it owns this place
    return skilllock._skill_lock_path()


# --- skills ------------------------------------------------------------------------
def foreign_skills(record):
    """{name: folder} of the approved skills that are not of this session's team."""
    return _skills(record, ours=False)


def own_skills(record):
    """{name: folder} of the approved skills of this session's team."""
    return _skills(record, ours=True)


def _skills(record, ours):
    """`skill sync` copies them into one folder for all chats and notes it in its lock file.
    Whose an entry is says one rule, that of the sync, also for an entry from before.
    """
    # Upward, so not at the top: a second rule here would open what the sync keeps apart.
    import agentware_lib.features.skillowner as skillowner
    try:
        lock = skillowner.load(record["MEMORY"])
    except OSError as exc:
        raise startrecord.Refused("file unreadable", path=os.path.join(
            record["MEMORY"], teamid.FILE), reason=exc.strerror or str(exc)) from None
    return {name: linkedpath.real(os.path.join(os.path.expanduser(lock.folder_of(row)), name))
            for name, row in (lock["skills"] if ours else lock.others).items()
            if row.get("status") == "installed"}


# --- chats -------------------------------------------------------------------------
def harness_home(harness):
    """Where Claude Code or Codex keeps its settings and chats."""
    variable, folder = {"claude": ("CLAUDE_CONFIG_DIR", ".claude"),
                        "codex": ("CODEX_HOME", ".codex")}[harness]
    return linkedpath.real(os.environ.get(variable) or os.path.join(
        os.path.expanduser("~"), folder))


def chat_texts(harness):
    """The files and folders in which a harness keeps what was said, there or not."""
    names = {"claude": ("projects", "history.jsonl"),
             "codex": ("sessions", "archived_sessions", "history.jsonl")}[harness]
    return [os.path.join(harness_home(harness), name) for name in names]


_EXPORTS = [
    "closed",
    "all_but",
    "below",
    "foreign_skills",
    "own_skills",
    "harness_home",
    "chat_texts",
    "unchanging",
]

__all__ = list(_EXPORTS)
