"""agentware_lib.core.mayuse — may this program use this folder? (layer: core).

Owns: may_use(), the one answer for every read and every write of a session, checks 1
to 9 in their order; bound(), those of them that need no place, for whoever decides
which team is meant; may_start(), for a start before it has a record;
still_may_write(), the last of them, for the moment under the lock; not_lost(), for a
program that names no record; others(), is there another memory on this computer;
memory_lock(), who has locked a team.
Does NOT own: the record and alive() (core.startrecord); what holds without a record,
and which team counts in a plain terminal; settings.json
(core.config.mysettings); taking the lock (knowledge.index.indexlock); the sentences
(core.saystart).
Layer deps: core -> core only (config.mysettings, filelock, linkedpath, orgkeys, paths,
say, saystart, startrecord, teamid).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A session is locked to one memory. A team is compared by its id, never by its name: a
name can be given twice, and a folder can be renamed. Where something cannot be read,
the answer is the strict one.

  1 the record is whole, mine and in my folder     2 the session is alive, and mine
  3 the memory still has the id of the record      4 every chat belongs to that team
  5 no variable leads elsewhere                    6 nothing else was typed
  7 this engine is the one of the start            8 the place lies in this memory
  9 for writing: 3 again, still a member, and nobody has locked the team

Shell programs ask with `scripts/aw-record`, for reading only. A check that changes
here changes there too.
"""

import collections
import contextlib
import functools
import json
import os

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.filelock as filelock
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamid as teamid

Refused = startrecord.Refused

MEMORY_LOCK = ".memory-lock.json"
#: Who has locked a team. `start`: the session that holds it, "" for a terminal.
MemoryLock = collections.namedtuple("MemoryLock", "who computer why since start")

#: The variable in which each harness names its chat.
CHATS = (("claude", "CLAUDE_CODE_SESSION_ID"), ("codex", "CODEX_THREAD_ID"))
#: What a person can type or set to choose, and the variable that means the same.
CHOICES = (("team", "MEMFOR_TEAM"), ("repo", "MEMFOR_REPO"), ("harness", "MEMFOR_HARNESS"))
#: Variables of a start that name a folder, and those that name something else.
_FOLDERS = ("AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT", "AGENTWARE_CONFIG_HOME")
_WORDS = ("AGENTWARE_TEAM", "AGENTWARE_USER_HANDLE")
#: One of these in a folder or above it: that is a memory.
_MARKS = (os.path.join(orgkeys.ORG_TEAMS_DIR, "registry.json"), ".initialized")


def may_use(folder, for_writing, typed=None, source=None, doing=None):
    """The record of this session if it may use `folder` as its memory, else Refused.

    None: no living session binds this program (there is no record, or its session has
    ended and nothing is at risk), so it decides as in a plain terminal. The old
    variables do not count then if startrecord.VARIABLE is set: they came with it.

    `folder`: the place that is read or written as memory; None is the session's own.
    `typed`: {"team"|"repo"|"harness": word}. `source`: a path that is only read from
    and may lie anywhere except in another memory. `doing`: the word for the end of the
    sentence, if it is neither "read" nor "save".
    Whoever writes asks under the lock of the memory, and still_may_write() again if
    much time has passed: a merge can put another team into the same folder.
    """
    doing = doing or (saystart.SAVE if for_writing else saystart.READ)
    with _sentence_for(doing):
        record = startrecord.current()                                      # 1
    if record is None:
        return None
    question = _Question(record, for_writing, _only_said(typed))
    with _sentence_for(doing, question):
        if not question.lives():                                            # 2
            return None
        _id_fits(record)                                                    # 3
        question.chats_fit()                                                # 4
        question.variables_fit()                                            # 5
        question.typed_fits()                                               # 6
        question.engine_fits()                                              # 7
        question.place_fits(folder, source)                                 # 8
        if for_writing:
            _write_fits(question)                                           # 9
    return record


