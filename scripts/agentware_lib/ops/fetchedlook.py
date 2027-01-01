"""agentware_lib.ops.fetchedlook — the look into the server's state before anything is merged (layer: ops).

Owns: Look, the questions to a fetched commit: which teams have moved or gone
(moved, called_here, follow), who has locked a team (locks), whether a person is still a member
(membership), which plans another run holds (held); join_registry(), which joins the
member list row by row; and name_now(), the name that the team of a folder here has today,
by the id that this folder once had in git.
Does NOT own: fetching, merging or sending; any file: it only reads. What a person is
told, and the shelf, are the caller's. It writes no `run.json` and no lock.
Layer deps: ops -> core (orgkeys, teamid) and ops (gitenv, gitobjects).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A team is found by its id, never by its name: a colleague may have renamed it, or
given the old name to another team. A broken file of one team stops nobody else; a
member list that cannot be read stops this repository only.
"""

import collections
import functools
import json
import os
import re

import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.teamid as teamid
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects

MEMORY_LOCK = ".memory-lock.json"
RUN = "run.json"
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")

#: One team of a commit: its folder's name, its id, its MemoryLock or None.
Team = collections.namedtuple("Team", "name id lock")
#: Who has locked a team. `start`: the session that holds it, "" for a terminal.
MemoryLock = collections.namedtuple("MemoryLock", "who computer why since start")
#: Who asks. `start`: the number of his session, "" in a plain terminal.
Me = collections.namedtuple("Me", "who computer start", defaults=("",))
#: Another run has this plan. how: one of the words below.
Held = collections.namedtuple("Held", "how run who computer")

REPLACED = "replaced"        # it took over from the run that is noted here
TWO_STARTS = "two starts"    # both began at the same moment, and it was first
STARTED = "started there"    # it began there, and no run is noted here
CHANGED = "changed"          # somebody has changed the file without taking over

MEMBER, NO_ROW, GONE = "member", "no row", "gone"


# --- files that a colleague wrote ---------------------------------------------
def record(text):
    """A small JSON file as {name: value}; {} for a missing or a broken one."""
    try:
        data = json.loads(text or b"{}")
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _word(data, name):
    value = data.get(name)
    return value if isinstance(value, str) else ""


def memory_lock(text):
    """The lock in this file, None without a file. One that cannot be read is a lock:
    who has set it wanted nobody to write.
    """
    if text is None:
        return None
    data = record(text)
    return MemoryLock(*(_word(data, name) or "?" for name in MemoryLock._fields[:-1]),
                      _word(data, "start"))


def is_mine(lock, me):
    """Is it the holder who asks? The session that set it, or in a plain terminal the
    same person on the same computer.
    """
    if me is None:
        return False
    if lock.start or me.start:
        return lock.start == me.start
    return (lock.who, lock.computer) == (me.who, me.computer)


def teams(clone, rev):
    """The teams of a commit that have an id: [Team]. One git for all of them, and none
    if it was asked before: a commit never changes. The name of a branch does.
    """
    if clone.flat or not rev:
        return []
    ask = _teams_of if _COMMIT.fullmatch(rev) else _teams_of.__wrapped__
    return list(ask(clone.top, clone.pre + orgkeys.ORG_TEAMS_DIR + "/", rev))


@functools.lru_cache(maxsize=64)
def _teams_of(repository, top, rev):
    folders = sorted(gitenv.names(repository, "ls-tree", "-d", "-z", "--full-tree",
                                  "--name-only", rev, top))
    wanted = [f + "/" + name for f in folders for name in (teamid.FILE, MEMORY_LOCK)]
    got = gitobjects.texts(repository, rev, wanted)
    out = []
    for folder in folders:
        number = teamid.first_line(got[folder + "/" + teamid.FILE])
        if number:
            out.append(Team(folder[len(top):], number,
                            memory_lock(got[folder + "/" + MEMORY_LOCK])))
    return out


def moved(mine, theirs, base=None):
    """{name of my team: its name there, or None if it is gone}, for each team whose
    folder there is not the same team any more.

    `base`: the teams of the state that both sides had. A team that is not in it was
    made here and never sent: it is new, not gone. None: that question is not asked.
    A copy of a team's folder has the id of the team until somebody gives it another
    one. Until then its name says which of the two it is.
    """
    here, there, had = _ids(mine), _ids(theirs), _ids(base or ())
    own, out = called_here(mine, theirs, base), {}
    for name, id_ in here.items():
        now = there.get(name)
        if now == id_ or _my_name(own, had, there, name, id_) or _was_a_copy(
                had, name, id_, now):
            continue
        copy = list(here.values()).count(id_) > 1
        its_name = _name_of(id_, there, here if copy else ())
        new = name not in had if copy else id_ not in had.values() and not its_name
        if not (new and now is None and base is not None):
            out[name] = its_name
    return out


