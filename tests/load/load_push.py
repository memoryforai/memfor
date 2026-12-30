"""Many at the same moment.   tests/clean.sh python3 tests/load/load_push.py [writers] [computers]

Part 1: 60 writers of four teams on two computers, all at once. Part 2: 20 computers
save one note each in the same second. The minimum: every note is on the server in the
end, no commit mixes two teams, and nothing is called sent that is not. How long they
waited is printed.
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from _load_support import (  # noqa: E402
    Server, Watch, answer, environment, last_saves, learn, main)

TEAMS = ("ops", "ui", "lab", "web")


def at_once(server, jobs, label):
    """`jobs`: [(environment, team, mark)], all started together -> (faults, facts)."""
    watch, faults, sent = Watch(), [], 0

    def one(job):
        env, team, mark = job
        begun = time.time()
        code, said = answer(learn(env, mark, "id-%s-%s" % (server.name, team)))
        watch.seconds.append(time.time() - begun)
        return mark, team, code, said

    with ThreadPoolExecutor(len(jobs)) as pool:
        done = list(pool.map(one, jobs))
    there = server.files()
    for mark, team, code, said in done:
        name = "teams/%s/learnings/%s.md" % (team, mark)
        if code != 0:
            faults.append("%s: %s %s" % (mark, code, said))
        if "saved and sent: " in said:
            sent += 1
            if name not in there:
                faults.append("called sent, and it is not: %s" % mark)
        elif "Not sent yet: " not in said and "Not in git yet: " not in said:
            faults.append("no reason is named: %s %s" % (mark, said))
    faults += last_saves(list({(e["AGENTWARE_ORG_ROOT"], t): e for e, t, _ in jobs}.values()))
    there = server.files()
    lost = [m for m, team, _c, _s in done
            if "teams/%s/learnings/%s.md" % (team, m) not in there]
    faults += ["not on the server in the end: %s" % m for m in lost]
    faults += ["a commit with two teams: %s" % c for c in server.mixed()]
    facts = "%s: %d of %d sent at once, %d in the end, %s" % (
        label, sent, len(jobs), len(jobs) - len(lost), watch.line())
    print(facts, flush=True)
    return faults, facts


def program(folder):
    writers, computers = [int(x) for x in sys.argv[1:3]] + [60, 20][len(sys.argv) - 1:]
    one = Server(folder, "one", TEAMS)
    clones = {pc: one.clone(pc) for pc in ("pc1", "pc2")}
    jobs = []
    for i in range(writers):
        pc, team = ("pc1", "pc2")[i % 2], TEAMS[i // 2 % 4]
        jobs.append((environment(os.path.join(folder, pc, "home"), clones[pc], team), team,
                     "writer-%03d" % i))
    faults, first = at_once(one, jobs, "%d writers on 2 computers" % writers)
    two = Server(folder, "two", TEAMS)
    jobs = []
    for i in range(computers):
        pc = "many%02d" % i
        jobs.append((environment(os.path.join(folder, pc, "home"), two.clone(pc), "ops"),
                     "ops", "computer-%03d" % i))
    more, second = at_once(two, jobs, "%d computers in one second" % computers)
    if writers < 60 or computers < 20:
        more.append("below the minimum of 60 writers and 20 computers")
    return faults + more, first + "; " + second


if __name__ == "__main__":
    sys.exit(main(program, "load_push"))
