"""agentware_lib.core.config.whichteam — which team, harness and memory a command means (layer: core).

Owns: decide(), the one order for start, run, read and save: the living session, what
was typed, the variables, the default or the only team, else a refusal; and
every(), the same for a nightly job, which visits each team.
Does NOT own: the settings and the look into a repository (agentware_lib.core.config.
mysettings); where the names of before lead (agentware_lib.core.config.oldplace); the
start record and whether its session is alive: the caller hands both over; the
sentences (agentware_lib.core.saystart); whether the chosen folder may be used, which
is asked again at each access.
Layer deps: core -> core only (config.mysettings, config.oldplace, saystart).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The first line that says something decides. If that cannot be used, the command
stops: it never falls to the next line, because the note would then go to a memory
that nobody named. Nothing here writes a file or makes a folder.
"""

import collections
import difflib
import os
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.saystart as saystart

START, RUN, READ, SAVE = (saystart.START, saystart.RUN, saystart.READ, saystart.SAVE)

#: What the person typed; an empty word counts as not typed.
Typed = collections.namedtuple("Typed", "team repo harness")
Typed.__new__.__defaults__ = (None, None, None)

#: The answer. `way` says which rules hold: "session" (the record of this session),
#: "team" (a team of the settings), or as today, without a record: "today", "old
#: start" (a chat from before) and "flat" (a memory of the old kind). In these three
#: only `memory` is known, None if today's lookup finds nothing. `why` is the WHY of
#: a record, `by` the variable that said it.
Choice = collections.namedtuple(
    "Choice", "way why by team_id team repository root memory me harness program")
Choice.__new__.__defaults__ = (None,) * 10

_Found = collections.namedtuple("_Found", "team why by")

#: A chat sets these in its tool shells.
_MARKS = {"CLAUDECODE": "claude", "CLAUDE_CODE_SESSION_ID": "claude",
          "CODEX_THREAD_ID": "codex"}


class Refused(Exception):
    """The command stops with exit code 125; the text is ready to be printed."""

    code = 125

    def __init__(self, situation, text):
        super().__init__(text)
        self.situation = situation


def _env(name):
    return (os.environ.get(name) or "").strip()


# --- one question ------------------------------------------------------------------
class _Question:
    """One command, what was typed, and what this computer knows; read when needed."""

    def __init__(self, command, typed, record, line, makes):
        self.command = command
        self.typed = Typed(*[(word or "").strip() or None for word in typed])
        self.record = record
        self.line = tuple(line)
        self.makes = makes
        self.harness = None  # that of a chat from before, which has no record
        self._data = ()

    @property
    def data(self):
        """The settings, None if there are none; a broken file ends the command."""
        if self._data == ():
            self._data = mysettings.load()
        return self._data

    @property
    def teams(self):
        return mysettings.teams(self.data) if self.data else []

    def refuse(self, situation, **parts):
        if situation == "nothing set up" and not (sys.stdin and sys.stdin.isatty()):
            situation = "nothing set up, no terminal"
        raise Refused(situation, saystart.refused(situation, self.command, self.line,
                                                  **parts))

    def unusable(self, exc):
        """The refusal for something that mysettings could not use."""
        situation, parts = exc.situation, dict(exc.parts)
        several = len((self.data or {}).get("repositories", {})) > 1 \
            if situation in ("repository gone", "file unreadable") else False
        if situation == "repository gone" and not several:
            situation = "memory gone"
        if situation == "file unreadable" and several:
            situation = "file unreadable, several"
        self.refuse(situation, **parts)

    # --- names
    def name(self, team):
        """The shortest name that says it: the bare one while no other team has it."""
        twins = [t for t in self.teams if t.name == team.name]
        return team.name if len(twins) < 2 else "%s/%s" % (team.repository, team.name)

    def each(self, teams):
        """For every team the option that means it."""
        return [{"--team": self.name(t), "--repo": None} for t in teams]

    def harness_is_there(self, name):
        row = self.data.get("harnesses", {}).get(name)
        return isinstance(row, dict) and os.path.isfile(str(row.get("program") or ""))


