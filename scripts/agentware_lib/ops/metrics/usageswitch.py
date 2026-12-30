"""agentware_lib.ops.metrics.usageswitch — may memfor count its own use, and where (layer: ops).

Owns: the two switches (MAIN_SWITCH, which is ours and shipped OFF, and the choice
of the person), counting(), whether the person is still to be asked (to_ask()), what the
sending asks for (sending(), trial_server()), the
folder `usage/` beside config.env with its lock,
its `state.json` (since when, a random key, and of each memory the path and a random
id), reading and writing its `sent.json`, and deleting all of it.
Does NOT own: which command counts as what, and writing the lines of a day (the
sibling usagecount, which imports this module and never the other way round); what stands
in sent.json and when something is sent (the sibling usagedue); the option
`config --set-usage-metrics` (agentware_lib.features.configcmd); the writer of
config.env (agentware_lib.core.config); the token report and logs/metrics.jsonl
(the siblings metricspricing, metricsaggregate, metricsemit).
Layer deps: ops -> core (config, dates, filelock), all DOWNWARD; no sibling import.
Fan-in: 8 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It counts only if the main switch is on AND the person said yes AND
AGENTWARE_METRICS_EMIT is not 0. Not asked yet is not a yes.

The switches are read from the environment and from the person's own config.env,
never through `config._read_config_key`: that one also reads the config.env of the
checkout, and a file in a project must not switch the counting on for somebody.
Sending is stricter: only the file ~/.agentware/config.env can allow it. A project can
set variables for the programs that Claude Code starts there, so a variable, and also
another folder for the settings (AGENTWARE_CONFIG_HOME), can only prevent it.
A no in the person's file holds, whatever the environment says.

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
import agentware_lib.core.dates as dates
import agentware_lib.core.filelock as filelock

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
_SENT = re.compile(r"sent\.json")
_NUMBERS = re.compile(_DAY.pattern + r"|(state|sent)\.json(\.\d+\.new)?")


# --- the switches ------------------------------------------------------------
def _file_setting(key):
    """The value of `key` in the person's own config.env, else ''."""
    try:
        with open(config.HOME_CONFIG, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                name, equals, value = line.partition("=")
                if equals and name.strip() == key:
                    return value.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _setting(key):
    return (os.environ.get(key) or "").strip() or _file_setting(key)


def _word(raw):
    """yes, no, or not-asked for everything that is neither."""
    return {"1": YES, "0": NO}.get(config._parse_autocommit_strict(raw), NOT_ASKED)


def gate_open():
    """The main switch."""
    return MAIN_SWITCH or _setting(GATE_KEY) == "1"


def own_choice():
    """What stands in the person's own file: yes, no or not-asked."""
    return _word(_file_setting(CHOICE_KEY))


def choice():
    """What the person chose: yes, no or not-asked. The environment goes before the file,
    but it cannot turn a no of the person into a yes."""
    if own_choice() == NO:
        return NO
    return _word(_setting(CHOICE_KEY))


def counting():
    """Is anything counted on this computer now?"""
    return gate_open() and choice() == YES and _setting(EMIT_KEY) != "0"


def to_ask():
    """Is the person still to be asked? Not while an answer would change nothing."""
    return (gate_open() and _setting(EMIT_KEY) != "0"
            and choice() == own_choice() == NOT_ASKED)


def _own_file():
    """Is the settings file the one in the home folder of the person?"""
    own = os.path.join(os.path.expanduser("~"), ".agentware", "config.env")
    return os.path.normcase(os.path.abspath(config.HOME_CONFIG)) == (
        os.path.normcase(os.path.abspath(own)))


def _own_gate():
    return _own_file() and _file_setting(GATE_KEY) == "1"


def sending():
    """May anything leave this computer now? The yes has to stand in the person's own file,
    and the server must not have said that it wants nothing more."""
    return (counting() and (MAIN_SWITCH or _own_gate()) and _own_file()
            and own_choice() == YES
            and _file_setting(EMIT_KEY) != "0" and not _stopped())


def trial_server():
    """The address of a trial, else ''. Only from the person's own file, and only while
    the main switch is opened in the same file. The sender checks its form."""
    return _file_setting(SERVER_KEY) if _own_gate() else ""


# --- the folder and its lock -------------------------------------------------
def folder():
    """Beside config.env and never in a memory, so git never sees it."""
    return os.path.join(os.path.dirname(config.HOME_CONFIG), "usage")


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
def held(seconds=None, make=True):
    """The lock of the folder for a `with` block; gives False if it is not ours.

    Without `make` neither the folder nor the lock file is made: who comes after a no must
    not bring them back.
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
def _is_state(saved):
    try:
        datetime.datetime.strptime(saved["since"], "%Y-%m-%dT%H:%M:%SZ")
        for memory in saved["memories"].values():
            uuid.UUID(memory["id"])
            if not isinstance(memory["path"], str):
                return False
        if "id" in saved:  # a state of an earlier version has none
            uuid.UUID(saved["id"])
        return len(bytes.fromhex(saved["key"])) == 32
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def _read_state():
    """The state; None if missing or damaged; OSError if it cannot be read now."""
    try:
        with open(_state_path(), encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, ValueError):
        return None
    return saved if _is_state(saved) else None


def saved_state():
    """The state for a reader: None if there is none. Changes nothing."""
    try:
        return _read_state()
    except OSError:
        return None


def current_state():
    """The state for an event, made if it is missing or damaged. Only inside held().

    None if nothing is counted: that is asked again here, because it may have been
    switched off while the caller waited for the lock. A state that is there but
    cannot be read now raises OSError, so a busy file never costs the old lines.
    """
    if not counting():
        return None
    saved = _read_state()
    if saved is None:
        # Their fingerprints do not fit a new key, nor what was sent the new ids.
        for path in day_files() + _files(_SENT):
            os.remove(path)
        saved = {"since": dates.utc_now_iso(), "key": os.urandom(32).hex(),
                 "id": str(uuid.uuid4()), "memories": {}}
        _write_state(saved)
    return saved


def state_to_send():
    """The state for the sending, or None. The lines that name no memory have an `id` of
    their own in it; a state of an earlier version gets one here."""
    with held(CLEAR_SECONDS, make=False) as ours:
        state = _read_state() if ours else None
        if state is not None and "id" not in state:
            state["id"] = str(uuid.uuid4())
            _write_state(state)
    return state


def add_memory(state, name, path):
    """Note where the memory with the fingerprint `name` lies, unless `state` knows it.

    Only inside held(), with the state that current_state() gave in it. The path is
    nowhere else, so switching off deletes it with the numbers.
    """
    if name not in state["memories"]:
        state["memories"][name] = {"path": path, "id": str(uuid.uuid4())}
        _write_state(state)


def _write_state(saved):
    _write_file(_state_path(), saved)


def _write_file(path, saved):
    """Write the whole file or nothing. Only inside held()."""
    fresh = "%s.%d.new" % (path, os.getpid())
    fd = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(saved, f, sort_keys=True)
        f.write("\n")
    os.replace(fresh, path)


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


def write_sent(saved):
    """Write sent.json. Only inside held()."""
    _write_file(_sent_path(), saved)


def _stopped():
    """Did the server say that it wants nothing more from here?"""
    try:
        return bool(read_sent().get(STOP))
    except OSError:
        return True  # nobody knows, so not now


def _go_on():
    """A new yes of the person ends the stop of the server."""
    if not _stopped():
        return
    with held(CLEAR_SECONDS, make=False) as ours:
        if ours:
            saved = read_sent()
            saved.pop(STOP, None)
            write_sent(saved)


# --- deleting, and the choice ------------------------------------------------
def _files(names):
    """The real files of the folder whose whole name fits; no links, no folders."""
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


def _forget():
    """Delete everything that was counted; True if nothing of it is left.

    Without the lock it deletes too: a promise to delete does not depend on it.
    """
    if _is_link(folder()) or not os.path.isdir(folder()):
        return True
    done = True
    with held(CLEAR_SECONDS, make=False):
        for path in _files(_NUMBERS):
            try:
                filelock.retry_busy(os.remove, path)
            except FileNotFoundError:
                pass
            except OSError:
                done = False
    try:
        with contextlib.suppress(FileNotFoundError):
            filelock.retry_busy(os.remove, os.path.join(folder(), _LOCK_NAME))
        os.rmdir(folder())
    except OSError:
        pass  # something that is not ours lies there, or somebody waits for the lock
    return done


def switch_on():
    """Save the yes. A new yes begins anew; a yes that was there only ends a stop of the
    server."""
    if YES not in (choice(), own_choice()):
        _forget()
    config._set_config_value(CHOICE_KEY, YES)
    try:
        _go_on()
        with held() if counting() else contextlib.nullcontext(False) as ours:
            if ours:
                current_state()
    except OSError:
        pass  # the first event makes it


def switch_off():
    """Save the no, then delete the numbers; True if none are left."""
    config._set_config_value(CHOICE_KEY, NO)
    return _forget()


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
    "to_ask",
    "sending",
    "trial_server",
    "folder",
    "held",
    "saved_state",
    "current_state",
    "state_to_send",
    "add_memory",
    "read_sent",
    "write_sent",
    "day_files",
    "switch_on",
    "switch_off",
]
__all__ = list(_EXPORTS)
