"""agentware_lib.ops.gitobjects — what stands in a commit, and a commit made beside the folder (layer: ops).

Owns: texts() and blobs(), the texts of many files with one git call; versions(),
the texts that a file has had; contains(), whether one commit is part of another;
entries() and changed(), the files of a commit and what differs between two; make(),
a commit built with an index of its own; and how two texts are compared (same,
lines, carries).
Does NOT own: how git is called (agentware_lib.ops.gitenv); which commit is made
and why (agentware_lib.ops.saver); any file in the person's folder, which nothing
here reads or writes.
Layer deps: ops -> ops.gitenv only.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

No step here runs one git for each file: a first save has thousands of them.
"""

import functools
import os
import re
import tempfile

import agentware_lib.ops.gitenv as gitenv

#: A line of every commit that memfor makes. Nothing else is ever taken back.
MARK = "Saved-by: memfor"
#: So many texts of one commit are asked for by their numbers, not by their names.
_MANY = 200
_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


# --- texts -------------------------------------------------------------------
def same(text):
    """The text as it is compared: Git for Windows writes CRLF into the folder."""
    return None if text is None else text.replace(b"\r\n", b"\n")


def lines(text):
    """Its lines, without the line ends; no text has one empty line."""
    return (same(text) or b"").split(b"\n")


def carries(text, note):
    """Is `text` the note under another name: the same, or with all its lines?"""
    if same(text) == same(note):
        return True
    return bool(text) and set(lines(note)) <= {b"", *lines(text)}


def blobs(top, names):
    """The texts of many objects, None for one that is missing or no file."""
    if not names:
        return []
    asked = b"".join(os.fsencode(n) + b"\n" for n in names)
    said = gitenv.git(top, "cat-file", "--batch", inp=asked).stdout
    out, at = [], 0
    for _ in names:
        end = said.index(b"\n", at)
        head, at = said[at:end].split(b" "), end + 1
        if head[-1] == b"missing":
            out.append(None)
            continue
        if not head[-1].isdigit():
            raise gitenv.GitError("git cat-file: %s" % os.fsdecode(b" ".join(head)))
        size = int(head[-1])
        # A folder, or a link to another repository, is no text.
        out.append(said[at:at + size] if head[-2] == b"blob" else None)
        at += size + 1
    return out


def texts(top, rev, files):
    """{file: its text in `rev`, or None}. `rev` None: before the first commit."""
    out = dict.fromkeys(files)
    if not rev:
        return out
    plain = sorted(f for f in out if "\n" not in f)
    names = ["%s:%s" % (rev, f) for f in plain]
    if len(plain) > _MANY:  # for each name git would read the whole folder again
        tree = gitenv.asked(top, "rev-parse", "--verify", "--quiet", rev + "^{tree}")
        have = entries(top, tree) if tree else {}
        plain = [f for f in plain if f in have]
        names = [have[f][1] for f in plain]
    out.update(zip(plain, blobs(top, names)))
    for name in (f for f in out if "\n" in f):  # the batch ends a name at its line end
        done = gitenv.git(top, "cat-file", "blob", "%s:%s" % (rev, name), ok=False)
        out[name] = None if done.returncode else done.stdout
    return out


def versions(top, rev, files, since=None):
    """[(commit, text)]: these files in each commit of `rev` that changed one of them,
    the newest first; without those that are part of `since`.
    """
    files = [f for f in files if "\n" not in f]  # as in texts()
    if not rev or not files:
        return []
    commits = [c for c in gitenv.line(
        top, "--literal-pathspecs", "rev-list", rev, *(["^" + since] if since else []),
        "--", *files).split("\n") if c]
    rows = [(c, f) for c in commits for f in files]
    got = blobs(top, ["%s:%s" % row for row in rows])
    return [(c, text) for (c, _), text in zip(rows, got) if text is not None]


# --- commits -----------------------------------------------------------------
def contains(top, whole, part):
    """Is the commit `part` in the history of `whole`? None, no commit yet, always is."""
    return not part or gitenv.asked(top, "merge-base", "--is-ancestor", part,
                                    whole) is not None


