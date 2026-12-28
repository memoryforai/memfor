"""Two computers and one server: what a person types, and what then stands on both.

Each computer is a home of its own, with git's settings and memfor's. Notes are saved
by the real program (`agentware kb-git commit`), the lines that an answer prints are
typed into a real shell, and which folder is meant decide the settings alone. The
sender runs in a process of its own; the words of `kb-git` begin to use it later.

Hermetic: homes, clones and the server lie in a temporary folder.
"""

from tests._org_writers import HERMETIC_ENV
from tests._paths import REPO_ROOT

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else shutil.which("bash")
AGENTWARE = [sys.executable, os.path.join(SCRIPTS, "agentware")]
#: Send from the folder to which the settings of this home lead.
SEND = """
import sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.core.config as config
import agentware_lib.core.say as say
import agentware_lib.ops.savesend as savesend
import agentware_lib.ops.staging as staging
folder, team, _area = staging._memory_of(config.require_knowledge_dir())
sent = savesend.send(folder, team)
for situation, parts in [*sent.notes, *filter(None, (sent.why, sent.news))]:
    print(say.saved(situation, **parts))
print(sent.state)
"""
LIST = b"".join(b"%d\n" % n for n in range(1, 10))


class Computer:
    """One home. `self.clone` is the folder in which the person works."""

    def __init__(self, test, name, hub):
        self.test, self.name = test, name
        self.home = os.path.join(test.tmp, name)
        os.makedirs(self.home)
        self.clone = os.path.join(self.home, "my notes")
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith(("AGENTWARE_", "GIT_", "XDG_"))}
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

    def typed(self, line):
        """In a terminal, somewhere else than in the memory."""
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

    def sending(self):
        """Save and send in one line: the answer, and the state as its last line."""
        self.agentware("kb-git", "commit", "--tag", "notes")
        return [sys.executable, "-c", SEND, SCRIPTS]

    def save(self):
        said = self.run(*self.sending())
        return said.strip().rpartition("\n")[::2]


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

    def lead(self, computer, team="ops"):
        computer.agentware("config", "--set-org-root", computer.clone)
        computer.agentware("config", "--set-team", team)


class CloneAnewTest(TwoClonesTestCase):
    """Somebody has made the memory anew. ben types the two lines that his answer
    prints, copies his note, and from then on memfor works in the new folder.
    """

    def anew(self, ana):
        ana.git("switch", "-q", "--orphan", "clean")
        ana.git("checkout", "-q", "main", "--", ".")
        ana.git("commit", "-q", "-m", "without the password")
        ana.git("push", "-q", "-f", "origin", "clean:main")

    def follow(self, folder, option, target):
        ana = self.begin(["teams/ops/"] if folder else [""])
        ben = Computer(self, "ben", self.hub)
        old = ben.clone
        ben.agentware("config", option, os.path.join(old, target))
        if option == "--set-org-root":
            ben.agentware("config", "--set-team", "ops")
        self.anew(ana)
        ben.write(folder + "work/p/mine.md", b"mine\n")
        said, state = ben.save()
        self.assertEqual(state, "here", said)
        self.assertIn("no common beginning", said)
        lines = [row.strip() for row in said.split("\n")
                 if " clone -b main " in row or " config --set-" in row]
        self.assertEqual(len(lines), 2, said)
        self.assertIn(" config %s " % option, lines[1])
        for line in lines:
            ben.typed(line)
        ben.clone = old + "-new"
        self.assertEqual(os.path.realpath(ben.memory()),
                         os.path.realpath(os.path.join(ben.clone, folder)).rstrip("/"))
        for name in ("mine.md", "next.md"):
            ben.write(folder + "work/p/" + name, b"mine\n")
            self.assertEqual(ben.save(), ("", "sent"))
            self.assertEqual(self.there(folder + "work/p/" + name), b"mine\n")

    def test_the_settings_name_the_memory_and_a_team(self):
        self.follow("teams/ops/", "--set-org-root", "")

    def test_the_settings_name_a_flat_memory(self):
        self.follow("", "--set-knowledge-dir", "")

    def test_the_settings_name_the_folder_of_a_team(self):
        self.follow("teams/ops/", "--set-knowledge-dir", "teams/ops")


class TwoComputersTest(TwoClonesTestCase):

    def setUp(self):
        super().setUp()
        self.ana = self.begin(self.folders)
        self.ben = Computer(self, "ben", self.hub)
        self.lead(self.ana)
        self.lead(self.ben, "ui")

    def test_all_that_both_write_at_once_stands_on_both(self):
        for day in range(3):
            running = []
            for who, folder in zip((self.ana, self.ben), self.folders):
                who.write(folder + "work/p/%d.md" % day, who.name.encode())
                shared = who.read("teams/ops/work/p/list.md").split(b"\n")
                if who is self.ana:
                    shared[day] += b" ana"
                    who.write("teams/ops/work/p/list.md", b"\n".join(shared))
                running.append((who, subprocess.Popen(
                    who.sending(), cwd=who.clone, env=who.env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)))
            for who, child in running:
                said = child.communicate(timeout=120)[0].decode()
                self.assertEqual(said.strip(), "sent", who.name)
        for who in (self.ana, self.ben):
            self.assertEqual(who.save(), ("", "sent"))
            for folder, name in zip(self.folders, (b"ana", b"ben")):
                for day in range(3):
                    self.assertEqual(who.read(folder + "work/p/%d.md" % day), name)
            self.assertEqual(who.read("teams/ops/work/p/list.md"),
                             LIST.replace(b"1\n2\n3\n", b"1 ana\n2 ana\n3 ana\n"))
        self.assertEqual(self.ana.git("rev-parse", "main^{tree}"),
                         self.ben.git("rev-parse", "main^{tree}"))

    def test_a_note_that_came_is_found_at_once(self):
        self.ana.write("teams/ops/learnings/a.md", (
            "---\nid: learn-kettle\ntitle: The kettle\ncategory: learnings\n"
            "tags: [kettle]\nstatus: active\ncreated: 2026-12-01\n"
            "updated: 2026-12-01\nsummary: how the kettle works\n---\ntext\n").encode())
        self.assertEqual(self.ana.save(), ("", "sent"))
        self.lead(self.ben, "ops")
        self.assertEqual(self.ben.save(), ("", "sent"))
        self.assertIn("learn-kettle", self.ben.agentware("query", "--tag", "kettle"))


