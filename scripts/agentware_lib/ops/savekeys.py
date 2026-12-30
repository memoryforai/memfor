"""agentware_lib.ops.savekeys — no key goes into git with a save (layer: ops).

Owns: look(), which of the files of a save hold a key or what may be a password, in
lines that git does not have yet, or are called like a key; Look.again(), the same
question for what git has really committed; in_commits() and in_change(), the same before
anything is sent, there also for the messages of the commits;
arrived(), what came from others; not_meant(), what nobody means who names a folder;
what a person is told, and that a password is named once per text.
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


def _id(text):
    """A name for a text that does not show it: the one that git has for it."""
    text = gitobjects.same(text)
    return hashlib.sha1(b"blob %d\0" % len(text) + text,
                        usedforsecurity=False).hexdigest()


def _ids(text):
    """The names that git can have for this text: as it lies there, or with its line ends."""
    return _id(text), hashlib.sha1(b"blob %d\0" % len(text) + text,
                                   usedforsecurity=False).hexdigest()


def _first(found, new):
    return next(((line, kind) for line, kind in found if line in new), None)


def not_meant(folder, files):
    """Those among `files`, names below a folder that a command brings in, that nobody means
    who names the folder: hidden ones, and those that may hold a key or a password.
    """
    out = []
    for name in files:
        if any(part.startswith(".") for part in name.split("/")) or keyscan.in_name(name):
            out.append(name)
            continue
        with open(os.path.join(folder, *name.split("/")), "rb") as f:
            if any(keyscan.scan(f.read())):
                out.append(name)
    return out


class Look:
    """What a look at the files of a save has found.

    keys   {file: (line, kind)}: it stays out of git, whole. Line 0: its name is the key
    maybe  {file: (line, the id of its text)}: it goes, and is named once
    """

    def __init__(self, clone):
        self.clone, self.keys, self.maybe, self._seen = clone, {}, {}, {}

    def _judge(self, texts, before):
        """Sort these files {name: text} -> those with a key. `before(names)`: {name: its
        text before}. Only lines that this one does not have count: an
        old one stops nobody, and nobody hears of it twice. Nor does an old name.
        """
        found = {f: hits for f, hits in ((f, keyscan.scan(t)) for f, t in texts.items())
                 if any(hits) or keyscan.in_name(f)}
        old, out = before(found) if found else {}, set()
        for path, (exact, maybe) in found.items():
            new = keyscan.new_lines(texts[path], old[path])
            sure, perhaps = _first(exact, new), _first(maybe, new)
            name = keyscan.in_name(path)
            if name and old[path] is None:
                sure = 0, name
            if sure:
                self.keys[path] = sure
                out.add(path)
            elif perhaps:
                self.maybe[path] = (perhaps[0], _id(texts[path]))
        return out

    def read(self, files):
        texts = {}
        for path in files:
            try:
                text = savelist.read(self.clone.on_disk(path))
            except OSError:  # git cannot read it either; if it can, again() asks
                text = None
            if text is not None:
                texts[path], self._seen[path] = text, _ids(text)
        self._judge(texts, lambda names: gitobjects.texts(self.clone.top, "HEAD", names))
        return self

    def unseen(self, rows):
        """Is there a text among them that this look has not seen? `rows`: see
        gitobjects.changed().
        """
        return any(now and now[1] not in self._seen.get(path, ())
                   for path, (_, now) in rows.items())

    def again(self, rows):
        """What git has really committed: [(file, its entry before, its entry now)].

        Only a text that this look has not seen is read once more: somebody has written
        the file between the look and the commit, or a hook has added it.
        -> the files among them that hold a key now.
        """
        top = self.clone.top
        late = {path: (old, now) for path, old, now in rows
                if now and now[1] not in self._seen.get(path, ())}
        texts = zip(late, gitobjects.blobs(top, [now[1] for _, now in late.values()]))

        def before(names):
            had = [path for path in names if late[path][0]]
            return {**dict.fromkeys(names), **dict(zip(had, gitobjects.blobs(
                top, [late[path][0][1] for path in had])))}

        return self._judge({path: text or b"" for path, text in texts}, before)

    def key_notes(self):
        """What is told at every save, for each file, until the line is gone."""
        return [("looks like a key", dict(file=path, line=line, what=kind)) if line else
                ("a key as a name", dict(file=keyscan.without(path), what=kind))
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
def _lines(text, maybe):
    exact, perhaps = keyscan.scan(text) if text else ([], [])
    return sorted(exact + (perhaps if maybe else []))


def _found(clone, rows, maybe=False):
    """The hits in new lines of `rows`: [(file, the entries before, the entry now)]
    -> [(file, (line, kind), text)]. `maybe`: also what may only be a password.

    A merge has several entries before. New is a line that none of them has. Line 0: the
    file is new, and its name is a key.
    """
    rows = [row for row in rows if row[2]]
    texts = gitobjects.blobs(clone.top, [now[1] for _, _, now in rows])
    out = [(path, (0, keyscan.in_name(path)), text or b"")
           for (path, old, _), text in zip(rows, texts)
           if not any(old) and keyscan.in_name(path)]
    hits = [(path, old, text, lines) for (path, old, _), text in zip(rows, texts)
            for lines in [_lines(text, maybe)] if lines]
    before = gitobjects.blobs(clone.top, [entry[1] for _, old, _, _ in hits
                                          for entry in old if entry])
    for path, old, text, found in hits:
        first = _first(found, set.intersection(*(
            keyscan.new_lines(text, before.pop(0) if entry else None) for entry in old)))
        if first:
            out.append((path, first, text))
    return out


def _named_in(hits):
    """The first one: (situation, parts) for core.say.saved, None without one."""
    if not hits:
        return None
    path, (line, kind), _text = hits[0]
    if not line:
        return "a key waits, a name", dict(file=keyscan.without(path), what=kind)
    return "a key waits", dict(file=path, line=line, what=kind)


def in_change(clone, before, after):
    """A key in what is new in `after` -> (situation, parts), or None."""
    return _named_in(_found(clone, [
        (path, [old], now) for path, (old, now)
        in gitobjects.changed(clone.top, before, after).items()]))


def _in_messages(clone, ours, up):
    """The same for what the commits themselves say: a message goes to everybody too."""
    said = gitenv.git(clone.top, "log", "-z", "--format=%h%n%B", ours,
                      *(["^" + up] if up else [])).stdout
    for row in said.split(b"\0"):
        commit, _, message = row.partition(b"\n")
        exact, _ = keyscan.scan(message)
        if exact:
            return "a key waits, a message", dict(
                commit=commit.decode(), line=exact[0][0], what=exact[0][1])
    return None


def in_commits(clone, ours, up):
    """A key in one of the commits of `ours` that the server does not have, also if a
    later one took it out again -> (situation, parts), or None.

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
    return _named_in(_found(clone, rows)) or _in_messages(clone, ours, up)


def arrived(clone, base, up):
    """What may be a key or a password in the news of others, once for each text. It
    is merged all the same: one note must not stop the news of everybody.
    """
    if not base:
        return []
    changed = gitobjects.changed(clone.top, base, up).items()
    hits = _found(clone, [(path, [old], now) for path, (old, now) in changed], maybe=True)
    return _once(clone, [(path, found[0], _id(text)) for path, found, text in hits
                         if found[0]])


_EXPORTS = [
    "WHY",
    "not_meant",
    "Look",
    "look",
    "in_change",
    "in_commits",
    "arrived",
]

__all__ = list(_EXPORTS)