def bound(record, typed=None, doing=saystart.READ):
    """Does a living session bind this program to its combination? Checks 2, 5 and 6.

    For whoever decides which team is meant, before there is a place. False: its
    session has ended and nothing is at risk, so it decides as in a plain terminal.
    """
    question = _Question(record, False, _only_said(typed))
    with _sentence_for(doing, question):
        if not question.lives():
            return False
        question.variables_fit()
        question.typed_fits()
    return True


def not_lost(doing=saystart.READ):
    """For a program that names no record: Refused if it belongs to a session all the
    same. The chat number has a chat file, or a parent process stands in a living
    record; so nobody leaves a session by taking its variable away.

    Only a guard: a program without the number whose parents have ended, or cannot be
    seen, is taken for a plain terminal.
    """
    with _sentence_for(doing):
        for _program, variable in CHATS:
            number = os.environ.get(variable, "").strip(startrecord.SPACE)
            if number and startrecord.has_file(number):
                raise Refused("lost start")
        if startrecord.has_parent():
            raise Refused("lost start")


def may_start(given):
    """For a start, with the lines of its record before they are written: check 3, am I
    a member, and the project lies in no other memory. A team that somebody has locked
    can be opened: reading goes on there.
    """
    question = _Question(given, False, {})
    with _sentence_for(saystart.START, question):
        _is_member(question)
        project = given.get("PROJECT")
        if project and not question.alone \
                and not question.fits_as_source(linkedpath.real(project)):
            raise Refused("project elsewhere", path=project)


def name_today(record):
    """What the team of a session is called on the command line now."""
    return _Question(record, False, {}).label()


def still_may_write(record):
    """Check 9, for the holder of the memory's lock, right before the file is written."""
    question = _Question(record, True, {})
    with _sentence_for(saystart.SAVE, question):
        _write_fits(question)


@contextlib.contextmanager
def _sentence_for(doing, question=None):
    """A refusal in here learns what was asked for, and how this memory is called."""
    try:
        yield
    except Refused as refused:
        refused.doing = doing
        if question:
            refused.parts.update(team=question.label(), alone=question.alone)
        raise


# --- 3 and 9 -----------------------------------------------------------------
def _write_fits(question):
    """Check 9."""
    record = question.record
    _is_member(question)
    lock = _lock_of(record["MEMORY"])
    if lock and lock.start != record["ID"]:
        raise Refused("memory locked", who=lock.who, computer=lock.computer, why=lock.why,
                      since=lock.since)


def _is_member(question):
    record = question.record
    _id_fits(record)
    try:
        rows = mysettings.repository_in(record["REPO"]).registry().get("members")
    except mysettings.Unusable as exc:
        raise Refused(mysettings.situation(exc, question.settings), **dict(
            exc.parts, repository=record["REPO_NAME"])) from None
    if rows is None:
        raise Refused("file unreadable", reason="it has no list of members", path=os.path.join(
            record["REPO"], *orgkeys.ORG_REGISTRY_REL.split("/")))
    if not any(_is_my_row(row, record) for row in rows):
        raise Refused("no member")


def _id_fits(record):
    try:
        known = teamid.read(record["MEMORY"])
    except OSError:
        known = None
    if known != record["TEAM_ID"]:
        raise Refused("id gone", path=record["MEMORY"])


def _is_my_row(row, record):
    """The id decides, the name is only a label. A row from before there were ids
    counts by the name of the team's folder.
    """
    if not isinstance(row, dict) or row.get("user") != record["ME"]:
        return False
    if row.get("team_id"):
        return row["team_id"] == record["TEAM_ID"]
    return row.get("team") == os.path.basename(record["MEMORY"])


# --- the lock that a person sets on a team -----------------------------------
def memory_lock(text):
    """The lock in the bytes of this file, None without a file. One that cannot be read
    is a lock: whoever has set it wanted nobody to write.
    """
    if text is None:
        return None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        data = None
    data = data if isinstance(data, dict) else {}
    words = [data.get(n) if isinstance(data.get(n), str) else "" for n in MemoryLock._fields]
    return MemoryLock(*(word or "?" for word in words[:-1]), words[-1])


def _lock_of(memory):
    try:
        with filelock.retry_busy(open, os.path.join(memory, MEMORY_LOCK), "rb") as f:
            return memory_lock(f.read())
    except FileNotFoundError:
        return None
    except OSError:
        return memory_lock(b"")


