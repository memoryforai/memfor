"""agentware_lib.features.placesetup — `memfor setup` (layer: features).

Owns: called(), its words; what `setup` does on an empty computer and on one where memfor
is set up already; the one question; `setup default`.
Does NOT own: how a memory is made (agentware_lib.ops.memorymake); how one is entered
(agentware_lib.features.setuprepo) and sent to a second place
(agentware_lib.features.setupcopy); a harness (agentware_lib.features.setupharness); the
sentences (agentware_lib.core.saysetup); what was there before (agentware_lib.features.
setupfound) and how it goes on (agentware_lib.features.setupbefore).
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
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.saysetup as saysetup
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.setupbefore as setupbefore
import agentware_lib.features.setupcopy as setupcopy
import agentware_lib.features.setupfound as setupfound
import agentware_lib.features.setupharness as setupharness
import agentware_lib.features.setuprepo as setuprepo
import agentware_lib.ops.asking as asking
import agentware_lib.ops.codexrules as codexrules
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.memorymake as memorymake
import agentware_lib.ops.savebranch as savebranch
from agentware_lib.core.saysetup import Stop
from agentware_lib.core.startrecord import Refused

#: The name of the first memory of a computer: its repository and its one team.
PERSONAL = "personal"
_LOCK_SECONDS = 10

#: Word -> (the options with a value, those without one, how many words may follow).
_WORDS = {None: (("--me", "--harness"), ("--yes",), 0),
          "repo": (("--me", "--address"), ("--public", "--as-one"), 2),
          "default": (("--team", "--harness"), (), 0),
          "harness": ((), (), 1),
          "wall": ((), (), 2)}

_VALUED = {option for with_, _, _ in _WORDS.values() for option in with_}
_BARE = {option for _, without, _ in _WORDS.values() for option in without}

_Words = collections.namedtuple("_Words", "command names options line begun")


def called(argv=None):
    """Run `memfor setup` and return its exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    line = (cmdline.called("memfor"), "setup") + tuple(argv)
    said, words = [], None
    try:
        words = _read(argv, line)
        if words is None:
            sys.stdout.write(saysetup.HELP)
            return 0
        if words.command != "wall" or os.name == "nt":  # elsewhere there is nothing to do
            _by_a_person(line)
        with sessionplace.meaning(None):
            return _DO[words.command](words, said)
    except (Stop, mysettings.Unusable, Refused) as exc:
        said.append(_why(exc, line, saystart.HALF if words and words.begun
                         else saystart.SETUP))
    finally:
        sys.stderr.write("".join(text + "\n" for text in said))
    return Stop.code


def _why(exc, line, doing=saystart.SETUP):
    """The sentence of a refusal. `doing` says how it ends: SETUP, nothing was changed; HALF,
    something was written before (`words.begun`); WOULD, this is not the whole command."""
    if isinstance(exc, Stop):
        exc.ending = {saystart.HALF: saystart.HALF_DONE, saystart.WOULD: ""}.get(doing)
        return str(exc)
    refused = exc if isinstance(exc, Refused) else Refused(exc.situation, **exc.parts)
    refused.doing = doing
    refused.parts.setdefault("line", line)
    return str(refused)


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
    return _Words(command, names, options, line, [])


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
        elif word in _BARE:
            options[word] = True
        else:
            raise Refused("no option", option=option)
    return names, options


