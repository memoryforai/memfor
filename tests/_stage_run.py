"""One stage of `tests/_ci_gate.py` as a program: its limit, and what is printed of it."""

import os
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def in_time(argv, root, env, live, limit):
    """(exit code, output) of a stage. One that is over its limit has 124, and nothing
    that it has started goes on beside the next one."""
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))
    from agentware_lib.ops import programrun
    late = ""
    with tempfile.TemporaryFile() as out:
        try:
            code = programrun.run(argv, env, subprocess.DEVNULL, None if live else out,
                                  subprocess.STDOUT, limit, root)
        except subprocess.TimeoutExpired:
            code, late = 124, "\nended after %d seconds, it hung or was too slow\n" % limit
        out.seek(0)
        said = out.read().decode("utf-8", "replace") + late
    if live and late:
        sys.stdout.write(late)
    return code, said


def tail_of(output, lines):
    """The last few lines of a failed stage, indented, so CI logs stay readable."""
    kept = [ln for ln in output.splitlines() if ln.strip()][-lines:]
    return "".join("     | %s\n" % ln for ln in kept)
