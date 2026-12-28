"""agentware_lib.ops.namedplaces — which places does a tool call name? (layer: ops).

Owns: check(), which refuses a call of a tool that names another memory, a chat of another
team, a file of memfor itself, or on Windows a program outside of the session; Lock, what
it compares with.
Does NOT own: which places are closed (ops.closedplaces); when it is asked and how a
harness hears the answer (ops.gate); the sentences (core.saystart).
Layer deps: ops -> core (config.mysettings, orgkeys, paths, startrecord) and
ops.closedplaces.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A GUARD, NO WALL. It reads the text of a command; it does not run it. It finds a place in
quotes, behind `~`, `$HOME` or a link, relative to a folder that the same command enters,
with a pattern in it, and in the code behind `python3 -c`. It does not find one that a
program puts together, reads from a file or decodes. It stops mistakes, not intent.

Refused is what NAMES a closed place, or the folder in which all teams lie; and what
SEARCHES from a folder above one. `ls ~` names nothing and goes through.
"""

import collections
import fnmatch
import functools
import os
import re
import socket
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.closedplaces as closedplaces

Refused = startrecord.Refused

WINDOWS = os.name == "nt"
#: On a Mac and on Windows one folder can be written in capital or in small letters.
_FOLDS = WINDOWS or sys.platform == "darwin"

#: Inputs of a tool that are a text for people or for a file, never a place.
_TEXTS = frozenset(("content", "old_string", "new_string", "new_source", "prompt",
                    "description", "message", "query", "questions", "todos", "plan",
                    "pattern"))
#: Inputs that a shell or another program runs.
_CODE = ("command", "cmd", "script", "code")
#: So many different words of one command are looked at one by one. The full path of a
#: closed place is found in any length.
_MOST_WORDS = 3000

#: Between two commands of a line, and between two words.
_NEXT = re.compile(r"&&|\|\||[;|&\n]")
_SPLIT = re.compile(r"[\s()<>{},`]+")
_PATTERN = re.compile(r"[*?\[]")
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")

#: Programs that go through everything below a folder.
_SEARCH = re.compile(
    r"(?:^|[\s/(])(?:"
    r"(?:rg|ag|ack|fd|fdfind|find|tree|rsync|tar|zip|7z|robocopy|xcopy|os\.walk|findstr)\b"
    r"|[ef]?grep\b.*\s(?:-[a-zA-Z]*[rR]|--(?:dereference-)?recursive|--directories=recurse)"
    r"|(?:ls|dir)\b.*\s(?:-[a-zA-Z]*R|--recursive|/s)"
    r"|(?:cp|scp)\b.*\s(?:-[a-zA-Z]*[rRa]|--recursive|--archive)"
    r"|(?:Get-ChildItem|gci|dir|ls|Copy-Item|cpi)\b.*\s-r)"
    r"|\b(?:rglob|glob|walk|scandir|readdir(?:Sync)?|File::Find|Dir\.glob|os\.listdir)\b",
    re.I | re.S)
#: Behind these stands the folder from which a program reads its other words.
_FROM_THERE = ("-C", "--directory", "--cwd", "--prefix", "--work-tree")
_ENTER = ("cd", "pushd", "chdir", "set-location", "sl", "push-location")

#: Words of git that print or write the text of files.
_GIT_SHOWS = ("show", "diff", "difftool", "cat-file", "archive", "bundle", "fast-export",
              "format-patch", "blame", "annotate", "stash", "worktree", "whatchanged")
#: `git log` tells who saved and when. With these it shows the texts too.
_GIT_LOG_SHOWS = re.compile(r"-(?:p|u|c|m|S.*|G.*|L.*)|--(?:patch|cc|raw|stat|name-).*")

#: Below the folder of Claude Code: what belongs to one chat, whose number is in the path.
_BY_CHAT = ("projects", "file-history", "todos", "tasks", "debug", "session-env")

#: What starts a program for the session that is no child of it (Windows).
_OUTSIDE = re.compile(
    r"\b(?:schtasks|(?:Register|Start)-ScheduledTask|Win32_Process\b.*\bCreate"
    r"|wmic\b.*\bprocess\b.*\bcall\b.*\bcreate)\b", re.I | re.S)
_EXPLORER = re.compile(r"\bexplorer(?:\.exe)?\b\s*([^;|&\n]*)", re.I)
_NETWORK = re.compile(r"(?:^|[\s=(,;'\"])(?://\?/unc|//\./unc|/)/([^/\s'\"]+)/", re.I)


