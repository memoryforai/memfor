"""Every command of memfor, and what it does while somebody else has the lock.

`tests/integration/test_no_lock_no_write.py` runs each of them. A command that is
missing here fails there, so a new one cannot write past the lock unseen.

GIT      changes a file that git keeps: refused, and nothing changed. The same line
         with a free lock changes one, or the row proves nothing.
LOCAL    changes a file that only this computer has: refused all the same.
WAITS    changes files that git keeps, and is no error if it cannot now: nothing
         changed, it says what waits and why, and ends with 0. With a free lock it does.
STARTS   starts agents: refused before the first. Never run with a free lock here.
FREE     takes no lock, with the reason. Nothing that git keeps may change.
NOT_RUN  is not run here at all, with the reason.

`argv` as a person types it; `@x` is the path of x in the memory. `setup` makes, in
the memory of this one row, what the command needs and the common one does not have.
"""

from tests._org_writer_rows import (
    GRAPH, NODE_A, PREF_ID, PREF_REL, PREF_TEXT, READY_PLAN, s_captured_pref,
    s_prompts, s_queue, s_review_round, s_session, s_two_entries)

import collections
import os

GIT, LOCAL, WAITS, STARTS, FREE = "git", "local", "waits", "starts", "free"

Row = collections.namedtuple("Row", "command argv kind setup why")

#: Plans that lie in the common memory, all in the graph GRAPH.
NODE_B, NODE_C = "260819-beta", "260819-gamma"
#: A plan that is in no graph, and one from before plans had a state.
ALONE, OLD_PLAN = "260819-alone", "260819-old"
SKILL = "demo-steps"

#: A plan that `plan lint` takes: only such a one can be edited.
PLAN = READY_PLAN.replace("`scripts/agentware_lib`", "~/workspace/pkg").replace(
    "Knowledge-base update.", "Knowledge-base update with `learn`."
) + "\n<promise>DONE</promise>\n"

_SKILL = """---
name: %s
description: "Shows the steps. Use when somebody asks for the steps."
---

# Steps

1. One step.
"""

_TEXT = """---
id: learn-%s
title: "A text"
category: learnings
tags: [a]
summary: "s"
created: 2026-08-19
---

# A text

%s
"""


def common(memory):
    """What almost every row needs, made once."""
    s_two_entries(memory)
    s_captured_pref(memory)
    s_queue(memory)
    s_prompts(memory)
    s_session(memory)
    s_review_round(memory)
    for node in (NODE_A, NODE_B, NODE_C, ALONE):
        memory.write("work/%s/plan.md" % node, PLAN % node)
    memory.write("work/%s/plan.md" % OLD_PLAN,
                 "# Old\n\n> Feature: `%s`\n\n## Tasks\n\n- ⬜ **1** x\n" % OLD_PLAN)
    memory.must(["graph", "new", GRAPH])
    for node in (NODE_A, NODE_B, NODE_C):
        memory.must(["graph", "add-node", GRAPH, node])
    memory.must(["graph", "add-edge", GRAPH, NODE_A, NODE_B])
    memory.write("elsewhere/%s/SKILL.md" % SKILL, _SKILL % SKILL)
    memory.write("elsewhere/note.md", "# A note\n\nOne sentence about timeouts.\n")
    memory.write("benchmarks/recall-gold.json",
                 '[{"query": "alpha thing", "expected_ids": ["learn-alpha-thing"]}]\n')
    memory.write("benchmarks/history.jsonl",
                 '{"gold_path": "%s/gold.json", "mode": "x"}\n'
                 % memory.home.replace("\\", "/"))


def _proposal(memory):
    memory.must(["skill", "propose", "--slug", SKILL, "--ref", "run-1",
                 "--body", "1. One step.\n"])


def _skill(memory):
    memory.must(["skill", "add", SKILL, "--source",
                 memory.path("elsewhere/" + SKILL), "--allow-external"])


def _all_committed(memory):
    memory.git("add", "-A")
    memory.git("commit", "-q", "-m", "all")


def _one_new_text(memory):
    _all_committed(memory)
    _text(memory, "from-here", "text")


def _text(memory, name, body):
    memory.write("learnings/%s.md" % name, _TEXT % (name, body))


def _head_lost(memory):
    """A registered text whose first lines somebody cut off."""
    memory.write("learnings/alpha-thing.md", "# Alpha\n\nc\n")


def _team_of_another(memory):
    memory.must(["team", "create", "--name", "ops", "--handle", "bo",
                 "--no-set-default"])


def _unregistered(memory):
    memory.write("learnings/loose.md", "# A loose text\n\nNobody registered it.\n")


def _second_person(memory):
    memory.write("MAIN.md", "# Notes\n\n- **Handle**: somebody-else\n")


def _server(memory):
    """A server that has everything, and one more commit from another computer."""
    _all_committed(memory)
    server = os.path.join(memory.home, "server.git")
    memory.git("init", "-q", "--bare", server)
    memory.git("remote", "add", "origin", server)
    memory.git("push", "-q", "-u", "origin", "HEAD")
    _text(memory, "from-there", "text")
    memory.git("add", "-A")
    memory.git("commit", "-q", "-m", "there")
    memory.git("push", "-q")
    memory.git("reset", "-q", "--hard", "HEAD~1")


