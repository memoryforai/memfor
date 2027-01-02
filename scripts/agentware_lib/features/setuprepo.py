"""agentware_lib.features.setuprepo — a memory that is there is entered on this computer (layer: features).

Owns: look(), what a folder holds and who I am in it, with every reason why it cannot be
entered; Entry.do(), which gives ids, sets git up for it, enters it in the settings, notes
its branch, tries the login and has it sent; branch(), the question on which branch or in which
place it is kept.
Does NOT own: a new memory (agentware_lib.ops.memorymake); the second copy that a typed
address begins (agentware_lib.features.setupcopy); every other sending
(agentware_lib.ops.savesend); the settings themselves
(agentware_lib.core.config.mysettings); the words of the command
(agentware_lib.features.placesetup); every sentence (agentware_lib.core.saysetup and say).
Layer deps: features -> core, ops.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Nothing is written before look() has found no fault. Each step of do() asks first whether
it is done already, so a call that was killed is finished by the next one, and a second
call changes nothing.
"""

import getpass
import os

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.routing as routing
import agentware_lib.core.say as say
import agentware_lib.core.saysetup as saysetup
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.asking as asking
import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlogin as gitlogin
import agentware_lib.ops.memorymake as memorymake
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saver as saver
import agentware_lib.ops.savesend as savesend
import agentware_lib.features.setupcopy as setupcopy
from agentware_lib.core.saysetup import Stop

_MANY = 20


# --- who I am -------------------------------------------------------------------------
def login_names():
    """How this person is called here, the best word first: the handle that is set for
    memfor, then the name of the login."""
    found = [routing.resolve_user_handle()]
    try:
        found.append(getpass.getuser())
    except (ImportError, KeyError, OSError):  # a computer that does not know it
        pass
    names = [routing._normalize_user_handle(n) for n in found if n]
    return list(dict.fromkeys(n for n in names if n))


def handle(word):
    """A typed HANDLE as the member list spells it."""
    name = routing._normalize_user_handle(word)
    if name is None:
        raise Stop("bad handle", word=word)
    return name


