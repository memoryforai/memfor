"""What memfor itself brings into a memory from outside, and who has chosen it.

A new file in memfor's own folders goes to everybody by itself (test_own_places.py). So
memfor may put nothing there that nobody has chosen: chats, transcripts, logs, other
folders, projects, the network. ROWS has every command, step of the night and step of the
loop that brings such text in. For the rows with a test, a word that stands only outside is
in no commit before somebody has chosen it, and in one afterwards.

Run: python3 -m unittest tests.integration.test_outside_text -v
"""

import collections
import json
import os
import subprocess
import unittest

from tests.integration._two_clones_support import LedTestCase

#: what: the command or step. text: from where. goes: where it lies in the memory.
#: chosen: who has chosen it, or why nobody has to. test: what proves it.
Row = collections.namedtuple("Row", "what text goes chosen test")
STAYS = "logs/, which never leaves this computer"

ROWS = (
    # --- nobody has chosen it: it stays here
    Row("hooks log-prompt, log-stop, log-subagent, log-tool", "chats, transcripts, answers "
        "of tools", STAYS, "nobody", "test_night_keeps_chats"),
    Row("prefer scan-queue, night step m", "what was typed in chats", STAYS, "nobody",
        "test_night_keeps_chats"),
    Row("night step g (prefer-classify)", "what was typed in chats", "work/auto/ has the "
        "number of the entry; the words stay in logs/", "nobody", "test_night_keeps_chats"),
    Row("ingest, without --commit", "files of a folder, issues of an export", STAYS,
        "nobody yet", "test_ingest_files, test_ingest_issues"),
    Row("plan new --auto, checkup, night steps", "the path of the memory", "nowhere",
        "nobody", "test_the_path_of_the_home_folder"),
    Row("checkup, dream: reports and journals", "the output of tests, numbers", STAYS,
        "nobody", ""),
    Row("loop: live stream, answers of the review", "what the agents say", "work/<plan>/"
        ".loop/, which stays here", "nobody", ""),
    # --- somebody has chosen it: it goes
    Row("ingest --commit [--only]", "files of a folder, issues of an export", "learnings/",
        "who types --commit, after the preview; what git ignores there never goes",
        "test_ingest_files, test_ingest_issues"),
    Row("skill add --source", "a folder", "skills/", "who names the folder; what git "
        "ignores there stays and is named",
        "test_a_skill_from_a_folder, test_a_folder_whose_git_is_not_there"),
    Row("skill promote", "a folder of the memory gets another place", "skills/", "who types it; "
        "what git ignores in the old place stays there and is named",
        "test_a_proposal_becomes_a_skill"),
    Row("skill add <name>, init, templates refresh", "memfor's own files", "skills/, "
        "templates/", "they are public", ""),
    Row("learn, decide, skill propose, plan new --context", "the text of the command",
        "learnings/, decisions/, skills-proposed/, work/", "who types it", ""),
    Row("prefer capture --from-workorder", "one sentence of a chat", "learnings/",
        "a person, with `prefer approve` of just this entry", ""),
    Row("loop: worklog, assessment; skills that say `write it into the worklog`",
        "what an agent has done, in its words", "work/<plan>/", "who starts the loop", ""),
    Row("loop: review-report", "findings on memfor's own code, in the words of the "
        "reviewing agent", "work/<plan>/, work/auto/", "who changes memfor with a loop", ""),
    Row("plan claim, fleet-emit", "handle and computer, so that no two run one plan",
        "work/<plan>/plan.md, fleet/", "who starts the loop", ""),
    Row("eval --record, night step d", "commit and title of memfor's own checkout",
        "benchmarks/", "they are public", ""),
    Row("interview (skill)", "the person's own answers", "interview-log/, which waits for "
        "a `git add`", "the person", ""),
)

SKILL = ("---\nname: demo-steps\ndescription: \"Shows the steps. Use when somebody asks "
         "for the steps.\"\n---\n\n# Steps\n\n1. One step.\n")


