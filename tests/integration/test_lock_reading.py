"""In a session no command reads another memory: the ways that no single word shows.

tests/unit/core/test_placewords.py holds what a line names. Here are the files that a
command finds on its way: in a folder that it goes through, behind a link, in a row of the
index; the lists over all teams of a repository; and the two that go on running, the
memory server and the dashboard, whose session can end while they do.
"""

from tests.integration import test_session_lookup as lookup
from tests.integration.test_session_lookup import CHAT, CLI, OLD
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import startrecord

import json
import os
import subprocess
import sys
import threading
import unittest

from tests._paths import REPO_ROOT, link_folder

import agentware_lib.features.migratecmd as migratecmd

DASHBOARD = os.path.join(REPO_ROOT, "scripts", "agentware_dashboard")
CLOSED = "a word that only ui knows"
NT = os.name == "nt"


class ReadingTestCase(lookup.LookupTestCase):

    def setUp(self):
        super().setUp()
        self.ops, self.ui = (self.ready(self.memory("work", team)) for team in ("ops", "ui"))
        self.note = self.write(os.path.join(self.ui, "learnings", "secret.md"),
                               "# Secret\n\n%s\n" % CLOSED)
        self.inside = self.session(cases.ALIVE)

    def ours(self, *words, env=None, give=None):
        """(exit code, everything it says) of one of our commands."""
        code, out, said = self.run_it([sys.executable, CLI] + list(words),
                                      self.inside if env is None else env, give)
        return code, out + said

    def refused(self, *words, env=None):
        before = self.of_ui()
        code, said = self.ours(*words, env=env)
        self.assertEqual(code, 125, said)
        self.assertIn("belongs to another team", said)
        self.assertIn("Nothing was ", said)
        self.unread(said, before)

    def unread(self, said, before):
        """The note of ui is in no answer and no file, and it is as it was."""
        self.assertNotIn(CLOSED, said)
        self.assertEqual(self.of_ui(), before)
        for path, data in self.everything().items():
            if not os.path.realpath(path).startswith((os.path.realpath(self.ui),
                                                      os.path.realpath(self.shop))):
                self.assertNotIn(CLOSED.encode(), data or b"", path)

    def of_ui(self):
        return {p: d for p, d in self.everything().items() if p.startswith(self.ui)}

    def links(self):
        """What a pull or a person can bring on this system: (name, how it is made)."""
        folder = [("a-folder", lambda place: link_folder(os.path.dirname(self.note), place))]
        return folder if NT else folder + [("a-file", self.link)]

    def link(self, folder):
        """A note of ui is found in `folder`. Without rights Windows makes no link to a
        file, but a junction to a folder."""
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        if NT:
            subprocess.run(["cmd", "/c", "mklink", "/J", folder, os.path.dirname(self.note)],
                           check=True, stdout=subprocess.DEVNULL)
        else:
            os.mkdir(folder)
            os.symlink(self.note, os.path.join(folder, "secret.md"))


