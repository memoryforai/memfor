"""agentware_lib.ops.metrics.usageswitch — may memfor count its own use, and where (layer: ops).

Owns: the two switches (MAIN_SWITCH, which is ours and shipped OFF, and the choice
of the person), counting(), what the sending asks for (sending(), trial_server()), the
folder `usage/` beside config.env with its lock and whether it is ours (trouble()), its
`state.json` (since when, for which folder of settings (place()), a random key, of each memory
the path and a random id, and the days with a no: add_pause()), and reading and writing its
`sent.json`.
Does NOT own: whether the person is still to be asked, what a yes and a no do, and deleting
(the sibling usageconsent); which
command counts as what, and writing the lines of a day (the sibling usagecount, which
imports this module and never the other way round); what stands in sent.json and when
something is sent (the sibling usagedue); the option
`config --set-usage-metrics` (agentware_lib.features.configcmd); the writer of
config.env (agentware_lib.core.config); the token report and logs/metrics.jsonl
(the siblings metricspricing, metricsaggregate, metricsemit).
Layer deps: ops -> core (config, filelock, wholefile), DOWNWARD; no sibling import.
Fan-in: 8 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It counts only if the main switch is on AND the person said yes AND
AGENTWARE_METRICS_EMIT is not 0. Not asked yet is not a yes.

A YES NEEDS ITS PROOF. The word in config.env can stand there by accident, come back when two
programs write the file, or be impossible to take out. So it counts only together with a valid
state.json, and only usageconsent.switch_on() makes that file: for the question and for
`config --set-usage-metrics on`. A no deletes it. No event ever makes it. It counts only in the
folder of settings in which it was made: a copy of the home folder is another computer, or
another person, and nobody there has said yes.

The switches are read from the environment and from the person's own config.env,
never through `config._read_config_key`: that one also reads the config.env of the
checkout, and a file in a project must not switch the counting on for somebody.
A project can set variables for the programs that Claude Code starts there, so a variable can
only say no. A no anywhere in the person's file holds, whatever else says yes.
Sending is stricter: only the file ~/.agentware/config.env can allow it, and never another
folder for the settings (AGENTWARE_CONFIG_HOME).

Everything in the folder is written under one lock with a short wait. Who gets no
lock drops the line: the command of the person goes first.
"""

import contextlib
import datetime
import errno
import json
import os
import re
import stat
import time
import uuid

import agentware_lib.core.config as config
import agentware_lib.core.filelock as filelock
import agentware_lib.core.wholefile as wholefile

try:
    import fcntl as _locks
    _LOCK_NOW = _locks.LOCK_EX | _locks.LOCK_NB
except ImportError:  # Windows
    _locks = None
    import msvcrt as _msvcrt

#: Off for everybody until the numbers have a use. For our own trials:
#: AGENTWARE_USAGE_GATE=1 in the environment or in the person's config.env.
MAIN_SWITCH = False

GATE_KEY = "AGENTWARE_USAGE_GATE"
CHOICE_KEY = "AGENTWARE_USAGE_METRICS"
EMIT_KEY = "AGENTWARE_METRICS_EMIT"
#: Where the messages of a trial go; never read from the environment.
SERVER_KEY = "AGENTWARE_USAGE_SERVER"

YES, NO, NOT_ASKED = "yes", "no", "not-asked"

#: How long an event waits for the lock, and how long deleting does.
LOCK_SECONDS = 0.2
CLEAR_SECONDS = 5
_LOCK_POLL_SECONDS = 0.01

#: "Somebody else has it": the lock itself, and on Windows a file that is being
#: deleted at this moment. FileNotFoundError: the folder was deleted under us.
_BUSY = {errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK, errno.ENOENT}
if os.name == "nt":
    _BUSY.add(errno.EACCES)

#: The field of sent.json that says: the server wants nothing more from here.
STOP = "stop"

