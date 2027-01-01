"""What `team create` and `team register` leave behind (`agentware_lib.ops.team`).

The names that are refused, the member list with the ids, a copied folder, and that both
commands save and send by themselves. How the two commands choose what to do stands in
`test_team.py`, the module's own unit file.
"""

import io
import json
import os
import shutil
import unittest
from unittest import mock

from tests.unit.ops._send_support import SendTestCase
from tests.unit.ops.test_team import Args, _read, _TeamCase, _write

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.typedline as typedline  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.team as team  # noqa: E402


class NameTest(_TeamCase):
    """A new name is plain, and a refused one makes nothing."""

    def names(self):
        out = []
        for folder, folders, files in os.walk(self.org):
            out += [os.path.relpath(os.path.join(folder, n), self.org)
                    for n in folders + files]
        return out

    def test_a_name_that_no_new_team_may_have(self):
        for name in ("../x", "status", "CON", "My Team", "a" * 41, "con"):
            rc, out, err = self.run_cmd(team_cmd="create", name=name, set_default=True)
            self.assertEqual((rc, out), (125, ""), name)
            self.assertIn("cannot be the name of a new team", err)
            self.assertIn("Nothing was made.", err)
        self.assertEqual((self.names(), self.config_writes), ([], []))

    def test_a_name_that_is_there_already_stays_valid(self):
        for name, sub in (("My Team", "register"), ("Ops", "create")):
            _write(os.path.join(self.org, "teams", name, "MAIN.md"), "x\n")
            _write(os.path.join(self.org, "teams", "registry.json"),
                   json.dumps({"teams": [{"name": "My Team"}], "members": []}))
            rc, _out, err = self.run_cmd(team_cmd=sub, name=name)
            self.assertEqual(rc, 0, err)

    def test_the_name_stands_there_without_an_option(self):
        import agentware_lib.cli as cli
        parser = cli.build_parser()
        for words in (["create", "ui"], ["create", "--name", "ui"], ["register", "ui"]):
            args = parser.parse_args(["team", *words])
            self.assertEqual(args.team_name or args.name, "ui")
        for words in (["create"], ["create", "ui", "--name", "ux"]):
            with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
                parser.parse_args(["team", *words])
        self.assertEqual(self.run_cmd(team_cmd="create", team_name="ui")[0], 0)


class MemberListTest(_TeamCase):

    def reg(self):
        return json.loads(_read(os.path.join(self.org, "teams", "registry.json")))

    def id_of(self, name):
        return _read(os.path.join(self.org, "teams", name, ".team-id")).strip()

    def test_each_row_gets_the_id_of_its_team(self):
        """Rows of older engines too, when the list is next written."""
        self.run_cmd(team_cmd="create", name="ops")
        reg = self.reg()
        self.assertEqual(reg["members"], [
            {"user": "alice", "team": "ops", "team_id": self.id_of("ops")}])
        self.assertNotIn("team_id", reg["teams"][0])
        del reg["members"][0]["team_id"]
        reg["members"].append({"user": "bob", "team": "gone"})
        reg["teams"].append({"name": "gone"})
        _write(os.path.join(self.org, "teams", "registry.json"), json.dumps(reg))
        self.run_cmd(team_cmd="create", name="ui")
        self.assertEqual([row.get("team_id") for row in self.reg()["members"]],
                         [self.id_of("ops"), None, self.id_of("ui")])

    def test_a_list_that_cannot_be_read_is_not_written_anew(self):
        path = os.path.join(self.org, "teams", "registry.json")
        for text in ("<<<<<<< HEAD\n{}", "[]", '{"teams": 3}'):
            _write(path, text)
            rc, _out, err = self.run_cmd(team_cmd="create", name="ui")
            self.assertEqual(rc, 125)
            self.assertIn("registry.json cannot be read", err)
            self.assertEqual(_read(path), text)
            self.assertFalse(os.path.exists(os.path.join(self.org, "teams", "ui")))

    def test_a_row_without_a_folder(self):
        _write(os.path.join(self.org, "teams", "registry.json"),
               json.dumps({"teams": [{"name": "ui"}], "members": []}))
        rc, _out, err = self.run_cmd(team_cmd="register", name="ui")
        self.assertEqual(rc, 125)
        self.assertIn("there is no folder teams/ui", err)
        self.assertEqual(self.reg()["members"], [])

    def test_the_second_team_and_every_other_one_are_told_who_reads_them(self):
        word = "Everybody who can push to this repository can write what your agents read"
        self.assertNotIn(word, self.run_cmd(team_cmd="create", name="ops")[2])
        for name in ("ui", "infra"):
            err = self.run_cmd(team_cmd="create", name=name)[2]
            self.assertIn(word, err)
            self.assertIn("Close open chats once.", err)
        self.assertNotIn(word, self.run_cmd(team_cmd="register", name="ui",
                                            handle="bob")[2])

    def test_a_default_that_is_there_stays(self):
        for key, value in (("AGENTWARE_TEAM", "ops"),
                           ("AGENTWARE_KNOWLEDGE_DIR", self.root)):
            with mock.patch.dict(os.environ, {key: value}):
                self.run_cmd(team_cmd="create", name="ui", set_default=True)
            self.assertEqual(self.config_writes, [], key)
        self.run_cmd(team_cmd="register", name="ui", set_default=True)
        self.assertEqual(self.config_writes[0], ("AGENTWARE_TEAM", "ui"))


