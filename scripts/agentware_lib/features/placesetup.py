"""agentware_lib.features.placesetup — `memfor setup` (layer: features).

Owns: main(), its words; what `setup` does on an empty computer and on one where memfor
is set up already; the one question; `setup default`.
Does NOT own: how a memory is made (agentware_lib.ops.memorymake); how one is entered
(agentware_lib.features.setuprepo) and sent to a second place
(agentware_lib.features.setupcopy); a harness (agentware_lib.features.setupharness); the
sentences (agentware_lib.core.saysetup).
Layer deps: features -> core, ops.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The order is the same everywhere: look, ask, and only then write. So a refusal has changed
nothing, and after a "no" everything is as before.
"""

import collections
import contextlib
import difflib
import os
import sys

import agentware_lib.core.cmdline as cmdline
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.saysetup as saysetup
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.setupharness as setupharness
import agentware_lib.features.setuprepo as setuprepo
import agentware_lib.ops.asking as asking
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.memorymake as memorymake
from agentware_lib.core.saysetup import Stop
from agentware_lib.core.startrecord import Refused

#: The name of the first memory of a computer: its repository and its one team.
PERSONAL = "personal"
_LOCK_SECONDS = 10

#: Word -> (the options with a value, those without one, how many words may follow).
_WORDS = {None: (("--me", "--harness"), ("--yes",), 0),
          "repo": (("--me", "--address"), ("--public",), 2),
          "default": (("--team", "--harness"), (), 0)}

_VALUED = {option for with_, _, _ in _WORDS.values() for option in with_}

_Words = collections.namedtuple("_Words", "command names options line")


