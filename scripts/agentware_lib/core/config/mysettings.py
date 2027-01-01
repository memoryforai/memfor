"""agentware_lib.core.config.mysettings — which repositories and teams are mine (layer: core).

Owns: `~/.memfor/settings.json`: load(), the one reader, written(), is_there(), and change(), the
ONLY writer; the edits that go through it (enter_repository, enter_team, enter_harness,
choose_default); what the file says about teams (teams, short_name, split_name,
ids_called, others, team_at, moved_to) and repositories (roots, the_repository,
repository_at, repository_in);
Repository, one of my repositories as it lies on the disk; and is_shared().
Does NOT own: which team a command means; the sentence for a refusal (agentware_lib.core.saystart); when the file is made
(`memfor setup`); config.env (…config.configwrite); git, so the caller says whether
a repository has a server.
Layer deps: core -> core only (filelock, linkedpath, orgkeys, paths, say, teamid, wholefile).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Every writer holds `settings.lock`, reads the file anew, changes it and moves the
new one into place. So of many writers at once each one lands, and a key that this
version does not know, on any level, stays as it was.

A repository is opened only when its team is wanted. One that has moved, or whose
member list is broken, therefore stops only the commands that mean it.
"""

import collections
import contextlib
import copy
import json
import os
import re
import threading

import agentware_lib.core.filelock as filelock
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile

try:
    import fcntl as _locks
except ImportError:  # Windows
    _locks = filelock.windows_flock()

#: The newest form of the file that this version knows.
FORMAT = 1
#: As long as the lock of a memory: a writer that waits longer gives up.
LOCK_WAIT_SECONDS = 10
#: `lock` is set in the thread that holds `settings.lock`.
_HELD = threading.local()

#: One of my teams. `name` is the label in the settings; the folder can have another
#: one, if somebody has renamed it by hand on the server.
Team = collections.namedtuple("Team", "id name repository")


class Unusable(Exception):
    """Something that a command needs cannot be used. Nothing was changed.

    `situation` names the sentence (core.saystart.refused), `parts` fill it. Not an
    OSError on purpose: many places forgive one and go on, here with a wrong memory.
    """

    def __init__(self, situation, **parts):
        super().__init__("%s: %s" % (situation, parts))
        self.situation = situation
        self.parts = parts


def situation(exc, data):
    """What core.saystart calls an Unusable: one that stops one of several repositories
    says that the others go on."""
    if len((data or {}).get("repositories", {})) > 1:
        return {"file unreadable": "file unreadable, several"}.get(
            exc.situation, exc.situation)
    return {"repository gone": "memory gone"}.get(exc.situation, exc.situation)


# --- the file ------------------------------------------------------------------
home = paths.memfor_home


def path():
    return os.path.join(home(), "settings.json")


def _read(name):
    """The object in a JSON file, None without a file, ValueError or OSError."""
    try:
        # Waits out a writer that is just replacing it (Windows).
        with filelock.retry_busy(open, name, "rb") as f:
            data = json.loads(f.read().decode("utf-8-sig"))
    except FileNotFoundError:
        return None
    except RecursionError:
        raise ValueError("it is nested too deeply") from None
    if not isinstance(data, dict):
        raise ValueError("it holds no list of settings")
    return data


def _checked(data):
    """`data`, if this version can work with it."""
    number = data.get("format")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ValueError('the line "format" is missing or no number')
    if number > FORMAT:
        raise Unusable("newer settings", path=path())
    for key in ("repositories", "default", "harnesses"):
        if not isinstance(data.get(key, {}), dict):
            raise ValueError('"%s" is no list of settings' % key)
    for key in ("flat", "switches"):
        if not isinstance(data.get(key, ""), (str, type(None))):
            raise ValueError('"%s" is no folder' % key)
    return data


def load():
    """What the settings say, or None if this computer has none.

    None too as long as no memory is entered: `memfor setup` can have stopped before that,
    or only a harness was set up. What worked until then goes on as it did (written() for
    who wants the rest).
    """
    data = written()
    return data if data and (data.get("repositories") or data.get("flat")) else None


def written():
    """All that the file holds, None without one: for `memfor setup`.

    A file that is there and cannot be used is Unusable, never "none": else a
    broken file would send the notes back to the place of before. While a writer moves
    the new file into place, Windows can say for a moment that there is none. So who finds
    none, but the lock of a writer, looks again when no writer is at work.
    """
    try:
        data = _read(path())
        if data is None and not hasattr(_HELD, "lock") and os.path.lexists(_lock_path()):
            data = _read_alone()
        return None if data is None else _checked(data)
    except (OSError, ValueError) as exc:
        raise Unusable("settings unreadable", path=path(),
                       reason=getattr(exc, "strerror", None) or str(exc)) from exc


