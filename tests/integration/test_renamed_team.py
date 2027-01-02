"""A colleague gives the team another name on the server while a note is being written.

No command of memfor does that, but a person can do it by hand. Whenever the new name
arrives, the note is on the server only in the folder with the id of its team, or nothing
was written, and what is said is so. In a chat that is locked to the team, and in a terminal.
"""

import os
import sys
import unittest
from unittest import mock

from tests.integration._chat_support import ChatTestCase
from tests.unit.ops.test_savehome import RenamedTestCase

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.sessionplace as sessionplace  # noqa: E402
import agentware_lib.core.placecheck as placecheck  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.features.aftercommand as aftercommand  # noqa: E402
import agentware_lib.features.curationcmd as curationcmd  # noqa: E402
import agentware_lib.knowledge.index.indexlock as indexlock  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.savemove as savemove  # noqa: E402

RENAMED = "memfor: the folder teams/ops is teams/kitchen now, somebody has renamed it."


class RenamedTeamTest(ChatTestCase):

    def setUp(self):
        super().setUp()
        self.addCleanup(placecheck._FOUND.clear)
        # On a busy computer the place that was found a moment ago is asked for anew.
        patch = mock.patch.object(sessionplace, "KEEP_SECONDS", 0)
        patch.start()
        self.addCleanup(patch.stop)
        code, said = self.type("--team", "ops", "learn", "--topic", "oven", "--summary",
                               "the oven is lit at five", "--tags", "a", "--content", "c",
                               chat=False)
        self.assertEqual(code, 0, said)

    def he_renames(self):
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        gitenv.git(self.his, "mv", "teams/ops", "teams/kitchen")
        path = os.path.join(self.his, "teams", "registry.json")
        with open(path, encoding="utf-8") as f:
            text = f.read().replace('"ops"', '"kitchen"')
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        gitenv.git(self.his, "commit", "-q", "-a", "-m", "ops is kitchen now")
        gitenv.git(self.his, "push", "-q")

    def it_arrives(self):
        self.he_renames()
        self.git("pull", "-q", "--no-rebase", "--no-edit")

    def learn_when(self, module, name, chat):
        """Right before this function of the engine the new name arrives, once."""
        real, done = getattr(module, name), []

        def first(*words, **more):
            if not done:
                done.append(self.it_arrives())
            return real(*words, **more)
        with mock.patch.object(module, name, first):
            return self.typed(chat)

    def typed(self, chat):
        words = () if chat else ("--team", "ops")
        return self.type(*words, "learn", "--topic", "tea", "--summary", "s", "--tags", "a",
                         "--content", "c", chat=chat)

    def on_the_server(self):
        return [f for f in gitenv.names(self.hub, "ls-tree", "-r", "-z", "--name-only", "main")
                if f.endswith("learnings/tea.md")]

    def assertOnlyThere(self, code, said):
        self.assertEqual((code, self.on_the_server()), (0, ["teams/kitchen/learnings/tea.md"]),
                         said)
        self.assertIn("memfor: saved and sent: teams/kitchen/learnings/tea.md", said)
        self.assertIn(RENAMED, said)
        for word in ("Nothing was saved", "itself has failed", "teams/ops/learnings/tea.md."):
            self.assertNotIn(word, said)
        self.assertFalse(os.path.exists(self.path("teams/ops/learnings/tea.md")))

    def test_while_the_command_waits_for_its_turn(self):
        for chat, word in ((False, "Type the command once more"), (True, "Close this chat")):
            with self.subTest(chat=chat):
                code, said = self.learn_when(indexlock, "_acquire_flock", chat)
                self.assertEqual((code, self.on_the_server()), (125, []), said)
                self.assertIn(word, said)
                self.assertIn("Nothing was saved.", said)
                self.assertFalse(os.path.exists(self.path("teams/ops/learnings/tea.md")))
            self.tearDown()
            self.doCleanups()
            self.setUp()

    def test_between_the_writing_and_the_save(self):
        self.assertOnlyThere(*self.learn_when(aftercommand, "after", False))

    def test_between_the_writing_and_the_save_in_a_chat(self):
        self.assertOnlyThere(*self.learn_when(aftercommand, "after", True))

    def test_in_the_middle_of_the_command_in_a_chat(self):
        """`git pull`, typed by hand, waits for no lock of ours. `learn` asks nothing more
        after that, so it ends as if the name had come behind it."""
        self.assertOnlyThere(*self.learn_when(curationcmd, "_render_learning", True))

    def test_a_command_that_asks_for_its_memory_once_more(self):
        """It has written a note, and is refused then: no word of "Nothing was saved"."""
        real = curationcmd._emit_curation_entry

        def asks(*words, **more):
            config.resolve_knowledge_dir()
            return real(*words, **more)
        with mock.patch.object(curationcmd, "_emit_curation_entry", asks):
            code, said = self.learn_when(curationcmd, "_render_learning", True)
        self.assertEqual((code, self.on_the_server()),
                         (1, ["teams/kitchen/learnings/tea.md"]), said)
        self.assertIn(RENAMED, said)
        self.assertIn("Close this chat", said)
        self.assertIn("The rest of this command was not done.", said)
        self.assertNotIn("Nothing was", said)

    def test_the_save_itself_brings_it(self):
        self.he_renames()
        self.assertOnlyThere(*self.typed(False))

    def test_the_save_itself_brings_it_in_a_chat(self):
        self.he_renames()
        self.assertOnlyThere(*self.typed(True))


