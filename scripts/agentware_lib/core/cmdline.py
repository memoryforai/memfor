"""agentware_lib.core.cmdline — what stands on a command line of `agentware` (layer: core).

Owns: Parser, which takes no shortened option on any level; the options of every
command (add_options): `--team` and `--repo` before the command word, and
`--args-file`, whose words come from a file; Line, one typed line from its words to its
end; takes_a_note(), which commands may not fall back on the default team; and
called(), our program as the line has named it.
Does NOT own: the commands and their own options (each module declares its own); which
team is meant (agentware_lib.core.config.whichteam); whether a place may be used
(agentware_lib.core.mayuse); the sentences (agentware_lib.core.saystart).
Layer deps: core -> core only (config, config.mysettings, config.sessionplace,
config.whichteam, jobrecord, orgkeys, saystart, startrecord).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Why a file with words: on Windows PowerShell hands a line to a `.cmd` file as one raw
text. After a line break the rest is lost, `%PATH%` is replaced, and the note is still
reported as saved. A file arrives as it was written. So the four words that save a text
are refused there without one: what was lost cannot be seen from in here.
"""

import argparse
import json
import os
import re
import stat
import sys
import tempfile

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.jobrecord as jobrecord
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord

ARGS_FILE = "--args-file"
#: Only a file with such a name is read, and deleted: never one of the person's own.
_FILE_NAME = re.compile(r"memfor-args-[^/\\]*\.json")

#: The commands that save a text somebody has typed.
_TEXTS = ("learn", "decide", "relate", "prefer")

#: Names the folder with what somebody has switched off, for example sending.
_SWITCHES = "AGENTWARE_CONFIG_HOME"

#: Commands that can write into a memory and still take no note of one team.
_NO_NOTE = {
    "dream": "a scheduled job",
    "checkup": "a scheduled job",
    "fleet-emit": "a run writes it at its end",
    "team": "it makes the team, or enters it",
}
#: Of these the words that take none: they only read, a hook runs them, or (pull) they
#: bring what the others wrote.
_ONLY_LOOKS = {
    "prefer": ("prefer_command", (None, "digest", "list", "scan-queue", "seed-cursor")),
    "kb-git": ("kb_git_command", ("pull",)),
}
#: These set up a memory or bring it, `kb-git pull` too.
_MAKES = ("init", "config", "team", "setup")


