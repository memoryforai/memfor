"""agentware_lib.ops.shelllock — what closes the shell of Claude Code (layer: ops).

Owns: look(), which says whether the sandbox of Claude Code, as this person has set it,
closes the other memories to its commands: a wall, or which guard; and own_file(), the
settings file of this person.
Does NOT own: the settings of a start (agentware_lib.ops.harnessopts); the same question
for Codex (agentware_lib.ops.codexopts); the sentences (agentware_lib.core.saystart).
Layer deps: ops -> ops.closedplaces.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

memfor never switches the sandbox on by itself, because ssh, docker, `gh` and database
programs fail in it. It says "wall" only if nothing is known that leads out: each doubt
is a guard.
"""

import json
import os
import shutil
import subprocess
import sys

import agentware_lib.ops.closedplaces as closedplaces

WINDOWS = os.name == "nt"
#: Settings of an administrator; they count more than any other.
_MANAGED = ("/Library/Application Support/ClaudeCode/managed-settings.json"
            if sys.platform == "darwin" else "/etc/claude-code/managed-settings.json")


def own_file():
    """The settings file of this person."""
    return os.path.join(closedplaces.harness_home("claude"), "settings.json")


def look(engine):
    """("wall", {}) or (the name of a guard in saystart.told(), its parts)."""
    if WINDOWS:
        return "guard, Windows", {}
    own, lists = {}, []
    for path in (own_file(), os.path.join(engine, ".claude", "settings.json"),
                 os.path.join(engine, ".claude", "settings.local.json"), _MANAGED):
        given = _sandbox(path)
        own.update(given)
        lists.append(given)
    if own.get("enabled") is not True or own.get("allowUnsandboxedCommands") is not False:
        return "guard, shell", {"path": own_file()}
    reason = _way_out(lists) or _broken()
    return ("guard, reason", {"reason": reason}) if reason else ("wall", {})


def _sandbox(path):
    """The part about the sandbox. {} if the file is not there or cannot be read."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            found = json.load(f).get("sandbox")
    except (OSError, ValueError, AttributeError):
        return {}
    return found if isinstance(found, dict) else {}


def _way_out(lists):
    """What the settings let out of the sandbox, or None. Claude Code joins the lists of
    all files."""
    for given in lists:
        commands = given.get("excludedCommands")
        if commands:
            return "%s runs outside of it" % (
                commands[0] if isinstance(commands, list) else commands)
        files = given.get("filesystem")
        if isinstance(files, dict) and (files.get("allowRead") or files.get("disabled")):
            return "sandbox.filesystem opens folders for reading"
        if given.get("enableWeakerNestedSandbox"):
            return "it is set to the weaker kind"
    return None


def _broken():
    """Why it cannot start on this computer, or None. Asked now: a system can forbid it.
    Claude Code makes a second namespace inside of the first one, and Ubuntu's own profile
    for bwrap allows only the first."""
    if sys.platform == "darwin":
        return None
    for name in ("bwrap", "socat"):
        if not shutil.which(name):
            return "it cannot start without the program %s" % name
    try:
        done = subprocess.run(["bwrap", "--unshare-user", "--unshare-pid", "--ro-bind", "/", "/",
                               "--dev", "/dev", "--proc", "/proc",
                               "unshare", "--user", "--map-root-user", "true"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return "this system does not let it start"
    return "this system does not let it start" if done.returncode else None


_EXPORTS = [
    "own_file",
    "look",
]

__all__ = list(_EXPORTS)
