"""agentware_lib.core.livingprocs — which processes live, and on which computer (layer: core).

Owns: processes(), every living process with its parent and its start time;
lineage(), a process and its parents; namespace(), the process list that a Linux
sandbox gives its programs; computer(), the number of this computer.
Does NOT own: what a session is, and who belongs to it; ending a process.
Layer deps: core -> core only (filelock and wholefile, for the number that memfor makes).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A process number alone says nothing: the system gives it to another program as soon
as the first one has ended. Number and start time together name one process. The
start time is a whole number that means something on this computer only, and only
"the same or not" may be asked of it:
  * macOS: seconds since 1970, from `ps`, asked in English and in UTC;
  * Linux: clock ticks since the computer was switched on (the last twelve digits),
    behind a number for this switching on. Not a time of day: that one would jump
    whenever the clock is set, and a living process would look like another one;
  * Windows: steps of 100 nanoseconds since 1601, UTC.
On Windows the parents of what Git Bash has started come from Git Bash itself.
"""

import calendar
import collections
import functools
import hashlib
import os
import platform
import re
import subprocess
import sys
import uuid

import agentware_lib.core.filelock as filelock
import agentware_lib.core.wholefile as wholefile

try:
    import fcntl as _locks
except ImportError:  # Windows
    _locks = filelock.windows_flock()

#: `began` is None if the system does not tell it to this user.
Process = collections.namedtuple("Process", "pid parent began")

#: Which of the three ways below holds here; every other system counts as Linux.
SYSTEM = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
#: Windows never gives an orphan a new parent. The number that is noted there may
#: belong to a later program, so a parent has to be older than its child.
PARENTS_CAN_BE_STALE = SYSTEM == "windows"

#: Below memfor's folder: the number of a computer that has none, as in many containers.
FILE = "machine"
_LOCK_SECONDS = 10
_ASK_SECONDS = 10
_TICKS = 10 ** 12
_ENDED = object()
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# --- which processes live ----------------------------------------------------
def processes():
    """{number: Process} of all that live, or None if they cannot be listed here.

    A sandbox may hide them. A list without this process itself, or on macOS without
    process 1, is a hidden one too: whoever is missing in it may well be alive.
    """
    try:
        if SYSTEM == "windows":
            table = _from_windows()
            table.update(_from_git_bash(table))
        elif SYSTEM == "macos":
            table = _from_ps(_ask("/bin/ps", "-axo", "pid=,ppid=,stat=,lstart="))
        else:
            table = _from_proc()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if os.getpid() not in table or (SYSTEM == "macos" and 1 not in table):
        return None
    return table


def lineage(table, pid=None):
    """This process (or `pid`) and its parents, the nearest first: [Process]."""
    out, seen = [], set()
    at = table.get(os.getpid() if pid is None else pid)
    while at is not None and at.pid not in seen:
        out.append(at)
        seen.add(at.pid)
        above = table.get(at.parent)
        if PARENTS_CAN_BE_STALE and above is not None and not _older(above, at):
            break
        at = above
    return out


def _older(parent, child):
    return None not in (parent.began, child.began) and parent.began <= child.began


def namespace():
    """Linux: the name of the process list that this program sees; None if it cannot
    be read. "" on systems where all programs see the same one.
    """
    if SYSTEM != "linux":
        return ""
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return None