class KilledTest(TwoClonesTestCase):

    def test_a_save_that_is_killed_while_the_folder_moves(self):
        """S22: whatever a kill leaves, the next save sends every note, and nobody's
        text is half or old anywhere.
        """
        ana = self.begin(self.folders)
        ben = Computer(self, "ben", self.hub)
        self.lead(ana)
        self.lead(ben, "ui")
        names = ["teams/ui/work/p/%03d.md" % n for n in range(200)]
        for day in range(4):
            for name in names:
                ben.write(name, b"day %d\n" % day * 3000)
            ben.git("pull", "-q", "--no-rebase", "--no-edit")
            self.assertEqual(ben.save(), ("", "sent"))
            mine = "teams/ops/work/p/%d.md" % day
            ana.write(mine, b"mine\n")
            child = subprocess.Popen(ana.sending(), cwd=ana.clone, env=ana.env,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            note = os.path.join(ana.clone, ".git", "memfor", "moving")
            while child.poll() is None and not os.path.exists(note):
                time.sleep(0.001)
            time.sleep(0.02 * day)
            child.kill()
            child.wait()
            ana.write("open.txt", b"open\n")
            self.assertEqual(ana.save(), ("", "sent"))
            self.assertFalse(os.path.exists(note))
            self.assertEqual(self.there(mine), b"mine\n")
            for name in names:
                self.assertEqual(self.there(name), b"day %d\n" % day * 3000)
                self.assertEqual(ana.read(name), self.there(name))
            self.assertEqual(ana.read("open.txt"), b"open\n")
            self.assertEqual(ana.git("status", "--porcelain"), "?? open.txt")


class OddClonesTest(TwoClonesTestCase):
    """The settings of a clone are the person's: the same before and after a save."""

    def works(self, ben):
        """ben saves and sends, the news come, and git's settings stay as they are."""
        self.lead(ben)
        before = ben.git("config", "--list", "--show-origin", "--show-scope")
        self.ana.write("teams/ui/work/p/news.md", b"news\n")
        self.lead(self.ana, "ui")
        self.assertEqual(self.ana.save(), ("", "sent"))
        ben.write("teams/ops/work/p/mine.md", b"mine\n")
        self.assertEqual(ben.save(), ("", "sent"))
        self.assertEqual(self.there("teams/ops/work/p/mine.md"), b"mine\n")
        self.assertEqual(self.there("teams/ui/work/p/list.md"), LIST)
        self.assertEqual(
            ben.git("config", "--list", "--show-origin", "--show-scope"), before)
        self.assertEqual(ben.git("diff", "--name-only", "HEAD"), "")

    def setUp(self):
        super().setUp()
        self.ana = self.begin(self.folders)
        self.ben = Computer(self, "ben", None)

    def test_a_linked_worktree(self):
        first = os.path.join(self.ben.home, "first")
        self.ben.run("git", "clone", "-q", self.hub, first, cwd=self.ben.home)
        self.ben.run("git", "switch", "-q", "-c", "side", cwd=first)
        self.ben.run("git", "worktree", "add", "-q", self.ben.clone, "main", cwd=first)
        self.works(self.ben)
        self.assertEqual(self.ben.read("teams/ui/work/p/news.md"), b"news\n")

    def test_a_shallow_clone(self):
        self.ana.write("teams/ops/work/p/list.md", LIST + b"10\n")
        self.ana.git("commit", "-q", "-a", "-m", "one more")
        self.ana.git("push", "-q")
        self.ben.run("git", "clone", "-q", "--depth", "1", "file://" + (
            "/" if os.name == "nt" else "") + self.hub, self.ben.clone, cwd=self.ben.home)
        self.works(self.ben)
        self.assertEqual(self.ben.read("teams/ui/work/p/news.md"), b"news\n")

    def test_a_clone_with_only_one_team_on_the_disk(self):
        self.ben.run("git", "clone", "-q", self.hub, self.ben.clone, cwd=self.ben.home)
        self.ben.git("sparse-checkout", "init", "--cone")
        self.ben.git("sparse-checkout", "set", "teams/ops")
        self.works(self.ben)
        self.assertIsNone(self.ben.read("teams/ui/work/p/news.md"))


if __name__ == "__main__":
    unittest.main()
