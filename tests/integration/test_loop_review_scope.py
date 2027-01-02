"""The review gate looks at every changed package file, whatever its variables say.

`AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE` could take a changed package file off the list
that starts the gate, and `AGENTWARE_REVIEW_DIFF_RANGE` could hand the reviewers an
empty text or an older version of the file. Both ended in a run that went on as if it
had been reviewed.

Each test makes a small repository with the shipped `scripts/loop/review.sh` and a
stand-in `scripts/agentware`, which writes down the diff a reviewer would get. No
agent is started.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

try:
    from tests._clean_checkout import clean_checkout_env, git, git_env
    from tests._fixtures import REPO_ROOT
except ImportError:  # discover -s tests puts tests/ on sys.path
    from _clean_checkout import clean_checkout_env, git, git_env
    from _fixtures import REPO_ROOT

TOOL = "scripts/tool.sh"
OTHER = "scripts/other.sh"

# The text a reviewer gets, from the shipped function itself.
RESOLVE = """import os, sys
sys.path.insert(0, os.environ["ENGINE_SCRIPTS"])
from agentware_lib.ops.reviewaudit import _review_resolve_diff
text = _review_resolve_diff(sys.argv[1], cwd=os.getcwd())
if text is None:
    sys.exit(3)
sys.stdout.buffer.write(text.encode("utf-8"))
"""

# Answers like cmd_review: the diff of the range, exit 3 when git cannot resolve it, and
# exit 2 for a range that argparse takes for an option (a dash, and no space in it).
STAND_IN = r"""#!/usr/bin/env bash
verb="$1"; range=""
while (( $# )); do [[ "$1" == --diff-range ]] && range="$2"; shift; done
case "$verb" in
  review)
    if [[ -z "$range" ]]; then echo skip >> ../skip-calls; exit 0; fi
    if [[ "$range" == -* && "$range" != *" "* ]]; then exit 2; fi
    echo "$range" >> ../review-calls
    if [[ -n "${CRASH:-}" ]]; then exit 1; fi
    if [[ -n "${ANSWER:-}" ]]; then printf '%s' "$ANSWER"; exit 1; fi
    if ! "$PYTHON" -c "$RESOLVE" "$range" >> ../seen; then
      echo "review: cannot resolve --diff-range '$range' (git failed)" >&2
      exit 3
    fi
    if [[ -n "${COMMIT:-}" ]]; then
      git -c user.name=t -c user.email=t@example.com commit -qam middle
    fi ;;
esac
exit 0
"""

DRIVER = r"""set -euo pipefail
log() { printf '%s\n' "$*"; }
INITIALIZED=true KDIR=../kb FEATURE=f DOCS_DIR=../kb/work/f STATE_DIR=../state
LOOP_ITERATIONS_USED=1
source scripts/loop/review.sh
emit_review_report() { printf '%s' "$1" > ../outcome; }
if run_selfheal_review; then echo GOES-ON; else echo STOPS; fi
"""


@unittest.skipUnless(shutil.which("bash"), "bash is required to run the review gate")
@unittest.skipUnless(shutil.which("git"), "git is required to find the changed files")
class ReviewScopeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agentware-review-scope-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        for folder in ("repo/scripts/loop", "kb/work/f", "state"):
            os.makedirs(os.path.join(self.tmp, *folder.split("/")))
        shutil.copy(os.path.join(REPO_ROOT, "scripts", "loop", "review.sh"),
                    os.path.join(self.repo, "scripts", "loop", "review.sh"))
        self._write("scripts/agentware", STAND_IN)
        os.chmod(os.path.join(self.repo, "scripts", "agentware"), 0o755)
        self._write("../kb/work/f/plan.md", "# Plan\n")
        self._write(TOOL, "echo first\n")
        self._write(OTHER, "echo first\n")
        self._write("README.md", "first\n")
        git(self.repo, "init", "-q")
        self._commit("first")

    def _write(self, name, text):
        path = os.path.join(self.repo, *name.split("/"))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def _commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--no-gpg-sign", "-m", message)

    def _read(self, name):
        path = os.path.join(self.tmp, name)
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def _run(self, **settings):
        """Run the gate once. Returns (goes on?, its log, what a reviewer saw)."""
        for name in ("seen", "review-calls", "skip-calls", "outcome"):
            path = os.path.join(self.tmp, name)
            if os.path.exists(path):
                os.remove(path)
        env = {k: v for k, v in git_env().items() if not k.startswith("AGENTWARE_")}
        env.update({"PYTHON": sys.executable, "RESOLVE": RESOLVE,
                    "ENGINE_SCRIPTS": os.path.join(REPO_ROOT, "scripts")})
        env.update(settings)
        proc = subprocess.run(["bash", "-c", DRIVER], cwd=self.repo, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding="utf-8", timeout=120)
        verdict = proc.stdout.strip().splitlines()[-1:]
        self.assertIn(verdict, (["GOES-ON"], ["STOPS"]), proc.stdout)
        return verdict == ["GOES-ON"], proc.stdout, self._read("seen")

    def _assert_reviewed(self, text, **settings):
        goes_on, out, seen = self._run(**settings)
        self.assertIn(text, seen, "no reviewer saw the change:\n%s" % out)
        self.assertTrue(goes_on, out)

    def _assert_stops(self, name, unseen_text, **settings):
        goes_on, out, seen = self._run(**settings)
        self.assertFalse(
            goes_on, "the run goes on, and %s:\n%s" % (
                "no reviewer saw the change" if unseen_text not in seen
                else "it should have stopped", out))
        self.assertIn(name, out)
        self.assertEqual(self._read("outcome"), "blocked-diff-incomplete", out)
        self.assertEqual(self._read("review-calls"), "",
                         "no reviewer is started for an incomplete text")
        return out

    # ---- which files start the gate ----

    def test_the_file_list_cannot_talk_the_gate_out_of_a_review(self):
        self._write(TOOL, "echo changed\n")
        self._assert_reviewed("+echo changed",
                              AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE="README.md")

    def test_the_file_list_can_still_ask_for_a_review(self):
        goes_on, out, seen = self._run(
            AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE="scripts/agentware")
        self.assertTrue(goes_on, out)
        self.assertEqual(seen, "", "nothing is changed here, so there is no text")
        self.assertEqual(self._read("review-calls"), "HEAD\n", out)

    def test_a_long_file_list_starts_the_review_like_a_short_one(self):
        # The name that counts stands first. A search that ends at its first find and
        # reads from a pipe leaves the writer behind with the rest of the list, and
        # under `pipefail` that reads as "nothing found". More than a pipe holds.
        names = "\n".join(["scripts/agentware"] + ["docs/%090d.md" % i
                                                  for i in range(900)])
        goes_on, out, _ = self._run(AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE=names)
        self.assertTrue(goes_on, out)
        self.assertNotIn("adversarial-review gate skipped", out)
        self.assertEqual(self._read("review-calls"), "HEAD\n", out)

    def test_without_a_package_change_the_gate_is_skipped(self):
        self._write("README.md", "changed\n")
        goes_on, out, _ = self._run()
        self.assertTrue(goes_on, out)
        self.assertIn("adversarial-review gate skipped", out)
        self.assertEqual(self._read("review-calls"), "", out)

    # ---- what the reviewers get to see ----

    def test_an_empty_range_stops_the_run_and_names_the_file(self):
        self._write(TOOL, "echo changed\n")
        self._assert_stops(TOOL, "+echo changed",
                           AGENTWARE_REVIEW_DIFF_RANGE="HEAD..HEAD")

    def test_the_default_range_is_reviewed(self):
        self._write(TOOL, "echo changed\n")
        self._assert_reviewed("+echo changed")
        self._assert_reviewed("+echo changed", AGENTWARE_REVIEW_DIFF_RANGE="HEAD")

    def test_a_staged_new_file_is_reviewed(self):
        self._write("scripts/new.sh", "echo new\n")
        git(self.repo, "add", "scripts/new.sh")
        self._assert_reviewed("+echo new")

    def test_an_unknown_range_keeps_its_own_message(self):
        self._write(TOOL, "echo changed\n")
        goes_on, out, _ = self._run(
            AGENTWARE_REVIEW_DIFF_RANGE="deadbeef123456..HEAD")
        self.assertFalse(goes_on, out)
        self.assertIn("the DIFF SOURCE failed", out)
        self.assertEqual(self._read("outcome"), "blocked-audit-incomplete", out)

    def test_the_recorded_skip_still_lets_the_run_go_on(self):
        self._write(TOOL, "echo changed\n")
        goes_on, out, _ = self._run(AGENTWARE_SKIP_ADVERSARIAL_REVIEW="1",
                                    AGENTWARE_REVIEW_DIFF_RANGE="HEAD..HEAD")
        self.assertTrue(goes_on, out)
        self.assertEqual(self._read("skip-calls"), "skip\n",
                         "the skip must be recorded:\n%s" % out)

    def test_a_range_that_shows_an_older_edit_stops_the_run(self):
        self._write(TOOL, "echo older edit\n")
        self._commit("older edit")
        self._write(TOOL, "echo older edit\necho newer edit\n")
        for diff_range in ("HEAD~1..HEAD", "HEAD~1...HEAD", "HEAD^!", "--cached"):
            with self.subTest(diff_range=diff_range):
                self._assert_stops(TOOL, "+echo newer edit",
                                   AGENTWARE_REVIEW_DIFF_RANGE=diff_range)

    def test_a_file_name_in_place_of_a_range_stops_the_run(self):
        # `git diff README.md` is valid: it compares that one file and shows nothing
        # of the package change. With `--` behind it git reads a revision and fails,
        # so the gate has to ask exactly what the reviewers ask.
        self._write(TOOL, "echo changed\n")
        for name in ("README.md", ":(exclude)scripts"):
            with self.subTest(diff_range=name):
                self._assert_stops(TOOL, "+echo changed",
                                   AGENTWARE_REVIEW_DIFF_RANGE=name)

    def test_an_option_in_place_of_a_range_stops_the_run(self):
        # The command takes `-sSa b` for a value because of the space, and git shows
        # nothing for it. The others it refuses, but only by accident.
        self._write(TOOL, "echo changed\n")
        for name in ("-sSa b", "-s", "--check", "--name-status", "--shortstat"):
            with self.subTest(diff_range=name):
                self._assert_stops(TOOL, "+echo changed",
                                   AGENTWARE_REVIEW_DIFF_RANGE=name)

    def test_one_commit_of_any_kind_is_reviewed(self):
        # Each is ONE commit: the reviewers get the edits since HEAD as well, so the
        # change is seen whatever the commit holds. The stash holds most of it already.
        git(self.repo, "checkout", "-q", "-b", "upstream")
        self._write("README.md", "news\n")
        self._commit("news")
        git(self.repo, "tag", "-a", "-m", "a tag", "v1")
        git(self.repo, "checkout", "-q", "-")
        self._write(TOOL, "echo first\necho hidden\n")
        git(self.repo, "stash", "-q")
        self._write(TOOL, "echo first\necho hidden\necho last\n")
        for name in ("upstream", "v1", "stash@{0}", "HEAD",
                     git(self.repo, "rev-parse", "HEAD").strip()):
            with self.subTest(diff_range=name):
                self._assert_reviewed("+echo hidden\n+echo last",
                                      AGENTWARE_REVIEW_DIFF_RANGE=name)

    def test_a_commit_in_the_middle_is_noticed_beside_the_branch_too(self):
        # `upstream` still differs after that commit, so its own list says nothing.
        git(self.repo, "checkout", "-q", "-b", "upstream")
        self._write("README.md", "news\n")
        self._commit("news")
        git(self.repo, "checkout", "-q", "-")
        self._write(TOOL, "echo changed\n")
        goes_on, out, _ = self._run(COMMIT="1", AGENTWARE_REVIEW_DIFF_RANGE="upstream")
        self.assertFalse(goes_on, out)
        self.assertEqual(self._read("outcome"), "blocked-diff-vanished", out)

    def test_what_is_not_one_commit_stops_the_run(self):
        self._write(TOOL, "echo changed\n")
        for name in ("^HEAD", "HEAD^{tree}", "HEAD.."):
            with self.subTest(diff_range=name):
                out = self._assert_stops(TOOL, "+echo changed",
                                         AGENTWARE_REVIEW_DIFF_RANGE=name)
                self.assertIn("not ONE commit", out)

    def test_each_kind_of_package_file_is_seen(self):
        for name in ("AGENTS.md", "CLAUDE.md", "agentware.sh", ".claude/rule.md",
                     "steering/rule.md", "scripts/deep/tool.py"):
            with self.subTest(name=name):
                os.makedirs(os.path.dirname(os.path.join(self.repo, name)),
                            exist_ok=True)
                self._write(name, "new text\n")
                git(self.repo, "add", name)
                self._assert_reviewed("+new text")
                self._assert_stops(name, "+new text",
                                   AGENTWARE_REVIEW_DIFF_RANGE="HEAD..HEAD")
                self._commit(name)

    def test_a_package_file_behind_another_changed_file_is_seen(self):
        self._write("README.md", "changed\n")          # comes before scripts/ in the list
        self._write(TOOL, "echo changed\n")
        self._assert_reviewed("+echo changed")
        out = self._assert_stops(TOOL, "+echo changed",
                                 AGENTWARE_REVIEW_DIFF_RANGE="HEAD..HEAD")
        self.assertNotIn("README.md", out)

    def test_a_commit_in_the_middle_of_a_round_stops_the_run(self):
        self._write(TOOL, "echo changed\n")
        goes_on, out, _ = self._run(COMMIT="1")
        self.assertFalse(goes_on, out)
        self.assertEqual(self._read("outcome"), "blocked-diff-vanished", out)

    def test_a_review_that_crashes_stops_the_run(self):
        # Exit 1 means "findings" only together with the findings. The repair step has
        # nothing to do for an empty file and calls that a success.
        self._write(TOOL, "echo changed\n")
        goes_on, out, _ = self._run(CRASH="1")
        self.assertFalse(goes_on, out)
        self.assertEqual(self._read("outcome"), "blocked-audit-incomplete", out)

    def test_the_release_check_starts_for_the_same_files(self):
        lists = []
        for name in ("review.sh", "hooks.sh"):
            with open(os.path.join(REPO_ROOT, "scripts", "loop", name),
                      encoding="utf-8") as f:
                lists.append(set(re.findall(r"\((AGENTS\\\.md\|[^)]*)\)", f.read())))
        self.assertEqual(len(lists[0]), 1)
        self.assertEqual(lists[0], lists[1])

    def test_a_loop_test_does_not_depend_on_the_callers_review_variables(self):
        env = clean_checkout_env(os.path.join(self.tmp))
        for name in ("AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE",
                     "AGENTWARE_REVIEW_DIFF_RANGE",
                     "AGENTWARE_SKIP_ADVERSARIAL_REVIEW"):
            self.assertEqual(env.get(name), "", name)

    def test_a_cut_off_list_of_findings_stops_the_run(self):
        self._write(TOOL, "echo changed\n")
        whole = '{\n  "findings": [],\n  "confirmed_blocking": 2,\n  "malformed": 0\n}\n'
        for answer, goes_on in ((whole, True), (whole[:20], False),
                                (whole.replace("2", "0"), False)):
            with self.subTest(answer=answer):
                went_on, out, _ = self._run(ANSWER=answer)
                self.assertEqual(went_on, goes_on, out)

    def test_a_file_called_head_does_not_hide_the_change(self):
        self._write("HEAD", "a file\n")
        self._commit("odd name")
        self._write(TOOL, "echo changed\n")
        self._assert_stops(TOOL, "+echo changed",
                           AGENTWARE_REVIEW_DIFF_RANGE="HEAD..HEAD")

    def test_the_way_out_of_a_vanished_change_is_reviewed(self):
        self._write(TOOL, "echo changed\n")
        _, out, _ = self._run(COMMIT="1")
        names = [n for n in ("AGENTWARE_REVIEW_DIFF_RANGE",
                             "AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE") if n in out]
        self.assertEqual(len(names), 2, out)
        self._assert_reviewed("+echo changed", AGENTWARE_REVIEW_DIFF_RANGE="HEAD~1",
                              AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE=TOOL)

    def test_the_rounds_of_an_earlier_run_are_not_reported_again(self):
        self._write(TOOL, "echo changed\n")
        self._write("../state/adversarial-review-round-1.json", '{"findings": []}\n')
        self._assert_stops(TOOL, "+echo changed",
                           AGENTWARE_REVIEW_DIFF_RANGE="HEAD..HEAD")
        self.assertEqual(self._read("state/adversarial-review-round-1.json"), "")

    def test_one_older_revision_shows_both_edits(self):
        self._write(TOOL, "echo older edit\n")
        self._commit("older edit")
        self._write(TOOL, "echo older edit\necho newer edit\n")
        self._assert_reviewed("+echo older edit\n+echo newer edit",
                              AGENTWARE_REVIEW_DIFF_RANGE="HEAD~1")

    def test_an_older_commit_shows_a_file_that_is_back_at_its_content(self):
        # `scripts/tool.sh` is back at its first content, so a comparison with the
        # first commit alone shows the other file only.
        self._write(TOOL, "echo second\n")
        self._commit("second")
        self._write(TOOL, "echo first\n")
        self._write(OTHER, "echo changed\n")
        for text in ("-echo second\n+echo first", "+echo changed"):
            self._assert_reviewed(text, AGENTWARE_REVIEW_DIFF_RANGE="HEAD~1")

    def test_a_crash_is_not_blamed_on_the_agents(self):
        self._write(TOOL, "echo changed\n")
        _, out, _ = self._run(CRASH="1")
        self.assertIn("the review command itself FAILED (exit 1)", out)
        self.assertNotIn("agent runtime unreachable", out)

    def test_a_change_outside_the_package_does_not_stop_the_run(self):
        self._write(TOOL, "echo changed\n")
        self._commit("committed package change")
        self._write("README.md", "changed\n")
        self._assert_reviewed(
            "+echo changed", AGENTWARE_REVIEW_DIFF_RANGE="HEAD~1..HEAD",
            AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE=TOOL)


if __name__ == "__main__":
    unittest.main()
