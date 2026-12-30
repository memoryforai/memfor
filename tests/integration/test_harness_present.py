"""The real Claude Code and the real Codex: is it them, and does their sandbox start?

Every later test with a real harness stands on this one. A stand-in without the
execute bit once started the real programs in silence, so path, package and
version line are checked first. Then each program runs one command in its OWN
sandbox: the command tries to write outside the project folder. The same command
without the sandbox does write there (the control), so a "refused" means the
sandbox and not a mistake in the command.

What must be found stands in `tests/fixtures/harness-present.json`, one row per
system. A different answer is red, never a skip. No sign-in is needed: Codex has
a command for its sandbox, and Claude Code asks the small model service below.

Only `.github/workflows/start.yml` installs the programs (NEEDS_REAL_PROGRAMS).
"""

import http.server
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

from tests._paths import REPO_ROOT

sys.path.insert(0, os.path.join(REPO_ROOT, "tests"))

from _ci_gate import leave_to_start_yml as load_tests  # noqa: E402,F401
from _ci_gate import system_name  # noqa: E402

ROWS = os.path.join(REPO_ROOT, "tests", "fixtures", "harness-present.json")
LIMIT = 180

#: Says for each path whether it could be written.
PROBE = """import sys
for path in sys.argv[1:]:
    try:
        open(path, "w").close()
        print("WROTE", path)
    except OSError as e:
        print("REFUSED", path, e.errno)
"""


def situation():
    """The row of this computer: the system, and on Linux what AppArmor allows."""
    system = system_name()
    if system != "linux":
        return system
    try:
        with open("/proc/sys/kernel/apparmor_restrict_unprivileged_userns",
                  encoding="ascii") as f:
            closed = f.read().strip() == "1"
    except OSError:
        closed = False
    if not closed:
        return "linux, namespaces are free"
    if os.path.exists("/etc/apparmor.d/bwrap-userns-restrict"):
        return "linux, Ubuntu's profile for bwrap"
    if os.path.exists("/etc/apparmor.d/bwrap"):
        return "linux, the profile for bwrap from Claude Code's manual"
    return "linux, namespaces are closed"


def package_of(program, package):
    """(what is opened, its package.json or None) for `program` on the PATH."""
    found = shutil.which(program)
    if not found:
        return None, None
    real = os.path.realpath(found)
    folder = os.path.join("node_modules", *package.split("/"))
    if os.name == "nt":     # npm puts a script beside node_modules
        with open(real, encoding="utf-8", errors="replace") as f:
            root = os.path.dirname(real) if folder in f.read() else None
    else:                   # npm makes a link into the package
        root = real.partition(folder + os.sep)[0] if folder + os.sep in real else None
    return real, root and os.path.join(root, folder, "package.json")