class Lock(collections.namedtuple("Lock", "record closed mine repo settings")):
    """What one session may not name. `repo`: my repository, or None if no other team
    lies in it."""

    @classmethod
    def of(cls, record, settings):
        closed = closedplaces.closed(record, settings)
        repo = os.path.realpath(record["REPO"])
        mine = [os.path.realpath(record["MEMORY"]),
                os.path.join(repo, orgkeys.ORG_SHARED_DIR),
                os.path.join(repo, *orgkeys.ORG_REGISTRY_REL.split("/"))]
        teams = os.path.join(repo, orgkeys.ORG_TEAMS_DIR)
        shared = any(closedplaces.below(place, teams) for place in closed)
        closed += sorted(closedplaces.foreign_skills(record).values())
        closed += closedplaces.chat_texts("codex") + closedplaces.chat_texts("claude")[1:]
        return cls(record, closed, mine, repo if shared else None, settings)

    def refuse(self, situation, **parts):
        raise Refused(situation, memory=self.record["MEMORY"], **parts)


def check(tool, given, cwd, lock, chat=""):
    """Refused if this call names a place that is closed to the session.

    `given`: the input of the tool. `cwd`: its folder. `chat`: the number of this chat.
    """
    look = _Look(lock, cwd, chat)
    if tool == "Skill" and given.get("skill") in closedplaces.foreign_skills(lock.record):
        lock.refuse("other memory", path=given["skill"])
    for name, value in _strings(given):
        if name in _CODE:
            look.command(value)
        elif name not in _TEXTS and _may_be_path(name, value):
            look.path(value, searches=tool in ("Grep", "Glob"))
    if tool in ("Grep", "Glob") and not given.get("path"):
        look.searched(cwd, cwd)
    if tool == "Glob" and isinstance(given.get("pattern"), str):
        look.path(os.path.join(given.get("path") or cwd, given["pattern"]))


def _strings(given, name=""):
    """(name, text) of everything in the input of a tool, however deep."""
    if isinstance(given, str):
        yield name, given
    elif isinstance(given, dict):
        for key, value in given.items():
            yield from _strings(value, key)
    elif isinstance(given, list):
        for value in given:
            yield from _strings(value, name)


def _may_be_path(name, text):
    return "\n" not in text and len(text) < 4096 and (
        re.search(r"path|file|folder|dir|cwd|root|uri", name, re.I) is not None
        or re.match(r"[/~$\\]|[A-Za-z]:[\\/]|file:", text) is not None)


# --- the text as the shell will read it --------------------------------------------
_NAMED = re.compile(r"\$\{(\w+)[^}]*\}|\$env:(\w+)|\$(\w+)|%(\w+)%", re.I)
_HOME = re.compile(r"(^|[\s'\"=:(<>|;&,`])~(?=[/\\\s'\";|&)`]|$)")


def _filled(text):
    """With the values of the variables that the session has, and the home folder."""
    def value(match):
        name = next(filter(None, match.groups()))
        found = os.environ.get(name)
        return match.group() if found is None or "\n" in found else found
    home = os.path.expanduser("~")
    return _HOME.sub(lambda m: m.group(1) + home, _NAMED.sub(value, text))


def _bare(text):
    """Without quotes. A backslash is a sign of the path on Windows, else it only hides
    the next sign from the shell."""
    text = re.sub(r"[\"'^]" if WINDOWS else r"[\"']", "", text)
    if not WINDOWS:
        return re.sub(r"\\(.)", r"\1", text.replace("\\\n", ""))
    text = re.sub(r"\\+", lambda m: "//" if len(m.group()) > 1 else "/", text)
    # Git Bash says /c/notes for C:\notes.
    return re.sub(r"(^|[\s=(:,])/([A-Za-z])(?=/)", r"\1\2:", text)


def _below(path, folder):
    """closedplaces.below, and on a Mac without a look at capital letters: a real path
    has them there as they were typed."""
    return closedplaces.below(_fold(path), _fold(folder))


def _fold(path):
    return path.lower() if _FOLDS else path


def _plain(path):
    """A path as it is compared inside a text."""
    return _fold(path.replace(os.sep, "/"))