def _read_alone():
    try:
        with _locked():
            return _read(path())
    except filelock.NoLock as exc:
        if exc.situation == "no locks":     # then nobody can have written any, either
            return None
        raise Unusable("settings unreadable", path=path(), reason=str(exc)) from exc


def is_there():
    """Are there settings on this computer, as load() means it, readable or not?"""
    try:
        return load() is not None or os.path.islink(path()) and not os.path.exists(path())
    except Unusable:
        return True


def _lock_path():
    return os.path.join(home(), "settings.lock")


@contextlib.contextmanager
def _locked():
    """Hold `settings.lock`, or NoLock: two writers at once would lose one entry."""
    if _locks is None:
        raise filelock.NoLock("no locks", home(), reason="this Python has none")
    try:
        f = filelock.retry_busy(open, _lock_path(), "a+")
    except OSError as exc:
        raise filelock.NoLock("not writable", home(),
                              reason=exc.strerror or str(exc)) from exc
    with f:  # closing gives the lock back
        try:
            ours = filelock.flock_within(_locks, f.fileno(), LOCK_WAIT_SECONDS)
        except OSError as exc:
            raise filelock.NoLock("no locks", home(),
                                  reason=exc.strerror or str(exc)) from exc
        if not ours:
            raise filelock.NoLock("held", home(), seconds=LOCK_WAIT_SECONDS)
        _HELD.lock = f
        try:
            yield
        finally:
            del _HELD.lock
            _locks.flock(f.fileno(), _locks.LOCK_UN)


def _text(data):
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:  # Linux: a folder name that is no UTF-8
        return json.dumps(data, indent=2) + "\n"


def change(edit, create=False):
    """Let `edit(data)` change the settings, under the lock and in one move.

    Returns what stands there now. Without a file nothing happens and None comes
    back, unless `create`: only `memfor setup` may begin one, because from then on
    the new rules hold on this computer. If `edit` raises, nothing was written.
    """
    if create:
        os.makedirs(home(), mode=0o700, exist_ok=True)
    elif written() is None:
        return None
    with _locked():
        before = written()
        if before is None and not create:
            return None
        data = copy.deepcopy(before) if before else {"format": FORMAT, "repositories": {}}
        edit(data)
        _checked(data)
        if data != before:
            wholefile.write_whole(path(), _text(data), mode=0o600)
        return data


# --- edits, for change() ---------------------------------------------------------
def proposed_name(folder, address=None):
    """What a repository is called: the last part of its address, or of its folder."""
    text = re.sub(r"[/\\]+$", "", address or folder)
    return re.sub(r"\.git$", "", re.split(r"[/\\:]", text)[-1])


def real_folder(folder):
    """The folder as the system spells it, for the settings (D 7.1, rule 5).

    A Mac takes `/users/Ana` for `/Users/ana`; only the system knows which of the two
    is written there. The process goes into the folder for a moment, so this is for a
    command, not for a server with several threads.
    """
    back = linkedpath.here()
    if back is None:    # removed: its name leads nowhere, but the folder can be held open
        back = os.open(".", os.O_RDONLY)
    try:
        os.chdir(os.path.expanduser(folder))
        return os.path.realpath(os.getcwd())  # Windows says it only when asked twice
    finally:
        os.chdir(back)
        if isinstance(back, int):
            os.close(back)


def may_name(name):
    """Can a repository have this name? It stands before the slash in `work/ui`. NAME
    itself comes from a printed line that was typed as it stands."""
    return name.isprintable() and re.match(
        r"(?!NAME\Z)[^-./\\\s][^/\\]*\Z", name) is not None


def enter_repository(data, name, folder, me, address=None):
    """A repository of mine, or the new folder of a known one. Its teams stay."""
    if not may_name(name):
        raise ValueError("a repository cannot be called %r" % name)
    row = data.setdefault("repositories", {}).setdefault(name, {})
    row.update(folder=folder, me=me)
    if address:
        row["address"] = say.without_login(address)
    row.setdefault("teams", {})


def enter_team(data, repository, id_, name):
    """One of my teams, in a repository that is entered already.

    A team with this name and another id was renamed or removed by hand: the folder
    of this name carries the new id now. The old one keeps its id and gets the name
    that its folder has, or goes if there is no folder.
    """
    row = data.get("repositories", {}).get(repository)
    if row is None:
        raise Unusable("no repository", word=repository)
    mine = row.setdefault("teams", {})
    for other in [i for i, n in mine.items() if n == name and i != id_]:
        found = [n for n in Repository(data, repository).folders().get(other, ())
                 if n != name]
        if found:
            mine[other] = found[0]
        else:
            del mine[other]
    mine[id_] = name