def _my_name(own, had, there, name, id_):
    """I have given this name: to a team of old, or to a new one, as it has become free."""
    return name in own.values() or (
        name in own and id_ not in {*had.values(), *there.values()})


def called_here(mine, theirs, base):
    """{the name of a team there: my name for it}, for each team that has got a new name
    here, and the others still have the old one. That name goes to them. If somebody else
    has given it another name too, his stands: see moved().
    """
    here, there, had = _ids(mine), _ids(theirs), _ids(base or ())
    out = {}
    for name, id_ in here.items():
        old = _name_of(id_, had, ())
        if (old and there.get(old) == id_ and here.get(old) != id_
                and name not in there and name not in had
                and all(list(ids.values()).count(id_) == 1 for ids in (here, there, had))):
            out[old] = name
    return out


def _ids(found):
    return {t.name: t.id for t in found}


def _name_of(id_, there, known):
    """The name that this id has there, but none of the `known` ones; else None."""
    return next((n for n in there if there[n] == id_ and n not in known), None)


def _was_a_copy(had, name, mine, now):
    """Two folders had one id, and this one got another id since, here or there."""
    old, before = had.get(name), list(had.values())
    if now is None or before.count(old) < 2 or old not in (mine, now):
        return False
    return (now if mine == old else mine) not in before


# --- a folder from which its team has gone -------------------------------------
def last_id(clone, path):
    """The id that git had at this path when it was last there, or None: never one."""
    commit = gitenv.asked(clone.top, "--literal-pathspecs", "log", "-1", "--format=%H",
                          "--no-renames", "--diff-filter=AM", "HEAD", "--", path)
    if not commit:
        return None
    return teamid.first_line(gitobjects.texts(clone.top, commit, [path])[path])


def _stands(clone, folder, commit):
    """Has the commit any file in this folder? Then it is a team of its own, with an id or
    without: an older memfor makes one without. The id that stood there once is another's.
    """
    return bool(gitenv.names(clone.top, "ls-tree", "-z", "--full-tree", "--name-only", commit,
                             folder))


def name_now(clone, team):
    """The name that this team has now; None: it is gone. `team` itself if nothing says
    otherwise: its folder has an id here, or files in the last commit, or never had an id.
    """
    if not team or clone.flat or not clone.known:
        return team
    path, head = clone.folder(team) + teamid.FILE, clone.head()
    if os.path.lexists(clone.on_disk(path)) or not head:
        return team
    found = teams(clone, head)
    if not found or _stands(clone, clone.folder(team), head):
        return team
    number = last_id(clone, path)
    if not number:
        return team
    return next((t.name for t in found if t.id == number), None)


