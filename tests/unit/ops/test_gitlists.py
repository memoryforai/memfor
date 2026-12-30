"""Owning unit file for `agentware_lib.ops.gitlists` (R-MOD-06).

The attack of task 16: whoever keeps git's settings in $XDG_CONFIG_HOME has a list of
ignored files there, and memfor sent a `.env` that his own git never shows.
"""

import os
import plistlib
import shlex
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.features.dreamsched as dreamsched  # noqa: E402
import agentware_lib.ops.gitlists as gitlists  # noqa: E402
import agentware_lib.ops.tickcmd as tickcmd  # noqa: E402

ENV = "teams/ops/.env"


class FrontTest(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.own = os.path.join(self.tmp, "dotfiles")
        gitlists._KNOWN.clear()

    def lists(self, **files):
        os.makedirs(os.path.join(self.own, "git"))
        for name, text in files.items():
            self.write(os.path.join(self.own, "git", name), text)

    def xdg(self, folder=None):
        return mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": folder or self.own})

    def test_what_the_person_ignores_everywhere_stays_here(self):
        self.lists(ignore=".env\n")
        self.note("ops", ".env", "SECRET=1\n")
        with self.xdg():
            self.assertSaved(self.save("ops", self.note("ops", "n.md")))
        self.assertNotIn(ENV, self.files())

    def test_a_list_that_a_setting_names(self):
        """In the person's file there, or in the clone, which goes before it."""
        mine, clones = (os.path.join(self.tmp, name) for name in ("mine", "clones"))
        self.write(mine, ".env\n")
        self.write(clones, "other\n")
        self.lists(ignore="nothing\n",
                   config="[core]\n\texcludesFile = %s\n" % self.slashes(mine))
        with self.xdg():
            self.assertEqual(self.git("check-ignore", ENV), ENV)
            gitlists._KNOWN.clear()
            self.git("config", "core.excludesFile", self.slashes(clones))
            gitlists._KNOWN.clear()
            self.assertIsNone(gitenv.asked(self.repo, "check-ignore", ENV))

    def test_the_attributes_too_and_no_other_setting(self):
        self.lists(attributes="*.md filter=vault\n", config="[user]\n\tname = project\n")
        with self.xdg():
            self.assertIn("filter: vault", self.git("check-attr", "filter", "a.md"))
            self.assertNotEqual(gitenv.asked(self.repo, "config", "user.name"), "project")

    def test_a_list_that_a_variable_leads_to(self):
        """The attack of task 16: a shell that names another file of settings."""
        mine = self.slashes(self.write(os.path.join(self.tmp, "mine"), ".env\n"))
        settings = self.write(os.path.join(self.tmp, "settings"),
                              "[core]\n\texcludesFile = %s\n[user]\n\tname = x\n" % mine)
        for env in ({"GIT_CONFIG_GLOBAL": settings},
                    {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.excludesFile",
                     "GIT_CONFIG_VALUE_0": mine}):
            with self.subTest(env=sorted(env)), mock.patch.dict(os.environ, env):
                self.assertEqual(self.git("check-ignore", ENV), ENV)
                self.assertEqual(self.git("config", "user.name"), "ana")

    def test_without_such_a_folder_nothing_is_asked(self):
        def ask(*_):
            self.fail("git was asked")
        with mock.patch.dict(os.environ):
            os.environ.pop("XDG_CONFIG_HOME", None)
            self.assertEqual(gitlists.front(self.repo, {}, ask), ())
        for folder in (self.own, "relative"):
            with self.xdg(folder):
                self.assertEqual(gitlists.front(self.repo, {}, ask), ())


class ScheduleTest(unittest.TestCase):
    """The night asks git with the same lists of the person as his shell does."""

    def lines(self, **shell):
        """[(crontab line, LaunchAgent)] of both schedules."""
        clean = {name: value for name, value in os.environ.items()
                 if name != "XDG_CONFIG_HOME" and not name.startswith("GIT_CONFIG")}
        with mock.patch.dict(os.environ, dict(clean, **shell), clear=True):
            return [(dreamsched._dream_cron_line("03:30", "/x/cli", "/tmp/d.log"),
                     dreamsched._dream_launchd_plist("03:30", "/x/cli", "/tmp/d.log")),
                    (tickcmd._tick_cron_line("/x/cli", "/tmp/d.log"),
                     tickcmd._tick_launchd_plist("/x/cli", "/tmp/d.log"))]

    def test_the_places_of_the_lists_go_along(self):
        place = os.path.abspath("/x/my & 100% settings")
        for cron, agent in self.lines(XDG_CONFIG_HOME=place):
            # In a crontab a bare % ends the command.
            self.assertIn(" * * * XDG_CONFIG_HOME=%s nice -n " % (
                shlex.quote(place).replace("%", "\\%")), cron)
            self.assertEqual(plistlib.loads(agent.encode())["EnvironmentVariables"],
                             {"XDG_CONFIG_HOME": place})

    def test_no_login_and_nothing_that_breaks_the_line(self):
        plain = self.lines()
        for _, agent in plain:
            self.assertNotIn("EnvironmentVariables", plistlib.loads(agent.encode()))
        self.assertEqual(plain, self.lines(
            GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.extraheader",
            GIT_CONFIG_VALUE_0="a login", XDG_CONFIG_HOME="not/absolute",
            GIT_CONFIG_GLOBAL=os.path.abspath("/x") + "\nrm"))


if __name__ == "__main__":
    unittest.main()
