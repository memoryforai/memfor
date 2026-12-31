"""agentware_lib.core.startrecord — what one start has decided, for all that it starts (layer: core).

Owns: the start record `~/.memfor/starts/<id>.env`: write(), read(), current(),
records(), clean_up(), forget(), and handover(), the variables that a start hands to its
harness; `<id>.live-<number>-<start time>`, one empty file for each harness process of
a session (add_living); alive(), is that session mine; the chat files `~/.memfor/chats/<number>` (chat, note_chat);
has_parent(), does this program belong to a living session that it cannot name;
Refused, what every check raises. It offers may_use().
Does NOT own: the checks behind may_use (core.mayuse); which team a start takes; how
processes are listed (core.livingprocs); the sentences (core.saystart).
Layer deps: core -> core only (livingprocs, paths, say, saystart, wholefile;
mayuse inside a function).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A start decides once: team, harness, memory. Everything in its session reads this
one file and asks for no default again; shell programs read it with `scripts/aw-record`,
which has to change with this module. The file is written whole and never changed
afterwards. Whoever reads it takes it completely or not at all: a record that is
half, somebody else's or planted is a refusal, never "there is none".
"""

import collections
import os
import re
import secrets
import stat
import sys
import time
import uuid

import agentware_lib.core.livingprocs as livingprocs
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.wholefile as wholefile

#: Raised when a reader of today would misunderstand a record of tomorrow.
FORMAT = 1
#: In a session it holds the full path of the record.
VARIABLE = "MEMFOR_START"

#: What a start has to say, in the order of the file.
GIVEN = ("KIND", "ROLE", "TEAM_ID", "TEAM", "REPO_NAME", "REPO", "MEMORY", "ME",
         "HARNESS", "PROGRAM", "ENGINE", "PROJECT", "SWITCHES", "WHY", "PARENT")
#: What write() finds out by itself.
FOUND = ("MACHINE", "NS", "PID", "BEGAN", "GIT_PATH")
#: These may be empty: no project, no start above, no list of its own, …
MAY_BE_EMPTY = ("PROGRAM", "PROJECT", "SWITCHES", "PARENT", "NS", "GIT_PATH")
ONE_OF = {"KIND": ("chat", "run", "job"), "ROLE": ("work", "plan"),
          "HARNESS": ("claude", "codex"),
          "WHY": ("chat", "typed", "variable", "project", "default", "only")}
#: Only for a run: its plan, and one local folder for each target.
_OF_A_RUN = re.compile(r"PLAN|FOLDER_\d+")

#: From the calling shell, for git alone (`ops.gitenv` hands on these and five more). The
#: two of Linux lead to the password store of the desktop, where a login may lie.
GIT_PASS = ("SSH_AUTH_SOCK", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
            "http_proxy", "https_proxy", "all_proxy", "no_proxy")
GIT_PASS_LINUX = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")

MINE, UNKNOWN, ENDED, ELSEWHERE = "mine", "unknown", "ended", "elsewhere"

#: So long the record of a session that has ended stays.
KEEP_DAYS = 60

#: Bytes, not the signs of a language, so that `scripts/aw-record` can do the same:
#: what no value may hold, and what does not count around one. U+0085 and U+00A0 are
#: neither; they can stand in the name of a folder.
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
SPACE = " \t\n\r\v\f"
#: The day (UTC) and 12 random characters. It is the name of the record, and that of the
#: line of a run in `fleet/` (ops.fleet.fleetshard).
ID_SHAPE = r"[0-9]{6}-[0-9a-f]{12}"
_ID = re.compile(ID_SHAPE)
#: Both programs number their chats with a UUID. The number becomes the name of a
#: file, so nothing else is taken.
_CHAT_NUMBER = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{7,99}")
_LIVE = re.compile(r"(%s)\.live-([0-9]+)-([0-9]+)" % _ID.pattern)