# --- the look -----------------------------------------------------------------
class Look:
    """What the fetched state says about the teams and plans of this clone.

    `base` is the commit that both sides had, None without one; `ours` and `up` are
    my commit and the server's; `runs` the numbers of the runs of this computer.
    `called`: see called_here(); given, `base` and `up` have these names already.
    """

    def __init__(self, clone, base, ours, up, runs=(), called=None):
        self.clone, self.base, self.ours, self.up = clone, base, ours, up
        self.runs = frozenset(runs)
        self.mine, self.theirs = teams(clone, ours), teams(clone, up)
        had = teams(clone, base)
        self.moved = moved(self.mine, self.theirs, had)
        self.called = called or called_here(self.mine, self.theirs, had)
        self.unreadable = []  # run.json files that cannot be read, after held()

    def follow(self, path):
        """The path under which this file of mine lives there; None: its team is gone."""
        team = self.clone.team_of(path)
        if team not in self.moved:
            return path
        name = self.moved[team]
        return name and self.clone.folder(name) + self.clone.inner(path)

    def locks(self, me=None):
        """{team there: MemoryLock}, those that somebody else holds. A team that has got
        a new name here stands under that one.
        """
        return {self.called.get(t.name, t.name): t.lock for t in self.theirs
                if t.lock and not is_mine(t.lock, me)}

    # --- the member list
    def _had_row(self, user, team, number):
        """In the state that both had. If that list was broken then, nobody knows, and
        nobody is sent away for it.
        """
        try:
            rows = self._registry(self.base, "in git")
        except gitenv.GitError:
            return False
        return any(_is_row_of(row, user, team, number) for row in rows)

    def _registry(self, rev, where):
        path = self.clone.pre + orgkeys.ORG_REGISTRY_REL
        text = gitobjects.texts(self.clone.top, rev, [path])[path]
        return _rows(text, where)["members"]

    def membership(self, user, team):
        """MEMBER; NO_ROW if he never had one, then writing and sending go on as ever;
        or GONE: both sides had his row, and the server has taken it out.

        A row that is not sent yet counts, so a new member can send it. GitError if
        the member list there cannot be read.
        """
        number = next((t.id for t in self.mine if t.name == team), None)

        def has(rev, where, name):
            return any(_is_row_of(row, user, name, number)
                       for row in self._registry(rev, where))

        if has(self.up, "on the server", self.moved.get(team) or team):
            return MEMBER
        if self._had_row(user, team, number):
            return GONE
        return MEMBER if has(self.ours, "here", team) else NO_ROW

    # --- the runs
    def plan_of(self, path):
        """The folder of the plan in which this file lies, or None."""
        inside = self.clone.inner(path)
        if inside is None or not (self.clone.flat or self.clone.team_of(path)):
            return None
        parts = inside.split("/")
        if parts[0] != "work" or len(parts) < 3:
            return None
        return path[:len(path) - len(inside)] + "/".join(parts[:2])

    def held(self, files):
        """{folder of a plan: Held} for the plans of these files that another run has.

        The same whoever sends, for the save of a neighbour too. What cannot be read
        names no run and stops nobody; its path stands in `unreadable`.
        """
        plans = sorted({self.plan_of(f) for f in files} - {None})
        # A team that is gone there has no plan there either.
        paths = {plan + "/" + RUN: self.follow(plan + "/" + RUN) for plan in plans}
        here, old = (gitobjects.texts(self.clone.top, rev, paths)
                     for rev in (self.ours, self.base))
        got = gitobjects.texts(self.clone.top, self.up, set(paths.values()) - {None})
        there = {path: got.get(name) for path, name in paths.items()}
        self.unreadable = [p for p in paths
                           if any(t is not None and not record(t)
                                  for t in (here[p], there[p]))]
        out = {}
        for plan, path in zip(plans, paths):
            now = record(there[path])
            how = self._how(path, record(here[path]), record(old[path]), now)
            if how:
                out[plan] = Held(how, _word(now, "run"), _word(now, "who"),
                                 _word(now, "computer"))
        return out

    def _how(self, path, here, old, there):
        """How another run has got this plan, None if it has not."""
        mine, other = _word(here, "run"), _word(there, "run")
        if not other or mine == other or mine and _word(here, "after") == other:
            return None
        if not mine:
            began = other != _word(old, "run") and other not in self.runs
            return STARTED if began else None
        if _word(there, "after") == mine or self._took_over(path, other, mine):
            return REPLACED
        return CHANGED if any(_word(r, "run") == mine
                              for r in self._versions(path, self.base)) else TWO_STARTS

    def _versions(self, path, rev):
        """This file in every commit up to `rev` that changed it, as records; also
        under the name that its team has there now.
        """
        names = {path, self.follow(path) or path}
        return [record(text) for _, text in
                gitobjects.versions(self.clone.top, rev, names)]

    def _took_over(self, path, run, mine):
        """Did a run take over from mine, and this one from that one, and so on?"""
        after = {_word(r, "run"): _word(r, "after") for r in
                 self._versions(path, self.up)}
        seen = set()
        while run and run not in seen:
            seen.add(run)
            run = after.get(run)
            if run == mine:
                return True
        return False


# --- the member list, row by row ----------------------------------------------
def _rows(text, where):
    """The member list as a dict with the lists `teams` and `members`."""
    try:
        data = json.loads(text if text is not None else b"{}")
        lists = [data.setdefault(name, []) for name in ("teams", "members")]
    except (ValueError, RecursionError, AttributeError):
        lists = [None]
    if not all(isinstance(rows, list) for rows in lists):
        raise gitenv.GitError("the member list %s cannot be read: %s"
                              % (where, orgkeys.ORG_REGISTRY_REL))
    return data