# --- which memories there are ------------------------------------------------
def others(record, settings):
    """Is there another memory on this computer than the one of this record?

    Another team of mine, another folder of a team in this repository, or a memory of
    the old kind. `settings` is None if they cannot be read: that counts as "yes", and
    so does a row that somebody broke. A folder whose name begins with a dot is no team.
    """
    if settings is None or mysettings.broken_rows(settings):
        return True
    mine = record["TEAM_ID"]
    if any(team.id != mine for team in mysettings.teams(settings)):
        return True
    folders = [f for f in mysettings.others(settings, mine) if f != settings.get("flat")]
    try:  # the folder of the record, too: the settings can name a newer clone
        teams = os.path.join(record["REPO"], orgkeys.ORG_TEAMS_DIR)
        with os.scandir(teams) as found:
            folders += [e.path for e in found if e.is_dir()]
    except OSError:  # the memory is not there either, and check 3 says so
        pass
    memory = linkedpath.real(record["MEMORY"])
    return bool(settings.get("flat")) or any(
        not os.path.basename(folder).startswith(".")
        and not _same(linkedpath.real(folder), memory) for folder in folders)


# --- places ------------------------------------------------------------------
def _same(path, other):
    """Do both name one file or folder? No link is followed here."""
    if os.path.normcase(path) == os.path.normcase(other):
        return True
    try:
        return os.path.samestat(os.lstat(path), os.lstat(other))
    except OSError:
        return False


def _inside(path, folder):
    """Is `path`, whose links are resolved already, `folder` or something below it?

    Asked of the system on every step: on a Mac and on Windows one folder can be
    written in capital or in small letters.
    """
    while True:
        if _same(path, folder):
            return True
        above = os.path.dirname(path)
        if above == path:
            return False
        path = above


def _only_said(typed):
    return {kind: word for kind, word in (typed or {}).items() if word}


