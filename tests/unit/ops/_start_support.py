"""A computer with several memories and the record of one start, for the tests of what a
harness is opened with. The options are made from files only: no process lives here."""

from tests.unit.core._record_support import ComputerTestCase

import json
import os

import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.skilllock as skilllock


class StartTestCase(ComputerTestCase):
    """~/work holds the team ops, which is mine and which the start is for."""

    def setUp(self):
        super().setUp()
        self.engine = self.folder("engine")
        self.work = os.path.join(self.tmp, "work")

    def more_memories(self):
        """Teams ui and web beside mine, a second repository and a flat memory."""
        self.ui = self.team("work", "ui", "id-ui")
        self.web = self.team("work", "web", "id-web", mine=False)
        self.write(self.work + "/shared/rules.md", "marker of shared\n")
        self.write(self.work + "/README.md", "about all teams\n")
        self.other = self.team("home", "own", "id-own")
        self.flat = self.folder("old-notes")
        self.write(self.flat + "/.initialized", "\n")
        self.settings["flat"] = self.flat
        self.save_settings()

    def loaded(self):
        return json.loads(json.dumps(self.settings))

    def record(self, **change):
        return startrecord.write(self.given(**dict({"ENGINE": self.engine}, **change)),
                                 pid=os.getpid())

    def private(self, number):
        return os.path.join(paths.memfor_home(), "private", number)

    def skill(self, name, folder=None, **row):
        """An approved skill as `skill sync` notes it."""
        lock = os.path.join(self.home, "skills.lock.json")
        os.environ["AGENTWARE_SKILLS_LOCK_PATH"] = lock
        try:
            with open(lock, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            data = {"schema": 1, "skills": {}}
        folder = folder or os.path.join(self.home, ".claude", "skills")
        self.write(os.path.join(folder, name, "SKILL.md"),
                   "---\nname: %s\ndescription: marker of skill %s\n---\nText.\n" % (name, name))
        data["skills"][name] = dict({
            "status": "installed", "harness_dir": folder,
            "tree_sha256": skilllock._skill_tree_sha256(os.path.join(folder, name))}, **row)
        self.write(lock, json.dumps(data))
        return os.path.join(folder, name)

    def held(self, name, memory):
        """The skill in a memory, with the text that skill() approves."""
        return self.write(os.path.join(memory, "skills", name, "SKILL.md"), "---\nname: %s\n"
                          "description: marker of skill %s\n---\nText.\n" % (name, name))


__all__ = ["StartTestCase"]
