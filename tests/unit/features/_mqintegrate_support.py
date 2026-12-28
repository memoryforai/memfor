"""Shared header for the `test_mqintegrate` suite — task 99 wave 7.

Holds every import, fixture builder, seam-restoring base class and helper the
two parts share, so neither part duplicates a definition and the two cannot
drift. Split out because the wave's owning unit file for `mqintegrate` outgrew
the 600-line corpus cap; the seam is the one the module itself has — the QUEUE
(`test_mqintegrate`: the option surface, the dry run, the branch preflight, the
gate runner, the emitter and the parent loop) and the SINGLE LANE
(`test_mqintegrate_lane`: the ordered pipeline one lane runs through).

`SeamRestoringTest` lives here rather than in either part on purpose: both inject
into module-level seams, and a seam that is not put back does not fail its own
file, it silently changes a later one. So `patch` restores what it replaces; there
is no list of seams that could miss one.
"""

from tests._paths import TESTS_DIR

import io
import contextlib
import json
import os
import sys
import unittest

HERE = TESTS_DIR
REPO = os.path.dirname(HERE)
if os.path.join(REPO, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "scripts"))

import agentware_lib.features.fanout as fanout  # noqa: E402
import agentware_lib.ops.kbgit as kbgit  # noqa: E402
import agentware_lib.features.fanoutmq.mqbranch as mqbranch  # noqa: E402
import agentware_lib.features.fanoutmq.mqintegrate as mqi  # noqa: E402


class _Args(object):
    """An argparse.Namespace stand-in whose attributes are exactly the ones set."""

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def _raiser(label):
    """A seam that raises when reached — the only way to assert a SHORT-CIRCUIT.
    A skip that returns the same row whether or not the work ran is not
    falsifiable by its return value."""
    def _fn(*_a, **_k):
        raise AssertionError("reached: %s" % label)
    return _fn


def _capture(fn, *a, **k):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rv = fn(*a, **k)
    return rv, out.getvalue(), err.getvalue()


def _rec(feature="alpha", **kw):
    rec = {"feature": feature, "feat_branch": "feat/%s" % feature,
           "kb_branch": "kb/%s" % feature,
           "worktree": "/wt/%s/pkg" % feature, "kb_path": "/wt/%s/kb" % feature,
           "env_file": "/env/%s.env" % feature, "repo": "/pkg", "kb_repo": "/kb"}
    rec.update(kw)
    return rec


def _reg(*features, **kw):
    return {"lanes": {f: _rec(f, **kw) for f in features}}


OPTS = {"fmt_json": False, "dry": False, "integration": "integration",
        "base": None, "kb_base": None, "requested": [], "gates": []}


def _opts(**kw):
    o = dict(OPTS)
    o.update(kw)
    return o


class SeamRestoringTest(unittest.TestCase):
    """`patch` puts back whatever it replaced. The seams are re-read from the module
    on each call inside the product, so a leaked patch would silently change a LATER
    file's result rather than this one's: a leaked `_index_lock` once let every
    later writer of the same process go on without a lock."""

    def patch(self, mod, name, value):
        self.addCleanup(setattr, mod, name, getattr(mod, name))
        setattr(mod, name, value)
