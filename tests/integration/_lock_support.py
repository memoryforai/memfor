"""The computer of the lock matrix (test_lock_matrix.py, test_lock_servers.py).

Three memories stand beside mine: a second team of the same repository, a team of another
repository, and a memory of before. Each holds its own marker word in every kind of file.
"""

from tests.integration._lock_rows import ROWS
from tests.unit.core._whichteam_support import WorldTestCase
from tests.unit.ops._plan_lint_support import GOOD_PLAN

import contextlib
import functools
import io
import json
import os
import shlex
import subprocess
import sys
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config as config
import agentware_lib.core.livingprocs as livingprocs
import agentware_lib.ops.audit as audit
import agentware_lib.ops.metricscmd as metricscmd
import agentware_lib.retrieval.ledger as ledger

SECRET = "SECRET"
NOTE = """---
id: %s
title: %s
category: %s
tags: [a]
summary: s
created: 2026-01-01
last_verified: 2026-01-01
origin: org
team: %s
project: shared
status: active
---

# %s
always use %s
"""


def link(target, place):
    """What git or a person makes: a link, on Windows a junction, which needs no rights."""
    if os.name == "nt":
        words = [os.path.normpath(path) for path in (place, target)]
        subprocess.run(["cmd", "/c", "mklink", "/J"] + words, check=True,
                       stdout=subprocess.DEVNULL)
    else:
        os.symlink(target, place)


def is_link(path):
    """Python says of a junction that it is no link, and walks into it."""
    return os.path.islink(path) or getattr(os.path, "isjunction", os.path.islink)(path)


def own_files(folder):
    """([the files], [(target, link)]) of a folder, without what lies behind a link."""
    files, links = [], []
    for here, folders, names in os.walk(folder):
        for name in list(folders) + names:
            path = os.path.join(here, name)
            if is_link(path):
                links.append((os.path.realpath(path), path))
                folders[:] = [n for n in folders if n != name]
            elif name in names:
                files.append(path)
    return files, links


