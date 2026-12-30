"""Two computers and one server: what a person types, and what then stands on both.

Notes are saved and sent by the real program, the lines that an answer prints are
typed into a real shell, and which folder is meant decide the settings alone. The end
of a run is the loop's own script, the one of today and the one before it. The
computers are in `tests/integration/_two_clones_support.py`; the commands that write
notes have `tests/integration/test_writers_save.py`.
"""

import json
import os
import shutil
import subprocess
import time
import unittest

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import (
    AGENTWARE, BASH, Computer, LedTestCase, LIST, TwoClonesTestCase)

#: The last engine whose loop pushed by rebase. A run that it has started keeps its
#: script in memory, and calls the commands that lie in the folder by then.
BEFORE = "c8ca279"
PLAN = "teams/ops/work/260101-pot/"
TODAY = os.path.join(REPO_ROOT, "scripts", "loop", "kbsync.sh")
#: What `agentware.sh` has ready when a run ends.
RUN = """set -e
cd "$1"
log() { echo "$1"; }
run_agent() { echo "AN AGENT WAS STARTED"; }
MERGE_PROMPT="<FILES>"
FEATURE=260101-pot; FEATURE_NAME=pot; DOCS_DIR=$3; STATE_DIR=$3/.loop
LOOP_OUTCOME=$4; LOOP_ITERATIONS_USED=1; MAX_ITERATIONS=1; FLEET_SINK_COMMITTED=false
. scripts/loop/markers.sh
. scripts/loop/hooks.sh
. "$2"
$5
echo "LEFT: ${KB_SYNC_LEFT:-}"
echo "FLEET: $FLEET_SINK_COMMITTED"
"""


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
            self.assertEqual(who.save(), ("", "up to date, the server has all that is in git here"))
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


