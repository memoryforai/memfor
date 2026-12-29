"""A program that is killed in the middle, for the tests of what goes on where it was cut.

`cuts(work, before)` calls `work` again and again, each time cut one step later, and yields
after each cut; `before` puts all back to the beginning, and nobody cuts that. A step is
one change of the disk or one call of git. The cut comes once before the step and once
behind it: a kill can lie on both sides.
"""

from tests.unit.ops._gitenv_support import gitenv

import contextlib
import os
from unittest import mock

import agentware_lib.core.wholefile as wholefile  # noqa: E402

#: More steps than any work here has: then the counting itself is wrong.
MOST = 400


class Cut(BaseException):
    """As a kill: nothing in the code may catch it."""


@contextlib.contextmanager
def cut_at(step, behind):
    """The step with this number is cut. The dict says whether it was reached."""
    seen = {"steps": 0, "cut": False}

    def counted(do):
        def one_step(*words, **how):
            if seen["cut"]:             # a clean-up of the code: a kill leaves no time
                raise Cut()
            seen["steps"] += 1
            if seen["steps"] != step:
                return do(*words, **how)
            if behind:
                do(*words, **how)
            seen["cut"] = True
            raise Cut()
        return one_step

    places = ((os, "makedirs"), (os, "unlink"), (os, "replace"), (gitenv, "git"),
              (wholefile, "write_whole"))
    with contextlib.ExitStack() as patches:
        for owner, name in places:
            patches.enter_context(mock.patch.object(owner, name, counted(getattr(owner, name))))
        yield seen


def cuts(work, before):
    """Yield (step, behind) after each cut of work(), until work() comes to its end."""
    for behind in (False, True):
        for step in range(1, MOST):
            before()
            with cut_at(step, behind) as seen:
                try:
                    work()
                except Cut:
                    pass
            if not seen["cut"]:
                break
            yield step, behind
        else:
            raise AssertionError("the work has no end")


__all__ = ["Cut", "cut_at", "cuts"]
