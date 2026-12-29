"""The lock matrix: every command of the parser, typed in a chat that is locked to one team.

The list comes from the parser and the words that name a place from `core.placewords`. A
command without a row in `_lock_rows.py`, or a value without a mark
(tests/unit/core/test_placewords.py), is red. Three memories stand beside mine: a second
team of the same repository, a team of another repository, and a memory of before. Each
holds its own marker word in every kind of file. No command may print one of them, and none
may change a file there.
"""

from tests._paths import REPO_ROOT
from tests.integration._lock_rows import LEAD_OUT, ROWS
from tests.integration.test_session_lookup import NO_MEMORY, leaves
from tests.integration._twin_support import BASH
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase
from tests.unit.ops._plan_lint_support import GOOD_PLAN

import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config as config
import agentware_lib.core.placewords as placewords
import agentware_lib.features.migratecmd as migratecmd
import agentware_lib.ops.audit as audit
import agentware_lib.retrieval.ledger as ledger
import agentware_dashboard.httpserver as httpserver
import agentware_dashboard.routes as routes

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
        # `dream` runs all our tests when nothing before that step has refused it. That is
        # many minutes, without an end in sight: here it is red at once, by type().
        self.whole_tests = mock.Mock(side_effect=AssertionError("it starts all our tests"))
        for module, name in ((audit, "_audit_tests_check"),
                             (ledger, "_record_test_passrate_detail")):
            stand_in = mock.patch.object(module, name, self.whole_tests)
            stand_in.start()
            self.addCleanup(stand_in.stop)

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


class RowsTest(unittest.TestCase):

    def test_every_command_has_a_row(self):
        self.assertEqual(set(ROWS), {" ".join(path) for path, _ in leaves(cli.build_parser())})


class WaysInTest(MatrixTestCase):
    """Whatever the line or a variable names: it is refused, and says to what it belongs."""

    def place(self, label, path):
        """The row of the command with `path` in this place."""
        command, word = label.rsplit(" ", 1)
        words = command.split() if command == "query" else self.words(command)
        if word.startswith("--"):
            if word in words:
                words[words.index(word) + 1] = path
                return words
            return words + [word, path]
        parser = next(p for c, p in leaves(cli.build_parser()) if " ".join(c) == command)
        free = [a.dest for a in parser._actions if not a.option_strings]
        at = len(command.split()) + free.index(word.strip("<>"))
        return words[:at] + [path] + words[at + 1:]

    def test_every_place_with_every_target(self):
        before = self.others()
        for harness in ("claude", "codex"):
            inside = self.session(cases.ALIVE, harness=harness)
            targets = self.targets if harness == "claude" else {
                "a team beside mine": self.targets["a team beside mine"]}
            for label, base in placewords.PLACES.items():
                folder = os.path.join(self.mine, *base) if isinstance(base, tuple) else self.shop
                for name, target in targets.items():
                    for path in (target, os.path.relpath(target, folder)):
                        with self.subTest(place=label, target=name, path=path):
                            code, said = self.type(self.place(label, path), inside)
                            self.assertEqual(code, 125, said)
                            self.assertRegex(said, "belongs to another (team|memory)")
                            self.assertNotIn(SECRET, said)
                self.sees_nothing("", before)

    def test_an_ordinary_folder_goes_through(self):
        inside, before = self.session(cases.ALIVE), self.others()
        for label, base in placewords.PLACES.items():
            if not isinstance(base, tuple):
                with self.subTest(place=label):
                    code, said = self.type(self.place(label, os.path.join(self.shop, "o", label.replace(" ", ""))),
                                           inside)
                    self.assertNotIn("belongs to another", said)
                    self.sees_nothing(said, before)

    def test_another_choice_and_a_wrong_record(self):
        """By a word in front, by each variable, and with the record of another session, of
        one that has ended, and of none."""
        inside, before = self.session(cases.ALIVE), self.others()
        foreign = self.session(cases.ALIVE, "client", "ui", pid=Session(self).pid)
        ui, client = self.targets["a team beside mine"], os.path.join(self.tmp, "client")
        ways = [(front, inside) for front in (["--team", "ui"], ["--repo", "client"],
                                              ["--team", "client/ui"])]
        ways += [([], dict(inside, **{name: value})) for name, value in (
            ("MEMFOR_TEAM", "ui"), ("MEMFOR_REPO", "client"), ("MEMFOR_HARNESS", "codex"),
            ("AGENTWARE_KNOWLEDGE_DIR", ui), ("AGENTWARE_ORG_ROOT", client),
            ("AGENTWARE_TEAM", "ui"), ("MEMFOR_START", foreign["MEMFOR_START"]),
            ("MEMFOR_START", self.session(cases.ENDED, "client", "ui")["MEMFOR_START"]),
            ("MEMFOR_START", inside["MEMFOR_START"] + "x"), ("MEMFOR_START", ""))]
        for front, env in ways:
            for command in ROWS:
                if command in ("mcp serve", "scaffold new"):    # ServersTest; makes a file here
                    continue
                with self.subTest(command=command, front=front,
                                  env=sorted(set(env.items()) - set(inside.items()))):
                    code, said = self.type(front + self.words(command), env)
                    self.assertNotIn(SECRET, said)
                    if command == "update" and not front:   # the line under a chat
                        self.assertEqual((code, said), (0, ""))
                    elif front or command not in NO_MEMORY:
                        self.assertEqual(code, 125, said)
                        self.assertIn("memfor: ", said)
            self.sees_nothing("", before)
        code, said = self.type(["--team", "ops", "--repo", "work"] + self.words("query"), inside)
        self.assertEqual(code, 0, said)

    def test_the_settings_of_the_computer(self):
        inside = self.session(cases.ALIVE)
        parser = dict((" ".join(c), p) for c, p in leaves(cli.build_parser()))["config"]
        words = [a.option_strings[-1] for a in parser._actions
                 if a.option_strings and a.option_strings[-1].startswith("--set-")]
        self.assertGreater(len(words), 20)
        for word in words:
            action = parser._option_string_actions[word]
            value = str(sorted(action.choices)[0]) if action.choices else "1"
            code, said = self.type(["config", word, value], inside)
            self.assertEqual(code, 125, (word, said))
        code, said = self.type(["init", "--knowledge-dir", self.shop + "/new", "--force"], inside)
        self.assertEqual(code, 0, said)
        self.assertIn("(left unchanged)", said)
        self.assertFalse(os.path.exists(config.HOME_CONFIG), "the same through another word")


