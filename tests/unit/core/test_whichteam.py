"""Owning unit file for `agentware_lib.core.config.whichteam` (R-MOD-06).

The 106 cases of the reference model stand in `_whichteam_cases.py`; those that are
judged here run against real folders and real processes; those inside a session are also
asked whether the place may be used, as a whole command is. Then come the cases that the
model did not have; those about what is older than the settings stand in
`test_whichteam_before.py`. Every refusal leaves every file as it was, and every line
that it suggests is typed again and has to work.
"""

from tests._paths import link_folder
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._settings_support import SCRIPTS, config, mysettings
from tests.unit.core._whichteam_support import WorldTestCase, bare, startrecord, whichteam

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unittest
from unittest import mock


class CasesTest(WorldTestCase):

    def test_every_case_of_the_model_stands_somewhere_once(self):
        """106 cases: a word that comes later takes its cases out of LATER, and this
        number says that none is forgotten."""
        names = ([c[0] for c in cases.JUDGED + cases.INSIDE]
                 + [c[0] for rows in cases.LINES.values() for c in rows]
                 + [n for rows in cases.OTHERS.values() for n, _s in rows]
                 + [n for rows in cases.LATER.values() for n, _s in rows])
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(names), 106)
        self.assertEqual((len(cases.JUDGED), len(cases.INSIDE)), (50, 10))
        self.assertEqual({k: len(v) for k, v in cases.LINES.items()}, {27: 3, 28: 15})
        self.assertEqual({k: len(v) for k, v in cases.OTHERS.items()},
                         {29: 1, 30: 5, 31: 1})
        self.assertEqual({k: len(v) for k, v in cases.LATER.items()}, {1: 10, 2: 11})
        marks = {c[2] for c in cases.JUDGED} | {
            s for t in (cases.OTHERS, cases.LATER) for rows in t.values() for _n, s in rows}
        self.assertEqual(marks, {cases.NONE, cases.ALIVE, cases.ENDED})

    def test_the_cases_of_the_model(self):
        for name, world, state, line, env, want in cases.JUDGED:
            with self.subTest(case=name):
                self.tearDown()
                self.doCleanups()
                self.setUp()
                self.world(world)
                inside = None if state == cases.NONE else self.session(state)
                if isinstance(want, str):
                    self.assertEqual(self.short(self.ask(line, env, inside)), want)
                    continue
                said = self.refusal(line, *want, env=env, inside=inside)
                if name in ("14 not a member", "a team made by an older memfor"):
                    self.assertNotIn("New team:", said, "a repository of mine has it")
                self.type_again(said, env, inside)

    def type_again(self, said, env, inside):
        """What memfor suggests works: here, or in a new terminal if it says so."""
        if "new terminal and type" in said:
            env, inside = {}, None
            self.new_terminal()
        for line in self.suggested(said):
            self.ask(line, env, inside)

    def test_the_harness_has_the_same_order(self):
        self.build("memories", harness="codex")
        for line, env, want in (
                ("memfor", {}, "codex"), ("memfor", {"MEMFOR_HARNESS": "claude"}, "claude"),
                ("memfor --harness codex", {"MEMFOR_HARNESS": "claude"}, "codex")):
            got = self.ask(line, env)
            self.assertEqual((got.harness, got.program), (want, self.programs[want]))
        self.assertIsNone(self.ask("agentware recall x").harness, "nothing is opened")

    def test_only_plain_spaces_around_a_variable_do_not_count(self):
        self.build("memories", "work")
        self.assertEqual(self.short(self.ask("memfor", {"MEMFOR_TEAM": " ops\t"})),
                         "work/ops variable")
        self.refusal("memfor", "there is no team", env={"MEMFOR_TEAM": "ops\u00a0"})

    def test_no_default_harness(self):
        self.build("memories", default={})
        said = self.refusal("memfor", "you have 2 harnesses. Say which one:")
        self.assertEqual(self.suggested(said),
                         ["memfor --harness claude", "memfor --harness codex"])
        self.build("memories", default={}, ready=("codex",))
        self.assertEqual(self.ask("memfor").harness, "codex")
        self.build("memories", default={}, ready=())
        self.refusal("memfor", "no harness is set up", "memfor setup harness claude",
                     "memfor setup harness codex")


