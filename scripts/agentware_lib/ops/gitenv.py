"""agentware_lib.ops.gitenv — the one door to git for a memory (layer: ops).

Owns: git(), through which every git call on a memory goes: an environment of
its own (environment), answers in files, real flushes, no program that lives on
with a lock of ours, on Windows a git that ends with its parent; the questions
that git may answer with "no" (asked); the places, names and locks of a clone, and
whose hooks run for a commit (Clone, Lock); too_old(); and why something is not
done now (GitError, NotYet, Busy).
Does NOT own: saving, merging, sending or repairing; whether a login works in this
environment (agentware_lib.ops.gitlogin); the lock of the index; the git calls on the
engine's own folder and on code (agentware_lib.core.gitio).
Layer deps: ops -> core (filelock, kblayout, notenames, say) and ops (gitindex, gitlists).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Why an environment of its own: a project that sets XDG_CONFIG_HOME, GIT_DIR or a
PATH of its own would otherwise decide where the notes go, and memfor would still
say "sent". What the login needs is on the short list; ops.gitlogin finds out if a
person's login needs more.
"""

import contextlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

import agentware_lib.core.filelock as filelock
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.notenames as notenames
import agentware_lib.core.say as say
import agentware_lib.ops.gitindex as gitindex
import agentware_lib.ops.gitlists as gitlists

try:
    import fcntl as _locks
except ImportError:  # Windows
    _locks = filelock.windows_flock()

#: Handed on from the calling shell, by name. Everything else stays behind.
PASSED = ("HOME", "USER", "LANG", "TMPDIR", "PATH", "SSH_AUTH_SOCK",
          "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
          "http_proxy", "https_proxy", "all_proxy", "no_proxy")
