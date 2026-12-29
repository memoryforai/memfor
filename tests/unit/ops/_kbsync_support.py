"""Shared header for the `test_kbsync` suite — task 99 wave 8.

Holds every import, stand-in, seam-restoring base class and helper the two
parts share, so neither part duplicates a definition and the two cannot drift.
The seam is the one the MODULE itself has: the nothing-lost gate (`test_kbsync`)
and the CLI HANDLERS (`test_kbsync_handlers`: the shared precondition chain and
what each handler answers).

`SeamRestoringTest` lives here rather than in either part on purpose: it names
every module-level seam this suite injects into, and a second copy is exactly
the duplication that would let one part forget a seam the other restores — and
a forgotten seam does not fail its own file, it silently changes a later one.
"""

from tests._paths import TESTS_DIR

import contextlib
import io
import os
import sys
import unittest

HERE = TESTS_DIR
REPO = os.path.dirname(HERE)
if os.path.join(REPO, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "scripts"))

import agentware_lib.knowledge.index as index  # noqa: E402
import agentware_lib.ops.kbgit as kbgit  # noqa: E402
import agentware_lib.ops.kbsync as kbsync  # noqa: E402
import agentware_lib.ops.staging as staging  # noqa: E402
import agentware_lib.ops.typedword as typedword  # noqa: E402


class _Args(object):
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def _raiser(label):
    """A seam that raises when reached — the only way to assert a SHORT-CIRCUIT.
    An arm that returns the same value whether or not the later work ran is not
    falsifiable by its return value alone."""
    def _fn(*_a, **_k):
        raise AssertionError("reached: %s" % label)
    return _fn


def _capture(fn, *a, **k):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rv = fn(*a, **k)
    return rv, out.getvalue(), err.getvalue()


class SeamRestoringTest(unittest.TestCase):
    """Restores every module-level seam this file injects into.

    The originals are captured in `setUp` BEFORE any test patches anything, so
    a cleanup can never reinstall a mutant — a cleanup registered after its own
    patch captures the ALREADY-PATCHED value, passes in its own test, and
    reddens an innocent later one instead.
    """

    def setUp(self):
        self._saved = [
            (kbsync, "kb_nothing_lost_gate", kbsync.kb_nothing_lost_gate),
            (typedword, "push", typedword.push),
            (typedword, "folder_again", typedword.folder_again),
            (kbsync, "_resolve_sync_target", kbsync._resolve_sync_target),
            # A MODULE-alias seam. A leaked one is silent: the next file asks the
            # settings of this one.
            (kbsync, "config", kbsync.config),
            (staging, "git_entry_ids_at_ref", staging.git_entry_ids_at_ref),
            (index, "build_index_from_frontmatter",
             index.build_index_from_frontmatter),
            (index, "validate_index", index.validate_index),
            (kbgit, "git_is_work_tree", kbgit.git_is_work_tree),
            (kbgit, "git_has_server", kbgit.git_has_server),
            (kbgit, "git_toplevel", kbgit.git_toplevel),
        ]
        for mod, name, val in self._saved:
            self.addCleanup(setattr, mod, name, val)
