"""agentware_lib.ops.closedplaces — what a session may not read (layer: ops).

Owns: closed(), the paths of every other memory on this computer; below(), is a path in a
folder; foreign_skills(), the
approved skills of other teams in the folder of the harness; chat_texts(), where Claude
Code and Codex keep what was said; unchanging(), what a chat may read and must not write,
because the lock hangs on it.
Does NOT own: the words of a harness for "closed" (ops.harnessopts); is there another
memory at all (core.mayuse.others); which repositories and teams there are
(core.config.mysettings).
Layer deps: ops -> core (config.configkeys, config.mysettings, orgkeys, paths,
startrecord), and inside one function features (skilllock).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Every path is a real one, without a link in it: Codex cannot close a link. A folder that
holds my own memory further down is never closed itself, only what else lies in it, item
by item. Codex 0.180.0 opens nothing for reading below a folder that is closed, so
"close the repository, open my team in it" would take the own notes away.

The price: what a later pull brings is not in the list before the next start.
"""

import json
import os
import re

import agentware_lib.core.config.configkeys as configkeys
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord


def closed(record, settings, here=()):
    """The other memories, their private files and the history of my repository, sorted.

    `here`: folders that the session works in, the engine and the project. One that lies
    in another memory is refused: open and closed cannot both be true.
    """
    repo = os.path.realpath(record["REPO"])
    keep = [os.path.realpath(record["MEMORY"]), os.path.join(repo, orgkeys.ORG_SHARED_DIR),
            os.path.join(repo, *orgkeys.ORG_REGISTRY_REL.split("/"))]
    mine = keep + [os.path.realpath(f) for f in here if f]
    walk = _Walk(keep, mine)
    for root in [repo] + mysettings.roots(settings) + [settings.get("flat")]:
        if root:
            walk.close(os.path.realpath(root))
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
            real = os.path.realpath(path)
            if real == path:
                self.close(path)
            elif not any(below(m, real) for m in self.mine):
                self.found.add(real)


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
    return [os.path.realpath(folder)]


def _private(record, settings):
    """`~/.memfor/private/<id>` of every other team, also of one that has none yet."""
    folder = os.path.realpath(os.path.join(paths.memfor_home(), "private"))
    try:
        ids = set(os.listdir(folder))
    except OSError:
        ids = set()
    ids.update(team.id for team in mysettings.teams(settings))
    return [os.path.join(folder, i) for i in ids - {record["TEAM_ID"]}]


def unchanging(record, project):
    """What no tool may write while there is another memory: the folder of memfor with the
    start records, the chat files and the settings, its older settings and the list of
    approved skills, and what runs in the engine. A record that is changed opens the lock.

    A folder that holds my notes or the project is not named itself, only the rest of it.
    """
    keep = [os.path.realpath(f) for f in (record["MEMORY"], project) if f]
    walk = _Walk(keep, keep)
    engine = os.path.realpath(record["ENGINE"])
    for folder in [paths.memfor_home()] + [os.path.join(engine, name)
                                           for name in ("scripts", ".claude")]:
        walk.close(os.path.realpath(folder))
    return sorted(walk.found | {os.path.realpath(f) for f in (
        configkeys.HOME_CONFIG, _skill_list())})


def _skill_list():
    import agentware_lib.features.skilllock as skilllock  # upward: it owns this place
    return skilllock._skill_lock_path()


# --- skills ------------------------------------------------------------------------
def foreign_skills(record):
    """{name: folder} of the approved skills that are not of this session's team.

    `skill sync` copies them into one folder for all chats and notes it in its lock file.
    A row with a `team_id` says whose skill it is. An older row does not: then it counts
    as ours only if our memory holds a skill of this name.
    """
    try:
        with open(_skill_list(), encoding="utf-8") as f:
            data = json.load(f)
        rows = data["skills"].items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    out = {}
    for name, row in rows:
        if not isinstance(row, dict) or row.get("status") != "installed":
            continue
        ours = row["team_id"] == record["TEAM_ID"] if row.get("team_id") else os.path.isdir(
            os.path.join(record["MEMORY"], "skills", name))
        if not ours:
            folder = row.get("harness_dir") or data.get("harness_dir") or os.path.join(
                "~", ".claude", "skills")
            out[name] = os.path.realpath(os.path.join(os.path.expanduser(folder), name))
    return out


# --- chats -------------------------------------------------------------------------
def harness_home(harness):
    """Where Claude Code or Codex keeps its settings and chats."""
    variable, folder = {"claude": ("CLAUDE_CONFIG_DIR", ".claude"),
                        "codex": ("CODEX_HOME", ".codex")}[harness]
    return os.path.realpath(os.environ.get(variable) or os.path.join(
        os.path.expanduser("~"), folder))


def chat_texts(harness):
    """The files and folders in which a harness keeps what was said, there or not."""
    names = {"claude": ("projects", "history.jsonl"),
             "codex": ("sessions", "archived_sessions", "history.jsonl")}[harness]
    return [os.path.join(harness_home(harness), name) for name in names]


_EXPORTS = [
    "closed",
    "below",
    "foreign_skills",
    "harness_home",
    "chat_texts",
    "unchanging",
]

__all__ = list(_EXPORTS)