#: These two lead to the password store of the desktop, where a login may lie.
PASSED_LINUX = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")
PASSED_WINDOWS = ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "SystemRoot")
#: Always the same: git's words can be read, it never asks for a password, and it shows
#: the commits that a push would send, not those that `git replace` has put before them.
FIXED = {"LC_ALL": "C", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"}

#: In front of every call. No program of git's own lives on after the call, a git
#: that asks its file watcher can wait for ever, and a pushed link becomes a text.
#: The password helper of Git for Windows opens a window and waits for the person;
#: credential.interactive forbids that, and what it has stored it still hands out.
#: The last two force a commit to the drive: by default git does not ("risks
#: losing recent work"), and on macOS the first of them alone changes nothing.
ALWAYS = tuple(word for setting in (
    "gc.auto=0", "maintenance.auto=false", "core.fsmonitor=false",
    "core.symlinks=false", "submodule.recurse=false", "log.showSignature=false",
    "credential.interactive=false",
    "core.fsync=added,loose-object,reference", "core.fsyncMethod=fsync",
) for word in ("-c", setting))

#: Names of files go to git through its input, so that thousands of them fit.
FED = ("--pathspec-from-file=-", "--pathspec-file-nul")
OLDEST_GIT = (2, 25)  # the first that takes FED

_NO_SUCH_THING = re.compile(rb"Not a valid (commit|object) name|bad revision")
_SUSPENDED = 0x4  # CREATE_SUSPENDED, which subprocess does not name


class GitError(RuntimeError):
    """git has failed, or cannot be started; the text is its own first line."""


class NotYet(Exception):
    """The note is written, and cannot go into git now.

    `situation` names the sentence (core.say.saved), `parts` what it asks for.
    """

    def __init__(self, situation, **parts):
        super().__init__(parts.get("reason") or situation)
        self.situation, self.parts = situation, parts


class Busy(Exception):
    """Somebody has held a lock of this clone for too long; the text says who."""


def environment(source=None):
    """What git gets to see, from `source` (default: the calling shell)."""
    source = os.environ if source is None else source
    windows = os.name == "nt"
    names = PASSED + (PASSED_LINUX if sys.platform.startswith("linux") else ())
    if windows:  # names do not differ in case there: each one once
        source = {k.upper(): v for k, v in source.items()}
        names = tuple(n for n in names if n.isupper()) + PASSED_WINDOWS
        source.setdefault("USER", source.get("USERNAME"))
        source.setdefault("TMPDIR", source.get("TEMP") or source.get("TMP"))
        source.setdefault("HOME", _windows_home(source))
    look = (lambda n: source.get(n.upper())) if windows else source.get
    env = {n: look(n) for n in names if look(n) is not None}
    env.update(FIXED)
    return env


def _windows_home(source):
    """The home folder that git itself would take, HOMEDRIVE before USERPROFILE.

    git gets neither HOMEDRIVE nor HOMEPATH, and would else read other settings.
    """
    home = (source.get("HOMEDRIVE") or "") + (source.get("HOMEPATH") or "")
    return home if home and os.path.isdir(home) else source.get("USERPROFILE")


def find_git(env=None):
    """The full path of the git on this PATH, or None.

    Only in folders with a full path. Windows would else look into the folder
    that happens to be open first, and a project could bring a git of its own.
    There it has to be git.exe: cmd would run a part of a branch name like `a&b`.
    """
    env = environment() if env is None else env
    name = "git.exe" if os.name == "nt" else "git"
    for folder in env.get("PATH", os.defpath).split(os.pathsep):
        path = os.path.join(folder, name)
        if os.path.isabs(folder) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def git(folder, *words, inp=None, ok=True, limit=None, index=None, env=None, lists=True):
    """Run git in `folder`: a CompletedProcess with bytes.

    `inp`: its input. `ok`: a failure raises GitError with git's reason. `limit`: after so many
    seconds git and all that it started are ended, code 124. `index`: an index file of its own,
    else see gitindex. `env`: see environment(). `lists` False: without the person's own lists of
    the files that git ignores, see gitlists.

    The answers go into files, not pipes: a program that a hook leaves behind, or
    a kept ssh connection, may hold a pipe open for hours.
    """
    env = dict(environment() if env is None else env)
    program = find_git(env)
    if program is None:
        raise GitError("git was not found on the PATH")
    index = index or gitindex.of(folder)
    # In a person's own index a question takes no lock: a rebase of his would break off.
    env.update({"GIT_INDEX_FILE": index} if index else {"GIT_OPTIONAL_LOCKS": "0"})
    mine = gitlists.front(folder, env, lambda words, env: git(
        folder, *words, ok=False, env=env, lists=False).stdout) if folder and lists else ()
    command = [program, *ALWAYS, *mine, *(("-C", folder) if folder else ()), *words]
    try:
        with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as out, \
                tempfile.TemporaryFile() as err:
            given.write(inp or b"")
            given.seek(0)
            code = _run(command, env, given, out, err, limit)
            out.seek(0)
            err.seek(0)
            done = subprocess.CompletedProcess(words, code, out.read(), err.read())
    except OSError as exc:  # a full disk has no room for the three files either
        raise GitError("git cannot be started: %s" % (exc.strerror or exc))
    if ok and code:
        raise GitError("git %s: %s" % (" ".join(words[:3]), why(done)))
    return done


def _run(command, env, given, out, err, limit):
    """Start it, wait for it, and leave nothing behind that we were to end."""
    if os.name != "nt":
        return _started(command, env, given, out, err, limit, None)
    with _none_outlives_us():
        return _started(command, env, given, out, err, limit, _Job())


def _started(command, env, given, out, err, limit, job):
    try:
        # close_fds: no lock of ours is handed on. Windows starts it standing
        # still, so that it can start nothing before it is in the job.
        child = subprocess.Popen(
            command, stdin=given, stdout=out, stderr=err, env=env, close_fds=True,
            start_new_session=bool(limit) and not job, creationflags=_SUSPENDED if job else 0)
        try:
            if job:
                job.take(child)
            return child.wait(limit)
        except subprocess.TimeoutExpired:
            _end(child, job, group=True)
            err.seek(0, os.SEEK_END)
            err.write(b"\nno answer within %d seconds\n" % limit)
            return 124
        except BaseException:  # Ctrl-C too: no git goes on without its parent
            _end(child, job, group=bool(limit))
            raise
    finally:
        if job:
            job.close()


def _end(child, job, group):
    """End git, and with `group` or a job all that it has started."""
    try:
        if job:
            job.end()
        elif group:
            os.killpg(child.pid, signal.SIGKILL)
    except OSError:  # it has ended by itself in this moment
        pass
    child.kill()
    child.wait()


#: Windows: the job in which this process itself lies, and how many gits run in it.
_ours, _running, _change = None, 0, threading.Lock()


@contextlib.contextmanager
def _none_outlives_us():
    """Whatever is started in here ends when this process is killed, from its first moment.

    The job of a git is not enough: it takes the git only after that has been made. A kill
    in between left one behind that stood still for ever, in no job, and each later save
    saw a git at work. What a job holds, its new programs lie in at once, so this process
    goes into one too. Outside of here that job ends nothing.
    """
    global _ours, _running
    with _change:
        if _ours is None:
            _ours = _Job(_Job.MAY_LEAVE)
            with contextlib.suppress(GitError):  # a job around us forbids it: as before
                _ours.take_us()
        _running += 1
        _ours.set(_Job.END_ALL | _Job.MAY_LEAVE)
    try:
        yield
    finally:
        with _change:
            _running -= 1
            if not _running:
                _ours.set(_Job.MAY_LEAVE)


class _Job:
    """Windows: a git that ends with its parent.

    A file handle cannot be passed on there as on macOS and Linux, so a git that
    outlives its save could not hold the save's lock. It lies in a job object
    instead, which ends all its programs when our process is gone.
    """

    END_ALL = 0x2000    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    MAY_LEAVE = 0x800   # JOB_OBJECT_LIMIT_BREAKAWAY_OK: a harness may take its own out
    LIMITS = 9          # JobObjectExtendedLimitInformation

    def __init__(self, flags=END_ALL):
        import ctypes  # only Windows needs it
        from ctypes import wintypes as w
        size = ctypes.c_size_t

        class Limits(ctypes.Structure):
            _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                        ("flags", w.DWORD), ("least", size), ("most", size),
                        ("processes", w.DWORD), ("affinity", size),
                        ("priority", w.DWORD), ("scheduling", w.DWORD),
                        ("io", ctypes.c_uint64 * 6), ("memory", size * 4)]

        self._ctypes, self._limits = ctypes, Limits
        kernel = self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._nt = ctypes.WinDLL("ntdll")
        for dll, name, result, arguments in (
                (kernel, "CreateJobObjectW", w.HANDLE, [ctypes.c_void_p, w.LPCWSTR]),
                (kernel, "SetInformationJobObject", w.BOOL,
                 [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]),
                (kernel, "AssignProcessToJobObject", w.BOOL, [w.HANDLE, w.HANDLE]),
                (kernel, "GetCurrentProcess", w.HANDLE, []),
                (kernel, "TerminateJobObject", w.BOOL, [w.HANDLE, w.UINT]),
                (kernel, "CloseHandle", w.BOOL, [w.HANDLE]),
                (self._nt, "NtResumeProcess", ctypes.c_long, [w.HANDLE])):
            function = getattr(dll, name)
            function.restype, function.argtypes = result, arguments
        self._handle = self._sure(kernel.CreateJobObjectW(None, None))
        self.set(flags)

    def _sure(self, answer):
        if not answer:
            raise GitError("git cannot be tied to memfor: %s"
                           % self._ctypes.WinError(self._ctypes.get_last_error()))
        return answer

    def set(self, flags):
        limits = self._limits(flags=flags)
        self._sure(self._kernel.SetInformationJobObject(
            self._handle, self.LIMITS, self._ctypes.byref(limits),
            self._ctypes.sizeof(limits)))

    def take(self, child):
        """Put the standing program into the job, then let it go."""
        handle = int(child._handle)
        self._sure(self._kernel.AssignProcessToJobObject(self._handle, handle))
        self._sure(self._nt.NtResumeProcess(handle) == 0)

    def take_us(self):
        """Put this process into the job, for as long as it lives."""
        self._sure(self._kernel.AssignProcessToJobObject(
            self._handle, self._kernel.GetCurrentProcess()))

    def end(self):
        """End everything in the job now."""
        self._kernel.TerminateJobObject(self._handle, 1)

    def close(self):
        """git has ended: what a hook has left running on purpose may go on."""
        try:
            self.set(0)
        finally:
            self._kernel.CloseHandle(self._handle)