def _ask(*words):
    """The answer of a program of the system, in English and in UTC. The full path,
    because a project can put a `ps` of its own on the PATH.
    """
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C", "TZ": "UTC0"}
    if SYSTEM == "windows":  # no program starts without these, and none opens a window
        env = {name: os.environ[name] for name in ("SYSTEMROOT", "TEMP", "TMP")
               if name in os.environ}
    done = subprocess.run(words, env=env, stdin=subprocess.DEVNULL, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=_ASK_SECONDS,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.stdout.decode("utf-8", "replace")


def _from_ps(text):
    """`12  1  Ss  Mon Dec 28 20:25:01 2026`, one line per process."""
    table = {}
    for line in text.splitlines():
        words = line.split()
        if len(words) < 3 or words[2].startswith("Z"):  # Z: ended, not yet cleared away
            continue
        pid, parent = int(words[0]), int(words[1])
        table[pid] = Process(pid, parent, _seconds(words[3:]))
    return table


def _seconds(words):
    """`Mon Dec 28 20:25:01 2026` as seconds since 1970; None if it is something else."""
    try:
        _, month, day, clock, year = words
        hour, minute, second = (int(part) for part in clock.split(":"))
        return calendar.timegm((int(year), _MONTHS.index(month) + 1, int(day),
                                hour, minute, second))
    except ValueError:
        return None


def _from_proc(root="/proc"):
    """Linux. A program may see the list of another sandbox than its own; there its
    own number means somebody else, so that is no list.
    """
    if os.readlink(root + "/self") != str(os.getpid()):
        raise ValueError("%s belongs to another process list" % root)
    with open(root + "/sys/kernel/random/boot_id", "rb") as f:
        boot = int(hashlib.sha256(f.read().strip()).hexdigest()[:12], 16) * _TICKS
    table = {}
    for name in os.listdir(root):
        if not name.isdigit():
            continue
        try:
            with open("%s/%s/stat" % (root, name), "rb") as f:
                process = _from_stat(f.read(), boot)
        except (OSError, IndexError):  # it has ended meanwhile, perhaps while it was read
            continue
        if process:
            table[process.pid] = process
    return table


def _from_stat(line, boot):
    """`12 (name) S 1 …`; the name may hold spaces and brackets, so it is cut off at
    its last bracket. None for one that has ended and is only not cleared away.
    """
    head, _, rest = line.rpartition(b")")
    words = rest.split()
    if words[0] in (b"Z", b"X", b"x"):
        return None
    return Process(int(head.split()[0]), int(words[1]), boot + int(words[19]))


# In Git Bash a program that bash starts instead of itself (`exec`, and the last command
# of `$(...)`) is a new process for Windows, and the one before it ends. So the chain of
# parents breaks between a hook and the script that it calls, and a hook would not find
# its own chat. The processes of Git Bash have a list of their own, with parents that
# stay the same; its `ps` tells it. For `exec` of a Windows program (our Python) it names
# that one, and the bash before it goes on waiting, in no list: Windows alone knows it.
_BASH_ROW = re.compile(r"\s*[A-Z]?\s+(\d+)\s+(\d+)\s+\d+\s+(\d+)\s")
_BASH_LIBRARIES = ("msys-2.0.dll", "cygwin1.dll")


def _from_git_bash(table):
    """The processes of `table` that have lost their parent and get it back, as far as
    this program stands below one of them."""
    above = lineage(table)
    if not above:
        return {}
    folder = os.path.dirname(_image(above[-1].pid) or "")
    if not any(os.path.exists(os.path.join(folder, name)) for name in _BASH_LIBRARIES):
        return {}
    try:
        return _parents_again(table, _ask(os.path.join(folder, "ps.exe"), "-e"))
    except (OSError, subprocess.SubprocessError):
        return {}  # as if there were none: then a session does not know its own program


def _parents_again(table, text):
    rows = [tuple(map(int, row.groups())) for row in map(_BASH_ROW.match, text.splitlines())
            if row]
    windows = {number: pid for number, _parent, pid in rows}
    out = {}
    for _number, parent, pid in rows:
        known, above = lineage(table, pid), table.get(windows.get(parent))
        if known and above and above not in known:
            out[known[-1].pid] = known[-1]._replace(parent=above.pid)
    return out


def _image(pid):
    """Windows: the full path of the program that this process runs, or None."""
    import ctypes
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = w.HANDLE
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.QueryFullProcessImageNameW.argtypes = [
        w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        path, size = ctypes.create_unicode_buffer(32768), w.DWORD(32768)
        done = kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
        return path.value if done else None
    finally:
        kernel.CloseHandle(handle)


def _from_windows():
    """A snapshot of all processes, and the start time of each that may be asked. Windows
    also lists one that has ended, until it is cleared away and as long as somebody holds it, like
    the terminal in which it ran: that one is left out.
    """
    import ctypes  # only Windows needs it
    from ctypes import wintypes as w

    class Entry(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD),
                    ("heap", ctypes.c_size_t), ("module", w.DWORD),
                    ("threads", w.DWORD), ("parent", w.DWORD), ("priority", w.LONG),
                    ("flags", w.DWORD), ("name", w.WCHAR * 260)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    times = ctypes.POINTER(w.FILETIME)
    for name, result, arguments in (
            ("CreateToolhelp32Snapshot", w.HANDLE, [w.DWORD, w.DWORD]),
            ("Process32FirstW", w.BOOL, [w.HANDLE, ctypes.POINTER(Entry)]),
            ("Process32NextW", w.BOOL, [w.HANDLE, ctypes.POINTER(Entry)]),
            ("OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
            ("WaitForSingleObject", w.DWORD, [w.HANDLE, w.DWORD]),
            ("GetProcessTimes", w.BOOL, [w.HANDLE, times, times, times, times]),
            ("CloseHandle", w.BOOL, [w.HANDLE])):
        function = getattr(kernel, name)
        function.restype, function.argtypes = result, arguments

    def began(pid):
        """ENDED for one that is only listed."""
        # Only the simplest questions; the first one also asks whether it has ended.
        handle = kernel.OpenProcess(0x101000, False, pid) or kernel.OpenProcess(
            0x1000, False, pid)
        if not handle:      # 87: no such process; else it is not ours to ask
            return _ENDED if ctypes.get_last_error() == 87 else None
        try:
            if kernel.WaitForSingleObject(handle, 0) == 0:
                return _ENDED
            made, *others = (w.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle, made, *others):
                return None
            return made.dwHighDateTime << 32 | made.dwLowDateTime
        finally:
            kernel.CloseHandle(handle)

    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)  # processes only
    if snapshot in (None, w.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    table = {}
    try:
        entry = Entry(size=ctypes.sizeof(Entry))
        more = kernel.Process32FirstW(snapshot, entry)
        while more:
            when = began(entry.pid)
            if when is not _ENDED:
                table[entry.pid] = Process(entry.pid, entry.parent, when)
            more = kernel.Process32NextW(snapshot, entry)
    finally:
        kernel.CloseHandle(snapshot)
    return table


# --- which computer ----------------------------------------------------------
def computer(folder, make=False):
    """Sixteen signs that name this computer, or None if that cannot be found out.

    `folder` is memfor's own. A computer without a number of its own gets a random
    one there, once and only with `make`. It is hashed together with the name that
    the computer has now: a home folder that is copied into another container brings
    the number along, but not the name. A system that has a number and does not tell
    it this time gets none: it would be another computer as soon as it answers again.
    """
    try:
        number = _own_number()
    except (OSError, subprocess.SubprocessError):
        return None
    if number is None:
        number = _made_number(os.path.join(folder, FILE), make)
        if number is None:
            return None
        number += "\n" + platform.node()
    return hashlib.sha256(number.encode("utf-8")).hexdigest()[:16]


@functools.lru_cache(maxsize=None)
def _own_number():
    """The number that the system itself has, or None if it has none. An error if it
    could not be asked; that is not remembered, so the next question asks again.
    """
    try:
        if SYSTEM == "windows":
            number = _windows_number()
        elif SYSTEM == "macos":
            number = _mac_number(_ask("/usr/sbin/ioreg", "-rd1", "-c",
                                      "IOPlatformExpertDevice"))
        else:
            with open("/etc/machine-id", encoding="ascii", errors="replace") as f:
                number = f.read()
    except FileNotFoundError:
        return None
    number = (number or "").strip()
    return None if number in ("", "uninitialized") else number


def _mac_number(text):
    found = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', text)
    return found and found.group(1)


def _windows_number():
    import winreg  # only Windows has it
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                        0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        return str(winreg.QueryValueEx(key, "MachineGuid")[0])


def _noted_number(path):
    """The number in our own file; None if there is none, or half of one."""
    try:
        with filelock.retry_busy(open, path, encoding="utf-8", errors="replace") as f:
            number = f.readline().strip()
    except OSError:
        return None
    return number if re.fullmatch(r"[0-9a-f]{32}", number) else None


def _made_number(path, make):
    """The number in our own file. Two starts at once must get the same one, so only
    the holder of a lock makes it, and looks once more before.
    """
    number = _noted_number(path)
    if number or not make:
        return number
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    with open(path + ".lock", "a+") as f:
        if _locks is None or not filelock.flock_within(_locks, f.fileno(), _LOCK_SECONDS):
            raise filelock.NoLock("held", folder, seconds=_LOCK_SECONDS)
        number = _noted_number(path)
        if not number:
            number = uuid.uuid4().hex
            wholefile.write_whole(path, "%s\n%s\n" % (number, platform.node()), 0o600)
    return number


_EXPORTS = [
    "Process",
    "processes",
    "lineage",
    "namespace",
    "computer",
]

__all__ = list(_EXPORTS)