def enter_harness(data, name, program, checked=None):
    """A harness that `memfor setup` has found. `checked`: the version with which its trial
    has worked. Without it the mark of an earlier trial goes, too."""
    rows = data.setdefault("harnesses", {})
    row = rows[name] = dict(rows[name]) if isinstance(rows.get(name), dict) else {}
    row.pop("checked", None)
    row.update({"program": program}, **{"checked": checked} if checked else {})


def unchecked(data):
    """The entered harnesses whose trial has not worked yet."""
    return sorted(name for name, row in data.get("harnesses", {}).items()
                  if not (isinstance(row, dict) and row.get("checked")))


def choose_default(data, team_id=None, harness=None):
    """The default of new starts; what is not named stays."""
    if team_id is not None and team_id not in [t.id for t in teams(data)]:
        raise ValueError("no team of mine has the id %s" % team_id)
    if harness is not None and harness not in data.get("harnesses", {}):
        raise Unusable("harness not set up", harness=harness)
    row = data.setdefault("default", {})
    row.update((k, v) for k, v in (("team_id", team_id), ("harness", harness)) if v)


# --- what the settings say -------------------------------------------------------
def _rows(data):
    """name -> row. A row that somebody broke by hand is empty: it stops only itself."""
    return {name: row if isinstance(row, dict) else {}
            for name, row in data.get("repositories", {}).items()}


def _mine(row):
    ids = row.get("teams")
    return ids if isinstance(ids, dict) else {}


def teams(data):
    """All my teams, also those of a repository that is not reachable now."""
    return sorted((Team(i, str(n), name) for name, row in _rows(data).items()
                   for i, n in _mine(row).items()), key=lambda t: (t.name, t.repository))


def short_name(data, team):
    """The shortest name that says it: the bare one while no other team of mine has it."""
    twins = [t for t in teams(data) if t.name == team.name]
    return team.name if len(twins) < 2 else "%s/%s" % (team.repository, team.name)


def split_name(word):
    """`work/ui` -> (work, ui); a word of another form is a name that nobody has."""
    part, slash, name = word.partition("/")
    return (part, name) if slash and part and name and "/" not in name else (None, word)


def ids_called(data, word):
    """The ids of my teams that `ui` or `work/ui` can mean; two if two have the name."""
    part, name = split_name(word)
    return {t.id for t in teams(data) if t.name == name and part in (None, t.repository)}


def broken_rows(data):
    """The names of repositories whose row somebody broke by hand: what they hold is
    not known."""
    return [name for name, row in data.get("repositories", {}).items()
            if not isinstance(row, dict) or not isinstance(row.get("teams", {}), dict)]


def roots(data):
    """The folders of all my repositories, there or not."""
    return [row["folder"] for row in _rows(data).values()
            if isinstance(row.get("folder"), str) and row["folder"]]


def the_repository(data, name=None):
    """The repository that `team create` and `team register` write into: the typed
    one, or the only one. Unusable if it is not known or if there are several."""
    known = sorted(data.get("repositories", {}))
    if name is None and len(known) == 1:
        return known[0]
    if name in known:
        return name
    raise Unusable("which repository" if name is None else "no repository",
                   word=name, repositories=known)


def same_folder(one, other):
    """True if two paths are one folder: asked of the system, not of the spelling."""
    try:
        return os.path.samefile(one, other)
    except (OSError, ValueError):  # one of them is not there, or is no path
        return False


def repository_at(data, folder):
    """The name of my repository in this folder, or None."""
    for name, row in _rows(data).items():
        if isinstance(row.get("folder"), str) and same_folder(row["folder"], folder):
            return name
    return None


def team_at(data, folder):
    """My team in this folder, or None: by its place and by its id, not by its name."""
    for name, row in _rows(data).items():
        root = row.get("folder")
        real = os.path.realpath(folder)
        if root and same_folder(os.path.dirname(real), os.path.join(root, orgkeys.ORG_TEAMS_DIR)):
            try:
                id_ = teamid.read(real)
            except OSError as exc:
                raise Unusable("file unreadable", path=os.path.join(folder, teamid.FILE),
                               reason=exc.strerror or str(exc)) from exc
            if id_ in _mine(row):
                return Team(id_, str(_mine(row)[id_]), name)
    return None


def moved_to(data, folder):
    """The repository into which the old memory in `folder` was moved, or None."""
    for name, row in _rows(data).items():
        old = row.get("moved_from")
        if any(same_folder(folder, f) for f in (old if isinstance(old, list) else ())):
            return name
    return None


