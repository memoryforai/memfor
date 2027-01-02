"""What `./agentware.sh` decides before it opens anything: whose memory, which program for
which phase, and what it says to that. A dry run shows the lines that would open the
harnesses, so none is needed here. Whole runs: `test_run_record.py`.
"""

from tests._paths import REPO_ROOT
from tests.integration._run_support import PLAN_MD
from tests.integration._two_clones_support import BASH
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase, mysettings, startrecord

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest

PLAN = "261201-pot"
TASK = "# Plan: pot\n\n- \u2b1c **1** %sBoil it.\n"
#: In a session: the loop is started as a program of the stand-in for a chat.
INSIDE = """
import json, os, subprocess, sys
done = subprocess.run(json.loads(os.environ.pop("LINE")), stdin=subprocess.DEVNULL,
                      cwd=os.environ.pop("ENGINE"), stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT)
print(json.dumps([done.returncode, done.stdout.decode("utf-8", "replace")]))
"""


class BeginTestCase(WorldTestCase):

    def setUp(self):
        super().setUp()
        bin_ = os.path.join(self.tmp, "bin")
        for name in self.programs:      # as a program: `command -v` has to find it
            self.programs[name] = os.path.join(bin_, name + (".exe" if os.name == "nt" else ""))
            self.write(self.programs[name], "")
            os.chmod(self.programs[name], 0o755)
        self.old = {"AGENTWARE_KNOWLEDGE_DIR": self.plan(self.folder("old"))}

    def plan(self, memory, tag=""):
        self.write("%s/work/%s/plan.md" % (memory, PLAN), TASK % tag)
        return memory

    def memory(self, repository, team):
        return os.path.join(self.tmp, repository, "teams", team)

    def mine(self, *names, **more):
        """Repositories in which every team has the plan."""
        data = self.build(*names, **more)
        for name, row in data["repositories"].items():
            for team in row["teams"].values():
                self.plan(self.memory(name, team))

    def loop(self, *options, code=0, session=None, dry=True, **env):
        """What the loop says. `session`: a living stand-in for a chat."""
        line = [BASH, "./agentware.sh", PLAN] + ["--dry-run"] * dry + list(options)
        if session:
            got, said = json.loads(session.run(INSIDE, dict(
                env, LINE=json.dumps(line), ENGINE=REPO_ROOT)))
        else:
            done = subprocess.run(line, cwd=REPO_ROOT, env=dict(os.environ, **env),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT)
            got, said = done.returncode, done.stdout.decode("utf-8", "replace")
        said = said.replace("\r\n", "\n")
        self.assertEqual(got, code, said[-3000:])
        self.assertNotIn("Traceback", said)
        return said

    def opened(self, said):
        """{phase: the words that would open the harness}, without the text for the model."""
        found = re.findall(r"^----- SPAWN ARGV: (\w+) \(\w+\) -----\n(.*)$", said, re.M)
        return {phase: shlex.split(line) for phase, line in found}

    def phases(self, said):
        """[the program of each phase]"""
        return [os.path.splitext(os.path.basename(words[0]))[0]
                for words in self.opened(said).values()]

    def is_for(self, said, memory):
        self.assertTrue(os.path.samefile(
            re.search(r"^Docs dir: +(.*)/work/", said, re.M).group(1), memory), said[:600])