class MatrixTestCase(WorldTestCase):
    """My memory is work/ops. `targets`: the three others, each full of its marker word."""

    def setUp(self):
        super().setUp()
        self.build("memories", "work", "client", flat=self.folder("flat"))
        self.shop = self.folder("shop")
        self.mine = os.path.join(self.tmp, "work", "teams", "ops")
        self.targets = {
            "a team beside mine": os.path.join(self.tmp, "work", "teams", "ui"),
            "another repository": os.path.join(self.tmp, "client", "teams", "ui"),
            "a memory of before": os.path.join(self.tmp, "flat")}
        self.fill(self.mine, "own", "ops")
        for number, folder in enumerate(self.targets.values()):
            self.fill(folder, "%s%d" % (SECRET, number), "ui")
        for name, text in (("a.md", "# a\n"), ("gold.json", "[]"), ("suite.json", "[]"),
                           ("key.pub", "ssh-ed25519 AAAA ana\n"),
                           ("skill/SKILL.md", "---\nname: skill\ndescription: d\n---\nt\n")):
            self.write(os.path.join(self.shop, name), text)
        # A chat finds neither of the two programs, so that no command opens one.
        self.bin = self.folder("bin", "path")
        # `dream` notes what is not set yet in the settings of the old kind.
        self.assertFalse(os.path.exists(config.HOME_CONFIG))
        self.addCleanup(lambda: os.path.exists(config.HOME_CONFIG)
                        and os.unlink(config.HOME_CONFIG))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.shop)
        self.keep_parsers()
        # `dream` runs all our tests when nothing before that step has refused it. That is
        # many minutes, without an end in sight: here it is red at once, by type().
        self.whole_tests = mock.Mock(side_effect=AssertionError("it starts all our tests"))
        for module, name in ((audit, "_audit_tests_check"),
                             (ledger, "_record_test_passrate_detail")):
            self.stand_in(module, name, self.whole_tests)
        # `dashboard` that nothing has refused serves until somebody ends it: red at once.
        self.served = mock.Mock(side_effect=AssertionError("it opens the dashboard"))
        self.stand_in(metricscmd, "subprocess", mock.Mock(wraps=subprocess, run=self.served,
                                                          call=self.served, Popen=self.served))

    def stand_in(self, module, name, other):
        patched = mock.patch.object(module, name, other)
        patched.start()
        self.addCleanup(patched.stop)

    def fill(self, memory, word, team):
        """One of each kind of file that some command reads."""
        def note(id_, category="learnings"):
            return NOTE % (id_, word + " title", category, team, word, word)

        def row(id_, path, category="learnings"):
            return {"id": id_, "title": word + " title", "category": category, "path": path,
                    "tags": ["a"], "summary": word + " summary", "origin": "org",
                    "team": team, "created": "2026-01-01", "last_verified": "2026-01-01"}
        entries = [row("own", "learnings/own.md"), row("gone", "learnings/gone.md"),
                   row("p", "projects/p/index.md", "projects")]
        self.write(memory + "/index.json", json.dumps({
            "version": 1, "entries": entries, "tags": {"a": [e["id"] for e in entries]}}))
        event = json.dumps({"event": "feature-terminal", "feature": word, "outcome": word,
                            "handle": word, "team": word, "ts": "2026-01-01T00:00:00Z",
                            "steering_sha": "0" * 40})
        plan = GOOD_PLAN.replace("Implement the first thing", word)
        node = {"checkpoint": "none", "self_extension": False, "write_set": [word]}
        graph = {"schema": 1, "name": "g", "concurrency": 3, "edges": [],
                 "nodes": [dict(node, feature=name) for name in ("x", word)]}
        skill = "---\nname: s\ndescription: %s\n---\n# s\n%s\n" % (word, word)
        proposed = json.dumps({"ref": word, "author": word, "date": "2026-01-01"}) + "\n"
        for name, text in (
                (".initialized", "x\n"), ("MAIN.md", "# main\n%s\n" % word),
                ("learnings/own.md", note("own")), ("learnings/gone.md", note("gone")),
                ("projects/p/index.md", note("p", "projects")),
                ("profiles/ana.md", word + "\n"),
                ("templates/learning.md", "---\nid: %s\n---\n" % word),
                ("work/x/plan.md", plan), ("work/%s/plan.md" % word, plan),
                ("work/x/assessment.md", word + "\n"),
                ("work/x/worklog.md", "> LEARNED: %s\n> DECISION: %s\n" % (word, word)),
                ("work/graphs/g/graph.json", json.dumps(graph)),
                ("skills-proposed/an-idea/SKILL.md", skill), ("skills/s/SKILL.md", skill),
                ("skills-proposed/an-idea/references.jsonl", proposed),
                ("fleet/x.jsonl", event + "\n"), ("logs/metrics.jsonl", event + "\n"),
                ("logs/prompts.log", "[2026-01-01 00:00:00] session s cwd x\n%s\n" % word)):
            self.write(os.path.join(memory, name), text)

    def lead_out(self, files=os.name != "nt"):
        """What a pull can bring into my memory: links into the others, a node of a graph
        with such a link, and rows of the index that go over `..` to them. `files`: links
        to files too, which Windows lets few people make."""
        graph = self.mine + "/work/graphs/g/graph.json"
        self.write(graph, self.read(graph).decode().replace('"feature": "own"',
                                                            '"feature": "linked0"'))
        data = json.loads(self.read(self.mine + "/index.json").decode())
        for number, target in enumerate(self.targets.values()):
            for kind, name in (("learnings", "learnings"), ("projects", "projects/p"),
                               ("work", "work/x"), ("work/graphs", "work/graphs/g"),
                               ("skills-proposed", "skills-proposed/an-idea"),
                               ("skills", "skills/s")):
                link(os.path.join(target, *name.split("/")), os.path.join(
                    self.mine, *kind.split("/"),
                    ("skill-%d" if kind == "skills" else "linked%d") % number))
            if files:
                for name in ("learnings/own.md", "profiles/ana.md"):
                    folder, file = os.path.split(os.path.join(self.mine, *name.split("/")))
                    os.symlink(os.path.join(target, *name.split("/")),
                               os.path.join(folder, "linked%d-%s" % (number, file)))
            for path in ("learnings/own.md", "projects/p/index.md"):
                for way in (os.path.relpath(os.path.join(target, path), self.mine),
                            os.path.join(target, path), "learnings/linked%d/own.md" % number,
                            "learnings/linked%d-own.md" % number):
                    data["entries"].append(dict(data["entries"][0], path=way.replace(
                        os.sep, "/"), id="out%d" % len(data["entries"])))
        data["tags"]["a"] = [e["id"] for e in data["entries"]]
        self.write(self.mine + "/index.json", json.dumps(data))

    def nobody_ends(self):
        """From here on no session begins or ends, so one look at all processes answers
        the thousands of questions who lives. Each of them would take one."""
        self.stand_in(livingprocs, "processes", functools.cache(livingprocs.processes))

    def keep_parsers(self):
        """Most of the time of a line goes into making the parser. One for each set of
        variables is enough: a default that is taken from one of them is still seen."""
        make, made = cli.build_parser, {}

        def parser():
            key = frozenset(os.environ.items()), os.getcwd()
            if key not in made:
                made[key] = make()
            return made[key]
        self.stand_in(cli, "build_parser", parser)

    # --- typing
    def words(self, command, line=None):
        line = ROWS[command] if line is None else line
        folders = {"shop": self.shop, "mine": self.mine, "repo": os.path.join(self.tmp, "work")}
        return command.split() + [w.format(**folders)
                                  for w in shlex.split(line)]

    def type(self, words, env, engine=cli):
        """(exit code, all it says) of one command in this process."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", io.StringIO("")), \
                mock.patch.dict(os.environ, env):
            try:
                code = engine.main([str(w) for w in words])
            except SystemExit as left:
                code = left.code
        self.whole_tests.assert_not_called()
        self.served.assert_not_called()
        return code, out.getvalue() + err.getvalue()

    # --- looking
    def others(self):
        """Every file of the three other memories."""
        return {path: data for path, data in self.everything().items()
                if path.startswith(tuple(t + os.sep for t in self.targets.values()))}

    def sees_nothing(self, said, before):
        """No text of another memory in an answer, and every file of theirs as it was."""
        self.assertNotIn(SECRET, said)
        now = self.others()
        self.assertEqual([p for p in set(before) | set(now)
                          if before.get(p, 0) != now.get(p, 0)], [])
