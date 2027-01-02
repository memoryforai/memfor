"""Computers, a server and a judge for the load programs in this folder.

They are no unit tests: each takes minutes, so they are run by hand before a release,
through `tests/clean.sh`, on macOS or Linux; with `--chats` once more, in chats of memfor.
Notes are written by the real program, one process for each command, and the judge asks git
on the server and nobody else.
"""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

import _load_chats as chats

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
AGENTWARE = [sys.executable, os.path.join(ROOT, "scripts", "agentware")]
#: A command that needs longer hangs. No result hangs on a time that is shorter.
HANGS = 300
IGNORED = (b".index.lock\nindex.json\nFEATURES.md\nMAIN.md.bak\n.cache/\nlogs/\n.loop/\n"
           b"learnings/index.md\n")
BY_HAND = "by hand: "
#: The program has done nothing: what it was told to write is nowhere.
REFUSED = 125


def git(folder, *words, ok=True):
    done = subprocess.run(["git", "-c", "core.quotePath=false", *words], cwd=folder,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    if ok and done.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(words), done.stderr.decode()[-400:]))
    return done.stdout


def pushed(clone):
    """Typed once -> False if somebody was faster."""
    return not subprocess.run(["git", "push", "-q", "-u", "origin", "HEAD:main"], cwd=clone,
                              stdin=subprocess.DEVNULL, stderr=subprocess.PIPE).returncode


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text)


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


class Server:
    """A bare repository, and the memory that somebody has put there."""

    def __init__(self, folder, name, teams):
        self.path = os.path.join(folder, name + ".git")
        self.name, self.folder = name, folder
        git(folder, "init", "-q", "--bare", "-b", "main", self.path)
        first = self.clone("begin")
        for team in teams:
            at = os.path.join(first, "teams", team)
            put(os.path.join(at, ".team-id"), b"id-%s-%s\n" % (name.encode(), team.encode()))
            put(os.path.join(at, "MAIN.md"), b"x\n")
            put(os.path.join(at, ".initialized"), b"x\n")
            put(os.path.join(at, ".gitignore"), IGNORED)
        put(os.path.join(first, "teams", "registry.json"), json.dumps({
            "version": 1, "members": [{"user": "ana", "team": t} for t in teams], "teams": [
                {"name": t, "path": "teams/" + t, "created": "2026-01-01"} for t in teams]},
            indent=2).encode() + b"\n")
        self.by_hand(first, "the memory")

    def clone(self, computer):
        """This repository on one more computer -> its folder."""
        at = os.path.join(self.folder, computer, self.name)
        os.makedirs(os.path.dirname(at), exist_ok=True)
        git(self.folder, "clone", "-q", self.path, at)
        return at

    def by_hand(self, clone, message):
        """What a person types. Somebody faster is waited for, as he would do it."""
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", BY_HAND + message)
        for _ in range(200):
            if pushed(clone):
                return
            git(clone, "pull", "-q", "--no-rebase", "--no-edit")
        raise RuntimeError("nobody can push by hand here")

    def files(self):
        """{path: its text} of what the server has now."""
        names = git(self.path, "ls-tree", "-r", "-z", "--name-only", "main").split(b"\0")
        return {n.decode(): git(self.path, "cat-file", "blob", b"main:" + n) for n in names if n}

    def mixed(self):
        """Commits of memfor that hold files of more than one team, merges left out."""
        out = git(self.path, "log", "--no-merges", "--invert-grep", "--grep=^" + BY_HAND,
                  "--name-only", "--format=%x01%H", "main")
        bad = []
        for part in out.decode().split("\x01")[1:]:
            commit, *names = [x for x in part.split("\n") if x]
            teams = {n.split("/")[1] for n in names if n.startswith("teams/") and n.count("/") > 1}
            if len(teams) > 1:
                bad.append(commit)
        return bad


def environment(home, clone="", team=""):
    """What a command inherits on this computer. No clone: the settings decide. With
    `--chats` it is a command of the chat of this team."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("AGENTWARE_", "MEMFOR_", "GIT_", "XDG_", "CLAUDE", "CODEX"))}
    os.makedirs(home, exist_ok=True)
    if not os.path.exists(os.path.join(home, ".gitconfig")):
        put(os.path.join(home, ".gitconfig"),
            b"[user]\n\tname = ana\n\temail = ana@example.invalid\n")
    env.update(HOME=home, AGENTWARE_USER_HANDLE="ana", PYTHONDONTWRITEBYTECODE="1")
    if clone:
        env.update(chats.opened(env, clone, team) if chats.wanted() else
                   {"AGENTWARE_ORG_ROOT": clone, "AGENTWARE_TEAM": team})
    return env


def start(env, *words):
    """One command, in a process group of its own."""
    return subprocess.Popen([*AGENTWARE, *words], env=env, cwd=env["HOME"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=True)


def answer(child):
    """-> (exit code, all that is said). A command that hangs is a fault."""
    try:
        out, err = child.communicate(timeout=HANGS)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        out, err = child.communicate()
        return "hangs", (out + err).decode("utf-8", "replace")
    return child.returncode, (out + err).decode("utf-8", "replace")


def learn(env, mark, team_id):
    """Write the note `mark`, which was meant for the team with this id."""
    return start(env, "learn", "--topic", mark, "--summary", mark, "--tags", mark, "--force",
                 "--content", "meant for %s %s" % (team_id, mark))


def gits_left(folder, seconds=60):
    """The gits that still run in `folder` after so many seconds. One whose save was
    killed may go on to its end; one that never ends holds up every later save."""
    end = time.monotonic() + seconds
    while True:
        rows = subprocess.run(["ps", "-Ao", "pid=,args="], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, check=True).stdout.splitlines()
        left = [os.fsdecode(r) for r in rows if os.fsencode(folder) in r
                and re.match(rb"\s*\d+ (\S*/)?git ", r)]
        if not left or time.monotonic() > end:
            return left
        time.sleep(0.2)


def last_saves(places):
    """Everybody saves and sends once more, twice round, so that the last one's news
    arrive too -> what is wrong. `places`: [environment with a clone and a team]."""
    said = []
    for _ in range(2):
        said = []
        for env in places:
            for words in (("kb-git", "commit", "--tag", "last"), ("kb-git", "push")):
                code, text = answer(start(env, *words))
                if code != 0 or "not sent" in text.lower():
                    said.append("the last save: %s %s" % (code, text.strip()[-300:]))
    return said


class Watch:
    """The time that each command took."""

    def __init__(self):
        self.seconds = []

    def line(self):
        t = sorted(self.seconds)
        return "waited %.1f s in the middle, %.1f s at most" % (t[len(t) // 2], t[-1])


def main(program, name):
    """Run it in a folder of its own. The last line is the result, and so is the code."""
    if not os.environ.get("AGENTWARE_TESTS_CLEAN"):
        print("%s: start it with tests/clean.sh" % name)
        return 2
    if "--chats" in sys.argv:
        sys.argv.remove("--chats")
        os.environ[chats.SWITCH], name = "1", name + ", in chats"
    folder = os.path.realpath(tempfile.mkdtemp(prefix="load-"))
    begun = time.time()
    faults, facts = program(folder)
    for fault in faults[:20]:
        print("FAULT " + re.sub(r"\s+", " ", str(fault))[:600])
    print("%s: %s | %s | %d faults, %d s" % (
        name, "FAILED" if faults else "OK", facts, len(faults), time.time() - begun))
    return 1 if faults else 0