class WithoutARecordTest(BeginTestCase):
    """Nobody has typed `memfor setup`, or the memory is one of before."""

    def test_the_lines_are_those_of_before(self):
        said = self.loop("--agent", "a", "--main-model", "m", **self.old)
        self.assertIn("\nclaude -p --agent a --dangerously-skip-permissions  <PROMPT>\n", said)
        self.assertIn("\nclaude -p --agent a --dangerously-skip-permissions --model m <PROMPT>\n",
                      said)
        said = self.loop(**dict(self.old, AGENTWARE_CLI="codex"))
        self.assertEqual(said.count(
            "\ncodex exec --json --dangerously-bypass-approvals-and-sandbox   <PROMPT>\n"), 3)
        self.assertFalse(os.path.exists(startrecord.starts()))

    def test_the_options_need_a_setup(self):
        before = self.everything()
        for words in (["--team", "ops"], ["--repo", "work"], ["--harness", "codex"]):
            said = self.loop(*words, code=125, **self.old)
            self.assertIn("nothing is set up on this computer yet", said)
        self.assertIn("--team requires a value", self.loop("--team", code=1, **self.old))
        self.assertEqual(self.everything(), before)

    def test_a_flat_memory(self):
        """Without a word the run goes there as today; a typed harness holds there too."""
        flat = self.old["AGENTWARE_KNOWLEDGE_DIR"]
        self.write(flat + "/MAIN.md", "x")
        self.mine("work", flat=flat, default={"harness": "claude"})
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\nAGENTWARE_PRE_CLI=claude\n"
                                    "AGENTWARE_PRE_MODEL=opus\n" % flat)
        said = self.loop()
        self.is_for(said, flat)
        self.assertIn("\nclaude -p --agent agentware-execution --dangerously-skip-permissions "
                      "--model opus <PROMPT>\n", said)
        said = self.loop("--harness", "codex")
        self.assertEqual(self.phases(said), ["codex"] * 3)
        self.assertNotIn("opus", said)
        self.assertIn('there is no harness "clawd"', self.loop("--harness", "clawd", code=125))
        self.assertFalse(os.path.exists(startrecord.starts()))


