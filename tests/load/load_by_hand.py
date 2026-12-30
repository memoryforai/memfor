"""Git by hand beside memfor.   tests/clean.sh python3 tests/load/load_by_hand.py [series] [rounds] [first seed]

Two ordinary processes in one folder, and nothing is arranged: one writes note after note
with `learn`, the other one is a person who types git. In each of the 4 x 50 rounds he
pulls while a colleague has changed the same line, takes a file out with `git rm --cached`
and puts work aside with `git stash`. What git refuses because memfor holds its lock he
types once more. After a merge that has failed he sometimes types the commit at once, as
git tells him to.

The minimum: every note is on the server, no line of the colleague is lost, no text of the
person either, what he took out stays out and lies here, nobody sees the marks of a
conflict, and his commands have met memfor's lock at least 50 times.
"""

import os
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from _load_support import (  # noqa: E402
    Server, answer, environment, git, last_saves, learn, main, put, read)

TEAMS = ("ops", "ui")
LEAST_MET = 50
#: What git says when somebody else holds the lock of the index.
LOCKED = re.compile(rb"index\.lock|(?i:unable to write (new )?index)|could not write index"
                    rb"|^fatal: stash failed", re.M)
KINDS = ("clash", "out", "aside")


def name(kind, i):
    return "teams/%s/work/%s-%03d.md" % (TEAMS[i % 2], kind, i)


