"""`memfor setup` for somebody who has used memfor for a long time.

Two installations in the form of real ones, all of it invented: one with plain config.env
and team keys, one with a launcher, hooks and a folder of settings of their own. What a
person had stays as it is, byte for byte, and the way back leads to where they were.
"""

from tests.integration.test_setup import NAME, TypedCase
from tests.unit.features._setup_support import SetupTestCase, gitenv, placesetup, shown
from tests.unit.ops._cut_support import put, remove, stands

import json
import os
import unittest
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.features.setupfound as setupfound

SHELL = """# mine
export EDITOR=vi
export AGENTWARE_ORG_ROOT="{root}"   # set by hand
export AGENTWARE_TEAM=ops
alias WORK_AW='(cd ~/aw && claude --agent agentware-execution --dangerously-skip-permissions)'
alias PLAN_AW='(cd ~/aw && claude --agent agentware-planner)'
"""
CLAUDE = """{
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 ~/sync.py"}]}]},
      "model": "opus"
}"""
LAUNCHER = """#!/bin/sh
export AGENTWARE_CONFIG_HOME="$HOME/.config/private-aw"
export AGENTWARE_ORG_ROOT="{root}" AGENTWARE_TEAM=ops AGENTWARE_USER_HANDLE=ana
exec claude "$@"
"""
#: What somebody types who knows nothing of `memfor setup`.
OLD_WORDS = ("config --knowledge-dir-only", "query --category learnings",
             "recall 'a note'", "team list")


class Shapes:
    """The installations. Nothing of memfor's own settings is there yet."""

    def plain(self, **names):
        """config.env with team keys, and the aliases of the onboarding."""
        self.root = self.memory(teams=("ops", "ui"))
        self.write(self.old_config, "# by onboarding\nAGENTWARE_CLI=claude\n" + "".join(
            "%s=%s\n" % row for row in dict({
                "AGENTWARE_ORG_ROOT": self.root, "AGENTWARE_TEAM": "ops",
                "AGENTWARE_USER_HANDLE": "ana"}, **names).items()))
        self.write(self.home + "/.zshrc", SHELL.format(root=self.root))

    def private(self):
        """A launcher, a folder of settings, a hook in Claude Code and two in git."""
        self.plain()
        os.unlink(self.old_config)
        self.config = os.path.join(self.home, ".config", "private-aw")
        self.write(self.config + "/config.env", "AGENTWARE_KB_AUTO_SYNC=off\n")
        self.write(self.config + "/skills.lock.json", '{"schema": 1, "skills": {}}\n')
        self.write(self.home + "/.local/bin/memfor", LAUNCHER.format(root=self.root))
        self.write(self.home + "/.claude/settings.json", CLAUDE)
        self.write(self.home + "/shop/.claude/settings.local.json", CLAUDE)
        for name in ("pre-commit", "pre-push"):
            path = self.write(self.root + "/.git/hooks/" + name,
                              '#!/bin/sh\necho %s >> "$HOME/hooks.log"\n' % name)
            os.chmod(path, 0o755)
        self.env = {"AGENTWARE_CONFIG_HOME": self.config, "AGENTWARE_ORG_ROOT": self.root,
                    "AGENTWARE_TEAM": "ops", "AGENTWARE_USER_HANDLE": "ana"}

    def old_notes(self):
        self.notes = self.folder("home", "notes")
        self.write(self.notes + "/.initialized", "\n")
        self.write(self.notes + "/learnings/old.md", "an old note\n")
        return self.notes

    def not_ours(self, before):
        """What is another one now, without memfor's own settings and git's folders. The
        ids and the word that a team needs no onboarding are all that may be left."""
        return [p.replace(os.sep, "/") for p in self.changed(before)
                if ".memfor" not in p and ".git" not in p.split(os.sep)
                and not p.replace(os.sep, "/").startswith(("work.git", "home/hooks.log"))
                and not p.endswith((".team-id", ".initialized"))]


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
                     "take no messages from other chats, not even from those of the same"):
            self.assertIn(part, said)
        again = self.everything()
        _, said = self.type(self.ours() + " setup --yes")
        self.assertEqual(self.changed(again), [])
        self.assertNotIn("own? Let it call:", said)
        self.assertNotIn("take no messages", said)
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

    def test_a_hook_that_says_no(self):
        self.private()
        path = self.write(self.root + "/.git/hooks/pre-commit",
                          "#!/bin/sh\necho no ids here >&2\nexit 1\n")
        os.chmod(path, 0o755)
        _, said = self.type(self.ours() + " setup --yes", **self.env)
        self.assertIn("no ids here", said)
        self.assertIn("work", self.data()["repositories"])

    def test_the_lines_open_a_chat(self):
        """The line for the shell, typed by the shell that has it."""
        self.plain()
        _, said = self.type(self.ours() + " setup --yes")
        lines = [t.strip() for t in said.splitlines() if t.strip().startswith("alias ")]
        self.assertEqual(len(lines), 2)
        for line, name in zip(lines, ("WORK_AW", "PLAN_AW")):
            self.type("shopt -s expand_aliases\n%s\n%s" % (line, name), code=9,
                      folder=self.folder("home", "shop"))   # the stand-in has run