def _by_a_person(line):
    """A chat is locked to its memory, and what is set here holds for all of them. One
    that has lost its record is a chat too."""
    record = startrecord.current()
    if record is None:
        mayuse.not_lost(saystart.SETUP)
    elif startrecord.alive(record) != startrecord.ENDED \
            and mayuse.bound(record, None, saystart.SETUP):
        raise Stop("in a chat", typed=say.suggest(("memfor",) + tuple(line[1:])))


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
    data, found = mysettings.written() or {}, setupfound.look()
    if data.get("repositories") or found.roots:
        return _again(words, data, found, said)
    flat = data.get("flat") or next(iter(found.flat), None)
    if data.get("flat") and not os.path.isdir(flat):
        situation, parts = oldplace.gone(flat)
        raise Refused(situation, **parts)
    if flat:  # it works as today, and memfor cannot open it (D 7.5)
        said.append(_why(Refused("flat", path=flat), words.line))
        return 0
    setupbefore.Before(data, found).may_enter([])
    if found.gone:
        raise setupbefore.not_there(oldplace.OldPlace(found.gone[0], None, False))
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
            words.begun.append(folder)
            entry = setuprepo.look(PERSONAL, folder, me, mysettings.load())
            entry.do()
            said.append(saysetup.told("made", path=folder))
            said += entry.said
            return _ready(harness, said)
    except memorymake.NotMade as exc:
        raise Stop(exc.situation, **exc.parts) from exc
    except (gitenv.GitError, OSError) as exc:
        begun = memorymake.being_made(folder)
        raise Stop("git fails, begun" if begun else "git fails", path=folder,
                   reason=str(exc).strip().rstrip(".")) from exc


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
    """The harness that is prepared; Stop if it cannot be, before anything is written."""
    name = _which_program(words)
    setupharness.usable(name)
    return name


def _which_program(words):
    """The typed one, the only one, or the answer."""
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


def _again(words, data, found, said):
    """memfor is set up here, or was in use before: only what is missing."""
    typed = _harness_word(words.options.get("--harness"))
    before = setupbefore.Before(data, found)
    entries, code = _entries(words, data, found, said)
    if code and before.would_lead_away(entries):
        said.append(saysetup.told("nothing entered"))
        return code
    before.may_enter(entries)
    harnesses = [typed] if typed else _to_try(data) if data.get("harnesses") else [
        _program(words)]
    todo = _still_to_do(before, entries, harnesses, data)
    # Until a program is set up, the day of the change is not over: also after a kill.
    first = not (data.get("harnesses") and data.get("repositories")) and any(found)
    if todo:
        _agreed(words, saysetup.told("do it, from before?" if first else "do it?",
                                     list="\n".join(todo)),
                entries[0].me if entries else "HANDLE")
    with _alone():
        words.begun.extend(todo)
        _enter(words, before, entries, said)
        for harness in harnesses:
            code = _ready(harness, said) or code
    _what_goes_on(entries, before, said, bool(todo))
    if entries:
        _lines_to_put(entries, said, first)
    return code


def _enter(words, before, entries, said):
    """The memories go into the settings, and the first write holds all that has to go on."""
    if not entries:
        mysettings.change(before.edit)
        said += before.told()
    for at, entry in enumerate(before.in_order(entries)):
        entry.do(before.edit, ask=_may_ask(words))
        said += before.told() if at == 0 else []
        said.append(_entered(entry))
        said += entry.said


def _to_try(data):
    """What is entered and there, and its trial has not worked yet: nobody was signed in, or
    there was no memory. It is tried until it works, and that needs no question."""
    return [name for name in mysettings.unchecked(data) if name in setupharness.there()]


def _still_to_do(before, entries, harnesses, data):
    """One row for each thing that is missing."""
    rows = before.rows() + [line for entry in entries for line in entry.missing(data)]
    return rows + [saysetup.row(name, path=codexrules.path()) for name in harnesses
                   if name not in data.get("harnesses", {})]


def _entries(words, data, found, said):
    """Every repository of mine, looked at -> (those that can be entered, exit code). One
    that cannot is named and stops only itself."""
    rows = [(name, mysettings.Repository(data, name).folder)
            for name in sorted(data.get("repositories", {}))]
    known = len(rows)
    for root in found.roots:
        if not any(mysettings.same_folder(root, folder) for _name, folder in rows):
            rows.append((_free_name(root, [n for n, _f in rows]), root))
    entries, code = [], 0
    for at, (name, folder) in enumerate(rows):
        try:
            if not os.path.isdir(folder):
                raise mysettings.Unusable("repository gone", repository=name, path=folder)
            entries.append(setuprepo.look(name, folder, words.options.get("--me"), data))
        except Stop as stop:
            if at >= known and stop.situation == "entered elsewhere":
                continue  # config.env still names the folder that this one had before
            said.append(_why(stop, words.line, saystart.WOULD))
            code = Stop.code
        except mysettings.Unusable as exc:
            said.append(_why(Refused(mysettings.situation(exc, data), **exc.parts),
                             words.line, saystart.WOULD))
            code = Stop.code
    return entries, code