# --- the order ---------------------------------------------------------------------
def decide(command, typed=Typed(), record=None, alive=None, line=("memfor",),
           makes=False):
    """The one combination that `command` means, or Refused.

    `command`: START, RUN, READ (status too) or SAVE. `record`: the start record that
    MEMFOR_START names, a dict with the fields of the file, None without the variable;
    one that cannot be used is refused before. `alive(record)` answers mine, unknown,
    ended or elsewhere, and is asked at most once. `line`: the words as typed, for the
    suggestions. `makes`: this command may go on where no memory is yet (init, config,
    team, setup, kb-git pull).
    """
    question = _Question(command, typed, record, line, makes)
    try:
        return _decide(question, alive)
    except mysettings.Unusable as exc:
        question.unusable(exc)


def _decide(q, alive):
    if q.record is not None:
        state = alive(q.record)
        if state in ("mine", "unknown"):
            return _in_session(q)
        if not _alone(q):
            if state != "ended":
                q.refuse("elsewhere")
            if not q.typed.team:
                q.refuse("ended", near={"--team": _name_now(q), "--repo": None})
        elif state != "ended":
            return _in_session(q)
        return _outside(q)
    if any(_env(mark) for mark in _MARKS) or _env("AGENTWARE_ORIGIN").startswith("loop"):
        old = _in_old_start(q)
        if old:
            return old
    return _outside(q)


def _alone(q):
    """True if this session's team is the only memory here, so no text can go wrong."""
    try:
        return ([t.id for t in q.teams] == [q.record["TEAM_ID"]]
                and not mysettings.others(q.data, q.record["TEAM_ID"]))
    except mysettings.Unusable:
        return False


def _name_now(q):
    """What the team of the record is called on the command line today."""
    try:
        return next(q.name(t) for t in q.teams if t.id == q.record["TEAM_ID"])
    except (StopIteration, mysettings.Unusable):
        return q.record["TEAM"]


def _outside(q):
    """A plain terminal, a script, a scheduled line."""
    if q.data is None:
        return _without_settings(q)
    found = _typed(q) or _variables(q) or _usual(q)
    return _opened(q, found) if isinstance(found, _Found) else found


# --- 1. the living session -----------------------------------------------------------
def _contradiction(q):
    """`--team work/ui --repo home`: the typed words themselves do not agree."""
    part, name = _split(q.typed.team or "")
    if part and q.typed.repo and part != q.typed.repo:
        q.refuse("two answers", one="--team", first=q.typed.team, other="--repo",
                 second=q.typed.repo, ways=[{"--team": q.typed.team, "--repo": None},
                                            {"--team": name, "--repo": q.typed.repo}])


def _split(word):
    """`work/ui` -> (work, ui); a word of another form is a name that nobody has."""
    part, slash, name = word.partition("/")
    return (part, name) if slash and part and name and "/" not in name else (None, word)


def _in_session(q):
    """The combination of this session is fixed: the same one again is fine."""
    rec = q.record
    _contradiction(q)
    lock = "%s, %s" % (rec["TEAM"], saystart.HARNESSES.get(rec["HARNESS"], rec["HARNESS"]))
    _refuse_another(q, _is_mine, lock, rec["TEAM"])
    return Choice(way="session", why="chat", team_id=rec["TEAM_ID"], team=rec["TEAM"],
                  repository=rec["REPO_NAME"], root=rec["REPO"], memory=rec["MEMORY"],
                  me=rec["ME"], harness=rec["HARNESS"], program=rec["PROGRAM"])


def _refuse_another(q, is_mine, lock, team):
    """M7 for a typed word, M18 for a variable that names another combination."""
    for kind, word in zip(Typed._fields, q.typed):
        if word and not is_mine(q, kind, word):
            q.refuse("locked", lock=lock, elsewhere={},
                     asked=saystart.HARNESSES.get(word, 'harness "%s"' % word)
                     if kind == "harness"
                     else '%s "%s"' % ({"repo": "repository"}.get(kind, kind), word))
    for kind, name in zip(Typed._fields, ("MEMFOR_TEAM", "MEMFOR_REPO", "MEMFOR_HARNESS")):
        if _env(name) and not is_mine(q, kind, _env(name)):
            q.refuse("variable inside", name=name, value=_env(name), lock=team)