class SettingsTest(_TeamCase):
    """With settings on this computer both commands enter the team there, and nowhere else."""

    def setUp(self):
        super().setUp()
        for name in ("AGENTWARE_ORG_ROOT", "AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_TEAM"):
            os.environ.pop(name, None)      # the home of _TeamCase puts them back
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        self.rows = {"work": {"folder": self.org, "me": "alice", "teams": {}}}

    def settings(self, **data):
        _write(mysettings.path(), json.dumps(dict(
            {"format": 1, "repositories": self.rows}, **data)))

    def teams(self, name="work"):
        return sorted(mysettings.load()["repositories"][name]["teams"].values())

    def test_without_settings_none_are_made_and_the_next_line_is_said(self):
        for sub in ("create", "register"):
            rc, _out, err = self.run_cmd(team_cmd=sub, name="ops", set_default=True)
            self.assertEqual(rc, 0, err)
            self.assertIn("type once:  %s setup" % typedline.program("memfor"), err)
        self.assertFalse(os.path.exists(mysettings.home()))

    def test_the_team_is_entered_with_its_id_and_config_env_stays(self):
        self.settings(tomorrow=1)
        rc, _out, err = self.run_cmd(team_cmd="create", name="ops", set_default=True)
        self.assertEqual((rc, self.config_writes), (0, []))
        self.assertNotIn("setup", err)
        got = mysettings.load()
        self.assertEqual(got["repositories"]["work"]["teams"], {
            _read(os.path.join(self.org, "teams", "ops", ".team-id")).strip(): "ops"})
        self.assertEqual((got["tomorrow"], "default" in got), (1, False))
        self.run_cmd(team_cmd="register", name="ops", handle="bob")
        self.run_cmd(team_cmd="create", name="ui", handle="bob")
        self.assertEqual(self.teams(), ["ops"], "the team of a colleague is not mine")
        self.assertEqual(self.run_cmd(team_cmd="register", name="ui", handle="@alice ")[0], 0)
        self.assertEqual(self.teams(), ["ops", "ui"])

    def test_the_repository_that_is_typed(self):
        self.rows["home"] = {"folder": self.home, "me": "alice", "teams": {}}
        self.settings()
        rc, _out, err = self.run_cmd(team_cmd="create", name="ops", handle="alice")
        self.assertEqual(rc, 125)
        self.assertIn("you have 2 repositories: home, work. Say which one:", err)
        self.assertIn("agentware team create ops --handle alice --repo NAME\n",
                      err.replace(".cmd ", " "))  # so our program is called on Windows
        self.assertIn("Nothing was made.", err)
        for word, said in (("wrk", 'no repository "wrk"'), ("", 'no repository ""')):
            rc, _out, err = self.run_cmd(team_cmd="create", name="ops", repo=word)
            self.assertEqual(rc, 125)
            self.assertIn(said, err)
            self.assertIn("Your repositories:  home, work", err)
        self.assertEqual((os.listdir(self.org), os.listdir(self.home)), ([], []))
        self.assertEqual(self.run_cmd(team_cmd="create", name="ops", repo="home")[0], 0)
        self.assertEqual((self.teams("home"), self.teams("work")), (["ops"], []))
        self.assertEqual(os.listdir(self.org), [])

    def test_the_only_repository_counts_and_a_variable_goes_before_it(self):
        self.rows["work"]["folder"] = self.home
        self.settings()
        self.run_cmd(team_cmd="create", name="ops")
        self.assertEqual((os.listdir(self.org), self.teams()), ([], ["ops"]))
        with mock.patch.dict(os.environ, AGENTWARE_ORG_ROOT=self.org):
            rc, _out, err = self.run_cmd(team_cmd="create", name="ui")
        self.assertEqual((rc, self.teams()), (0, ["ops"]))
        self.assertIn("your settings do not know it: they do not hold this repository", err)
        self.assertIn(typedline.suggest(["memfor", "setup", "repo", "NAME", self.org]), err)

    def test_a_broken_row_of_another_repository_stops_nothing(self):
        self.rows = {"a": "rubbish", "b": {"folder": os.path.join(self.root, "gone"),
                                           "me": "alice"}, **self.rows}
        self.settings()
        self.assertEqual(self.run_cmd(team_cmd="create", name="ops", repo="work")[0], 0)
        self.assertEqual(self.teams(), ["ops"])
        for word in "ab":
            rc, _out, err = self.run_cmd(team_cmd="create", name="ui", repo=word)
            self.assertEqual(rc, 125)
            self.assertIn('the repository "%s" is not at' % word, err)

    def test_settings_that_cannot_decide_make_nothing(self):
        for text, said in (("{ rubbish", "settings.json cannot be read"),
                           ('{"format": 2}', "made by a newer memfor")):
            _write(mysettings.path(), text)
            rc, out, err = self.run_cmd(team_cmd="create", name="ops")
            self.assertEqual((rc, out), (125, ""))
            self.assertIn(said, err)
            self.assertIn("Nothing was changed.", err)
        os.unlink(mysettings.path())
        rc, _out, err = self.run_cmd(team_cmd="create", name="ops", repo="work")
        self.assertEqual(rc, 125)
        self.assertIn("nothing is set up on this computer yet", err)
        self.assertEqual(os.listdir(self.org), [])

    def test_settings_without_a_memory_count_like_none(self):
        """A setup that has stopped early takes nothing away: the folder that the variables
        name is the memory still. With a word of this person for a repository it is not."""
        _write(mysettings.path(), '{"format": 1}')
        rc, _out, err = self.run_cmd(team_cmd="create", name="ops", repo="work")
        self.assertEqual((rc, os.listdir(self.org)), (125, []))
        self.assertIn("nothing is set up on this computer yet", err)
        self.assertEqual(self.run_cmd(team_cmd="create", name="ops")[0], 0)
        self.assertTrue(os.path.isdir(os.path.join(self.org, "teams", "ops")))

    def test_a_team_that_cannot_be_entered_is_made_and_the_person_is_told(self):
        self.settings()
        with mysettings._locked(), mock.patch.object(mysettings, "LOCK_WAIT_SECONDS", 0.1):
            rc, out, err = self.run_cmd(team_cmd="create", name="ops")
        self.assertEqual(rc, 0)
        self.assertIn("team create: alice -> ops", out)
        self.assertIn("The team ops stands in the member list, and your settings do not "
                      "know it: another command is changing them.", err)
        with mock.patch.object(mysettings.wholefile, "write_whole",
                               side_effect=OSError(28, "No space left")):
            said = team._known_from_now_on(self.org, "ops", "alice")
        self.assertIn("No space left", said[0])
        with mock.patch.object(team.teamsave, "ids", return_value={}):
            self.assertIn("it has no id yet", team._known_from_now_on(
                self.org, "ops", "alice")[0])
        self.assertEqual(self.teams(), [])


