"""Two computers and one server, for the tests that type memfor's own commands.

Each computer is a home of its own, with git's settings and memfor's. Which folder is
meant decide the settings alone, and the server is a bare repository.

Hermetic: homes, clones and the server lie in a temporary folder.
"""

from tests._org_writers import HERMETIC_ENV
from tests._paths import REPO_ROOT

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from agentware_lib.core.gitio import git_bash  # noqa: E402
from agentware_lib.core.personterminal import CHAT_MARKS  # noqa: E402

try:
    import pty
except ImportError:  # Windows has none
    pty = None

BASH = git_bash() if os.name == "nt" else shutil.which("bash")
AGENTWARE = [sys.executable, os.path.join(SCRIPTS, "agentware")]
MEMFOR = [sys.executable, os.path.join(SCRIPTS, "memfor")]
#: For a system without `pty`: the same program, and it takes this for a terminal.
A_PERSON = """
import sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.core.personterminal as personterminal
personterminal.is_person_terminal = lambda: True
import agentware_lib.cli as cli
sys.exit(cli.main(sys.argv[2:]))
"""
RUN_FILE = r"^teams/ops/fleet/ana\.[0-9]{6}-[0-9a-f]{12}\.jsonl$"
LIST = b"".join(b"%d\n" % n for n in range(1, 10))


