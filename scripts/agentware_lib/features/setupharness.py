"""agentware_lib.features.setupharness — Claude Code or Codex is made ready for memfor (layer: features).

Owns: there(), which of the two are on this computer and which file is really opened;
usable(), can this one be used at all;
set_up(), which tries one and enters it in the settings, with the version if the trial has
worked; the test chat of Claude Code.
Does NOT own: what a start hands over to it (agentware_lib.ops.harnessopts, codexopts);
the rule file of Codex (agentware_lib.ops.codexrules); the settings themselves
(agentware_lib.core.config.mysettings); the sentences (agentware_lib.core.saysetup).
Layer deps: features -> core, ops.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

No setting of Claude Code is changed: a start hands over a file of its own. In the folder
of Codex there is one file of ours, beside those of the person.
"""

import json
import os
import re
import subprocess

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.paths as paths
import agentware_lib.core.saysetup as saysetup
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.codexrules as codexrules
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.programrun as programrun
import agentware_lib.ops.startcmd as startcmd
from agentware_lib.core.saysetup import Stop

#: From here on a gate that is too slow stops the chat and does not let it through.
CLAUDE_FROM = (2, 1, 295)
#: What npm calls them. On Windows it puts a .cmd file on the PATH, and the program behind.
_PACKAGES = {"claude": "@anthropic-ai", "codex": "@openai"}
_TEST_WORDS = ("-p", "--output-format", "json", "--no-session-persistence",
               "Answer with the one word ok.")
_VERSION_SECONDS, _CHAT_SECONDS = 30, 180


def there():
    """{name: full path of its program} for those on the PATH of this terminal."""
    found = {name: gitenv.find_program(name, os.environ) or _behind_cmd(name)
             for name in saystart.HARNESSES}
    return {name: path for name, path in found.items() if path}


def _behind_cmd(name, windows=os.name == "nt"):
    """Windows, installed with npm: the .exe that the .cmd file on the PATH would open.
    The .cmd file itself is never entered: cmd would read the quotes of a start (D 8.7)."""
    folders = os.environ.get("PATH", "").split(os.pathsep) if windows else ()
    for folder in folders:
        if not os.path.isabs(folder) or not os.path.isfile(os.path.join(folder, name + ".cmd")):
            continue
        for modules in (os.path.join(folder, "node_modules"), os.path.dirname(folder)):
            top = os.path.join(modules, _PACKAGES[name])
            for inside, _, names in sorted(os.walk(top)):
                if name + ".exe" in names:
                    return os.path.join(inside, name + ".exe")
    return None


def usable(name):
    """(the program of this harness, its version). Stop if it is not there or cannot be
    used at all."""
    program = there().get(name)
    if program is None:
        raise Stop("program missing", harness=saystart.HARNESSES[name])
    startcmd.jq_is_there()
    version = _version(program)
    if name == "claude" and version < CLAUDE_FROM:
        raise Stop("Claude too old", found=_dotted(version), wanted=_dotted(CLAUDE_FROM))
    if name == "codex" and codexrules.is_foreign():
        raise Stop("rules of somebody", path=codexrules.path())
    return program, _dotted(version)


def set_up(name):
    """Try this harness and enter it, as the default if there is none -> (the texts for
    the person, did nothing fail). Stop as usable(); then nothing is entered."""
    program, version = usable(name)
    # `memfor setup` makes the first memory, and comes here again then.
    later = name == "claude" and not mysettings.teams(mysettings.load() or {})
    if later:
        texts, works = [saysetup.told("tried later"), saysetup.told("memory of Claude")], True
    else:
        texts, works = {"claude": _claude, "codex": _codex}[name](program)

    def edit(data):
        mysettings.enter_harness(data, name, program,
                                 version if works and not later else None)
        if not data.get("default", {}).get("harness"):
            mysettings.choose_default(data, harness=name)

    mysettings.change(edit, create=True)
    return texts + [saysetup.told("trust", harness=saystart.HARNESSES[name],
                                  engine=paths.REPO_ROOT)], works


