"""agentware_lib.core.foreignfolder — the files of a folder that a command brings or moves (layer: core).

Owns: look(), which files of such a folder a command may bring into the memory, and which
stay where they are because an ignore list names them or because they are links to another
place; copy() and move(), which do it with a whole folder.
Does NOT own: what the command does with them (features.skills, features.proposals,
knowledge.curation); which files of the memory go into git (ops.savelist).
Layer deps: core -> core (linkedpath, wholefile).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

What a command puts into the memory goes to everybody with the next save. A person who
names a folder has not named the `.env` in it, and an ignore list is where people write
down what is to stay on their computer. It counts wherever it lies: in the folder, above it
in the same repository, and also if the `.git` beside it points nowhere (a copied worktree)
or is not there. Only the line that ignores the named folder itself does not count: whoever
names the folder has said something newer than that line.
"""

import codecs
import collections
import os
import subprocess
import tempfile

import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.wholefile as wholefile


class Look(collections.namedtuple("Look", "files ignored links folders")):
    """What lies in a folder, each name with `/` and from there.

    files    those that may go
    ignored  those that stay, for a list of git names them
    links    files and folders that lead to another place, they stay too
    folders  all folders below it, the empty ones too
    """
    __slots__ = ()

    def without(self, names):
        """The same look, but these files stay there too."""
        return self._replace(files=[name for name in self.files if name not in names],
                             ignored=[*self.ignored, *names])

    def stays(self):
        """{file or folder: why it stays there}"""
        return {**dict.fromkeys(self.ignored, "git ignores it there"),
                **dict.fromkeys(self.links, "it is a link to another place")}


#: How git says that a folder belongs to no repository, or to one that is not there; the
#: second since git 2.56.
_NO_REPOSITORY = ("not a git repository", "gitfile does not point to a valid repository")
_LIST = ".gitignore"


class NoAnswer(ValueError):
    """The folder has an ignore list, and git does not say what it means."""


class _NoGit(Exception):
    """There is no git on this computer."""