def _is_mine(q, kind, word):
    """True if a word means this session: by its own names, else by the id."""
    rec = q.record
    if kind == "harness":
        return word == rec["HARNESS"]
    if kind == "repo":
        return word == rec["REPO_NAME"]
    part, name = _split(word)
    if name == rec["TEAM"].split("/")[-1] and part in (None, rec["REPO_NAME"]):
        return True
    try:  # the label in the settings can be newer than the record
        hits = [t.id for t in q.teams if t.name == name and part in (None, t.repository)]
    except mysettings.Unusable:
        return False
    return hits == [rec["TEAM_ID"]]


def _in_old_start(q):
    """A chat or a run from before the start record: its memory is the one that
    today's lookup finds. None if there is none and a team was named."""
    place = oldplace.find()
    marks = [harness for mark, harness in _MARKS.items() if _env(mark)]
    needs_team = q.command == START or any(q.typed) or any(
        _env(n) for n in ("MEMFOR_TEAM", "MEMFOR_REPO"))
    if place is None:
        return None if needs_team else Choice("old start", "chat")
    if q.data is None and needs_team:
        return _without_settings(q)
    if marks or place.is_set:
        _refuse_moved(q, place)
    q.harness = marks[0] if marks else None
    team = _refuse_another_than(q, place, marks)
    if q.command == START:
        return _opened(q, _Found(team, "chat", None)) if team else _as_today(q, place)
    _refuse_wrong(q, place)
    return Choice("old start", "chat", place.by, memory=place.folder)


def _refuse_another_than(q, place, marks):
    """The team of an old start, None for a folder that is none of mine. Words that
    name another combination are refused as in a session with a record."""
    team = mysettings.team_at(q.data, place.folder) if q.data else None
    _contradiction(q)

    def is_mine(_q, kind, word):
        if kind == "harness":
            return not marks or word in marks
        if team is None:
            return False
        if kind == "repo":
            return word == team.repository
        part, name = _split(word)
        return name == team.name and part in (None, team.repository)

    label = q.name(team) if team else place.folder
    _refuse_another(q, is_mine, ", ".join([label] + [saystart.HARNESSES[m] for m in
                                                     marks[:1]]), label)
    return team


# --- 2. typed --------------------------------------------------------------------------
def _typed(q):
    if not (q.typed.team or q.typed.repo):
        return None
    _contradiction(q)
    return _Found(_named(q, q.typed.team, q.typed.repo), "typed", None)


def _named(q, word, repo, by=None):
    """My one team that these words mean: by its name in the settings, never by a
    folder. Refused if there is none, or more than one."""
    part, name = _split(word or "")
    repo = part or repo
    known = sorted(q.data.get("repositories", {}))
    if repo and repo not in known:
        _no_repository(q, repo, name, known, by)
    if not name:
        return _in_repository(q, repo, by)
    hits = [t for t in q.teams if t.name == name and repo in (None, t.repository)]
    if len(hits) == 1:
        return hits[0]
    if hits:
        q.refuse("one name twice", n=len(hits), word=word, by=by,
                 each=[{"--team": "%s/%s" % (t.repository, t.name), "--repo": None}
                       for t in hits])
    _no_team(q, word, name, by)


def _in_repository(q, repo, by):
    """`--repo work` alone: the default if it lies there, else my only team there."""
    there = [t for t in q.teams if t.repository == repo]
    default = q.data.get("default", {}).get("team_id")
    if len(there) > 1 and not (q.command == SAVE):
        there = [t for t in there if t.id == default] or there
    if len(there) == 1:
        return there[0]
    if not there:
        q.refuse("no team there", repository=repo, by=by,
                 teams=[q.name(t) for t in q.teams])
    q.refuse("which team there", n=len(there), repository=repo, each=q.each(there))


def _near(word, words, least=0.6):
    """The one word that was probably meant, or None."""
    return next(iter(difflib.get_close_matches(word, words, 1, least)), None)


def _no_repository(q, repo, name, known, by):
    # One repository of mine has that team: then the person means this one.
    homes = [t.repository for t in q.teams if name and t.name == name]
    right = homes[0] if len(homes) == 1 else _near(repo, known)
    near = right and {"--repo": right}
    if name:  # a suggested line has to work, so that team must be there
        near = next(({"--team": "%s/%s" % (right, name), "--repo": None}
                     for t in q.teams if (t.repository, t.name) == (right, name)), None)
    q.refuse("no repository", word=repo, by=by, near=near, repositories=known, add=True)


