"""agentware_lib.ops.savekeys — no key goes into git with a save (layer: ops).

Owns: look(), which of the files of a save hold a key or what may be a password, in
lines that git does not have yet; Look.again(), the same question for what git has
really committed; in_commits() and in_change(), the same before anything is sent;
arrived(), what came from others; what a person is told, and that a password is named
once per text.
Does NOT own: the forms of a key (agentware_lib.ops.keyscan); the commit
(agentware_lib.ops.saver); the sentences (agentware_lib.core.say).
Layer deps: ops -> core (wholefile) and ops (gitenv, gitobjects, keyscan, savelist).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

git is asked nothing as long as nothing is found. No answer holds what was found, only
the file, the number of the line and the kind.
"""

import hashlib
import json
import os

import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.keyscan as keyscan
import agentware_lib.ops.savelist as savelist

WHY = "it looks like a key"
_NAMED = "/passwords-named"  # below memfor's folder in the clone: ids of texts
_KEPT = 5000                  # so many of them, the newest


def _sign(path):
    """What changes when the file is written again; None: it cannot be asked."""
    try:
        s = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "gone"
    except OSError:
        return None
    return s.st_mtime_ns, s.st_size, s.st_ino


def _id(text):
    """A name for a text that does not show it: the one that git has for it."""
    text = gitobjects.same(text)
    return hashlib.sha1(b"blob %d\0" % len(text) + text,
                        usedforsecurity=False).hexdigest()


def _first(found, new):
    return next(((line, kind) for line, kind in found if line in new), None)


class Look:
    """What a look at the files of a save has found.

    keys   {file: (line, kind)}: it stays out of git, whole
    maybe  {file: (line, the id of its text)}: it goes, and is named once
    """

    def __init__(self, clone):
        self.clone, self.keys, self.maybe, self._signs = clone, {}, {}, {}

    def _judge(self, texts, rev):
        """Sort these files {name: text}. Only lines that `rev` does not have count: an
        old one stops nobody, and nobody hears of it twice.
        """
        found = {f: hits for f, hits in ((f, keyscan.scan(t)) for f, t in texts.items())
                 if any(hits)}
        old = gitobjects.texts(self.clone.top, rev, found) if found else {}
        for path, (exact, maybe) in found.items():
            new = keyscan.new_lines(texts[path], old[path])
            sure, perhaps = _first(exact, new), _first(maybe, new)
            if sure:
                self.keys[path] = sure
            elif perhaps:
                self.maybe[path] = (perhaps[0], _id(texts[path]))

    def read(self, files):
        texts = {}
        for path in files:
            here = self.clone.on_disk(path)
            self._signs[path] = _sign(here)  # before the text, never after it
            try:
                text = savelist.read(here)
            except OSError:  # git cannot read it either; if it can, again() asks
                self._signs[path] = text = None
            if text is not None:
                texts[path] = text
        self._judge(texts, "HEAD")
        return self

    def again(self, files, was, commit):
        """Has somebody written one of these files between the look and the commit, and
        with it a key into the commit?

        `was`: the commit before, or None. -> the changes of `commit` without such
        files, as gitobjects.make() takes them, or None if it is right as it is.
        """
        late = [f for f in files if self._signs.get(f) is None
                or _sign(self.clone.on_disk(f)) != self._signs[f]]
        if not late:
            return None
        rows = {f: now for f, (_, now)
                in gitobjects.changed(self.clone.top, was, commit).items()}
        late = [f for f in late if rows.get(f)]
        texts = zip(late, gitobjects.blobs(self.clone.top, [rows[f][1] for f in late]))
        self._judge({f: text for f, text in texts if text is not None}, was)
        if not self.keys.keys() & set(late):
            return None
        return {f: now for f, now in rows.items() if f not in self.keys}

    def key_notes(self):
        """What is told at every save, for each file, until the line is gone."""
        return [("looks like a key", dict(file=path, line=line, what=kind))
                for path, (line, kind) in sorted(self.keys.items())]

    def password_notes(self, files):
        """What is told of these files, once for each text."""
        return _once(self.clone, [(path, *self.maybe[path]) for path
                                  in sorted(self.maybe.keys() & set(files))])