class InsideTest(WorldTestCase):
    """The cases of the model that need a record or a place."""

    def spoil(self, what, record):
        """Do `what`; the place that the command then asks for, None for its own."""
        teams = os.path.join(self.tmp, "work", "teams")
        ops, other = os.path.join(teams, "ops"), os.path.join(teams, "ui")
        text = self.read(record)
        if what == "half":
            text = text.replace(b"END=1\n", b"")
        elif what == "engine":
            engine = b"ENGINE=" + os.fsencode(self.folder("engine2"))
            text = re.sub(rb"(?m)^ENGINE=.*$", lambda _: engine, text)
        elif what == "folder":
            text = text.replace(os.fsencode(ops), os.fsencode(other))
        if text != self.read(record):
            with open(record, "wb") as f:  # as the person themselves could do it
                f.write(text)
        elif what == "outside":
            return os.path.join(ops, "learnings", "..", "..", "ui", "x.md")
        elif what == "link":
            place = os.path.join(ops, "learnings", "shortcut")
            return os.path.join(link_folder(os.path.join(other, "learnings"), place), "x.md")
        else:
            self.assertIn(what, ("rename", "replaced"), "that did nothing")
            os.rename(ops, os.path.join(teams, "platform"))
            if what == "replaced":
                self.team(os.path.join(self.tmp, "work"), "ops", "id-new-ops")
        return None

    def whole(self, line, env, place=None):
        """A whole command: it decides, and then it asks for the place."""
        choice = self.ask(line, env)
        with mock.patch.dict(os.environ, env):
            return startrecord.may_use(place or choice.memory, "learn" in line)

    def test_the_cases_of_the_model_inside_a_session(self):
        for name, state, line, what, want in cases.INSIDE:
            with self.subTest(case=name):
                self.tearDown()
                self.doCleanups()
                self.setUp()
                self.world("several")
                record = self.session(state)["MEMFOR_START"]
                env, place = {"MEMFOR_START": record}, None
                if isinstance(what, dict):
                    env.update((k, v.replace("{record}", record).replace("{tmp}", self.tmp))
                               for k, v in what.items())
                else:
                    self.assertEqual(self.whole(line, env)["TEAM_ID"], "id-work-ops")
                    place = self.spoil(what, record)
                before = self.everything()
                with self.assertRaises(startrecord.Refused) as got:
                    self.whole(line, env, place)
                self.assertEqual(got.exception.code, 125)
                self.assertEqual(self.everything(), before, "a refusal writes nothing")
                for text in want + ["Nothing was "]:
                    self.assertIn(text, bare(got.exception))