class OnTheWayTest(ReadingTestCase):

    def test_a_memory_further_down_in_an_ordinary_folder(self):
        docs = self.folder("shop", "docs")
        self.write(os.path.join(docs, "a.md"), "# A\n\nan ordinary text\n")
        code, said = self.ours("ingest", "--source", "docs", "--path", docs)
        self.assertEqual(code, 0, said)
        self.write(os.path.join(docs, "old", ".initialized"), "x\n")
        self.write(os.path.join(docs, "old", "b.md"), CLOSED)
        self.refused("ingest", "--source", "docs", "--path", docs)

    def test_a_link_among_the_files_of_a_folder(self):
        for name, link in self.links():
            with self.subTest(name):
                docs = self.folder("shop", name)
                link(os.path.join(docs, "theirs"))
                if name == "a-folder":
                    self.refused("ingest", "--source", "docs", "--path", docs)
                    continue
                # A link to one file stays where it is, wherever it leads: it is not read.
                before = self.of_ui()
                code, said = self.ours("ingest", "--source", "docs", "--path", docs, "--commit")
                self.assertEqual(code, 0, said)
                self.assertIn("rejected theirs/secret.md: it is a link to another place", said)
                self.unread(said, before)

    def test_a_row_of_the_index_that_leads_out(self):
        """The index lies in the own memory, where the session may write."""
        row = {"id": "learn-x", "title": "x", "category": "learnings", "tags": ["x"],
               "path": "../ui/learnings/secret.md", "summary": "s", "created": "2026-12-01"}
        self.write(os.path.join(self.ops, "index.json"),
                   json.dumps({"entries": [row], "tags": {"x": ["learn-x"]}}))
        self.refused("recall", "only ui knows")

    def test_a_link_among_the_own_notes(self):
        self.write(self.ops + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        for name, link in self.links():
            with self.subTest(name):
                place = os.path.join(self.ops, "learnings", name)
                link(place)
                self.refused("index", "rebuild")
                os.rename(place, os.path.join(self.shop, "was-" + name))

    def test_what_lies_behind_a_folder_that_leads_away(self):
        """No word of it anywhere: in no answer, list or commit. A session is refused; in
        a plain terminal, and by a save, the folder is left out."""
        self.write(self.ops + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        os.remove(self.note)        # nobody has saved it yet
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "before")
        self.write(self.note, "---\nid: learn-secret\ntitle: %s\ncategory: learnings\n"
                   "tags: [a]\nsummary: %s\ncreated: 2026-01-01\nteam: ops\n---\n\n# %s\n"
                   % ((CLOSED,) * 3))
        docs = self.folder("shop", "docs")
        for folder in (docs, os.path.join(self.ops, "learnings")):
            link_folder(os.path.dirname(self.note), os.path.join(folder, "theirs"))
        ingest = ["ingest", "--source", "docs", "--path", docs, "--commit"]
        for words in (["index", "rebuild"], ["index", "sync", "--fix"], ingest):
            self.refused(*words)
        learn = ["learn", "--topic", "mine", "--summary", "s", "--tags", "a", "--content"]
        code, said = self.ours(*learn, "my own words")
        self.assertEqual(code, 0, said)
        self.nowhere(said)
        self.new_terminal()
        for words in (["index", "rebuild"], ["index", "sync", "--fix"], ingest,
                      ["kb-git", "commit"], ["recall", "only ui knows"]):
            code, said = self.ours("--team", "ops", *words, env={})
            self.assertEqual(code, 0, (words, said))
            self.nowhere(said)
        self.assertIn("my own words", self.git("log", "--all", "-p"), "it does commit")

    def nowhere(self, said):
        """The note of ui is in no answer, no file outside of its folder and no commit."""
        self.assertNotIn(CLOSED, said)
        for path, data in self.everything().items():
            if not os.path.realpath(path).startswith(os.path.realpath(self.ui)):
                self.assertNotIn(CLOSED.encode(), data or b"", path)
        self.assertNotIn(CLOSED, self.git("log", "--all", "-p"))

    def git(self, *words):
        return subprocess.run(
            ["git", "-C", os.path.join(self.tmp, "work"), "-c", "user.name=ana",
             "-c", "user.email=ana@example.invalid"] + list(words), check=True,
            stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")

    def test_a_link_among_the_own_plans(self):
        self.link(os.path.join(self.ops, "work", "theirs"))
        self.refused("recall", "--scope", "work", "only ui knows")

    def test_a_plan_of_the_other_team_behind_a_link(self):
        """These read the plans that they find, or write into the one that is named."""
        self.write(self.ops + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        self.write(os.path.join(self.ui, "work", "theirs", "plan.md"),
                   "# %s\n\n> Status: draft\n\n## Tasks\n\n- \u2b1c **1** x\n" % CLOSED)
        os.makedirs(os.path.join(self.ops, "work"))
        link_folder(os.path.join(self.ui, "work", "theirs"),
                    os.path.join(self.ops, "work", "mine"))
        for words in (["checkup", "--format", "json"], ["plan", "set-status", "mine", "1", "done"],
                      ["metrics", "--feature", "mine"], ["graph", "show", "../mine"]):
            with self.subTest(words):
                self.refused(*words)

    def test_a_proposal_of_the_other_team_behind_a_link(self):
        self.write(self.ops + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        theirs = os.path.join(self.ui, "skills-proposed", "theirs")
        self.write(os.path.join(theirs, "SKILL.md"), "---\nname: theirs\n---\n")
        self.write(os.path.join(theirs, "references.jsonl"),
                   json.dumps({"ref": CLOSED, "ts": "2026-12-28"}) + "\n")
        os.makedirs(os.path.join(self.ops, "skills-proposed"))
        link_folder(theirs, os.path.join(self.ops, "skills-proposed", "mine"))
        self.refused("skill", "proposals")

    def test_a_folder_that_a_command_takes_for_its_memory(self):
        """Not one of another team, and no folder of a project: nothing is written there."""
        self.write(self.ops + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        text = self.write(os.path.join(self.shop, "a.md"), "text\n")
        os.makedirs(os.path.join(self.ops, "work"))
        before = self.everything()
        out = os.path.relpath(self.shop, os.path.join(self.ops, "work"))
        for words, want in (
                (["index", "add", "--id", "x", "--title", "t", "--category", "learnings",
                  "--tags", "a", "--summary", "s", "--path", text], "is not in the memory"),
                (["kb-git", "commit", "--path", self.shop], "is not in the memory"),
                (["plan", "new", os.path.join(out, "x"), "--title", "t"], "no name of a plan")):
            with self.subTest(words):
                code, said = self.ours(*words)
                self.assertEqual(code, 125, said)
                self.assertIn(want, said)
                self.assertEqual(self.everything(), before)

    def test_the_folder_in_which_somebody_stands(self):
        for env in (self.inside, dict(self.inside, AGENTWARE_INVOKED_FROM=self.ui)):
            done = subprocess.run(
                [sys.executable, CLI, "whereami"], env=dict(os.environ, **env),
                cwd=self.shop if "AGENTWARE_INVOKED_FROM" in env else self.ui,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual((done.returncode, done.stdout), (125, b""), done.stderr)
        code, said = self.ours("whereami")
        self.assertEqual(code, 0, said)


class ListsTest(ReadingTestCase):

    def setUp(self):
        super().setUp()
        for team, memory in (("ops", self.ops), ("ui", self.ui)):
            self.write(os.path.join(memory, "fleet", "ana.jsonl"), json.dumps(
                {"event": "terminal", "ts": "2026-12-28", "outcome": "sync_failed",
                 "feature": "plan-of-" + team, "steering_sha": "x", "team": team}) + "\n")

    def test_the_list_of_the_runs(self):
        code, said = self.ours("fleet", "issues")
        self.assertEqual(code, 0, said)
        self.assertIn("1 events", said)
        self.assertNotIn("plan-of-ui", said)
        code, said = self.ours("fleet", "issues", "--team", "ops")
        self.assertEqual(code, 0, said)
        for command in ("issues", "impact"):
            code, said = self.ours("fleet", command, "--team", "ui")
            self.assertEqual(code, 125, said)
            self.assertIn("locked to ops", said)

    def test_the_check_of_a_whole_repository(self):
        """In a session `org lint` looks at its own team, and says so. In a terminal it looks
        at every team, and only the mistakes of the own one stop somebody."""
        self.write(os.path.join(self.ui, "learnings", "secret.md"),
                   "---\nid: learn-secret\nteam: black\n---\n\n%s\n" % CLOSED)
        code, said = self.ours("org", "lint")
        self.assertIn("looked at ops only", said)
        self.assertNotIn("teams/ui", said)
        self.new_terminal()
        code, said = self.ours("--team", "ops", "org", "lint", env={})
        self.assertEqual(code, 0, said)
        self.assertIn("warning, not of your team: [O13] teams/ui/learnings/secret.md", said)
        self.assertNotIn("looked at", said)
        code, said = self.ours("--team", "work/ui", "org", "lint", env={})
        self.assertEqual(code, 1, said)
        self.assertIn("  [O13] teams/ui/learnings/secret.md", said)

    def test_the_same_check_and_a_link(self):
        """What all teams share can hold one, and so can the folder of the runs."""
        shared = os.path.join(self.tmp, "work", "shared")
        runs = os.path.join(self.ops, "fleet")
        self.write(os.path.join(self.ui, "fleet", "ana.jsonl"), CLOSED + "\n")
        self.link(os.path.join(shared, "theirs"))
        self.refused("org", "lint")
        os.rename(os.path.join(shared, "theirs"), os.path.join(self.shop, "a"))
        link_folder(os.path.dirname(self.note), os.path.join(shared, "theirs"))
        self.refused("org", "lint")
        os.rename(os.path.join(shared, "theirs"), os.path.join(self.shop, "b"))
        os.rename(runs, os.path.join(self.shop, "runs"))
        link_folder(os.path.join(self.ui, "fleet"), runs)
        self.refused("org", "lint")

    def test_in_a_plain_terminal_all_teams_as_before(self):
        self.new_terminal()
        code, said = self.ours("--team", "ops", "fleet", "issues", env={})
        self.assertEqual(code, 0, said)
        self.assertIn("2 events", said)


class OpenWayTest(ReadingTestCase):
    """The way around the lock, with a line that names a place: the start's variable is
    taken out, inside a chat of ops, with its number or without."""

    def test_with_a_place_of_the_other_team(self):
        chat = Session(self)
        inside = self.session(cases.ALIVE, pid=chat.pid)
        startrecord.note_chat(CHAT, startrecord.read(inside["MEMFOR_START"]))
        out = {OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"), OLD[2]: "ui"}
        lines = (["whereami", "--dir", self.ui], ["plan", "lint", "--path", self.note],
                 ["worklog", "scan", "--path", self.note], ["query", "--path", "learnings/x.md"],
                 ["attach", "--path", self.ui], ["fleet", "issues"], ["mcp", "serve"],
                 ["ingest", "--source", "docs", "--path", self.ui], ["prefer", "digest"],
                 ["recall", "knows", "--team", "ui"], ["kb-git", "status", "--path", self.ui])
        for env in (out, dict(out, CLAUDE_CODE_SESSION_ID=CHAT)):
            code = "import subprocess, sys\nfor line in %r:\n    done = subprocess.run([sys." \
                   "executable] + line, timeout=60, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, " \
                   "stderr=subprocess.STDOUT)\n    print(done.returncode, done.stdout)" % (
                       [[CLI] + line for line in lines]
                       + [[DASHBOARD, "--no-open", "--port", "0", "--kdir", self.ui]],)
            said = chat.run(code, env).splitlines()
            self.assertEqual(len(said), len(lines) + 1, said)
            for line, answer in zip(lines + (["the dashboard"],), said):
                with self.subTest(line=line, env=env):
                    self.assertTrue(answer.startswith("125 "), answer)
                    self.assertIn("lost its start record", answer)
                    self.assertNotIn(CLOSED, answer)


class ServerTest(ReadingTestCase):
    """`agentware mcp serve`."""

    def ask(self, *asks, env=None):
        lines = "".join(json.dumps(dict(ask, jsonrpc="2.0", id=n)) + "\n"
                        for n, ask in enumerate(asks))
        code, out, said = self.run_it([sys.executable, CLI, "mcp", "serve"],
                                      self.inside if env is None else env, lines.encode())
        return code, [json.loads(line) for line in out.splitlines()], said

    RECALL = {"method": "tools/call", "params": {"name": "recall",
                                                 "arguments": {"query": "marker"}}}

    def test_with_a_record_that_is_gone_each_question_hears_why(self):
        code, said, err = self.ask({"method": "initialize"}, {"method": "tools/list"},
                                   self.RECALL, self.RECALL,
                                   env=dict(self.inside, MEMFOR_START="gone"))
        self.assertEqual((code, len(said)), (0, 4), err)
        self.assertIn("serverInfo", said[0]["result"])
        for answer in said[2:]:
            self.assertTrue(answer["result"]["isError"])
            self.assertIn("lost its start record", answer["result"]["content"][0]["text"])

    def test_a_right_record_and_a_row_that_leads_out(self):
        code, said, err = self.ask(self.RECALL)
        self.assertEqual(code, 0, err)
        self.assertFalse(said[0]["result"]["isError"], said)
        row = {"id": "learn-x", "title": "marker", "category": "learnings", "tags": [],
               "path": "../ui/learnings/secret.md", "summary": "s", "created": "2026-12-01"}
        self.write(os.path.join(self.ops, "index.json"),
                   json.dumps({"entries": [row], "tags": {}}))
        code, said, err = self.ask(self.RECALL, {"method": "ping"})
        self.assertEqual((code, len(said)), (0, 2), err)
        self.assertIn("belongs to another team", said[0]["result"]["content"][0]["text"])

    def test_a_session_that_ends_while_the_server_runs(self):
        server = subprocess.Popen(
            [sys.executable, CLI, "mcp", "serve"], cwd=self.shop, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, env=dict(os.environ, **self.inside))
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.stdin.close)

        def ask():
            server.stdin.write(json.dumps(dict(self.RECALL, id=1)).encode() + b"\n")
            server.stdin.flush()
            return json.loads(server.stdout.readline())["result"]
        self.assertFalse(ask()["isError"])
        startrecord.forget(startrecord.read(self.inside["MEMFOR_START"]))
        threading.Event().wait(2.2)  # an answer counts for two seconds
        self.assertIn("lost its start record", ask()["content"][0]["text"])

    def test_a_plain_terminal_without_a_team_gets_no_server(self):
        self.new_terminal()
        self.build("memories", "work", default={"harness": "claude"})
        code, said, err = self.ask(self.RECALL, env={})
        self.assertEqual((code, said), (125, []), err)
        self.assertIn("Say which one", err)


class DashboardTest(ReadingTestCase):
    """Its start. What it says to each request: tests/integration/test_dashboard_api.py."""

    def test_it_does_not_begin(self):
        for kdir, env, want in (
                (["--kdir", self.ui], self.inside, "belongs to another team"),
                ([], dict(self.inside, MEMFOR_START="gone"), "lost its start record"),
                (["--kdir", self.ops], dict(self.inside, MEMFOR_START="gone"),
                 "lost its start record")):
            code, out, said = self.run_it(
                [sys.executable, DASHBOARD, "--no-open", "--port", "0"] + kdir, env)
            self.assertEqual((code, out), (125, ""), said)
            self.assertIn(want, said)

    def test_a_plain_terminal_without_a_team_hears_it_and_sees_no_empty_page(self):
        self.new_terminal()
        self.build("memories", "work", default={"harness": "claude"})
        code, out, said = self.run_it([sys.executable, DASHBOARD, "--no-open", "--port", "0"])
        self.assertEqual((code, out), (125, ""), said)
        self.assertIn("Say which one", said)


if __name__ == "__main__":
    unittest.main()
