"""Shared set-up of the tests about models in the loop (test_loop_model_*.py)."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests._paths import REPO_ROOT

CLI_PATH = os.path.join(REPO_ROOT, "scripts", "agentware")
LOOP_DIR = os.path.join(REPO_ROOT, "scripts", "loop")


def _find_bash():
    if os.name == "nt":
        git_bash = r"C:\Program Files\Git\bin\bash.exe"
        if os.path.isfile(git_bash):
            return git_bash
    return shutil.which("bash")


BASH = _find_bash()


def _to_bash_path(path):
    return path.replace("\\", "/") if os.name == "nt" else path


def _isolated_env(kdir, cfg_home):
    """Copy os.environ with all AGENTWARE_* leaked settings removed."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTWARE_")}
    env["AGENTWARE_KNOWLEDGE_DIR"] = kdir
    env["AGENTWARE_CONFIG_HOME"] = cfg_home
    return env


class LoopModelCase(unittest.TestCase):
    """A temporary memory, plan and PATH, and a way to run the loop's shell files in them."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aw-model-route-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.kdir = os.path.join(self.tmp, "kb")
        self.cfg_home = os.path.join(self.tmp, "cfg")
        self.docs = os.path.join(self.kdir, "work", "261225-test-feat")
        self.state_dir = os.path.join(self.docs, ".loop")
        self.bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(self.docs)
        os.makedirs(self.cfg_home)
        os.makedirs(self.bin_dir)
        self.plan = os.path.join(self.docs, "plan.md")
        stub = os.path.join(self.bin_dir, "python3")
        with open(stub, "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/usr/bin/env bash\nexec "%s" "$@"\n' % _to_bash_path(sys.executable))
        os.chmod(stub, 0o755)

    def _write_plan(self, body):
        with open(self.plan, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)

    def _write_exe(self, name, body):
        path = os.path.join(self.bin_dir, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/usr/bin/env bash\n" + body)
        os.chmod(path, 0o755)
        return path

    def _run_bash(self, body, extra_env=None, cwd=None, prepend_path=True):
        env = _isolated_env(_to_bash_path(self.kdir), _to_bash_path(self.cfg_home))
        if extra_env:
            env.update(extra_env)
        if prepend_path:
            env["PATH"] = _to_bash_path(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["DOCS_DIR"] = _to_bash_path(self.docs)
        env["STATE_DIR"] = _to_bash_path(self.state_dir)
        env["LOOP_LIB_DIR"] = _to_bash_path(LOOP_DIR)
        env["REPO_ROOT"] = _to_bash_path(REPO_ROOT)
        run_cwd = cwd or REPO_ROOT
        script = "set -e\ncd \"%s\"\n%s" % (_to_bash_path(run_cwd), body)
        proc = subprocess.run(
            [BASH, "-c", script], cwd=run_cwd, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        return proc.returncode, proc.stdout

    def _setup_loop_repo(self, plan_body):
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(repo, "scripts", "hooks"))
        with open(os.path.join(docs := os.path.join(self.kdir, "work", "261225-test-feat"), "plan.md"),
                  "w", encoding="utf-8", newline="\n") as f:
            f.write(plan_body)
        state = os.path.join(docs, ".loop")
        os.makedirs(state, exist_ok=True)
        # Provide jq stub on PATH so preflight passes even without system jq.
        if not os.path.isfile(os.path.join(self.bin_dir, "jq")):
            self._write_exe("jq", "exit 0\n")
        # Delegate scripts/agentware in the temp git repo to the real CLI.
        cli_shim = os.path.join(repo, "scripts", "agentware")
        with open(cli_shim, "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/usr/bin/env bash\nexec python3 "%s" "$@"\n' % _to_bash_path(CLI_PATH))
        os.chmod(cli_shim, 0o755)
        with open(os.path.join(repo, "scripts", "hooks", "codex-stream.py"), "w", encoding="utf-8") as f:
            f.write("import sys; sys.stdout.write(sys.stdin.read())\n")
        with open(os.path.join(repo, "app.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("init\n")
        subprocess.run(["git", "init"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "add", "app.txt"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, stdout=subprocess.PIPE)
        return repo, docs, state