class RepositoryWordTest(WorldTestCase):

    def test_a_repository_alone(self):
        data = self.build("memories", "work", "client")
        self.assertEqual(self.short(self.ask("memfor --repo client")), "client/ui typed")
        self.assertEqual(self.short(self.ask("memfor", {"MEMFOR_REPO": "client"})),
                         "client/ui variable")
        said = self.refusal("memfor --repo work", 'you have 2 teams in "work"')
        self.assertEqual(self.suggested(said), ["memfor --team ops", "memfor --team work/ui"])
        data["default"]["team_id"] = "id-work-ui"
        self.settings(**data)
        self.assertEqual(self.short(self.ask("memfor --repo work")), "work/ui typed")
        self.refusal("agentware --repo work learn x", 'you have 2 teams in "work"')
        data["repositories"]["work"]["teams"] = {}
        self.settings(**data)
        self.refusal("memfor --repo work", 'none of your teams is in "work"')

    def test_team_and_repository(self):
        self.build("memories", "work", "client")
        self.assertEqual(self.short(self.ask("memfor --team ui --repo work")), "work/ui typed")
        self.assertEqual(self.short(self.ask("memfor --team work/ui --repo work")),
                         "work/ui typed")
        said = self.refusal("memfor --team work/ui --repo client",
                            "--team says work/ui, --repo says client. Say it once:")
        self.assertEqual(self.suggested(said),
                         ["memfor --team work/ui", "memfor --team ui --repo client"])
        self.refusal("memfor --team ops --repo client", 'there is no team "ops"',
                     "Did you mean:  memfor --team ops\n")

    def test_a_repository_that_is_not_there(self):
        self.build("memories", "work")
        self.refusal("memfor --repo wrk", 'there is no repository "wrk"',
                     "Did you mean:       memfor --repo work",
                     "Your repositories:  memories, work", "memfor setup repo NAME FOLDER")
        self.refusal("memfor --team nix/ops", 'there is no repository "nix"',
                     "Did you mean:       memfor --team work/ops")
        said = self.refusal("memfor --team wrk/garden", 'there is no repository "wrk"')
        self.assertNotIn("Did you mean", said, "work has no garden either")

    def test_one_repository_that_is_broken_stops_only_its_teams(self):
        self.build("memories", "work")
        self.write(os.path.join(self.tmp, "work", "teams", "registry.json"), "{ rubbish")
        self.assertEqual(self.short(self.ask("memfor")), "memories/personal default")
        self.refusal("memfor --team ops", "registry.json cannot be read",
                     "Other repositories go on working.")

    def test_a_default_that_is_gone_is_replaced_by_nobody(self):
        data = self.build("memories", "work")
        data["default"]["team_id"] = "id-of-old"
        self.settings(**data)
        said = self.refusal("memfor", "your default is not among your teams any more")
        self.assertEqual(len(self.suggested(said)), 3)
        os.rename(os.path.join(self.tmp, "memories"), os.path.join(self.tmp, "away"))
        self.build("work", default={"team_id": "id-work-ui"})
        shutil.rmtree(os.path.join(self.tmp, "work", "teams", "ui"))
        self.refusal("memfor", "carries the id of ui any more")