class CopyTest(_TeamCase):

    def setUp(self):
        super().setUp()
        self.run_cmd(team_cmd="create", name="ops")
        shutil.copytree(os.path.join(self.org, "teams", "ops"),
                        os.path.join(self.org, "teams", "copy"))

    def id_of(self, name):
        return _read(os.path.join(self.org, "teams", name, ".team-id")).strip()

    def test_a_copy_is_named_and_gets_its_own_id_when_a_person_says_so(self):
        for name, other in (("copy", "ops"), ("ops", "copy")):
            rc, _out, err = self.run_cmd(team_cmd="create", name=name)
            self.assertEqual(rc, 125)
            self.assertIn("the folders teams/%s and teams/%s have the same id"
                          % (name, other), err)
            self.assertIn("team register %s --new-id" % name, err)
        old = self.id_of("ops")
        rc, _out, err = self.run_cmd(team_cmd="register", name="copy", new_id=True)
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.id_of("ops"), old)
        self.assertNotEqual(self.id_of("copy"), old)

    def test_a_team_without_a_copy_keeps_its_id(self):
        shutil.rmtree(os.path.join(self.org, "teams", "copy"))
        old = self.id_of("ops")
        rc, _out, err = self.run_cmd(team_cmd="register", name="ops", new_id=True)
        self.assertEqual((rc, self.id_of("ops")), (125, old))
        self.assertIn("no other folder in this repository", err)
        rc, _out, err = self.run_cmd(team_cmd="register", name="ghost", new_id=True)
        self.assertEqual(rc, 1)
        self.assertIn("does not exist", err)


