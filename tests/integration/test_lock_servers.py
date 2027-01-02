"""The lock matrix for what answers by itself: the memory server, the page at the start of a
chat, the dashboard; and for another copy of memfor. The commands: test_lock_matrix.py.
"""

from tests._paths import REPO_ROOT
from tests.integration._lock_rows import ROWS
from tests.integration._lock_support import MatrixTestCase, SECRET, link
from tests.integration._twin_support import BASH
from tests.integration.test_session_lookup import NO_MEMORY
from tests.unit.core import _whichteam_cases as cases

import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import agentware_dashboard.httpserver as httpserver
import agentware_dashboard.routes as routes

CHAT = "0a1b2c3d-1111-4222-8333-444455556666"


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
                "\\", "/")], input=json.dumps(
                    {"session_id": CHAT, "source": "startup"}).encode(),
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
        # The limit is for `dashboard`: one that is not refused serves for ever.
        done = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, **inside),
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=600)
        for name, (code, said) in json.loads(done.stdout).items():
            with self.subTest(command=name):
                self.assertEqual(code, 125, said)
                self.assertIn("belongs to another copy of memfor", said)
        self.sees_nothing(done.stdout.decode(), before)


del MatrixTestCase

if __name__ == "__main__":
    unittest.main()
