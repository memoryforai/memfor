"""agentware_lib.ops.hookadds — what a git hook stages is no word of a person (layer: ops).

Owns: staged(), what the index has beside the last commit; put_back(), which takes out of
the index what a hook has put there during memfor's commits; and around_push(), which
does it for the files that would wait for a person's word, after a push.
Does NOT own: what a hook adds to a commit itself (agentware_lib.ops.saveadded); which
files wait for a word (agentware_lib.ops.savehidden).
Layer deps: ops -> ops (gitenv, gitobjects, savehidden, savelist,
saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A person's `git add` is the word that a file goes to everybody. A hook that ends with
`git add -A` types it without him, and memfor's own commit has started that hook.
"""

import contextlib
import os

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo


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


_EXPORTS = [
    "staged",
    "put_back",
    "around_push",
]

__all__ = list(_EXPORTS)
