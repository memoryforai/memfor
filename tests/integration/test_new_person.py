"""Somebody new comes to a memory, and types what memfor prints.

The homes and the server: `_two_clones_support`. What the two commands do for people who
are there already: `test_two_clones.TeamsTest`.
"""

import json
import os
import unittest

from tests.integration._two_clones_support import Computer, MEMFOR, TwoClonesTestCase


class NewPersonTest(TwoClonesTestCase):

    def setUp(self):
        super().setUp()
        self.ana = Computer(self, "ana", self.hub)

    def team(self, *words):
        """What ana's computer says. The one variable is all that it knows."""
        code, out, said = self.ana.command("team", *words, "--handle", "ana",
                                           AGENTWARE_ORG_ROOT=self.ana.clone)
        self.assertEqual(code, 0, out + said)
        return said

    def id_of(self, team):
        return self.there("teams/%s/.team-id" % team).decode().strip()

    def rows(self):
        """The member list of the server."""
        return [(r["user"], r["team"], r["team_id"])
                for r in json.loads(self.there("teams/registry.json"))["members"]]

    def test_somebody_new_types_the_lines_that_are_printed(self):
        """In a terminal that knows nothing of this memory, and then with settings."""
        self.team("create", "ops")
        cleo = Computer(self, "cleo", self.hub)
        setup = ("setup", "repo", "work", cleo.clone, "--me", "cleo")
        code, _out, said = cleo.command(*setup, program=MEMFOR)
        self.assertEqual(code, 125, said)
        line = next(r for r in said.split("\n") if "You are new there?" in r)
        self.assertIn("cleo -> ops (registered)", cleo.typed(line.split(":  ", 1)[1]))
        self.assertIn(("cleo", "ops", self.id_of("ops")), self.rows())
        code, _out, said = cleo.command(*setup, program=MEMFOR)
        self.assertEqual(code, 0, said)
        # From now on a new team stands in the settings at once, and config.env stays.
        with open(os.path.join(cleo.home, ".agentware", "config.env"), "rb") as f:
            before = f.read()
        code, _out, said = cleo.command("team", "create", "ui")
        self.assertEqual(code, 0, said)
        self.assertNotIn("setup", said)
        self.assertIn(("cleo", "ui", self.id_of("ui")), self.rows())
        self.assertEqual(cleo.agentware(
            "--team", "ui", "config", "--knowledge-dir-only").strip(),
            os.path.join(cleo.clone, "teams", "ui"))
        with open(os.path.join(cleo.home, ".agentware", "config.env"), "rb") as f:
            self.assertEqual(f.read(), before)
        # Somebody else's row is not my team.
        code, _out, said = cleo.command("team", "create", "his", "--handle", "ben")
        self.assertEqual(code, 0, said)
        code, _out, said = cleo.command("--team", "his", "query", "--tag", "a")
        self.assertEqual((code, 'there is no team "his"' in said), (125, True), said)

    def test_without_settings_the_next_line_is_the_setup(self):
        said = self.team("create", "ops")
        self.assertRegex(said, r"To open chats with it, type once:  .*memfor\S* setup")
        self.assertNotIn("To open chats", self.team("create", "ui", "--no-set-default"))


if __name__ == "__main__":
    unittest.main()