def _ask_git(*words, given=b"", **more):
    """git, without the variables of a hook that has called memfor, but with those that
    name the person's settings.
    """
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("GIT_") or k.startswith("GIT_CONFIG")}
    try:
        return subprocess.run(["git", *words], env=dict(env, LC_ALL="C", **more),
                              input=given, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise _NoGit() from None


def _said(done, at, fine=(0,)):
    if done.returncode in fine:
        return [os.fsdecode(part) for part in done.stdout.split(b"\0")][:-1]
    said = done.stderr.decode("utf-8", "replace").strip()
    raise NoAnswer("git does not say what it ignores in %s: %s" % (
        at, (said.splitlines() or ["no reason given"])[0]))


def _in(folder, name):
    return os.path.join(folder, *name.split("/")) if name else folder


def _name(path, folder):
    """`path` below `folder`, as git writes it; "" for the folder itself."""
    name = os.path.relpath(path, folder).replace(os.sep, "/")
    return "" if name == "." else name


def _top(folder):
    """The folder with the `.git` to which `folder` belongs; without one, the highest that
    has an ignore list, or itself.
    """
    at, found = folder, folder
    while not os.path.lexists(os.path.join(at, ".git")):
        if os.path.isfile(os.path.join(at, _LIST)):
            found = at
        if at == os.path.dirname(at):
            return found
        at = os.path.dirname(at)
    return at


# --- the ignore lists --------------------------------------------------------
class _Lists:
    """Copies of all ignore lists that count for `folder`, in an empty repository: there no
    `.git` on the way ends the question, and a line can be left out.
    """

    def __init__(self, folder, top, inner, empty):
        """`inner`: the folders in there that have a list or a `.git` of their own."""
        self.folder, self.top = folder, top
        self.repo, self.tree = os.path.join(empty, "git"), os.path.join(empty, "tree")
        self.own = os.path.join(empty, "own")
        os.makedirs(_in(self.tree, _name(folder, top)))
        self._made(_ask_git("init", "-q", "--bare", self.repo))
        self.kept = set()   # what git has it does not ignore, whatever a list says
        self.front = ()
        above, at = [], folder
        while at != top:
            at = os.path.dirname(at)
            above.append(at)
        for place in (*reversed(above), folder, *inner):
            self._take(place)

    def _made(self, done):
        _said(done, self.folder)

    def _take(self, place):
        """The lists of this one folder: its .gitignore, and what its `.git` says."""
        text = b""
        if os.path.lexists(os.path.join(place, ".git")):
            text = self._of_the_repository(place)
        path = os.path.join(place, _LIST)
        if os.path.isfile(path) and not os.path.islink(path):
            with open(path, "rb") as f:
                own = f.read()
            text += own[len(codecs.BOM_UTF8):] if own.startswith(codecs.BOM_UTF8) else own
        if text:
            here = _in(self.tree, _name(place, self.top))
            os.makedirs(here, exist_ok=True)
            with open(os.path.join(here, _LIST), "wb") as f:
                f.write(text)

    def _of_the_repository(self, place):
        """Its info/exclude; what it tracks and the list that its settings name are noted."""
        done = _ask_git("-C", place, "rev-parse", "--git-path", "info/exclude")
        if done.returncode and any(
                words in done.stderr.decode("utf-8", "replace") for words in _NO_REPOSITORY):
            return b""
        _said(done, place)
        inside = self.folder if place == self.top else place
        below = _name(inside, self.folder)
        self.kept.update(filter(None, (
            (below + "/" if below else "") + name for name in _said(
                _ask_git("-C", inside, "ls-files", "-z", "--", "."), place))))
        if place == self.top:
            self.front = (*self._setting(place, "--path", "core.excludesFile"),
                          *self._setting(place, "--bool", "core.ignoreCase"))
        path = os.path.join(place, os.fsdecode(done.stdout).rstrip("\r\n"))
        if not os.path.isfile(path):
            return b""
        with open(path, "rb") as f:
            return f.read() + b"\n"

    def _setting(self, place, kind, name):
        """The words that give this setting of a project to our git."""
        said = _said(_ask_git("-C", place, "config", "-z", kind, name), place, (0, 1))
        if not said:
            return ()
        value = os.path.join(place, said[-1]) if kind == "--path" else said[-1]
        return "-c", "%s=%s" % (name, value)

    def _ask(self, names, *how):
        given = b"".join(os.fsencode(_name(_in(self.folder, n), self.top) or ".") + b"\0"
                         for n in names)
        return _said(_ask_git(
            *self.front, "-C", self.tree, "check-ignore", "-z", "--stdin", *how, given=given,
            GIT_DIR=self.repo, GIT_WORK_TREE=self.tree), self.folder, (0, 1))

    def overrule(self):
        """Each line by which the named folder itself is ignored does not count."""
        while self.folder != self.top:
            said = self._ask([""], "-v")
            if not said or said[2][:1] == "!":
                return
            source, number = said[0], int(said[1])
            path = os.path.join(self.tree, source)  # an absolute one stays as it is
            with open(path, "rb") as f:
                lines = f.read().split(b"\n")
            lines[number - 1] = b""
            if os.path.realpath(path).startswith(os.path.realpath(self.tree) + os.sep):
                self._write(path, lines)
            else:  # the person's list for all repositories
                self._write(self.own, lines)
                self.front = (*self.front, "-c", "core.excludesFile=" + self.own)

    def _write(self, path, lines):
        with open(path, "wb") as f:
            f.write(b"\n".join(lines))

    def ignored(self, names):
        front = _name(self.folder, self.top)
        front = front + "/" if front else ""
        return {n[len(front):] for n in self._ask(names)}.difference(self.kept)


def _ignored(folder, names, inner):
    """Those of `names`, below `folder`, that an ignore list names."""
    folder = os.path.realpath(folder)  # a link can lead into a project
    top = _top(folder)
    try:
        with tempfile.TemporaryDirectory(prefix="agentware-") as empty:
            lists = _Lists(folder, top, [_in(folder, name) for name in inner],
                           os.path.realpath(empty))
            lists.overrule()
            return lists.ignored(names)
    except OSError as exc:
        raise NoAnswer("the ignore lists of %s cannot be read: %s" % (folder, exc)) from None
    except _NoGit:
        if inner or any(os.path.lexists(os.path.join(at, name)) for at in (top, folder)
                        for name in (".git", _LIST)):
            raise NoAnswer("%s has an ignore list, and there is no git here to read it"
                           % folder) from None
        return set()


# --- the look ----------------------------------------------------------------
def _inside(path, real):
    """The name of the file in the folder `real` to which this link leads, else None."""
    to = os.path.realpath(path)
    inside = os.path.isfile(to) and to.startswith(real + os.sep)
    return _name(to, real) if inside else None


def _walk(folder):
    """-> (all files, all folders, those with a list or a `.git` of their own, {link: the file
    in here to which it leads, or None}). Nothing below a `.git`, or behind a link.
    """
    names, folders, inner, links = [], [], [], {}
    real = os.path.realpath(folder)
    for at, below, files in os.walk(folder):
        here = _name(at, folder)
        front = here + "/" if here else ""
        if here and (_LIST in files or ".git" in below + files):
            inner.append(here)
        links.update((front + name, None) for name in below
                     if linkedpath.is_link(os.path.join(at, name)))
        below[:] = sorted(name for name in below
                          if name != ".git" and front + name not in links)
        folders += [front + name for name in below]
        files = [name for name in files if name != ".git"]
        names += [front + name for name in files]
        links.update((front + name, _inside(os.path.join(at, name), real)) for name in files
                     if linkedpath.is_link(os.path.join(at, name)))
    return names, folders, inner, links


def look(folder):
    """-> a Look. No `.git` comes along, wherever it lies."""
    names, folders, inner, links = _walk(folder)
    more = [to for to in links.values() if to]
    no = _ignored(folder, [*names, *more], inner) if names else set()
    stay = {name for name in names if name in no or links.get(name) in no}
    away = {name for name, to in links.items() if not to or ".git" in to.split("/")} - stay
    return Look(sorted({*names} - stay - away), sorted(stay), sorted(away), folders)


def _stay(there, chosen):
    return sorted({*there.ignored, *there.links}.difference(chosen))


def copy(source, folder, chosen, there=None):
    """The files of `source` stand in `folder` too -> those that were left out. `chosen`:
    they go in any case, for the person has named them, or memfor has made them.
    """
    there = there or look(source)
    stay = _stay(there, chosen)
    for name in ["", *there.folders]:
        os.makedirs(_in(folder, name), exist_ok=True)
    for name in {*there.files, *there.ignored, *there.links}.difference(stay):
        wholefile.copy(_in(source, name), _in(folder, name))
    return stay


def move(source, folder, chosen):  # `folder` is not there yet
    """The folder gets another place -> the files that stay in the old one. A line that has
    kept a file here can name the old place only: in the new one it would go to everybody.
    """
    there = look(source)
    if not _stay(there, chosen):
        wholefile.move_tree(source, folder)
        return []
    stay = copy(source, folder, chosen, there)
    for name in {*there.files, *chosen}:
        if os.path.lexists(_in(source, name)):
            wholefile.remove(_in(source, name))
    return stay


_EXPORTS = [
    "NoAnswer",
    "copy",
    "look",
    "move",
]

__all__ = list(_EXPORTS)