def _near_team(q, word):
    """The option for my team that was probably meant, or None."""
    mine = {n: t for t in q.teams for n in (t.name, "%s/%s" % (t.repository, t.name))}
    near = _near(word, sorted(mine))
    return near and {"--team": q.name(mine[near]), "--repo": None}


def _no_team(q, word, name, by):
    roots = [r.get("folder") for r in (q.data or {}).get("repositories", {}).values()
             if isinstance(r, dict)]
    known = any(name in oldplace.team_names(root) for root in roots if isinstance(root, str))
    q.refuse("no team", word=word, by=by, teams=[q.name(t) for t in q.teams],
             near=_near_team(q, word), new=None if known else _new_name(name))


def _new_name(word):
    return word if saystart.may_be_called(word) else "NAME"


# --- 3. variables ------------------------------------------------------------------------
def _variables(q):
    """MEMFOR_TEAM and MEMFOR_REPO, and the names of before. Two that differ stop."""
    team, repo = _env("MEMFOR_TEAM") or None, _env("MEMFOR_REPO") or None
    by = "MEMFOR_TEAM" if team else "MEMFOR_REPO"
    # Beside MEMFOR_START the old names are what that start handed over.
    place = oldplace.find() if q.record is None else None
    if place is None or not place.is_set:
        return _Found(_named(q, team, repo, by), "variable", by) if team or repo else None
    _refuse_moved(q, place)
    return _beside_old_names(q, place, team, repo, by)


def _beside_old_names(q, place, team, repo, by):
    """What the names of before say, together with MEMFOR_TEAM and MEMFOR_REPO."""
    old = mysettings.team_at(q.data, place.folder)
    if not (team or repo):
        return _Found(old, "variable", place.by) if old else _as_today(q, place)
    if old and not team and repo == old.repository:
        return _Found(old, "variable", place.by)
    new = _named(q, team, repo, by)
    if new == old:
        return _Found(new, "variable", by)
    q.refuse("two answers", one=by, first=team or repo, other=place.by,
             second=q.name(old) if old else place.folder,
             ways=q.each([t for t in (new, old) if t]))


def _refuse_moved(q, place):
    """The folder is only the backup of a memory that was moved."""
    name = mysettings.moved_to(q.data, place.folder) if q.data else None
    if name is None:
        return
    root = mysettings.Repository(q.data, name).folder
    there = [q.name(t) for t in q.teams if t.repository == name]
    if len(q.teams) > 1 and len(there) == 1:
        q.refuse("moved, several", path=root, team=there[0])
    q.refuse("moved", path=root)


def _refuse_wrong(q, place):
    """A wrong name makes nothing: no memory is there, so none is begun there."""
    if q.makes:
        return
    root = oldplace.repository_around(place.folder)
    name = os.path.basename(place.folder)
    if os.path.isdir(place.folder) and (oldplace.holds_notes(place.folder)
                                        or root and name in oldplace.team_names(root)):
        return
    if root:
        q.refuse("no team", word=name, by=place.by, elsewhere=True,
                 teams=[n for n in oldplace.team_names(root) if n],
                 near=_near_team(q, name),
                 new=None if name in oldplace.team_names(root) else _new_name(name))
    if place.is_set:
        q.refuse("old name wrong", path=place.folder, by=place.by)
    q.refuse("old memory gone", path=place.folder)


def _as_today(q, place):
    """A folder that is no team of the settings: as today, without a record. Only a
    start cannot open it."""
    _refuse_wrong(q, place)
    if q.command == START:
        root = oldplace.repository_around(place.folder)
        if root:
            q.refuse("not entered", path=place.folder, by=place.by, root=root)
        q.refuse("flat", path=place.folder)
    return Choice("today", "variable" if place.is_set else "default", place.by,
                  memory=place.folder)


def _without_settings(q):
    """Nobody has typed `memfor setup` here: every command as today."""
    place = oldplace.find()
    if any(q.typed) or _env("MEMFOR_TEAM") or _env("MEMFOR_REPO"):
        q.refuse("nothing set up")
    if q.command == START:
        if place and oldplace.holds_notes(place.folder) \
                and not oldplace.repository_around(place.folder):
            q.refuse("flat", path=place.folder)
        q.refuse("nothing set up")
    if place is None:
        return Choice("today")
    return _as_today(q, place)


