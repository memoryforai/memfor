"""agentware_lib.ops.teamsave — the id of a team, and its way into git and to the server (layer: ops).

Owns: what `team create` and `team register` do besides the member list: news(), the
server's state before a name is taken; quiet(), nothing else moves in the memory while
they write; number(), the id that a team gets; send(), one save and one send with the
member list, and the look whether the team there is the one that was made here.
Does NOT own: the member list and the two commands (agentware_lib.ops.team); how an id is
read or calculated (agentware_lib.core.teamid); the save and the send
(agentware_lib.ops.savewritten); the sentences (agentware_lib.core.sayteam).
Layer deps: ops -> core (config, filelock, notenames, orgkeys, say, teamid, wholefile) and ops
(fetchedlook, gitenv, gitobjects, saver, savewritten, shelf, typedword).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Two people can give one name to two teams at the same moment. Whoever is first on the
server has it: the other one is told so, and nothing of his team stays.
"""

import contextlib
import os
import platform

import agentware_lib.core.config as config
import agentware_lib.core.filelock as filelock
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.say as say
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.saver as saver
import agentware_lib.ops.savewritten as savewritten
import agentware_lib.ops.shelf as shelf
import agentware_lib.ops.typedword as typedword


class Refused(Exception):
    """Nothing is made. `situation` and `parts` are for core.sayteam.said, `more` are
    sentences that a person has to read besides.
    """

    def __init__(self, situation, more=(), **parts):
        super().__init__(situation)
        self.situation, self.parts, self.more = situation, parts, list(more)


def _sends():
    return config.resolve_kb_autocommit() != "0" and config.resolve_kb_push() != "0"


# --- before anything is written ----------------------------------------------
def news(root):
    """Bring the server's state into the folder -> the sentences of it. Whoever is not
    connected goes on: the next send finds out who was first.
    """
    clone = gitenv.Clone(root)
    if not clone.known or saver.is_engine(clone):
        return []
    if not _sends() or not gitenv.asked(clone.top, "remote"):
        typedword.finish_move(root)
        return []
    with typedword.teams_to_come(root):
        word = typedword.received(root)
    return word.said if word.went else []  # why not is the matter of the send


@contextlib.contextmanager
def quiet(root):
    """No save and no pull moves a file of this memory meanwhile. One that did, between
    the reading and the writing of the member list, would lose the row of a colleague.
    """
    clone = gitenv.Clone(root)
    if not clone.known:
        yield
        return
    lock = gitenv.Lock(clone.save_lock, saver.WAIT)
    try:
        lock.__enter__()
    except gitenv.Busy as exc:
        raise filelock.NoLock("held", root, seconds=saver.WAIT, reason=str(exc)) from exc
    except OSError as exc:
        raise filelock.NoLock("not writable", root, reason=exc.strerror) from exc
    try:
        yield
    finally:
        lock.__exit__()


# --- the id ------------------------------------------------------------------
def folder_of(root, team):
    return os.path.join(root, orgkeys.ORG_TEAMS_DIR, team)


def ids(root):
    """{team: its id} of all folders here that have one."""
    above = os.path.join(root, orgkeys.ORG_TEAMS_DIR)
    out = {}
    for name in sorted(os.listdir(above)) if os.path.isdir(above) else ():
        with contextlib.suppress(OSError):  # this team's own command says why
            number_ = teamid.read(os.path.join(above, name))
            if number_:
                out[name] = number_
    return out


def _calculated(root, team):
    """A team from before there were ids gets the same one on every computer. One that
    git does not have yet stands only here, so it gets a new one.
    """
    clone = gitenv.Clone(root)
    head = clone.head() if clone.known else None
    if not head or not gitenv.names(clone.top, "ls-tree", "-z", "--full-tree",
                                    "--name-only", head, clone.folder(team)):
        return teamid.new()
    if gitenv.line(clone.top, "rev-parse", "--is-shallow-repository") == "true":
        raise Refused("no id", why=str(teamid.Shallow()))
    first = gitenv.line(clone.top, "rev-list", "--max-parents=0", "HEAD").split("\n")
    return teamid.calculate(first, team)


