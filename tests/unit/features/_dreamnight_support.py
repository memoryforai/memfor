"""One night in a memory that a colleague writes in too: `self.ops` is the folder that
the steps get, `self.he` the colleague. Both halves of saving are switched on.
"""

import os
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.saverundo as saverundo  # noqa: E402
from agentware_lib.features.dreamsteps import dreamgit  # noqa: E402

__all__ = ["NightTestCase", "OPS_LIST", "dreamgit", "gitenv", "lines", "mock",
           "saverundo"]


class NightTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        self.addCleanup(saver.FAULTS.clear)
        self.ops = self.path("teams/ops")
        os.environ.update(AGENTWARE_KB_AUTOCOMMIT="1", AGENTWARE_KB_PUSH="1")
        self.first_save()

    def open_rebase(self):
        """A person has begun a rebase by hand and stands in its clash."""
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        self.git("commit", "-q", "-am", "mine")
        self.git("fetch", "-q")
        gitenv.git(self.repo, "rebase", "origin/main", ok=False)
        self.assertEqual(saverundo.opened(gitenv.Clone(self.repo)).work, "rebase")

    def assertUntouched(self, step, result):
        """The step has left the open rebase, its files and the folder alone."""
        state = (self.git("rev-parse", "HEAD"), self.git("status", "--porcelain"),
                 self.read(OPS_LIST))
        again = step(self.ops, False)
        self.assertEqual(again, result)
        self.assertEqual(state, (self.git("rev-parse", "HEAD"),
                                 self.git("status", "--porcelain"), self.read(OPS_LIST)))
        self.assertTrue(os.path.isdir(self.path(".git/rebase-merge")))
        self.assertNotRegex(str(result), r"--abort|reset|checkout")
