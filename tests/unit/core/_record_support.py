"""A computer with teams, settings and living sessions, for the tests of the record."""

from tests.unit.core._session_support import HomeTestCase, IMPORTS, Session

import json
import os

import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord

#: What a program of a session says about it.
ASK = ("import agentware_lib.core.startrecord as startrecord\n"
       "print(startrecord.alive(startrecord.current()))")
CHAT = "0a1b2c3d-1111-4222-8333-444455556666"


class ComputerTestCase(HomeTestCase):
    """~/work holds the team ops. More teams and memories come with the helpers."""

    def setUp(self):
        super().setUp()
        self.settings = {"format": 1, "repositories": {}}
        self.ops = self.team("work", "ops", "id-ops")
        self.shop = self.folder("shop")

    def team(self, repo, name, number, mine=True):
        """A folder of a team; `mine`: it stands in my settings too."""
        root = self.folder(repo)
        folder = self.folder(repo, "teams", name)
        self.write(folder + "/.team-id", number + "\n")
        self.write(folder + "/note.md", "marker of %s\n" % name)
        path = root + "/teams/registry.json"
        rows = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)["members"]
        self.registry(root, rows + [{"user": "ana", "team": name}])
        if mine:
            about = self.settings["repositories"].setdefault(
                repo, {"folder": root, "me": "ana", "teams": {}})
            about["teams"][number] = name
            self.save_settings()
        return folder

    def registry(self, root, rows):
        self.write(root + "/teams/registry.json",
                   json.dumps({"version": 1, "teams": [], "members": rows}))

    def save_settings(self):
        self.write(os.path.join(startrecord.home(), "settings.json"),
                   json.dumps(self.settings))

    def given(self, **change):
        return dict({"KIND": "chat", "ROLE": "work", "TEAM_ID": "id-ops", "TEAM": "ops",
                     "REPO_NAME": "work", "REPO": os.path.join(self.tmp, "work"),
                     "MEMORY": self.ops, "ME": "ana", "HARNESS": "claude",
                     "PROGRAM": "/usr/bin/claude", "ENGINE": paths.REPO_ROOT,
                     "PROJECT": self.shop, "WHY": "typed"}, **change)

    def session(self, **change):
        """(a living harness, its record)."""
        harness = Session(self)
        return harness, startrecord.write(self.given(**change), pid=harness.pid)

    def files(self):
        """Every file of this computer with its bytes, and every folder."""
        out = {}
        for folder, _, names in os.walk(self.tmp):
            out[folder] = None
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    out[path] = f.read()
        return out


__all__ = ["ASK", "CHAT", "ComputerTestCase", "IMPORTS", "Session"]
