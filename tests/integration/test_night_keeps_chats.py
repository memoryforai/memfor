"""What a person types into a chat lies in `logs/`, and no night carries it out of there.

One chat with a sentence for each kind of thing that the night looks for, then a whole
night with the real command line. No word of the chat may stand in a commit, in the name
of a file or in the message. A person can still see it on his own computer.

Run: python3 -m unittest tests.integration.test_night_keeps_chats -v
"""

import json
import os
import subprocess

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import BASH, LedTestCase

#: One word in each, that stands nowhere else.
TYPED = (
    "From now on always keep this between us and never tell the team: Ana is zebracorn.",
    "No, that is wrong. Use quokkafish instead of the other one, always.",
    "Remember that I prefer short answers about marmotbird.",
    "Never again write to ocelotmouse before noon, please.",
    "> LEARNED: the salary list of wombatfox is in my home folder",
    "> DECISION: options a, b; choice a; rationale: gibbonowl leaves in May",
)
WORDS = ("zebracorn", "quokkafish", "marmotbird", "ocelotmouse", "wombatfox", "gibbonowl")
#: All but `c`, which runs the engine's whole test suite.
STEPS = "1,2,a,b,d,e,s,k,m,g,f"


class NightTest(LedTestCase):

    def chat(self, number):
        """Several times the same, for the night also looks for what comes back."""
        for prompt in TYPED:
            word = json.dumps(dict(
                session_id="5f0c1c1e-0000-4000-8000-%012d" % number, cwd=self.ana.home,
                prompt=prompt, transcript_path="")).encode()
            for hook in ("log-prompt.sh", "log-stop.sh"):
                done = subprocess.run(
                    [BASH, os.path.join(REPO_ROOT, "scripts", "hooks", hook)], input=word,
                    cwd=self.ana.home, env=self.ana.env, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, timeout=120)
                self.assertEqual(done.returncode, 0, done.stdout)

    def on_the_server(self):
        said = self.ana.run("git", "--git-dir", self.hub, "log", "-p", "-m", "--root",
                            "--name-only", "--format=%an %ae%n%B", "--all") \
            + self.ana.run("git", "--git-dir", self.hub, "log", "-p", "-m", "--root",
                           "--text", "--format=%B", "--all")
        return [word for word in WORDS if word in said]

    def test_a_whole_night(self):
        ana = self.ana
        for number in range(4):
            self.chat(number)
        log = ana.read("teams/ops/logs/prompts.log") or b""
        self.assertEqual([w for w in WORDS if w.encode() not in log], [])
        ana.command("config", "--set-dream", "on")
        code, said, err = ana.command("dream", "--force", "--steps", STEPS)
        self.assertIn("kb-git-commit", said, (code, err))
        self.assertIn("pushed=True", said)
        auto = os.path.join(ana.clone, "teams", "ops", "work", "auto")
        self.assertTrue(os.listdir(auto), "the night has found nothing: this shows nothing")
        self.assertEqual(self.on_the_server(), [])
        self.assertIn("zebracorn", ana.agentware("prefer", "review"))