def _free_name(root, taken):
    """What a repository from before is called here (D 7.1, rule 3)."""
    clone = gitenv.Clone(root)
    address = savebranch.home(clone).get("place") if clone.known else None
    name = mysettings.proposed_name(root, address)
    if not mysettings.may_name(name):
        name = "memory"
    return next(n for n in [name] + ["%s-%d" % (name, i) for i in range(2, len(taken) + 3)]
                if n not in taken)


def _one_of_mine(data):
    """The parts `one` and `example` of a line with a team in it, which a person copies: the
    default. config.env needs no look here, its team has just become the default. Is there
    none, it is any of them, and that is said: copied as it stands, the line would save into
    a team that nobody chose."""
    mine = mysettings.teams(data)
    usual = data.get("default", {}).get("team_id")
    chosen = mine[0] if len(mine) == 1 else next((t for t in mine if t.id == usual), None)
    one = mysettings.short_name(data, chosen or mine[0])
    return {"one": one, "example": "" if chosen else saysetup.EXAMPLE.format(one=one)}


def _what_goes_on(entries, before, said, changed):
    """What a person has to know on the day of the change (D 10, 8.6)."""
    data = mysettings.load() or {}
    folders = [entry.team_folder(team) for entry in entries for team in sorted(entry.teams)]
    for folder in folders + ([before.flat] if before.flat else []):
        plan = setupfound.running(folder)
        if plan:
            said.append(saysetup.told("plan runs", plan=plan, path=folder))
    if changed and any(mysettings.others(data, team.id) for team in mysettings.teams(data)):
        said.append(saysetup.told("messages stop"))
        if os.name == "nt":
            said.append(saystart.told("guard, Windows", chat="chats"))
    mine = mysettings.teams(data)
    # The rule itself: whichteam._usual().
    if changed and len(mine) > 1 and (data.get("default", {}).get("team_id")
                                      or not data.get("flat")):
        said.append(saysetup.told("name the team", n=len(mine), **_one_of_mine(data)))
    engine = setupfound.old_engine()
    if engine:
        said.append(saysetup.told("old engine", path=engine))


def _lines_to_put(entries, said, first):
    """The lines for the shell. memfor never writes them into a file of the person."""
    files, lines = setupfound.aliases(always=first)
    if lines:
        text = "\n".join(lines)
        said.append(saysetup.told("aliases", files=[saysetup.short(f) for f in files],
                                  list=text) if files
                    else saysetup.told("aliases, nowhere", list=text))
    if first:
        data = mysettings.load()
        several = len(mysettings.teams(data)) > 1 or data.get("flat")
        said.append(saysetup.told("launcher, several" if several else "launcher",
                                  **_one_of_mine(data)))


def _entered(entry):
    """In which memory I am now. Who has one team never reads that word, and who has one
    memory does not read what its repository is called."""
    if len(entry.teams) == 1:
        if len(mysettings.teams(mysettings.load() or {})) == 1:
            return saysetup.told("entered, alone", path=entry.folder, me=entry.me)
        return saysetup.told("entered", path=entry.folder, repository=entry.name,
                             me=entry.me)
    return saysetup.told("entered, several", path=entry.folder, repository=entry.name,
                         me=entry.me, teams=sorted(entry.teams))


# --- setup repo -----------------------------------------------------------------------
def _came(entry, old):
    """The memory that is entered now, and what the name meant before: `old` is its folder."""
    said = [_entered(entry)]
    if entry.instead:
        said.append(saysetup.told("another one before", repository=entry.name))
    if old and not mysettings.same_folder(old, entry.folder):
        said.append(saysetup.told("moved from", old=old))
    return said