# --- what lies there ------------------------------------------------------------------
class Entry:
    """One repository and I in it, looked at and not changed."""

    def __init__(self, name, folder, me, teams, clone):
        self.name, self.folder, self.me = name, folder, me
        self.teams = teams            # {name of the folder: its id}
        self.clone = clone
        self.said = []                # what a person reads when it is done
        self.instead = False          # of another memory that was entered in this folder

    def tell(self, situation, **parts):
        self.said.append(saysetup.told(situation, **parts))

    def tell_saved(self, situation, parts):
        self.said.append(say.saved(situation, **parts))

    @property
    def larger(self):
        """What the repository holds beside the memory; then nothing is sent from it."""
        return savebranch.larger(self.clone) if self.clone.known else None

    def team_folder(self, team):
        return os.path.join(self.folder, orgkeys.ORG_TEAMS_DIR, team)

    def missing(self, data):
        """What do() would write now, as lines of the question; none if all is there."""
        rows = []
        known = (data.get("repositories") or {}).get(self.name) or {}
        if (known.get("me") != self.me or known.get("teams") != self._names()
                or not mysettings.same_folder(known.get("folder") or "", self.folder)):
            rows.append(("enter", {}))
        lacking = [t for t in self.teams if teamid.read(self.team_folder(t)) is None]
        if lacking:
            rows.append(("ids", dict(teams=lacking)))
        raw = [t for t in self.teams if not os.path.exists(
            os.path.join(self.team_folder(t), kblayout.SENTINEL_REL))]
        if raw:
            rows.append(("initialized", dict(teams=raw)))
        if self._links_are_followed():
            rows.append(("symlinks", {}))
        return [saysetup.row(kind, path=self.folder, repository=self.name, me=self.me,
                             **dict({"teams": sorted(self.teams)}, **parts))
                for kind, parts in rows]

    def _names(self):
        return {id_: team for team, id_ in self.teams.items()}

    # --- the steps
    def do(self, data_edit=None, ask=False, copy=None):
        """All of it. `data_edit(data)` is done in the same write as the entry. `ask`: a
        person is there who can say which branch is meant. `copy`: a setupcopy.Wish, where
        the second copy goes."""
        try:
            self._git_settings()
            self._files()
            mysettings.change(lambda data: self._enter(data, data_edit), create=True)
            memorymake.entered(self.folder)
            self._links()
            if self.clone.known:
                self._in_git(ask, copy)
            elif copy:
                raise Stop("copy needs git", path=self.folder)
        except (gitenv.GitError, OSError) as exc:
            raise Stop("git fails", reason=str(exc).strip().rstrip(".")) from exc

    def _links_are_followed(self):
        """A pushed link becomes a text file (D 6.7). Not where other work lies too: its
        links are not ours to change."""
        return (self.clone.known and not self.larger
                and self.clone.own_settings("core.symlinks")[0] != "false")

    def _git_settings(self):
        if self._links_are_followed():
            gitenv.git(self.clone.top, "config", "core.symlinks", "false")

    def _files(self):
        for team, id_ in self.teams.items():
            folder = self.team_folder(team)
            if teamid.read(folder) is None:
                wholefile.write_whole(os.path.join(folder, teamid.FILE), id_ + "\n")
            memorymake.initialized(folder, self.me)

    def _enter(self, data, more):
        self.instead = _fits(data, self.name, self.folder, self.teams, self.instead)
        if self.instead:
            _forget(data, self.name)
        known = data.get("repositories", {}).get(self.name)
        mysettings.enter_repository(data, self.name, self.folder, self.me)
        for team, id_ in self.teams.items():
            mysettings.enter_team(data, self.name, id_, team)
        if more:
            more(data)
        if known is None and "default" not in data and not data.get("flat"):
            mine = mysettings.teams(data)
            if len(mine) == 1:
                mysettings.choose_default(data, mine[0].id)

    def _links(self):
        """The links that lie in the memory already."""
        found = []
        for area in (orgkeys.ORG_TEAMS_DIR, orgkeys.ORG_SHARED_DIR):
            for here, folders, files in os.walk(os.path.join(self.folder, area)):
                links = [n for n in folders + files if linkedpath.is_link(os.path.join(here, n))]
                folders[:] = [n for n in folders if n not in links]
                found += [os.path.relpath(os.path.join(here, n), self.folder) for n in links]
        if found:
            more = ["and %d more" % (len(found) - _MANY)] if len(found) > _MANY else []
            self.tell("links", path=self.folder, files=sorted(found)[:_MANY] + more)

    def _in_git(self, ask, copy):
        self._left_out()
        more = self.larger
        if more:
            self.tell_saved("branch, larger repository", dict(path=more))
        clear = not more and branch(self, ask, copy)
        for team in self.teams:
            for situation, parts in saver.save(self.folder, team).notes:
                if not situation.startswith(("which branch", "larger")):  # told already
                    self.tell_saved(situation, parts)
        if copy:
            self._copy(copy)
        elif clear:
            self._to_the_server()

    def _copy(self, wish):
        there = setupcopy.fill(self, wish)
        self._note_address(there)
        self.tell("copy is there", address=there)

    def _note_address(self, there):
        there = there.replace(os.sep, "/")  # as setupcopy.place() writes a folder
        mysettings.change(lambda data: mysettings.enter_repository(
            data, self.name, self.folder, self.me, there))

    def _left_out(self):
        """The person's settings for all repositories that memfor leaves out here."""
        clone, what = self.clone, []
        if gitenv.asked(clone.top, "config", "--type=bool", "--get", "memfor.hooks"):
            return
        hooks = gitenv.asked(clone.top, "config", "core.hooksPath")
        if hooks and not clone.own_settings("core.hooksPath")[0]:
            what.append("core.hooksPath = %s" % hooks)
        if (gitenv.asked(clone.top, "config", "--type=bool", "--get", "commit.gpgSign")
                == "true" and not clone.own_settings("commit.gpgSign")[0]):
            what.append("commit.gpgSign = true")
        if what:
            self.tell("hooks left out", path=self.folder, what=what)

    # --- the server
    def _to_the_server(self):
        kept = savebranch.noted(self.clone)
        if not kept["remote"]:
            self.tell_saved("no second copy", dict(repository=self.name))
            return
        self._note_address(kept["place"])   # a person may have said it just now
        address = savebranch.lead(self.clone, kept["remote"])
        reach = gitlogin.can_reach(address)
        if reach.works_in_terminal and not reach.ok:
            self.said.append(say.login_needs(address, reach.names))
        elif not reach.ok:
            self.tell("server silent", address=address, reason=reach.reason)
        elif kept["branch"] == self.clone.branch() and _waits(self.clone, kept):
            self._send()

    def _send(self):
        """What every save does too: the news of the others come here with it."""
        sent = savesend.send(self.folder, me=saveanswer.me(self.me))
        for situation, parts in sent.notes + [n for n in (sent.why, sent.news) if n]:
            self.tell_saved(situation, parts)