class Parser(argparse.ArgumentParser):
    """`--te ops` is no `--team ops`. argparse makes each sub-parser of its parent's
    class, so this holds on every level. A shortened word would change its meaning on
    the day on which a second option begins with it.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **dict(kwargs, allow_abbrev=False))


def add_options(parser):
    """Give the whole parser, when it is complete, the options of every command."""
    parser.add_argument("--team", dest="chosen_team", metavar="TEAM",
                        help="the team that the command is for (before the command)")
    parser.add_argument("--repo", dest="chosen_repo", metavar="REPO",
                        help="the repository of that team (before the command)")
    _add_args_file(parser, "take the next words from this file, a list in JSON; it is "
                           "deleted afterwards (any command takes it)")
    return parser


def _add_args_file(parser, text):
    # Never filled: Line puts the words in before argparse sees the line. It stands in
    # each parser, because "every option of every command" is read from there.
    parser.add_argument(ARGS_FILE, metavar="FILE", action=_TooLate, help=text)
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for below in dict.fromkeys(action.choices.values()):
                _add_args_file(below, argparse.SUPPRESS)


class _TooLate(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        parser.error("%s cannot stand here" % ARGS_FILE)


def takes_a_note(args, writers):
    """Does this command write a note of one team? `writers`: the handlers that can
    write into a memory. In a plain terminal it then wants to hear which team, if there
    are several: a note in the wrong memory is seen too late.
    """
    return args.func in writers and args.command not in _NO_NOTE and not _only_looks(args)


def _only_looks(args):
    word, looks = _ONLY_LOOKS.get(args.command, (None, ()))
    return word is not None and getattr(args, word) in looks


def _needs_its_team(args, note):
    """Is the team to be found before the command begins? For a note, and for `skill sync`:
    it keeps its list in the folder of the settings. The chats of a team read it in the one
    that `memfor setup` has noted, so an approval from a plain terminal has to land there.
    """
    return (note or (args.command, getattr(args, "skill_command", None))
            == ("skill", "sync")) and _knows_teams()


def _makes_a_memory(args):
    """May this command go on where no memory is yet?"""
    return args.command in _MAKES or (args.command, getattr(args, "kb_git_command", None)) \
        == ("kb-git", "pull")


class Line:
    """One line as it was typed. A `with` block of it is the time in which the command
    runs: the variables that settle() has set are gone afterwards.
    """

    def __init__(self, argv=None):
        self.typed = list(sys.argv[1:] if argv is None else argv)
        self.command = sessionplace.Command(self._as_typed(self.typed))
        self._file = None     # (path, what the system says about it)
        self._before = None   # the variables of the caller, once settle() changes them
        self._files = config.HOME_CONFIG, config.CONFIG_PATHS

    def __enter__(self):
        self.command.__enter__()
        return self

    def __exit__(self, *_):
        self.command.__exit__()
        if self._before is not None:
            os.environ.clear()
            os.environ.update(self._before)
        config.HOME_CONFIG, config.CONFIG_PATHS = self._files

    # --- the words
    def words(self):
        """The words, those of an args file in its place."""
        end = self.typed.index("--") if "--" in self.typed else len(self.typed)
        places = [i for i, word in enumerate(self.typed[:end]) if _is_args_file(word)]
        if sys._xoptions.get("memfor") == "cmd":  # so scripts/agentware.cmd starts us
            self._nothing_lost(places)
        if not places:
            return list(self.typed)
        if len(places) > 1:
            raise _refused("two args files")
        at, (_, is_, path) = places[0], self.typed[places[0]].partition("=")
        after = at + 1
        if not is_:
            path = "".join(self.typed[after:end][:1])
            after += 1
        if not path:
            raise _refused("no args file")
        return self.typed[:at] + self._from_file(path) + self.typed[after:]

    def _nothing_lost(self, places):
        """Refused for a command that saves a text, if it does not come from a file or if
        something else than its name stands beside the file."""
        front, names = _apart(self.typed)
        second = names[1] if len(names) > 1 else None
        if not names or names[0] not in _TEXTS or second in ("-h", "--help") or (
                names[0] == "prefer" and second in _ONLY_LOOKS["prefer"][1]):
            return
        is_word = names[0] == "prefer" and re.fullmatch("[a-z][a-z-]*", second)
        names = names[:2 if is_word else 1]
        at = len(front) + len(names)
        behind = at + 1 + (ARGS_FILE in self.typed[at:at + 1])  # `… FILE`, or `…=FILE`
        if places != [at] or len(self.typed) > behind:
            raise _refused("text through cmd", word=" ".join(names),
                           way=[self._as_typed(front + names) + [ARGS_FILE, "FILE"]])

    def _from_file(self, path):
        try:
            data, about = _own_file(path)
            words = json.loads(data.decode("utf-8-sig"))
            if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
                raise ValueError("it is no list of texts")
            for word in words:
                word.encode("utf-8")  # half a sign cannot be written into a note
                if "\0" in word:
                    raise ValueError("a word in it holds the sign 0")
                if _is_args_file(word):
                    raise ValueError("it names a second file")
        except OSError as exc:
            raise _refused("args file", path=path,
                           reason=exc.strerror or str(exc)) from None
        except (ValueError, RecursionError) as exc:  # not UTF-8, no JSON, or as above
            raise _refused("args file", path=path, reason=str(exc)) from None
        self._file = os.path.abspath(path), about
        return words

    def done(self, code):
        """The command has ended with `code`. After a success its file goes; after a
        failure it stays, so that nothing has to be written twice. A refusal that some
        part has taken for "no memory" ends the command here."""
        if self.command.refused:
            raise self.command.refused
        if self._file and not code:
            path, about = self._file
            try:
                if os.path.samestat(os.lstat(path), about):
                    os.unlink(path)
            except OSError:  # gone already, or an editor holds it: the command is done
                pass
        return code

    # --- the team
    def settle(self, args, writers):
        """Find the memory of this command where only the command line knows it: a team
        was typed, or a note is to be saved. Every other command finds it when it asks
        for its memory.
        """
        typed = _typed_words(args)
        if args.command == "team":
            self._one_repository(args, typed)
        inside = bool(os.environ.get(startrecord.VARIABLE))
        note = takes_a_note(args, writers)
        self._tell(args, writers)
        if args.command == "team" and not inside and typed.repo and not typed.team:
            self._take_repository(typed.repo)
        elif any(typed) or _needs_its_team(args, note):
            choice = whichteam.decide(whichteam.SAVE if note else whichteam.READ, typed,
                                      self._as_typed(self.typed), args.command == "team")
            self._take(choice)
        if inside and args.command in ("recall", "fleet") and args.team:
            self._only_this_team(args)

    def _tell(self, args, writers):
        """What this command is, for everybody who asks for the memory while it runs."""
        self.command.makes = _makes_a_memory(args)
        # Whoever has locked a team stops a pull too: it changes the notes in the folder.
        self.command.writes = args.func in writers and (
            args.command == "kb-git" or not _only_looks(args))

    def _as_typed(self, words):
        """With the program in front, as it was called."""
        return [called("agentware")] + words

    def _take(self, choice):
        """Hand the choice to the rest of this process, and to the programs it starts,
        in the names that every part of the engine asks for its memory."""
        if choice.way == "team":
            switches = None if os.environ.get(_SWITCHES, "").strip() else choice.switches
            self._set(AGENTWARE_KNOWLEDGE_DIR=choice.memory,
                      AGENTWARE_ORG_ROOT=choice.root,
                      AGENTWARE_TEAM=os.path.basename(choice.memory),
                      AGENTWARE_USER_HANDLE=choice.me,
                      AGENTWARE_CONFIG_HOME=switches)
            if switches:
                # This process has read the variable when it began, and sending that
                # somebody has switched off has to stay off here too.
                config.HOME_CONFIG = os.path.join(switches, "config.env")
                config.CONFIG_PATHS = (config.HOME_CONFIG,) + tuple(config.CONFIG_PATHS[1:])
        elif choice.way == "flat":
            self._set(AGENTWARE_KNOWLEDGE_DIR=choice.memory)

    def _set(self, **names):
        """An empty value takes nothing away. What named another team is taken out: an
        ended start, and a variable that lost against the typed word."""
        if self._before is None:
            self._before = dict(os.environ)
        if os.environ.get(startrecord.VARIABLE):
            for name in jobrecord.OF_A_CHAT:  # the chat of that start is over as well
                os.environ.pop(name, None)
        for name in (startrecord.VARIABLE, "MEMFOR_TEAM", "MEMFOR_REPO"):
            os.environ.pop(name, None)
        os.environ.update((name, value) for name, value in names.items() if value)

    def _one_repository(self, args, typed):
        """`team create` has a `--repo` of its own, behind the command."""
        own = getattr(args, "repo", None)
        if own and typed.repo and own != typed.repo:
            raise _refused("two answers", one="--repo", first=typed.repo, other="--repo",
                           second=own, ways=[{"--repo": own}],
                           line=self._as_typed(self.typed))

    def _take_repository(self, name):
        """`agentware --repo work team create ops`: a team that is not there yet. A
        memory that nobody has entered here yet has no name, so its folder counts too."""
        try:
            data = mysettings.load() or {}
            if name and name not in data.get("repositories", {}) and os.path.isfile(
                    os.path.join(name, *orgkeys.ORG_REGISTRY_REL.split("/"))):
                folder, me = mysettings.real_folder(name), None
            else:
                there = mysettings.Repository(data, mysettings.the_repository(data, name))
                there.registry()
                folder, me = there.folder, there.me
        except mysettings.Unusable as exc:
            known = exc.parts.get("repositories", ())
            raise _refused(mysettings.situation(exc, None), **dict(
                exc.parts, line=self._as_typed(self.typed), n=len(known),
                each=[{"--repo": one} for one in known])) from None
        self._set(AGENTWARE_ORG_ROOT=folder, AGENTWARE_USER_HANDLE=me)
        os.environ.pop(config.CONFIG_KEY, None)

    def _only_this_team(self, args):
        """`recall --team`, `fleet … --team`: inside a session only its own team, by
        whatever name. The entries and the runs carry the name of the folder."""
        choice = whichteam.decide(whichteam.READ, whichteam.Typed(args.team),
                                  self._as_typed(["--team", args.team]
                                                 + _without_team(self.typed)))
        if choice.way == "session":
            args.team = os.path.basename(choice.memory)


def called(name):
    """Our program as this line has named it. Its bare name if another program runs us."""
    first = sys.argv[0] or ""
    ours = re.sub(r"\.(cmd|exe|py)$", "", os.path.basename(first)) == name
    return first if ours else name


def _typed_words(args):
    """What stands before the command. An empty word is a mistake, not a missing one:
    `--team "$T"` without a T would go to the default team."""
    typed = whichteam.Typed(args.chosen_team, args.chosen_repo)
    for option, word in (("--team", typed.team), ("--repo", typed.repo)):
        if word is not None and not word.strip():
            raise _refused("no name", option=option)
    return typed


def _apart(words):
    """(`--team NAME` and `--repo NAME`, the words from the command on)."""
    at = 0
    while at < len(words) and words[at].partition("=")[0] in ("--team", "--repo"):
        at += 1 if "=" in words[at] else 2
    return words[:at], words[at:]


def _knows_teams():
    """Has somebody typed `memfor setup` here, or set a variable that names a team?"""
    return mysettings.is_there() or any(
        os.environ.get(name, "").strip(startrecord.SPACE)
        for name in ("MEMFOR_TEAM", "MEMFOR_REPO"))


def _without_team(words):
    """The words without any `--team NAME`, up to `--`."""
    out, rest = [], iter(words)
    for word in rest:
        if word == "--":
            return out + [word] + list(rest)
        if word == "--team":
            next(rest, None)
        elif not word.startswith("--team="):
            out.append(word)
    return out


# --- the file with words -------------------------------------------------------------
def _is_args_file(word):
    return word == ARGS_FILE or word.startswith(ARGS_FILE + "=")


def _refused(situation, **parts):
    refused = startrecord.Refused(situation, **parts)
    refused.doing = saystart.SAVE  # the words for which there is such a file save
    return refused


def _own_file(path):
    """(bytes, what the system says) of a file that may be read here and deleted: an
    ordinary one of this person, with our name, in the folder for temporary files.
    ValueError with the reason for any other.
    """
    folder, name = os.path.split(os.path.abspath(path))
    if not _FILE_NAME.fullmatch(name):
        raise ValueError("its name is not memfor-args-….json")
    if not os.path.samefile(folder, tempfile.gettempdir()):
        raise ValueError("it does not lie in %s" % tempfile.gettempdir())
    # A link would lead to another file, and a pipe would let us wait for ever.
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise ValueError("it is no ordinary file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as f:
        about = os.fstat(f.fileno())
        if not stat.S_ISREG(about.st_mode):
            raise ValueError("it is no ordinary file")
        if hasattr(os, "getuid") and about.st_uid != os.getuid():
            raise ValueError("it belongs to somebody else")
        return f.read(), about


_EXPORTS = [
    "ARGS_FILE",
    "Parser",
    "add_options",
    "takes_a_note",
    "called",
    "Line",
]

__all__ = list(_EXPORTS)
