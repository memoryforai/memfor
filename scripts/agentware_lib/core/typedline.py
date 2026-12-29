"""agentware_lib.core.typedline — a line that a person types, for the shell it goes into (layer: core).

Owns: suggest(), the one function that builds such a line; quote(), place() and
program(), its words; and PROGRAMS, the names of our own programs.
Does NOT own: which line helps; the sentences around it (agentware_lib.core.say, which
hands these names on, saystart and saysetup).
Layer deps: core -> core only (paths, for the full path of our own programs;
personterminal, for the marks of a chat).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

On Windows the shell is PowerShell, elsewhere bash or zsh. A test runs the lines in both.
A line without quotes is the same for PowerShell and Git Bash. One with quotes is not:
who has typed the command in Git Bash gets the line for it.
"""

import itertools
import os
import re
import shlex
import sys

import agentware_lib.core.paths as paths
import agentware_lib.core.personterminal as personterminal

#: Our own programs. A suggested line names them with the full path, because it
#: is typed in another terminal, where they need not be on the PATH.
PROGRAMS = ("agentware", "memfor")


def place(name):
    """The full path of our own program. No other module puts it together."""
    return os.path.join(paths.REPO_ROOT, "scripts", name)


def _powershell():
    """Is the line typed into PowerShell? On Windows people and both harnesses type
    there, and it can start our programs through their `.cmd` files only. A copy of
    memfor that has none is used from Git Bash.
    """
    return os.name == "nt" and os.path.isfile(place("agentware") + ".cmd")


def _in_git_bash():
    """Has a person typed this command in Git Bash? scripts/hooks/python.sh says so of
    itself. A chat and its hooks go through it too, and the person beside them types in
    another terminal.
    """
    return sys._xoptions.get("memfor") == "bash" and not any(
        os.environ.get(mark) for mark in ("MEMFOR_START", *personterminal.CHAT_MARKS))


def program(name):
    """The beginning of a line that starts our program from any terminal."""
    return _started(place(name))


def _started(word):
    """The first word of a line, however it came here: as a name, as our full path, or
    as Windows says that we were called. On Windows with `/`, which PowerShell and Git
    Bash both understand without quotes; `\\` they do not. PowerShell takes a word in
    quotes for a text; `&` in front says that it is to be started.
    """
    word = word.replace(os.sep, "/")
    folder, _, name = word.rpartition("/")
    if not _powershell() or _in_git_bash() and quote(word) != word:
        return quote(word)
    if folder and name in PROGRAMS:
        word += ".cmd"
    quoted = quote(word)
    return quoted if quoted == word else "& " + quoted


def _quote_powershell(word):
    """In quotes PowerShell changes nothing. It takes five signs for a single quote, and
    a doubled one stands for itself. What cannot be seen is written as its number.
    """
    if re.fullmatch(r"(?!-.*[.:])[A-Za-z0-9_./:=+-]+", word):
        return word
    parts = []
    for seen, signs in itertools.groupby(word, str.isprintable):
        text = "".join(signs)
        if seen:
            parts.append("'%s'" % re.sub("(['\u2018-\u201b])", r"\1\1", text))
        else:
            data = text.encode("utf-16-le", "surrogatepass")
            parts += ["[char]0x%02x%02x" % (data[n + 1], data[n])
                      for n in range(0, len(data), 2)]
    if len(parts) < 2 and word.isprintable():
        return "".join(parts) or "''"
    return "(''+%s)" % "+".join(parts)


def quote(word):
    """One word for the shell into which it is typed, a sign that cannot be seen too.
    """
    if _powershell() and not _in_git_bash():
        return _quote_powershell(word)
    if word.isprintable():
        return shlex.quote(word)
    signs = {"\\": "\\\\", "'": "\\'"}
    return "$'%s'" % "".join(
        signs.get(c, c) if c.isprintable()
        else "".join("\\x%02x" % b for b in os.fsencode(c)) for c in word)


def suggest(words, elsewhere=True):
    """The complete line that a person is to type, quoted for the shell.

    The caller changes only the word that was wrong. `elsewhere`: it is typed in
    another terminal, so our own program stands there with its full path.
    """
    first, *others = [str(w) for w in words]
    ours = elsewhere and first in PROGRAMS
    return " ".join([program(first) if ours else _started(first)] + [quote(w) for w in others])


_EXPORTS = [
    "PROGRAMS",
    "place",
    "program",
    "quote",
    "suggest",
]

__all__ = list(_EXPORTS)
