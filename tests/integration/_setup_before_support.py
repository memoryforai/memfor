"""Two installations of memfor from before `memfor setup`, all of it invented.

Shared by `test_setup_before.py` (typed in real processes, and killed at every step) and
`test_setup_old_memory.py`: one with plain config.env and team keys, one with a launcher,
hooks and a folder of settings of their own.
"""

import os

SHELL = """# mine
export EDITOR=vi
export AGENTWARE_ORG_ROOT="{root}"   # set by hand
export AGENTWARE_TEAM=ops
alias WORK_AW='(cd ~/aw && claude --agent agentware-execution --dangerously-skip-permissions)'
alias PLAN_AW='(cd ~/aw && claude --agent agentware-planner)'
"""
CLAUDE = """{
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 ~/sync.py"}]}]},
      "model": "opus"
}"""
LAUNCHER = """#!/bin/sh
export AGENTWARE_CONFIG_HOME="$HOME/.config/private-aw"
export AGENTWARE_ORG_ROOT="{root}" AGENTWARE_TEAM=ops AGENTWARE_USER_HANDLE=ana
exec claude "$@"
"""

class Shapes:
    """The installations. Nothing of memfor's own settings is there yet."""

    def plain(self, **names):
        """config.env with team keys, and the aliases of the onboarding."""
        self.root = self.memory(teams=("ops", "ui"))
        self.write(self.old_config, "# by onboarding\nAGENTWARE_CLI=claude\n" + "".join(
            "%s=%s\n" % row for row in dict({
                "AGENTWARE_ORG_ROOT": self.root, "AGENTWARE_TEAM": "ops",
                "AGENTWARE_USER_HANDLE": "ana"}, **names).items()))
        self.write(self.home + "/.zshrc", SHELL.format(root=self.root))

    def private(self):
        """A launcher, a folder of settings, a hook in Claude Code and two in git."""
        self.plain()
        os.unlink(self.old_config)
        self.config = os.path.join(self.home, ".config", "private-aw")
        self.write(self.config + "/config.env", "AGENTWARE_KB_PUSH=off\n")
        self.write(self.config + "/skills.lock.json", '{"schema": 1, "skills": {}}\n')
        self.write(self.home + "/.local/bin/memfor", LAUNCHER.format(root=self.root))
        self.write(self.home + "/.claude/settings.json", CLAUDE)
        self.write(self.home + "/shop/.claude/settings.local.json", CLAUDE)
        for name in ("pre-commit", "pre-push"):
            path = self.write(self.root + "/.git/hooks/" + name,
                              '#!/bin/sh\necho %s >> "$HOME/hooks.log"\n' % name)
            os.chmod(path, 0o755)
        self.env = {"AGENTWARE_CONFIG_HOME": self.config, "AGENTWARE_ORG_ROOT": self.root,
                    "AGENTWARE_TEAM": "ops", "AGENTWARE_USER_HANDLE": "ana"}

    def old_notes(self):
        self.notes = self.folder("home", "notes")
        self.write(self.notes + "/.initialized", "\n")
        self.write(self.notes + "/learnings/old.md", "an old note\n")
        return self.notes

    def not_ours(self, before):
        """What is another one now, without memfor's own settings and git's folders. The
        ids and the word that a team needs no onboarding are all that may be left."""
        return [p.replace(os.sep, "/") for p in self.changed(before)
                if ".memfor" not in p and ".git" not in p.split(os.sep)
                and not p.replace(os.sep, "/").startswith(("work.git", "home/hooks.log"))
                and not p.endswith((".team-id", ".initialized"))]


__all__ = ["Shapes"]