def _wish(options):
    """Where the second copy goes, or None if no address was typed."""
    address = options.get("--address")
    return setupcopy.Wish(address, "--public" in options, "--as-one" in options) \
        if address else None


def _repo(words, said):
    """Enter one repository, or the new folder of a known one. Asks nothing but the
    branch, if that is not clear."""
    if not words.names:
        raise Refused("no name", option="setup repo")
    name, data = words.names[0], mysettings.written() or {}
    old = (data.get("repositories", {}).get(name) or {}).get("folder")
    folder = words.names[1] if len(words.names) > 1 else old
    if not folder:
        raise Refused("no repository", word=name, add=True,
                      repositories=sorted(data.get("repositories", {})))
    entry = setuprepo.look(name, folder, words.options.get("--me"), data, instead=True)
    before = setupbefore.Before(data, setupfound.look())
    before.may_enter([entry])
    changed = bool(entry.missing(data) or before.rows())
    with _alone():
        words.begun.extend([name] * changed)
        try:
            entry.do(before.edit, ask=asking.can_ask(), copy=_wish(words.options))
        finally:
            said += entry.said
    said += before.told()
    said[:0] = _came(entry, old)
    data = mysettings.load()
    mine = mysettings.teams(data)
    if len(mine) > 1 and "team_id" not in data.get("default", {}) and not data.get("flat"):
        said.append(saysetup.told("say a default", n=len(mine), **_one_of_mine(data)))
    _what_goes_on([entry], before, said, changed)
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
    data, id_ = mysettings.written() or {}, None
    if team or not data:
        id_ = whichteam.decide(whichteam.READ, whichteam.Typed(team=team),
                               words.line).team_id
    if harness and harness not in data.get("harnesses", {}):
        raise Refused("harness not set up", harness=saystart.HARNESSES[harness],
                      word=harness)
    if id_ and data.get("flat"):
        said.append(saysetup.told("flat, default", flat=data["flat"], team=team))
    with _alone():
        data = mysettings.change(
            lambda d: mysettings.choose_default(d, id_, harness))
    said += _taken_now(data)
    return 0


def _taken_now(data):
    """What a new chat takes from now on, and that the open ones stay as they are."""
    now = data["default"]
    mine = [t for t in mysettings.teams(data) if t.id == now.get("team_id")]
    said = [saysetup.told("default is", what=saystart.locked_to(
        mysettings.short_name(data, mine[0]) if mine else None, now.get("harness")))]
    n = sum(1 for record in startrecord.records()
            if startrecord.alive(record) in (startrecord.MINE, startrecord.ELSEWHERE))
    if n:
        said.append(saysetup.told("sessions stay", n=n))
    return said


# --- setup harness --------------------------------------------------------------------
def _harness(words, said):
    """Try this program again, or for the first time, and enter it."""
    if not words.names:
        raise Refused("no name", option="setup harness")
    harness = _harness_word(words.names[0])
    setupharness.usable(harness)
    with _alone():
        return _ready(harness, said)


def _ready(harness, said):
    """The harness is set up -> the exit code. What did not work is said, and the program
    is entered all the same: a chat opens with it, and it says there what is missing."""
    texts, works = setupharness.set_up(harness)
    said += texts
    return 0 if works else Stop.code


# --- setup wall -----------------------------------------------------------------------
def _wall(words, said):
    """The wall of Windows (D 6.9) is not in this version, so there is nothing to switch."""
    if not words.names:
        raise Refused("no name", option="setup wall")
    if words.names[0] not in ("on", "off"):
        raise Stop("no such word", word=words.names[0], words=["on", "off"])
    said.append(saysetup.told("no wall yet" if os.name == "nt" else "only Windows"))
    return 0


_DO = {None: _setup, "repo": _repo, "default": _default, "harness": _harness,
       "wall": _wall}

_EXPORTS = [
    "PERSONAL",
    "called",
]

__all__ = list(_EXPORTS)