class Refused(Exception):
    """memfor does not do it, and the command ends with `code`. The one refusal of every
    part that asks about a session or a team. `situation` names the sentence
    (core.saystart).

    `doing` is what was asked for, a word of saystart: START, RUN, READ, SAVE, ASK
    or TOOL.
    The parts may be completed until the sentence is printed. One of them is `line`, the
    words as typed; without it a suggested line names our own memfor.
    """

    code = 125

    def __init__(self, situation, **parts):
        super().__init__(situation)
        self.situation, self.parts, self.doing = situation, parts, saystart.READ

    def __str__(self):
        return saystart.refused(self.situation, self.doing, **dict(
            {"line": (say.place("memfor"),)}, **self.parts))


def _no_start(situation, **parts):
    refused = Refused(situation, **parts)
    refused.doing = saystart.START
    return refused


class Record(dict):
    """The lines of one record as {name: text}, with its `path` and the time at which
    it was written (`written`, seconds since 1970).
    """

    def __init__(self, lines, path, written):
        super().__init__(lines)
        self.path, self.written = path, written

    def beside(self, ending):
        """The path of another file of the same start: `<id>.claude.json`, …"""
        return self.path[:-len(".env")] + ending


# --- places ------------------------------------------------------------------
home = paths.memfor_home


def starts():
    return os.path.join(home(), "starts")


def chats():
    return os.path.join(home(), "chats")


# --- lines -------------------------------------------------------------------
def _text(lines):
    """{name: value} as the bytes of a file, one line each. A value with a line break
    would add a line of its own, so it is refused.
    """
    for name, value in lines.items():
        if _CONTROL.search(value):
            shown = "not shown" if name.startswith("GIT_") else value  # maybe a password
            raise _no_start("bad value", field=name, value=shown)
    return os.fsencode("".join("%s=%s\n" % line for line in lines.items()))


def _lines(data):
    """The other way round. ValueError for a line that is cut off, has no name, holds a
    control sign, or stands there twice. Names of folders come back sign for sign.
    """
    text = os.fsdecode(data)
    if not text.endswith("\n"):
        raise ValueError("cut off")
    if _CONTROL.search(text.replace("\n", "")):
        raise ValueError("a sign that nobody writes")
    pairs = [line.partition("=") for line in text[:-1].split("\n")]
    lines = {name: value for name, _, value in pairs}
    if len(lines) != len(pairs) or not all(name and sign for name, sign, _ in pairs):
        raise ValueError("a line that is not ours")
    return lines


# --- the record --------------------------------------------------------------
def new_id():
    return time.strftime("%y%m%d-", time.gmtime()) + secrets.token_hex(6)


def write(given, pid=None, environ=None):
    """Write the record of a new start and return it. It is never changed again.

    `given` holds the names of GIVEN; ENGINE is this engine if it is missing, and
    names that may be empty can be left out. `pid` is the process of the harness: this
    one, unless the harness is already another. `environ` is the calling shell.
    """
    environ = os.environ if environ is None else environ
    pid = os.getpid() if pid is None else pid
    number = new_id()
    given = dict({"ENGINE": paths.REPO_ROOT}, **given)
    lines = {"FORMAT": str(FORMAT), "ID": number}
    lines.update((name, given.pop(name, "")) for name in GIVEN)
    table = livingprocs.processes() or {}
    computer = livingprocs.computer(home(), make=True)
    if not computer:  # without it nobody could tell later whether the session is of here
        raise _no_start("no record", reason="this computer does not say which one it is. "
                                            "Try it once more")
    lines.update(
        MACHINE=computer, NS=livingprocs.namespace() or "",
        PID=str(pid), BEGAN=str((pid in table and table[pid].began) or 0),
        GIT_PATH=environ.get("PATH", ""))
    names = GIT_PASS + (GIT_PASS_LINUX if sys.platform.startswith("linux") else ())
    lines.update(("GIT_PASS_" + n, environ[n]) for n in names if environ.get(n))
    if lines["KIND"] == "run":
        lines.update((n, given.pop(n)) for n in sorted(given) if _OF_A_RUN.fullmatch(n))
    wrong = sorted(given) + _faults(lines)
    if wrong:  # the calling program is at fault, not the person
        raise ValueError("no start record with this: %s" % ", ".join(wrong))
    lines["END"] = "1"
    data = _text(lines)
    folder = starts()
    os.makedirs(home(), mode=0o700, exist_ok=True)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    path = os.path.join(folder, number + ".env")
    wholefile.write_whole(path, data, 0o600)
    record = Record(lines, path, os.stat(path).st_mtime)
    add_living(record, pid, int(lines["BEGAN"]))
    return record


