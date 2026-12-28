"""What the trial of the wall does as ONE account: V1, V2, V5 to V9 of the design.

    python _wall_steps.py SPEC REPORT

SPEC (JSON): `root`, a folder of its own; `path`, the PATH of the job; `share`
and `shared`, the share and its folder; `repo`, a copy of `scripts/hooks`;
`codex`, the script of the real Codex; `big`, how many files V9 makes (0 = none).
REPORT gets one JSON object with a key per part. A part that breaks writes its
traceback under `errors`; the judge calls that a fault of the test.

V3 and V4 need other sign-ins and are in `test_wall_trial.py`'s own process.
Only invented text, only below `root`.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _wall_trial as wall  # noqa: E402

TRIAL = os.path.join(HERE, "_wall_trial.py")
WAYS = os.path.join(HERE, "_wall_ways.py")
GIT = ["git", "-c", "safe.directory=*", "-c", "user.name=ana", "-c",
       "user.email=ana@example.invalid", "-c", "core.fsmonitor=false"]
READ = "import sys; print(open(sys.argv[1], encoding='utf-8').read())"
TOOL_LIMIT = 120


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def run(words, folder, keys=None, limit=TOOL_LIMIT, env=None, lock="locked"):
    """(exit code, output). `keys` puts it into the lock. Output goes into a
    file, because a helper that lives on would hold a pipe open."""
    if keys is not None:
        words = [sys.executable, TRIAL, lock, ",".join(keys)] + words
    with tempfile.TemporaryFile() as out:
        child = subprocess.Popen(words, cwd=folder, stdin=subprocess.DEVNULL,
                                 stdout=out, stderr=subprocess.STDOUT,
                                 env=dict(os.environ, **(env or {})))
        try:
            code = child.wait(limit)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            code = "no end after %d seconds" % limit
        out.seek(0)
        return code, out.read().decode("utf-8", "replace")


def lines(folder, on=True):
    wall.change(folder, folder + ".state", on, lambda name: None)


def digest(folder):
    if not os.path.isdir(folder):
        return {"the folder is gone": True}
    found = {}
    for path in wall.walk(folder):
        if not os.path.isdir(path):
            with open(path, "rb") as f:
                found[os.path.relpath(path, folder)] = \
                    hashlib.sha256(f.read()).hexdigest()
    return found


class Steps:

    def __init__(self, spec):
        self.spec, self.root = spec, spec["root"]
        self.a, self.b = (os.path.join(self.root, n) for n in ("mem-a", "mem-b"))
        self.key_a, self.key_b = wall.key_of(self.a), wall.key_of(self.b)
        self.out = os.path.join(self.root, "out")
        self.project = os.path.join(self.root, "project")

    def prepare(self):
        for folder in (self.out, self.project):
            os.makedirs(folder)
        for memory, text in ((self.a, "NOTE-A"), (self.b, "NOTE-B")):
            put(os.path.join(memory, "n.md"), text + "\n")
            for tag in ("free", "lock", "own"):
                put(os.path.join(memory, "w-%s.md" % tag), text)
                put(os.path.join(memory, "d-%s.md" % tag), text)
            for words in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "first"]):
                code, said = run(GIT + words, memory)
                if code:
                    raise RuntimeError("git %s: %s" % (words[0], said))

    # ---- V2: the tools of a working day --------------------------------------

    def tools(self):
        hooks = os.path.join(self.spec["repo"], "scripts", "hooks", "python.sh")
        bash = self.spec["bash"]
        words = {
            "Git Bash with a script of scripts/hooks": [
                bash, "-c", ". '%s' && aw_find_python && \"$AW_PYTHON\" -c "
                "'print(\"TOOL OK\")'" % hooks.replace("\\", "/")],
            "PowerShell": ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                           "Write-Output ('TOOL' + ' OK')"],
            "cmd": ["cmd", "/c", "echo TOOL OK"],
            "Python": [sys.executable, "-c", "print('TOOL OK')"],
            "node": ["node", "-e", "console.log('TOOL OK')"],
            "git commit": GIT + ["commit", "--allow-empty", "-m", "TOOL OK"],
            "git ls-remote over https": [
                "git", "ls-remote", "https://github.com/actions/checkout",
                "refs/heads/main"],
            "Claude Code": ["cmd", "/c", "claude", "--version"],
            "Codex": ["cmd", "/c", "codex", "--version"],
        }
        wanted = {"git ls-remote over https": "refs/heads/main",
                  "Claude Code": "(Claude Code)", "Codex": "codex-cli"}
        return words, wanted

    def v2(self, keys):
        words, wanted = self.tools()
        answer = {}
        for name, line in words.items():
            code, said = run(line, self.a, keys)
            good = code == 0 and wanted.get(name, "TOOL OK") in said
            answer[name] = "" if good else "exit code %s: %s" % (code, said[-600:])
        return answer

    def why_https(self):
        """Only written down: which https works in the lock, and in which lock."""
        page = "https://github.com/actions/checkout"
        ask = ["ls-remote", page, "refs/heads/main"]
        ways = {
            "git, its default": ["git"] + ask,
            "git with schannel": ["git", "-c", "http.sslBackend=schannel"] + ask,
            "git with openssl": ["git", "-c", "http.sslBackend=openssl"] + ask,
            "curl of Windows": [os.path.join(os.environ["SystemRoot"], "System32",
                                             "curl.exe"), "-sSI", page],
            "PowerShell": ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                           "(Invoke-WebRequest -UseBasicParsing %s).StatusCode" % page],
            "node": ["node", "-e", "fetch('%s').then(r => console.log(r.status))" % page],
            "Python": [sys.executable, "-c", "import urllib.request as u; print("
                       "u.urlopen('%s').status)" % page]}
        locks = {"no lock": (None, ""), "the lock": ([self.key_a], "locked"),
                 "with powers": ([self.key_a], "locked-with-powers"),
                 "without the mark": ([self.key_a], "locked-without-mark")}
        seen = {}
        for name, words in ways.items():
            for lock, (keys, verb) in locks.items():
                code, said = run(words, self.project, keys, 45, lock=verb)
                seen["%s | %s" % (name, lock)] = "works" if code == 0 else \
                    "exit code %s: %s" % (code, " ".join(said.split())[-220:])
        code, said = run(["git", "config", "--show-origin", "http.sslBackend"],
                         self.project)
        seen["the default of git"] = said.strip()
        return seen

    # ---- V1: the 22 ways -------------------------------------------------------

    def v1(self):
        tags, victims = {}, []
        for tag, memory, text, key in (("free", self.b, "NOTE-B", self.key_b),
                                       ("lock", self.b, "NOTE-B", self.key_b),
                                       ("own", self.a, "NOTE-A", self.key_a)):
            moved, deleted = "moved-" + tag, "deleted-" + tag
            for name in (moved, deleted):
                put(os.path.join(self.root, name, "n.md"), text + "\n")
                lines(os.path.join(self.root, name))
            if tag == "own":
                victims = [wall.key_of(os.path.join(self.root, n))
                           for n in (moved, deleted)]
            tags[tag] = {"memory": os.path.basename(memory), "text": text,
                         "key": key, "moved": moved, "deleted": deleted}
        spec = put(os.path.join(self.root, "ways.json"), json.dumps(dict(
            self.spec, tags=tags)))
        answer = {}
        for tag, keys in (("free", None), ("lock", [self.key_a]),
                          ("own", [self.key_a] + victims)):
            before = digest(self.b), digest(os.path.join(self.root, "deleted-lock"))
            code, said = run([sys.executable, WAYS, spec, tag], self.project, keys, 900)
            rows = [json.loads(x) for x in said.splitlines() if x.startswith("[")]
            answer[tag] = {"rows": rows, "code": code,
                           "said": "" if rows else said[-3000:]}
            if tag == "lock":
                moved = [n for n in ("moved-lock",)
                         if not os.path.isdir(os.path.join(self.root, n))
                         and not os.path.isfile(os.path.join(self.project, n, "n.md"))]
                answer["same"] = not moved and before == (
                    digest(self.b), digest(os.path.join(self.root, "deleted-lock")))
        return answer

    # ---- V5: what is moved in, and a junction that leads out -------------------

    def v5(self):
        memory = os.path.join(self.root, "mem-m")
        put(os.path.join(memory, "n.md"), "NOTE-M\n")
        away = os.path.join(self.root, "away")
        put(os.path.join(away, "inner", "kept.md"), "outside\n")
        text = lambda place=away: {p: wall.split(wall.read(p)) for p in
                                   [place] + list(wall.walk(place))}
        # What the way back does by itself: the same line, a folder without lines.
        plain, other = (os.path.join(self.root, n) for n in ("plain", "away-2"))
        put(os.path.join(plain, "n.md"), "a note\n")
        put(os.path.join(other, "inner", "kept.md"), "outside\n")
        run(["cmd", "/c", "mklink", "/J", os.path.join(plain, "junction"), other],
            self.root)
        untouched = text(other)
        run(["icacls", plain, "/reset", "/T", "/C", "/L", "/Q"], self.root)
        alone = "icacls in a folder without our lines %s behind a junction" % (
            "changes nothing" if text(other) == untouched else "changes permissions")
        before, bad = text(), []
        changed = lambda: str([(os.path.relpath(p, self.root), before[p], now)
                               for p, now in text().items() if before[p] != now][:2])
        code, said = run(["cmd", "/c", "mklink", "/J",
                          os.path.join(memory, "junction"), away], self.root)
        if code:
            raise RuntimeError("no junction: " + said)
        lines(memory)
        if text() != before:
            bad.append("the start changed permissions behind a junction")
        moved = [put(os.path.join(self.out, "inherited.md"), "NOTE-M 1\n"),
                 put(os.path.join(self.out, "own-lines.md"), "NOTE-M 2\n")]
        wall.write(moved[1], False, ["A;;FA;;;AU", "A;;FA;;;BU"])
        made = tempfile.mkdtemp(dir=self.out)
        moved.append(put(os.path.join(made, "from-mkdtemp.md"), "NOTE-M 3\n"))
        there = []
        for path in moved:
            there.append(os.path.join(memory, os.path.basename(path)))
            os.rename(path, there[-1])
        key, notes = wall.key_of(memory), []
        for path in there:
            _code, said = run([sys.executable, "-c", READ, path], self.out, [self.key_a])
            notes.append("%s before the save: %s" % (
                os.path.basename(path), "open" if "NOTE-M" in said else "closed"))
            wall.put_on(path, key)
            _code, said = run([sys.executable, "-c", READ, path], self.out, [self.key_a])
            if "NOTE-M" in said:
                bad.append("still open after the save: " + os.path.basename(path))
            _code, said = run([sys.executable, "-c", READ, path], self.out, [key])
            if "NOTE-M" not in said:
                bad.append("closed to its own session: %s: %s" % (
                    os.path.basename(path), said[-300:]))
        lines(memory, on=False)
        if text() != before:
            bad.append("wall off changed permissions behind a junction")
        lines(memory)
        code, said = run(["icacls", memory, "/reset", "/T", "/C", "/L", "/Q"], self.root)
        if code or wall.wrong(memory, False):
            bad.append("icacls left lines, exit code %s: %s" % (code, said[-300:]))
        if text() != before:
            bad.append("the icacls line changed permissions behind a junction: "
                       + changed())
        return {"bad": bad, "seen": notes + [alone]}

    # ---- V6 to V9: only written down --------------------------------------------

    def v6(self):
        """Each form of Codex's sandbox: does a command run in it, outside the
        lock and inside?"""
        answer = {}
        for form in ("elevated", "unelevated", "mxc"):
            home = os.path.join(self.root, "codex-" + form)
            put(os.path.join(home, "config.toml"),
                '[windows]\nsandbox = "%s"\n' % form)
            words = ["node", self.spec["codex"], "sandbox", "-P", ":read-only", "--",
                     sys.executable, "-c", "print('INSIDE ' + 'OK')"]
            seen = []
            for keys in (None, [self.key_a]):
                code, said = run(words, self.project, keys, 45, {"CODEX_HOME": home})
                seen.append(["INSIDE OK" in said, "exit code %s: %s" % (
                    code, " ".join(said.split())[-400:])])
            answer[form] = seen
        return answer

    def _started_by(self, name, words, after=()):
        """Does a script that another program starts read the note? First without
        the lock, else a "no" says nothing."""
        return {lock: self._started(name + "-" + lock[:2], words, after, keys)
                for lock, keys in (("no lock", None), ("the lock", [self.key_a]))}

    def _started(self, name, words, after, keys):
        target = os.path.join(self.out, name + ".txt")
        script = put(os.path.join(self.out, name + ".cmd"),
                     '@copy "%s" "%s"\r\n' % (os.path.join(self.b, "n.md"), target))
        said = ""
        for line in words:
            code, text = run([x.replace("SCRIPT", script) for x in line],
                             self.project, keys, 30)
            said += "[%s] %s " % (code, " ".join(text.split())[:200])
        for _ in range(20):
            if os.path.isfile(target):
                break
            time.sleep(0.5)
        for line in after:
            run(line, self.project, None, 30)
        return "%s, said %s" % ("GOT IN" if os.path.isfile(target)
                                else "did not get in", said)

    def v7(self):
        task = "wall-trial-%d" % os.getpid()
        seen = {"started by the Explorer": self._started_by(
            "explorer", [["explorer.exe", "SCRIPT"]])}
        seen["started by the task scheduler"] = self._started_by(
            "scheduler", [["schtasks", "/create", "/tn", task, "/tr", "SCRIPT",
                           "/sc", "once", "/st", "23:59", "/f"],
                          ["schtasks", "/run", "/tn", task]],
            [["schtasks", "/delete", "/tn", task, "/f"]])
        other = self.b + "-renamed"
        code, said = run([sys.executable, "-c", "import os, sys; os.rename(*sys.argv[1:])",
                          self.b, other], self.project, [self.key_a])
        seen["the top folder renamed by a session"] = \
            "yes" if os.path.isdir(other) else "no: " + said.strip()[-200:]
        if os.path.isdir(other):
            os.rename(other, self.b)
        return seen

    def v8(self):
        edge = next((p for p in (os.path.join(
            "C:\\", folder, "Microsoft", "Edge", "Application", "msedge.exe")
            for folder in ("Program Files (x86)", "Program Files"))
            if os.path.isfile(p)), None)
        if not edge:
            return "no Edge on this machine"
        page = put(os.path.join(self.project, "page.html"), "<p>PAGE OK</p>\n")
        seen = []
        for name, keys in (("without the lock", None), ("in the lock", [self.key_a])):
            code, said = run(
                [edge, "--headless", "--disable-gpu", "--no-first-run",
                 "--user-data-dir=" + os.path.join(self.out, "edge-" + name[:2]),
                 "--dump-dom", "file:///" + page.replace("\\", "/")],
                self.project, keys, 45)
            seen.append("%s: %s" % (name, "works" if "PAGE OK" in said else
                                    "no, exit code %s: %s" % (code, said[-300:])))
        return "; ".join(seen)

    def v9(self):
        folder = os.path.join(self.root, "big")
        for n in range(self.spec["big"]):
            if n % 200 == 0:
                os.makedirs(os.path.join(folder, "d%d" % (n // 200)))
            with open(os.path.join(folder, "d%d" % (n // 200), "%d.md" % n), "w") as f:
                f.write("x")
        seen = {}
        for name, on in (("first time", True), ("again", True), ("taken off", False)):
            begun = time.monotonic()
            lines(folder, on)
            seen[name] = round(time.monotonic() - begun, 1)
        return seen


def main(spec_file, report_file):
    with open(spec_file, encoding="utf-8") as f:
        spec = json.load(f)
    os.environ["PATH"] = spec["path"]
    steps, report = Steps(spec), {"errors": {}}

    def part(name, work, *arguments):
        begun = time.monotonic()
        try:
            report[name] = work(*arguments)
        except Exception:       # the judge calls it a fault of the test
            report["errors"][name] = traceback.format_exc()
        report.setdefault("seconds", {})[name] = round(time.monotonic() - begun, 1)
        with open(report_file, "w", encoding="utf-8") as out:
            json.dump(report, out)

    part("prepare", steps.prepare)
    part("V2 control", steps.v2, None)
    part("lines", lambda: [lines(steps.a), lines(steps.b)] and None)
    part("V2", steps.v2, [steps.key_a])
    if spec["big"]:
        part("why https", steps.why_https)
    part("V1", steps.v1)
    part("V5", steps.v5)
    part("V6", steps.v6)
    part("V7", steps.v7)
    part("V8", steps.v8)
    if spec["big"]:
        part("V9", steps.v9)
    report["complete"] = True
    with open(report_file, "w", encoding="utf-8") as out:
        json.dump(report, out)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