_LOCK_NAME = ".lock"
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}\.jsonl")
#: The last one is the side file of core.wholefile: it stays if a write is killed.
_NUMBERS = re.compile(_DAY.pattern + r"|(state|sent)\.json|\.tmp-[0-9a-f]{8}")
#: How each file begins that memfor wrote, with a 0 for each hexadecimal digit: a line of a day
#: (the sibling usagecount), and the state and what was sent.
_ID = b"00000000-0000-0000-0000-000000000000"
_DAY_BEGINS = (b'{"t": "',)
_FILE_BEGINS = (b'{"folder": 0', b'{"id": "%s", "key": "' % _ID, b'{"key": "' + b"0" * 64,
                b'{"since": "0000-00-00T', b'{"days": {"%s": {' % _ID, b'{"days": {}',
                b'{"next": "0000-00-00T', b'{"stop": ', b"{}")
#: Every field of these two, and the most that is read to see whose a file is.
_FIELDS = {"folder", "id", "key", "memories", "off", "since", "days", "next", STOP}
_MOST_BYTES = 10 ** 6

#: `NAME = value`. PowerShell's `>>` adds text with a zero after each letter, and an editor can
#: put a mark in front: a no that was typed that way is a no.
_SETTING = re.compile(r"[\s\ufeff\ufffd]*(?:export\s+)?(\w+)\s*=(.*)")
_COMMENT = re.compile(r"(?:^|[\s\ufeff\ufffd])#.*|^[\s\ufeff\ufffd]*(?:;|//).*")
#: So many days with a no are kept, more than any day is waited for.
_PAUSES = 60


# --- the switches ------------------------------------------------------------
def _value_in(line, key):
    """What this line of config.env says about `key`, or None if it is about something else.

    A no is one in the words of another program too: `set NAME=no`, `$env:NAME="no"`,
    `NAME: no`. Any other line that names the key is `?`: not understood, so at least no yes.
    Only in the value of another setting it is a word like any other.
    """
    text = _COMMENT.sub("", line)
    named = re.search(r"(?i)(?<!\w)%s(?!\w)(.*)" % key, text)
    value = named[1].strip(" \t\r\n:=,;()\"'") if named else ""
    if _word(value) == NO:
        return value
    found = _SETTING.match(line)
    if found and found[1] == key:
        return found[2].strip().strip('"').strip("'")
    return "?" if named and "=" not in re.split("[;&|]", text[:named.start()])[-1] else None


def _file_settings(key):
    """Every value that `key` has in the person's own config.env, in the order of its lines."""
    if not os.path.isabs(config.HOME_CONFIG):
        return []  # without a home folder it would be a file of the project
    try:
        with open(config.HOME_CONFIG, encoding="utf-8", errors="replace") as f:
            values = [_value_in(line.replace("\0", ""), key) for line in f]
    except OSError:
        return []
    return [value for value in values if value is not None]


def _file_setting(key):
    """The value of `key` in the person's own config.env, '' if two lines do not agree."""
    values = set(_file_settings(key))
    return values.pop() if len(values) == 1 else ""


def _variable(key):
    return (os.environ.get(key) or "").strip()


def _word(raw):
    """yes, no, or not-asked for everything that is neither."""
    return {"1": YES, "0": NO}.get(config._parse_autocommit_strict(raw), NOT_ASKED)


def gate_open():
    """The main switch."""
    return MAIN_SWITCH or (_variable(GATE_KEY) or _file_setting(GATE_KEY)) == "1"


def own_choice():
    """What stands in the person's own file: a no wherever it stands, a yes if every line
    about it says so, else not-asked."""
    words = {_word(value) for value in _file_settings(CHOICE_KEY)}
    if NO in words:
        return NO
    return YES if words == {YES} else NOT_ASKED


def choice():
    """What the person chose: yes, no or not-asked. A yes only with its proof. The environment
    can say no and never yes; a slip in it is no yes either."""
    given, own = _variable(CHOICE_KEY), own_choice()
    if NO in (own, _word(given)):
        return NO
    if own != YES or (given and _word(given) != YES) or saved_state() is None:
        return NOT_ASKED
    return YES


