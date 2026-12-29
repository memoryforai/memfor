"""agentware_lib.ops.programrun — another program, with a limit that holds (layer: ops).

Owns: run(), which starts a program, waits for it and leaves nothing behind that was to
end; answer(), the same for a question with a short answer; and NotStarted.
Does NOT own: how it is started and ended, and what ends with us on Windows: the same
place as for git (agentware_lib.ops.gitenv); the harness of a session, which has the
terminal of the person (agentware_lib.ops.startcmd).
Layer deps: ops -> ops.gitenv.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

`subprocess.run(…, timeout=…)` with pipes ends only the program itself and then reads its
pipes to the end. Has that program started another one, which is how npm puts Claude Code
and Codex on a computer, then this one holds the pipe, and the limit never comes.
"""

import subprocess
import tempfile

import agentware_lib.ops.gitenv as gitenv


class NotStarted(OSError):
    """str() is why, without the name of the program in front."""


def run(command, env, given, out, err, limit, folder=None):
    """Start it, wait for it, and leave nothing behind that we were to end -> its code.

    `given`, `out` and `err` are files: a program that it leaves behind, or a kept
    connection, may hold a pipe open for hours, and whoever reads the pipe waits as long.
    With a `limit` in seconds it has no terminal to ask at, and it is ended with all that
    it has started: subprocess.TimeoutExpired. NotStarted: it never ran.
    """
    try:
        return gitenv._run(command, env, given, out, err, limit, folder)
    except gitenv.GitError as exc:      # the reason begins with the name of a git
        raise NotStarted(str(exc)[len("git "):]) from exc


def answer(command, limit, env=None, folder=None):
    """What it prints, without an input: a CompletedProcess with bytes. NotStarted, or
    subprocess.TimeoutExpired after `limit` seconds."""
    with tempfile.TemporaryFile() as given, tempfile.TemporaryFile() as out, \
            tempfile.TemporaryFile() as err:
        code = run(command, env, given, out, err, limit, folder)
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(command, code, out.read(), err.read())


_EXPORTS = [
    "NotStarted",
    "run",
    "answer",
]

__all__ = list(_EXPORTS)