def _news_both_ways(memory):
    _server(memory)
    _text(memory, "from-here", "text")
    memory.git("add", "-A")
    memory.git("commit", "-q", "-m", "here")


def _approved_then_changed(memory):
    """Resume says so in the graph's log, and starts nothing."""
    memory.write("work/graphs/%s/graph-run.jsonl" % GRAPH,
                 '{"event": "approval", "manifest_sha256": "of another state"}\n')


def _row(command, kind, argv=(), setup=None, why=""):
    return Row(command, tuple(command.split()) + tuple(argv), kind, setup, why)


_READS = "reads only"

ROWS = (
    # --- notes ---
    _row("learn", GIT, ["--topic", "new-one", "--summary", "s", "--tags", "a",
                        "--content", "some new words"]),
    _row("decide", GIT, ["--topic", "new-choice", "--summary", "s", "--options", "a;b",
                         "--choice", "a", "--rationale", "r", "--reversible", "yes"]),
    _row("relate", GIT, ["learn-alpha-thing", "--supersedes", "learn-beta-thing"]),
    _row("ingest", GIT, ["--source", "docs", "--path", "@elsewhere", "--commit"]),
    _row("prefer capture", GIT, ["prefer explicit timeouts on every network call",
                                 "--global"]),
    _row("prefer forget", GIT, [PREF_ID]),
    _row("prefer approve", LOCAL, ["auto/pref-probe"]),
    _row("prefer reject", LOCAL, ["auto/pref-probe", "--reason", "no"]),
    _row("prefer mine", LOCAL),
    _row("features", LOCAL),
    # --- index ---
    _row("index add", GIT, ["--id", "ref-x", "--title", "X", "--category",
                              "references", "--path", "references/x.md",
                              "--tags", "a", "--summary", "s"],
         lambda memory: memory.write("references/x.md", "# X\n\ntext\n")),
    _row("index remove", LOCAL, ["--id", "learn-alpha-thing"]),
    _row("index sync", LOCAL, ["--fix"], _unregistered),
    _row("index migrate-frontmatter", GIT, (), _head_lost),
    _row("index rebuild", LOCAL),
    # --- skills ---
    _row("skill add", GIT, [SKILL, "--source", "@elsewhere/" + SKILL,
                            "--allow-external"]),
    _row("skill remove", GIT, [SKILL], _skill),
    _row("skill propose", GIT, ["--slug", SKILL, "--ref", "run-1"]),
    _row("skill promote", GIT, [SKILL, "--reviewed-by", "ana"], _proposal),
    # --- plans and graphs ---
    _row("plan new", GIT, ["260819-new", "--title", "New"]),
    _row("plan add-task", GIT, [ALONE, "one more thing"]),
    _row("plan set-status", GIT, [ALONE, "1", "wip"]),
    _row("plan set-state", GIT, [ALONE, "cancelled", "--reason", "no"]),
    _row("plan state-backfill", GIT),
    _row("plan claim", GIT, [ALONE]),
    _row("work stamp", GIT),
    _row("graph new", GIT, ["260819-other"]),
    _row("graph add-node", GIT, [GRAPH, ALONE]),
    _row("graph rm-node", GIT, [GRAPH, NODE_C]),
    _row("graph add-edge", GIT, [GRAPH, NODE_B, NODE_C]),
    _row("graph rm-edge", GIT, [GRAPH, NODE_A, NODE_B]),
    _row("graph checkpoint", GIT, [GRAPH, NODE_A, "--verdict", "proceed"]),
    _row("graph cancel", GIT, [GRAPH]),
    _row("graph run", STARTS, [GRAPH, "--i-approve-manifest"]),
    _row("graph resume", GIT, [GRAPH], _approved_then_changed),
    # --- reports ---
    _row("bench scorecard", GIT),
    _row("bench redact", GIT),
    _row("eval", GIT, ["--record"]),
    _row("audit", FREE, (), None, _READS),
    _row("checkup", GIT, (), _second_person),
    _row("review-report", GIT, [
        "--state-dir", "@review-state", "--feature-dir", "@work/" + NODE_A,
        "--worklog", "@work/%s/worklog.md" % NODE_A, "--feature", NODE_A,
        "--outcome", "clean"]),
    _row("review", GIT, ["--adversarial", "--worklog",
                         "@work/%s/worklog.md" % NODE_A]),
    _row("fleet-emit", GIT, ["--outcome", "complete", "--feature", NODE_A]),
    _row("dream", GIT, ["--force"], _unregistered),
    # --- the memory as a whole ---
    _row("init", GIT, ["--knowledge-dir", "@", "--force"],
         lambda memory: memory.write(".gitignore", "logs/\n")),
    _row("attach", GIT, ["--path", "@", "--migrate"],
         lambda memory: memory.write(".gitignore", "logs/\n")),
    _row("migrate", GIT, ["--apply"], lambda memory: memory.write(".schema", "0\n")),
    _row("team create", GIT, ["--name", "ops", "--handle", "ana"]),
    _row("team register", GIT, ["--name", "ops", "--handle", "ana"], _team_of_another),
    _row("fanout merge-policy", GIT),
    _row("kb-git commit", GIT, (), _one_new_text),
    _row("kb-git pull", WAITS, (), _server),
    _row("kb-git push", GIT, (), _news_both_ways),
    # --- the rest ---
    _row("migrate", FREE, ["--list"], None, _READS),
    _row("config", FREE, (), None, "settings of this computer, outside the memory"),
    _row("profile", FREE, ["--path", "ana"], None, _READS),
    _row("index validate", FREE, (), None, _READS),
    _row("skill list", FREE, (), None, _READS),
    _row("skill search", FREE, ["steps"], None, _READS),
    _row("skill validate", FREE, (), None, _READS),
    _row("skill roster-injectable", FREE, ["@"], None, _READS),
    _row("skill sync", FREE, (), None, "writes into the program's folder of skills"),
    _row("skill candidates", FREE, (), None, "drafts below logs/, which git leaves out"),
    _row("skill proposals", FREE, (), None, _READS),
    _row("update", FREE, ["--check"], None, "the program's own folder"),
    _row("register-install", FREE, ["--show"], None,
         "the record of this installation, outside the memory"),
    _row("query", FREE, ["--tag", "a"], None, _READS),
    _row("worklog scan", FREE, ["--path", "@work/%s/worklog.md" % NODE_A], None, _READS),
    _row("recall", FREE, ["alpha"], None, _READS),
    _row("mcp serve", FREE, (), None, _READS),
    _row("bench swe", FREE, ["--suite", "@elsewhere", "--dry-run"], None, _READS),
    _row("bench lint", FREE, (), None, _READS),
    _row("metrics", FREE, (), None, _READS),
    _row("fleet issues", FREE, (), None, _READS),
    _row("fleet impact", FREE, (), None, _READS),
    _row("team list", FREE, (), None, _READS),
    _row("kb-git merge-continue", FREE, (), None, "no merge stops half-way any more"),
    _row("kb-git status", FREE, (), None, _READS),
    _row("kb-git aside", FREE, (), None, "the shelf lies outside of git"),
    _row("kb-git branch", FREE, (), None, "memfor's own note beside git, never in it"),
    _row("steering lint", FREE, (), None, _READS),
    _row("org lint", FREE, (), None, _READS),
    _row("templates lint", FREE, (), None, _READS),
    _row("whereami", FREE, (), None, _READS),
    _row("plan lint", FREE, ["--path", "@work/%s/plan.md" % ALONE], None, _READS),
    _row("plan verify-premises", FREE, ["--path", "@work/%s/plan.md" % ALONE], None,
         _READS),
    _row("plan target-dirs", FREE, ["--path", "@work/%s/plan.md" % ALONE], None, _READS),
    _row("fanout spin-up", FREE, [ALONE, "--dry-run"], None, _READS),
    _row("fanout list", FREE, (), None, _READS),
    _row("fanout merge-queue", FREE, (), None, "without a lane it has nothing to merge"),
    _row("fanout teardown", FREE, [ALONE], None, "removes lanes, which git leaves out"),
    _row("trust", FREE, (), None, _READS),
    _row("trust list", FREE, (), None, _READS),
    _row("trust pin", FREE, (), None, "keys of this computer, outside the memory"),
    _row("trust rotate", FREE, (), None, "keys of this computer, outside the memory"),
    _row("trust verify", FREE, (), None, _READS),
    _row("tick", FREE, (), None, "starts what is due, and that takes the lock itself"),
    _row("prefer", FREE, (), None, _READS),
    _row("prefer digest", FREE, (), None, _READS),
    _row("prefer list", FREE, (), None, _READS),
    _row("prefer review", FREE, (), None, _READS),
    _row("prefer scan-queue", FREE, ["--sid", "S1", "--cwd", "/x"], None,
         "a hook runs it, and hooks do not wait; the queue lies below logs/"),
    _row("prefer seed-cursor", FREE, ["--sid", "S2"], None,
         "a hook runs it, and hooks do not wait; the queue lies below logs/"),
    _row("remediate", FREE, (), None, "works on the program, not on the memory"),
    _row("graph show", FREE, [GRAPH], None, _READS),
    _row("graph validate", FREE, [GRAPH], None, _READS),
    _row("graph status", FREE, [GRAPH], None, _READS),
    _row("graph teardown", FREE, [GRAPH], None, "removes lanes, which git leaves out"),
    _row("scaffold new", FREE, ["--kind", "module", "--name", "x", "--layer", "core",
                                "--task", "x", "--dry-run"], None,
         "works on the program, not on the memory"),
    _row("scaffold check", FREE, (), None, _READS),
)

NOT_RUN = {
    "dashboard": "a server that runs until somebody stops it; it only reads",
    "gate release": "starts the test suites of the program, for minutes",
    "release preflight": "makes keys to try the signing of a release out",
}
