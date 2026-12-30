"""agentware_lib.ops.hookadds — the hooks of a person, and what they stage (layer: ops).

Owns: staged(), what the index has beside the last commit; put_back(), which takes out of
the index what a hook has put there during memfor's commits; around_push(), which
does it for the files that would wait for a person's word, after a push; PostCommit, which
hands git's settings without memfor's to the hooks of a commit, and runs the one after it
when all is in place; sift(), the look for the file
that a hook refuses; and own() and settle(): what memfor itself has staged is no word
either, also if it is killed before the commit.
Does NOT own: what a hook adds to a commit itself (agentware_lib.ops.saveadded); which
files wait for a word (agentware_lib.ops.savehidden).
Layer deps: ops -> core (gitio, wholefile) and ops (gitenv, gitlists, gitobjects,
savehidden, savelist, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A person's `git add` is the word that a file goes to everybody. A hook that ends with
`git add -A` types it without him, and memfor's own commit has started that hook.

During memfor's commit git works in a copy of the index, under the lock of the index. A
hook that runs before the commit has to see that copy: what it stages belongs to the
commit. A hook that runs after it has to see the ordinary state. A `git pull &` in there
would else write the others' news into a copy that is thrown away.
"""

import contextlib
import json
import os
import subprocess

import agentware_lib.core.gitio as gitio
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlists as gitlists
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo

_REFUSALS = 15      # so many and no success: it is no matter of one file
_AFTER = "post-commit"
_OFF = "hook.%s.enabled" % _AFTER
# Both below the git folder of this one worktree.
_FOLDER, _NOTE = "/memfor/commit-hooks", "/memfor/own-staged"
#: git calls it for each hook of a commit of memfor's, and it calls the person's. That one
#: gets none of memfor's settings, above all not this folder: it may commit in another
#: repository, and there the hooks of the memory would run, and call themselves.
_HAND_ON = b"""#!/bin/sh
GIT_CONFIG_PARAMETERS=$MEMFOR_LISTS
export GIT_CONFIG_PARAMETERS
[ -n "$MEMFOR_LISTS" ] || unset GIT_CONFIG_PARAMETERS
hook=$MEMFOR_HOOKS/${0##*/}
unset MEMFOR_HOOKS MEMFOR_LISTS
exec "$hook" "$@"
"""


def staged(clone):
    """{file: (mode, id) in the index, None if it is not there}, where the index differs
    from the last commit; the whole repository, not only the memory.
    """
    rows = gitenv.names(clone.top, "diff-index", "--cached", "-z", "--no-renames",
                        clone.head() or gitobjects.nothing(clone.top), "--")
    out = {}
    for head, path in zip(rows[0::2], rows[1::2]):
        _, mode, _, number, _ = head[1:].split()
        out[path] = (mode, number) if number.strip("0") else None
    return out


def put_back(clone, before):
    """What was staged `before` is so again, and nothing beside it. The index is ours, so
    only hooks of memfor's own commits can have put it there. What those commits have
    taken along is no longer staged, and stays so.
    """
    now = staged(clone)
    saverundo.unstage(clone, sorted(set(now) - set(before)))
    other = [(path, before[path]) for path in sorted(now)
             if path in before and now[path] != before[path]]
    out = [path for path, entry in before.items() if not entry and path not in now]
    if out:  # a person has taken them out of git, and the hook has put them back
        other += [(path, None) for path in gitenv.names(
            clone.top, savelist.LITERAL, "ls-files", "-z", "--", *out)]
    if other:
        none = "0", "0" * len(gitobjects.nothing(clone.top))  # with SHA-256 it is longer
        rows = ("%s %s\t%s" % (*(entry or none), path) for path, entry in other)
        saverundo.run(clone, "update-index", "-z", "--index-info", inp=gitenv.feed(rows))


@contextlib.contextmanager
def around_push(clone, lock):
    """While memfor pushes, a hook of the person's runs, and git's index is free. What is
    staged after it and was not before, and would wait for his word, still waits: whoever
    has typed `git add` in just this second is asked once more. `lock()`: the save lock.
    """
    hook = gitenv.asked(clone.top, "rev-parse", "--git-path", "hooks/pre-push")
    if not hook or not os.path.isfile(os.path.join(clone.top, hook)):
        yield
        return
    with _no_word(clone, lock):
        yield


@contextlib.contextmanager
def _no_word(clone, lock):
    before = staged(clone)
    try:
        yield
    finally:
        with contextlib.suppress(gitenv.Busy, gitenv.GitError, gitenv.NotYet), lock():
            new = [path for path, entry in staged(clone).items()
                   if entry and before.get(path) != entry]
            if new:
                saverundo.unstage(clone, sorted(
                    savehidden.Waits(clone).hold(new, word=False)))


def _own(clone):
    """What the note names; nothing if the disk has lost its text."""
    try:
        return set(json.loads(savelist.read(clone.own + _NOTE) or b"[]"))
    except (ValueError, TypeError):
        return set()


@contextlib.contextmanager
def own(clone, files):
    """In here the person's index can hold these new files because memfor has staged them.
    The note of it stays after a kill and after an error.
    """
    path = clone.own + _NOTE
    if files:
        wholefile.write_whole(path, json.dumps(sorted(_own(clone).union(files))))
    yield
    if files:
        os.unlink(path)