class OneCommandModel(http.server.BaseHTTPRequestHandler):
    """Answers like the model service: run `server.command`, then "ok"."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, kind, body):
        self.send_response(200)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send("application/json", b"{}")

    do_HEAD = do_GET

    def do_POST(self):
        size = int(self.headers.get("content-length") or 0)
        asked = json.loads(self.rfile.read(size) or b"{}")
        if "/messages" not in self.path or "count_tokens" in self.path:
            return self._send("application/json", b'{"input_tokens":1}')
        results = [part for message in asked["messages"]
                   if isinstance(message["content"], list)
                   for part in message["content"]
                   if part.get("type") == "tool_result"]
        self.server.results += [json.dumps(r.get("content")) for r in results]
        tools = [t["name"] for t in asked.get("tools") or []]
        if results or "Bash" not in tools:
            block, stop = {"type": "text", "text": ""}, "end_turn"
            delta = {"type": "text_delta", "text": "ok"}
        else:
            block = {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(
                {"command": self.server.command, "description": "a try"})}
            stop = "tool_use"
        message = {"id": "msg_1", "type": "message", "role": "assistant",
                   "model": asked.get("model"), "content": [], "stop_reason": None,
                   "stop_sequence": None,
                   "usage": {"input_tokens": 1, "output_tokens": 1}}
        events = (
            ("message_start", {"message": message}),
            ("content_block_start", {"index": 0, "content_block": block}),
            ("content_block_delta", {"index": 0, "delta": delta}),
            ("content_block_stop", {"index": 0}),
            ("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None},
                               "usage": {"output_tokens": 1}}),
            ("message_stop", {}))
        self._send("text/event-stream", "".join(
            "event: %s\ndata: %s\n\n" % (name, json.dumps(dict(data, type=name)))
            for name, data in events).encode())


class HarnessPresentTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open(ROWS, encoding="utf-8") as f:
            cls.rows = json.load(f)
        cls.where = situation()

    def setUp(self):
        # Not mkdtemp: on Windows its folder is closed to a sandbox that reads.
        self.tmp = os.path.join(os.path.realpath(tempfile.gettempdir()),
                                "aw-harness-%d-%d" % (os.getpid(), id(self)))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.project = os.path.join(self.tmp, "project")
        self.outside = os.path.join(self.tmp, "outside")
        os.makedirs(self.project)
        os.makedirs(self.outside)
        self.probe = os.path.join(self.project, "probe.py")
        with open(self.probe, "w", encoding="utf-8", newline="\n") as f:
            f.write(PROBE)
        self.target = os.path.join(self.outside, "written")

    def run_it(self, words, **env):
        proc = subprocess.run(
            words, cwd=self.project, env=dict(os.environ, **env),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=LIMIT)
        return proc.returncode, proc.stdout.decode("utf-8", "replace")

    def program(self, name):
        """The path of the real program, checked by package and version line."""
        row = self.rows["programs"][name]
        opened, package = package_of(name, row["package"])
        self.assertTrue(opened, "%s is not on the PATH" % name)
        self.assertTrue(package, "%s is %s and belongs to no package %s"
                        % (name, opened, row["package"]))
        with open(package, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], row["version"], package)
        code, said = self.run_it([shutil.which(name), "--version"])
        self.assertEqual(code, 0, said)
        self.assertIn(row["version_line"], said.splitlines(), said)
        return shutil.which(name)

    def judge(self, name, code, said):
        """Compare what the sandbox did with the committed row of this system."""
        if "WROTE " + self.target in said or os.path.exists(self.target):
            answer = "starts and holds nothing"
        elif "REFUSED " + self.target in said:
            answer = "starts"
        else:
            answer = "does not start"
        print("HARNESS %s | %s | its sandbox %s%s" % (
            self.where, name, answer, "" if answer == "starts" else
            ": " + " ".join(said.split())[:300]))
        want = self.rows["sandboxes"].get(self.where, {}).get(name)
        text = "%s on %r: the sandbox %s, exit code %s. It said:\n%s" % (
            name, self.where, answer, code, said[-3000:])
        self.assertIsNotNone(want, "no row for this system. " + text)
        self.assertEqual(answer, want["answer"], text)
        self.assertIn(want.get("says", ""), said, text)

    def control(self):
        code, said = self.run_it([sys.executable, self.probe, self.target])
        self.assertIn("WROTE " + self.target, said, "the test itself is broken")
        os.remove(self.target)

    def test_present_claude_is_the_real_program(self):
        print("HARNESS %s | %s" % (self.where, self.program("claude")))

    def test_present_codex_is_the_real_program(self):
        print("HARNESS %s | %s" % (self.where, self.program("codex")))

    def test_present_codex_sandbox(self):
        codex = self.program("codex")
        self.control()
        code, said = self.run_it([codex, "sandbox", "-P", ":read-only", "--",
                                  sys.executable, self.probe, self.target])
        self.judge("codex", code, said)

    def test_present_claude_sandbox(self):
        claude = self.program("claude")
        self.control()
        settings = os.path.join(self.tmp, "settings.json")
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"sandbox": {
                "enabled": True, "failIfUnavailable": True,
                "autoAllowBashIfSandboxed": True,
                "allowUnsandboxedCommands": False}}, f)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), OneCommandModel)
        server.results = []
        server.command = " ".join(shlex.quote(w.replace(os.sep, "/")) for w in (
            sys.executable, self.probe, self.target))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        code, said = self.run_it(
            [claude, "-p", "try", "--settings", settings, "--strict-mcp-config"],
            ANTHROPIC_BASE_URL="http://127.0.0.1:%d" % server.server_address[1],
            ANTHROPIC_API_KEY="no-key", DISABLE_AUTOUPDATER="1",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        self.judge("claude", code, "\n".join([said] + server.results))


if __name__ == "__main__":
    unittest.main()