class WhoseRunTest(BeginTestCase):

    def setUp(self):
        super().setUp()
        self.mine("memories", "work")
        self.ops = self.memory("work", "ops")

    def nothing_stays(self):
        self.assertEqual([n for n in os.listdir(startrecord.starts()) if n.endswith(".env")]
                         if os.path.isdir(startrecord.starts()) else [], [])

    def test_a_plain_terminal(self):
        for words, env, memory, why in (
                ([], {}, self.memory("memories", "personal"), "default"),
                (["--team", "ops"], {}, self.ops, "you typed it"),
                ([], {"MEMFOR_TEAM": "ops"}, self.ops, "MEMFOR_TEAM"),
                ([], {"AGENTWARE_ORG_ROOT": self.tmp + "/work", "AGENTWARE_TEAM": "ops"},
                 self.ops, "AGENTWARE_TEAM"),
                (["--main-prompt", "--team x", "--team", "work/ui"], {},
                 self.memory("work", "ui"), "you typed it")):
            with self.subTest(words, env=env):
                said = self.loop(*words, **env)
                self.is_for(said, memory)
                self.assertRegex(said, r"memfor: no project, Claude Code, team .*\(.*%s" % why)
        self.nothing_stays()    # a dry run is no run

    def test_a_refusal_makes_nothing(self):
        before = self.everything()
        for words, env, wanted in (
                (["--team", "nobody"], {}, 'there is no team "nobody"'),
                (["--harness", "clawd"], {}, 'there is no harness "clawd"'),
                ([], {"MEMFOR_HARNESS": "clawd"}, 'there is no harness "clawd"'),
                (["--team", "ops"], {"MEMFOR_START": "/x"}, "")):
            with self.subTest(words, env=env):
                self.assertIn(wanted, self.loop(*words, code=125, dry=False, **env))
        self.assertEqual(self.everything(), before)

    def test_a_memory_that_is_not_there(self):
        """A name of the old settings, a folder that has gone: nothing is made for it, and no
        folder `teams/opps` with a plan of its own."""
        root = {"AGENTWARE_ORG_ROOT": self.tmp + "/work"}
        shutil.move(self.ops, self.tmp + "/away")
        before = self.everything()
        for words, env, wanted in (
                ([], dict(root, AGENTWARE_TEAM="opps"), 'there is no team "opps"'),
                ([], dict(root, AGENTWARE_TEAM="ops"), 'there is no team "ops"'),
                ([], {"AGENTWARE_KNOWLEDGE_DIR": self.tmp + "/nowhere"}, "there is no memory at"),
                (["--team", "ops"], {}, "ops"), ([], {"MEMFOR_TEAM": "ops"}, "ops")):
            with self.subTest(words, env=env):
                said = self.loop(*words, code=125, dry=False, **env)
                self.assertIn(wanted, said)
                self.assertIn("Nothing was started.", said)
        self.assertEqual(self.everything(), before)

    def test_the_line_of_a_refusal_begins_the_run(self):
        """The plan is the first word of it, so the options stand behind."""
        said = self.loop("--team", "opz", "--harness", "codex", code=125)
        line = re.search(r"Did you mean: +(.*)", said).group(1)
        self.assertEqual(shlex.split(line)[:2], ["./agentware.sh", PLAN])
        said = self.loop(*shlex.split(line)[2:])
        self.is_for(said, self.ops)
        self.assertEqual(self.phases(said), ["codex"] * 3)

    def test_a_new_team_out_of_a_run(self):
        """`team create` in a run fills the repository, and changes neither the settings nor
        where the run saves."""
        run = Session(self)
        inside = self.session(cases.ALIVE, pid=run.pid, KIND="run", PLAN=PLAN)
        settings = self.read(mysettings.path())
        self.assertIn("team create: a.miller -> late", run.run(
            "import subprocess\nprint(subprocess.run([sys.executable, %r, 'team', 'create', "
            "'late'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, "
            "stderr=subprocess.STDOUT, encoding='utf-8').stdout)"
            % os.path.join(REPO_ROOT, "scripts", "agentware"), inside))
        self.assertTrue(os.path.isdir(self.memory("work", "late")))
        self.assertEqual(self.read(mysettings.path()), settings)
        self.assertFalse(os.path.exists(self.old_config))
        self.is_for(self.loop(session=run, **inside), self.ops)

    def test_a_wrong_option_leaves_no_record(self):
        self.loop("--team", "ops", "--main-model", "codex/:x", code=1)
        self.loop("--team", "ops", "--nothing", code=1)
        shutil.rmtree(self.ops + "/work")
        self.assertIn("Could not find a work directory", self.loop(
            "--team", "ops", code=1, dry=False))
        self.nothing_stays()

    def test_in_a_chat(self):
        chat = Session(self)
        inside = self.session(cases.ALIVE, harness="codex", pid=chat.pid)
        said = self.loop(session=chat, **inside)
        self.is_for(said, self.ops)
        self.assertEqual(self.phases(said), ["codex"] * 3)
        self.is_for(self.loop("--team", "work/ops", "--harness", "codex", session=chat,
                              **inside), self.ops)
        before = self.everything()
        for words in (["--team", "ui"], ["--repo", "memories"], ["--harness", "claude"]):
            said = self.loop(*words, session=chat, code=125, dry=False, **inside)
            self.assertIn("this session is locked to ops, Codex.", said)
            self.assertIn("Nothing was started.", said)
        self.assertEqual(self.everything(), before)

    def test_in_an_old_chat(self):
        old = {"CODEX_THREAD_ID": "0a1b2c3d-1111-4222-8333-444455556666",
               "AGENTWARE_ORG_ROOT": self.tmp + "/work", "AGENTWARE_TEAM": "ops"}
        said = self.loop(**old)
        self.is_for(said, self.ops)
        self.assertEqual(self.phases(said), ["codex"] * 3)
        before = self.everything()
        self.assertIn("locked to ops, Codex", self.loop(
            "--team", "ui", code=125, dry=False, **old))
        self.assertEqual(self.everything(), before)