def _all_metrics_off():
    """AGENTWARE_METRICS_EMIT=0, as a variable or in the person's own file."""
    return NO in map(_word, [_variable(EMIT_KEY)] + _file_settings(EMIT_KEY))


def counting():
    """Is anything counted on this computer now?"""
    return gate_open() and choice() == YES and not _all_metrics_off()


def _home_config():
    return os.path.join(os.path.expanduser("~"), ".agentware", "config.env")


def own_file():
    """Is the settings file the one in the home folder of the person?"""
    return os.path.isabs(config.HOME_CONFIG) and (
        os.path.normcase(os.path.abspath(config.HOME_CONFIG))
        == os.path.normcase(os.path.abspath(_home_config())))


def _own_gate():
    return own_file() and _file_setting(GATE_KEY) == "1"


def sending():
    """May anything leave this computer now? The settings have to be the person's own file,
    and the server must not have said that it wants nothing more."""
    return (counting() and own_file() and (MAIN_SWITCH or _own_gate())
            and not _stopped())


def trial_server():
    """The address of a trial, else ''. Only from the person's own file, and only while
    the main switch is opened in the same file. The sender checks its form."""
    return _file_setting(SERVER_KEY) if _own_gate() else ""


# --- the folder and its lock -------------------------------------------------
def folder():
    """Beside config.env and never in a memory, so git never sees it."""
    return os.path.join(os.path.dirname(config.HOME_CONFIG), "usage")


def place():
    """The number that the file system gives the folder of the settings. The folder keeps it, also
    under a new name, and a copy gets another one. It never leaves the computer."""
    return os.stat(os.path.dirname(config.HOME_CONFIG)).st_ino


def _state_path():
    return os.path.join(folder(), "state.json")


def _is_link(path):
    """A symbolic link, or a junction of Windows, which `islink` does not see."""
    try:
        found = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(found.st_mode) or (
        getattr(found, "st_reparse_tag", 0)
        == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1))


def _shape(text):
    return re.sub(rb"[0-9a-f]", b"0", text)