class NamesGoOnTest(RenamedTestCase):
    """memfor brings new names for several teams at once. What waits for a person's word is
    marked under one name, the one of today: no mark goes to a file of another team."""

    def setUp(self):
        super().setUp()
        for team in ("ops", "ui"):
            self.put("teams/%s/.gitignore" % team, "work/of-%s.md\n" % team)
        self.by_hand("the lists")
        self.git("push", "-q")
        for team in ("ops", "ui"):
            self.note(team, "of-%s.md" % team, "private %s\n" % team)
        # One name in both folders: here it is ignored, there only a filter names it.
        with open(self.path(".git/info/attributes"), "a", encoding="utf-8") as f:
            f.write("same.md filter=lock\n")
        self.git("config", "filter.lock.clean", "sed s/private/locked/")
        self.git("config", "filter.lock.smudge", "sed s/locked/private/")
        with open(self.path(".git/info/exclude"), "a", encoding="utf-8") as f:
            f.write("/teams/ui/work/same.md\n")
        self.note("ui", "same.md", "private and ignored\n")
        self.note("ops", "same.md", "private and encrypted\n")
        self.addCleanup(wholefile.begin)

    def he_gives(self, *names):
        """All in one commit: [(the old name, the new one)], in this order."""
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        for old, new in names:
            gitenv.git(self.his, "mv", "teams/" + old, "teams/" + new)
        # The lists go in the same commit, or one of today would name the file still.
        for team in {new for _, new in names}.intersection(
                os.listdir(os.path.join(self.his, "teams"))):
            with open(os.path.join(self.his, "teams", team, ".gitignore"), "w",
                      encoding="utf-8") as f:
                f.write("logs/\n")
        gitenv.git(self.his, "commit", "-q", "-a", "-m", "other names")
        gitenv.git(self.his, "push", "-q")

    def assertHeld(self, **where):
        """These lie in the folder of their team, and nothing of them is on the server."""
        for name in self.on_server():
            for word in (b"private", b"ignored"):
                self.assertNotIn(word, self.there(name) or b"", name)
        for team, now in where.items():
            self.assertEqual(self.read("teams/%s/work/of-%s.md" % (now, team)),
                             b"private %s\n" % team.encode())

    def a_new_one(self, team, name):
        """A command writes an ordinary note there, and its save takes it along."""
        path = "teams/%s/work/%s.md" % (team, name)
        wholefile.begin()
        wholefile.write_whole(self.path(path), "for everybody\n")
        self.saves(team, path)
        self.assertEqual(self.there(path), b"for everybody\n", self.told(self.saved))
        wholefile.begin()

    def swapped(self):
        self.he_gives(("ops", "x"), ("ui", "ops"), ("x", "ui"))
        self.send("ops")
        self.assertEqual(self.read("teams/ops/work/same.md"), b"private and ignored\n")

    def gone_on(self):
        self.he_gives(("ui", "uy"), ("ops", "ui"))
        self.send("ui")
        self.assertEqual(self.read("teams/uy/work/same.md"), b"private and ignored\n")

    def saved_often(self, *teams, **where):
        for team in teams:
            self.saves(team, self.note(team, "later.md", team))
            self.assertHeld(**where)

    def test_two_teams_swap(self):
        self.swapped()
        self.saved_often("ops", "ui", "ops", ops="ui", ui="ops")

    def test_two_teams_swap_and_one_writes_a_note_of_that_name(self):
        self.swapped()
        self.a_new_one("ops", "of-ops")
        self.saved_often("ui", "ops", ops="ui", ui="ops")

    def test_one_takes_the_name_of_the_other(self):
        self.gone_on()
        self.saved_often("uy", "ui", "uy", ops="ui", ui="uy")

    def test_one_takes_the_name_of_the_other_and_a_note_of_that_name_comes(self):
        self.gone_on()
        self.a_new_one("uy", "of-ops")
        self.saved_often("ui", "uy", ops="ui", ui="uy")

    def test_a_new_team_has_the_free_name(self):
        """The first command there writes a note with the name of one that waits."""
        self.he_gives(("ui", "uy"))
        self.he({"teams/ui/.team-id": "id-another\n"})
        self.send("ops")
        self.a_new_one("ui", "of-ui")
        self.saved_often("uy", "ui", ops="ops", ui="uy")

    def test_a_new_team_has_it_after_a_pull_by_hand(self):
        """A save takes what has waited since an earlier name to the next folder, and its mark
        with it."""
        self.he_gives(("ui", "uw"))
        self.send("ops")
        self.saves("uw", self.note("uw", "n.md"))
        self.he_gives(("uw", "uy"))
        self.news()
        self.saves("uw", self.note("uw", "n2.md"))
        self.assertHeld(ops="ops", ui="uy")
        self.he({"teams/uw/.team-id": "id-another\n"})
        self.send("ops")
        self.a_new_one("uw", "of-ui")
        self.saved_often("uy", "uw", ops="ops", ui="uy")

    def test_the_names_do_not_come_after_all(self):
        """git refuses the move: everything waits where it waited before. Then a person types
        `git pull`, and no list of then names what has waited since an earlier name."""
        self.he_gives(("ops", "kit"))
        self.send("ui")
        self.saves("kit", self.note("kit", "n.md"))
        self.he_gives(("kit", "x"), ("ui", "kit"), ("x", "ui"))
        with mock.patch.object(savemove, "_git_moves", lambda *_: mock.Mock(
                returncode=1, stderr=b"no\nAborting\n")):
            self.send("kit")
        self.assertHeld(ops="kit", ui="ui")
        self.news()
        self.saved_often("kit", "ui", "kit")


if __name__ == "__main__":
    unittest.main()