class Series:

    def __init__(self, folder, seed, rounds):
        self.rnd, self.rounds = random.Random(seed), rounds
        self.server = Server(folder, "one", TEAMS)
        self.ben = self.server.clone("pc2")
        for i in range(rounds):
            for kind in KINDS:
                put(os.path.join(self.ben, name(kind, i)), b"first\nold\nlast\n")
        self.server.by_hand(self.ben, "the notes")
        self.ana = self.server.clone("pc1")
        self.home = os.path.join(folder, "pc1", "home")
        self.places = [environment(self.home, self.ana, t) for t in TEAMS]
        self.faults, self.notes = [], {}
        self.met = self.clashes = self.early = 0
        self.over = threading.Event()

    # --- the one process: memfor --------------------------------------------
    def writes(self):
        while not self.over.is_set():
            mark = "note-%04d" % len(self.notes)
            self.notes[mark] = answer(learn(self.places[0], mark, "id-one-ops"))

    # --- the other one: a person --------------------------------------------
    def types(self, *words):
        """One command, typed again while git finds the lock -> (exit code, its words)."""
        for _ in range(400):
            done = subprocess.run(["git", *words], cwd=self.ana, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if not done.returncode or not LOCKED.search(done.stdout):
                return done.returncode, done.stdout
            self.met += 1
            if words[0] == "pull" and self.rnd.random() < 0.5:
                self.early += 1
                self.types("commit", "--no-edit")  # "fix conflicts and then commit"
            time.sleep(self.rnd.uniform(0, 0.15))
        self.faults.append("git %s never gets the lock: %s" % (words, done.stdout[-200:]))
        return done.returncode, done.stdout

    def pulls(self, i):
        """The colleague has another line there, and a new file in the same push."""
        path = name("clash", i)
        put(os.path.join(self.ben, path), b"first\nben %03d\nlast\n" % i)
        put(os.path.join(self.ben, name("ben", i)), b"only from ben %03d\n" % i)
        put(os.path.join(self.ana, path), b"first\nana %03d\nlast\n" % i)
        self.types("commit", "-qm", "by hand: ana's line", "--", path)
        self.server.by_hand(self.ben, "ben's line")
        self.types("pull", "-q", "--no-rebase", "--no-edit")
        open_now = git(self.ana, "diff", "--name-only", "--diff-filter=U").split()
        if open_now:
            self.clashes += 1
            for file in open_now:  # one of an earlier round too, if that pull has failed
                n = int(file[-6:-3])
                put(os.path.join(self.ana, os.fsdecode(file)),
                    b"first\nben %03d\nana %03d\nlast\n" % (n, n))
                self.types("add", "--", os.fsdecode(file))
            self.types("commit", "-q", "--no-edit")

    def takes_out(self, i):
        self.types("rm", "-q", "--cached", "--", name("out", i))
        self.types("commit", "-qm", "by hand: this one stays with me")

    def stashes(self, i):
        put(os.path.join(self.ana, name("aside", i)), b"first\nedit %03d\nlast\n" % i)
        before = len(git(self.ana, "stash", "list").splitlines())
        self.types("stash", "push")
        time.sleep(self.rnd.uniform(0, 0.3))
        if len(git(self.ana, "stash", "list").splitlines()) > before:
            self.types("stash", "pop")

    def go(self):
        writer = threading.Thread(target=self.writes)
        writer.start()
        try:
            for i in range(self.rounds):
                acts = [self.pulls, self.takes_out, self.stashes]
                self.rnd.shuffle(acts)
                for act in acts:
                    act(i)
                    time.sleep(self.rnd.uniform(0, 1.2))  # he thinks, and memfor goes on
        finally:
            self.over.set()
            writer.join()
        self.faults += last_saves(self.places)
        self.judge()

    # --- the judge ----------------------------------------------------------
    def shelf(self):
        out = b""
        for folder, _, files in os.walk(os.path.join(self.home, ".memfor", "private")):
            for file in files:
                out += read(os.path.join(folder, file)) or b""
        return out

    def judge(self):
        there = self.server.files()
        sent = git(self.server.path, "log", "-p", "-m", "--format=", "main")
        mine = sent + self.shelf() + git(
            self.ana, "log", "-p", "-m", "--format=", "--all",
            *git(self.ana, "stash", "list", "--format=%H").decode().split())
        for mark, (code, said) in self.notes.items():
            # 1: the note is sent, and a text lies aside.
            if code not in (0, 1) or "teams/ops/learnings/%s.md" % mark not in there:
                self.faults.append("note %s, code %s: %s" % (mark, code, said[-300:]))
        for i in range(self.rounds):
            here = {k: read(os.path.join(self.ana, name(k, i))) or b"" for k in KINDS}
            wrong = {
                "a line of the colleague is lost":
                    b"ben %03d" % i not in there.get(name("clash", i), b""),
                "a file of the colleague is lost":
                    there.get(name("ben", i)) != b"only from ben %03d\n" % i,
                "ana's line is lost": b"ana %03d" % i not in mine,
                "taken out, and it came back": name("out", i) in there,
                "taken out, and it is gone here": here["out"] != b"first\nold\nlast\n",
                "what was stashed is lost":
                    b"edit %03d" % i not in mine + here["aside"]}
            self.faults += ["round %d: %s" % (i, what) for what, true in wrong.items() if true]
        if re.search(rb"^\+(<<<<<<<|>>>>>>>) ", sent, re.M):
            self.faults.append("the marks of a conflict are on the server")
        if os.path.exists(os.path.join(self.ana, ".git", "MERGE_HEAD")):
            self.faults.append("a merge is open in the end")


def one(folder, seed, rounds):
    os.makedirs(folder)
    series = Series(folder, seed, rounds)
    try:
        series.go()
    except Exception as exc:  # a fault of one series does not hide the others
        series.faults.append("%s: %s" % (type(exc).__name__, exc))
    print("series %d: %d notes, %d clashes, the lock met %d times, %d early commits, "
          "%d faults" % (seed, len(series.notes), series.clashes, series.met, series.early,
                         len(series.faults)), flush=True)
    return (len(series.notes), series.clashes, series.met, series.early,
            ["series %d: %s" % (seed, x) for x in series.faults])


def program(folder):
    many, rounds, first = [int(x) for x in sys.argv[1:4]] + [4, 50, 1][len(sys.argv) - 1:]
    with ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 3))) as pool:
        rows = [f.result() for f in [
            pool.submit(one, os.path.join(folder, "series%d" % s), s, rounds)
            for s in range(first, first + many)]]
    notes, clashes, met, early = (sum(r[i] for r in rows) for i in range(4))
    faults = [x for r in rows for x in r[4]]
    if many * rounds < 200:
        faults.append("below the minimum of 200 rounds")
    if met < LEAST_MET:
        faults.append("the lock was met only %d times, the minimum is %d" % (met, LEAST_MET))
    return faults, ("%d notes beside %d pulls, %d rm --cached and %d stashes, %d of the pulls "
                    "clashed, git met the lock %d times, %d commits typed after a merge that "
                    "had failed" % (notes, *[many * rounds] * 3, clashes, met, early))


if __name__ == "__main__":
    sys.exit(main(program, "load_by_hand"))