class Computer:
    """One home. `self.clone` is the folder in which the person works."""

    def __init__(self, test, name, hub):
        self.test, self.name = test, name
        self.home = os.path.join(test.tmp, name)
        os.makedirs(self.home)
        self.clone = os.path.join(self.home, "my notes")
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("AGENTWARE_", "GIT_", "XDG_"))
               and k not in CHAT_MARKS}
        self.env = dict(env, **HERMETIC_ENV)
        self.env.update(HOME=self.home, USERPROFILE=self.home, GIT_EDITOR="true",
                        GIT_TERMINAL_PROMPT="0")
        with open(os.path.join(self.home, ".gitconfig"), "w", encoding="utf-8") as f:
            f.write("[user]\n\tname = %s\n\temail = %s@example.invalid\n"
                    "[core]\n\tautocrlf = false\n" % (name, name))
        if hub:
            self.run("git", "clone", "-q", hub, self.clone, cwd=self.home)

    def run(self, *command, ok=True, cwd=None):
        done = subprocess.run(command, cwd=cwd or self.clone, env=self.env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=120)
        said = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        if ok:
            self.test.assertEqual(done.returncode, 0, said)
        return said

    def git(self, *words):
        return self.run("git", *words).strip()

    def typed(self, line, powershell=False):
        """In a terminal, somewhere else than in the memory."""
        if powershell and os.name == "nt":
            return self.run("powershell", "-NoProfile", "-Command",
                            line + "; exit $LASTEXITCODE", cwd=self.home)
        return self.run(BASH, "-c", line, cwd=self.home)

    # --- memfor
    def agentware(self, *words):
        return self.run(*AGENTWARE, *words)

    def memory(self):
        """The folder to which memfor's settings lead."""
        return self.agentware("config", "--knowledge-dir-only").strip()

    def write(self, name, text, folder=None):
        path = os.path.join(folder or self.clone, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text)

    def read(self, name):
        path = os.path.join(self.clone, *name.split("/"))
        if not os.path.exists(path):
            return None
        with open(path, "rb") as f:
            return f.read()

    def command(self, *words, program=AGENTWARE, **env):
        """The program itself -> (exit code, its answer, what it says to the person)."""
        done = subprocess.run([*program, *words], cwd=self.clone,
                              env=dict(self.env, **env), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return (done.returncode, *(
            text.decode("utf-8", "replace").replace("\r\n", "\n")
            for text in (done.stdout, done.stderr)))

    def in_a_terminal(self, *words, answer=b"", **env):
        """The program in a real terminal -> (exit code, all that stands there)."""
        ours, its = pty.openpty()
        child = subprocess.Popen([*AGENTWARE, *words], cwd=self.clone, stdin=its,
                                 stdout=its, stderr=its, env=dict(self.env, **env),
                                 start_new_session=True)
        os.close(its)
        os.write(ours, answer)
        said = b""
        while True:
            try:
                part = os.read(ours, 4096)
            except OSError:  # Linux: the last one who held the other end has gone
                break
            if not part:
                break
            said += part
        os.close(ours)
        return child.wait(120), said.decode("utf-8", "replace").replace("\r\n", "\n")

    def person(self, *words):
        """A person types this word of memfor -> (exit code, all that is said)."""
        if pty:
            return self.in_a_terminal(*words)
        code, out, err = self.command(
            *words, program=[sys.executable, "-c", A_PERSON, SCRIPTS])
        return code, out + err

    def learn(self, topic, text="text", **env):
        """-> (exit code, what is said to the person); the note is TEAM/learnings."""
        code, _out, err = self.command(
            "learn", "--topic", topic, "--summary", "about " + topic, "--tags", topic,
            "--content", text, **env)
        return code, err

    def save(self):
        """Commit and send all that is open -> what the person reads, both answers."""
        self.agentware("kb-git", "commit", "--tag", "notes")
        code, out, err = self.command("kb-git", "push")
        self.test.assertEqual(code, 0, out + err)
        return err.strip(), out.strip().replace("kb-git push: ", "")


class TwoClonesTestCase(unittest.TestCase):

    #: The memory: in each folder of a team, or at the top of a flat one.
    folders = ("teams/ops/", "teams/ui/")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-two-", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.hub = os.path.join(self.tmp, "hub.git").replace(os.sep, "/")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.hub], check=True)

    def begin(self, folders):
        """ana has made the memory and sent it."""
        ana = Computer(self, "ana", self.hub)
        for folder in folders:
            if folder:
                ana.write(folder + ".team-id", b"id-%s\n" % folder.split("/")[1].encode())
            ana.write(folder + "MAIN.md", b"x\n")
            ana.write(folder + ".initialized", b"x\n")
            ana.write(folder + "work/p/list.md", LIST)
            ana.write(folder + ".gitignore", b".index.lock\nindex.json\nFEATURES.md\n"
                      b"MAIN.md.bak\n.cache/\nlogs/\n.loop/\nlearnings/index.md\n")
        ana.git("switch", "-q", "-C", "main")
        ana.git("add", "-A")
        ana.git("commit", "-q", "-m", "the memory")
        ana.git("push", "-q", "-u", "origin", "main")
        return ana

    def there(self, name):
        done = subprocess.run(["git", "cat-file", "blob", "main:" + name], cwd=self.hub,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return None if done.returncode else done.stdout

    def runs(self, computer=None):
        """The files of ana's runs that are in git on the server, or at this computer
        -> {path: its lines}. Each run has a file of its own.
        """
        def git(*words):
            return subprocess.run(["git", *words], cwd=computer.clone if computer else
                                  self.hub, stdout=subprocess.PIPE, check=True).stdout

        names = git("ls-tree", "-r", "--name-only", "main", "teams/ops/fleet").split()
        for name in names:
            self.assertRegex(name.decode(), RUN_FILE)
        return {name.decode(): [json.loads(row) for row in git(
            "cat-file", "blob", b"main:" + name).splitlines()] for name in names}

    def lead(self, computer, team="ops"):
        computer.agentware("config", "--set-org-root", computer.clone)
        computer.agentware("config", "--set-team", team)


def writable(remove, path, _exc):
    """git makes its objects read-only, and Windows then refuses to delete them."""
    os.chmod(path, 0o700)
    remove(path)


class LedTestCase(TwoClonesTestCase):
    """ana and ben work in team ops, and memfor's settings of both name the memory.

    A program that starts costs time, on Windows most of all. So the two computers are
    made once for a class, and each test finds them as they were, at the same place.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory(prefix="aw-led-", ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.room = os.path.join(os.path.realpath(tmp.name), "now")
        cls.kept = os.path.join(os.path.realpath(tmp.name), "kept")
        os.mkdir(cls.room)
        made = cls("place")
        made.place()
        made.ana = made.begin(cls.folders)
        made.ben = Computer(made, "ben", made.hub)
        made.lead(made.ana)
        made.lead(made.ben)
        # The first command here writes the lists that a memory keeps for itself.
        made.assertEqual(made.ana.learn("first")[0], 0)
        made.further()
        cls.people = made.ana, made.ben
        shutil.copytree(cls.room, cls.kept)

    def further(self):
        """What all tests of a class begin with, besides."""

    def place(self):
        self.tmp = self.room
        self.hub = os.path.join(self.tmp, "hub.git").replace(os.sep, "/")
        if not os.path.exists(self.hub):
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.hub],
                           check=True)

    def setUp(self):
        shutil.rmtree(self.room, onerror=writable)
        shutil.copytree(self.kept, self.room)
        self.place()
        self.ana, self.ben = self.people
        self.ana.test = self.ben.test = self