class _Look:
    """One call of a tool."""

    def __init__(self, lock, cwd, chat):
        self.lock, self.cwd, self.chat = lock, os.path.realpath(cwd or os.getcwd()), chat
        self.shell = False      # is it a command that is looked at?

    # --- one path
    def path(self, text, searches=False):
        text = re.sub(r"^file:(//)?", "", _filled(text))
        if WINDOWS:
            self.network(text)      # and `/C:/notes` of an address, `\\?\C:\notes`
            text = re.sub(r"^(?:/|[\\/]{2}[?.][\\/])(?=[A-Za-z]:)", "", text)
        place = os.path.join(self.cwd, os.path.expanduser(text))
        self.place(place, text)
        if searches:
            self.searched(place, text)

    def place(self, path, shown):
        """Refused if this path is closed, or if a pattern in it fits a closed one."""
        if _PATTERN.search(path) and not os.path.lexists(path):
            return self.pattern(path, shown)
        real = os.path.realpath(path)
        lock = self.lock
        if any(_below(real, mine) for mine in lock.mine):
            return None
        if any(_below(real, place) for place in lock.closed):
            lock.refuse("other memory", path=shown)
        if lock.repo and _fold(real) in map(_fold, (
                lock.repo, os.path.join(lock.repo, orgkeys.ORG_TEAMS_DIR))):
            lock.refuse("above a memory", path=shown)
        if self.shell:
            self.of_memfor(real, shown)
        return self.of_a_chat(real, shown)

    def of_memfor(self, real, shown):
        """memfor's own folder, in a command: nobody sees there whether it only reads. The
        file tools may read it, and a rule of the start keeps them from writing. My
        private files in it are for my team."""
        home = os.path.realpath(paths.memfor_home())
        private = os.path.join(home, "private")
        if _below(real, home) and not _below(
                real, os.path.join(private, self.lock.record["TEAM_ID"])):
            self.lock.refuse("file of memfor", path=shown)

    def of_a_chat(self, real, shown):
        """What was said in another chat: only if that one is known as my team's."""
        home = closedplaces.harness_home("claude")
        roots = [os.path.join(home, name) for name in _BY_CHAT]
        inside = [root for root in roots if _below(real, root)]
        if not inside:
            found = re.search(r"[/\\]claude(?:-\d+)?[/\\][^/\\]+[/\\](%s)" % _UUID.pattern, real)
            numbers = [found.group(1)] if found else None
        else:
            numbers = _UUID.findall(os.path.relpath(real, inside[0]).lower())
        if numbers is None or numbers and self.is_mine(numbers[0]):
            return
        self.lock.refuse("chats of all", path=shown)

    @functools.lru_cache(maxsize=None)
    def is_mine(self, number):
        if number == self.chat:
            return True
        try:
            known = startrecord.chat(number)
        except Refused:
            return False
        return bool(known) and known["TEAM_ID"] == self.lock.record["TEAM_ID"]

    def pattern(self, path, shown):
        """`/home/ana/w*/teams/u?`: does it fit a closed place, step by step?"""
        path = os.path.normpath(path)
        before = path[:_PATTERN.search(path).start()].rpartition(os.sep)[0] or os.sep
        self.place(before, shown)       # there may be a link in it
        path = os.path.realpath(before) + path[len(before.rstrip(os.sep)):]
        steps = _plain(path).split("/")
        chats = closedplaces.chat_texts("claude")[0]
        for place in self.lock.closed + [paths.memfor_home(), chats]:
            wanted = _plain(place).split("/")
            if "**" in steps:
                at = steps.index("**")
                fits, enough = zip(steps[:at], wanted), True
            else:
                fits, enough = zip(steps, wanted), len(steps) >= len(wanted)
            if enough and all(fnmatch.fnmatchcase(w, s) for s, w in fits):
                self.lock.refuse("above a memory", path=shown)

    # --- a search
    def searched(self, place, shown):
        """Refused if everything below this folder is read and a closed place is in it."""
        real = os.path.realpath(place)
        inside = self.lock.closed + [closedplaces.chat_texts("claude")[0]]
        if any(_below(c, real) and os.path.lexists(c) for c in inside):
            self.lock.refuse("above a memory", path=shown)

    # --- a command
    def command(self, text):
        self.shell = True
        whole = _bare(_filled(text))
        if WINDOWS:
            self.outside(whole)
            self.network(whole)
        self.named_in_full(whole)
        here, entered, seen = self.cwd, [self.cwd], 0
        for part in _NEXT.split(whole):
            words = [w for w in _SPLIT.split(part) if w]
            seen += len(words)
            if not words or seen > _MOST_WORDS:
                continue
            places = self.words(words, [here] + [e for e in entered if e != here])
            if words[0].lower() in _ENTER:
                here = places[0] if places else os.path.expanduser("~")
                entered.append(here)
                continue
            entered += [p for p in places if os.path.isdir(p) and p not in entered][:8]
            self.reads_below(part, places or [here])
            self.git(words, here)

    def reads_below(self, part, places):
        if _SEARCH.search(part):
            for place in places:
                self.searched(place, place)

    def named_in_full(self, whole):
        whole = _plain(whole)
        for place in self.lock.closed:
            if re.search(re.escape(_plain(place)) + r"(?=$|[/\s;|&()<>{},:\]=@#*?\[`])", whole):
                self.lock.refuse("other memory", path=place)

    def words(self, words, bases):
        """Check each word as a path from each of the folders. The ones that are there."""
        found, repo = [], self.lock.repo
        bases = bases + [os.path.join(bases[0], after) for word, after in zip(words, words[1:])
                         if word in _FROM_THERE]
        if repo and any(_below(b, repo) for b in bases):
            bases.append(repo)
        for part in dict.fromkeys(p for word in words for p in _parts(word)):
            for path in self.meant(part, bases):
                self.place(path, part)
            path = os.path.join(bases[0], part)
            found += [path] if os.path.lexists(path) else []
        if repo and repo not in bases and any(
                _below(os.path.realpath(p), repo) for p in found):
            self.words(words, [repo])   # `teams/ui`, and my own notes named
        return found

    def meant(self, part, bases):
        """The places that one word can mean, seen from each of the folders."""
        there = [os.path.join(base, part) for base in bases
                 if base != self.lock.repo or not part.startswith(".")]
        if re.search(r"[/\\]|^\.\.?$", part):
            return there
        # A bare name: most are no path at all, so only a cheap look.
        return [p for p in there if p in self.lock.closed or os.path.islink(p)
                or (p == there[0] and os.path.isdir(p))]

    def git(self, words, here):
        """All teams of a repository share one history: only my part of it may be shown."""
        at = next((n for n, w in enumerate(words)
                   if os.path.basename(w) in ("git", "git.exe")), None)
        if at is None or not self.lock.repo:
            return
        rest = words[at + 1:]
        while rest and rest[0].startswith("-"):
            option = rest.pop(0)
            if option in ("-C", "-c", "--git-dir", "--work-tree") and rest:
                value = rest.pop(0)
                here = os.path.join(here, value) if option == "-C" else here
        if rest and _below(os.path.realpath(here), self.lock.repo) \
                and _shows_texts(rest[0], rest[1:]) and not self.only_mine(rest[1:], here):
            self.lock.refuse("history of all")

    def only_mine(self, words, here):
        """Do these words of git name files, and all of them mine?"""
        if "--" in words:
            named = [os.path.join(here, w) for w in words[words.index("--") + 1:]]
        else:
            words = [w for w in words if not w.startswith("-")]
            tops = [w.partition(":")[2] for w in words]
            if not all(tops):       # a commit as a whole
                return False
            named = [os.path.join(here if t.startswith("./") else self.lock.repo, t)
                     for t in tops]
        return bool(named) and all(any(
            _below(os.path.realpath(n), mine) for mine in self.lock.mine) for n in named)

    # --- Windows
    def outside(self, text):
        """Programs that run already start others for the session, without its lock."""
        found = _OUTSIDE.search(text)
        if found:
            self.lock.refuse("program outside", word=found.group().split()[0])
        for match in _EXPLORER.finditer(text):
            word = match.group(1).strip()
            if word and not os.path.isdir(os.path.join(self.cwd, word)) \
                    and not re.match(r"https?:", word, re.I):
                self.lock.refuse("program outside", word="explorer")

    def network(self, text):
        """The file service of Windows opens such a path itself."""
        for match in _NETWORK.finditer(text.replace("\\", "/")):
            if match.group(1).lower().split("@")[0] in _own_names():
                self.lock.refuse("network path", path=match.group().strip())


def _shows_texts(command, words):
    return command in _GIT_SHOWS or command == "log" and any(
        _GIT_LOG_SHOWS.fullmatch(w) for w in words)


def _parts(word):
    """`--file=/a:/b` names two places, `HEAD:teams/ui/x` one, and `C:/a` is one."""
    parts = [word]
    for part in re.split(r"[=:]", re.sub(r"^([A-Za-z]):(?=/)", "\\1\0", word)):
        parts.append(re.sub("^([A-Za-z])\0", r"\1:", part))
    return [p for p in dict.fromkeys(parts) if p]


@functools.lru_cache(maxsize=None)
def _own_names():
    name = socket.gethostname().lower()
    return {"localhost", "127.0.0.1", "::1", "[::1]", "0--1.ipv6-literal.net", name,
            name.split(".")[0]}


_EXPORTS = [
    "WINDOWS",
    "Lock",
    "check",
]

__all__ = list(_EXPORTS)
