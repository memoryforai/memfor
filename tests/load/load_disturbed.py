"""Everything changes while they write.   tests/clean.sh python3 tests/load/load_disturbed.py [notes] [seed]

12 writers on two computers write into 4 teams in 2 repositories; both repositories have
a team `ops`. Meanwhile the default team and repository of each computer change all the
time, and a colleague renames teams. Two of three writers name their team by variables,
the others leave it to the settings.

The minimum: 1,000 accepted notes, none of them in a wrong place, none lost. A note is in
the right place if the folder in which the server has it carries the id of a team that
its writer meant: the one it has named, or a default of this computer at some moment
while the command ran. What the program has refused must be nowhere. The share of refused
commands is printed. With `--chats` a chat may be refused only because its team has a new
name, then the writer opens another one; and nobody without a team may save.
"""

import collections
import json
import os
import random
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import _load_chats as chats  # noqa: E402
from _load_support import (  # noqa: E402
    BY_HAND, REFUSED, Server, answer, environment, git, last_saves, learn, main, pushed, put, read,
    start)

WRITERS = 12
LEAST = 1000
#: {repository: its teams}. A renamed team keeps its id, and no name is used twice.
TEAMS = {"one": ("ops", "ui"), "two": ("ops", "lab")}
#: What a chat is told whose team has got another name: it ends, and a new one goes on.
AGAIN = "Close this chat and start again"
LOST, WRONG = "lost", "in a wrong place"
MARK = re.compile(r"note-\d{6}")