def _waits(clone, kept):
    """Is something in git here that was never seen on this server? memfor's own name for
    its state does not count: it may still be the one of the place before."""
    there = savebranch.tracking(kept)
    known = ["^" + there] if savebranch.known(clone, there) else []
    return bool(gitenv.line(clone.top, "rev-list", "-n", "1", kept["branch"], *known))


# --- the look -------------------------------------------------------------------------
def _registry(folder):
    path = os.path.join(folder, *orgkeys.ORG_REGISTRY_REL.split("/"))
    if not os.path.isfile(path):
        raise Stop("no memory there", path=folder)
    return mysettings.repository_in(folder).registry()


def look(name, folder, me=None, data=None, instead=False):
    """What `setup repo NAME FOLDER --me HANDLE` would enter -> Entry. Stop, or
    mysettings.Unusable, if it cannot be; nothing was changed then. `instead`: also if another
    memory was entered under this name in the same folder."""
    folder = os.path.expanduser(folder)
    if not os.path.isdir(folder):
        raise Stop("no memory there", path=folder)
    folder = mysettings.real_folder(folder)
    rows = [r for r in _registry(folder).get("members", []) if isinstance(r, dict)]
    known = ((data or {}).get("repositories", {}).get(name) or {}).get("me")
    me = _who(rows, me, known, folder, name)
    clone = gitenv.Clone(folder)
    if clone.broken:
        raise Stop("git fails", reason=clone.broken)
    there = sorted({str(r.get("team")) for r in rows if r.get("user") == me})
    teams = {t: _id(clone, folder, t) for t in there if t and os.path.isdir(
        os.path.join(folder, orgkeys.ORG_TEAMS_DIR, t))}
    if there and not teams:
        raise mysettings.Unusable("team gone", team=there[0], repository=name, path=folder)
    entry = Entry(name, folder, me, teams, clone)
    entry.instead = _fits(data or {}, name, folder, teams, instead)
    return entry


def _who(rows, me, known, folder, name):
    """My name in the member list; nobody is ever added to it here."""
    names = sorted({str(r.get("user")) for r in rows if r.get("user")})
    if me:
        wanted = [me, handle(me)]
    else:
        wanted = ([known] if known else []) + login_names()
    for word in wanted:
        if word in names:
            return word
    if not wanted:
        raise Stop("no name for you")
    teams = sorted({str(r.get("team")) for r in rows if r.get("team")})
    more = ["and %d more" % (len(names) - _MANY)] if len(names) > _MANY else []
    raise Stop("not in the list", me=wanted[-1], path=folder, repository=name,
               names=names[:_MANY] + more, one=teams[0] if len(teams) == 1 else "TEAM")


