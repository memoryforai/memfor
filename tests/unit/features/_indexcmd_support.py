"""Shared fixture of the `features/indexcmd` unit files, split at the 600-line cap.

`test_indexcmd.py` drives the six handlers, `test_indexcmd_answers.py` the
questions of `index sync --fix`. Both stand the same scratch knowledge dir up.
Not a test module: it holds no test of its own.
"""

from tests._paths import TESTS_DIR

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = TESTS_DIR
REPO = os.path.dirname(HERE)
if os.path.join(REPO, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "scripts"))

import agentware_lib.core.config as config                     # noqa: E402
import agentware_lib.features.indexcmd as IC                   # noqa: E402


class _Args(object):
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


@contextlib.contextmanager
def _captured():
    out, err = io.StringIO(), io.StringIO()
    real_out, real_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        yield out, err
    finally:
        sys.stdout, sys.stderr = real_out, real_err


class _Tty(io.StringIO):
    def isatty(self):
        return True


class _NotTty(io.StringIO):
    def isatty(self):
        return False


class IndexCmdCase(unittest.TestCase):
    """A scratch KB with two unindexed files and one indexed entry."""

    def setUp(self):
        self.kdir = tempfile.mkdtemp(prefix="agentware-test-indexcmd-")
        self.addCleanup(shutil.rmtree, self.kdir, True)
        _write(os.path.join(self.kdir, "learnings/known.md"),
               "---\nid: learn-known\n---\nbody\n")
        _write(os.path.join(self.kdir, "learnings/loose-one.md"), "# loose one\n")
        _write(os.path.join(self.kdir, "references/loose-two.md"), "# loose two\n")
        _write(os.path.join(self.kdir, "index.json"), json.dumps({
            "entries": [{"id": "learn-known", "title": "Known",
                         "category": "learnings", "path": "learnings/known.md",
                         "tags": ["known"], "created": "2026-01-01",
                         "summary": "s", "last_verified": "2026-01-01"}],
            "tags": {"known": ["learn-known"]}, "generation": 1,
        }, indent=2) + "\n")
        self._real_require = config.require_knowledge_dir
        config.require_knowledge_dir = lambda: self.kdir
        self.addCleanup(setattr, config, "require_knowledge_dir",
                        self._real_require)
        self._real_stdin = sys.stdin
        sys.stdin = _NotTty("")
        self.addCleanup(setattr, sys, "stdin", self._real_stdin)

    def read_index(self):
        with open(os.path.join(self.kdir, "index.json"), encoding="utf-8") as f:
            return json.load(f)

    def sync(self, **kw):
        args = _Args(**dict(dict(fix=False, format="text"), **kw))
        with _captured() as (out, err):
            rc = IC.cmd_index_sync(args)
        return rc, out.getvalue(), err.getvalue()

    def patch(self, name, value):
        real = getattr(IC.index, name)
        setattr(IC.index, name, value)
        self.addCleanup(setattr, IC.index, name, real)