def _has_ours(path, beginnings):
    """Does this file begin like one of ours? None if nothing says no and nothing yes: a power
    cut emptied it or filled it with zeros. In a whole one each field has to be ours too, and
    then it does not matter how an editor saved it."""
    with open(path, "rb") as f:
        text = f.read(_MOST_BYTES).strip(b"\0")
    try:
        whole = json.loads(text.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        whole = None
    if isinstance(whole, dict) and beginnings is _FILE_BEGINS:
        if not _FIELDS.issuperset(whole):
            return False
        text = json.dumps(whole, sort_keys=True).encode()
    text = _shape(text[:150])
    # As far as both go: it can have been cut.
    return any(text[:len(one)] == one[:len(text)]
               for one in map(_shape, beginnings)) if text else None


def _made_by_us():
    """Is everything in the folder ours? A valid state says so. Without one: every name is one
    of ours, our lock file is there and empty, and every file begins like one of ours. A state
    with damage at its beginning needs a line of a day beside it that is ours."""
    try:
        names = os.listdir(folder())
        if not names or _load_state() is not None:
            return True
        if _LOCK_NAME not in names or not all(
                name == _LOCK_NAME or _NUMBERS.fullmatch(name) for name in names):
            return False
        paths = set(day_files())
        days = [_has_ours(path, _DAY_BEGINS) for path in paths]
        others = [_has_ours(path, _FILE_BEGINS) for path in _files(_NUMBERS)
                  if path not in paths]
        return (os.path.getsize(os.path.join(folder(), _LOCK_NAME)) == 0
                and False not in days and (True in days or False not in others))
    except FileNotFoundError:
        return True
    except OSError:
        return False


def trouble():
    """Why nothing may be written or deleted in the folder, as a sentence, else ''."""
    if not os.path.isabs(config.HOME_CONFIG):
        return "The folder of your settings has no full path: %s." % config.HOME_CONFIG
    if _is_link(folder()):
        return "%s is a link, and memfor does not follow it." % folder()
    if not _made_by_us():
        return "%s was not made by memfor, so nothing in it is touched." % folder()
    return ""


def _lock_now(fd):
    """Take the lock of `fd`; OSError if it is held."""
    if _locks is not None:
        _locks.flock(fd, _LOCK_NOW)
    else:
        os.lseek(fd, 0, os.SEEK_SET)
        _msvcrt.locking(fd, _msvcrt.LK_NBLCK, 1)


def _try_lock(make):
    """An open lock file whose lock is ours. OSError if that is not possible now."""
    path = os.path.join(folder(), _LOCK_NAME)
    make = make or os.path.exists(_state_path())  # somebody deleted only the lock file
    fd = os.open(path, os.O_RDWR | (os.O_CREAT if make else 0), 0o600)
    try:
        _lock_now(fd)
        # Switching off may have deleted the file between the two lines above; a
        # lock on a deleted file protects nothing. Windows deletes no open file.
        if os.name != "nt" and not os.path.samestat(os.fstat(fd), os.stat(path)):
            raise FileNotFoundError(errno.ENOENT, "the lock file is a new one")
        return fd
    except OSError:
        os.close(fd)
        raise


def _take(seconds, make):
    """The lock file, or None after `seconds`. Never raises OSError."""
    until = time.monotonic() + seconds
    while True:
        try:
            if make:
                os.makedirs(folder(), 0o700, exist_ok=True)
            if _is_link(folder()):
                return None  # it leads to a place that is not ours
            return _try_lock(make)
        except OSError as exc:
            gone = exc.errno == errno.ENOENT and not make  # nobody has it: do not wait
            if gone or exc.errno not in _BUSY or time.monotonic() >= until:
                return None
        time.sleep(_LOCK_POLL_SECONDS)


@contextlib.contextmanager
def held(seconds=None, make=False):
    """The lock of the folder for a `with` block; gives False if it is not ours.

    Only usageconsent.switch_on() may `make` the folder: who comes after a no must not bring
    it back.
    """
    fd = _take(LOCK_SECONDS if seconds is None else seconds, make)
    try:
        yield fd is not None
    finally:
        if fd is not None:
            if _locks is None:
                os.lseek(fd, 0, os.SEEK_SET)
                _msvcrt.locking(fd, _msvcrt.LK_UNLCK, 1)
            os.close(fd)  # this gives the lock back on macOS and Linux


# --- the state ---------------------------------------------------------------
def _are_days(found):
    return isinstance(found, list) and all(isinstance(day, str) for day in found)


def _is_state(saved):
    try:
        datetime.datetime.strptime(saved["since"], "%Y-%m-%dT%H:%M:%SZ")
        for memory in saved["memories"].values():
            uuid.UUID(memory["id"])
            if not (isinstance(memory["path"], str) and isinstance(memory.get("first", ""), str)
                    and _are_days(memory.get("off", []))):
                return False
        uuid.UUID(saved["id"])
        return (type(saved["folder"]) is int and _are_days(saved.get("off", []))
                and len(bytes.fromhex(saved["key"])) == 32)
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def _load_state():
    """The state that lies there, whoever it is of; None if missing or damaged; OSError if it
    cannot be read now."""
    try:
        with open(_state_path(), encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, NotADirectoryError, ValueError, RecursionError):
        return None
    return saved if _is_state(saved) else None


def _read_state():
    """The state; None also if it came here with a copy of the folder."""
    saved = _load_state()
    return saved if saved is not None and saved["folder"] == place() else None


def saved_state():
    """The state for a reader: None if there is none. Changes nothing."""
    try:
        return _read_state()
    except OSError:
        return None


def current_state():
    """The state for an event, or None if nothing is counted. Only inside held().

    That is asked again here, because it may have been switched off while the caller
    waited for the lock. OSError if the state cannot be read now.
    """
    return _read_state() if counting() else None


def state_to_send():
    """The state for the sending, or None. The lines that name no memory have an `id` of
    their own in it."""
    with held(CLEAR_SECONDS, make=False) as ours:
        return _read_state() if ours else None


def add_memory(state, name, path, first):
    """Note where the memory with the fingerprint `name` lies, unless `state` knows it, and
    the day of its `first` line, or of this one if the clock was ahead at that time.

    Only inside held(), with the state that current_state() gave in it. The path is
    nowhere else, so switching off deletes it with the numbers.
    """
    known = state["memories"].get(name)
    if known is None:
        known = state["memories"][name] = {"path": path, "id": str(uuid.uuid4())}
    elif known.get("first", "") <= first:
        return
    known["first"] = first
    _write_state(state)


def add_pause(name, days):
    """Note that a command ran under a no on these `days`: nothing of them is ever sent.

    `name` is the fingerprint of its memory, or None if it has none. One that `state.json`
    does not know needs no note: its days count only from the first line on. Only if there
    is something new it takes the lock and writes.
    """
    def place(state):
        return state if name is None or state is None else state["memories"].get(name)

    found = place(saved_state())
    if found is None or set(days) <= set(found.get("off", [])):
        return
    with held() as ours:
        state = _read_state() if ours else None
        found = place(state)
        if found is not None:
            found["off"] = sorted({*found.get("off", []), *days})[-_PAUSES:]
            _write_state(state)


def _write_state(saved, patient=False):
    _write_file(_state_path(), saved, patient)


def _write_file(path, saved, patient):
    """Write the whole file or nothing. Only inside held(). If another program has it open, a
    command does not wait for its number: only who is `patient`, a yes or the sending, does.

    FileNotFoundError if the folder is gone. The writer would make it again, and a state
    in it would be the proof of a yes.
    """
    os.stat(os.path.dirname(path))
    wholefile.write_whole(path, json.dumps(saved, sort_keys=True) + "\n", mode=0o600,
                          waits=None if patient else filelock.SHORT_WAITS)


# --- what was sent -----------------------------------------------------------
def _sent_path():
    return os.path.join(folder(), "sent.json")


def read_sent():
    """What sent.json holds; {} if it is missing or damaged; OSError if it cannot be read
    now. Damaged costs little: the server knows each id and day that it has."""
    try:
        with open(_sent_path(), encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, ValueError, RecursionError):
        return {}
    try:
        words = [word for days in saved.get("days", {}).values() for word in days.values()]
    except AttributeError:
        return {}
    return saved if all(isinstance(word, str) for word in words) else {}


def write_sent(saved, patient=False):
    """Write sent.json. Only inside held()."""
    _write_file(_sent_path(), saved, patient)


def _stopped():
    """Did the server say that it wants nothing more from here?"""
    try:
        return bool(read_sent().get(STOP))
    except OSError:
        return True  # nobody knows, so not now


# --- its files ---------------------------------------------------------------
def _files(names):
    """The real files of the folder whose whole name fits; no links, no folders. Nothing if
    the folder itself is a link: it can have become one since trouble() looked."""
    if _is_link(folder()):
        return []
    try:
        with os.scandir(folder()) as found:
            return [entry.path for entry in found
                    if names.fullmatch(entry.name)
                    and entry.is_file(follow_symlinks=False)]
    except FileNotFoundError:
        return []


def day_files():
    """The files with the lines of a day."""
    return _files(_DAY)


_EXPORTS = [
    "GATE_KEY",
    "CHOICE_KEY",
    "EMIT_KEY",
    "SERVER_KEY",
    "YES",
    "NO",
    "NOT_ASKED",
    "STOP",
    "gate_open",
    "own_choice",
    "choice",
    "counting",
    "own_file",
    "sending",
    "trial_server",
    "folder",
    "place",
    "trouble",
    "held",
    "saved_state",
    "current_state",
    "state_to_send",
    "add_memory",
    "add_pause",
    "read_sent",
    "write_sent",
    "day_files",
]
__all__ = list(_EXPORTS)
