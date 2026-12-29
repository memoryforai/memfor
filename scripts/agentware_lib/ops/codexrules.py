"""agentware_lib.ops.codexrules — the rule file that lets Codex save without a question (layer: ops).

Owns: path() and text() of `~/.codex/rules/memfor.rules`; fits(), is it the one of this
engine; write(), which tries it with Codex itself before it counts.
Does NOT own: the words (agentware_lib.ops.harnessopts, SAVING_WORDS); when it is written
and what is said about it (agentware_lib.features.setupharness); the line at a start if it
does not fit (agentware_lib.ops.harnessopts).
Layer deps: ops -> core (paths, say, wholefile) and ops.closedplaces.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It is a file of our own beside the rules of the person, which nobody here opens. Whoever
deletes it has everything as before.

A rule holds for every Codex chat on this computer, and it compares a word: without
`host_executable` it would also fit `/any/project/agentware`, and that program would run
outside of the sandbox without a question.
"""

import json
import os
import subprocess

import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.closedplaces as closedplaces

#: The first line. A file of this name without it is not ours, and nobody touches it.
_HEAD = "# Written by memfor. Its setup for Codex writes it anew."
_SECONDS = 30
#: On Windows a bare name opens the `.cmd` file.
_ENDINGS = ("", ".cmd") if os.name == "nt" else ("",)


class NotTried(Exception):
    """Codex does not read the file as it is meant; str() is what it said."""


def path():
    return os.path.join(closedplaces.harness_home("codex"), "rules", "memfor.rules")


def text(words):
    """The file for these words ("agentware learn", …), in the language of Codex."""
    names = sorted({word.split()[0] for word in words})
    return "\n".join(
        [_HEAD, "# These words run outside of the sandbox and without a question, and only",
         "# if they start the programs named here. Delete this file to end that."]
        + ["host_executable(name=%s, paths=[%s])" % (json.dumps(n), ", ".join(
            _said(say.place(n) + ending) for ending in _ENDINGS)) for n in names]
        + ['prefix_rule(pattern=%s, decision="allow")' % json.dumps(word.split())
           for word in words]) + "\n"


def _said(path_):
    return json.dumps(path_, ensure_ascii=False)


def _there():
    """What stands in the file, None without one."""
    try:
        with open(path(), encoding="utf-8", errors="replace", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def is_foreign():
    """Does somebody else's file have this name?"""
    found = _there()
    return found is not None and not found.startswith(_HEAD)


def fits(words):
    """Is it there, and is it the one that write() would write now?"""
    try:
        return _there() == text(words)
    except OSError:
        return False


def write(words, codex):
    """Write the file, after the program `codex` has read it as it is meant. NotTried
    else, and then what was there stays."""
    wanted = text(words)
    os.makedirs(os.path.dirname(path()), mode=0o700, exist_ok=True)
    trial = path() + ".new"         # Codex reads only names that end in .rules
    try:
        wholefile.write_whole(trial, wanted, 0o600)
        _try(trial, words[0].split(), codex)
        if _there() != wanted:
            wholefile.write_whole(path(), wanted, 0o600)
    finally:
        if os.path.lexists(trial):
            os.unlink(trial)


def _try(trial, saves, codex):
    """One word must fit. The others must not, among them a program of the same name in
    another folder."""
    elsewhere = os.path.join(os.path.dirname(paths.REPO_ROOT), "x", "agentware")
    for command, allowed in ((saves, True), (["git", "push"], False),
                             (["memfor", "loop", "start"], False),
                             ([elsewhere] + saves[1:], False)):
        if _allows(trial, command, codex) is not allowed:
            raise NotTried("Codex %s `%s`" % (
                "still asks before" if allowed else "would not ask before",
                " ".join(command)))


def _allows(trial, command, codex):
    try:
        done = subprocess.run(
            [codex, "execpolicy", "check", "--resolve-host-executables", "--rules", trial,
             "--"] + command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=_SECONDS)
        if done.returncode:
            raise ValueError(_last(done.stderr) or "code %d" % done.returncode)
        return json.loads(done.stdout.decode("utf-8")).get("decision") == "allow"
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired) as exc:
        raise NotTried(str(exc)) from exc


def _last(said):
    lines = [t.strip() for t in said.decode("utf-8", "replace").splitlines() if t.strip()]
    return lines[-1] if lines else ""


_EXPORTS = [
    "NotTried",
    "path",
    "text",
    "is_foreign",
    "fits",
    "write",
]

__all__ = list(_EXPORTS)
