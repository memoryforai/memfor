"""A home of its own with settings, repositories and teams, for the tests of who decides.

Shared by the unit files of `agentware_lib.core.config.mysettings`, `oldplace` and
`whichteam`. The environment holds nothing of the person, and the config.env of
before lies in the temporary home too.
"""

from tests._paths import REPO_ROOT

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.mysettings as mysettings  # noqa: E402

#: What a test needs to start a program.
KEPT = ("PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR")


class HomeTestCase(unittest.TestCase):
    """An empty home. Nothing is set up in it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-settings-",
                                          ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.home = self.folder("home")
        env = {k: v for k, v in os.environ.items() if k.upper() in KEPT}
        self.env = dict(env, HOME=self.home, USERPROFILE=self.home)
        self.old_config = os.path.join(self.home, ".agentware", "config.env")
        for patch in (mock.patch.dict(os.environ, self.env, clear=True),
                      mock.patch.object(config, "CONFIG_PATHS", (
                          self.old_config, os.path.join(self.tmp, "no-config.env")))):
            patch.start()
            self.addCleanup(patch.stop)

    # --- making things
    def folder(self, *names):
        path = os.path.join(self.tmp, *names)
        os.makedirs(path, exist_ok=True)
        return path

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def read(self, path):
        with open(path, "rb") as f:
            return f.read()

    def repository(self, name, me="ana", teams=(), others=()):
        """`<tmp>/<name>` with these teams of mine and of others, each with its id."""
        root = self.folder(name)
        self.registry(root, [(t, me) for t in teams] + [(t, "bo") for t in others])
        for team in list(teams) + list(others):
            self.team(root, team, "id-%s-%s" % (name, team))
        return root

    def team(self, root, name, id_=None):
        """The folder of a team with one note in it."""
        folder = os.path.join(root, "teams", name)
        self.write(os.path.join(folder, "learnings", "one.md"), "a note\n")
        if id_:
            self.write(os.path.join(folder, ".team-id"), id_ + "\n")
        return folder

    def registry(self, root, rows):
        self.write(os.path.join(root, "teams", "registry.json"), json.dumps({
            "version": 1, "teams": [{"name": t} for t in dict(rows)],
            "members": [{"team": t, "user": u} for t, u in rows]}))

    def enter(self, name, me="ana", teams=()):
        """The row of a repository in the settings."""
        return {"folder": os.path.join(self.tmp, name), "me": me,
                "teams": {"id-%s-%s" % (name, t): t for t in teams}}

    def settings(self, **data):
        self.write(mysettings.path(), json.dumps(dict({"format": 1}, **data)))

    # --- looking
    def everything(self):
        """Every file and folder below the test's folder, with what is in it."""
        found = {}
        for here, _folders, files in os.walk(self.tmp):
            found[here] = None
            for name in files:
                found[os.path.join(here, name)] = self.read(os.path.join(here, name))
        return found