def number(root, team, made, another):
    """The id that has to be written into this team's folder, None if it has its own.

    made      the team is made by this very command
    another   the person asks for a new one: this folder is a copy of another team's
    """
    have = ids(root)
    twin = next((name for name, one in have.items()
                 if name != team and one == have.get(team)), None)
    if another:
        if not twin:
            raise Refused("no second id", team=team)
        return teamid.new()
    if twin:
        raise Refused("two with one id", team=team, other=twin)
    try:
        if teamid.read(folder_of(root, team)):
            return None
    except OSError as exc:
        raise Refused("no id", why="teams/%s/%s cannot be read: %s"
                      % (team, teamid.FILE, exc.strerror or exc)) from exc
    return teamid.new() if made else _calculated(root, team)


def write(root, team, id_):
    wholefile.write_whole(os.path.join(folder_of(root, team), teamid.FILE), id_ + "\n")


# --- into git and to the server ----------------------------------------------
def maker(clone, rev, team):
    """Who has made the team that has this name in `rev`: the first in the member list,
    or else who has sent its id.
    """
    path = clone.pre + orgkeys.ORG_REGISTRY_REL
    rows = fetchedlook.record(gitobjects.texts(clone.top, rev, [path])[path]).get("members")
    for row in rows if isinstance(rows, list) else ():
        if isinstance(row, dict) and row.get("team") == team and row.get("user"):
            return str(row["user"])
    said = gitenv.line(clone.top, "log", "--format=%an", rev, "--",
                       clone.folder(team) + teamid.FILE)
    return said.split("\n")[-1] or "somebody else"


def _beside(clone):
    """The member list, as git names it."""
    return (clone.pre if clone.known else "") + orgkeys.ORG_REGISTRY_REL


def _written(clone, root, team):
    """{file: its text}, what this command has written for git."""
    mine = (clone.folder(team) if clone.known
            else "%s/%s/" % (orgkeys.ORG_TEAMS_DIR, team))

    def ours(path):
        return path == _beside(clone) or (
            path.startswith(mine) and not notenames.local(path[len(mine):]))

    files = savewritten.files_for_git(clone, root)
    return {path: text for path, text in files.items() if ours(path)}


def _take_off_the_shelf(sent, wrote):
    """What this command has made itself is no text that a person could miss
    -> the sentences about all else that lies there now.
    """
    more = []
    for situation, parts in sent.notes:
        if "shelf" not in parts:
            continue
        his = [path for path in parts["file"] if path not in wrote]
        if his:
            more.append(say.saved(situation, **dict(parts, file=his)))
        else:
            shelf.clear(parts["shelf"])
    return more


def send(root, team, handle, title, made=None):
    """One save and one send of the team and of the member list
    -> (the sentences, the exit code).

    made   the id of a team that this command has made. If the server has another team
           of this name, Refused says who was faster
    """
    if config.resolve_kb_autocommit() == "0":
        return [], 0
    clone = gitenv.Clone(root)
    wrote = _written(clone, root, team)
    save = savewritten.Save(
        root, team, wrote, title=lambda files: title, beside=(_beside(clone),),
        me=fetchedlook.Me(handle, platform.node()))
    lines, code = save.run(0)
    there = save.sent.there if made and clone.known and save.sent else None
    if there:
        ids_there = {t.name: t.id for t in fetchedlook.teams(clone, there)}
        if ids_there.get(team, made) != made:
            raise Refused("taken", _take_off_the_shelf(save.sent, wrote), team=team,
                          who=maker(clone, there, team))
    return lines, code


_EXPORTS = [
    "Refused",
    "news",
    "quiet",
    "folder_of",
    "ids",
    "number",
    "write",
    "maker",
    "send",
]

__all__ = list(_EXPORTS)