def _once(clone, rows):
    """`rows`: [(file, line, the id of its text)] -> what is told of those that were
    never named here.
    """
    place = clone.memfor + _NAMED
    named, out = _named(place), []
    for path, line, number in rows:
        if number not in named:
            named.append(number)
            out.append(("maybe a password", dict(file=path, line=line)))
    if out:
        wholefile.write_whole(place, json.dumps(named[-_KEPT:]))
    return out


def _named(place):
    """The ids of the texts that were named. If the list cannot be read it is empty."""
    try:
        ids = json.loads(savelist.read(place) or b"[]")
    except ValueError:
        return []
    return ids if isinstance(ids, list) else []


def look(clone, files):
    """Read these files and look for keys in what is new in them -> Look."""
    return Look(clone).read(files)


# --- in commits --------------------------------------------------------------
def _found(clone, rows, maybe=False):
    """The hits in new lines of `rows`: [(file, the entries before, the entry now)]
    -> [(file, (line, kind), text)]. `maybe`: also what may only be a password.

    A merge has several entries before. New is a line that none of them has.
    """
    rows = [row for row in rows if row[2]]
    texts = gitobjects.blobs(clone.top, [now[1] for _, _, now in rows])
    hits = []
    for (path, old, _), text in zip(rows, texts):
        exact, perhaps = keyscan.scan(text) if text else ([], [])
        if exact or maybe and perhaps:
            hits.append((path, old, text, sorted(exact + (perhaps if maybe else []))))
    before = gitobjects.blobs(clone.top, [entry[1] for _, old, _, _ in hits
                                          for entry in old if entry])
    out = []
    for path, old, text, found in hits:
        first = _first(found, set.intersection(*(
            keyscan.new_lines(text, before.pop(0) if entry else None) for entry in old)))
        if first:
            out.append((path, first, text))
    return out


def _named_in(hits):
    """The first one as the parts of a sentence, None without one."""
    if not hits:
        return None
    path, (line, kind), _text = hits[0]
    return dict(file=path, line=line, what=kind)


def in_change(clone, before, after):
    """A key in what is new in `after` -> dict(file, line, what), or None."""
    return _named_in(_found(clone, [
        (path, [old], now) for path, (old, now)
        in gitobjects.changed(clone.top, before, after).items()]))


def in_commits(clone, ours, up):
    """A key in one of the commits of `ours` that the server does not have, also if a
    later one took it out again -> dict(file, line, what), or None.

    Of a merge git names only what differs from both sides: the text that somebody has
    typed to end a conflict.
    """
    commits = gitenv.git(clone.top, "rev-list", ours,
                         *(["^" + up] if up else [])).stdout
    if not commits:
        return None
    said = iter(gitenv.names(clone.top, "diff-tree", "--stdin", "-r", "--root", "-z", "-c",
                             "--no-renames", "--raw", "--no-abbrev", inp=commits))
    rows = []
    for word in said:
        if word.startswith(":"):  # else it is the id of the next commit
            sides = len(word) - len(word.lstrip(":"))  # `:` one, `::` two before it
            *before, now = [("", number) if number.strip("0") else None for number
                            in word.split(" ")[sides + 1:2 * sides + 2]]
            rows.append((next(said), before, now))
    return _named_in(_found(clone, rows))


def arrived(clone, base, up):
    """What may be a key or a password in the news of others, once for each text. It
    is merged all the same: one note must not stop the news of everybody.
    """
    if not base:
        return []
    changed = gitobjects.changed(clone.top, base, up).items()
    hits = _found(clone, [(path, [old], now) for path, (old, now) in changed], maybe=True)
    return _once(clone, [(path, found[0], _id(text)) for path, found, text in hits])


_EXPORTS = [
    "WHY",
    "Look",
    "look",
    "in_change",
    "in_commits",
    "arrived",
]

__all__ = list(_EXPORTS)