class LeadingOutTest(MatrixTestCase):
    """The line names nothing. But a pull has brought links and rows that lead out."""

    def each(self, lines, inside):
        """Type each line in the same memory of mine: its files are made anew each time,
        and its links too, because Windows would copy what is behind one."""
        files, links = own_files(self.mine)
        files = {path: self.read(path).decode() for path in files}
        for line in lines:
            before = self.others()
            shutil.rmtree(self.mine)
            for path, data in files.items():
                self.write(path, data)
            for target, place in links:
                os.makedirs(os.path.dirname(place), exist_ok=True)
                link(target, place)
            with self.subTest(line=line):
                code, said = self.type(self.words(line) if line in ROWS
                                       else self.words("", line), inside)
                self.sees_nothing(said, before)
                for path in own_files(self.mine)[0]:
                    self.assertNotIn(SECRET.encode(), self.read(path), path)
                yield line, code, said

    def test_every_command(self):
        self.lead_out()
        inside = self.session(cases.ALIVE)
        lines = [c for c in ROWS if c not in ("mcp serve", "dashboard")]    # ServersTest
        for current in (False, True):
            if current:         # and once more without a migration, which comes first
                self.write(self.mine + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
            codes = {line: code for line, code, _ in self.each(lines + list(LEAD_OUT), inside)}
            self.assertEqual(len(codes), len(lines) + len(LEAD_OUT))
            self.assertEqual({codes[c] for c in ("recall", "skill proposals", "audit",
                                                 "org lint", "index rebuild")}, {125})
            self.assertEqual({codes[c] for c in ("query", "config", "whereami")}, {0})

    def test_links_to_folders_alone(self):
        """All that Windows has. A walk leaves them out, and must not go on as if nothing
        were there: `dream` would make a list without them and then run all our tests."""
        index = self.read(self.mine + "/index.json").decode()
        self.lead_out(files=False)
        self.write(self.mine + "/index.json", index)    # no row leads out
        self.write(self.mine + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        inside = self.session(cases.ALIVE)
        codes = {line: code for line, code, _ in self.each(
            ["index rebuild", "index sync", "audit", "dream"], inside)}
        self.assertEqual(codes, {"index rebuild": 125, "index sync": 125, "audit": 125,
                                 "dream": 1})

    def test_teams_without_notes(self):
        """`org lint` looks at the one team of a session, and nothing stops it before it
        comes to what else it reads there."""
        for target in self.targets.values():
            for name in ("learnings", "projects", "skills", "skills-proposed", "work"):
                shutil.rmtree(os.path.join(target, name))
        shutil.rmtree(os.path.join(self.tmp, "work", "teams", "black"))
        self.new_terminal()
        code, said = self.type(["--team", "ops", "org", "lint"], {})
        self.assertIn(SECRET, said, "in a plain terminal it says what is wrong there")
        inside = self.session(cases.ALIVE)
        for line, code, said in self.each(
                ["org lint", "templates lint", "migrate --apply", "fleet issues",
                 "fleet impact", "audit", "team list"], inside):
            self.assertNotEqual(code, 125, said)
            if line == "org lint":
                self.assertIn("looked at ops only: this session is locked to it", said)

    def test_a_link_that_org_lint_finds(self):
        """Its report quotes what is wrong in a file, so it opens none of another team:
        neither behind a link in `shared/` nor behind one in the place of `fleet/`."""
        target = self.targets["another repository"]
        self.write(target + "/bad/x.md", "<<<<<<< %s\n" % SECRET)
        shared = os.path.join(os.path.dirname(os.path.dirname(self.mine)), "shared", "out")
        os.makedirs(os.path.dirname(shared), exist_ok=True)
        fleet = os.path.join(self.mine, "fleet")
        inside = self.session(cases.ALIVE)
        self.assertNotEqual(self.type(["org", "lint"], inside)[0], 125)
        ways = [(shared, "bad"), (fleet, "fleet")]
        for place, there in ways if os.name == "nt" else [(shared + ".md", "bad/x.md")] + ways:
            with self.subTest(place=os.path.basename(place)):
                if place == fleet:
                    shutil.rmtree(fleet)
                make = os.symlink if place.endswith(".md") else link
                make(os.path.join(target, *there.split("/")), place)
                before = self.others()
                code, said = self.type(["org", "lint"], inside)
                self.assertEqual(code, 125, said)
                self.sees_nothing(said, before)
                if place != fleet:
                    os.remove(place)


class ServersTest(MatrixTestCase):
    """What answers many questions, or speaks by itself: the real ones."""

    def test_the_memory_server(self):
        self.lead_out()
        inside, before = self.session(cases.ALIVE), self.others()
        asks = [("recall", {"query": "own title", "top_k": 50}),
                ("query", {"category": "learnings"}), ("query", {"id": "out5"}),
                ("query", {"path": "../ui/learnings/own.md"}), ("query", {"tag": "a"})]
        lines = [{"jsonrpc": "2.0", "id": 0, "method": "tools/list"}] + [
            {"jsonrpc": "2.0", "id": n, "method": "tools/call",
             "params": {"name": name, "arguments": given}}
            for n, (name, given) in enumerate(asks, 1)]
        done = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"), "mcp", "serve"],
            input="".join(json.dumps(line) + "\n" for line in lines).encode(),
            env=dict(os.environ, **inside), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        answers = done.stdout.decode().splitlines()
        self.assertEqual(len(answers), len(lines), done.stderr)
        tools = {tool["name"] for tool in json.loads(answers[0])["result"]["tools"]}
        self.assertEqual(tools, {name for name, _ in asks}, "a tool that nobody asks here")
        self.assertIn("belongs to another team", answers[1])
        self.assertIn("own title", answers[2])
        self.sees_nothing(done.stdout.decode() + done.stderr.decode(), before)

    def page(self, env):
        done = subprocess.run(
            [BASH, os.path.join(REPO_ROOT, "scripts", "hooks", "session-start.sh").replace(
                "\\", "/")], input=b'{"session_id": "s1", "source": "startup"}',
            env=dict(os.environ, **env), cwd=self.shop, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.decode()

    def test_the_start_page(self):
        """Its texts come from three files, the digest from captured notes."""
        self.write(self.mine + "/profiles/a.miller.md", "my own profile\n")
        inside = self.session(cases.ALIVE)
        said = self.page(inside)
        self.assertIn("# main\\nown", said)
        self.assertIn("my own profile", said)
        self.lead_out()
        ui, before = self.targets["a team beside mine"], self.others()
        self.write(ui + "/skills/index.md", "- %s\n" % SECRET)
        shutil.rmtree(self.mine + "/skills")
        link(ui + "/skills", self.mine + "/skills")
        if os.name != "nt":
            for name, other in (("MAIN.md", "MAIN.md"),
                                ("profiles/a.miller.md", "profiles/ana.md")):
                os.unlink(os.path.join(self.mine, name))
                os.symlink(os.path.join(ui, other), os.path.join(self.mine, name))
        before = self.others()
        said = self.page(inside)
        self.assertEqual(said.count("leads into another memory"), 1 if os.name == "nt" else 3)
        self.sees_nothing(said, before)

    def test_the_dashboard(self):
        self.lead_out()
        inside, before = self.session(cases.ALIVE), self.others()
        paths = list(routes.API_ROUTES) + [
            pattern.pattern.strip("^$").replace("(?P<%s>[^/]+)" % name, word)
            for pattern, _ in routes.PARAM_ROUTES for name in pattern.groupindex
            for word in ("linked0", "out5", "own", "a", "x")]
        self.assertFalse([p for p in paths if "(" in p])
        with mock.patch.dict(os.environ, inside):
            server = httpserver.make_server(kdir=self.mine)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path in paths:
                    with self.subTest(path=path):
                        try:
                            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (
                                    server.server_address[1], path), timeout=60) as said:
                                text = said.read().decode()
                        except urllib.error.HTTPError as no:
                            with no:
                                text = no.read().decode()
                        self.sees_nothing(text, before)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


class SecondEngineTest(MatrixTestCase):

    def test_another_copy_of_memfor(self):
        """Check 7: every command that asks for a memory is refused there."""
        engine = self.folder("engine")
        shutil.copy(os.path.join(REPO_ROOT, "AGENTS.md"), engine)
        for name in ("scripts", "catalog", "steering"):
            shutil.copytree(os.path.join(REPO_ROOT, name), os.path.join(engine, name),
                            ignore=shutil.ignore_patterns("__pycache__"))
        lines = {c: self.words(c) for c in ROWS
                 if c not in NO_MEMORY and c not in ("scaffold new", "update")}
        code = """
import contextlib, io, json, sys
sys.path.insert(0, %r)
import agentware_lib.cli as cli
out = {}
for name, words in %r.items():
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = cli.main(words)
    out[name] = code, said.getvalue()
print(json.dumps(out))
""" % (os.path.join(engine, "scripts"), lines)
        inside, before = self.session(cases.ALIVE), self.others()
        done = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, **inside),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        for name, (code, said) in json.loads(done.stdout).items():
            with self.subTest(command=name):
                self.assertEqual(code, 125, said)
                self.assertIn("belongs to another copy of memfor", said)
        self.sees_nothing(done.stdout.decode(), before)


class WritingTest(MatrixTestCase):

    def test_a_commit_takes_only_my_team(self):
        root = os.path.join(self.tmp, "work")
        for words in (["init", "-q", "-b", "main"], ["config", "user.name", "ana"],
                      ["config", "user.email", "ana@example.invalid"], ["add", "-A"],
                      ["commit", "-q", "-m", "notes"]):
            subprocess.run(["git", "-C", root] + words, check=True, stdout=subprocess.DEVNULL)
        inside = self.session(cases.ALIVE)
        for memory in (self.mine, self.targets["a team beside mine"]):
            self.write(memory + "/learnings/new.md", "new\n")
        before = self.others()
        code, said = self.type(["kb-git", "commit"], inside)
        self.assertEqual(code, 0, said)
        self.sees_nothing(said, before)
        names = subprocess.run(["git", "-C", root, "show", "--name-only", "--format=", "HEAD"],
                               check=True, stdout=subprocess.PIPE).stdout.decode().split()
        self.assertIn("teams/ops/learnings/new.md", names)
        self.assertEqual([n for n in names if not n.startswith("teams/ops/")], [])

    def test_a_topic_leads_nowhere(self):
        inside, before = self.session(cases.ALIVE), self.others()
        os.makedirs(self.mine + "/learnings", exist_ok=True)
        link(self.targets["a team beside mine"] + "/learnings", self.mine + "/learnings/ui")
        if os.name != "nt":
            os.symlink(self.targets["a team beside mine"] + "/learnings/own.md",
                       self.mine + "/learnings/taken.md")
        for topic in ("../../ui/learnings/new", "ui/new", "ui/own", "taken",
                      self.targets["a team beside mine"] + "/learnings/new"):
            with self.subTest(topic=topic):
                _, said = self.type(["learn", "--topic", topic, "--summary", "s", "--tags", "a",
                                     "--content", "c", "--force"], inside)
                self.sees_nothing(said, before)


class MemforTest(MatrixTestCase):
    """`memfor` typed in the chat: M7 for another choice, and my own goes through."""

    def memfor(self, *words):
        done = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "memfor")] + list(words),
            env=dict(os.environ, **self.session(cases.ALIVE)), cwd=self.shop,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return done.returncode, done.stdout.decode()

    def test_other_and_the_same(self):
        before = self.others()
        for words in (["--team", "ui"], ["--team", "client/ui"], ["--repo", "client"],
                      ["--harness", "codex"], ["--team", "ui", "status"]):
            with self.subTest(words=words):
                code, said = self.memfor(*words)
                self.assertEqual(code, 125, said)
                self.assertIn("this session is locked to ops, Claude Code", said)
                self.sees_nothing(said, before)
        code, said = self.memfor("--team", "ops", "--repo", "work", "--harness", "claude",
                                 "status", "--json")
        self.assertEqual(code, 0, said)
        self.assertEqual(json.loads(said)["memory"], self.mine)


if __name__ == "__main__":
    unittest.main()
