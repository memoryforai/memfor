"""agentware_lib.core.config.whichteam — which team, harness and memory a command means (layer: core).

Owns: decide(), the one order for start, run, read and save: the living session, what
was typed, the variables, the default or the only team, else a refusal; for_record(),
the answer as the fields of a start record; every(), the same for a nightly job, which
visits each team; and old_start(), what a chat from before is told.
Does NOT own: the settings and the look into a repository (agentware_lib.core.config.
mysettings); where the names of before lead (agentware_lib.core.config.oldplace); the
start record (agentware_lib.core.startrecord); what binds a living session, and
whether the chosen folder may be used, which is asked again at each access
(agentware_lib.core.mayuse); the sentences (agentware_lib.core.saystart).
Layer deps: core -> core only (config.mysettings, config.oldplace, mayuse,
personterminal, placecheck, say, saystart, startrecord, teamname).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The first line that says something decides. If that cannot be used, the command
stops: it never falls to the next line, because the note would then go to a memory
that nobody named. Nothing here writes a file or makes a folder.
"""

import collections
import contextlib
import difflib
import os
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.personterminal as personterminal
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamname as teamname

START, RUN, READ, SAVE = (saystart.START, saystart.RUN, saystart.READ, saystart.SAVE)

#: What the person typed; an empty word counts as not typed.
Typed = collections.namedtuple("Typed", "team repo harness")
Typed.__new__.__defaults__ = (None, None, None)

#: The answer. `way` says which rules hold: "session" (the record of this session),
#: "team" (a team of the settings), or as today, without a record: "today", "old
#: start" (a chat from before) and "flat" (a memory of the old kind). In these three
#: only `memory` is known, None if today's lookup finds nothing. `why` is the WHY of
#: a record, `by` the variable that said it. `team` is the name to type: with its
#: repository if two teams have one name. `switches`: the folder of settings.json with
#: what this person has switched off.
Choice = collections.namedtuple("Choice", "way why by team_id team repository root memory "
                                "me harness program switches")
Choice.__new__.__defaults__ = (None,) * 11

_Found = collections.namedtuple("_Found", "team why by")

#: A chat sets these in its tool shells.
_MARKS = dict([("CLAUDECODE", "claude")] + [(name, harness) for harness, name
                                            in mayuse.CHATS])

#: The one refusal, whoever finds it: the command stops with its code, 125.
Refused = startrecord.Refused


_TEAM_NAMES = ("MEMFOR_TEAM", "MEMFOR_REPO")


def _env(name):
    return (os.environ.get(name) or "").strip(startrecord.SPACE)


# --- one question ------------------------------------------------------------------
class _Question:
    """One command, what was typed, and what this computer knows; read when needed."""

    def __init__(self, command, typed, line, makes=False):
        self.command, self.makes = command, makes
        self.typed = Typed(*[(word or "").strip() or None for word in typed])
        self.record = None  # that of MEMFOR_START, as soon as decide() has read it
        self.line = tuple(line)  # and its command, for a plan can be called `setup` too
        self.word = self.line[1:2] if command in (READ, SAVE) else ()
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
        if situation == "nothing set up" and not personterminal.is_terminal(sys.stdin):
            situation = "nothing set up, no terminal"
        raise Refused(situation, **parts)

    @contextlib.contextmanager
    def told(self):
        """Every refusal in here learns what was asked for, and the line as typed."""
        try:
            try:
                yield
            except mysettings.Unusable as exc:
                # Settings that cannot be read cannot say how many repositories I have.
                data = self._data if isinstance(self._data, dict) else None
                self.refuse(mysettings.situation(exc, data), **exc.parts)
        except Refused as refused:
            refused.doing, refused.parts["line"] = self.command, self.line
            raise

    # --- names
    def name(self, team):
        return mysettings.short_name(self.data, team)

    def each(self, teams):
        """For every team the option that means it."""
        return [{"--team": self.name(t), "--repo": None} for t in teams]

    def harness_is_there(self, name):
        row = self.data.get("harnesses", {}).get(name)
        return isinstance(row, dict) and os.path.isfile(str(row.get("program") or ""))


# --- the order ---------------------------------------------------------------------
def decide(command, typed=Typed(), line=("memfor",), makes=False):
    """The one combination that `command` means, or Refused.

    `command`: START, RUN, READ (status too) or SAVE. `line`: the words as typed, for
    the suggestions. `makes`: this command may go on where no memory is yet (init,
    config, team, setup, kb-git pull). The start record is the one that MEMFOR_START
    names; one that cannot be used is a refusal, never "there is none".
    """
    question = _Question(command, typed, line, makes)
    with question.told():
        question.record = startrecord.current()
        return _decide(question)


