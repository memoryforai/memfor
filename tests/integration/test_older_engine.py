"""S20: the older engine beside the new one, on two clones of one memory.

Not everybody updates on the same day. ana has today's engine, ben still has the one
before notes were saved and sent by themselves: he commits and pushes with `kb-git`, and
it brings the news by rebase. The older engine is unpacked from git's history into the
test's own folder and runs as a program of its own.
"""

import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import Computer, LIST, TwoClonesTestCase

#: The last engine that sends by rebase and knows no ids.
OLDER = "c8ca279"
OPS = "teams/ops/"
PLAN = OPS + "work/260101-pot/"
ONCE = "260101-091204-4f21ac"
#: What a later engine writes beside a plan. Neither of the two makes such a file.
RUN = {"format": 1, "run": ONCE, "after": "", "who": "ana", "computer": "laptop-a1b2",
       "harness": "claude", "engine": "6.0", "ended": "",
       "targets": [{"repo": "git.example/ana/shop", "base": "a" * 40, "head": "b" * 40}]}
#: Filled in, so that both engines let it start.
THE_PLAN = """# Plan: The pot

> Feature: 260101-pot
> Created: 2026-01-01
> Status: ready
> Team: ops

## Context
A pot that never boils over.

## Target packages
- ~/workspace/pot

## Tasks
- \u2b1c **1** [e2e] Boil water in the pot, then `learn` how it went.
  - *Verify:* `true`

## Acceptance criteria
- [ ] It does not boil over: <promise>POT_COMPLETE</promise>
"""