def _faults(lines):
    """The names whose values cannot be right."""
    missing = [n for n in GIVEN + FOUND
               if not lines.get(n) and (n not in MAY_BE_EMPTY or n not in lines)]
    strange = [n for n, words in ONE_OF.items() if lines.get(n) and lines[n] not in words]
    strange += [n for n in ("PID", "BEGAN")
                if lines.get(n) and not re.fullmatch("[0-9]+", lines[n])]
    return missing + strange


def current():
    """The record of the session in which this program runs, or None if none is named."""
    path = os.environ.get(VARIABLE, "").strip(SPACE)
    return read(path) if path else None


def read(path):
    """The record at `path`, whole, mine and in my own folder. Else Refused."""
    folder, name = os.path.split(path)
    number, ending = os.path.splitext(name)
    if ending != ".env" or not _ID.fullmatch(number) or not _is_starts(folder):
        raise Refused("lost start", path=path)
    data, written = _own_file(path)
    newer = re.match(rb"FORMAT=([0-9]{1,9})\n", data)
    if newer and int(newer.group(1)) > FORMAT:
        raise Refused("newer record", path=path)
    try:
        lines = _lines(data)
    except ValueError:
        raise Refused("lost start", path=path) from None
    if (list(lines)[0] != "FORMAT" or lines["FORMAT"] != str(FORMAT)
            or lines.get("ID") != number or list(lines.items())[-1] != ("END", "1")
            or _faults(lines)):
        raise Refused("lost start", path=path)
    return Record(lines, path, written)


def _own_file(path):
    """(bytes, time) of a file that is mine and that nobody else can read or change."""
    try:
        # A link could lead to a file that another program changes, and a pipe in
        # this place would wait for ever.
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as f:
            about = os.fstat(f.fileno())
            if not _private(about):
                raise Refused("lost start", path=path)
            return f.read(), about.st_mtime
    except OSError:
        raise Refused("lost start", path=path) from None


def _is_starts(folder):
    """Is it my own folder `starts`, into which nobody else can put a file?"""
    try:
        if not os.path.samefile(folder, starts()):
            return False
        about = os.stat(folder)
    except OSError:
        return False
    return not hasattr(os, "getuid") or (
        about.st_uid == os.getuid() and not about.st_mode & 0o022)


def _private(about):
    """Mine, and readable for nobody else. Windows has neither in this form; there the
    folder of the person is closed to others.
    """
    return not hasattr(os, "getuid") or (
        about.st_uid == os.getuid() and stat.S_IMODE(about.st_mode) == 0o600)


def handover(record):
    """The variables that a start hands to its harness. Engine parts that do not know
    the record find their memory by them, and may_use compares with them.
    """
    given = {VARIABLE: record.path,
             "AGENTWARE_KNOWLEDGE_DIR": record["MEMORY"],
             "AGENTWARE_ORG_ROOT": record["REPO"],
             "AGENTWARE_TEAM": os.path.basename(record["MEMORY"]),
             "AGENTWARE_USER_HANDLE": record["ME"],
             "AGENTWARE_CLI": record["HARNESS"]}
    if record["SWITCHES"]:
        given["AGENTWARE_CONFIG_HOME"] = record["SWITCHES"]
    return given