def _decide(q):
    if q.record is not None:
        _contradiction(q)
        if mayuse.bound(q.record, q.typed._asdict(), q.command):
            return _in_session(q)
        return _outside(q)
    mayuse.not_lost(q.command)
    computer = q.word == ("setup",) and any(q.typed)  # a word for all of it, not a chat
    if not computer and (any(map(_env, _MARKS))
                         or _env("AGENTWARE_ORIGIN").startswith("loop")):
        old = _in_old_start(q)
        if old:
            return old
    return _outside(q)


def _outside(q):
    """A plain terminal, a script, a scheduled line."""
    if q.data is None:
        return _without_settings(q)
    found = _typed(q) or _variables(q) or _usual(q)
    return _opened(q, found) if isinstance(found, _Found) else found


# --- 1. the living session -----------------------------------------------------------
def _contradiction(q):
    """`--team work/ui --repo home`: the typed words themselves do not agree."""
    part, name = mysettings.split_name(q.typed.team or "")
    if part and q.typed.repo and part != q.typed.repo:
        q.refuse("two answers", one="--team", first=q.typed.team, other="--repo",
                 second=q.typed.repo, ways=[{"--team": q.typed.team, "--repo": None},
                                            {"--team": name, "--repo": q.typed.repo}])


def _in_session(q):
    """The combination of this session is fixed: the same one again is fine."""
    rec = q.record
    return Choice("session", "chat", None, rec["TEAM_ID"], mayuse.name_today(rec),
                  rec["REPO_NAME"], rec["REPO"], rec["MEMORY"], rec["ME"], rec["HARNESS"],
                  rec["PROGRAM"], rec["SWITCHES"] or None)


def for_record(choice, **more):
    """What startrecord.write() wants to know, from a team that decide() has chosen for
    a start or a run. `more`: KIND, ROLE, PROJECT, PARENT, … Its TEAM is the bare name.
    """
    if choice.team_id is None or choice.harness is None:
        raise ValueError("only a start or a run of a team has a record")
    return dict({"TEAM_ID": choice.team_id, "TEAM": choice.team.rpartition("/")[2],
                 "REPO_NAME": choice.repository, "REPO": choice.root,
                 "MEMORY": choice.memory, "ME": choice.me, "HARNESS": choice.harness,
                 "PROGRAM": choice.program, "SWITCHES": choice.switches or "",
                 "WHY": choice.why}, **more)


def _in_old_start(q):
    """A chat or a run from before the start record: its memory is the one that
    today's lookup finds. None if there is none and a team was named."""
    place = oldplace.find()
    marks = [harness for mark, harness in _MARKS.items() if _env(mark)]
    needs_team = q.command == START or any(q.typed) or any(map(_env, _TEAM_NAMES))
    if place is None:
        return None if needs_team else _without_a_place(q, marks)
    if q.data is None and needs_team:
        return _without_settings(q)
    if marks or place.is_set:
        _refuse_moved(q, place)
    q.harness = next(iter(marks), None)
    team = _refuse_another_than(q, place, marks)
    if team and q.command in (START, RUN):
        return _opened(q, _Found(team, "chat", None))
    if q.command == START:
        return _as_today(q, place)
    _refuse_wrong(q, place)
    return Choice("old start", "chat", place.by, memory=place.folder)


def _without_a_place(q, marks):
    """Nothing of before leads this chat to a memory. If the settings know one, it is no first
    run: what begins a second memory here would keep the notes of all such chats apart from the
    others, and nobody would see it. As before if the settings know none, for a run that lives
    in no chat, and for what changes the settings. Who wants a second memory types `agentware
    init` in a terminal."""
    if marks and q.data is not None and not _changes_settings(q):
        if q.word == ("init",):
            q.command = saystart.SETUP
        default = q.data.get("default", {}).get("team_id")
        if q.data.get("flat") and not default:
            return _flat(q, q.data["flat"])
        _say_what_is_set_up(q, default)
    return Choice("old start", "chat")


def _changes_settings(q):
    return q.word == ("setup",) or q.word == ("config",) and any(
        word.startswith(("--set-", "--unset-")) for word in q.line)


def _say_what_is_set_up(q, default):
    """Refused with the lines that open a memory, the default alone if there is one."""
    teams = [t for t in q.teams if t.id == default] or q.teams
    if len(teams) == 1:
        home = mysettings.Repository(q.data, teams[0].repository)
        q.refuse("set up already", path=home.memory(teams[0].id), opens=[("memfor",)])
    if teams:
        q.refuse("set up already, several", n=len(teams),
                 opens=[("memfor", "--team", q.name(t)) for t in teams])