def unpack(folder):
    """The older engine, as git has it -> its program."""
    packed = subprocess.run(["git", "archive", "--format=tar", OLDER], cwd=REPO_ROOT,
                            stdout=subprocess.PIPE, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(folder, filter="data")
    return [sys.executable, os.path.join(folder, "scripts", "agentware")]


class OlderEngineTest(TwoClonesTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory(prefix="aw-older-", ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.older = unpack(os.path.realpath(tmp.name))

    def setUp(self):
        """ana has made the team with today's engine, ben joined with the older one. Its
        member list is sent by hand, as its guide says."""
        super().setUp()
        self.ana, self.ben = (Computer(self, name, self.hub) for name in ("ana", "ben"))
        self.new("team", "create", "ops", "--handle", "ana")
        self.ana.write(PLAN + "plan.md", THE_PLAN.encode())
        self.ana.write(OPS + "work/p/list.md", LIST)
        self.assertEqual(self.save(), ("", "pushed"))
        self.ben.git("pull", "-q")
        self.old("team", "register", "--name", "ops", "--handle", "ben")
        self.ben.git("commit", "-q", "-m", "ben joins", "teams/registry.json")
        self.ben.git("push", "-q")
        self.assertEqual(self.new("kb-git", "pull")[0], "kb-git pull: 1 file came\n")

    def said(self, who, words, code, **more):
        got, out, err = who.command(*words, AGENTWARE_ORG_ROOT=who.clone, AGENTWARE_TEAM="ops",
                                    AGENTWARE_USER_HANDLE=who.name, **more)
        self.assertEqual(got, code, "%s %s\n%s%s" % (who.name, words, out, err))
        return out, err

    def new(self, *words, code=0):
        return self.said(self.ana, words, code)

    def old(self, *words, code=0):
        return self.said(self.ben, words, code, program=self.older)

    def save(self):
        self.new("kb-git", "commit", "--tag", "notes")
        out, err = self.new("kb-git", "push")
        return err.strip(), out.strip().replace("kb-git push: ", "")

    def old_save(self):
        self.old("kb-git", "commit", "--tag", "notes")
        self.assertIn("kb-git push: pushed", self.old("kb-git", "push")[0])

    def alike(self):
        """Both have what the server has, nothing is open, nothing lies aside, and no
        rebase of the older engine is left."""
        self.old("kb-git", "pull")
        self.new("kb-git", "pull")
        there = self.ana.git("rev-parse", "origin/main")
        for who in (self.ana, self.ben):
            self.assertEqual(who.git("status", "--porcelain"), "", who.name)
            self.assertEqual(who.git("rev-parse", "HEAD"), there, who.name)
            self.assertFalse(os.path.exists(os.path.join(who.clone, ".git", "rebase-merge")))
        self.assertEqual("".join(self.new("kb-git", "aside")).strip(),
                         "memfor: nothing lies aside.")

    def rows(self):
        return {r["user"]: r.get("team_id")
                for r in json.loads(self.there("teams/registry.json"))["members"]}

    def test_both_save_and_send_in_turn(self):
        """Every note of both arrives, also when both changed one file at once."""
        rows = LIST.split(b"\n")
        for day in range(3):
            self.old("learn", "--topic", "ben-%d" % day, "--summary", "his", "--tags", "kettle",
                     "--content", "written by ben")
            name, mine = OPS + "work/p/list.md", list(rows)
            mine[day] += b" ben"
            self.ben.write(name, b"\n".join(mine))
            # In turn: on the second day ana is first, and ben's push has to fetch.
            if day != 1:
                self.old_save()
            theirs = self.ana.read(name).split(b"\n")
            theirs[day + 5] += b" ana"
            self.ana.write(name, b"\n".join(theirs))
            out, err = self.new("learn", "--topic", "ana-%d" % day, "--summary", "hers",
                                "--tags", "pan", "--content", "written by ana")
            self.assertIn("memfor: saved and sent: ", err)
            if day == 1:
                self.old_save()
            self.assertEqual(self.save()[0], "")
            self.alike()
            rows = self.there(name).split(b"\n")
        self.assertEqual(b"\n".join(rows), b"1 ben\n2 ben\n3 ben\n4\n5\n6 ana\n7 ana\n8 ana\n9\n")
        for who, found in ((self.old, "kettle"), (self.new, "pan"), (self.old, "pan"),
                           (self.new, "kettle")):
            who("index", "rebuild")
            whose = {"kettle": "ben", "pan": "ana"}[found]
            out = who("query", "--tag", found)[0]
            for day in range(3):
                self.assertIn("learn-%s-%d" % (whose, day), out)

    def test_ids_and_run_json_do_not_disturb_the_older_one(self):
        id_ = self.there(OPS + ".team-id")
        self.assertRegex(id_, rb"^[0-9a-f]{20}\n$")
        self.assertEqual(self.rows(), {"ana": id_.decode().strip(), "ben": None})
        for topic, text in (("begun", json.dumps(RUN, indent=1)),
                            ("ended", json.dumps(dict(RUN, ended="done")))):
            self.ana.write(PLAN + "run.json", text.encode())
            self.assertEqual(self.save(), ("", "pushed"))
            self.old("kb-git", "pull")
            self.assertEqual(self.ben.read(PLAN + "run.json"), text.encode())
            self.assertIn("ORG LINT PASSED (0 error(s), 0 warning(s))", self.old("org", "lint")[0])
            self.assertIn("VALIDATION PASSED", self.old("index", "validate")[0])
            self.old("plan", "lint", "--path", os.path.join(self.ben.clone, *PLAN.split("/")[:-1],
                                                             "plan.md"))
            self.old("features")
            self.assertRegex(self.old("team", "list")[0], "ana.*ben")
            self.old("learn", "--topic", topic, "--summary", "his", "--tags", "pot",
                     "--content", "beside run.json", "--force")
            self.old_save()
            self.alike()
            self.assertEqual(self.there(PLAN + "run.json"), text.encode())
        # He joins once more: nobody's id is lost, and his own row still counts for the
        # new engine.
        self.old("team", "register", "--name", "ops", "--handle", "ben")
        self.assertEqual(self.ben.git("status", "--porcelain"), "")
        self.assertEqual(self.rows(), {"ana": id_.decode().strip(), "ben": None})
        self.assertEqual(self.there(OPS + ".team-id"), id_)

    def test_the_older_one_sees_who_holds_a_plan(self):
        """`Claimed-by` is the only line about it that the older engine reads."""
        self.new("plan", "claim", "260101-pot", "--handle", "ana", "--host", "laptop-a")
        self.assertEqual(self.save()[0], "")
        self.old("kb-git", "pull")
        self.assertRegex(self.ben.read(PLAN + "plan.md").decode(),
                         r"(?m)^> Claimed-by: ana@laptop-a 20\S+Z$")
        code, out, err = self.ben.command(
            "plan", "claim", "260101-pot", "--handle", "ben", "--host", "laptop-b",
            program=self.older, AGENTWARE_ORG_ROOT=self.ben.clone, AGENTWARE_TEAM="ops")
        self.assertNotEqual(code, 0, out + err)
        self.assertIn("ana@laptop-a", out + err)
        self.assertEqual(self.ben.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