class Day:

    def __init__(self, folder, notes, seed):
        self.folder, self.want, self.rnd = folder, notes, random.Random(seed)
        self.servers = {name: Server(folder, name, teams) for name, teams in TEAMS.items()}
        self.homes = {pc: os.path.join(folder, pc, "home") for pc in ("pc1", "pc2")}
        self.clones = {(pc, r): s.clone(pc) for pc in self.homes for r, s in self.servers.items()}
        #: {id: (repository, the name that it has on the server)}
        self.names = {"id-%s-%s" % (r, t): (r, t) for r, ts in TEAMS.items() for t in ts}
        self.lock, self.number, self.accepted = threading.Lock(), 0, 0
        self.over, self.faults, self.notes = threading.Event(), [], []
        self.said, self.changes, self.renames = collections.Counter(), 0, 0
        self.no_word = set()    # the notes of writers who have named no team
        #: What the settings of a computer say, with the moments: [(from, repository, name)]
        self.defaults = {pc: [] for pc in self.homes}
        for pc in self.homes:
            self.settle(pc, "org-root", "one", "ops")
            self.settle(pc, "team", "one", "ops")

    # --- the settings ---
    def settle(self, pc, key, repository, team):
        """Type one of the two lines, and remember what may hold from now on."""
        value = team if key == "team" else self.clones[pc, repository]
        if chats.wanted() and team.split("-")[0] not in TEAMS[repository]:
            return      # between the two lines; one move of the settings knows no such state
        with self.lock:
            self.defaults[pc].append((time.time(), repository, team))
        code, said = 0, ""
        if chats.wanted():      # there memfor's settings say it, and in one move
            chats.new_default(environment(self.homes[pc]), self.clones[pc, repository], team)
        else:
            code, said = answer(start(environment(self.homes[pc]), "config", "--set-" + key,
                                      value))
        if code != 0:
            self.faults.append("config --set-%s: %s %s" % (key, code, said))
        with self.lock:
            self.defaults[pc].append((time.time(), repository, team))

    def change_defaults(self, pc, rnd):
        repository, team = "one", "ops"
        while not self.over.wait(rnd.uniform(0.2, 1.5)):
            with self.lock:
                goal = self.names[rnd.choice(sorted(self.names))]
            # Two lines, so between them the settings name the new repository and the
            # old team. In both there is a team `ops`: that one is meant then.
            repository = goal[0]
            self.settle(pc, "org-root", repository, team)
            team = goal[1]
            self.settle(pc, "team", repository, team)
            self.changes += 1

    def meant_by_default(self, pc, begun, ended):
        """The ids of all teams that the settings may have named in this time."""
        with self.lock:
            rows = list(self.defaults[pc])
        last = max((i for i, r in enumerate(rows) if r[0] <= begun), default=0)
        # One row earlier: a line that was just being typed when the command began.
        return {self.id_of(r, t) for at, r, t in rows[max(0, last - 1):] if at <= ended}

    def id_of(self, repository, name):
        """A name that a team had or has. No name ever goes to another team."""
        return "id-%s-%s" % (repository, name.split("-")[0])

    # --- the colleague ---
    def rename(self, rnd):
        """Team after team gets a new name: ops, ops-2, ops-3 ..."""
        desks = {r: s.clone("desk") for r, s in self.servers.items()}
        while not self.over.wait(rnd.uniform(4, 9)):
            id_ = rnd.choice(sorted(self.names))
            repository, old = self.names[id_]
            first, _, turn = old.partition("-")
            new, desk = "%s-%d" % (first, int(turn or 1) + 1), desks[repository]
            # Somebody was faster: he does it once more on what lies there now.
            while True:
                git(desk, "fetch", "-q")
                git(desk, "reset", "-q", "--hard", "origin/main")
                git(desk, "mv", "teams/" + old, "teams/" + new)
                rows = os.path.join(desk, "teams", "registry.json")
                text = json.loads(read(rows))
                for row in text["teams"]:
                    if row["name"] == old:
                        row.update(name=new, path="teams/" + new)
                for row in text["members"]:
                    if row["team"] == old:
                        row.update(team=new)
                put(rows, json.dumps(text, indent=2).encode() + b"\n")
                git(desk, "commit", "-q", "-a", "-m", "%s%s is %s now" % (BY_HAND, old, new))
                if pushed(desk):
                    break
            with self.lock:
                self.names[id_] = repository, new
            self.renames += 1

    # --- the writers ---
    def writer(self, number, rnd):
        pc = ("pc1", "pc2")[number % 2]
        while not self.over.is_set():
            with self.lock:
                self.number += 1
                mark = "note-%06d" % self.number
                id_ = rnd.choice(sorted(self.names))
                repository, team = self.names[id_]
            # A writer who has not heard of the new name yet still uses the old one.
            if number % 3:
                env = environment(self.homes[pc], self.clones[pc, repository], team)
            else:
                env, id_ = environment(self.homes[pc]), None
                self.no_word.add(mark)
                if chats.wanted():      # a refusal is quick, and the others are to write most
                    self.over.wait(rnd.uniform(4, 12))
            begun = time.time()
            code, said = answer(learn(env, mark, id_ or "the-default"))
            meant = {id_} if id_ else self.meant_by_default(pc, begun, time.time())
            if AGAIN in said:
                chats.close(env)
            with self.lock:
                self.notes.append((mark, pc, meant, code, said))
                self.accepted += code == 0
                self.said[self.kind(code, said)] += 1
                if self.accepted >= self.want or len(self.notes) > 4 * self.want:
                    self.over.set()

    @staticmethod
    def kind(code, said):
        for word in ("saved and sent", "Not sent", "Not in git", "Nothing was saved"):
            if word in said:
                return "%s: %s" % (code, word)
        return "%s: %s" % (code, said.strip().split("\n")[-1][:60])

    def hand(self, what, *words):
        """A thread of its own. If this program itself fails, that is a fault too."""
        def work():
            try:
                what(*words)
            except Exception as exc:
                self.faults.append("%s: %s: %s" % (what.__name__, type(exc).__name__, exc))
                self.over.set()
        words += (random.Random(self.rnd.random()),)
        return threading.Thread(target=work)

    def run(self):
        hands = [self.hand(self.change_defaults, pc) for pc in self.homes]
        hands += [self.hand(self.rename)]
        hands += [self.hand(self.writer, n) for n in range(WRITERS)]
        for thread in hands:
            thread.start()
        for thread in hands:
            thread.join()

    # --- the judge ---
    def last(self):
        """After the disturbance: each computer brings the last names, then saves."""
        for (pc, repository), clone in self.clones.items():
            mine = [t for r, t in self.names.values() if r == repository]
            answer(start(environment(self.homes[pc], clone, mine[0]), "kb-git", "pull"))
        for _ in range(2):
            chats.close()
            places = []
            for (pc, repository), clone in self.clones.items():
                teams = sorted(t for r, t in self.names.values() if r == repository
                               and os.path.isdir(os.path.join(clone, "teams", t)))
                places += [environment(self.homes[pc], clone, t) for t in teams]
            wrong = last_saves(places)
        self.faults += wrong

    def on_the_servers(self):
        """-> {note: [(the id of the team in whose folder it lies, its path)]}"""
        found = collections.defaultdict(list)
        for server in self.servers.values():
            files = server.files()
            for name, text in files.items():
                part = name.split("/")
                if len(part) != 4 or part[2] != "learnings" or not MARK.match(part[3]):
                    continue
                id_ = files.get("teams/%s/.team-id" % part[1], b"no id").decode().strip()
                found[part[3][:-3]].append((id_, name))
                if part[3][:-3].encode() not in text:
                    self.faults.append("half: %s" % name)
            self.faults += ["a commit with two teams: " + c for c in server.mixed()]
        return found

    def on_the_disks(self):
        """-> {note: [where it lies]}, in all clones of both computers."""
        found = collections.defaultdict(list)
        for clone in self.clones.values():
            for folder, _dirs, names in os.walk(os.path.join(clone, "teams")):
                for name in names:
                    if MARK.match(name) and name.endswith(".md"):
                        found[name[:-3]].append(os.path.join(folder, name))
        return found

    def judge(self):
        """-> {what is wrong: how many notes}"""
        found, disk, count = self.on_the_servers(), self.on_the_disks(), collections.Counter()
        for mark, pc, meant, code, said in self.notes:
            there = found.get(mark, [])
            what = {0: verdict(there, meant), "hangs": "hangs"}.get(code)
            if chats.wanted() and (code == REFUSED) != (mark in self.no_word) \
                    and AGAIN not in said:
                what = "refused in a chat, or saved without a word"
            if code == REFUSED and (there or mark in disk):
                what = "refused, and it is written"
            if what:
                count[what] += 1
                self.faults.append("%s: %s on %s for %s, there %s, here %s: %s" % (
                    what, mark, pc, sorted(meant), there, disk.get(mark), said))
        return count


def verdict(there, meant):
    """What is wrong with an accepted note that the servers have at `there`, or None."""
    if not there:
        return LOST
    return WRONG if len(there) > 1 or there[0][0] not in meant else None


def program(folder):
    notes, seed = [int(x) for x in sys.argv[1:3]] + [LEAST, 1][len(sys.argv) - 1:]
    day = Day(folder, notes, seed)
    day.run()
    day.last()
    count = day.judge()
    if day.accepted < LEAST:
        day.faults.append("only %d accepted notes, the minimum is %d" % (day.accepted, LEAST))
    if not day.changes or not day.renames:
        day.faults.append("nothing was disturbed")
    print("answers: %s" % dict(day.said.most_common()), flush=True)
    refused = len(day.notes) - day.accepted
    return day.faults, (
        "%d writers, %d accepted, %d in a wrong place, %d lost, %d refused (%.1f%%), "
        "%d changes of a default, %d new names" % (
            WRITERS, day.accepted, count[WRONG], count[LOST], refused,
            100.0 * refused / len(day.notes), day.changes, day.renames))


if __name__ == "__main__":
    sys.exit(main(program, "load_disturbed"))