class SavedTest(SendTestCase):
    """In a repository with a server: both commands save and send by themselves."""

    def setUp(self):
        super().setUp()
        self.first_save()
        self.addCleanup(wholefile.begin)
        self.addCleanup(saver.FAULTS.clear)
        wholefile.begin()
        os.environ["AGENTWARE_ORG_ROOT"] = self.repo
        for name in ("HOME_CONFIG", "CONFIG_PATHS"):
            path = os.path.join(self.home, "config.env")
            patch = mock.patch.object(config, name,
                                      path if name == "HOME_CONFIG" else (path,))
            patch.start()
            self.addCleanup(patch.stop)

    def run_cmd(self, sub, name, handle="ana", **kw):
        err = io.StringIO()
        with mock.patch("sys.stderr", err), mock.patch("sys.stdout", io.StringIO()):
            rc = team.cmd_team(Args(team_cmd=sub, name=name, handle=handle,
                                    set_default=True, format="text", **kw))
        return rc, err.getvalue()

    def test_the_folder_the_id_and_the_list_are_on_the_server(self):
        self.assertEqual(self.run_cmd("create", "new")[0], 0)
        self.assertEqual(self.git("status", "--porcelain"), "")
        for name in ("teams/new/.team-id", "teams/new/MAIN.md", "teams/registry.json"):
            self.assertEqual(self.there(name), self.read(name))
            self.assertIsNotNone(self.there(name))

    def test_the_branch_is_noted_where_it_is_obvious(self):
        note = gitenv.Clone(self.repo).branch_note
        os.unlink(note)
        self.assertEqual(self.run_cmd("create", "new")[0], 0)
        self.assertIn('"branch": "refs/heads/main"', _read(note))

    def test_where_it_is_not_the_team_is_made_and_nothing_is_sent(self):
        """M13: which branch is the memory's? A person says it, not memfor."""
        os.unlink(gitenv.Clone(self.repo).branch_note)
        self.git("push", "-q", "-u", "origin", "main:other")
        self.git("checkout", "-q", "-b", "second", "origin/main")
        rc, err = self.run_cmd("create", "new")
        self.assertEqual(rc, 0, err)
        self.assertIn("does not know on which branch", err)
        self.assertIsNotNone(self.read("teams/new/.team-id"))
        self.assertIsNone(self.there("teams/new/.team-id"))
        self.assertFalse(os.path.exists(gitenv.Clone(self.repo).branch_note))

    def test_nothing_is_made_while_another_save_runs(self):
        self.addCleanup(setattr, saver, "WAIT", saver.WAIT)
        saver.WAIT = 0.1
        with mock.patch.object(team.teamsave, "news", return_value=[]), \
                gitenv.Lock(gitenv.Clone(self.repo).save_lock, 1), \
                self.assertRaises(filelock.NoLock):
            self.run_cmd("create", "new")
        for name in ("teams/new", "teams/registry.json"):
            self.assertFalse(os.path.exists(self.path(name)), name)

    def test_a_text_that_was_laid_aside_is_no_success(self):
        with mock.patch.object(team.teamsave.savewritten.Save, "run",
                               return_value=(["laid aside"], 1)):
            rc, err = self.run_cmd("create", "new")
        self.assertEqual((rc, "laid aside" in err), (1, True))

    def test_an_older_team_gets_its_id_when_somebody_registers(self):
        self.he({"teams/old/work/a.md": "a\n", "teams/registry.json":
                 '{"teams": [{"name": "old"}], "members": []}\n'})
        rc, err = self.run_cmd("register", "old", "ben")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.there("teams/old/.team-id"),
                         self.read("teams/old/.team-id"))
        self.assertIn(self.read("teams/old/.team-id").strip(),
                      self.there("teams/registry.json"))

    def taken(self, files, who):
        self.he(dict(files, **{"teams/new/.team-id": "id-his\n"}))
        rc, err = self.run_cmd("create", "new")
        self.assertEqual(rc, 125)
        self.assertIn("there is already a team new, made by %s." % who, err)
        self.assertEqual(self.read("teams/new/.team-id"), b"id-his\n")
        self.assertFalse(os.path.exists(config.HOME_CONFIG))

    def test_a_name_that_a_colleague_has_taken_meanwhile(self):
        self.taken({"teams/registry.json": '{"teams": [{"name": "new"}], "members": '
                                           '[{"user": "ben", "team": "new"}]}\n'}, "ben")

    def test_a_name_that_stands_in_no_member_list_is_taken_too(self):
        self.taken({}, "somebody else")

    def test_a_save_that_was_refused_is_made_by_the_same_line(self):
        hooks = os.path.join(self.repo, ".git", "hooks")
        self.hook(hooks, "pre-commit", "echo no; exit 1\n")
        rc, err = self.run_cmd("create", "new")
        self.assertEqual(rc, 0, err)
        self.assertIsNone(self.there("teams/new/.team-id"))
        os.unlink(os.path.join(hooks, "pre-commit"))
        self.assertEqual(self.run_cmd("create", "new")[0], 0)
        for name in ("teams/new/.team-id", "teams/registry.json"):
            self.assertEqual(self.there(name), self.read(name))


if __name__ == "__main__":
    unittest.main()