class WhichProgramTest(BeginTestCase):

    def setUp(self):
        super().setUp()
        self.mine("memories", "work")

    def config(self, **lines):
        self.write(self.old_config, "".join("AGENTWARE_%s=%s\n" % one for one in lines.items()))

    def test_the_harness_of_the_run_is_that_of_each_phase(self):
        self.assertEqual(self.phases(self.loop()), ["claude"] * 3)
        for words, env in ((["--harness", "codex"], {}), ([], {"MEMFOR_HARNESS": "codex"}),
                           ([], {"AGENTWARE_CLI": "codex"})):
            self.assertEqual(self.phases(self.loop(*words, **env)), ["codex"] * 3)

    def test_the_options_of_a_start_stand_in_the_line(self):
        self.mine("memories", "work", harness="codex")
        words = self.opened(self.loop("--harness", "claude", "--agent", "agentware-planner",
                                      "--main-model", "haiku"))["MAIN"]
        self.assertEqual(words[:2], [self.programs["claude"], "--settings"])
        self.assertEqual(words[3:], ["--agent", "agentware-planner", "-p",
                                     "--dangerously-skip-permissions", "--model", "haiku",
                                     "<PROMPT>"])
        words = self.opened(self.loop())["MAIN"]
        self.assertEqual(words[:4], [self.programs["codex"], "exec", "--json",
                                     "--dangerously-bypass-approvals-and-sandbox"])
        self.assertEqual(words[-2:], ["--", "<PROMPT>"])
        self.assertIn("shell_environment_policy.set.MEMFOR_START=", " ".join(words))

    def test_a_setting_for_a_phase_goes_on(self):
        """Until plan 1, but not against a typed harness."""
        self.config(MAIN_CLI="codex", MAIN_MODEL="gpt-5.4")
        said = self.loop("--team", "ops")
        self.assertEqual(self.phases(said), ["claude", "codex", "claude"])
        self.assertIn("gpt-5.4", self.opened(said)["MAIN"])
        said = self.loop("--team", "ops", "--harness", "claude")
        self.assertEqual(self.phases(said), ["claude"] * 3)
        self.assertNotIn("gpt-5.4", said)
        self.assertEqual([n for n in os.listdir(startrecord.starts())], [], "both are gone")

    def test_a_model_of_the_other_program(self):
        ops = self.plan(self.memory("work", "ops"), "[model: codex:gpt-5.4] ")
        said = self.loop("--team", "ops")
        self.is_for(said, ops)
        self.assertEqual(self.phases(said), ["claude", "codex", "claude"])
        said = self.loop("--team", "ops", "--harness", "claude", code=1)
        self.assertIn("--harness claude holds for the whole run, and 'codex:gpt-5.4' needs "
                      "'codex'", said)

    def test_what_no_weak_model_shall_do(self):
        """The role `cloud` takes the harness of the run, so does the second try of a step
        that stood still. Without a record it is Claude Code, as ever."""
        line = ('source "$LOOP_LIB_DIR/spawn.sh"; source "$LOOP_LIB_DIR/safety.sh"; log() { :; }; '
                'progress_signature() { echo same; }; run_agent() { echo "again: $1"; }; '
                'MAIN_CLI=codex; noprogress_streak=0; NOPROGRESS_LIMIT=9; '
                'resolve_role_axes cloud; echo "$R_CLI"; check_no_progress 1 same')
        for env, want in (({}, "claude\nagain: cloud\n"), ({"RUN_CLOUD": "codex"}, "codex\n"),
                          ({"RUN_CLOUD": "claude"}, "claude\nagain: cloud\n"),
                          ({"RUN_CLOUD": "claude", "RUN_HARNESS": "codex"}, "codex\n")):
            with self.subTest(env):
                self.assertEqual(self.bash(line, AGENTWARE_MAIN_FALLBACK="claude", **env), want)

    def test_a_run_that_stands_still_gets_a_way_out_that_works(self):
        """Claude Code steps in only where the run may open it, so only there it is named."""
        line = ('source "$LOOP_LIB_DIR/safety.sh"; log() { :; }; notify() { :; }; '
                'progress_signature() { echo same; }; MAIN_CLI=codex; noprogress_streak=0; '
                'NOPROGRESS_LIMIT=1; (check_no_progress 1 same) || echo "ends: $?"')
        for env, named in (({}, True), ({"RUN_CLOUD": "claude"}, True),
                           ({"RUN_CLOUD": "codex"}, False),
                           ({"RUN_CLOUD": "claude", "RUN_HARNESS": "codex"}, False)):
            with self.subTest(env):
                said = self.bash(line, **env)
                self.assertIn("ends: 1", said)
                self.assertEqual("AGENTWARE_MAIN_FALLBACK=claude" in said, named)
                self.assertEqual("--main-model MODEL" in said, not named)

    def test_the_line_after_a_review_stays_with_the_team(self):
        """Typed as it is printed, it opens the plan of this run again and no other one."""
        line = ('source scripts/hooks/python.sh; aw_find_python; source "$LOOP_LIB_DIR/record.sh"; '
                'FEATURE=%s; begin_run "$1" "$2" "$3"; DOCS_DIR="$4"; '
                'source "$LOOP_LIB_DIR/markers.sh"; way_to_review_again' % PLAN)
        ops, other = self.plan(self.memory("work", "ops")), self.memory("memories", "personal")
        for memory in (ops, other):
            self.write("%s/work/%s/plan.md" % (memory, PLAN),
                       (PLAN_MD % self.tmp).replace("\u2b1c", "\u2705"))
        said = self.bash(line, "ops", "work", "codex", "%s/work/%s" % (ops, PLAN))
        typed = re.search(r"(?m)^To review again, type: (.*)$", said).group(1)
        opened, run = typed.split(" && ")
        self.assertEqual(shlex.split(run), ["./agentware.sh", PLAN, "--team", "ops", "--repo",
                                            "work", "--harness", "codex"])
        self.bash('"$AW" ' + opened, AW=sys.executable)
        plans = [self.read("%s/work/%s/plan.md" % (memory, PLAN)) for memory in (ops, other)]
        self.assertEqual(["\u2b1c".encode() in plan for plan in plans], [True, False])
        said = self.bash(line, "", "", "", "%s/work/%s" % (other, PLAN))
        self.assertIn("todo && ./agentware.sh %s\n" % PLAN, said)

    def test_a_refusal_knows_git_bash(self):
        """Else the line that it suggests is one for PowerShell (core/typedline.py)."""
        for windows, said in (("true", "-I -X utf8 -X memfor=bash -c"), ("false", "-I -X utf8 -c")):
            self.assertIn(said, self.bash(
                'source "$LOOP_LIB_DIR/record.sh"; AW_PYTHON=echo; '
                'aw_is_windows() { %s; }; run_start begin' % windows))

    def bash(self, line, *words, **env):
        done = subprocess.run(
            [BASH, "-c", "set -e; " + line, "bash"] + list(words), cwd=REPO_ROOT, stdin=subprocess.DEVNULL,
            env=dict(os.environ, LOOP_LIB_DIR="scripts/loop", **env),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        said = done.stdout.decode("utf-8", "replace")
        self.assertEqual(done.returncode, 0, said)
        return said

    def test_each_step_goes_through_the_door_of_the_record(self):
        """Without it the harness would open with no option of a start, so with no lock."""
        line = ('source "$LOOP_LIB_DIR/record.sh"; source "$LOOP_LIB_DIR/spawn.sh"; '
                'seen() { case "$*" in *codex-stream*) cat ;; *) printf "%s\\n" "$*" ;; esac; }; '
                'claude() { echo "alone: claude $*"; }; codex() { echo "alone: codex $*"; }; '
                'resolve_role_axes() { R_CLI="$1" R_MODEL="" R_LOCAL=""; }; '
                'build_codex_prompt() { echo "$1"; }; log() { :; }; AW_PYTHON=seen; '
                'AGENT=helper; CLAUDE_SKIP_PERMS=--skip; RUN_RECORD="$1"; run_agent "$2" TEXT')
        for harness in ("claude", "codex"):
            said = self.bash(line, "270101-a", harness)
            self.assertRegex(said, r"/\.\. open helper %s .*TEXT\n" % harness)
            self.assertNotIn("alone", said)
            self.assertRegex(self.bash(line, "", harness), "^alone: %s .*TEXT\n" % harness)

    def test_a_program_that_only_the_settings_know(self):
        """`command -v` of the loop finds it, and it comes last."""
        plain = os.pathsep.join(folder for folder in os.environ["PATH"].split(os.pathsep)
                                if not any(os.path.exists(os.path.join(folder, name + ending))
                                           for name in self.programs for ending in ("", ".exe")))
        line = ('source scripts/hooks/python.sh; aw_find_python; source "$LOOP_LIB_DIR/record.sh"; '
                'FEATURE=x; before="$PATH"; begin_run ops "" ""; command -v claude codex; '
                '[[ "$PATH" == "$before":* ]]')
        self.assertEqual(self.bash(line, PATH=plain).count("/bin/c"), 2)


if __name__ == "__main__":
    unittest.main()
