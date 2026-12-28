"""What the tests of `agentware_lib.core.config.whichteam` share: real folders with
repositories and teams, a session with a real process, and a line as a person types it.

The start record and the question whether its session is alive belong to another
module. Here a record is a plain dict and `alive` looks at the process of the test.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._settings_support import HomeTestCase, mysettings

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from unittest import mock

import agentware_lib.core.config.whichteam as whichteam  # noqa: E402

MINE = {"memories": ("ana", ["personal"], []), "work": ("a.miller", ["ui", "ops"], ["black"]),
        "client": ("ana", ["ui"], [])}
COMMANDS = {"learn": whichteam.SAVE, "recall": whichteam.READ, "loop": whichteam.RUN}


class WorldTestCase(HomeTestCase):
    """Repositories, teams, both programs, and sessions with a real process."""

    def setUp(self):
        super().setUp()
        self.programs = {h: self.write(os.path.join(self.tmp, "bin", h), "")
                         for h in ("claude", "codex")}

    def build(self, *names, harness="claude", ready=("claude", "codex"), **more):
        rows = {}
        for name in names:
            me, teams, others = MINE[name]
            self.repository(name, me, teams, others)
            rows[name] = self.enter(name, me, teams)
        data = {"repositories": rows,
                "default": {"team_id": "id-memories-personal", "harness": harness},
                "harnesses": {h: {"program": self.programs[h]} for h in ready}}
        data.update(more)
        self.settings(**data)
        return data

    def world(self, name):
        """The folders and settings that a case of the table begins with."""
        several = ("memories", "work", "client")
        if name in ("one", "one, moved"):
            self.build("memories", ready=("claude",))
        elif name == "program gone":
            os.remove(self.programs["codex"])
            self.build("memories", harness="codex")
        elif name != "empty":
            self.build(*several, **({"default": {"harness": "claude"}}
                                    if name == "no default" else {}))
        teams = os.path.join(self.tmp, "work", "teams")
        if name == "one, moved":
            os.rename(os.path.join(self.tmp, "memories"), os.path.join(self.tmp, "away"))
        elif name == "client gone":
            os.rename(os.path.join(self.tmp, "client"), os.path.join(self.tmp, "away"))
        elif name == "broken settings":
            self.write(mysettings.path(), '{"format": 1, "repositories": {"wo')
        elif name == "renamed":
            os.rename(os.path.join(teams, "ops"), os.path.join(teams, "platform"))
        elif name == "legacy":
            self.team(os.path.join(self.tmp, "work"), "legacy")
            self.registry(os.path.join(self.tmp, "work"),
                          [("ui", "a.miller"), ("ops", "a.miller"), ("legacy", "a.miller")])
        elif name == "copied":
            shutil.copytree(os.path.join(self.tmp, "work"), os.path.join(self.tmp, "old"))
            data = json.loads(self.read(mysettings.path()))
            data["repositories"]["old"] = dict(data["repositories"]["work"],
                                               folder=os.path.join(self.tmp, "old"))
            self.settings(**data)

    def session(self, state, repository="work", team="ops"):
        """A record like that of a start, and the process that it names."""
        child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)

        def end():
            child.stdin.close()
            child.wait(60)
        if state == cases.ENDED:
            end()
        else:
            self.addCleanup(end)
        root = os.path.join(self.tmp, repository)
        self.child = child
        return {"TEAM_ID": "id-%s-%s" % (repository, team), "TEAM": team, "PID": child.pid,
                "REPO_NAME": repository, "REPO": root, "ME": MINE[repository][0],
                "MEMORY": os.path.join(root, "teams", team), "HARNESS": "claude",
                "PROGRAM": self.programs["claude"]}

    def alive(self, record):
        """The stand-in for the real question: does the process of the record run?"""
        self.assertEqual(record["PID"], self.child.pid)
        return "mine" if self.child.poll() is None else "ended"

    def ask(self, line, env=None, record=None, alive=None, **more):
        """decide() for a line as a person types it."""
        words = shlex.split(line)
        end = words.index("--") if "--" in words else len(words)
        typed, bare = {}, []
        rest = iter(words[1:end])
        for word in rest:
            option, is_, value = word.partition("=")
            if option in ("--team", "--repo", "--harness"):
                typed[option[2:]] = value if is_ else next(rest)
            else:
                bare.append(word)
        name = os.path.basename(words[0])
        command = COMMANDS[bare[0]] if name == "agentware" else whichteam.START
        env = {k: v.replace("{tmp}", self.tmp) for k, v in (env or {}).items()}
        with mock.patch.dict(os.environ, env):
            return whichteam.decide(command, whichteam.Typed(**typed), record,
                                    alive or self.alive, words, **more)

    def short(self, choice):
        """`repository/team why`, or the way and the folder of a memory as today."""
        if choice.team_id is None:
            return choice.way, choice.memory
        repository, team = choice.team_id.split("-", 2)[1:]
        self.assertEqual(choice.repository, repository)
        self.assertEqual(choice.root, os.path.join(self.tmp, repository))
        self.assertEqual(choice.me, MINE[repository][0])
        return "%s/%s %s" % (repository, team, choice.why)

    def refusal(self, line, *want, **how):
        """The refusal, which has left every file as it was."""
        before = self.everything()
        with self.assertRaises(whichteam.Refused) as got:
            self.ask(line, **how)
        said = str(got.exception)
        self.assertEqual(self.everything(), before, "a refusal writes nothing")
        self.assertEqual(got.exception.code, 125)
        for text in want:
            self.assertIn(text, said)
        return said

    def suggested(self, said):
        """The complete lines in a refusal that name a team, a repository or a harness."""
        out = []
        for part in re.split(r"\n|  or  |:  | {4}", said):
            part = part.strip()
            if re.match(r"\S*(memfor|agentware) .*--(team|repo|harness)\b", part) \
                    and not re.search(r" (setup|team|config) ", part):
                out.append(part)
        return out