class OldMemoryTest(Shapes, SetupTestCase):
    """A memory without teams, alone and beside one with teams (R19)."""

    def test_alone_nothing_is_written(self):
        notes = self.old_notes()
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % notes)
        before = self.everything()
        said = self.done("--yes")
        self.assertIn("is of the old kind. It goes on working as today", said)
        self.assertEqual(self.changed(before), [])

    def test_beside_a_team_there_is_no_default(self):
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.old_notes())
        said = self.done(answers=["y"])
        self.assertIn("memfor is in use on this computer. This is what is there", said)
        self.assertIn(shown("keep the old memory in ~/notes as it is"), said)
        self.assertIn(shown("Commands without --team go on in your old memory, ~/notes"),
                      said)
        data = self.data()
        self.assertEqual(data["flat"], self.notes)
        self.assertNotIn("team_id", data["default"])
        self.assertEqual(whichteam.decide(whichteam.READ).memory, self.notes)
        self.assertEqual(whichteam.decide(whichteam.READ, whichteam.Typed(team="ui")).team, "ui")
        # Also a launcher that names a team only makes it no default.
        os.unlink(self.old_config)
        with mock.patch.dict(os.environ, AGENTWARE_ORG_ROOT=self.root, AGENTWARE_TEAM="ops"):
            self.done("--yes")
        self.assertEqual(self.data(), data)
        said = self.done("default", "--team", "ui")
        self.assertLess(said.index("no longer your old memory"), said.index("a new chat takes"))
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ui")

    def test_setup_repo_beside_it(self):
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.old_notes())
        said = self.done("repo", "work", self.memory(others=()))
        self.assertIn("go on in your old memory", said)
        self.assertEqual(self.data()["flat"], self.notes)
        self.assertNotIn("default", self.data())

    def test_a_second_old_memory_is_named(self):
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.old_notes())
        more = self.folder("home", "more")
        self.write(more + "/a.md", "a\n")
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = more
        self.assertIn(shown("~/notes is an old memory too"), self.done("--yes"))

    def test_a_memory_that_is_not_there(self):
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s/usb\n" % self.home)
        self.assertIn("your memory is not at", self.refused("--yes"))
        self.assertFalse(os.path.exists(mysettings.path()))
        # The same if only our own settings still name it.
        os.unlink(self.old_config)
        mysettings.change(lambda data: data.update(flat=self.home + "/usb"), create=True)
        self.assertIn("your memory is not at", self.refused("--yes"))
        os.unlink(mysettings.path())
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.home + "/usb")
        self.assertIn(shown("there is no memory at ~/usb any more"), self.done("--yes"))


class DayOfTheChangeTest(Shapes, SetupTestCase):

    def test_a_running_plan_and_an_older_engine_are_named(self):
        self.plain()
        self.write(self.root + "/teams/ops/work/tidy/.loop/live-stream.log", "x\n")
        engine = self.folder("home", "aw")
        self.write(self.home + "/.agentware/dream.cron",
                   "0 3 * * * nice -n 10 %s/scripts/agentware dream\n" % engine)
        said = self.done("--yes")
        self.assertIn(shown("the plan tidy is running in ~/work"), said)
        self.assertIn("git -C %s pull" % placesetup.say.quote(engine), said)

    def test_two_repositories_of_one_name(self):
        self.plain()
        other = os.path.join(self.folder("home", "x"), "work")
        os.rename(self.memory("home2", teams=("own",), server=False), other)
        os.environ["AGENTWARE_ORG_ROOT"] = other
        self.done("--yes")
        self.assertEqual({n: r["folder"] for n, r in self.data()["repositories"].items()},
                         {"work": other, "work-2": self.root})

    def test_the_folder_of_before_after_a_move(self):
        """config.env still names the folder that the repository had."""
        self.plain()
        self.done("--yes")
        new = os.path.join(self.home, NAME)
        gitenv.git(self.home, "clone", "-q", self.hub, new)
        self.done("repo", "work", new)
        self.done("--yes")
        self.assertEqual(list(self.data()["repositories"]), ["work"])

    def test_i_am_not_in_the_list(self):
        self.plain(AGENTWARE_USER_HANDLE="zoe")
        os.environ["USER"] = "zoe"
        before = self.everything()
        code, said = self.setup("--yes")
        self.assertEqual(code, 125)
        self.assertIn("zoe is not in the member list", said)
        self.assertEqual(self.not_ours(before), [])
        self.assertEqual(self.data().get("repositories"), {})

    def test_wall(self):
        for words in (["on"], ["off"], ["off", self.home]):
            before = self.everything()
            said = self.done("wall", *words)
            self.assertIn("Only Windows has this" if os.name != "nt"
                          else "not in this version", said)
            self.assertEqual(self.changed(before), [])
        self.assertIn("It knows: on, off", self.refused("wall", "up"))
        self.assertIn("needs a name", self.refused("wall"))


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
