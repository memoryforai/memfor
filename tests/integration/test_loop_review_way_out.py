"""After the review step stopped a run, the way out that it names works when typed.

Whole runs of `./agentware.sh` in a copy of the engine with a repository of its own. The
stand-in agent changes a package file in the run, so nothing can be known before the first
task, and it writes down whether each reviewer got the changed line.
"""
import os
import re
import shutil
import subprocess
import unittest

try:
    from tests._clean_checkout import git, git_env
    from tests._fixtures import REPO_ROOT
    from tests.integration import test_loop_selfheal_gate as gate
except ImportError:  # discover -s tests puts tests/ on sys.path
    from _clean_checkout import git, git_env
    from _fixtures import REPO_ROOT
    from integration import test_loop_selfheal_gate as gate

PACKAGE = ("scripts", "steering", ".claude", "catalog", "AGENTS.md", "CLAUDE.md",
           "agentware.sh")
LINE = "# the changed line"

# In front of the stand-in agent of the self-heal tests, which answers the rest.
AGENT = r"""#!/usr/bin/env bash
prompt="${!#}"; head="${prompt%%<<<*}"
if grep -q "dimension reviewer" <<< "$head"; then
  if grep -q "^+$LINE" <<< "$prompt"; then echo saw; else echo blind; fi >> "$SEEN"
elif grep -q "find the next task marked" <<< "$prompt"; then
  grep -q "$LINE" scripts/loop/usage.sh || echo "$LINE" >> scripts/loop/usage.sh
fi
""" + gate.FAKE_CLI.split("\n", 1)[1]


class WayOutTest(unittest.TestCase):
    def setUp(self):
        gate.SelfHealGateLoopTest.setUp(self)
        with open(self.fake_cli, "w", encoding="utf-8", newline="\n") as f:
            f.write(AGENT)
        self.engine = os.path.join(self.tmp, "engine")
        os.makedirs(self.engine)
        for name in PACKAGE:
            source, target = (os.path.join(r, name) for r in (REPO_ROOT, self.engine))
            if os.path.isdir(source):
                shutil.copytree(source, target, symlinks=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy(source, target)
        git(self.engine, "init", "-q")
        git(self.engine, "add", "-A")
        git(self.engine, "commit", "-q", "--no-gpg-sign", "-m", "seed")
        self.seen = os.path.join(self.tmp, "seen")
        self.env = dict(
            {k: v for k, v in gate.SelfHealGateLoopTest._env(self).items()
             if not k.startswith(("GIT_", "AGENTWARE_REVIEW_"))},
            FAKE_CLEAN="1", SEEN=self.seen, LINE=LINE,
            **{k: v for k, v in git_env().items() if k.startswith("GIT_")})

    def _type(self, line, **env):
        done = subprocess.run(
            ["bash", "-c", line], cwd=self.engine, env=dict(self.env, **env),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=300)
        reviewers = []
        if os.path.exists(self.seen):
            with open(self.seen, encoding="utf-8") as f:
                reviewers = f.read().split()
        with open(self.plan, encoding="utf-8") as f:
            finished = re.search(r"(?m)^> .*Status:.*\bdone\b", f.read()) is not None
        return done.returncode, done.stdout, reviewers, finished

    def test_the_named_way_out_of_a_hiding_range_ends_in_a_review(self):
        hiding = {"AGENTWARE_REVIEW_DIFF_RANGE": "HEAD..HEAD"}
        code, out, reviewers, finished = self._type(
            "./agentware.sh " + gate.FEATURE, **hiding)
        self.assertEqual((code, reviewers, finished), (1, [], False), out)
        self.assertIn("scripts/loop/usage.sh", out)
        unset = re.search(r"Type '(unset [A-Z_]+)'", out)
        again = re.search(r"(?m)^To review again, type: (.*)$", out)
        self.assertTrue(unset and again, out)
        code, out, reviewers, finished = self._type(
            "%s; %s" % (unset.group(1), again.group(1)), **hiding)
        self.assertEqual((code, reviewers, finished), (0, ["saw"] * 5, True), out)

    def test_a_plan_without_a_plain_number_names_the_file(self):
        # `plan set-status` takes 3 and not 3.2, so that command would not work.
        for last, words in (("3", "plan set-status %s 3 todo &&" % gate.FEATURE),
                            ("3.2", "in %s/plan.md back into" % self.docs)):
            with self.subTest(last=last):
                with open(self.plan, "w", encoding="utf-8", newline="\n") as f:
                    f.write("- ✅ **1** one\n- ✅ **%s** last\n" % last)
                _, out, _, _ = self._type(
                    "source scripts/loop/markers.sh; way_to_review_again",
                    DOCS_DIR=self.docs, FEATURE=gate.FEATURE)
                self.assertIn(words, out)


if __name__ == "__main__":
    unittest.main()
