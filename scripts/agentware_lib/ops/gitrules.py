"""agentware_lib.ops.gitrules — a line of .gitignore or .gitattributes, wherever it stands (layer: ops).

Owns: ignoring() and giving(), the lines of such a file, each written so that it says the
same from the top of the repository; literal(), a line for one name; renamed(), the same
line for a folder with another name; deciding(), ignored() and filtered(), what git says
of files when only given lines count; and filters_now(), which filter each file has here.
Does NOT own: which lines count, and for how long (agentware_lib.ops.savehidden).
Layer deps: ops -> ops (gitenv).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Whether a line covers a file is asked of git, never guessed here: git is started in an
empty folder with an empty index, so it finds no other line than those that it is given.
"""

import codecs
import os
import re
import tempfile

import agentware_lib.ops.gitenv as gitenv

IGNORE, ATTRIBUTES = ".gitignore", ".gitattributes"
_MACRO = "[attr]"
_SPECIAL = re.compile(r"([\\*?\[ ])")
_QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"(.*)', re.S)


def literal(name):
    """A name as a pattern that means only this name."""
    # No line can hold a line break: there any one sign may stand.
    return _SPECIAL.sub(r"\\\1", name).replace("\n", "?").replace("\r", "?")


def _from_the_top(pattern, folder):
    """`folder`: where the line stands, "" or with "/" at its end."""
    fixed = "/" in pattern.rstrip(" ")[:-1]
    return "/" + literal(folder) + (pattern[1:] if pattern[0] == "/" else
                                    pattern if fixed else "**/" + pattern)


def _lines(text):
    text = (text or b"").removeprefix(codecs.BOM_UTF8)  # some editors begin a file with it
    for line in os.fsdecode(text).split("\n"):
        line = line[:-1] if line.endswith("\r") else line
        if line.strip():
            yield line


def ignoring(text, folder):
    """{a line that holds from the top: the line as it stands there}, in their order."""
    out = {}
    for line in _lines(text):
        no = "!" if line[0] == "!" else ""
        if line[0] != "#" and line[len(no):].strip(" /"):
            anew = no + _from_the_top(line[len(no):], folder)
            out.pop(anew, None)  # the last one counts
            out[anew] = line
    return out


def giving(text, folder):
    """The same for the lines that give a file its attributes."""
    out = {}
    for line in _lines(text):
        line = line.lstrip()
        if line[0] == "#" or line.startswith(_MACRO):
            # git takes such a word only from the list at the top.
            out.update({} if line[0] == "#" or folder else {line: line})
            continue
        quoted = _QUOTED.fullmatch(line)
        name, rest = (quoted.groups() if quoted else
                      (_quote(line.split(None, 1)[0]), line[len(line.split(None, 1)[0]):]))
        if name:
            anew = '"%s"%s' % (_from_the_top_quoted(name, folder), rest)
            out.pop(anew, None)
            out[anew] = line
    return out


def _quote(name):
    return name.replace("\\", "\\\\").replace('"', '\\"')


def _from_the_top_quoted(name, folder):
    front = "/" + _quote(literal(folder))
    return front + (name[1:] if name[0] == "/" else name if "/" in name[:-1]
                    else "**/" + name)


def renamed(line, folders):
    """This line with the new name of its folder, or None if it names none of them.

    `line`: as ignoring() and giving() write it. `folders`: {the old one: the new one}.
    """
    for old, new in folders.items():
        for start, write in (("/", literal), ("!/", literal),
                             ('"/', lambda name: _quote(literal(name)))):
            if line.startswith(start + write(old)):
                return start + write(new) + line[len(start + write(old)):]
    return None


# --- what git says of them ----------------------------------------------------
def _said(clone, name, sets, files, *words):
    """git's answers if there are only these files called `name`: one for each of the
    `sets` of lines, {its folder: its lines}. They go before the lists of the person and
    of the clone, as each such file does.
    """
    with tempfile.TemporaryDirectory(prefix="memfor-") as folder:
        tree = os.path.join(folder, "tree")
        os.mkdir(tree)
        for place, lines in sets.items():
            os.makedirs(os.path.join(tree, place), exist_ok=True)
            with open(os.path.join(tree, place, name), "wb") as f:
                f.write(os.fsencode("".join(line + "\n" for line in lines)))
        done = gitenv.git(
            tree, "--git-dir=" + clone.own, "--work-tree=" + tree, *words, "-z",
            "--stdin", ok=False, inp=gitenv.feed(files),
            index=os.path.join(folder, "none"))
    if done.returncode not in (0, 1):  # no answer is no "no"
        raise gitenv.GitError(gitenv.why(done))
    return gitenv.in_groups(done.stdout)


def deciding(clone, sets, files):
    """For each list of lines in `sets`: {file: the number of the line that decides}, those
    of `files` that git would ignore if only this list counted. None as the number: a list
    of the person or of the clone does it. git is asked once for all of them.
    """
    files, sets = list(files), [list(lines) for lines in sets]
    out = [{} for _ in sets]
    asked = {str(at): lines for at, lines in enumerate(sets) if lines}
    said = _said(clone, IGNORE, asked, ["%s/%s" % (at, path) for at in asked
                                        for path in files],
                 "check-ignore", "--no-index", "-v") if files and asked else []
    for where, number, line, name in zip(*[iter(said)] * 4):
        at, _, path = name.partition("/")
        if line[0] != "!":
            out[int(at)][path] = (int(number) - 1 if where == "%s/%s" % (at, IGNORE)
                                  else None)
    return out


def ignored(clone, lines, files):
    """Only which files it is, for one list."""
    return deciding(clone, [lines], files)[0].keys()


def filtered(clone, lines, files):
    """{file: the name of its filter} with these lines, only of files that have one."""
    files, lines = list(files), list(lines)
    return _named(_said(clone, ATTRIBUTES, {"": lines}, files, "check-attr", "--stdin",
                        "filter") if files and lines else [])


def filters_now(clone, files):
    """The same as it is in the folder of this clone."""
    return _named(gitenv.in_groups(gitenv.git(
        clone.top, "check-attr", "-z", "--stdin", "filter",
        inp=gitenv.feed(files)).stdout) if files else [])


def _named(said):
    """{file: the name of its filter}, from the words of `git check-attr -z filter`."""
    return {path: name for path, name in zip(said[0::3], said[2::3])
            if name not in ("unspecified", "unset", "set", "")}


_EXPORTS = [
    "IGNORE",
    "ATTRIBUTES",
    "literal",
    "ignoring",
    "giving",
    "renamed",
    "deciding",
    "ignored",
    "filtered",
    "filters_now",
]

__all__ = list(_EXPORTS)