# --- Codex -----------------------------------------------------------------------------
def _codex(program):
    """The rule file, or the reason why Codex goes on asking."""
    notes = saysetup.told("notes in Codex")
    try:
        codexrules.write(harnessopts.SAVING_WORDS, program)
    except (codexrules.NotTried, OSError) as exc:
        return [saysetup.told("rules not tried", reason=_reason(exc)), notes], False
    return [saysetup.told("rules of Codex", path=codexrules.path(),
                          words=harnessopts.SAVING_WORDS), notes], True


def _reason(exc):
    return str(exc).strip().rstrip(".") or type(exc).__name__


# --- Claude Code -----------------------------------------------------------------------
def _claude(program):
    """One chat is tried, and Claude Code's own memory is named."""
    wrong = _try_chat(program)
    return [wrong] * bool(wrong) + [saysetup.told("memory of Claude")], not wrong


def _dotted(version):
    return ".".join(map(str, version))


def _version(program):
    try:
        done = programrun.answer([program, "--version"], _VERSION_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Stop("no version", reason=_reason(exc)) from exc
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", said)
    if not found:
        raise Stop("no version", reason=said.strip()[:200] or "it said nothing")
    return tuple(map(int, found.groups()))


def _any_team():
    """The first team of mine that can be opened, whatever this terminal, or the chat around
    it, says: the trial is no chat of theirs. Refused if none can."""
    found = [choice for _team, choice in whichteam.every(whichteam.READ)]
    for choice in found:
        if not isinstance(choice, whichteam.Refused):
            return choice
    raise found[0]


def _try_chat(program):
    """One short chat, opened as a start does -> None, or what is wrong. No record and no
    chat file of it stay, and Claude Code keeps no text of it. Our hooks run in it, so its
    one question stands in the private log of this computer."""
    record = startrecord.write(whichteam.for_record(_any_team()._replace(
        harness="claude", program=program, why="typed"), KIND="chat", ROLE="work", PROJECT=""))
    number = None
    try:
        wanted = harnessopts.options(record, "", "work", _TEST_WORDS)
        done = programrun.answer(
            [program] + list(wanted.argv), _CHAT_SECONDS, folder=paths.REPO_ROOT,
            env=startcmd.environment(record, "", wanted.environ))
        answer = _answer(done.stdout)
        number = answer.get("session_id")
        return _what_is_wrong(answer, done, number, record)
    except startrecord.Refused as refused:
        return str(refused)
    except subprocess.TimeoutExpired:
        return saysetup.told("no answer", reason="it took longer than %d seconds"
                             % _CHAT_SECONDS)
    except OSError as exc:
        return saysetup.told("no answer", reason=_reason(exc))
    finally:
        _forget(record, number)


def _answer(out):
    """The one object that Claude Code prints; {} if it is something else."""
    try:
        answer = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


def _what_is_wrong(answer, done, number, record):
    said = str(answer.get("result") or "")
    if answer.get("api_error") == "no_credential" or "/login" in said:
        return saysetup.told("not signed in")
    if not _has_mark(number, record):
        return saysetup.told("no mark")
    # A hook of the person that stops the question: code 0, no error, and no turn.
    if done.returncode or answer.get("is_error") or answer.get("num_turns") == 0:
        reason = " ".join((said or done.stderr.decode("utf-8", "replace")).split())
        return saysetup.told("no answer", reason=reason.rstrip(".")[:300]
                             or "it ended with code %d" % done.returncode)
    return None


def _has_mark(number, record):
    """Our gate has noted this chat, so the hooks of a start run."""
    try:
        return (startrecord.chat(number or "") or {}).get("START") == record["ID"]
    except startrecord.Refused:
        return False


def _forget(record, number):
    if _has_mark(number, record):
        os.unlink(os.path.join(startrecord.chats(), number))
    startrecord.forget(record)


_EXPORTS = [
    "CLAUDE_FROM",
    "there",
    "usable",
    "set_up",
]

__all__ = list(_EXPORTS)
