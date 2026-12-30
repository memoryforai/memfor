"""agentware_lib.ops.gitlogin — does the login work where memfor calls git? (layer: ops).

Owns: can_reach(address), which tries it once, and Reach, its answer: git's reason,
or the names of the variables that the person's login needs and memfor does not
hand on.
Does NOT own: what git gets to see (agentware_lib.ops.gitenv, whose environment is
tried here); the sentence for the person (agentware_lib.core.say.login_needs).
Layer deps: ops -> core (filelock, for a folder that is busy on Windows) and
ops.gitenv.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
"""

import collections
import os
import tempfile
import time

import agentware_lib.core.filelock as filelock
import agentware_lib.ops.gitenv as gitenv

#: ok: memfor's git reaches the address. reason: git's, if not. names: it would
#: with these variables of the person's terminal, which memfor does not pass on.
#: works_in_terminal is true without names if there was no time left to find them.
Reach = collections.namedtuple("Reach", "ok reason works_in_terminal names")


class _TooLate(Exception):
    pass


def can_reach(address, limit=30):
    """Try `git ls-remote` once in memfor's environment -> Reach.

    If only the person's whole environment gets through, the variables that make
    the difference are found by trying. Without this such a person would read
    "not sent yet" for ever. No value of a variable is kept or shown.
    """
    ours = gitenv.environment()
    end = time.monotonic() + 6 * limit

    def attempt(env):
        empty = tempfile.mkdtemp()  # no settings of a project
        try:
            return gitenv.git(empty, "ls-remote", "--", address, ok=False, limit=limit,
                              env=env)
        finally:  # Windows: a program that is just ending still stands in it
            try:
                filelock.retry_busy(os.rmdir, empty)
            except OSError:
                pass

    first = attempt(ours)
    if first.returncode == 0:
        return Reach(True, None, True, [])
    known = {k.upper() for k in ours} if os.name == "nt" else ours
    more = {k: v for k, v in os.environ.items() if k not in known}

    def works(some):
        if time.monotonic() > end:
            raise _TooLate()
        return attempt({**{k: more[k] for k in some}, **ours}).returncode == 0

    try:
        if not works(list(more)):
            return Reach(False, gitenv.why(first), False, [])
        if works([]):  # git has handed the login to the person's password store
            return Reach(True, None, True, [])
        return Reach(False, gitenv.why(first), True, _needed(works, sorted(more)))
    except _TooLate:
        return Reach(False, gitenv.why(first), True, [])


def _needed(works, some):
    """The few of `some` without which works() says no, found by halving.

    It is known that works() says no without any and yes with all of them.
    """
    need = []
    while some:
        low, high = 0, len(some)  # works with the first `high`, not with `low`
        while high - low > 1:
            middle = (low + high) // 2
            if works(need + some[:middle]):
                high = middle
            else:
                low = middle
        need.append(some[high - 1])
        some = some[:high - 1]
        if works(need):
            break
    return sorted(need)


_EXPORTS = [
    "Reach",
    "can_reach",
]

__all__ = list(_EXPORTS)