def records():
    """Every record that can be read."""
    try:
        names = sorted(os.listdir(starts()))
    except OSError:
        return []
    out = []
    for name in names:
        if name.endswith(".env"):
            try:
                out.append(read(os.path.join(starts(), name)))
            except Refused:  # not mine to judge: a newer memfor's, or broken
                pass
    return out


def clean_up(now=None):
    """Delete what is left of sessions that ended, 60 days after their start: their
    records and what lies beside them. Chat files stay. Returns the ids.
    """
    before = (time.time() if now is None else now) - KEEP_DAYS * 24 * 3600
    sight, gone = look(), []
    for record in records():
        if record.written >= before or alive(record, sight) != ENDED:
            continue
        if forget(record):
            gone.append(record["ID"])
    return gone


def forget(record):
    """Delete a record and what lies beside it. False if something could not go."""
    # The record goes last: after a cut the next clean-up finds the rest by it.
    ending = record["ID"] + ".env"
    try:
        beside = [n for n in os.listdir(starts()) if n.startswith(record["ID"] + ".")]
        for name in sorted(beside, key=lambda n: n == ending):
            os.unlink(os.path.join(starts(), name))
    except OSError:
        return False
    return True


# --- is that session mine ----------------------------------------------------
Sight = collections.namedtuple("Sight", "computer namespace processes")


def look():
    """What alive() needs to know about this computer now; one look serves many."""
    return Sight(livingprocs.computer(home()), livingprocs.namespace(),
                 livingprocs.processes())


def add_living(record, pid, began):
    """Note one more harness process of this session: an empty file whose name says all.

    Not a line in one file: Windows appends in two steps, looks for the end and then
    writes, so of twenty at once some wrote over the others, and a session that lives
    looked ended. With a file for each process nobody shares anything, and a name is
    never half there.
    """
    os.close(os.open(record.beside(".live-%d-%d" % (pid, began or 0)),
                     os.O_WRONLY | os.O_CREAT, 0o600))


def living(record):
    """{(number, start time)} of the harness processes that are noted, living or not."""
    noted = {(int(record["PID"]), int(record["BEGAN"]))}
    try:
        names = os.listdir(starts())
    except OSError:
        return noted
    of_mine = re.compile(re.escape(record["ID"]) + r"\.live-([0-9]+)-([0-9]+)")
    return noted | {(int(m.group(1)), int(m.group(2)))
                    for m in map(of_mine.fullmatch, names) if m}


def alive(record, sight=None):
    """Is this session still there, and is it the one in which I run?

    MINE; UNKNOWN: a sandbox hides the processes; ENDED; ELSEWHERE: it lives, but I am
    none of its children. A start time that cannot be read is no sign of an end.
    """
    sight = look() if sight is None else sight
    if sight.computer and sight.computer != record["MACHINE"]:
        return ENDED  # a home folder that was copied
    if sight.namespace != record["NS"]:
        return UNKNOWN
    table = sight.processes
    if table is None:
        return UNKNOWN
    noted = living(record)
    if any((p.pid, p.began) in noted for p in livingprocs.lineage(table)):
        return MINE
    here = [(table[pid].began, began) for pid, began in noted if pid in table]
    if any(began and now == began for now, began in here):
        return ELSEWHERE
    return UNKNOWN if any(not now or not began for now, began in here) else ENDED


def any_start_alive():
    """A chat or a run of mine that is still there, in whatever team, or None: what must not
    get another engine while it works. One of which nobody can say that it has ended
    counts. A job does not: it is this night itself, and it waits for what it starts."""
    sight = look()
    return next((record for record in records()
                 if record["KIND"] != "job" and alive(record, sight) != ENDED), None)


def living_run(memory):
    """The record of a run that works in this memory now, or None."""
    here = os.path.realpath(memory)
    of_it = [record for record in records()
             if record["KIND"] == "run" and os.path.realpath(record["MEMORY"]) == here]
    sight = look() if of_it else None
    return next((record for record in of_it
                 if alive(record, sight) in (MINE, ELSEWHERE)), None)


