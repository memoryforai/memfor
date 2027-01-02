"""Owning unit file for `agentware_lib.features.skillowner` (R-MOD-06).

Two teams, one computer, one lock file, one folder of approved skills. Almost every
test types `skill sync` as a person does and then looks at the file and at the copies.
"""

from tests._paths import REPO_ROOT
from tests.unit.core._settings_support import HomeTestCase, mysettings

import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
from unittest import mock

import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamid as teamid
import agentware_lib.features.skillowner as skillowner
import agentware_lib.features.skillsync as skillsync
import agentware_lib.ops.kbpull as kbpull

UI, OPS = "id-work-ui", "id-work-ops"


class SkillsCase(HomeTestCase):
    """The repository `work` with the teams ui and ops, both mine."""

    def setUp(self):
        super().setUp()
        self.lock = os.path.join(self.home, ".agentware", "skills.lock.json")
        os.environ["AGENTWARE_SKILLS_LOCK_PATH"] = self.lock
        self.copies = os.path.join(self.home, ".claude", "skills")
        self.root = self.repository("work", "ana", ["ui", "ops"])
        self.settings(repositories={"work": self.enter("work", "ana", ["ui", "ops"])})

    def memory(self, team):
        return team if os.path.isabs(team) else os.path.join(self.root, "teams", team)

    def skill(self, team, name, text="Text."):
        return os.path.dirname(self.write(
            os.path.join(self.memory(team), "skills", name, "SKILL.md"),
            "---\nname: %s\ndescription: An example.\n---\n%s\n" % (name, text)))

    def sync(self, team, **typed):
        """`skill sync` in the memory of a team: (exit code, output, error output)."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.memory(team)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            looks = typed.get("status") or typed.get("status_line")
            try:  # as `agentware` runs it
                with sessionplace.Command(writes=not looks):
                    code = skillsync.cmd_skill_sync(argparse.Namespace(**typed))
            except startrecord.Refused as refused:
                return refused.code, out.getvalue(), str(refused)
        return code, out.getvalue(), err.getvalue()

    def approve(self, team, name, **typed):
        code, out, err = self.sync(team, approve=name, **typed)
        self.assertEqual((code, err), (0, ""), out)

    def file(self):
        return json.loads(self.read(self.lock).decode("utf-8"))

    def rows(self):
        """name -> (whose, status)"""
        return {name: (row.get("team_id"), row["status"])
                for name, row in self.file()["skills"].items()}

    def copy(self, name, folder=None):
        """The text of the approved copy, or None if there is none."""
        try:
            return self.read(os.path.join(folder or self.copies, name, "SKILL.md"))
        except FileNotFoundError:
            return None

    def before_ids(self, team):
        """The team has no id yet: everything is as it was before."""
        os.remove(os.path.join(self.memory(team), teamid.FILE))

    def gets_its_id(self, team, id_):
        self.write(os.path.join(self.memory(team), teamid.FILE), id_ + "\n")

    def alone(self):
        """ui is the only memory of this computer."""
        shutil.rmtree(self.memory("ops"))
        self.settings(repositories={"work": self.enter("work", "ana", ["ui"])})


class TwoTeams(SkillsCase):
    def setUp(self):
        super().setUp()
        self.skill("ui", "review")
        self.skill("ops", "deploy")

    def test_each_entry_says_whose_it_is(self):
        self.sync("ui")
        self.assertEqual(self.rows(), {"review": (UI, "quarantined")})
        self.approve("ui", "review")
        self.sync("ops")
        self.assertEqual(self.rows(), {"review": (UI, "installed"),
                                       "deploy": (OPS, "quarantined")})

    def test_a_sync_leaves_the_skills_of_the_other_team(self):
        self.approve("ui", "review")
        self.approve("ops", "deploy")
        before, copy = self.file()["skills"]["review"], self.copy("review")
        code, out, err = self.sync("ops")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("unchanged=1", out)
        self.assertIn("revoked=0", out)
        self.assertEqual(self.file()["skills"]["review"], before)
        self.assertEqual(self.copy("review"), copy)

    def test_a_skill_that_is_gone_goes_only_for_its_own_team(self):
        self.approve("ui", "review")
        self.approve("ops", "deploy")
        for team in ("ui", "ops"):
            shutil.rmtree(os.path.join(self.memory(team), "skills"))
        self.assertIn("revoked=1", self.sync("ui")[1])
        self.assertEqual(self.rows(), {"deploy": (OPS, "installed")})
        self.assertIsNone(self.copy("review"))
        self.assertIsNotNone(self.copy("deploy"))

    def test_the_sync_after_a_pull_does_the_same(self):
        self.approve("ui", "review")
        self.assertTrue(kbpull._skill_reconcile_after_pull(self.memory("ops")))
        self.assertEqual(self.rows(), {"review": (UI, "installed"),
                                       "deploy": (OPS, "quarantined")})
        self.assertIsNotNone(self.copy("review"))

    def test_reset_removes_only_the_own_ones(self):
        self.approve("ui", "review")
        self.approve("ops", "deploy")
        said = self.sync("ops", reset=True)[1]
        self.assertIn("removed 1 owned cache dir(s): deploy", said)
        self.assertIn("cleared the entries of this team, the skills of other teams stay (1)",
                      said)
        self.assertNotIn("cleared lockfile", said, "the entry of the other team is still there")
        self.assertNotIn("review", said)
        self.assertEqual(self.rows(), {"review": (UI, "installed")})
        self.assertIsNotNone(self.copy("review"))
        self.assertEqual(json.loads(self.sync("ops", reset=True, format="json")[1]), {
            "ok": True, "reset": True, "removed": [],
            "staying": {"of_other_teams": 1, "of_no_team_yet": 0}})
        self.assertIn("reset — cleared lockfile + removed 1 owned", self.sync("ui", reset=True)[1])
        self.assertEqual(self.file(), {"schema": 1, "skills": {}}, "nobody has one: as new")

    def test_the_list_shows_only_the_own_ones(self):
        self.approve("ui", "review")
        self.sync("ops")
        for typed in ({"status": True}, {"status": True, "format": "json"},
                      {"status_line": True}):
            code, out, err = self.sync("ops", **typed)
            self.assertEqual((code, err), (0, ""))
            self.assertIn("deploy", out)
            self.assertNotIn("review", out)

    def test_no_memory_no_skills_of_a_team(self):
        """The hook asks for the list on a computer without any memory, too."""
        self.approve("ui", "review")
        self.assertEqual(skillowner.load(None)["skills"], {})
        code, out, err = self.sync(os.path.join(self.tmp, "gone"), status_line=True)
        self.assertEqual((code, out), (125, ""), "here are teams, and this is none of them")
        self.assertIn("there is no memory at", err)
        os.remove(mysettings.path())
        self.assertEqual(self.sync(os.path.join(self.tmp, "gone"), status_line=True),
                         (0, "", ""))

    def test_the_folder_that_one_team_types_is_not_the_other_s(self):
        mine = self.folder("another", "harness")
        self.approve("ui", "review", harness_path=mine)
        self.approve("ops", "deploy")
        self.assertIsNotNone(self.copy("deploy"), "ops has typed no folder")
        self.assertIsNone(self.copy("deploy", mine))
        self.skill("ui", "lint")
        self.approve("ui", "lint")
        self.assertIsNotNone(self.copy("lint", mine), "ui has typed one, and it stays")

    def test_the_program_itself(self):
        def typed(team, *words):
            return subprocess.run(
                [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"), "skill",
                 "sync", *words], capture_output=True, encoding="utf-8",
                env=dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.memory(team)))
        self.skill("ops", "review", "Another text.")
        self.assertEqual(typed("ui", "--approve", "review").returncode, 0)
        done = typed("ops")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("quarantined=1", done.stdout)
        self.assertIn('memfor: the skill "review" was not taken over', done.stderr)
        self.assertEqual(typed("ops", "--approve", "review").returncode, 1)
        self.assertEqual(self.rows(), {"review": (UI, "installed"),
                                       "deploy": (OPS, "quarantined")})


class OneNameTwice(SkillsCase):
    def setUp(self):
        super().setUp()
        self.skill("ui", "review", "The text of ui.")
        self.skill("ops", "review", "The text of the others.")
        self.approve("ui", "review")
        self.before = self.read(self.lock), self.copy("review")

    def refused(self, said):
        self.assertIn("another team on this computer", said)
        self.assertIn("give this skill another name", said)
        for word in ("ui", UI, "work"):
            self.assertNotIn(word, said.split(), "a session names no other team")
        self.assertEqual((self.read(self.lock), self.copy("review")), self.before)

    def test_approving_it_is_refused_whatever_is_forced(self):
        for force in ({}, {"force_conflict": True}, {"force_shadow": True}):
            code, out, _err = self.sync("ops", approve="review", **force)
            self.assertEqual(code, 1)
            self.refused(out)

    def test_the_others_of_one_line_are_approved(self):
        self.skill("ops", "deploy")
        code, out, _err = self.sync("ops", approve="review,deploy", format="json")
        self.assertEqual(code, 1)
        self.assertEqual([row["outcome"] for row in json.loads(out)["results"]],
                         ["refused", "installed"])
        self.assertEqual(self.rows(), {"review": (UI, "installed"),
                                       "deploy": (OPS, "installed")})

    def test_a_sync_and_the_list_say_it_and_go_on(self):
        for typed in ({}, {"status": True}):
            code, out, err = self.sync("ops", **typed)
            self.assertEqual(code, 0)
            self.refused(err)
            self.assertNotIn("review", out)
        self.assertEqual(self.sync("ui")[2], "", "the team that has it reads nothing")

    def test_rejecting_and_uninstalling_are_refused(self):
        for typed in ({"reject": "review"}, {"uninstall": "review"}):
            code, _out, err = self.sync("ops", **typed)
            self.assertEqual(code, 1)
            self.refused(err)

    def test_when_the_first_team_lets_go_the_second_can_have_it(self):
        self.sync("ui", uninstall="review")
        self.approve("ops", "review")
        self.assertEqual(self.rows(), {"review": (OPS, "installed")})
        self.assertIn(b"the others", self.copy("review"))


class FromBeforeTheIds(SkillsCase):
    """`review` was approved by ui when no entry said whose it is."""

    def setUp(self):
        super().setUp()
        self.skill("ui", "review")
        self.before_ids("ui")
        self.approve("ui", "review")
        self.assertEqual(self.rows(), {"review": (None, "installed")})

    def test_a_memory_without_an_id_goes_on_as_before(self):
        before = self.read(self.lock)
        self.assertNotIn(b"team", before)
        self.assertIn("unchanged=1", self.sync("ui")[1])
        self.assertEqual(self.read(self.lock), before)
        shutil.rmtree(os.path.join(self.memory("ui"), "skills"))
        self.assertIn("revoked=1", self.sync("ui")[1])
        self.assertIsNone(self.copy("review"))

    def test_a_memory_without_an_id_leaves_what_belongs_to_a_team(self):
        self.skill("ops", "deploy")
        self.approve("ops", "deploy")
        self.sync("ui")
        self.assertEqual(self.rows(), {"review": (None, "installed"),
                                       "deploy": (OPS, "installed")})

    def test_the_next_sync_of_its_team_writes_the_id(self):
        self.gets_its_id("ui", UI)
        code, out, err = self.sync("ui")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("unchanged=1", out)
        self.assertEqual(self.rows(), {"review": (UI, "installed")})
        self.assertIsNotNone(self.copy("review"))

    def test_another_team_does_not_take_it_away(self):
        """The first sync after the ids is not always the one of the right team."""
        self.skill("ops", "deploy")
        for _again in range(2):
            code, out, err = self.sync("ops")
            self.assertEqual((code, err), (0, ""))
            self.assertIn("revoked=0", out)
            self.assertNotIn("review", self.sync("ops", status_line=True)[1])
        self.assertEqual(self.rows(), {"review": (None, "installed"),
                                       "deploy": (OPS, "quarantined")})
        self.assertIsNotNone(self.copy("review"))

    def test_the_only_memory_owns_them_all(self):
        """One person, one team: gone means gone, and changed means asked again."""
        self.alone()
        self.gets_its_id("ui", UI)
        self.skill("ui", "lint")
        self.sync("ui", approve="lint")
        self.skill("ui", "review", "A new text.")
        self.assertIn("quarantined=1", self.sync("ui")[1])
        self.assertIsNone(self.copy("review"))
        shutil.rmtree(os.path.join(self.memory("ui"), "skills"))
        self.assertIn("revoked=2", self.sync("ui")[1])

    def test_a_removed_skill_of_the_only_memory_is_revoked(self):
        self.alone()
        self.gets_its_id("ui", UI)
        shutil.rmtree(os.path.join(self.memory("ui"), "skills"))
        self.assertIn("revoked=1", self.sync("ui")[1])
        self.assertIsNone(self.copy("review"))

    def test_what_counts_as_another_memory(self):
        def leaves_it():
            lock = skillowner.load(self.memory("ops"))
            return sorted(lock.others) == ["review"]
        self.assertTrue(leaves_it(), "another team of mine")
        shutil.rmtree(self.memory("ui"))
        self.settings(repositories={"work": self.enter("work", "ana", ["ops"])})
        self.assertFalse(leaves_it(), "ops is the only one")
        self.team(self.root, "more", "id-work-more")
        self.assertTrue(leaves_it(), "a team of others in this repository")
        shutil.rmtree(self.memory("more"))
        self.write(mysettings.path(), "{ broken")
        self.assertTrue(leaves_it(), "settings that nobody can read")
        os.remove(mysettings.path())
        self.assertFalse(leaves_it(), "no settings, no other memory")
        file = self.file()
        file["skills"]["lint"] = {"status": "blocked", "team_id": "id-more-ui"}
        self.write(self.lock, json.dumps(file))
        lock = skillowner.load(self.memory("ops"))
        self.assertEqual(sorted(lock.others), ["lint", "review"], "an entry says it")

    def test_one_name_and_another_text_is_not_guessed(self):
        self.skill("ops", "review", "Another text.")
        before = self.read(self.lock), self.copy("review")
        code, _out, err = self.sync("ops")
        self.assertEqual(code, 0)
        self.assertIn("before skills belonged to a team", err)
        self.assertIn("skill sync --uninstall review", err)
        self.assertEqual(self.sync("ops", approve="review", force_conflict=True)[0], 1)
        self.assertEqual(self.sync("ops", reject="review")[0], 1)
        self.assertEqual((self.read(self.lock), self.copy("review")), before)

    def test_a_reset_says_that_a_skill_of_no_team_stays(self):
        self.skill("ops", "deploy")
        self.approve("ops", "deploy")
        said = self.sync("ops", reset=True)[1]
        self.assertIn("cleared the entries of this team, skills that belong to no team yet "
                      "stay (1) + removed 1 owned cache dir(s): deploy", said)
        self.assertEqual(self.rows(), {"review": (None, "installed")})
        self.assertEqual(json.loads(self.sync("ops", reset=True, format="json")[1])["staying"],
                         {"of_other_teams": 0, "of_no_team_yet": 1})

    def test_a_changed_text_that_only_this_memory_can_have_is_asked_about_again(self):
        """The change of a colleague comes together with the update, and nobody has typed
        `memfor setup`. A second team lies in the repository."""
        for settings in (True, False):
            if not settings:
                os.remove(mysettings.path())
                self.approve("ui", "review")
                file = self.file()
                del file["skills"]["review"]["team_id"]
                self.write(self.lock, json.dumps(file))
            self.gets_its_id("ui", UI)
            self.skill("ui", "review", "A new text, %s." % settings)
            self.assertIn("quarantined=1", self.sync("ui")[1])
            self.assertIsNone(self.copy("review"))
            self.assertIn("1 pending-approval\n  pending-approval: review",
                          self.sync("ui", status_line=True)[1])
            self.approve("ui", "review")
            self.assertEqual(self.rows(), {"review": (UI, "installed")})

    def test_the_start_of_a_chat_names_what_is_unclear(self):
        line = "installed, but of which team is unclear: review"
        self.assertNotIn(line, self.sync("ops", status_line=True)[1], "ui has it")
        self.skill("ops", "review", "Another text.")
        self.assertIn(line, self.sync("ops", status_line=True)[1])
        self.gets_its_id("ui", UI)
        self.assertNotIn(line, self.sync("ui", status_line=True)[1], "the approved text")
        for team in ("ui", "ops"):
            shutil.rmtree(os.path.join(self.memory(team), "skills"))
        for team in ("ui", "ops"):
            self.assertIn(line, self.sync(team, status_line=True)[1], "nobody has it")

    def test_the_way_out_that_the_sentence_names(self):
        self.skill("ops", "review", "Another text.")
        self.gets_its_id("ui", UI)
        self.skill("ui", "review", "A new text.")
        self.assertIn("--uninstall", self.sync("ui")[2])
        code, out, _err = self.sync("ui", uninstall="review")
        self.assertEqual(code, 0)
        self.assertIn("(removed cache copy)", out)
        self.approve("ui", "review")
        self.assertEqual(self.rows(), {"review": (UI, "installed")})
        self.assertIn(b"A new text.", self.copy("review"))

    def test_a_link_in_the_skill_is_no_proof(self):
        """A text that cannot be hashed is not the approved one."""
        self.skill("ops", "review", "Another text.")
        self.gets_its_id("ui", UI)
        with mock.patch.object(skillowner.skilllock, "_skill_tree_link", return_value="x"):
            self.assertEqual(sorted(skillowner.load(self.memory("ui")).others), ["review"])

    def test_what_a_person_has_rejected_stays_rejected(self):
        self.sync("ui", reject="review")
        self.sync("ops")
        self.assertEqual(self.rows(), {"review": (None, "blocked")}, "ops has no such skill")
        self.gets_its_id("ui", UI)
        self.assertEqual(self.sync("ui")[2], "")
        self.assertEqual(self.rows(), {"review": (UI, "blocked")})

    def test_what_is_not_installed_may_have_another_text(self):
        """No copy lies with the harness, so nothing can be lost: the memory that holds the
        skill has it, and the new text waits for a person."""
        self.sync("ui", reject="review")
        self.gets_its_id("ui", UI)
        self.skill("ui", "review", "A new text.")
        code, out, err = self.sync("ui")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("quarantined=1", out)
        self.assertEqual(self.rows(), {"review": (UI, "quarantined")})
        self.assertIsNone(self.copy("review"))

    def test_the_folder_typed_before_the_ids_stays_in_the_file(self):
        self.assertEqual(self.file()["harness_dir"], self.copies)
        self.gets_its_id("ui", UI)
        self.approve("ui", "review", harness_path=self.folder("new"))
        self.assertEqual(self.file()["harness_dir"], self.copies)
        self.assertEqual(self.file()["harness_dirs"], {UI: self.folder("new")})
        self.sync("ui", reset=True)
        self.assertEqual(self.file(), {"schema": 1, "skills": {}})


class WhoseIsNotKnown(SkillsCase):
    def test_nothing_is_touched_while_the_id_cannot_be_read(self):
        self.skill("ui", "review")
        self.approve("ui", "review")
        shutil.rmtree(os.path.join(self.memory("ui"), "skills"))
        place = os.path.join(self.memory("ui"), teamid.FILE)
        os.remove(place)
        os.mkdir(place)  # there, and no system can read it as a file
        before = self.read(self.lock)
        for typed, end in (({}, "Nothing was saved."), ({"reset": True}, "Nothing was saved."),
                           ({"approve": "review"}, "Nothing was saved."),
                           ({"status": True}, "Nothing was read."),
                           ({"status_line": True}, "Nothing was read.")):
            code, out, err = self.sync("ui", **typed)
            self.assertEqual((code, out), (125, ""), typed)
            self.assertIn("cannot be read", err)
            self.assertIn(end, err)
        self.assertFalse(kbpull._skill_reconcile_after_pull(self.memory("ui")))
        self.assertEqual(self.read(self.lock), before)
        self.assertIsNotNone(self.copy("review"))

    def test_the_same_where_nothing_is_set_up(self):
        """No lookup has asked for the id there, so the sync says it itself."""
        self.skill("ui", "review")
        self.approve("ui", "review")
        os.remove(mysettings.path())
        place = os.path.join(self.memory("ui"), teamid.FILE)
        os.remove(place)
        os.mkdir(place)
        before = self.read(self.lock)
        for typed, end in (({"reset": True}, "Nothing was saved."),
                           ({"status": True}, "Nothing was read.")):
            code, out, err = self.sync("ui", **typed)
            self.assertEqual((code, out), (1, ""), typed)
            self.assertIn(teamid.FILE, err)
            self.assertIn(end, err)
        self.assertEqual(self.read(self.lock), before)


class Exports(SkillsCase):
    def test_the_names_for_other_modules_are_there(self):
        for name in skillowner.__all__:
            self.assertTrue(hasattr(skillowner, name), name)
        self.assertEqual(skillowner.FIELD, "team_id", "the start options read it")