# --- 4. the default, or the only team ------------------------------------------------------
def _usual(q):
    """What holds if nobody has said anything."""
    several = len(q.teams) > 1
    default = q.data.get("default", {}).get("team_id")
    flat = q.data.get("flat")
    if several and q.command == SAVE and (default or not flat):
        # A note in the wrong memory is seen too late, so it needs a word here.
        q.refuse("where to save", n=len(q.teams), each=q.each(q.teams))
    if default:
        for team in q.teams:
            if team.id == default:
                return _Found(team, "default", None)
        q.refuse("default gone" if q.teams else "nothing set up", each=q.each(q.teams))
    if flat:
        return _flat(q, flat)
    if not q.teams:
        q.refuse("nothing set up")
    if several:
        q.refuse("which team", n=len(q.teams), each=q.each(q.teams))
    return _Found(q.teams[0], "only", None)


def _flat(q, folder):
    """A memory of the old kind: every command as today, only a start cannot open it."""
    if not os.path.isdir(folder):
        q.refuse("old memory gone", path=folder)
    if q.command == START:
        q.refuse("flat", path=folder)
    return Choice("flat", "default", memory=folder)


# --- the harness, and the folder -------------------------------------------------------------
def _harness(q):
    """(name, program). The same order; never the other harness instead."""
    ready = q.data.get("harnesses", {})
    set_up = [h for h in saystart.HARNESSES if h in ready]
    word, by = _which_harness(q, set_up)
    usable = [h for h in set_up if q.harness_is_there(h)]
    if word not in saystart.HARNESSES:
        near = _near(word, list(saystart.HARNESSES), 0.5)
        q.refuse("no harness", word=word, by=by, near=near and {"--harness": near},
                 each=[{"--harness": h} for h in usable or saystart.HARNESSES])
    if word not in set_up:
        q.refuse("harness not set up", harness=saystart.HARNESSES[word], word=word, by=by,
                 near=[{"--harness": h} for h in usable[:1]])
    if word not in usable:
        q.refuse("program gone", harness=saystart.HARNESSES[word], word=word,
                 path=ready[word].get("program") if isinstance(ready[word], dict) else "")
    return word, ready[word]["program"]


def _which_harness(q, set_up):
    """(name, the variable that said it)."""
    by = None
    word = q.typed.harness or q.harness
    if not word and _env("MEMFOR_HARNESS"):
        word, by = _env("MEMFOR_HARNESS"), "MEMFOR_HARNESS"
    word = word or q.data.get("default", {}).get("harness")
    if not word and not set_up:
        q.refuse("no harness yet", harnesses=list(saystart.HARNESSES))
    if not word and len(set_up) > 1:
        q.refuse("which harness", n=len(set_up), each=[{"--harness": h} for h in set_up])
    return word or set_up[0], by


def _opened(q, found):
    """The choice, with the folder that carries the team's id in its one repository.
    No other repository is looked at."""
    repository = mysettings.Repository(q.data, found.team.repository)
    memory = repository.memory(found.team.id)
    harness, program = _harness(q) if q.command in (START, RUN) else (None, None)
    return Choice("team", found.why, found.by, found.team.id, q.name(found.team),
                  repository.name, repository.folder, memory, repository.me, harness,
                  program)


def every(command, line=("memfor",)):
    """For a nightly job: (team, its Choice or its Refused) for each of my teams. It
    has no default, and a team that cannot be opened does not stop the others."""
    question = _Question(command, Typed(), None, line, False)
    try:
        teams = question.teams
    except mysettings.Unusable as exc:
        question.unusable(exc)
    out = []
    for team in teams:
        try:
            try:
                out.append((team, _opened(question, _Found(team, "only", None))))
            except mysettings.Unusable as exc:
                question.unusable(exc)
        except Refused as refused:
            out.append((team, refused))
    return out


_EXPORTS = [
    "START",
    "RUN",
    "READ",
    "SAVE",
    "Typed",
    "Choice",
    "Refused",
    "decide",
    "every",
]

__all__ = list(_EXPORTS)