def has_parent():
    """Does this program run below a living session, whatever its variables say?

    For a program that names no record: somebody has taken MEMFOR_START away. False too
    where the processes cannot be seen, so this alone is no wall.
    """
    try:
        found = [m for m in map(_LIVE.fullmatch, os.listdir(starts())) if m]
    except OSError:
        return False
    if not found:
        return False
    sight = look()
    above = {(p.pid, p.began) for p in livingprocs.lineage(sight.processes or {})}
    for number in {m.group(1) for m in found
                   if (int(m.group(2)), int(m.group(3))) in above}:
        try:
            record = read(os.path.join(starts(), number + ".env"))
        except Refused:  # it lives, and its record is broken or gone
            return True
        if alive(record, sight) == MINE:
            return True
    return False


# --- chats -------------------------------------------------------------------
def chat(number):
    """{START, TEAM_ID, HARNESS, PROJECT, …} of a chat, None if it has no file.

    Refused if this is no number of a chat, or if its file cannot be read: whose chat
    it is, nobody knows then.
    """
    path = _chat_path(number)
    try:
        with open(path, "rb") as f:
            lines = _lines(f.read())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise Refused("other chat", chat=number) from None
    if not lines.get("TEAM_ID"):
        raise Refused("other chat", chat=number)
    return lines


def has_file(number):
    """Has a session of memfor noted this chat? Never a refusal: without a record a
    strange number is only a number that some other program has set."""
    return bool(_CHAT_NUMBER.fullmatch(number)) and os.path.lexists(_chat_path(number))


def _chat_path(number):
    if not _CHAT_NUMBER.fullmatch(number):
        raise Refused("other chat", chat=number)
    return os.path.join(chats(), number)


def note_chat(number, record):
    """Note that this chat goes on in this session. Its team never changes: a chat of
    another one is refused. Lines that a later memfor has added stay.
    """
    lines = chat(number) or {"START": "", "TEAM_ID": record["TEAM_ID"]}
    if lines["TEAM_ID"] != record["TEAM_ID"]:
        raise Refused("other chat", chat=number)
    lines.update(START=record["ID"], HARNESS=record["HARNESS"], PROJECT=record["PROJECT"])
    data = _text(lines)
    os.makedirs(home(), mode=0o700, exist_ok=True)
    os.makedirs(chats(), mode=0o700, exist_ok=True)
    wholefile.write_whole(_chat_path(number), data, 0o600)
    return lines


def chat_began(number):
    """When this chat began, seconds since 1970; None if its number does not say it.
    Codex counts its chats with UUIDs of version 7, which begin with the time.
    """
    try:
        known = uuid.UUID(number)
    except ValueError:
        return None
    return (known.int >> 80) / 1000 if known.version == 7 else None


# --- the one question --------------------------------------------------------
def may_use(folder, for_writing, **asked):
    """core.mayuse.may_use: may this program use this folder? It stands in a file of its
    own for its length, and is offered here, where the other parts look for it.
    """
    import agentware_lib.core.mayuse as mayuse  # it imports this module
    return mayuse.may_use(folder, for_writing, **asked)


_EXPORTS = [
    "FORMAT",
    "VARIABLE",
    "ID_SHAPE",
    "new_id",
    "GIT_PASS",
    "GIT_PASS_LINUX",
    "MINE",
    "UNKNOWN",
    "ENDED",
    "ELSEWHERE",
    "Refused",
    "Record",
    "home",
    "write",
    "read",
    "current",
    "records",
    "clean_up",
    "forget",
    "handover",
    "look",
    "add_living",
    "living",
    "alive",
    "any_start_alive",
    "living_run",
    "has_parent",
    "chat",
    "has_file",
    "note_chat",
    "chat_began",
    "may_use",
]

__all__ = list(_EXPORTS)
