"""agentware_lib.core.foreignfolder — the files of a folder outside of the memory (layer: core).

Owns: look(), which files of such a folder a command may bring into the memory, and which
stay where they are because the git of that folder ignores them.
Does NOT own: what the command does with them (features.skills, knowledge.curation); which
files of the memory go into git (ops.savelist).
Layer deps: core -> nothing.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

What a command puts into the memory goes to everybody with the next save. A person who
names a folder has not named the `.env` in it, and an ignore list is where people write
down what is to stay on their computer.
"""

import collections
import os
import subprocess

#: files: the names below the folder that may go, with `/`; ignored: those that stay;
#: folders: all folders below it, the empty ones too; itself: git ignores the whole folder.
Look = collections.namedtuple("Look", "files ignored folders itself")


class NoAnswer(ValueError):
    """The folder belongs to a git that does not say what it ignores."""


def _ignored(root, names):
    """Those of `names`, below `root`, that git ignores there; nobody does without git."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["LC_ALL"] = "C"
    try:
        done = subprocess.run(
            ["git", "-C", root, "check-ignore", "-z", "--stdin"], env=env,
            input=b"".join(n.encode("utf-8", "surrogateescape") + b"\0" for n in names),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        return set()
    if done.returncode not in (0, 1):
        said = done.stderr.decode("utf-8", "replace").strip()
        if "not a git repository" in said:
            return set()
        raise NoAnswer("git does not say what it ignores in %s: %s" % (
            root, (said.splitlines() or ["no reason given"])[0]))
    return {n.decode("utf-8", "surrogateescape") for n in done.stdout.split(b"\0") if n}


def look(folder):
    """-> a Look. Each repository in there is asked for its own files, and none of them
    brings its `.git` along. A link to a folder is not followed.
    """
    asked, folders = {}, []  # {the folder of a repository: [its files]}
    owner = {}
    for at, below, files in os.walk(folder):
        own = at if at == folder or ".git" in below + files else owner[os.path.dirname(at)]
        owner[at] = own
        below[:] = sorted(name for name in below if name != ".git")
        if at != folder:
            folders.append(os.path.relpath(at, folder).replace(os.sep, "/"))
        asked.setdefault(own, []).extend(
            os.path.relpath(os.path.join(at, name), own).replace(os.sep, "/")
            for name in files if name != ".git")
    go, stay = [], []
    for own, names in asked.items():
        front = "" if own == folder else os.path.relpath(own, folder).replace(os.sep, "/") + "/"
        no = _ignored(own, names) if names else set()
        for name in names:
            (stay if name in no else go).append(front + name)
    return Look(sorted(go), sorted(stay), folders, "." in _ignored(folder, ["."]))


_EXPORTS = [
    "NoAnswer",
    "look",
]

__all__ = list(_EXPORTS)