# --- what git says -----------------------------------------------------------
def why(done):
    """git's own reason: the first line that says something, without a password."""
    text = (done.stderr or done.stdout).decode("utf-8", "replace")
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith(("hint:", "warning:"))]
    first = lines[0] if lines else "git ended with %d" % done.returncode
    if done.returncode == 124:  # _run's own line, behind what git had said
        first = lines[-1]
    return say.without_login(first)[:200]


def line(folder, *words, **how):
    """The answer as one text, without the line end."""
    return os.fsdecode(git(folder, *words, **how).stdout).strip()


def asked(folder, *words):
    """The answer to a question that git may answer with "no", then None.

    "No" is: git ends with 1, or says that there is no such commit or branch. A
    killed git or a full disk is no answer and raises GitError: taken for a "no"
    it would let memfor save on a branch that happens to be open.
    """
    done = git(folder, *words, ok=False)
    if done.returncode not in (0, 1) and not _NO_SUCH_THING.search(done.stderr):
        raise GitError(why(done))
    return None if done.returncode else os.fsdecode(done.stdout).strip()


def names(folder, *words, **how):
    """The answer of a command with -z: a list of names, as they are on the disk."""
    return [name for name in in_groups(git(folder, *words, **how).stdout) if name]


def in_groups(said):
    """The words of an answer with -z that come in twos, threes or fours. An empty one
    counts: without the value of `filter=` all that follow would belong to the wrong file.
    """
    # Not fsdecode: on Windows one old name that is no UTF-8 would end every save.
    return [word.decode("utf-8", "surrogateescape") for word in said.split(b"\0")[:-1]]


