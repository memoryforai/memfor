"""agentware_lib.ops.startcmd — `memfor [FOLDER]`: opens a chat (layer: ops).

Owns: called(), the line of `memfor` from its words to the exit code of the harness; what
a word there means (_Line); the project of a start (project_of); environment(), what the
harness gets of the calling shell, and the one named list of what it does not get;
open_harness(), which this program becomes, for a run too (ops.runstart); and
open_child(), the only place that starts a harness on Windows.
Does NOT own: which team, harness and memory are meant (agentware_lib.core.config.
whichteam); the record (core.startrecord); may this person open it (core.mayuse); the
options of each harness (ops.harnessopts); what waits in the memory (ops.kbgit); the sentences (core.saystart); the words that memfor keeps for itself (core.teamname); the
other commands of `memfor`, whose modules `scripts/memfor` names.
Layer deps: ops -> core, ops (gitenv, gitlists, harnessopts, kbgit).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A start decides everything before it writes anything: a refusal leaves no file behind.
Then the program becomes the harness (on macOS and Linux) or waits for it (on Windows),
so that the number of its process, which stands in the record, stays the right one.
"""

import difflib
import importlib
import os
import signal
import subprocess
import sys

import agentware_lib.core.cmdline as cmdline
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.paths as paths
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamname as teamname
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlists as gitlists
import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.kbgit as kbgit

Refused = startrecord.Refused

OPTIONS = ("--team", "--repo", "--harness", "--role")
ROLES = harnessopts.PERSONAS
#: Words that are settings, no commands (D 3.2, 3).
_SETTINGS = ("team", "repo", "harness", "project")

#: Windows cannot turn one program into another: there memfor waits for the harness.
WAITS = os.name == "nt"

#: What a harness does NOT get of the calling shell. Only names: what a variable of
#: another name says, a token or a model, is the person's own business. gitlists.PLACES
#: stay: without them a save of the chat sends what the person's git ignores.
#: Everything that begins so.
_GONE_BEGINNINGS = ("MEMFOR_", "GIT_")
#: What our own .cmd file has set, for itself: in a chat `cmd /c gradlew` has to go on
#: finding the file in the open folder. A value of the person stays.
_CMD = ("NODEFAULTCURRENTDIRECTORYINEXEPATH", "memfor")
_GONE = frozenset((
    "BASH_ENV",
    # A place or a person, by the names of before.
    "AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT", "AGENTWARE_TEAM",
    "AGENTWARE_CONFIG_HOME", "AGENTWARE_USER_HANDLE", "AGENTWARE_CLI",
    "AGENTWARE_INVOKED_FROM",
    # The marks of a chat around this one.
    "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_EXECPATH", "CLAUDE_CODE_AGENT",
    "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS", "CLAUDE_CODE_PERSONS_COREDUMP_FILTER",
    "CLAUDE_PID", "CLAUDE_EFFORT", "AI_AGENT", "CLAUDE_PROJECT_DIR", "CLAUDE_ENV_FILE",
    "CODEX_THREAD_ID", "CODEX_CI", "CODEX_SANDBOX", "CODEX_SANDBOX_NETWORK_DISABLED",
    "CODEX_SESSION_ID", "CODEX_TOOL_CALL_ID", "CODEX_PERMISSION_PROFILE", "CODEX_VERSION",
    "CODEX_MANAGED_BY_NPM", "CODEX_MANAGED_PACKAGE_ROOT",
    "CODEX_APPLY_PATCH_PRESERVE_LINE_ENDINGS",
    # With these our hooks do not run.
    "CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_SAFE_MODE",
))

HELP = """usage: memfor [FOLDER] [--team TEAM] [--harness claude|codex] [--repo REPO]
              [--role work|plan] [-- WORDS]
       memfor status [--json]
       {setup}

Opens a chat that remembers, in this folder or in FOLDER.

  FOLDER       your project; written with a slash, a dot or ~, for example ./shop
  --team       the team whose memory it uses; work/ui is team ui in repository work
  --repo       the repository of that team
  --harness    the program that opens
  --role       work (without a word) or plan
  WORDS        go to the harness as they are, for example a first message
  status       says where your notes go, and what is not in git or not sent yet
  setup        sets memfor up on this computer; it can be typed again at any time

MEMFOR_TEAM, MEMFOR_REPO and MEMFOR_HARNESS mean the same as the options.
""".replace("{setup}", " ".join(("memfor", "setup", "[--help]")))