WHY = ("left out, because git ignores it there, it is hidden, or it may hold a key or a "
       "password: ")


class OutsideTextTest(LedTestCase):

    def outside(self, name, text):
        path = os.path.join(self.tmp, "outside", *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def project(self):
        """A folder with a git of its own, which ignores private/ and .env."""
        root = os.path.join(self.tmp, "outside")
        self.outside(".gitignore", "private/\n.env\n")
        subprocess.run(["git", "init", "-q", root], check=True)
        return root

    def sent(self):
        """All that the server has ever got, after one more ordinary save."""
        self.assertEqual(self.ana.learn("after-%d" % len(self._outcomes()))[0], 0)
        said = self.ana.run("git", "--git-dir", self.hub, "log", "-p", "-m", "--root",
                            "--text", "--name-only", "--format=%B", "--all")
        return said + self.ana.run("git", "--git-dir", self.hub, "log", "-p", "-m",
                                   "--root", "--text", "--format=%B", "--all")

    def _outcomes(self):
        folder = os.path.join(self.ana.clone, "teams", "ops", "learnings")
        return os.listdir(folder)

    def ingests(self, *more):
        code, said, err = self.ana.command("ingest", *more)
        self.assertEqual(code, 0, err)
        return said

    def test_each_row_with_a_test_has_one(self):
        for row in ROWS:
            for name in filter(None, row.test.split(", ")):
                there = (hasattr(self, name)
                         or os.path.exists(os.path.join(os.path.dirname(__file__), name + ".py")))
                self.assertTrue(there, name)
            self.assertTrue(row.chosen and row.goes, row.what)

    def test_ingest_files(self):
        root = self.project()
        self.outside("a.md", "# Chosen\n\nA sentence about zebracorn.\n")
        self.outside("b.md", "# Other\n\nA sentence about quokkafish.\n")
        self.outside("private/c.md", "# Secret\n\nA sentence about marmotbird.\n")
        said = self.ingests("--source", "docs", "--path", root)
        self.assertIn("rejected private/c.md: git ignores it there", said)
        sent = self.sent()
        for word in ("zebracorn", "quokkafish", "marmotbird"):
            self.assertNotIn(word, sent)
        self.assertIn(b"quokkafish", self.ana.read(
            "teams/ops/logs/ingest-docs/previews/other.md"))
        self.ingests("--source", "docs", "--path", root, "--only", "chosen", "--commit")
        sent = self.sent()
        self.assertIn("zebracorn", sent)
        self.assertNotIn("quokkafish", sent)
        self.ingests("--source", "docs", "--path", root, "--commit")
        sent = self.sent()
        self.assertIn("quokkafish", sent)
        self.assertNotIn("marmotbird", sent)

    def test_ingest_issues(self):
        path = self.outside("issues.json", json.dumps([
            dict(number=1, title="Issue one", body="about zebracorn"),
            dict(number=2, title="Issue two", body="about quokkafish")]))
        self.ingests("--source", "github-issues", "--path", path)
        sent = self.sent()
        self.assertNotIn("zebracorn", sent)
        self.assertNotIn("quokkafish", sent)
        self.ingests("--source", "github-issues", "--path", path, "--only", "issue-one",
                     "--commit")
        sent = self.sent()
        self.assertIn("zebracorn", sent)
        self.assertNotIn("quokkafish", sent)

    def test_the_preview_of_an_older_memfor(self):
        """It lay in work/, which goes to everybody."""
        for name in ("candidates.jsonl", "previews/a.md"):
            self.ana.write("teams/ops/work/ingest-docs/" + name, b"zebracorn\n")
        self.outside("a.md", "# A\n\nwords\n")
        self.ingests("--source", "docs", "--path", os.path.join(self.tmp, "outside"))
        self.assertNotIn("zebracorn", self.sent())

    def test_a_skill_from_a_folder(self):
        self.project()
        source = os.path.dirname(self.outside("demo-steps/SKILL.md", SKILL))
        self.outside("demo-steps/.env", "HOST=zebracorn\n")
        self.outside("demo-steps/steps/more.md", "quokkafish\n")
        code, said, err = self.ana.command(
            "skill", "add", "demo-steps", "--source", source, "--allow-external")
        self.assertEqual(code, 0, err)
        self.assertIn(WHY + ".env", said)
        sent = self.sent()
        self.assertIn("quokkafish", sent)
        self.assertNotIn("zebracorn", sent)

    def test_a_proposal_becomes_a_skill(self):
        """A line can name the old place only: in the new one the file would go."""
        old = "teams/ops/skills-proposed/demo-steps/"
        self.ana.write(old + "SKILL.md", SKILL.encode())
        self.ana.write(old + "steps/more.md", b"quokkafish\n")
        self.ana.write(old + "pay.md", b"zebracorn\n")
        with open(os.path.join(self.ana.clone, ".gitignore"), "ab") as f:
            f.write(("/%spay.md\n" % old).encode())
        code, _said, err = self.ana.command(
            "skill", "promote", "demo-steps", "--reviewed-by", "ana")
        self.assertEqual(code, 0, err)
        self.assertIn("stay in skills-proposed/demo-steps/", err)
        self.assertIn(": pay.md", err)
        self.assertEqual(self.ana.read(old + "pay.md"), b"zebracorn\n")
        sent = self.sent()
        self.assertIn("teams/ops/skills/demo-steps/steps/more.md", sent)
        self.assertNotIn("zebracorn", sent)

    def test_a_folder_whose_git_is_not_there(self):
        """A copied worktree: its `.git` points nowhere, and its ignore list still counts."""
        there = self.outside("copy/.git", "gitdir: ../nowhere\n")
        self.outside("copy/.gitignore", "pay.md\n")
        self.outside("copy/docs/a.md", "# Chosen\n\nquokkafish\n")
        self.outside("copy/docs/pay.md", "# Pay\n\nzebracorn\n")
        self.outside("copy/demo-steps/SKILL.md", SKILL)
        source = os.path.dirname(self.outside("copy/demo-steps/pay.md", "zebracorn\n"))
        docs = ("--source", "docs", "--path", os.path.join(os.path.dirname(there), "docs"))
        skill = ("skill", "add", "demo-steps", "--source", source, "--allow-external")
        self.assertIn("rejected pay.md: git ignores it there", self.ingests(*docs, "--commit"))
        self.outside("copy/.git", "nothing that git can read\n")
        for words in (("ingest", *docs, "--commit"), skill):
            code, _said, err = self.ana.command(*words)
            self.assertNotEqual(code, 0)
            self.assertIn("git does not say what it ignores in", err)
            self.assertNotIn("Traceback", err)
        self.assertFalse(os.path.exists(
            os.path.join(self.ana.clone, "teams", "ops", "skills", "demo-steps")))
        self.outside("copy/.git", "gitdir: ../nowhere\n")
        code, said, err = self.ana.command(*skill)
        self.assertEqual(code, 0, err)
        self.assertIn(WHY + "pay.md", said)
        sent = self.sent()
        self.assertIn("quokkafish", sent)
        self.assertNotIn("zebracorn", sent)

    def test_the_path_of_the_home_folder(self):
        code, _said, err = self.ana.command(
            "plan", "new", "look-at-it", "--title", "Look", "--auto", "--generated-by",
            "checkup", "--trigger", "slow", "--evidence", "logs/x")
        self.assertEqual(code, 0, err)
        sent = self.sent()
        self.assertIn("Look", sent)
        self.assertNotIn(self.ana.home, sent)
        self.assertIn("- ~/my notes/", sent, "the loop still finds the folder")
        [plan] = [name for name in self.ana.git("ls-files", "-z").split("\0")
                  if name.endswith("look-at-it/plan.md")]
        code, dirs, err = self.ana.command("plan", "target-dirs", "--path",
                                           os.path.join(self.ana.clone, plan))
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isdir(dirs.strip()), dirs)


if __name__ == "__main__":
    unittest.main()
