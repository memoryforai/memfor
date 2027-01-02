"""`memfor setup` for somebody who has used memfor for a long time.

Two installations in the form of real ones (`_setup_before_support.py`). What a person had
stays as it is, byte for byte, and the way back leads to where they were.
"""

from tests.integration._setup_before_support import Shapes
from tests.integration.test_setup import TypedCase
from tests.unit.features._setup_support import SetupTestCase, shown
from tests.unit.ops._cut_support import put, remove, stands

import json
import os
import unittest

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.features.setupfound as setupfound

#: What somebody types who knows nothing of `memfor setup`.
OLD_WORDS = ("config --knowledge-dir-only", "query --category learnings",
             "recall 'a note'", "team list")


class FoundTest(Shapes, TypedCase):
    """In real processes, for the variables of a launcher are read there."""

    def old_words(self, **env):
        return [self.type(self.ours("agentware") + " " + words, **env)[0]
                for words in OLD_WORDS]

    def test_plain_settings(self):
        self.plain()
        old, before = self.old_words(), self.everything()
        self.type(self.ours() + " setup", code=125)      # it asks, and nobody is there
        self.assertEqual(self.changed(before), [])
        _, said = self.type(self.ours() + " setup --yes")
        self.assertEqual(self.not_ours(before), [])
        data = self.data()
        self.assertEqual(sorted(data["repositories"]["work"]["teams"].values()), ["ops", "ui"])
        self.assertEqual(json.loads(self.type(self.ours() + " status --json")[0])["team"],
                         "ops")                          # the one that config.env names
        for part in (shown("chats still open the old way from ~/.zshrc"),
                     setupfound.alias("WORK_AW", True), setupfound.alias("PLAN_AW"),
                     "own? Let it call:", "drop MEMFOR_*",
                     "take no messages from other chats, not even from those of the same",
                     "has to name one of them, or it saves nothing", "agentware:  --team ops"):
            self.assertIn(part, said)
        # Only there somebody could expect a wall, and this version has none.
        self.assertEqual("by a guard only, not by Windows" in said, os.name == "nt")
        again = self.everything()
        _, said = self.type(self.ours() + " setup --yes")
        self.assertEqual(self.changed(again), [])
        self.assertNotIn("own? Let it call:", said)
        self.assertNotIn("take no messages", said)
        self.assertNotIn("name one of them", said)
        self.assertIn("chats still open the old way", said)
        self.assertEqual(self.old_words(), old)

    def test_the_way_back(self):
        for shape in (self.plain, self.private):
            with self.subTest(shape=shape.__name__):
                for made in (self.home + "/work", self.tmp + "/work.git",
                             self.home + "/.memfor"):
                    remove(made)
                self.env = {}
                shape()
                env = {k: v for k, v in self.env.items() if k.startswith("AGENTWARE")}
                old, before = self.old_words(**env), self.everything()
                self.type(self.ours() + " setup --yes", **env)
                path = mysettings.path()
                os.rename(path, path + ".old")
                self.assertEqual(self.old_words(**env), old)
                self.type(self.ours() + " --team ops", code=125, **env)
                self.assertEqual(self.not_ours(before), [])
                # And forward again: the same settings as before the way back.
                self.type(self.ours() + " setup --yes", **env)
                self.assertEqual(self.read(path), self.read(path + ".old"))

    def test_a_launcher_with_hooks_of_its_own(self):
        self.private()
        env, before = self.env, self.everything()
        self.type(self.ours() + " setup --yes", **env)
        self.assertEqual(self.not_ours(before), [])
        self.assertEqual(self.data()["switches"], self.config)
        self.assertIn("pre-commit", self.read(self.home + "/hooks.log").decode())
        self.assertIn(b"pre-push", self.read(self.home + "/hooks.log"))
        out, _ = self.type(self.ours() + " status --json", **env)
        self.assertEqual(json.loads(out)["memory"], os.path.join(self.root, "teams", "ops"))
        again = self.everything()
        self.type(self.ours() + " setup --yes", **env)
        self.assertEqual(self.changed(again), [])

    def test_the_settings_of_the_launcher_go_on(self):
        """Its variable is not set in this terminal. Sending that was off stays off, and a
        skill that a person approves is one that the chats of the team know."""
        self.private()
        self.type(self.ours() + " setup --yes", **self.env)
        ours = self.ours("agentware") + " --team ops "
        _, said = self.type(ours + "learn --topic tea --summary s --tags a --content c")
        self.assertIn("saved: teams/ops/learnings/tea.md", said)
        self.assertNotIn("tea.md", self.git(self.tmp, "--git-dir", self.hub, "ls-tree", "-r",
                                            "--name-only", "main"))
        for name, line in (("tidy", ours), ("mend", self.ours("agentware") + " ")):
            self.write(self.root + "/teams/ops/skills/%s/SKILL.md" % name, "---\nname: %s\n"
                       "description: Tidy the shop when asked to.\n---\n\n# Tidy\n\nSweep.\n" % name)
            self.type(line + "skill sync --approve " + name)
            self.assertIn("installed: ", self.type(line + "skill sync --status-line")[0])
        rows = json.loads(self.read(self.config + "/skills.lock.json"))["skills"]
        self.assertEqual({name: row["status"] for name, row in rows.items()},
                         {"tidy": "installed", "mend": "installed"})
        self.assertEqual(len({row["team_id"] for row in rows.values()}), 1)
        self.assertFalse(os.path.exists(self.home + "/.agentware/skills.lock.json"))

    def test_a_hook_that_says_no(self):
        self.private()
        path = self.write(self.root + "/.git/hooks/pre-commit",
                          "#!/bin/sh\necho no ids here >&2\nexit 1\n")
        os.chmod(path, 0o755)
        _, said = self.type(self.ours() + " setup --yes", **self.env)
        self.assertIn("no ids here", said)
        self.assertIn("work", self.data()["repositories"])

    def test_the_old_memory_has_moved(self):
        """The line that memfor prints then, typed with the new folder in it."""
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.old_notes())
        self.write(self.notes + "/MAIN.md", "# mine\n")
        self.type(self.ours() + " setup --yes")
        new = os.path.join(self.home, "drive", "notes")
        os.makedirs(os.path.dirname(new))
        os.rename(self.notes, new)
        _, said = self.type(self.ours("agentware") + " recall note", code=125)
        line = self.line(said, "config --set-knowledge-dir")
        self.type_printed(line.replace("NEW-FOLDER", new.replace(os.sep, "/")))
        self.assertEqual(self.data()["flat"], new)
        found, _ = self.type(self.ours("agentware") + " config --knowledge-dir-only")
        self.assertEqual(found.strip(), new)
        # The folder of a team is no memory of the old kind, so there it changes nothing.
        self.write(self.root + "/teams/ui/MAIN.md", "# ui\n")
        self.type('%s config --set-knowledge-dir "%s/teams/ui"' % (
            self.ours("agentware"), self.root.replace(os.sep, "/")))
        self.assertEqual(self.data()["flat"], new)

    def test_the_lines_open_a_chat(self):
        """The line for the shell, typed by the shell that has it."""
        self.plain()
        _, said = self.type(self.ours() + " setup --yes")
        lines = [t.strip() for t in said.splitlines() if t.strip().startswith("alias ")]
        self.assertEqual(len(lines), 2)
        for line, name in zip(lines, ("WORK_AW", "PLAN_AW")):
            self.type("shopt -s expand_aliases\n%s\n%s" % (line, name), code=9,
                      folder=self.folder("home", "shop"))   # the stand-in has run


class KilledTest(Shapes, SetupTestCase):

    def test_at_any_step(self):
        """The next call finishes it. Until then every old command works as before."""
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.old_notes())
        stand = os.path.join(self.tmp, "stand")
        hub = os.path.join(self.tmp, "hub-stand")
        put(self.home, stand)
        put(self.hub, hub)
        before = self.everything()
        self.done("--yes")
        whole = self.data()
        put(stand, self.home)
        put(hub, self.hub)
        seen = 0
        for step in stands(lambda: self.setup("--yes"), self.home, self.hub):
            with self.subTest(step=step):
                self.killed()
                self.assertEqual(whichteam.decide(whichteam.READ).memory, self.notes)
                over = "harnesses" in (mysettings.load() or {})
                said = self.done("--yes")
                self.assertEqual("own? Let it call:" in said, not over)
                self.assertEqual(self.data(), whole)
                self.assertEqual([p for p in self.not_ours(before) if ".tmp-" not in p], [])
                self.assertIn("teams/ops/.team-id", self.git(
                    self.tmp, "--git-dir", self.hub, "ls-tree", "-r", "--name-only", "main"))
                seen += 1
        self.assertGreater(seen, 40)


if __name__ == "__main__":
    unittest.main()