def _refuse_another_than(q, place, marks):
    """The team of an old start, None for a folder that is none of mine. Words that
    name another combination are refused as in a session with a record: M18 for a
    variable, M7 for a typed word."""
    team = mysettings.team_at(q.data, place.folder) if q.data else None
    _contradiction(q)

    def is_mine(kind, word):
        if kind == "harness":
            return not marks or word in marks
        if team is None:
            return False
        if kind == "repo":
            return word == team.repository
        return mysettings.ids_called(q.data, word) == {team.id}

    label = q.name(team) if team else place.folder
    for kind, name in mayuse.CHOICES:
        if _env(name) and not is_mine(kind, _env(name)):
            q.refuse("variable inside", name=name, value=_env(name), team=label)
    wrong = {kind: word for kind, word in q.typed._asdict().items()
             if word and not is_mine(kind, word)}
    if wrong:
        q.refuse("locked", lock=saystart.locked_to(label, *marks[:1]), elsewhere={},
                 asked=saystart.asked_for(wrong))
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
    part, name = mysettings.split_name(word or "")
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
    known = any(name in oldplace.team_names(root) for root in mysettings.roots(q.data or {}))
    q.refuse("no team", word=word, by=by, teams=[q.name(t) for t in q.teams],
             near=_near_team(q, word), new=None if known else _new_name(name))


def _new_name(word):
    return "NAME" if teamname.why_not(word) else word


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
    if placecheck.is_memory(place.folder):
        return
    root = oldplace.repository_around(place.folder)
    name = os.path.basename(place.folder)
    if root:
        q.refuse("no team", word=name, by=place.by, elsewhere=True,
                 teams=[n for n in oldplace.team_names(root) if n],
                 near=_near_team(q, name),
                 new=None if name in oldplace.team_names(root) else _new_name(name))
    _refuse_gone(q, place.folder)


def _refuse_gone(q, folder):
    situation, parts = oldplace.gone(folder)
    q.refuse(situation, **parts)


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
    if any(q.typed) or any(map(_env, _TEAM_NAMES)):
        q.refuse("nothing set up")
    if q.command == START:
        if place and not os.path.isdir(place.folder) \
                and not oldplace.repository_around(place.folder):
            _refuse_gone(q, place.folder)
        if place and placecheck.holds_something(place.folder) \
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
    # Only `config` goes on: its --set-knowledge-dir is the line that this refusal prints.
    if not os.path.isdir(folder) and not (q.makes and q.word == ("config",)):
        _refuse_gone(q, folder)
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
    word, by = q.typed.harness or q.harness, None
    if not word:
        names = ["MEMFOR_HARNESS"]
        if q.command == RUN and q.record is None:
            names.append("AGENTWARE_CLI")   # `AGENTWARE_CLI=codex ./agentware.sh …` goes on
        by = next(filter(_env, names), None)
        word = _env(by) if by else q.data.get("default", {}).get("harness")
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
                  program, q.data.get("switches") or None)


def nobody_says():
    """Are there settings, and does nothing here say which team is meant: no session, no
    variable, no typed word (cmdline hands that on as a variable)? Only then a nightly job
    goes to every one."""
    question = _Question(READ, Typed(), ("agentware",))
    if _env(startrecord.VARIABLE) or any(map(_env, _MARKS)) \
            or _env("AGENTWARE_ORIGIN").startswith("loop"):
        return False
    with question.told():
        return question.data is not None and _variables(question) is None


def unsaid():
    """Where a command reads if nobody says a memory, no variable either: "flat" for the one
    of the old kind, "team", or None for a refusal."""
    question = _Question(READ, Typed(), ("memfor",))
    try:
        return "flat" if isinstance(_usual(question), Choice) else "team"
    except (Refused, mysettings.Unusable):
        return None


def every(command, line=("memfor",)):
    """For a nightly job: (team, its Choice or its Refused) for each of my teams. It
    has no default, and a team that cannot be opened does not stop the others."""
    question = _Question(command, Typed(), line)
    with question.told():
        teams = question.teams
    out = []
    for team in teams:
        try:
            with question.told():
                out.append((team, _opened(question, _Found(team, "only", None))))
        except Refused as refused:
            out.append((team, refused))
    return out


def old_start():
    """M17: the one line for a chat that memfor did not open. None for everything else: a
    run from before ends as it began, and where nobody has typed `memfor setup` nothing is
    said. The line opens the same memory, or none is named."""
    if _env(startrecord.VARIABLE) or _env("AGENTWARE_ORIGIN").startswith("loop"):
        return None
    question = _Question(READ, Typed(), ("memfor",))
    with question.told():
        choice, data = decide(READ), question.data
        if data is None or choice.way != "old start" or choice.memory is None:
            return None
        team = mysettings.team_at(data, choice.memory)
    if team is None:
        return saystart.told("old start, not entered", memory=choice.memory)
    alone = len(question.teams) == 1 and not data.get("flat")
    by_itself = data.get("default", {}).get("team_id", team.id if alone else None) == team.id
    words = ["memfor"] + ([] if by_itself else ["--team", question.name(team)])
    return saystart.told("old start", memory=choice.memory, line=say.suggest(words))


_EXPORTS = [
    "START",
    "RUN",
    "READ",
    "SAVE",
    "Typed",
    "Choice",
    "Refused",
    "decide",
    "for_record",
    "nobody_says",
    "unsaid",
    "every",
    "old_start",
]

__all__ = list(_EXPORTS)