def others(data, id_):
    """The folders of all other memories on this computer, seen from team `id_`:
    my other teams, every other team in its repository, and the flat memory.

    Not the old folder of a memory that was moved. A repository that cannot be opened
    (its drive can come back later) is named as a whole if another team of mine lies
    in it.
    """
    found = []
    for name in _rows(data):
        repository = Repository(data, name)
        ids = [t.id for t in teams(data) if t.repository == name]
        try:
            repository.registry()
            folders = repository.folders()
        except Unusable:
            found += [repository.folder] if repository.folder and set(ids) - {id_} else []
            continue
        here = id_ in ids
        found += [repository.team_folder(n) for i, names in folders.items()
                  for n in names if i != id_ and (here or i in ids)]
    return sorted(set(found)) + ([data["flat"]] if data.get("flat") else [])


# --- one repository on the disk ----------------------------------------------------
class Repository:
    """One of my repositories. Nothing is read before it is asked for."""

    def __init__(self, data, name):
        row = _rows(data)[name]
        self.name = name
        self.folder = row.get("folder") if isinstance(row.get("folder"), str) else ""
        self.me = row.get("me")
        self._labels = _mine(row)

    def _place(self, *names):
        return os.path.join(self.folder, *names)

    def team_folder(self, name):
        return self._place(orgkeys.ORG_TEAMS_DIR, name)

    def registry(self):
        """The member list, or Unusable: the folder is gone, or the list is broken."""
        if not self.folder or not os.path.isdir(self.folder):
            raise Unusable("repository gone", repository=self.name, path=self.folder)
        name = self._place(*orgkeys.ORG_REGISTRY_REL.split("/"))
        try:
            data = _read(name)
            if data is None:
                raise ValueError("there is no such file")
            if not all(isinstance(data.get(k, []), list) for k in ("teams", "members")):
                raise ValueError("it is no list of members")
            return data
        except (OSError, ValueError) as exc:
            raise Unusable("file unreadable", path=name, repository=self.name,
                           reason=getattr(exc, "strerror", None) or str(exc)) from exc

    def folders(self):
        """id -> names of the folders that carry it; None -> those without one."""
        found = collections.defaultdict(list)
        root = self._place(orgkeys.ORG_TEAMS_DIR)
        try:
            for name in sorted(os.listdir(root)) if self.folder else ():
                if os.path.isdir(os.path.join(root, name)):
                    found[teamid.read(os.path.join(root, name))].append(name)
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError as exc:
            raise Unusable("file unreadable", path=exc.filename or root,
                           repository=self.name, reason=exc.strerror or str(exc)) from exc
        return dict(found)

    def memory(self, id_):
        """The folder of the team with this id, whatever it is called by now."""
        self.registry()
        folders = self.folders()
        names = folders.get(id_, [])
        label = self._labels.get(id_)
        if len(names) == 1:
            return self.team_folder(names[0])
        if not names:
            raise Unusable("team gone" if folders.keys() & self._labels.keys() else
                           "none of its teams", team=label, repository=self.name,
                           path=self.folder)
        copies = [n for n in names if n != label]
        raise Unusable("one id twice", folders=[self.team_folder(n) for n in names],
                       copy=copies[-1])


def repository_in(folder):
    """The repository in this folder, whether or not the settings know it."""
    return Repository({"repositories": {"": {"folder": folder}}}, "")


def is_shared(folder, has_server):
    """True if somebody else can read or write this memory: the repository has a
    server, or more than one member. `folder` is the repository or the flat memory.

    `has_server`: the caller asks git (agentware_lib.ops.gitenv), core cannot. A
    member list that cannot be read counts as shared, the careful answer.
    """
    if has_server:
        return True
    try:
        rows = (_read(os.path.join(folder, *orgkeys.ORG_REGISTRY_REL.split("/")))
                or {}).get("members") or []
        return len({r.get("user") for r in rows}) > 1
    except (OSError, ValueError, AttributeError, TypeError):
        return True


_EXPORTS = [
    "FORMAT",
    "Team",
    "Unusable",
    "situation",
    "home",
    "path",
    "load",
    "written",
    "is_there",
    "change",
    "proposed_name",
    "real_folder",
    "may_name",
    "enter_repository",
    "enter_team",
    "enter_harness",
    "unchecked",
    "choose_default",
    "teams",
    "short_name",
    "split_name",
    "ids_called",
    "broken_rows",
    "roots",
    "the_repository",
    "repository_at",
    "same_folder",
    "team_at",
    "moved_to",
    "others",
    "Repository",
    "repository_in",
    "is_shared",
]

__all__ = list(_EXPORTS)