def main(argv=None):
    """Run `memfor setup` and return its exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    line = (cmdline.called("memfor"), "setup") + tuple(argv)
    said = []
    try:
        words = _read(argv, line)
        if words is None:
            sys.stdout.write(saysetup.HELP)
            return 0
        _by_a_person(line)
        return _DO[words.command](words, said)
    except Stop as stop:
        said.append(str(stop))
    except mysettings.Unusable as exc:
        said.append(str(_refused(Refused(exc.situation, **exc.parts), line)))
    except Refused as refused:
        said.append(str(_refused(refused, line)))
    finally:
        sys.stderr.write("".join(text + "\n" for text in said))
    return Stop.code


def _refused(refused, line):
    refused.doing = saystart.SETUP
    refused.parts.setdefault("line", line)
    return refused


# --- the words ------------------------------------------------------------------------
def _read(argv, line):
    """What was typed, None for the help."""
    if any(word in ("-h", "--help") for word in argv) or argv[:1] == ["help"]:
        return None
    names, options = _apart(list(argv))
    command = names.pop(0) if names else None
    if command not in _WORDS:
        raise Stop("no such word", word=command, words=[w for w in _WORDS if w])
    with_, without, most = _WORDS[command]
    for option in options:
        if option not in with_ + without:
            raise Refused("no option", option=option)
    if len(names) > most:
        raise Stop("too many words", word=names[most])
    return _Words(command, names, options, line)


def _apart(rest):
    """The bare words, and {option: its value, or True}. The last one counts."""
    names, options = [], {}
    while rest:
        word = rest.pop(0)
        option, is_, value = word.partition("=")
        if not word.startswith("-"):
            names.append(word)
        elif option in _VALUED:
            if not is_:
                value = rest.pop(0) if rest and not rest[0].startswith("-") else ""
            if not value.strip():
                raise Refused("no name", option=option)
            options[option] = value.strip()
        elif word in ("--yes", "--public"):
            options[word] = True
        else:
            raise Refused("no option", option=option)
    return names, options


def _by_a_person(line):
    """A chat is locked to its memory, and what is set here holds for all of them."""
    record = startrecord.current()
    if record is not None and mayuse.bound(record, None, saystart.SETUP):
        raise Stop("in a chat", typed=say.suggest(line))


def _harness_word(word):
    """A typed harness, or the refusal that names the two there are."""
    if word is None or word in saystart.HARNESSES:
        return word
    near = difflib.get_close_matches(word, list(saystart.HARNESSES), 1, 0.5)
    raise Refused("no harness", word=word, near=near and {"--harness": near[0]},
                  each=[{"--harness": h} for h in saystart.HARNESSES])


@contextlib.contextmanager
def _alone():
    """Two setups at once would ask and make the same things twice."""
    os.makedirs(mysettings.home(), mode=0o700, exist_ok=True)
    lock = gitenv.Lock(os.path.join(mysettings.home(), "setup.lock"), _LOCK_SECONDS)
    try:
        with lock:
            yield
    except gitenv.Busy as exc:
        raise Stop("at work", holder=str(exc).strip()) from exc


def _may_ask(words):
    return "--yes" not in words.options and asking.can_ask()


def _agreed(words, question, me, no="no"):
    """The one yes. --yes has given it; without a terminal nobody can."""
    if "--yes" in words.options:
        return
    if not asking.can_ask():
        raise Stop("no terminal", me=me)
    if not asking.yes(question):
        raise Stop(no, me=me)


# --- setup ----------------------------------------------------------------------------
def _setup(words, said):
    data = mysettings.load()
    if data and data.get("repositories"):
        return _again(words, data, said)
    return _first(words, said)


def _first(words, said):
    """An empty computer: one question, and then there is a memory (D 7.4)."""
    me = _my_name(words)
    folder = _place()
    try:
        old = gitenv.find_git() and gitenv.too_old()
        if old:
            raise Stop("git fails", reason=old)
        memorymake.may_make(folder)
        harness = _program(words)
        _agreed(words, saysetup.told("make it?", path=folder, me=me,
                                     harness=saystart.HARNESSES[harness]), me,
                "no, a memory is there")
        with _alone():
            memorymake.repository(folder, PERSONAL, me)
            entry = setuprepo.look(PERSONAL, folder, me, mysettings.load())
            entry.do()
            said.append(saysetup.told("made", path=folder))
            said += setupharness.set_up(harness)
            said += entry.said
    except memorymake.NotMade as exc:
        raise Stop(exc.situation, **exc.parts) from exc
    except (gitenv.GitError, OSError) as exc:
        raise Stop("git fails", reason=str(exc).strip().rstrip(".")) from exc
    return 0


def _my_name(words):
    if "--me" in words.options:
        return setuprepo.handle(words.options["--me"])
    names = setuprepo.login_names()
    if not names:
        raise Stop("no name for you")
    return names[0]


def _place():
    """Where the first memory goes: a folder that the person sees, and not into the
    engine if somebody has cloned that to ~/memfor."""
    home = os.path.expanduser("~")
    top = os.path.join(home, "memfor")
    engine = os.path.realpath(paths.REPO_ROOT) + os.sep
    if (os.path.lexists(os.path.join(top, ".git"))
            or engine.startswith(os.path.realpath(top) + os.sep)):
        top += "-notes"
    return os.path.join(top, PERSONAL)


def _program(words):
    """The one harness that is prepared: the typed one, the only one, or the answer."""
    typed = _harness_word(words.options.get("--harness"))
    found = [name for name in saystart.HARNESSES if name in setupharness.there()]
    if typed:
        if typed not in found:
            raise Stop("program missing", harness=saystart.HARNESSES[typed])
        return typed
    if not found:
        raise Stop("no program")
    if len(found) > 1 and _may_ask(words):
        said = asking.number(saysetup.told("which program?"), len(found))
        if said is None:
            raise Stop("no")
        return found[said - 1]
    return found[0]


def _again(words, data, said):
    """memfor is set up here: only what is missing."""
    typed = _harness_word(words.options.get("--harness"))
    entries, code = [], 0
    for name in sorted(data["repositories"]):
        folder = mysettings.Repository(data, name).folder
        try:
            if not os.path.isdir(folder):
                raise mysettings.Unusable("repository gone", repository=name, path=folder)
            entries.append(setuprepo.look(name, folder, words.options.get("--me"), data))
        except Stop as stop:
            said.append(str(stop))
            code = Stop.code
        except mysettings.Unusable as exc:
            said.append(str(_refused(Refused(mysettings.situation(exc, data), **exc.parts),
                                     words.line)))
            code = Stop.code
    harness = typed or (None if data.get("harnesses") else _program(words))
    todo = [line for entry in entries for line in entry.missing(data)]
    if harness and harness not in data.get("harnesses", {}):
        todo.append(saysetup.row("harness", harness=saystart.HARNESSES[harness]))
    if todo:
        _agreed(words, saysetup.told("do it?", list="\n".join(todo)),
                entries[0].me if entries else "HANDLE")
    with _alone():
        for entry in entries:
            entry.do(ask=_may_ask(words))
            said.append(_entered(entry))
            said += entry.said
        if harness:
            said += setupharness.set_up(harness)
    return code


def _entered(entry):
    """In which memory I am now. Who has one team never reads that word."""
    if len(entry.teams) == 1:
        return saysetup.told("entered", path=entry.folder, repository=entry.name,
                             me=entry.me)
    return saysetup.told("entered, several", path=entry.folder, repository=entry.name,
                         me=entry.me, teams=sorted(entry.teams))


# --- setup repo -----------------------------------------------------------------------
def _repo(words, said):
    """Enter one repository, or the new folder of a known one. Asks nothing but the
    branch, if that is not clear."""
    if not words.names:
        raise Refused("no name", option="setup repo")
    name, data = words.names[0], mysettings.load() or {}
    old = (data.get("repositories", {}).get(name) or {}).get("folder")
    folder = words.names[1] if len(words.names) > 1 else old
    if not folder:
        raise Refused("no repository", word=name, add=True,
                      repositories=sorted(data.get("repositories", {})))
    entry = setuprepo.look(name, folder, words.options.get("--me"), data)
    with _alone():
        try:
            entry.do(ask=asking.can_ask(), address=words.options.get("--address"),
                     public="--public" in words.options)
        finally:
            said += entry.said
    said.insert(0, _entered(entry))
    if old and not mysettings.same_folder(old, entry.folder):
        said.insert(1, saysetup.told("moved from", old=old))
    data = mysettings.load()
    mine = mysettings.teams(data)
    if len(mine) > 1 and "team_id" not in data.get("default", {}) and not data.get("flat"):
        said.append(saysetup.told("say a default", n=len(mine),
                                  one=mysettings.short_name(data, mine[0])))
    if not data.get("harnesses"):
        said.append(saysetup.told("no harness yet"))
    return 0


# --- setup default --------------------------------------------------------------------
def _default(words, said):
    """What a new start takes if nothing is typed."""
    team, harness = words.options.get("--team"), words.options.get("--harness")
    if not team and not harness:
        raise Stop("say which default")
    _harness_word(harness)
    data, id_ = mysettings.load() or {}, None
    if team or not data:
        id_ = whichteam.decide(whichteam.READ, whichteam.Typed(team=team),
                               words.line).team_id
    if harness and harness not in data.get("harnesses", {}):
        raise Refused("harness not set up", harness=saystart.HARNESSES[harness],
                      word=harness)
    with _alone():
        data = mysettings.change(
            lambda d: mysettings.choose_default(d, id_, harness))
    now = data["default"]
    mine = [t for t in mysettings.teams(data) if t.id == now.get("team_id")]
    said.append(saysetup.told("default is", what=saystart.locked_to(
        mysettings.short_name(data, mine[0]) if mine else None, now.get("harness"))))
    n = sum(1 for record in startrecord.records()
            if startrecord.alive(record) in (startrecord.MINE, startrecord.ELSEWHERE))
    if n:
        said.append(saysetup.told("sessions stay", n=n))
    return 0


_DO = {None: _setup, "repo": _repo, "default": _default}

_EXPORTS = [
    "PERSONAL",
    "main",
]

__all__ = list(_EXPORTS)