def _is_row_of(row, user, team, number):
    """Is it the row of this person in this team? The id decides, the name is only a
    label; a row from before there were ids counts by its name.
    """
    if not isinstance(row, dict) or row.get("user") != user:
        return False
    known = row.get("team_id")
    return known == number if known and number else row.get("team") == team


def _key(row):
    if isinstance(row, dict):
        if row.get("user") and row.get("team"):
            return "member", str(row["user"]), str(row["team"])
        if row.get("name"):
            return "team", str(row["name"])
    return "other", json.dumps(row, sort_keys=True)


def _by_key(rows):
    out = {}
    for row in rows:
        out.setdefault(_key(row), row)
    return out


def _untouched(row, old):
    """Has nobody changed it? An id that memfor has added by itself is no change."""
    if row == old or not isinstance(row, dict) or "team_id" in old:
        return row == old
    return {k: v for k, v in row.items() if k != "team_id"} == old


def _join_fields(old, mine, theirs):
    """One row that both have -> (row, clean). Where both changed one field, theirs."""
    if not all(isinstance(row, dict) for row in (old, mine, theirs)):
        return theirs, True
    out, clean = {}, True
    for name in [*theirs, *(n for n in mine if n not in theirs)]:
        was, here, there = (row.get(name) for row in (old, mine, theirs))
        value = here if there == was else there
        # On which day each of two people has made it does not matter.
        clean = clean and (here in (was, value) or name == "created")
        if value is not None:
            out[name] = value
    return out, clean


def _join_rows(base, mine, theirs):
    """-> (rows, clean): theirs in their order, then the new ones of mine."""
    old, here, there = _by_key(base), _by_key(mine), _by_key(theirs)
    out, clean = [], True
    for key, row in there.items():
        if key in here:
            row, fits = _join_fields(old.get(key, {}), here[key], row)
            clean = clean and fits
        elif key in old and _untouched(row, old[key]):
            continue  # I have taken it out, and nobody has changed it
        out.append(row)
    for key, row in here.items():
        if key not in there and not (key in old and _untouched(row, old[key])):
            out.append(row)
    return out, clean


def _renamed(rows, names):
    """My rows with the names that the teams have there -> (rows, those that go)."""
    out, gone = [], []
    for row in rows:
        field = {"member": "team", "team": "name"}.get(_key(row)[0])
        name = field and row[field]
        if name not in names:
            out.append(row)
        elif names[name] is None:
            gone.append(row)
        else:
            row = dict(row, **{field: names[name]})
            if row.get("path") == "%s/%s" % (orgkeys.ORG_TEAMS_DIR, name):
                row["path"] = "%s/%s" % (orgkeys.ORG_TEAMS_DIR, names[name])
            out.append(row)
    return out, gone


def join_registry(base, mine, theirs, moved_teams=None):
    """Three texts of `teams/registry.json` -> (the joined one, clean).

    Row by row, because git would join it line by line and leave broken JSON. Where
    both have changed one field of a row theirs stands, and `clean` is False: then
    the caller keeps my text. The same if a row of mine belongs to a team that is
    gone there. `moved_teams`: see moved(). GitError if one cannot be read.
    """
    old, here, there = (_rows(text, where) for text, where in (
        (base, "in git"), (mine, "here"), (theirs, "on the server")))
    listed = {_key(row)[-1] for row in there["teams"]}
    names = {name: new for name, new in (moved_teams or {}).items()
             if new is None or new in listed}
    out, clean = _join_fields(*({k: v for k, v in data.items()
                                 if k not in ("teams", "members")}
                                for data in (old, here, there)))
    for part in ("teams", "members"):
        before, went = _renamed(old[part], names)
        now, gone = _renamed(here[part], names)
        out[part], fits = _join_rows(before, now, there[part])
        clean = clean and fits and all(row in went for row in gone)
    if out == there:
        return theirs if theirs is not None else mine, clean
    if out == here:
        return mine, clean
    return (json.dumps(out, indent=2, sort_keys=True) + "\n").encode("utf-8"), clean


_EXPORTS = [
    "MEMORY_LOCK",
    "Team",
    "MemoryLock",
    "Me",
    "Held",
    "REPLACED",
    "TWO_STARTS",
    "STARTED",
    "CHANGED",
    "MEMBER",
    "NO_ROW",
    "GONE",
    "record",
    "memory_lock",
    "is_mine",
    "teams",
    "called_here",
    "moved",
    "last_id",
    "name_now",
    "Look",
    "join_registry",
]

__all__ = list(_EXPORTS)
