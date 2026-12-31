"""agentware_lib.ops.programrun — a program, with a limit that holds (layer: ops).

Owns: run(), which starts a program, waits for it and leaves nothing behind that was to
end; answer(), the same for a question with a short answer; NotStarted; and what ends
with us on Windows, where it lies in a job object.
Does NOT own: what git gets to see (agentware_lib.ops.gitenv, which starts it through
here); the harness of a session, which has the terminal of the person
(agentware_lib.ops.startcmd).
Layer deps: ops -> none.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

`subprocess.run(…, timeout=…)` with pipes ends only the program itself and then reads its
pipes to the end. Has that program started another one, which is how npm puts Claude Code
and Codex on a computer, then this one holds the pipe, and the limit never comes.
"""

import contextlib
import os
import signal
import subprocess
import tempfile
import threading

_SUSPENDED = 0x4  # CREATE_SUSPENDED, which subprocess does not name


class NotStarted(OSError):
    """str() is why, without the name of the program in front."""


def run(command, env, given, out, err, limit, folder=None):
    """Start it, wait for it, and leave nothing behind that we were to end -> its code.

    `given`, `out` and `err` are files: a program that it leaves behind, or a kept
    connection, may hold a pipe open for hours, and whoever reads the pipe waits as long.
    With a `limit` in seconds it has no terminal to ask at, and it is ended with all that
    it has started: subprocess.TimeoutExpired. NotStarted: it never ran.
    """
    if os.name != "nt":
        return _started(command, env, given, out, err, limit, folder, None)
    with _none_outlives_us():
        return _started(command, env, given, out, err, limit, folder, _Job())


def _started(command, env, given, out, err, limit, folder, job):
    try:
        # close_fds: no lock of ours is handed on. Windows starts it standing
        # still, so that it can start nothing before it is in the job.
        try:
            child = subprocess.Popen(
                command, stdin=given, stdout=out, stderr=err, env=env, close_fds=True,
                cwd=folder, start_new_session=bool(limit) and not job,
                creationflags=_SUSPENDED if job else 0)
        except OSError as exc:
            raise NotStarted("cannot be started: %s" % (exc.strerror or exc)) from exc
        try:
            if job:
                job.take(child)
            return child.wait(limit)
        except subprocess.TimeoutExpired:
            _end(child, job, group=True)
            raise
        except BaseException:  # Ctrl-C too: nothing goes on without its parent
            _end(child, job, group=bool(limit))
            raise
    finally:
        if job:
            job.close()


def _end(child, job, group):
    """End the program, and with `group` or a job all that it has started."""
    try:
        if job:
            job.end()
        elif group:
            os.killpg(child.pid, signal.SIGKILL)
    except OSError:  # it has ended by itself in this moment
        pass
    child.kill()
    child.wait()


#: Windows: the job in which this process itself lies, and how many programs run in it.
_ours, _running, _change = None, 0, threading.Lock()


@contextlib.contextmanager
def _none_outlives_us():
    """Whatever is started in here ends when this process is killed, from its first moment.

    The job of a program is not enough: it takes it only after that has been made. A kill
    in between left one behind that stood still for ever, in no job, and each later save
    saw a git at work. What a job holds, its new programs lie in at once, so this process
    goes into one too. Outside of here that job ends nothing.
    """
    global _ours, _running
    with _change:
        if _ours is None:
            _ours = _Job(_Job.MAY_LEAVE)
            with contextlib.suppress(NotStarted):  # a job around us forbids it: as before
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
    """Windows: a program that ends with its parent.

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
            raise NotStarted("cannot be tied to memfor: %s"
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
def answer(command, limit, env=None, folder=None, inp=None):
    """What it prints: a CompletedProcess with bytes. `inp`: its input, bytes. NotStarted,
    or subprocess.TimeoutExpired after `limit` seconds, with what it had printed by then.
    """
    try:
        with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as out, \
                tempfile.TemporaryFile() as err:
            given.write(inp or b"")
            given.seek(0)
            return _answered(command, env, given, out, err, limit, folder)
    except NotStarted:
        raise
    except OSError as exc:  # a full disk has no room for the three files either
        raise NotStarted("cannot be started: %s" % (exc.strerror or exc)) from exc


def _answered(command, env, given, out, err, limit, folder):
    late = None
    try:
        code = run(command, env, given, out, err, limit, folder)
    except subprocess.TimeoutExpired as exc:
        late = exc
    out.seek(0)
    err.seek(0)
    if late:
        late.output, late.stderr = out.read(), err.read()
        raise late
    return subprocess.CompletedProcess(command, code, out.read(), err.read())


_EXPORTS = [
    "NotStarted",
    "run",
    "answer",
]

__all__ = list(_EXPORTS)