def nothing(top):
    """The id of git's empty tree: the state before the first commit."""
    return gitenv.line(top, "hash-object", "-t", "tree", "--stdin", inp=b"")


def entries(top, rev):
    """{path: (mode, id)} of all files of a commit."""
    out = {}
    for row in gitenv.names(top, "ls-tree", "-r", "-z", "--full-tree", rev):
        head, path = row.split("\t", 1)
        mode, _kind, number = head.split()
        out[path] = (mode, number)
    return out


def changed(top, before, after):
    """{path: (before, after)}, each (mode, id) or None for "not there".

    Never a rename: two notes made from one template would be taken for one.
    """
    if before == after:
        return {}
    if _ID.fullmatch(before or "") and _ID.fullmatch(after):
        return dict(_changed_once(top, before, after))
    return _changed(top, before, after)


def _changed(top, before, after):
    rows = gitenv.names(top, "diff-tree", "-r", "-z", "--no-renames",
                        before or nothing(top), after)
    out = {}
    for head, path in zip(rows[0::2], rows[1::2]):
        old_mode, new_mode, old, new, _kind = head[1:].split()
        out[path] = (None if not old.strip("0") else (old_mode, old),
                     None if not new.strip("0") else (new_mode, new))
    return out


#: What differs between two commits never changes, and one save asks up to four times.
_changed_once = functools.lru_cache(maxsize=8)(_changed)


def make(clone, rev, new, parents, title):
    """A commit with the files of `rev` and the changes `new` -> its id.

    `new` is {path: (mode, id), or None for "gone"}. No branch moves, and no
    folder, hook or setting of the person has a part in it. So a name that this
    system cannot hold does no harm here.
    """
    return gitenv.line(
        clone.top, *clone.who(), "commit-tree", _tree(clone, rev, new),
        *[word for parent in parents for word in ("-p", parent)],
        "-m", title, "-m", MARK)


def once_more(clone, commit, new, parents):
    """This commit with the changes `new` to its files and on other parents -> its id.
    Its message, its author and its times stay; a signature does not fit any more.
    """
    said = gitenv.git(clone.top, "cat-file", "commit", commit).stdout
    head, _, message = said.partition(b"\n\n")
    rows, signed = [], False
    for row in head.split(b"\n"):
        signed = row.startswith(b" ") and signed or row.startswith(b"gpgsig")
        if not signed and not row.startswith((b"tree ", b"parent ")):
            rows.append(row)
    front = ["tree " + _tree(clone, commit, new), *("parent " + p for p in parents)]
    return gitenv.line(
        clone.top, "hash-object", "-t", "commit", "-w", "--stdin",
        inp=b"\n".join([*(row.encode() for row in front), *rows]) + b"\n\n" + message)


def _tree(clone, rev, new):
    """The files of `rev` with the changes `new` -> the id of the tree."""
    any_name = ("-c", "core.protectNTFS=false", "-c", "core.protectHFS=false")
    os.makedirs(clone.memfor, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=clone.memfor, prefix="tmp-") as folder:
        index = os.path.join(folder, "index")
        gitenv.git(clone.top, *any_name, "read-tree", rev or "--empty", index=index)
        # What goes comes first: it may make room for a new name.
        rows = sorted(new.items(), key=lambda row: row[1] is not None)
        # As long as the ids of this repository, which can have 64 signs.
        gone = ("0", "0" * len(nothing(clone.top))) if None in new.values() else None
        if rows:
            gitenv.git(clone.top, *any_name, "update-index", "-z", "--index-info",
                       index=index, inp=b"".join(
                           os.fsencode("%s %s\t%s\0" % (*(at or gone), path))
                           for path, at in rows))
        return gitenv.line(clone.top, "write-tree", index=index)


_EXPORTS = [
    "MARK",
    "same",
    "lines",
    "carries",
    "blobs",
    "texts",
    "versions",
    "contains",
    "nothing",
    "entries",
    "changed",
    "make",
    "once_more",
]

__all__ = list(_EXPORTS)
