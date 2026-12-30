"""Real kills.   tests/clean.sh python3 tests/load/load_kill.py [series] [rounds] [first seed]

12 series. In each round a colleague has changed 200 files of two teams, and three
commands write notes at the same moment, so the save has much to bring into the folder.
One of them is killed with `kill -9`, alone or with every git that it has started, mostly
while the folder moves; sometimes all three are. Then somebody writes on.

The minimum: no note is lost, no file is half or old anywhere, only half files lie aside,
no commit mixes two teams, no save is stuck, no git is left behind, and at least 50 of the kills have hit a save while it moved
the folder.
"""

import glob
import os
import random
import signal
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from _load_support import (  # noqa: E402
    REFUSED, Server, answer, environment, git, gits_left, last_saves, learn, main, put, read,
    start)

TEAMS = ("ops", "ui")
FILES = 200
LEAST_MOVING = 50


def big(i):
    """The path of a file that the colleague writes, and how many lines it has. Every
    fifth one is so large that a kill can hit git while it writes this very file.
    """
    return "teams/%s/work/big/%03d.md" % (TEAMS[i % 2], i), 24000 if i % 5 == 0 else 40


def text(day, lines):
    return b"day %05d\n" % day * lines


def kill(child, alone):
    """-> 1 if it was alive and is dead now. Its git runs on if only it was meant."""
    if child.poll() is not None:
        return 0
    try:
        (os.kill if alone else os.killpg)(child.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # macOS: it has just ended
        return 0
    return 1


class Series:

    def __init__(self, folder, seed):
        self.rnd = random.Random(seed)
        self.server = Server(folder, "one", TEAMS)
        self.ana, self.ben = self.server.clone("pc1"), self.server.clone("pc2")
        # git writes a large file in many small pieces then, not in one: a kill finds
        # more of them half done.
        git(self.ana, "config", "core.bigFileThreshold", "100k")
        self.places = {t: environment(os.path.join(folder, "pc1", "home"), self.ana, t)
                       for t in TEAMS}
        self.moving = os.path.join(self.ana, ".git", "memfor", "moving")
        self.kills = self.hit = self.half = self.aside = 0
        self.notes, self.faults = {}, []

    def colleague(self, day):
        for i in range(FILES):
            name, lines = big(i)
            put(os.path.join(self.ben, name), text(day, lines))
        git(self.ben, "add", "-A")
        self.server.by_hand(self.ben, "day %d" % day)

    def write(self, mark, team):
        self.notes[mark] = (team, None)
        return learn(self.places[team], mark, "id-one-" + team)

    def kill_one(self, children):
        """Kill at a moment of its own: three of four wait until the folder moves."""
        rnd = self.rnd
        if rnd.random() < 0.75:
            while any(c.poll() is None for c in children) and not os.path.exists(self.moving):
                time.sleep(0.0005)
            time.sleep(rnd.uniform(0, 0.06))
        else:
            time.sleep(rnd.uniform(0.1, 2.5))
        moved, alone = os.path.exists(self.moving), rnd.random() < 0.3
        # Who moves the folder is not known from outside, so all go. If one dies alone
        # it is not said that it was the one.
        victims = [rnd.choice(children)] if not moved else children
        dead = sum(kill(c, alone) for c in victims)
        self.kills += dead
        if dead and moved and os.path.exists(self.moving):
            self.hit += 1

    def left_half(self, day):
        """Did the kill leave a file that holds neither the old text nor the new one?"""
        for i in range(FILES):
            name, lines = big(i)
            if read(os.path.join(self.ana, name)) not in (
                    text(day, lines), text(day - 1, lines) if day else None):
                return True
        return False

    def look(self, day, server):
        """After the next save: the folder and the server hold today's files whole."""
        for i in range(FILES):
            name, lines = big(i)
            if server.get(name) != text(day, lines):
                self.faults.append("day %d: half or old on the server: %s" % (day, name))
            if read(os.path.join(self.ana, name)) != text(day, lines):
                self.faults.append("day %d: half or old here: %s" % (day, name))
        if os.path.exists(self.moving):
            self.faults.append("day %d: the note of the move is still there" % day)

    def shelf(self, day):
        """What may lie aside: a file that the kill has left half. The save cannot know
        whether a person has shortened it, so it lays a copy there and says so. Anything
        else is a fault, for nobody has changed what another one has.
        """
        wrong = []
        for entry in sorted(glob.glob(os.path.join(
                self.places["ops"]["HOME"], ".memfor", "private", "*", "aside", "[0-9]*"))):
            texts = {os.path.relpath(os.path.join(folder, f), entry).replace(os.sep, "/")
                     for folder, _, files in os.walk(entry) for f in files} - {".copy"}
            for name in sorted(texts):
                of = [big(i)[1] for i in range(FILES) if big(i)[0] == name]
                got = read(os.path.join(entry, *name.split("/")))
                if not of or not any(got != text(d, of[0]) and text(d, of[0]).startswith(got)
                                     for d in (day, day - 1)):
                    wrong.append("not the beginning of a colleague's text: " + name)
            self.aside += len(texts)
            number = os.path.basename(entry)
            said = [answer(start(env, "kb-git", "aside", "--done", number))
                    for env in self.places.values()]
            if os.path.exists(entry):
                wrong.append("%s does not go: %s" % (number, said))
        for env in self.places.values():
            code, said = answer(start(env, "kb-git", "aside"))
            if code != 0 or "nothing lies aside" not in said:
                wrong.append("%s %s" % (code, said))
        return wrong

    def round(self, day):
        self.colleague(day)
        marks = ["note-%03d-%d" % (day, i) for i in range(3)]
        children = [self.write(m, self.rnd.choice(TEAMS)) for m in marks]
        self.kill_one(children)
        for mark, child in zip(marks, children):
            self.notes[mark] = (self.notes[mark][0], answer(child))
        self.half += self.left_half(day)
        after = "after-%03d" % day
        self.notes[after] = (self.notes[marks[0]][0],
                             answer(self.write(after, self.notes[marks[0]][0])))
        self.faults += ["day %d: %s" % (day, x) for x in last_saves(self.places.values())]
        self.look(day, self.server.files())
        self.faults += ["day %d: this git is left behind: %s" % (day, x)
                        for x in gits_left(self.ana)]
        self.faults += ["day %d: aside: %s" % (day, x) for x in self.shelf(day)]

    def judge(self):
        """A note that lies whole on the disk, or was called saved, is on the server."""
        there = self.server.files()
        for mark, (team, (code, said)) in self.notes.items():
            name = "teams/%s/learnings/%s.md" % (team, mark)
            here = read(os.path.join(self.ana, name))
            wrong = {
                "stuck": code == "hangs",
                "refused, and it is written": code == REFUSED and (here or name in there),
                "the next command failed": code != 0 and mark.startswith("after"),
                "lost": (here is not None or code == 0) and (
                    there.get(name) != here or mark.encode() not in (here or b""))}
            self.faults += ["%s: %s, code %s: %s" % (what, mark, code, said)
                            for what, true in wrong.items() if true]
        strangers = [n for n in there if "/learnings/" in n
                     and n.split("/")[-1][:-3] not in self.notes]
        self.faults += ["nobody wrote it: " + n for n in strangers]
        self.faults += ["a commit with two teams: " + c for c in self.server.mixed()]


def one(folder, seed, rounds):
    os.makedirs(folder)
    series = Series(folder, seed)
    try:
        for day in range(rounds):
            series.round(day)
        series.judge()
    except Exception as exc:  # a fault of one series does not hide the others
        series.faults.append("%s: %s" % (type(exc).__name__, exc))
    print("series %d: %d notes, %d kills, %d while the folder moved, %d left a file that "
          "was half or missing, %d half files aside, %d faults" % (
              seed, len(series.notes), series.kills, series.hit, series.half,
              series.aside, len(series.faults)), flush=True)
    return (len(series.notes), series.kills, series.hit, series.half,
            ["series %d: %s" % (seed, x) for x in series.faults])


def program(folder):
    many, rounds, first = [int(x) for x in sys.argv[1:4]] + [12, 10, 1][len(sys.argv) - 1:]
    with ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 3))) as pool:
        rows = [f.result() for f in [
            pool.submit(one, os.path.join(folder, "series%d" % s), s, rounds)
            for s in range(first, first + many)]]
    notes, kills, hit, half = (sum(r[i] for r in rows) for i in range(4))
    faults = [x for r in rows for x in r[4]]
    if many < 12:
        faults.append("below the minimum of 12 series")
    if hit < LEAST_MOVING:
        faults.append("only %d kills hit a move, the minimum is %d" % (hit, LEAST_MOVING))
    return faults, ("%d series, %d notes, %d kills, %d of them while the folder moved, "
                    "%d left a file that was half or missing" % (
                        many, notes, kills, hit, half))


if __name__ == "__main__":
    sys.exit(main(program, "load_kill"))
