"""agentware_lib.core.placewords — which words of a command line name a place (layer: core).

Owns: PLACES, every option and every free word that names a file or a folder, with the
folder that a relative one is meant from; and ask(), which looks at all of them before
the command runs.
Does NOT own: whether a place may be used (agentware_lib.core.mayuse); the memory of the
session (agentware_lib.core.config.sessionplace); files that a command finds on its way,
in a folder or in the index: whoever opens them asks sessionplace.
Layer deps: core -> core only (config, config.mysettings, config.sessionplace, linkedpath,
saystart, startrecord).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Two kinds. What a command reads or writes as its memory (the plans, a row of the index,
`kb-git --path`) lies in the memory of the session. What it only looks at may lie anywhere
except in another memory.

Our own commands can run outside of the sandbox of a harness. So none may read or write
in another memory because its line names a file there: not by its path, not over `..`,
not through a link. A new option that names a place gets a row here; tests/unit/core/test_placewords.py asks the parser for all
of them and stops at one that is in no list.
"""

import argparse
import os

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord

HERE = None                              # from the folder in which the command was typed
GIT = "a git folder"                     # the same, and the session's own repository too
CLONE = "the clone of the memory"          # the session's own repository, or in the memory
MEMORY = ("",)                           # from the memory
WORK = ("work",)                         # the name of a plan is a path below it
GRAPHS = ("work", "graphs")

#: From these the place is only looked at; from any other it is the memory itself.
_LOOKED_AT = (HERE, GIT)

#: "command option" or "command <free word>": from where a relative path is meant.
PLACES = {
    "init --knowledge-dir": HERE,
    "attach --path": HERE,
    "whereami --dir": HERE,
    "ingest --path": HERE,
    "worklog scan --path": HERE,
    "plan lint --path": HERE,
    "plan verify-premises --path": HERE,
    "plan target-dirs --path": HERE,
    "skill validate --source": HERE,
    "skill add --source": HERE,
    "skill add --harness-path": HERE,
    "skill sync --harness-path": HERE,
    "skill roster-injectable <path>": HERE,
    "eval --gold": HERE,
    "eval --dataset": HERE,
    "bench redact <path>": HERE,
    "bench swe --suite": HERE,
    "metrics --prices": HERE,
    "prefer scan-queue --cwd": HERE,
    "prefer scan-queue --prompts": HERE,
    "prefer seed-cursor --prompts": HERE,
    "trust pin --key-file": HERE,
    "trust rotate --key-file": HERE,
    "review --diff-file": HERE,
    "review --acceptance-file": HERE,
    "review --worklog": HERE,
    "remediate --findings-file": HERE,
    "remediate --diff-file": HERE,
    "remediate --acceptance-file": HERE,
    "review-report --state-dir": HERE,
    "review-report --feature-dir": HERE,
    "review-report --worklog": HERE,
    "query --path": MEMORY,
    "index add --path": MEMORY,
    "fanout merge-policy --kb": GIT,
    "config --repo": GIT,
}
PLACES.update({"kb-git %s --path" % word: CLONE for word in (
    "status", "commit", "aside", "branch", "pull", "push", "merge-continue")})
PLACES.update({"%s %s" % (word, option): GIT for option in ("--repo", "--kb-repo") for word in (
    "fanout spin-up", "fanout merge-queue", "fanout teardown", "graph teardown")})
PLACES.update({"plan %s <feature>" % word: WORK for word in (
    "new", "add-task", "set-status", "set-state", "claim")})
PLACES.update({"fanout %s <features>" % word: WORK for word in (
    "spin-up", "merge-queue", "teardown")})
PLACES.update({"graph %s <name>" % word: GRAPHS for word in (
    "new", "add-node", "rm-node", "add-edge", "rm-edge", "show", "validate", "run", "resume",
    "status", "checkpoint", "cancel", "teardown")})
PLACES.update({"graph %s <%s>" % (word, free): WORK for word, free in (
    ("add-node", "feature"), ("rm-node", "feature"), ("add-edge", "src"), ("add-edge", "dst"),
    ("rm-edge", "src"), ("rm-edge", "dst"), ("checkpoint", "node"))})
PLACES["graph cancel --node"] = WORK
PLACES["profile --path"] = ("profiles",)
PLACES["skill add <name>"] = PLACES["skill remove <name>"] = ("skills",)


def label(command, action):
    """How a word of the parser is called in PLACES."""
    word = action.option_strings[-1] if action.option_strings else "<%s>" % action.dest
    return " ".join(command + (word,))


def ask(parser, args):
    """Refused if this session may not use a place that the line names, or if the line
    changes the settings of the computer. A plain terminal may name any place; a program
    that belongs to a session and has lost its record is none."""
    named = [(PLACES[key], word) for key, words in _typed(parser, args)
             if key in PLACES for word in words]
    inside = os.environ.get(startrecord.VARIABLE, "").strip(startrecord.SPACE)
    if inside and args.command == "config" and startrecord.may_use(None, False):
        _no_settings(parser, args)
    for base, word in named:
        folder = _folder(base, word)
        if folder is None:
            continue
        # The places that the word can mean: a command may put a home folder for its `~`.
        for path in dict.fromkeys((word, os.path.expanduser(word))):
            place = os.path.join(folder, path)
            if not (base in (GIT, CLONE) and _my_repository(place)):
                sessionplace.may_read(place)
        if inside and base not in _LOOKED_AT:
            _in_my_memory(base, folder, word)


def _typed(parser, args, command=()):
    """(label, its words) of every option and free word that this line has."""
    for action in parser._actions:
        value = getattr(args, action.dest, None)
        if isinstance(action, argparse._SubParsersAction):
            if value in action.choices:
                yield from _typed(action.choices[value], args, command + (value,))
        elif value and isinstance(value, (str, list)):
            yield label(command, action), [value] if isinstance(value, str) else value


def _folder(base, word):
    """From where a relative path is meant; None: there is no memory. Refused if that
    folder has been removed: then only a full path means something."""
    if base in (HERE, GIT, CLONE):
        folder = linkedpath.here()
        if folder is None and not os.path.isabs(os.path.expanduser(word)):
            raise startrecord.Refused("folder removed")
        return folder or os.sep
    memory = config.resolve_knowledge_dir()
    return os.path.join(memory, *base) if memory else None


def _my_repository(place):
    """The git folder of the session's memory is what these commands take anyway."""
    mine = sessionplace.place()
    return mine is not None and mine.root is not None \
        and mysettings.same_folder(place, mine.root)


def _in_my_memory(base, folder, word):
    """Refused if a place that a command takes for its memory is an ordinary folder. Here
    a word means one place, as the command takes it: `kb-git` knows a `~`, the rest does
    not."""
    place = os.path.join(folder, os.path.expanduser(word) if base is CLONE else word)
    if base is CLONE and _my_repository(place):
        return
    try:
        startrecord.may_use(place, False)
    except startrecord.Refused as refused:
        if refused.situation != "other memory":
            raise
        refused = startrecord.Refused("plan outside" if base == WORK else "outside my memory", **dict(
            refused.parts, word=word, memory=sessionplace.place().memory))
        if sessionplace.Command.now is not None:
            sessionplace.Command.now.told(refused)
        raise refused from None


def _no_settings(parser, args):
    for key, _words in _typed(parser, args):
        if key.startswith("config --set-"):
            refused = startrecord.Refused("settings inside", word=key)
            refused.doing = saystart.SAVE
            raise refused


_EXPORTS = [
    "PLACES",
    "label",
    "ask",
]

__all__ = list(_EXPORTS)
