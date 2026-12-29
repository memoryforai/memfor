"""Two computers and one server: what a person types, and what then stands on both.

Notes are saved and sent by the real program, the lines that an answer prints are
typed into a real shell, and which folder is meant decide the settings alone. The
computers are in `tests/integration/_two_clones_support.py`; the commands that write
notes have `tests/integration/test_writers_save.py`.
"""

import os
import subprocess
import time
import unittest

from tests.integration._two_clones_support import (
    AGENTWARE, Computer, LIST, TwoClonesTestCase)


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
        self.assertIn("not sent", state, said)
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
            self.assertEqual(ben.save(), ("", "pushed"))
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
                who.agentware("kb-git", "commit", "--tag", "notes")
                running.append((who, subprocess.Popen(
                    [*AGENTWARE, "kb-git", "push"], cwd=who.clone, env=who.env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)))
            for who, child in running:
                said = child.communicate(timeout=120)[0].decode()
                self.assertEqual(said.strip(), "kb-git push: pushed", who.name)
        for who in (self.ana, self.ben):
            self.assertEqual(who.save(), ("", "up to date, the server has all of it"))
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
        self.assertEqual(self.ana.save(), ("", "pushed"))
        self.lead(self.ben, "ops")
        self.assertEqual(self.ben.agentware("kb-git", "pull"), "kb-git pull: 1 file came "
                         "(index rebuilt from pulled frontmatter)\n")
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
            self.assertEqual(ben.save(), ("", "pushed"))
            mine = "teams/ops/work/p/%d.md" % day
            ana.write(mine, b"mine\n")
            ana.agentware("kb-git", "commit", "--tag", "notes")
            child = subprocess.Popen([*AGENTWARE, "kb-git", "push"], cwd=ana.clone, env=ana.env,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            note = os.path.join(ana.clone, ".git", "memfor", "moving")
            while child.poll() is None and not os.path.exists(note):
                time.sleep(0.001)
            time.sleep(0.02 * day)
            child.kill()
            child.wait()
            ana.write("open.txt", b"open\n")
            said, state = ana.save()
            self.assertEqual(said, "")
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
        self.assertEqual(self.ana.save(), ("", "pushed"))
        ben.write("teams/ops/work/p/mine.md", b"mine\n")
        self.assertEqual(ben.save(), ("", "pushed"))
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