class _Question:
    """One call of may_use: the record, and what the checks ask more than once."""

    def __init__(self, record, for_writing, typed):
        self.record, self.for_writing, self.typed = record, for_writing, typed

    @functools.cached_property
    def settings(self):
        """{} if there are none, None if they cannot be used."""
        try:
            return mysettings.load() or {}
        except mysettings.Unusable:
            return None

    @functools.cached_property
    def alone(self):
        """One team and no other memory: there is nothing that a text could reach."""
        return not others(self.record, self.settings)

    def label(self):
        """What the session's team is called on the command line today: a line that a
        refusal suggests has to work. The record's own word if the settings do not say.
        """
        for team in mysettings.teams(self.settings or {}):
            if team.id == self.record["TEAM_ID"]:
                return mysettings.short_name(self.settings, team)
        return self.record["TEAM"]

    # --- 2
    def lives(self):
        """False: that session has ended, and this is a plain terminal."""
        state = startrecord.alive(self.record)
        if state == startrecord.ENDED:
            if self.alone or "team" in self.typed:
                return False
            raise Refused("ended", near={"--team": self.label(), "--repo": None})
        if state == startrecord.ELSEWHERE and not self.alone:
            raise Refused("elsewhere")
        return True

    # --- 4
    def chats_fit(self):
        for program, variable in CHATS:
            number = os.environ.get(variable, "").strip(startrecord.SPACE)
            if not number:
                continue
            known = startrecord.chat(number)
            if known and known["TEAM_ID"] != self.record["TEAM_ID"]:
                raise Refused("other chat", chat=number)
            if program == "codex" and self.record["HARNESS"] == "codex":
                self._note_codex(number, known)
            elif not known and self.for_writing:
                raise Refused("no hook", program=program)

    def _note_codex(self, number, known):
        """Codex has no hook of ours, so the first command of a chat notes it. With
        another memory only a chat that began in this session: nobody knows the team
        of an older one.
        """
        if known and known.get("START") == self.record["ID"]:
            return
        if not known and not self.alone:
            began = startrecord.chat_began(number)
            if began is None or began < self.record.written:
                raise Refused("other chat", chat=number)
        try:
            startrecord.note_chat(number, self.record)
        except OSError as exc:  # its sandbox lets nobody write there
            if self.for_writing and not known:
                raise Refused("chat not noted", chat=number,
                              reason=exc.strerror or str(exc)) from None

    # --- 5 and 6
    def variables_fit(self):
        given = startrecord.handover(self.record)
        for name in _FOLDERS + _WORDS:
            value = os.environ.get(name, "").strip(startrecord.SPACE)
            if not value:
                continue
            wanted = given.get(name, "")
            same = value == wanted or (name in _FOLDERS and mysettings.same_folder(
                os.path.expanduser(value), wanted))
            if not same:
                raise Refused("variable inside", name=name, value=value)
        for kind, name in CHOICES:
            value = os.environ.get(name, "").strip(startrecord.SPACE)
            if value and not self.is_mine(kind, value):
                raise Refused("variable inside", name=name, value=value)

    def typed_fits(self):
        wrong = {kind: word for kind, word in self.typed.items()
                 if not self.is_mine(kind, word)}
        if wrong:
            raise Refused(
                "locked", lock=saystart.locked_to(self.label(), self.record["HARNESS"]),
                asked=saystart.asked_for(wrong, self.alone), elsewhere={},
                line=[say.place("memfor")] + [word for kind, value in self.typed.items()
                               for word in ("--" + kind, value)])

    def is_mine(self, kind, word):
        """Does this word choose what the session has already?

        A team is looked up in the settings and compared by its id. A name that the
        settings do not know, or know no more, is the label of the record. One that two
        teams have is not mine: whoever typed it may mean the other.
        """
        if kind != "team":
            return word == self.record["HARNESS" if kind == "harness" else "REPO_NAME"]
        found = mysettings.ids_called(self.settings or {}, word)
        if found:
            return found == {self.record["TEAM_ID"]}
        repo, name = mysettings.split_name(word)
        return name == self.record["TEAM"] and repo in (None, self.record["REPO_NAME"])

    # --- 7
    def engine_fits(self):
        if not _same(linkedpath.real(paths.REPO_ROOT),
                     linkedpath.real(self.record["ENGINE"])):
            raise Refused("other engine", engine=self.record["ENGINE"])

    # --- 8
    def place_fits(self, folder, source):
        if folder is not None and not self.in_my_memory(linkedpath.real(folder)):
            raise Refused("other memory", path=folder)
        if source is None:
            return
        if not self.fits_as_source(linkedpath.real(source)):
            raise Refused("other memory", path=source)

    def in_my_memory(self, place):
        return any(_inside(place, mine) for mine in self.my_places())

    def my_places(self):
        """My team's folder, what all teams share, and the member list. The last two are
        looked for where they have to lie: a link there leads out.
        """
        repo = linkedpath.real(self.record["REPO"])
        return [linkedpath.real(self.record["MEMORY"]),
                os.path.join(repo, orgkeys.ORG_SHARED_DIR),
                os.path.join(repo, *orgkeys.ORG_REGISTRY_REL.split("/"))]

    def fits_as_source(self, place):
        """False in another memory. A place lies in the nearest memory above it, so one
        inside mine is another one, and mine may lie inside another one. Those in the
        settings count also if their marks are gone, or cannot be seen. A folder that
        only holds a memory further down is none: who reads all below it asks for each
        file.
        """
        settings = self.settings or {}
        known = [linkedpath.real(folder) for folder in
                 mysettings.roots(settings) + [settings.get("flat")] if folder]
        while True:
            if any(_same(place, mine) for mine in self.my_places()):
                return True
            if any(os.path.lexists(os.path.join(place, mark)) for mark in _MARKS) \
                    or any(_same(place, other) for other in known):
                return False
            above = os.path.dirname(place)
            if above == place:
                return True
            place = above


_EXPORTS = [
    "MEMORY_LOCK",
    "MemoryLock",
    "memory_lock",
    "may_use",
    "bound",
    "not_lost",
    "may_start",
    "name_today",
    "still_may_write",
    "others",
]

__all__ = list(_EXPORTS)