class LoopTest(LedTestCase):
    """The end of a run. What cannot be sent now is a line in the log: the work is done,
    and the next save sends the notes.
    """

    def further(self):
        shown = subprocess.run(["git", "show", BEFORE + ":scripts/loop/kbsync.sh"],
                               cwd=REPO_ROOT, stdout=subprocess.PIPE, check=True).stdout
        with open(os.path.join(self.tmp, "before.sh"), "wb") as f:
            f.write(shown.replace(b"\r\n", b"\n"))
        self.ana.write(PLAN + "plan.md", "# Plan: The pot\n\n- ✅ **1** a\n".encode())
        self.ana.write(PLAN + "worklog.md", b"done\n")
        self.assertEqual(self.ana.save(), ("", "pushed"))
        self.ben.git("pull", "-q", "--ff-only")

    def both(self, check):
        """Today's script and the older one, each on clones as they were."""
        for name, path in (("today", TODAY),
                           ("before", os.path.join(self.tmp, "before.sh"))):
            with self.subTest(script=name):
                self.setUp()
                check(path)

    def ends(self, script, outcome="completed", what="run_kb_sync", who=None, **env):
        """-> (exit code, all that stands in the log)."""
        who = who or self.ana
        words = [REPO_ROOT, script, os.path.join(who.clone, *PLAN.split("/")[:-1])]
        done = subprocess.run(
            [BASH, "-c", RUN, "loop", *(w.replace(os.sep, "/") for w in words), outcome,
             what], cwd=REPO_ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            env=dict(who.env, AGENTWARE_USER_HANDLE="ana", **env),
            stderr=subprocess.STDOUT, timeout=300)
        said = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        self.assertNotIn("AN AGENT", said)
        return done.returncode, said

    def outcomes(self, runs):
        return sorted([event["outcome"] for event in run] for run in runs.values())

    def test_the_same_line_twice_needs_no_agent(self):
        """The merge prompt has gone: the server's line stands, the whole text of the
        run lies aside, all else that it has written is sent, and the news are here.
        """
        note = "teams/ops/work/p/list.md"

        def check(script):
            self.ben.write(note, LIST.replace(b"5\n", b"his\n"))
            self.ben.write("teams/ops/learnings/his.md", b"his\n")
            self.ben.git("add", "-A")
            self.ben.git("commit", "-q", "-m", "his")
            self.ben.git("push", "-q")
            self.ana.write(note, LIST.replace(b"5\n", b"mine\n"))
            self.ana.write(PLAN + "assessment.md", b"good\n")
            code, said = self.ends(script)
            self.assertEqual(code, 0, said)
            self.assertIn(note + ": somebody changed the same line. Their line stands.",
                          said)
            self.assertIn("1 text lies aside", said)
            self.assertNotIn("not sent", said)
            self.assertIn("LEFT: \nFLEET: true\n", said)
            self.assertEqual(self.ana.read("teams/ops/learnings/his.md"), b"his\n")
            self.assertEqual(self.outcomes(self.runs()), [["completed"]])
            self.assertEqual(self.ana.git("status", "--porcelain"), "")
            self.assertEqual(self.there(PLAN + "assessment.md"), b"good\n")
            self.assertEqual(self.there(note), LIST.replace(b"5\n", b"his\n"))
            self.assertEqual(self.ana.read(note), self.there(note))
            kept = said.split("Your whole text is kept:\n")[1].split("\n")[0].strip()
            with open(os.path.join(kept, *note.split("/")), "rb") as f:
                self.assertEqual(f.read(), LIST.replace(b"5\n", b"mine\n"))

        self.both(check)

    def test_without_a_network_the_run_is_finished(self):
        def check(script):
            os.rename(self.hub, self.hub + ".off")
            self.ana.write(PLAN + "assessment.md", b"good\n")
            code, said = self.ends(script)
            self.assertEqual(code, 0, said)
            self.assertIn("not sent yet: the server could not be read", said)
            if script == TODAY:
                self.assertIn("LEFT: not sent yet\n", said)
            self.assertEqual(self.ana.git("status", "--porcelain"), "")
            os.rename(self.hub + ".off", self.hub)
            self.assertEqual(self.ana.save(), ("", "pushed"))
            self.assertEqual(self.there(PLAN + "assessment.md"), b"good\n")

        self.both(check)

    def test_a_file_that_git_refuses_stops_no_other(self):
        """The hook of the memory refuses one file. The run is finished, all else is
        sent, and the last line does not call it complete.
        """
        hook = os.path.join(self.ana.clone, ".git", "hooks", "pre-commit")
        with open(hook, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\n! git diff --cached | grep -q '^+refused'\n")
        os.chmod(hook, 0o755)
        self.ana.write(PLAN + "assessment.md", b"good\n")
        self.ana.write(PLAN + "notes.md", b"refused\n")
        code, said = self.ends(TODAY)
        self.assertEqual(code, 0, said)
        self.assertIn("LEFT: not all of its notes are in git yet", said)
        self.assertIn(PLAN + "notes.md", said)
        self.assertEqual(self.there(PLAN + "assessment.md"), b"good\n")
        self.assertIsNone(self.there(PLAN + "notes.md"))
        self.assertEqual(self.ana.read(PLAN + "notes.md"), b"refused\n")

    def test_the_two_switches(self):
        head, before = self.ana.git("rev-parse", "HEAD"), self.there(PLAN + "plan.md")
        self.ana.write(PLAN + "assessment.md", b"good\n")
        code, said = self.ends(TODAY, AGENTWARE_KB_AUTOCOMMIT="0")
        self.assertEqual((code, self.ana.git("rev-parse", "HEAD")), (0, head), said)
        code, said = self.ends(TODAY, AGENTWARE_KB_PUSH="0")
        self.assertEqual(code, 0, said)
        self.assertIn("LEFT: \n", said)
        self.assertEqual(self.ana.git("status", "--porcelain"), "")
        self.assertIsNone(self.there(PLAN + "assessment.md"))
        self.assertEqual(self.there(PLAN + "plan.md"), before)

    def test_a_run_that_failed_saves_its_fleet_line_and_nothing_else(self):
        def check(script):
            head = self.ana.git("rev-parse", "origin/main")
            self.ana.write(PLAN + "plan.md", "- ✅ **1** a\n- 🟡 **2** half a".encode())
            code, said = self.ends(script, "hit_max_iterations", "commit_fleet_sink_only")
            self.assertEqual(code, 0, said)
            self.assertIn("FLEET: true\n", said)
            name, = self.runs(self.ana)
            self.assertEqual(
                self.ana.git("show", "--name-only", "--format=%s", "HEAD").split("\n\n"),
                ["chore(fleet): terminal hit_max_iterations for pot", name])
            self.assertEqual(self.ana.git("status", "--porcelain"),
                             "M " + PLAN + "plan.md")
            self.assertEqual(self.ana.git("rev-parse", "origin/main"), head)
            self.assertEqual(self.runs(), {})

        self.both(check)

    def test_two_runs_of_one_person_on_two_computers(self):
        """Two files, so nothing meets in a merge, and the report counts both."""
        def check(script):
            for who, outcome in ((self.ana, "hit_max_iterations"),
                                 (self.ben, "post_hook_failure")):
                code, said = self.ends(script, outcome, "commit_fleet_sink_only", who)
                self.assertEqual(code, 0, said)
                self.assertEqual(self.outcomes(self.runs(who)), [[outcome]])
            for who in (self.ana, self.ben):
                self.assertEqual(who.save(), ("", "pushed"))
            self.ana.agentware("kb-git", "pull")
            both = self.runs()
            self.assertEqual(self.outcomes(both),
                             [["hit_max_iterations"], ["post_hook_failure"]])
            for who in (self.ana, self.ben):
                self.assertEqual(self.runs(who), both)
                code, out, err = who.command("fleet", "issues", "--format", "json")
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["n_events"], 2)

        self.both(check)

    def test_a_run_that_stops_before_its_first_ticked_task(self):
        """Its count of ticked tasks was two lines, and the line of the run was lost."""
        self.ana.write(PLAN + "plan.md", "- ⬜ **1** a\n- ⬜ **2** b\n".encode())
        code, said = self.ends(TODAY, "hit_max_iterations", "commit_fleet_sink_only")
        self.assertEqual(code, 0, said)
        self.assertNotIn("syntax error", said)
        (event,), = self.runs(self.ana).values()
        self.assertEqual((event["outcome"], event["tasks_total"], event["tasks_done"],
                          event["promise_status"]),
                         ("hit_max_iterations", 2, 0, "pending"))
        self.assertEqual(self.ana.git("status", "--porcelain"), "M " + PLAN + "plan.md")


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