def _id(clone, folder, team):
    """The id that the team has, or the one it gets: the same on every computer."""
    place = os.path.join(folder, orgkeys.ORG_TEAMS_DIR, team)
    id_ = teamid.read(place)
    if id_ is not None:
        return id_
    if not clone.known or clone.head() is None:
        return teamid.new()  # nobody else has this memory yet
    first = gitenv.line(clone.top, "rev-list", "--max-parents=0", "HEAD").split("\n")
    shallow = gitenv.line(clone.top, "rev-parse", "--is-shallow-repository") == "true"
    try:
        return teamid.calculate(first, team, shallow)
    except teamid.Shallow:
        raise Stop("shallow", path=folder) from None


def _forget(data, name):
    """The memory that was entered under this name cannot be opened as long as another one lies
    in its folder. Its row goes, and a default that was one of its teams."""
    gone = set(data["repositories"].pop(name).get("teams") or {})
    default = data.get("default", {})
    if default.get("team_id") in gone:
        del default["team_id"]


def _another(row, name, folder, ids, instead):
    """Is this another memory than the one that has the name? Only in the same folder, and if
    the person said so (`instead`): then the other one cannot be opened anyway."""
    theirs = set(row.get("teams") or {})
    if not (theirs and ids) or theirs & ids:
        return False
    if not mysettings.same_folder(folder, row.get("folder") or ""):
        raise Stop("another memory", repository=name, old=row.get("folder"))
    if not instead:
        raise Stop("another one there", repository=name, path=folder)
    return True


def _fits(data, name, folder, teams, instead=False):
    """The name is free, or this is the new folder of the memory that has it -> _another()."""
    another = False
    if not mysettings.may_name(name):
        raise Stop("bad name", word=name)
    ids = set(teams.values())
    for other, row in (data.get("repositories") or {}).items():
        row = row if isinstance(row, dict) else {}
        theirs = set(row.get("teams") or {})
        if other == name:
            another = _another(row, name, folder, ids, instead)
        elif mysettings.same_folder(folder, row.get("folder") or ""):
            raise Stop("entered already", path=folder, repository=other)
        elif theirs & ids:
            raise Stop("entered elsewhere", path=folder, repository=other,
                       old=row.get("folder"))
    return another


# --- the branch -----------------------------------------------------------------------
def branch(entry, ask, copy=None):
    """Is it clear on which branch, and in which place, this memory is kept? A person
    who can be asked says it now, for everybody else the line that says it is told. A
    typed address (`copy`) is the word on the place.
    """
    clone = entry.clone
    kept = savebranch.home(clone)
    if not kept:
        asks = savebranch.unknown(clone)
    else:
        asks = None if copy else branchword.another(clone, kept)
    if asks is None:
        savebranch.noted(clone)
        return True
    word = _answer(entry, asks) if ask else None
    if word is None:
        entry.tell_saved(asks.situation, asks.parts)
        return False
    code, notes = branchword.branch(entry.folder, word)
    for situation, parts in notes:
        entry.tell_saved(situation, parts)
    return code == 0


def _answer(entry, asks):
    """The branch that a person names now, or None."""
    parts = asks.parts
    if asks.situation in ("which branch", "which branch, noted one gone"):
        names = parts["branches"]
        rows = "\n".join("  %d  %s" % (i, say.shown(n)) for i, n in enumerate(names, 1))
        said = asking.number(saysetup.told("which branch?", path=entry.folder, list=rows),
                             len(names)) if names else None
        return names[said - 1] if said else None
    if asks.situation.startswith("two places") and "new" in parts:
        said = asking.number(saysetup.told("which place?", path=entry.folder, **{
            k: parts[k] for k in ("branch", "goal", "main", "old", "new")}), 2)
        return parts["branch"] if said == 2 else None
    return None


_EXPORTS = [
    "Entry",
    "login_names",
    "handle",
    "look",
    "branch",
]

__all__ = list(_EXPORTS)