def called(argv=None, commands=None):
    """Run one line of `memfor` and return its exit code.

    `commands`: {word: the module whose called(argv) does it}.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    line = _Line(argv, commands or {})
    try:
        said = line.read()
        if said is not None:
            sys.stdout.write(said)
            return 0
        if line.command:
            return importlib.import_module(line.commands[line.command]).called(line.others)
        return _start(line)
    except Refused as refused:
        refused.doing = saystart.START
        refused.parts.setdefault("line", line.typed)
        sys.stderr.write("%s\n" % refused)
        return refused.code


# --- the words -----------------------------------------------------------------------
class _Line:
    """The words of one line, and what they mean."""

    def __init__(self, argv, commands):
        end = argv.index("--") if "--" in argv else len(argv)
        self.typed = (cmdline.called("memfor"),) + tuple(argv)
        self.commands = commands
        self.head, self.words = argv[:end], argv[end + 1:]
        self.chosen = {}      # {option: its last value}
        self.folder = None    # as typed
        self.command, self.others = None, []

    def read(self):
        """Understand the line. The text of --help or --version, or None. No file is
        read before one of these is answered; every other wrong word is refused.
        """
        rest = list(self.head)
        while rest and not self.command:
            word = rest.pop(0)
            about = self._about(word)
            if about:
                return about
            if word.partition("=")[0] in OPTIONS:
                self._choose(word, rest)
            elif word.startswith("-"):
                self._no_option(word, rest)
            elif self.folder is None and word in self.commands:
                at = len(self.head) - len(rest)  # its place in the typed line
                self.command = word
                self.others = list(self.typed[1:at] + self.typed[at + 1:])
            else:
                self._bare(word, rest)
        if self.chosen.get("--role", "work") not in ROLES:
            raise Refused("no role", word=self.chosen["--role"],
                          each=[{"--role": role} for role in ROLES])
        return None

    def _about(self, word):
        """What is answered to --help and --version, else None."""
        plain = self.folder is None  # behind a folder `help` is a word of a sentence
        if word in ("-h", "--help") or (word == "help" and plain):
            return HELP
        if word == "--version" or (word == "version" and plain):
            return "memfor has no version number yet. This copy lies in %s\n" % paths.REPO_ROOT
        return None

    def _choose(self, word, rest):
        """An option of ours, with its value. The last one counts."""
        option, is_, value = word.partition("=")
        if not is_:
            value = rest.pop(0) if rest and not rest[0].startswith("-") else ""
        if not value.strip():
            raise Refused("no name", option=option)
        self.chosen[option] = value

    def _bare(self, word, rest):
        """A word that is no option and no command: the folder, or a mistake."""
        if self.folder is not None:
            self._sentence([word] + rest)
        if not word.strip():
            raise Refused("no name", option="the folder")
        if _is_path(word):
            if word in self._teams():
                raise Refused("team or folder", word=word, as_team=self._as("--team", word),
                              as_folder=self._as("./" + word) if _is_dir(word) else None)
            self.folder = word
            return
        if word in _SETTINGS:
            self._setting(word, rest)
        if word in teamname.RESERVED:
            raise Refused("not yet", word="memfor " + word)
        if " " in word or any(not w.startswith("-") for w in rest):
            self._sentence([word] + rest)
        self._one_word(word)

    # --- the refusals
    def _as(self, *words):
        """The line with the options so far and these words."""
        front = [w for pair in self.chosen.items() for w in pair if words[:1] != pair[:1]]
        return [("memfor",) + tuple(front) + words]

    def _one_word(self, word):
        rows = {"as_folder": self._as("./" + word) if _is_dir(word) else None,
                "as_team": self._as("--team", word) if word in self._teams() else None,
                "as_harness": (self._as("--harness", word)
                               if word in saystart.HARNESSES else None)}
        near = _near(word, list(self.commands) + ["help", "version"])
        if near and not any(rows.values()):
            rows["meant"] = [("memfor", near)]
        if not any(rows.values()):
            raise Refused("nothing of this name", word=word)
        raise Refused("no word", word=word, **rows)

    def _sentence(self, words):
        """`memfor why does the login fail`: somebody talks to memfor."""
        folder = () if self.folder is None else (self.folder,)
        raise Refused("not a sentence", open=self._as(*folder),
                      message=self._as(*folder + ("--", " ".join(words + self.words))))

    def _setting(self, word, rest):
        """`memfor harness codex`: the line that does it."""
        does = ("memfor", "setup", word) + tuple(rest)
        if word == "team":
            name = next((w for w in rest if not w.startswith("-")), None)
            does = self._as("--team", name)[0] if name in self._teams() else (
                "agentware", "team", "create", name or "NAME")
        elif word == "project":  # a setting of a project comes with a later version
            raise Refused("not yet", word="a setting for one project")
        elif len(rest) < 1:
            does += ("claude",) if word == "harness" else ("NAME", "FOLDER")
        raise Refused("is set elsewhere", word=word, does=[does])

    def _no_option(self, word, rest):
        """`--ops`, `--codex`, a shortened option, or one of the harness."""
        name = word.partition("=")[0]
        plain = name.lstrip("-")
        near = _near(name, OPTIONS + ("--help", "--version"), 0.75) or next(
            (o for o in OPTIONS if len(name) > 2 and o.startswith(name)), None)
        if plain in saystart.HARNESSES:
            line = self._as("--harness", plain)
        elif plain in self._teams():
            line = self._as("--team", plain)
        elif near:
            line = self._as(*[near + word[len(name):]] + rest)
        else:
            folder = () if self.folder is None else (self.folder,)
            raise Refused("no option", option=name, passed_on=self._as(
                *folder + ("--", word) + tuple(rest + self.words)))
        raise Refused("no option", option=name, meant=line)

    def _teams(self):
        """The names under which my teams can be typed; none if the settings cannot be
        read: the wrong word is told, not the settings."""
        try:
            data = mysettings.load() or {}
        except mysettings.Unusable:
            return set()
        return {n for t in mysettings.teams(data)
                for n in (t.name, "%s/%s" % (t.repository, t.name))}


def _is_path(word):
    """A slash, a dot or `~` make a word a folder (D 3.2, 1)."""
    return any(sign in word for sign in "/.~") or (os.sep in word)


def _is_dir(word):
    return os.path.isdir(os.path.expanduser(word))


def _near(word, words, least=0.6):
    return next(iter(difflib.get_close_matches(word, words, 1, least)), None)


# --- the start -----------------------------------------------------------------------
def _start(line):
    """From the decision to the exit code of the harness. The options may refuse, too:
    the record is then taken back, and what was written beside it."""
    role = line.chosen.get("--role", "work")
    typed = whichteam.Typed(*[line.chosen.get(o) for o in ("--team", "--repo", "--harness")])
    project = project_of(line.folder)
    choice = whichteam.decide(whichteam.START, typed, line.typed)
    programs_are_there(choice)
    given = whichteam.for_record(choice, KIND="chat", ROLE=role, PROJECT=project)
    if choice.way == "session":
        given["PARENT"] = startrecord.current()["ID"]
    mayuse.may_start(given)
    try:
        startrecord.clean_up()
    except OSError:  # what is old can go at the next start
        pass
    try:
        record = startrecord.write(given)
    except OSError as exc:
        raise Refused("no record", reason=exc.strerror or str(exc)) from None
    opened = False
    try:
        wanted = harnessopts.options(record, project, role, line.words)
        env = environment(record, project, wanted.environ)
        say_start(choice, record, wanted.says)
        code = open_harness([choice.program] + list(wanted.argv), env)
        opened = True
        return code
    except OSError as exc:
        raise Refused("not opened", harness=saystart.HARNESSES[choice.harness],
                      reason=exc.strerror or str(exc)) from None
    finally:
        if not opened:
            startrecord.forget(record)


def project_of(folder):
    """The full path of the project, "" for none. Home, what lies above it and the
    engine are none (D 7.1, 6): there the chat would see everything.
    """
    wanted = os.path.expanduser(folder) if folder else "."
    if folder and not os.path.isdir(wanted):
        message = ("memfor", "--", folder)
        raise Refused("no folder", path=os.path.abspath(wanted),
                      message=[message] if " " in folder else None)
    try:
        real = mysettings.real_folder(wanted)
    except OSError as exc:  # locked, or somebody has deleted the folder of this terminal
        if not folder and linkedpath.here() is None:
            raise Refused("folder removed") from None
        raise Refused("file unreadable", path=wanted if folder else os.environ.get("PWD", "."),
                      reason=exc.strerror or str(exc)) from None
    above = os.path.realpath(os.path.expanduser("~"))
    none = [paths.REPO_ROOT, os.path.join(os.path.splitdrive(real)[0], os.sep)]
    while above not in none:
        none.append(above)
        above = os.path.dirname(above)
    return "" if any(mysettings.same_folder(real, one) for one in none) else real


def programs_are_there(choice):
    """The harness of a session was looked for long ago. And jq."""
    if not os.path.isfile(choice.program or ""):
        raise Refused("program gone", harness=saystart.HARNESSES[choice.harness],
                      word=choice.harness, path=choice.program)
    jq_is_there()


def jq_is_there():
    """Without it our hooks say nothing and record nothing. `setup` asks too: it must not
    say that a chat can be opened, and the first one is refused."""
    if gitenv.find_program("jq", os.environ) is None:
        install = _install_line("jq")
        raise Refused("no jq", install=[install] if install else None)


def _install_line(name):
    """How this system installs a program, or None."""
    if os.name == "nt":
        return "winget", "install", "-e", "--id", "jqlang.jq"
    if sys.platform == "darwin":
        return "brew", "install", name
    for manager, words in (("apt-get", ("install",)), ("dnf", ("install",)),
                           ("pacman", ("-S",)), ("zypper", ("install",)), ("apk", ("add",))):
        if gitenv.find_program(manager, os.environ):
            return ("sudo", manager) + words + (name,)
    return None


def say_start(choice, record, more=()):
    """M1. The team stands there only if there are several memories. Below it, what waits
    in this memory: as `memfor status` says it, as long as it is so."""
    try:
        settings = mysettings.load()
    except mysettings.Unusable:
        settings = None
    team = choice.team if mayuse.others(record, settings) else None
    said = [saystart.start_line(record["PROJECT"], record["HARNESS"], team, choice.why,
                                by=choice.by)]
    said += list(more) + [say.saved(situation, **parts)
                          for situation, parts in kbgit.what_waits(record["MEMORY"])]
    sys.stderr.write("".join(line + "\n" for line in said))


# --- the harness ---------------------------------------------------------------------
def environment(record, project, more=None, outside=None):
    """The variables of the harness: those of the calling shell without the named list,
    then `more` of its options, then what this start hands over. The last wins.
    """
    env = dict(os.environ if outside is None else outside)
    for name in list(env):
        known = name.upper() if os.name == "nt" else name  # there `Git_Dir` is GIT_DIR
        if known not in gitlists.PLACES and (
                known in _GONE or known.startswith(_GONE_BEGINNINGS)
                or (known, env[name]) == _CMD):
            del env[name]
    engine = record["ENGINE"]
    given = dict(more or {}, **startrecord.handover(record))
    given["AGENTWARE_INVOKED_FROM"] = project or None
    given["PATH"] = os.pathsep.join(
        filter(None, (os.path.join(engine, "scripts"), env.get("PATH", os.defpath))))
    if "PWD" in env:
        given["PWD"] = engine
    for name, value in given.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return env


def open_harness(words, env):
    """Open the harness in the folder of the engine: only there persona, skills and
    rules load. Returns its exit code, on macOS and Linux only if it could not start.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    if WAITS:
        return open_child(words, paths.REPO_ROOT, env)
    os.chdir(paths.REPO_ROOT)
    # Python has told the system to ignore these two, and a program inherits that:
    # in the shells of the chat `yes | head` would never end.
    for name in ("SIGPIPE", "SIGXFSZ"):
        signal.signal(getattr(signal, name), signal.SIG_DFL)
    return os.execve(words[0], words, env)


def open_child(words, folder, env):
    """Start a harness and wait for it: its exit code. The only place that does so."""
    # Ctrl-C is meant for the harness. This program gets it too, and goes on waiting.
    before = {}
    for name in ("SIGINT", "SIGBREAK"):
        if hasattr(signal, name):
            before[name] = signal.signal(getattr(signal, name), lambda *_: None)
    try:
        code = subprocess.Popen(words, cwd=folder, env=env).wait()
    finally:
        for name, handler in before.items():
            signal.signal(getattr(signal, name), handler)
    if code < 0:  # ended by a signal: as a shell says it
        return 128 - code
    # Windows has codes that an exit() of Python takes for too large.
    return code - 2 ** 32 if code > 0x7fffffff else code


_EXPORTS = [
    "OPTIONS",
    "HELP",
    "called",
    "project_of",
    "programs_are_there",
    "say_start",
    "environment",
    "open_harness",
    "open_child",
]

__all__ = list(_EXPORTS)