class TeamsTest(TwoClonesTestCase):
    """`team create` and `team register`, from an empty home and an empty server."""

    def setUp(self):
        super().setUp()
        self.ana, self.ben = (Computer(self, name, self.hub) for name in ("ana", "ben"))

    def team(self, who, *words, code=0):
        """-> what is said. The one variable is all that this computer knows."""
        got, out, err = who.command("team", *words, "--handle", who.name,
                                    AGENTWARE_ORG_ROOT=who.clone)
        self.assertEqual(got, code, out + err)
        return out + err

    def id_of(self, team, who=None):
        name = "teams/%s/.team-id" % team
        return (who.read(name) if who else self.there(name) or b"").decode().strip()

    def rows(self, who=None):
        """The member list of the server, or of a computer -> [(person, team, id)]."""
        name = "teams/registry.json"
        text = who.read(name) if who else self.there(name)
        return sorted((r["user"], r["team"], r["team_id"])
                      for r in json.loads(text)["members"])

    def pull(self, who):
        self.assertEqual(who.command("kb-git", "pull", AGENTWARE_ORG_ROOT=who.clone,
                                     AGENTWARE_TEAM="ops")[0], 0)

    def alike(self):
        """Both have what the server has, and nothing is open."""
        for who in (self.ana, self.ben):
            self.pull(who)
            self.assertEqual(who.git("status", "--porcelain"), "", who.name)
            self.assertEqual(self.rows(who), self.rows(), who.name)

    def test_first_save_in_new_repository(self):
        """S2: the team is the first commit, and the second person finds it."""
        self.assertIn("memfor: saved and sent: teams/ops/MAIN.md", self.team(
            self.ana, "create", "ops"))
        self.assertEqual(self.ana.learn("first"), (
            0, "memfor: saved and sent: teams/ops/learnings/first.md.\n"))
        self.assertRegex(self.id_of("ops"), "^[0-9a-f]{20}$")
        # ben's clone is from before the first commit. The one word brings the team.
        self.assertIn("ben -> ops (registered)", self.team(self.ben, "register", "ops"))
        self.assertIsNotNone(self.ben.read("teams/ops/learnings/first.md"))
        self.assertEqual(self.ben.learn("second"), (
            0, "memfor: saved and sent: teams/ops/learnings/second.md.\n"))
        self.assertEqual(self.rows(), [(n, "ops", self.id_of("ops")) for n in ("ana", "ben")])
        self.alike()

    def test_no_git_name_on_this_computer(self):
        """S3: a home without a git name, or with half of one."""
        for number, text in enumerate(("", "[user]\n\tname = Ana\n",
                                       "[user]\n\temail = a@example.invalid\n")):
            with open(os.path.join(self.ana.home, ".gitconfig"), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertIn("saved and sent", self.team(self.ana, "create", "t%d" % number))
            who = subprocess.run(["git", "log", "-1", "--format=%an %ae", "main"],
                                 cwd=self.hub, stdout=subprocess.PIPE, check=True).stdout
            for word in ("Ana", "a@example.invalid"):
                self.assertEqual(word in text, word.encode() in who, who)

    def test_ids_decide_not_names(self):
        """S17: ops is called core now, and somebody else has a new team ops."""
        self.team(self.ana, "create", "ops")
        self.team(self.ben, "register", "ops")
        self.assertEqual(self.ben.learn("mine")[0], 0)
        old = self.id_of("ops")
        self.ana.agentware("kb-git", "pull")
        self.ana.git("mv", "teams/ops", "teams/core")
        text = self.ana.read("teams/registry.json").replace(b'"ops"', b'"core"').replace(
            b"teams/ops", b"teams/core")
        self.ana.write("teams/registry.json", text)
        self.ana.git("add", "teams/registry.json")
        self.ana.git("commit", "-q", "-m", "ops is core")
        self.ana.git("push", "-q")
        self.ana.write("teams/ops/x", b"")  # what git leaves in the old folder goes
        shutil.rmtree(os.path.join(self.ana.clone, "teams", "ops"))
        self.assertIn("ana -> ops (registered)", self.team(self.ana, "create", "ops"))
        self.assertNotEqual(self.id_of("ops"), old)
        self.assertEqual(self.id_of("core"), old)
        # ben's note was written for the old team. It arrives there.
        self.ben.write("teams/ops/work/p/a.md", b"for the old team\n")
        self.ben.save()
        self.assertEqual(self.there("teams/core/work/p/a.md"), b"for the old team\n")
        self.assertIsNone(self.there("teams/ops/work/p/a.md"))
        self.assertEqual(self.rows(), [
            ("ana", "core", old), ("ana", "ops", self.id_of("ops")), ("ben", "core", old)])

    def test_registry_joined_by_row(self):
        """S18: both write the member list before one knows of the other."""
        self.team(self.ana, "create", "ops")
        self.team(self.ben, "register", "ops")
        away = self.hub + "-away"
        os.rename(self.hub, away)
        for who, name in ((self.ana, "ui"), (self.ben, "infra")):
            self.assertIn("Not sent yet", self.team(who, "create", name))
        os.rename(away, self.hub)
        for who in (self.ana, self.ben):
            self.assertEqual(who.command("kb-git", "push")[0], 0)
        self.assertEqual([row[:2] for row in self.rows()], [
            ("ana", "ops"), ("ana", "ui"), ("ben", "infra"), ("ben", "ops")])
        for name in ("ops", "ui", "infra"):
            self.assertIn(self.id_of(name), [row[2] for row in self.rows()])
        self.alike()

    def test_two_people_make_one_name_at_the_same_moment(self):
        self.team(self.ana, "create", "ops")
        self.pull(self.ben)
        running = [subprocess.Popen(
            [*AGENTWARE, "team", "create", "ui", "--handle", who.name], cwd=who.clone,
            env=dict(who.env, AGENTWARE_ORG_ROOT=who.clone), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for who in (self.ana, self.ben)]
        said = [child.communicate(timeout=120)[0].decode() for child in running]
        codes = [child.returncode for child in running]
        self.assertEqual(sorted(codes), [0, 125], said)
        first, late = ((self.ana, self.ben) if codes[0] == 0 else (self.ben, self.ana))
        self.assertIn("there is already a team ui, made by %s. Choose another name, or ask "
                      "to join it." % first.name, said[codes.index(125)])
        self.assertEqual([row for row in self.rows() if row[1] == "ui"],
                         [(first.name, "ui", self.id_of("ui"))])
        self.assertFalse([f for _, _, files in os.walk(os.path.join(late.home, ".memfor"))
                          for f in files if f in ("MAIN.md", "registry.json")])
        self.alike()
        self.assertEqual(self.id_of("ui", late), self.id_of("ui", first))
        # He asks to join it.
        self.assertIn("registered", self.team(late, "register", "ui"))

    def test_a_copy_of_a_folder_gets_its_own_id(self):
        self.team(self.ana, "create", "ops")
        self.assertEqual(self.ana.learn("first")[0], 0)
        self.team(self.ben, "register", "ops")
        old, teams = self.id_of("ops"), os.path.join(self.ana.clone, "teams")
        shutil.copytree(os.path.join(teams, "ops"), os.path.join(teams, "copy"))
        # The copy is on the server, with the id of the other one, and ben has both.
        self.ana.write("teams/copy/work/p/a.md", b"a\n")
        self.lead(self.ana, "copy")
        self.ana.save()
        self.ben.agentware("kb-git", "pull")
        self.assertEqual(self.id_of("copy", self.ben), old)
        self.team(self.ana, "register", "copy", "--new-id")
        self.assertEqual(self.id_of("ops"), old)
        self.assertNotIn(self.id_of("copy"), (old, ""))
        self.ben.write("teams/copy/work/p/b.md", b"b\n")
        self.ben.write("teams/ops/work/p/c.md", b"c\n")
        self.lead(self.ben, "copy")
        self.ben.save()
        self.lead(self.ben, "ops")
        self.ben.save()
        for name in ("copy/work/p/a.md", "copy/work/p/b.md", "ops/work/p/c.md",
                     "ops/learnings/first.md", "copy/learnings/first.md"):
            self.assertIsNotNone(self.there("teams/" + name), name)
        self.assertEqual(self.id_of("copy", self.ben), self.id_of("copy"))
        self.alike()


class NightTest(LedTestCase):
    """The real `dream`, while two people write in one memory."""

    LINES = "teams/ops/work/list.md"

    def further(self):
        self.ana.write(self.LINES, LIST)
        self.assertEqual(self.ana.save(), ("", "pushed"))
        self.ben.git("pull", "-q", "--ff-only")

    def night(self):
        """-> {name of the step: its result}."""
        _code, out, said = self.ana.command(
            "dream", "--force", "--steps", "1,a,f", "--format", "json",
            AGENTWARE_KNOWLEDGE_DIR=os.path.join(self.ana.clone, "teams", "ops"))
        self.assertIn("{", out, said)
        return {step["step"]: step for step in json.loads(out)["steps"]}

    def aside(self):
        """What lies on ana's shelf under the name of the note."""
        found = []
        for folder, _dirs, files in os.walk(os.path.join(self.ana.home, ".memfor")):
            for name in files:
                if name == "list.md":
                    with open(os.path.join(folder, name), "rb") as f:
                        found.append(f.read())
        return found

    def test_the_same_line_twice_leaves_one_text_on_the_shelf(self):
        mine = LIST.replace(b"5\n", b"mine\n")
        his = LIST.replace(b"5\n", b"his\n")
        self.ana.write(self.LINES, mine)
        self.ana.git("commit", "-q", "-am", "mine")
        self.ben.write(self.LINES, his)
        self.ben.git("commit", "-q", "-am", "his")
        self.ben.git("push", "-q")
        steps = self.night()
        self.assertEqual([s["status"] for s in steps.values()], ["ok"] * 3, steps)
        self.assertIn("Their line stands", " ".join(steps["1"]["said"]))
        self.night()
        self.assertEqual((self.ana.read(self.LINES), self.aside()), (his, [mine]))
        self.assertFalse(os.path.exists(os.path.join(self.ana.clone, ".git",
                                                     "rebase-merge")))


if __name__ == "__main__":
    unittest.main()