def feed(files, front=b""):
    """Names of files as the input of a command with FED or `-z --stdin`."""
    return b"".join(front + f.encode("utf-8", "surrogateescape") + b"\0" for f in files)


def too_old(env=None):
    """None, or the sentence that says from which git on memfor can save."""
    said = git(None, "version", env=env).stdout.decode("utf-8", "replace")
    number = re.search(r"(\d+)\.(\d+)(?:\.\d+)*", said)
    if number and tuple(int(n) for n in number.groups()) >= OLDEST_GIT:
        return None
    return "this git is too old (%s): memfor needs %d.%d or later" % (
        (number.group(0) if number else say.shown(said.strip())), *OLDEST_GIT)


# --- the places of a clone ---------------------------------------------------
def _below_a_git_folder(folder):
    """True if this folder or one above it has a `.git`, readable or not."""
    folder = os.path.realpath(folder)
    while not os.path.lexists(os.path.join(folder, ".git")):
        if folder == os.path.dirname(folder):
            return False
        folder = os.path.dirname(folder)
    return True


class Lock:
    """`with Lock(path, seconds):` one of the locks of a clone, else Busy.

    The system frees it when its holder dies, and that alone counts. What stands
    in the file is for the message only. It begins behind the first sign: that one
    is what Windows locks, and nobody else could read it.
    """

    def __init__(self, path, seconds):
        self.path, self.seconds = path, seconds

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._file = os.fdopen(os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666), "r+b")
        try:
            if not filelock.flock_within(_locks, self._file.fileno(), self.seconds):
                self._file.seek(1)
                raise Busy(self._file.read(200).decode("utf-8", "replace")
                           or "another process")
        except BaseException:
            self._file.close()
            raise
        try:
            self._file.seek(0)
            self._file.write(b" process %d, since %s" % (
                os.getpid(), time.strftime("%H:%M:%S").encode()))
            self._file.truncate()
            self._file.flush()
        except OSError:  # a full disk: the lock holds all the same
            pass
        return self

    def __exit__(self, *_):
        try:
            _locks.flock(self._file.fileno(), _locks.LOCK_UN)
            self._file.close()
        except OSError:
            pass