def settle(clone):
    """What a killed memfor has staged is no longer so. The index is ours."""
    path = clone.own + _NOTE
    if not os.path.lexists(path):
        return
    new = gitenv.names(clone.top, "diff-index", "--cached", "-z", "--name-only",
                       "--no-renames", "--diff-filter=A",
                       clone.head() or gitobjects.nothing(clone.top), "--")
    saverundo.unstage(clone, sorted(_own(clone).intersection(new)))
    os.unlink(path)


def _lists(clone):
    """The person's own lists of ignored files, and the name that he has not given to git:
    memfor's git gets both as settings. In the form in which git hands settings on to a hook.
    """
    words = [*clone.who(), *gitlists.front(
        clone.top, gitenv.environment(), lambda words, env: gitenv.git(
            clone.top, *words, ok=False, env=env, lists=False).stdout)]
    return " ".join("'%s'" % word.replace("'", "'\\''") for word in words[1::2])


class PostCommit:
    """The hooks of a person at a commit of memfor's. git leaves out the one after the
    commit, and run() calls it once, when files, index and branch are in place and no lock
    is held.

    front, env  for the `git commit`: words and variables. Empty if there are no hooks
    due         True as soon as git has made a commit without it: see made()
    """

    def __init__(self, clone, settings):
        """`settings`: the words in front of the commit that say which hooks run."""
        self.clone, self.front, self.env, self.due = clone, (), {}, False
        folder = gitenv.asked(clone.top, *settings, "rev-parse", "--git-path", "hooks")
        self._folder = os.path.join(clone.top, folder) if folder else None
        hooks = self._hooks()
        self._file = hooks.pop(_AFTER, None)
        # From git 2.54 on a setting can name a hook too, and `git hook list` is as old.
        said = gitenv.asked(clone.top, "config", "--get-regexp", r"^hook\..*\.event$") or ""
        self._listed = (any(row.endswith(" " + _AFTER) for row in said.split("\n"))
                        and not gitenv.git(clone.top, "hook", "list", _AFTER,
                                           ok=False).returncode)
        if hooks or self._file or self._listed:
            self._hand_on(hooks)

    def made(self):
        self.due = bool(self._file or self._listed)

    def _hooks(self):
        """{name of a hook: its file}, those that git would run."""
        out = {}
        for name in sorted(os.listdir(self._folder)) if self._folder and os.path.isdir(
                self._folder) else ():
            path = os.path.join(self._folder, name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                out[name[:-4] if os.name == "nt" and name.endswith(".exe") else name] = path
        return {name: path for name, path in out.items() if not name.endswith(".sample")}

    def _hand_on(self, hooks):
        ours = self.clone.own + _FOLDER
        os.makedirs(ours, exist_ok=True)
        for name in set(os.listdir(ours)) - set(hooks):
            os.unlink(os.path.join(ours, name))
        for name in hooks:
            path = os.path.join(ours, name)
            if savelist.read(path) != _HAND_ON:
                wholefile.write_whole(path, _HAND_ON)
            os.chmod(path, 0o755)
        self.front = ("-c", _OFF + "=false", "-c", "core.hooksPath=" + ours)
        self.env = {"MEMFOR_HOOKS": self._folder, "MEMFOR_LISTS": _lists(self.clone)}

    def run(self, lock):
        """Call it as git does. Like git, memfor asks not how it has ended. `lock()`: the
        save lock; what the hook stages is no word of the person, see around_push().
        """
        self.due, top, own = False, self.clone.top, self.clone.own
        near = os.path.realpath(own) == os.path.realpath(top + "/.git")
        env = dict(gitenv.environment(), GIT_EDITOR=":", GIT_PREFIX="",
                   GIT_INDEX_FILE=(".git" if near else own) + "/index")
        lists = _lists(self.clone)
        if lists:
            env["GIT_CONFIG_PARAMETERS"] = lists
        shell = [gitio.git_bash() or "bash"] if os.name == "nt" else []
        with contextlib.suppress(OSError, gitenv.GitError), _no_word(self.clone, lock):
            command = ([gitenv.find_git(env), "hook", "run", "--ignore-missing", _AFTER]
                       if self._listed else [*shell, self._file])
            try:
                _start(command, top, env)
            except OSError:  # a hook without its first line: git gives it to a shell, too
                if not self._listed:
                    _start(["sh", self._file], top, env)


def _start(command, folder, env):
    subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sift(files, go):
    """go(files) -> None or the reason of a refusal; -> [(file, reason)].

    What is refused is looked for by halves, the large ones first, so that one
    text does not hold up the others.
    """
    todo, no, passed = [files], [], False
    while todo:
        part = todo.pop(0)
        bad = go(part) if part else None
        if not bad:
            passed = passed or bool(part)
        elif len(part) == 1:
            no.append((part[0], bad))
        elif not passed and len(no) + len(todo) >= _REFUSALS - 1:
            raise gitenv.NotYet("hook refuses", reason=bad)
        else:
            middle = len(part) // 2
            todo += [part[:middle], part[middle:]]
    return no


_EXPORTS = [
    "own",
    "settle",
    "PostCommit",
    "sift",
    "staged",
    "put_back",
    "around_push",
]

__all__ = list(_EXPORTS)