class SessionTest(WorldTestCase):

    def test_the_same_combination_typed_again_is_fine(self):
        self.build("memories", "work", "client")
        inside = self.session(cases.ALIVE)
        for line in ("memfor --team ops", "memfor --team work/ops", "memfor --repo work",
                     "memfor --harness claude", "agentware --team ops learn x"):
            self.assertEqual(self.short(self.ask(line, inside=inside)), "work/ops chat", line)
        env = {"MEMFOR_TEAM": "work/ops", "MEMFOR_REPO": "work", "MEMFOR_HARNESS": "claude"}
        self.assertEqual(self.short(self.ask("memfor", env, inside)), "work/ops chat")

    def test_a_name_of_before_that_leads_elsewhere_is_refused(self):
        """In a session they are the hand-over of its start, and nothing else."""
        self.build("memories", "work", "client")
        self.refusal("agentware learn x", "AGENTWARE_KNOWLEDGE_DIR=", "belongs to ops",
                     env={"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/client/teams/ui"},
                     inside=self.session(cases.ALIVE))

    def test_a_new_label_of_the_same_team(self):
        data = self.build("memories", "work")
        inside = self.session(cases.ALIVE)
        data["repositories"]["work"]["teams"]["id-work-ops"] = "platform"
        self.settings(**data)
        got = self.ask("memfor --team platform", inside=inside)
        self.assertEqual((self.short(got), got.team), ("work/ops chat", "platform"))
        data["repositories"]["work"]["teams"]["id-work-ui"] = "ops"
        self.settings(**data)
        self.refusal("memfor --team ops", "locked to platform", inside=inside)

    def test_a_name_that_two_teams_have_does_not_say_which(self):
        self.build("memories", "work", "client")
        inside = self.session(cases.ALIVE, "work", "ui")
        self.refusal("memfor --team ui", "locked to work/ui", inside=inside)
        self.assertEqual(self.ask("memfor --team work/ui", inside=inside).team, "work/ui")

    def test_another_combination_is_refused_and_no_other_name_is_said(self):
        self.build("memories", "work", "client")
        inside = self.session(cases.ALIVE)
        for line, asked in (("memfor --repo client", 'repository "client"'),
                            ("memfor --harness codex", "Codex"),
                            ("memfor --harness nix", 'harness "nix"'),
                            ("memfor --team ops --harness codex", "Codex."),
                            ("memfor --team nix", 'team "nix"'),
                            ("memfor --team client/ops", 'team "client/ops"')):
            said = self.refusal(line, "locked to ops, Claude Code", "You asked for " + asked,
                                inside=inside)
            self.assertNotIn("personal", said)
        for name, value in (("MEMFOR_REPO", "client"), ("MEMFOR_HARNESS", "codex")):
            self.refusal("memfor", "%s=%s is set inside" % (name, value),
                         env={name: value}, inside=inside)
        self.refusal("memfor --team work/ui --repo client", "Say it once:", inside=inside)

    def test_the_four_answers_of_alive(self):
        """Two teams, then one alone, whose text can reach no other memory. The answers
        themselves are tried with real processes in `test_startrecord.py`."""
        ended, elsewhere = "a session that has ended", "belongs to another session"
        for names, want in (
                (("memories", "work"), {"mine": None, "unknown": None, "ended": ended,
                                        "elsewhere": elsewhere}),
                (("client",), {"mine": None, "unknown": None, "ended": None,
                               "elsewhere": None})):
            self.build(*names, default={"harness": "claude"})
            inside = self.session(cases.ALIVE, *(("work", "ops") if len(names) > 1
                                                 else ("client", "ui")))
            for state, text in want.items():
                for line, end in (("memfor", "started"), ("agentware learn x", "saved"),
                                  ("agentware recall x", "read")):
                    with self.subTest(teams=names, alive=state, line=line), \
                            mock.patch.object(startrecord, "alive", lambda _r: state):
                        if text:
                            self.refusal(line, text, "Nothing was %s." % end, inside=inside)
                        else:
                            self.ask(line, inside=inside)
        with mock.patch.object(startrecord, "alive", lambda _r: "ended"):
            self.assertEqual(self.ask("memfor", inside=inside).why, "only",
                             "as in a plain terminal")
        with mock.patch.object(startrecord, "alive", lambda _r: "elsewhere"):
            self.assertEqual(self.ask("memfor", inside=inside).way, "session")

    def test_the_hand_over_of_an_ended_session_counts_no_more(self):
        self.build("client", default={"harness": "claude"})
        inside = self.session(cases.ENDED, "client", "ui")
        self.assertEqual(self.short(self.ask(
            "agentware learn x", {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/nowhere"}, inside)),
            "client/ui only")

    def test_a_neighbour_in_the_repository_is_another_memory(self):
        self.build("client", default={"harness": "claude"})
        self.team(os.path.join(self.tmp, "client"), "black", "id-client-black")
        self.refusal("memfor", "has ended", "memfor --team ui",
                     inside=self.session(cases.ENDED, "client", "ui"))

    def test_an_ended_session_needs_a_typed_team(self):
        self.build("memories", "work")
        inside = self.session(cases.ENDED)
        for line, env in (("memfor --repo work", {}), ("memfor", {"MEMFOR_TEAM": "ops"}),
                          ("memfor --harness claude", {})):
            self.refusal(line, "has ended", env=env, inside=inside)

    def test_nobody_asks_twice_whether_a_session_is_alive(self):
        self.build("memories", "work")
        asked = []
        with mock.patch.object(startrecord, "alive",
                               lambda r: asked.append(r) or "ended"):
            with self.assertRaises(whichteam.Refused):
                self.ask("memfor", inside=self.session(cases.ALIVE))
        self.assertEqual(len(asked), 1)

    def test_a_choice_as_the_fields_of_a_record(self):
        data = self.build("memories", "work", "client", switches=self.folder("off"))
        given = whichteam.for_record(self.ask("memfor --team work/ui"), KIND="chat",
                                     ROLE="work")
        self.assertEqual((given["TEAM"], given["REPO_NAME"], given["WHY"], given["ME"]),
                         ("ui", "work", "typed", "a.miller"))
        self.assertEqual(given["SWITCHES"], data["switches"])
        inside = startrecord.handover(startrecord.write(given))
        again = self.ask("memfor", inside=inside)
        self.assertEqual(whichteam.for_record(again, KIND="chat", ROLE="work"),
                         dict(given, WHY="chat"), "a start inside is the same one")
        self.new_terminal()
        self.build("memories", flat=self.folder("notes"), default={})
        for line in ("agentware recall x", "agentware --team personal recall x"):
            with self.assertRaises(ValueError, msg="no harness is opened, or no team"):
                whichteam.for_record(self.ask(line))


#: One start as a process of its own, as a person or a chat would begin it.
STARTER = """
import json, sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.core.config.whichteam as w
how = json.loads(sys.argv[2])
got = w.decide(w.START, w.Typed(**how["typed"]))
print(json.dumps([got.memory, got.harness]))
"""


class ManyStartsTest(WorldTestCase):

    def test_sixty_starts_while_the_default_changes(self):
        """R2: ten at a time; typed, by variable, inside a session. None is wrong."""
        self.build("memories", "work", "client")
        chat, one_at_a_time = Session(self), threading.Lock()
        inside = self.session(cases.ALIVE, pid=chat.pid)
        done = threading.Event()
        changes = []

        def flip():
            ids = ("id-work-ops", "id-work-ui", "id-client-ui", "id-memories-personal")
            while not done.is_set():
                number = len(changes)
                mysettings.change(lambda d: mysettings.choose_default(
                    d, ids[number % 4], ("claude", "codex")[number % 2]))
                changes.append(number)

        def start(number):
            repository, team = (("work", "ops"), ("client", "ui"), ("memories", "personal"),
                                ("work", "ops"))[number % 4]
            harness = ("claude", "codex")[number // 4 % 2]
            typed, env = {}, dict(os.environ)
            word = "%s/%s" % (repository, team)
            want = [os.path.join(self.tmp, repository, "teams", team), harness]
            if number % 4 == 3:
                with one_at_a_time:
                    said = chat.run("import sys\nsys.argv = ['', %r, '{\"typed\": {}}']\n%s"
                                    % (SCRIPTS, STARTER), inside)
                want[1] = "claude"
                return None if said == json.dumps(want) else (number, want, said)
            if number % 8 < 4:
                typed = {"team": word, "harness": harness}
            else:
                env.update(MEMFOR_TEAM=word, MEMFOR_HARNESS=harness)
            out = subprocess.run(
                [sys.executable, "-c", STARTER, SCRIPTS,
                 json.dumps({"typed": typed})],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            return None if out.returncode == 0 and json.loads(out.stdout) == want else (
                number, want, out.stdout, out.stderr)
        flipper = threading.Thread(target=flip)
        flipper.start()
        try:
            with concurrent.futures.ThreadPoolExecutor(10) as pool:
                wrong = [w for w in pool.map(start, range(60)) if w]
        finally:
            done.set()
            flipper.join()
        self.assertEqual(wrong, [])
        self.assertGreaterEqual(len(changes), 8, "every default was there twice")


class EveryTeamTest(WorldTestCase):

    def test_a_nightly_job_visits_each_team(self):
        self.build("memories", "work", "client")
        os.rename(os.path.join(self.tmp, "client"), os.path.join(self.tmp, "away"))
        got = whichteam.every(whichteam.SAVE)
        self.assertEqual([(t.repository, t.name) for t, _c in got],
                         [("work", "ops"), ("memories", "personal"), ("client", "ui"),
                          ("work", "ui")])
        for team, choice in got:
            if team.repository == "client":
                self.assertIn('"client" is not at', str(choice))
            else:
                self.assertEqual(choice.team_id, team.id)
        os.remove(mysettings.path())
        self.assertEqual(whichteam.every(whichteam.SAVE), [])


class NamesTest(unittest.TestCase):

    def test_the_words_agree_with_the_configuration(self):
        self.assertEqual(config.CONFIG_KEY, "AGENTWARE_KNOWLEDGE_DIR")
        self.assertEqual(whichteam.Typed(), (None, None, None))


if __name__ == "__main__":
    unittest.main()
