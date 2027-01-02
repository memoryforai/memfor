"""`agentware_lib.core.config.whichteam` and what is older than the settings (R-MOD-06:
the owning unit file is `test_whichteam.py`).

The names of before, a chat or a run that was opened before the start record, and a
memory of the old kind: each goes on as today, or it stops and nothing is made.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._settings_support import SCRIPTS, mysettings
from tests.unit.core._whichteam_support import WorldTestCase, say, whichteam

import io
import os
import shutil
import sys
import unittest
from unittest import mock


class _Input(io.StringIO):
    """An input that says of itself whether it is a terminal. It has no number of a file."""

    def __init__(self, terminal):
        super().__init__()
        self.isatty = lambda: terminal


class OldNamesTest(WorldTestCase):

    def org(self, team):
        return {"AGENTWARE_ORG_ROOT": "{tmp}/work", "AGENTWARE_TEAM": team}

    def test_a_folder_that_is_no_team_of_mine_goes_as_today(self):
        self.build("memories", "work")
        notes = self.folder("notes")
        self.write(os.path.join(notes, "MAIN.md"), "x")
        for line in ("agentware learn x", "agentware recall x", "agentware loop x"):
            got = self.ask(line, {"AGENTWARE_KNOWLEDGE_DIR": notes})
            self.assertEqual(self.short(got), ("today", notes))
        black = os.path.join(self.tmp, "work", "teams", "black")
        self.assertEqual(self.short(self.ask("agentware learn x", self.org("black"))),
                         ("today", black))
        self.refusal("memfor", "is of the old kind", env={"AGENTWARE_KNOWLEDGE_DIR": notes})
        self.refusal("memfor", "is not entered on this computer (AGENTWARE_TEAM)",
                     "memfor setup repo NAME", env=self.org("black"))

    def test_a_wrong_name_makes_nothing(self):
        for name in ("teams", "typo"):  # with settings, and before anybody typed `setup`
            if name == "teams":
                self.build("memories", "work")
            else:
                os.remove(mysettings.path())
            left = self.folder("work", "teams", "typo")
            for path in ("", "logs/prompts.log", ".cache/x", "index.json", ".gitignore"):
                if path:
                    self.write(os.path.join(left, *path.split("/")), "x")
                for line in ("agentware learn x", "agentware recall x"):
                    said = self.refusal(line, 'there is no team "typo"', "(AGENTWARE_TEAM)",
                                        "team create typo", "kb-git pull",
                                        env=self.org("typo"))
            self.assertIn("ops", said)
            self.write(os.path.join(left, "learnings", "one.md"), "x")
            self.assertEqual(self.short(self.ask("agentware learn x", self.org("typo"))),
                             ("today", left), "notes without a row in the list go on")
            shutil.rmtree(left)
        self.refusal("agentware learn x", "there is no memory at", "NAME_X",
                     env={"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/NAME_X"})

    def test_a_team_of_the_member_list_may_be_empty(self):
        self.build("memories", "work")
        black = os.path.join(self.tmp, "work", "teams", "black")
        shutil.rmtree(os.path.join(black, "learnings"))
        os.remove(os.path.join(black, ".team-id"))
        self.assertEqual(self.ask("agentware learn x", self.org("black")).memory, black)

    def test_some_commands_may_go_on_without_a_memory(self):
        got = self.ask("agentware learn x", self.org("typo"), makes=True)
        self.assertEqual(got.memory, os.path.join(self.tmp, "work", "teams", "typo"))

    def test_config_env_decides_only_where_nobody_typed_setup(self):
        notes = self.folder("notes")
        self.write(os.path.join(notes, "MAIN.md"), "x")
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % notes)
        self.assertEqual(self.short(self.ask("agentware learn x")), ("today", notes))
        self.build("memories")
        self.assertEqual(self.short(self.ask("agentware learn x")),
                         "memories/personal default")
        os.remove(mysettings.path())
        shutil.rmtree(notes)
        self.refusal("agentware learn x", "your memory is not at",
                     "config --set-knowledge-dir NEW-FOLDER")

    def test_nothing_at_all(self):
        self.assertEqual(self.short(self.ask("agentware recall x")), ("today", None))
        self.refusal("agentware --team ops learn x", "nothing is set up")
        with mock.patch.object(sys, "stdin", _Input(False)):
            self.refusal("memfor", "(without a terminal:  ", "setup --yes --me HANDLE)")
        with mock.patch.object(sys, "stdin", _Input(True)):
            self.assertNotIn("without a terminal", self.refusal("memfor"))

    def test_new_and_old_names_agree(self):
        self.build("memories", "work")
        old = {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/work/teams/ops"}
        for new in ({"MEMFOR_TEAM": "ops"}, {"MEMFOR_REPO": "work"}):
            self.assertEqual(self.short(self.ask("memfor", dict(old, **new))),
                             "work/ops variable")
        self.refusal("memfor", "MEMFOR_REPO says memories, AGENTWARE_KNOWLEDGE_DIR says ops",
                     env=dict(old, MEMFOR_REPO="memories"))
        self.refusal("memfor", "MEMFOR_TEAM says ops", self.tmp,
                     env={"MEMFOR_TEAM": "ops", "AGENTWARE_KNOWLEDGE_DIR": "{tmp}/x"})

    def test_a_memory_that_was_moved(self):
        data = self.build("memories", "work")
        backup = self.folder("backup")
        self.write(os.path.join(backup, "MAIN.md"), "x")
        data["repositories"]["memories"]["moved_from"] = [backup]
        self.settings(**data)
        old = {"AGENTWARE_KNOWLEDGE_DIR": backup}
        said = self.refusal("agentware learn x", "this memory was moved to", env=old)
        self.assertIn("memfor --team personal", said)
        self.assertEqual(self.short(self.ask("agentware --team ops learn x", old)),
                         "work/ops typed", "the suggested line works beside the variable")
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % backup)
        self.assertEqual(self.short(self.ask("agentware recall x")),
                         "memories/personal default", "only config.env names it")
        self.refusal("agentware learn x", "was moved to", env={"CLAUDECODE": "1"})
        self.assertEqual(self.ask("agentware learn x", {"AGENTWARE_ORIGIN": "loop"}).memory,
                         backup, "a run from before ends in its old memory")
        data["repositories"].pop("work")
        self.settings(**data)
        self.assertNotIn("team", self.refusal("agentware learn x", "start:  ", env=old)
                         .replace(self.tmp, "").replace(SCRIPTS, ""))


class OldStartTest(WorldTestCase):
    """A chat or a run that was opened before the start record: only its marks are here."""

    def setUp(self):
        super().setUp()
        self.data = self.build("memories", "work")
        self.ops = os.path.join(self.tmp, "work", "teams", "ops")
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.ops)

    def test_it_goes_on_in_the_memory_that_todays_lookup_finds(self):
        for mark in ({"CLAUDECODE": "1"}, {"CLAUDE_CODE_SESSION_ID": "x"},
                     {"CODEX_THREAD_ID": "x"}, {"AGENTWARE_ORIGIN": "loop-main"}):
            for line in ("agentware learn x", "agentware recall x",
                         "agentware --team ops learn x", "agentware --repo work learn x"):
                self.assertEqual(self.short(self.ask(line, mark)), ("old start", self.ops))
            # A run that begins in there gets a record, for the team of that chat.
            for line in ("agentware loop x", "agentware loop x --team ops"):
                self.assertEqual(self.short(self.ask(line, mark)), "work/ops chat")
        os.remove(mysettings.path())
        self.assertEqual(self.short(self.ask("agentware learn x", {"CLAUDECODE": "1"})),
                         ("old start", self.ops))

    def test_another_combination_is_refused(self):
        chat = {"CLAUDECODE": "1"}
        for line in ("memfor --team personal", "agentware --team personal learn x",
                     "memfor --repo memories", "memfor --harness codex"):
            self.refusal(line, "locked to ops, Claude Code", env=chat)
        self.refusal("agentware learn x", "MEMFOR_TEAM=personal is set inside",
                     env=dict(chat, MEMFOR_TEAM="personal"))

    def test_a_plan_can_be_called_as_a_command_of_ours(self):
        """`memfor setup --team` is a word for the whole computer, `./agentware.sh setup --team`
        is a run of the plan `setup`, and stays in the team of this chat."""
        def run(plan, *words, team=None):
            return whichteam.decide(whichteam.RUN, whichteam.Typed(team),
                                    ("./agentware.sh", plan) + words)

        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            for plan in ("setup", "init", "config", "x"):
                with self.subTest(plan=plan):
                    self.assertEqual(self.short(run(plan)), "work/ops chat")
                    with self.assertRaises(whichteam.Refused) as got:
                        run(plan, "--team", "personal", team="personal")
                    self.assertIn("locked to ops, Claude Code", str(got.exception))
            os.remove(self.old_config)
            said = set()
            for plan in ("setup", "init", "config", "x"):
                with self.assertRaises(whichteam.Refused) as got:
                    run(plan, "--set-push")
                said.add(str(got.exception))
            self.assertEqual(len(said), 1, said)
            got = whichteam.decide(whichteam.READ, whichteam.Typed("personal"),
                                   ("memfor", "setup", "default", "--team", "personal"))
            self.assertEqual(self.short(got), "memories/personal typed")

    def test_a_start_inside_keeps_team_and_harness(self):
        got = self.ask("memfor", {"CODEX_THREAD_ID": "x"})
        self.assertEqual((self.short(got), got.harness), ("work/ops chat", "codex"))
        got = self.ask("agentware loop x", {"CODEX_THREAD_ID": "x", "AGENTWARE_CLI": "claude"})
        self.assertEqual((self.short(got), got.harness), ("work/ops chat", "codex"))
        self.refusal("agentware loop x --team personal", "locked to ops, Codex",
                     env={"CODEX_THREAD_ID": "x"})

    def test_the_program_of_before_counts_for_a_run(self):
        os.remove(self.old_config)
        cli = {"AGENTWARE_CLI": "codex"}
        for line, env, wanted in (
                ("agentware loop x --team ops", cli, "codex"),
                ("agentware loop x --team ops", dict(cli, MEMFOR_HARNESS="claude"), "claude"),
                ("memfor --team ops", cli, "claude")):
            self.assertEqual(self.ask(line, env).harness, wanted, line)
        self.refusal("agentware loop x --team ops", 'no harness "clawd" (AGENTWARE_CLI)',
                     env={"AGENTWARE_CLI": "clawd"})

    def test_in_a_memory_of_the_old_kind(self):
        notes = self.folder("notes")
        self.write(os.path.join(notes, "MAIN.md"), "x")
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % notes)
        chat = {"CLAUDECODE": "1"}
        for line in ("agentware learn x", "agentware loop x"):
            self.assertEqual(self.short(self.ask(line, chat)), ("old start", notes))
        self.refusal("memfor", "is of the old kind", env=chat)
        self.refusal("agentware --team ops learn x", "locked to " + notes, env=chat)

    def told(self, **env):
        """The line for this chat, with our program without its folder."""
        env = dict({"CLAUDECODE": "1"}, **env)
        before = self.everything()
        with mock.patch.dict(os.environ, env):
            said = whichteam.old_start()
        self.assertEqual(self.everything(), before)
        return said and said.replace(say.program("memfor"), "memfor")

    def test_it_is_told_once_how_to_start_anew(self):
        """M17. The line opens the memory that this chat uses, whatever the default is."""
        said = "memfor: old start. Notes go to %s. " % self.ops
        self.assertEqual(self.told(), said + "New start:  memfor --team ops")
        self.short(self.ask("memfor --team ops"))
        self.data["default"]["team_id"] = "id-work-ops"
        self.settings(**self.data)
        self.assertEqual(self.told(), said + "New start:  memfor")
        self.build("memories", "work", "client")
        ui = os.path.join(self.tmp, "client", "teams", "ui")
        self.assertIn("New start:  memfor --team client/ui",
                      self.told(AGENTWARE_KNOWLEDGE_DIR=ui))

    def test_a_person_alone_is_told_without_a_team(self):
        ui = os.path.join(self.tmp, "client", "teams", "ui")
        self.build("client", default={"harness": "claude"})
        self.assertEqual(self.told(AGENTWARE_KNOWLEDGE_DIR=ui),
                         "memfor: old start. Notes go to %s. New start:  memfor" % ui)
        self.assertEqual(self.ask("memfor").memory, ui, "the line leads there")
        self.build("client", default={"harness": "claude"}, flat=self.folder("notes"))
        self.assertIn("New start:  memfor --team ui", self.told(AGENTWARE_KNOWLEDGE_DIR=ui))

    def test_a_memory_that_memfor_cannot_open_gets_no_line_to_type(self):
        notes = self.folder("notes")
        self.write(os.path.join(notes, "MAIN.md"), "x")
        for place in (notes, os.path.join(self.tmp, "work", "teams", "black")):
            self.assertEqual(self.told(AGENTWARE_KNOWLEDGE_DIR=place),
                             "memfor: old start. Notes go to %s. memfor cannot open this "
                             "memory yet." % place)

    def test_nobody_else_is_told(self):
        self.assertIsNone(self.told(CLAUDECODE=""), "a plain terminal")
        self.assertIsNone(self.told(AGENTWARE_ORIGIN="loop-exec"), "a run ends as it began")
        self.assertIsNone(self.told(**self.session(cases.ALIVE)), "a start of memfor")
        self.new_terminal()
        os.remove(self.old_config)
        with self.assertRaises(whichteam.Refused, msg="no memory: the hook says the refusal"):
            self.told()
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.ops)
        os.remove(mysettings.path())
        self.assertIsNone(self.told(), "nobody has typed `memfor setup`")

    def test_a_memory_that_is_set_up_is_named(self):
        """Nothing of before leads this chat anywhere. That is no first run: the chat would
        begin a second memory, and its notes would go there from then on."""
        os.remove(self.old_config)
        for chat in ({"CLAUDECODE": "1"}, {"CODEX_THREAD_ID": "t1"}):
            for line, end in (("learn x", "saved"), ("recall x", "read"),
                              ("config --knowledge-dir-only", "read"),
                              ("init --knowledge-dir x --force", "changed")):
                said = self.refusal("agentware " + line, "your memory is set up, at %s." %
                                    os.path.join(self.tmp, "memories", "teams", "personal"),
                                    "Nothing was %s." % end, env=chat, makes=end != "saved")
                self.assertRegex(said, r"In a terminal:  memfor\n")
            self.assertEqual(self.short(self.ask("memfor", chat)), "memories/personal default")

    def test_without_a_default_each_line_names_its_team(self):
        os.remove(self.old_config)
        chat = {"CLAUDECODE": "1"}
        self.build("memories", "work", default={"harness": "claude"})
        said = self.refusal("agentware learn x", "memories are set up", env=chat)
        self.assertGreater(len(self.suggested(said)), 1)
        for line in self.suggested(said):
            self.assertRegex(self.short(self.ask(line, chat)), " typed$")
        self.build("client", default={"harness": "claude"})
        self.assertRegex(self.refusal("agentware learn x", "your memory is set up", env=chat),
                         r"In a terminal:  memfor\n")

    def test_a_memory_of_the_old_kind_is_used_as_in_a_terminal(self):
        os.remove(self.old_config)
        notes = self.folder("notes")
        self.build("memories", "work", default={"harness": "claude"}, flat=notes)
        self.assertEqual(self.short(self.ask("agentware learn x", {"CLAUDECODE": "1"})),
                         ("flat", notes))

    def test_who_goes_on_without_any_memory(self):
        os.remove(self.old_config)
        chat = {"CLAUDECODE": "1"}
        for line in ("agentware config --set-push on", "agentware config --unset-knowledge-dir"):
            self.assertEqual(self.short(self.ask(line, chat, makes=True)), ("old start", None))
        self.assertEqual(self.short(self.ask("agentware learn x", {"AGENTWARE_ORIGIN": "loop"})),
                         ("old start", None), "a run that lives in no chat")
        os.remove(mysettings.path())
        for line in ("agentware init --knowledge-dir x", "agentware learn x"):
            self.assertEqual(self.short(self.ask(line, chat, makes=True)),
                             ("old start", None), "nothing is set up: as today")


class FlatTest(WorldTestCase):
    """A memory of the old kind beside teams (D 7.5)."""

    def setUp(self):
        super().setUp()
        self.notes = self.folder("notes")
        self.write(os.path.join(self.notes, "MAIN.md"), "x")

    def test_without_a_default_untyped_commands_go_there(self):
        self.build("memories", "work", flat=self.notes, default={"harness": "claude"})
        for line in ("agentware learn x", "agentware recall x", "agentware loop x"):
            self.assertEqual(self.short(self.ask(line)), ("flat", self.notes))
        self.refusal("memfor", "is of the old kind", "Nothing was started.")
        self.assertEqual(self.short(self.ask("memfor --team ops")), "work/ops typed")
        shutil.rmtree(self.notes)
        self.refusal("agentware learn x", "your memory is not at")
        # Its line has to work here, and no other one that may go on without a memory.
        self.refusal("agentware kb-git pull", "your memory is not at", makes=True)
        self.assertEqual(self.ask("agentware config --set-knowledge-dir x", makes=True).memory,
                         self.notes)

    def test_a_chosen_default_counts(self):
        self.build("memories", flat=self.notes)
        for line in ("agentware learn x", "agentware recall x", "memfor"):
            self.assertEqual(self.short(self.ask(line)), "memories/personal default")
        self.build("memories", "work", flat=self.notes)
        self.refusal("agentware learn x", "Say where this goes:")

    def test_before_setup(self):
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.notes)
        self.refusal("memfor", "is of the old kind")
        os.remove(os.path.join(self.notes, "MAIN.md"))
        self.refusal("memfor", "nothing is set up on this computer yet")

    def test_it_is_another_memory(self):
        self.build("memories", flat=self.notes)
        self.refusal("memfor", "has ended",
                     inside=self.session(cases.ENDED, "memories", "personal"))


if __name__ == "__main__":
    unittest.main()