class Clone:
    """What git says about the folder of a memory.

    known   False without git or without a repository: "on this computer only"
    broken  git is there and fails, and this is its reason; never "no git"
    top     the top folder of the repository, `pre` the memory's place in it
    own     the git folder of this clone, or of this one linked worktree
    common  the git folder that all worktrees of the clone share
    """

    def __init__(self, folder):
        self.known, self.broken = False, None
        if find_git() is None:
            return
        try:
            done = git(folder, "rev-parse", "--show-toplevel", "--absolute-git-dir",
                       "--git-common-dir", "--show-prefix", ok=False)
        except GitError as exc:
            self.broken = str(exc)
            return
        if done.returncode:
            if b"not a git repository (or any" not in done.stderr or _below_a_git_folder(folder):
                self.broken = why(done)
            return
        said = os.fsdecode(done.stdout).split("\n")
        if len(said) != 5:
            self.broken = "the name of a folder above this memory has a line break"
            return
        self.known = True
        self.top, self.own, common, self.pre = said[:4]
        self.common = os.path.normpath(os.path.join(os.path.realpath(folder), common))
        self.flat = kblayout.flat(folder)
        self.mem = [self.pre or "."] if self.flat else [self.pre + "teams", self.pre + "shared"]
        # Shared by all worktrees: the locks, and which branch the memory is on.
        self.memfor = self.common + "/memfor"
        self.save_lock = self.memfor + "/save.lock"
        self.send_lock = self.memfor + "/send.lock"
        self.branch_note = self.memfor + "/branch"
        # Of this folder alone: a move that was cut, deletions that wait.
        self.moving = self.own + "/memfor/moving"
        self.missing = self.own + "/memfor/missing"

    def head(self):
        """The commit of the open branch, None before the first one."""
        return asked(self.top, "rev-parse", "-q", "--verify", "HEAD")

    def branch(self):
        """The full name of the open branch, None if none is open."""
        return asked(self.top, "symbolic-ref", "-q", "HEAD")

    # --- names of files, always as git has them: with "/", from the top
    def folder(self, team):
        """The folder of this team; that of a flat memory, whatever `team` is."""
        return self.pre if self.flat else "%steams/%s/" % (self.pre, team)

    def team_of(self, path):
        """The team this file belongs to; None for `shared/` and all the rest."""
        parts = path[len(self.pre):].split("/")
        mine = not self.flat and parts[0] == "teams" and len(parts) > 2
        return parts[1] if mine and path.startswith(self.pre) else None

    def inner(self, path):
        """The path inside its team, `shared/` or the flat memory, else None."""
        if not path.startswith(self.pre):
            return None
        path = path[len(self.pre):]
        if self.flat:
            return path
        if self.team_of(self.pre + path):
            return path.split("/", 2)[2]
        return path[7:] if path.startswith("shared/") else None

    def on_disk(self, path):
        """The full path of a file that git names."""
        return self.top + "/" + path

    def spelled(self, files, have):
        """Each name from the disk as git has it: git's spelling counts.

        `have`: the names in git. Another one of them is meant if both are one
        file here and differ only in case or in the form of an accent. No other
        place compares names in a way of its own.
        """
        known = set(have)
        by_key = {notenames.same_name(f): f for f in known}
        return [f if f in known
                else self._twin(f, by_key.get(notenames.same_name(f))) for f in files]

    def _twin(self, name, other):
        if other is None:
            return name
        a, b = self.on_disk(name), self.on_disk(other)
        if os.path.lexists(a) != os.path.lexists(b):
            return name
        one = not os.path.lexists(a) or os.path.samestat(os.lstat(a), os.lstat(b))
        return other if one else name

    def who(self):
        """In front of a commit: the name or e-mail that git lacks here."""
        me = os.environ.get("USER") or os.environ.get("USERNAME") or "memfor"
        have = dict(row.partition("\n")[::2] for row in (asked(
            self.top, "config", "-z", "--get-regexp",
            r"^user\.(name|email)$") or "").split("\0"))  # the last one counts
        return tuple(word for key, value in (("user.name", me),
                                             ("user.email", me + "@memfor.invalid"))
                     if not have.get(key) for word in ("-c", "%s=%s" % (key, value)))

    def own_settings(self, *names):
        """Settings of this clone itself, not the person's for all clones; None: unset."""
        scopes = ["--local"]
        if os.path.exists(self.own + "/config.worktree") and asked(
                self.top, "config", "--type=bool", "--get",
                "extensions.worktreeConfig") == "true":
            scopes.insert(0, "--worktree")
        have = {}
        for scope in reversed(scopes):
            have.update(row.partition("\n")[::2] for row in (asked(
                self.top, "config", scope, "--includes", "-z", "--get-regexp",
                "^(%s)$" % "|".join(names).lower().replace(".", "[.]")) or "").split("\0"))
        return [have.get(name.lower()) for name in names]

    def without_hooks(self):
        """In front of a merge, a move and a commit that is made again.

        There a hook would read the text of others, and one word of theirs would
        stop my sending until they change it.
        """
        return ("-c", "core.hooksPath=%s/no-hooks" % self.memfor,
                "-c", "commit.gpgSign=false")

    def for_my_text(self):
        """In front of a commit of my own text: the hooks of this clone run.

        Signing and hooks from the person's settings for all clones are left out,
        else whoever signs commits could not save one note. The person decides
        otherwise with `git config memfor.hooks true` (all run) or `false`.
        """
        said = asked(self.top, "config", "--type=bool", "--get", "memfor.hooks")
        if said == "true":
            return ()
        if said == "false":
            return self.without_hooks()
        hooks, sign = self.own_settings("core.hooksPath", "commit.gpgSign")
        return ("-c", "core.hooksPath=" + (hooks or self.common + "/hooks"),
                "-c", "commit.gpgSign=" + (sign or "false"))


_EXPORTS = [
    "ALWAYS",
    "FED",
    "GitError",
    "NotYet",
    "Busy",
    "environment",
    "find_git",
    "git",
    "why",
    "line",
    "asked",
    "names",
    "in_groups",
    "feed",
    "too_old",
    "Lock",
    "Clone",
]

__all__ = list(_EXPORTS)
