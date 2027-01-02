"""A chat that is locked to one of two teams, for tests that let it write (test support).

Two teams lie in one repository with a server, and a colleague has a clone of his own.
type() runs one command in the chat, or in a terminal of the same person.
"""

from tests.unit.ops._send_support import SendTestCase

import contextlib
import io
import json
import os
import sys
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.saver as saver


class ChatTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        for team in ("ops", "ui"):
            self.note(team, ".initialized", "x\n")
        self.put("teams/registry.json", json.dumps({
            "version": 1, "teams": [{"name": "ops"}, {"name": "ui"}],
            "members": [{"team": t, "user": "ana"} for t in ("ops", "ui")]}))
        self.by_hand("the members")
        self.git("push", "-q")
        self.write_settings()
        self.addCleanup(wholefile.begin)
        self.addCleanup(saver.FAULTS.clear)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder("shop"))
        program = self.write(os.path.join(self.tmp, "claude"), "")
        self.given = {
            "KIND": "chat", "ROLE": "work", "TEAM_ID": "id-ops", "TEAM": "ops",
            "REPO_NAME": "work", "REPO": self.repo, "MEMORY": self.path("teams/ops"),
            "ME": "ana", "HARNESS": "claude", "PROGRAM": program, "WHY": "typed"}

    def write_settings(self):
        os.makedirs(os.path.dirname(mysettings.path()), exist_ok=True)
        self.write(mysettings.path(), json.dumps({"format": 1, "repositories": {"work": {
            "folder": self.repo, "me": "ana", "teams": {"id-ops": "ops", "id-ui": "ui"}}}}))

    def type(self, *words, chat=True):
        """(exit code, all it says) of one command, in the chat or in a terminal."""
        out = io.StringIO()
        # This program is the harness of the chat as long as the record is there.
        record = startrecord.write(self.given, pid=os.getpid()) if chat else None
        inside = startrecord.handover(record) if chat else {}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), \
                mock.patch.object(sys, "stdin", io.StringIO("")), \
                mock.patch.dict(os.environ, inside):
            code = cli.main(list(words))
        if chat:
            self.assertTrue(startrecord.forget(record))
        return code, out.getvalue()
