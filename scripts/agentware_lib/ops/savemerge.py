"""agentware_lib.ops.savemerge — my commit and the server's state become one commit (layer: ops).

Owns: Merge, which builds that commit beside the folder, file by file, and lays my
text on the shelf where the server's stands; Pushed, those that went out without an answer
yet, and when their texts leave the shelf again; join(), three texts joined line by
line; and only_added(), whether a text has only got new lines.
Does NOT own: what the fetched state says about teams and plans
(agentware_lib.ops.fetchedlook); fetching and sending; the person's folder, which
follows later (agentware_lib.ops.savemove); the sentences (agentware_lib.core.say).
Layer deps: ops -> core (frontmatter, notenames, orgkeys) and ops (fetchedlook,
gitenv, gitobjects, shelf).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

There is no `git merge` that can clash. The merged state begins as the server's, and
each file that I have changed is put into it, or laid on the shelf whole. Nothing is
taken for a rename: two notes made from one template would be taken for one.
"""

import os
import tempfile

import agentware_lib.core.frontmatter as frontmatter
import agentware_lib.core.notenames as notenames
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.shelf as shelf

TITLE = "memfor save"
_FILE = ("100644", "100755")
#: Of these both ends are kept, if both sides have only added lines. Of the two lists of git
#: too: a line that gave way would send what it has kept private.
_LOGS = (".jsonl", "/worklog.md", ".gitignore", ".gitattributes")
#: Another run has the plan: the sentence, where it is not the usual one.
_HELD = {fetchedlook.CHANGED: "plan changed"}


# --- texts -------------------------------------------------------------------
def join(clone, mine, base, theirs, both=False):
    """Three texts, joined line by line -> (text, clean); (None, False) if git cannot.

    Where both have changed the same lines theirs stand, and `clean` is False.
    `both`: the lines of both sides stay.
    """
    os.makedirs(clone.memfor, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=clone.memfor, prefix="tmp-") as folder:
        paths = [os.path.join(folder, name) for name in ("mine", "base", "theirs")]
        for path, text in zip(paths, (mine, base, theirs)):
            with open(path, "wb") as f:
                f.write(text or b"")

        def merged(*how):
            return gitenv.git(clone.top, "merge-file", "-p", "-q", *how, *paths,
                              ok=False)

        done = merged(*(["--union"] if both else []))
        clean = done.returncode == 0
        if 0 < done.returncode < 128:  # so many clashes: only those lines give way
            done = merged("--theirs")
    return (done.stdout, clean) if done.returncode == 0 else (None, False)


def only_added(base, text):
    """Do all lines of `base` still stand in `text`, in the same order?

    Else a line that one side has taken out would come back with the other side's.
    """
    rows, old = iter(gitobjects.lines(text)), gitobjects.lines(base)
    if not old[-1]:
        old.pop()
    return all(any(line == row for row in rows) for line in old)


def _is_text(entries, texts):
    """Files, no links, and nothing that git could join only by chance. git itself
    looks at the first 8,000 signs only.
    """
    return (all(entry[0] in _FILE for entry in entries if entry)
            and not any(text is None or b"\0" in text for text in texts))


# --- names -------------------------------------------------------------------
class _Names:
    """Which names can lie side by side on every system: `a` beside `a/b`, and
    `Plan.md` beside `plan.md`, cannot.
    """

    def __init__(self, paths):
        self._files, self._folders = {}, set()
        for path in paths:
            self.add(path)

    def _above(self, key):
        while "/" in key:
            key = key.rsplit("/", 1)[0]
            yield key

    def add(self, path):
        key = notenames.same_name(path)
        self._files[key] = path
        self._folders.update(self._above(key))

    def in_the_way(self, path):
        """The name there that this one cannot lie beside, or None."""
        key = notenames.same_name(path)
        if self._files.get(key, path) != path:
            return self._files[key]
        if key in self._folders:
            return path + "/"
        return next((self._files[above] for above in self._above(key)
                     if above in self._files), None)


# --- the merge ---------------------------------------------------------------
class Merge:
    """One merge. `look` is the fetchedlook.Look with the three commits.

    notes  [(situation, parts)] for core.say.saved, after commit()
    laid   the entries that it has made on the shelf
    made   the merged commit, after commit()
    out    True from the moment at which the server has it
    """

    def __init__(self, look):
        self.look, self.clone = look, look.clone
        self.notes, self.laid = [], []
        self.made, self.out = None, False
        top = self.clone.top
        self._mine = gitobjects.changed(top, look.base, look.ours) if look.ours else {}
        self._there = gitobjects.entries(top, look.up)
        # An older engine still sends local files. They leave git, not the folder.
        self._out = {path: entry for path, entry in self._there.items()
                     if not notenames.local(self.clone.inner(path))}
        self._names = None    # made when the first new name comes, after the deletions
        self._clashes = []    # (my path, the path there, base, mine, theirs)
        self._shelf = {}      # {(situation, what it is about): [(path, entry, parts)]}

    def commit(self):
        """The merged commit; the server's own if I have nothing new, mine if the
        server has nothing new.
        """
        look, top = self.look, self.clone.top
        # What I have deleted comes first: it may make room for a new name.
        paths = sorted(self._mine, key=lambda path: self._mine[path][1] is not None)
        held = look.held(paths)
        for path in paths:
            self._one(path, *self._mine[path], held)
        self._join()
        self._last_copies()
        new = {path: self._out.get(path) for path in {**self._out, **self._there}
               if self._out.get(path) != self._there.get(path)}
        behind = gitobjects.contains(top, look.up, look.ours)
        ahead = bool(look.ours) and gitobjects.contains(top, look.ours, look.up)
        if behind and not new:
            done = look.up
        elif ahead and self._out == gitobjects.entries(top, look.ours):
            done = look.ours
        else:
            parents = ([look.up] if behind else [look.ours] if ahead
                       else [look.ours, look.up])
            done = gitobjects.make(self.clone, look.up, new, parents, TITLE)
        self.made = done
        self._lay_aside()  # last: nothing after it can fail and leave a text there
        return done

    def take_back(self):
        """This merge has not gone out: the next round makes it again."""
        for folder in self.laid:
            shelf.clear(folder)
        self.laid, self.notes = [], []

    # --- one file
    def _one(self, path, base, mine, held):
        """`base`: this file in the common state, `mine`: as I have it, None: gone."""
        if notenames.local(self.clone.inner(path)):
            return
        at = self.look.follow(path)
        theirs = self._out.get(at) if at else None
        if mine == theirs:
            return
        holder = held.get(self.look.plan_of(path))
        if mine is None:
            self._deleted(at, base, theirs, holder)
        elif holder:
            self._aside(_HELD.get(holder.how, "plan held"), self.look.plan_of(path),
                        path, mine, who=holder.who or "?",
                        computer=holder.computer or "?")
        elif not at:
            self._aside("team gone", self.clone.team_of(path), path, mine)
        elif theirs in (base, None):  # nobody else has touched it, or he deleted it
            self._take(at, mine, path)
        else:
            self._clashes.append((path, at, base, mine, theirs))

    def _deleted(self, at, base, theirs, holder):
        """I have deleted it. If it was changed there, or another run has the plan, the
        text stays.
        """
        if holder:
            self.notes.append(("stays, plan held", dict(file=at)))
        elif theirs == base:
            self._out.pop(at)
        elif theirs:
            self.notes.append(("stays", dict(file=at)))

    def _take(self, at, entry, path):
        if at not in self._out:
            self._names = self._names or _Names(self._out)
            other = self._names.in_the_way(at)
            if other:
                self._aside("name taken", path, path, entry, other=other)
                return
            self._names.add(at)
        self._out[at] = entry

    def _last_copies(self):
        """An entry lay here twice, and each side has deleted another one of the two.
        Nobody wanted it to go, so mine stays.
        """
        follow = self.look.follow
        mine = {follow(path) or path: old for path, (old, new) in self._mine.items()
                if new is None and path.endswith(".md")}
        if not mine:
            return
        his = self._gone_there()
        theirs = self._ids(his)
        both = set(self._ids(mine).values()).intersection(theirs.values()) - {None}
        if both:
            both -= set(self._ids({path: entry for path, entry in self._out.items()
                                   if path.endswith(".md")}).values())
        for at in sorted(theirs):
            if theirs[at] in both:
                both.remove(theirs[at])
                self._out[at] = his[at]
                self.notes.append(("stays, last copy", dict(file=at)))

    def _gone_there(self):
        """{its name now: its entry}, the notes that they have deleted and I have not."""
        look, top, out = self.look, self.clone.top, {}
        here = gitobjects.entries(top, look.ours)
        for path, (old, new) in gitobjects.changed(top, look.base, look.up).items():
            if new is None and path.endswith(".md") and here.get(path) == old:
                at = look.follow(path)
                if at and at not in self._out:
                    out[at] = old
        return out

    def _ids(self, files):
        """{file: (its team, the id in its frontmatter), None without one}."""
        out = {}
        for path, text in zip(files, gitobjects.blobs(
                self.clone.top, [entry[1] for entry in files.values()])):
            fields, _ = frontmatter.split_frontmatter((text or b"").decode("utf-8", "replace"))
            number = fields and fields.get("id")
            out[path] = (self.clone.team_of(path), number) if number else None
        return out

    # --- files that both have changed
    def _join(self):
        """Text is joined line by line. Of all else the server's stands, and mine goes
        to the shelf whole.
        """
        wanted = [entry[1] for _, _, base, mine, theirs in self._clashes
                  for entry in (base or mine, mine, theirs)]
        got = gitobjects.blobs(self.clone.top, wanted)
        for number, (path, at, base, mine, theirs) in enumerate(self._clashes):
            old, here, there = got[3 * number:3 * number + 3]
            old = old if base else b""
            text, clean = None, False
            if at == self.clone.pre + orgkeys.ORG_REGISTRY_REL:
                text, clean = fetchedlook.join_registry(old or None, here, there,
                                                        self.look.moved)
            elif _is_text((base, mine, theirs), (old, here, there)):
                log = path.endswith(_LOGS) and all(only_added(old, t)
                                                   for t in (here, there))
                text, clean = join(self.clone, here, old, there, both=log)
            if text is not None:
                same_mode = base and mine[0] == base[0]
                self._out[at] = (theirs[0] if same_mode else mine[0],
                                 self._written(text, there, theirs))
            if not clean:
                self._aside("no text" if text is None else "lost a conflict", path,
                            path, mine)

    def _written(self, text, there, theirs):
        """The id of this text in git."""
        if text == there:
            return theirs[1]
        return gitenv.line(self.clone.top, "hash-object", "-w", "--stdin", inp=text)

    # --- the shelf
    def _aside(self, situation, about, path, entry, **parts):
        """My text is laid on the shelf, one entry for all that has one reason."""
        self._shelf.setdefault((situation, about), []).append((path, entry, parts))

    def _lay_aside(self):
        rows = [row for group in self._shelf.values() for row in group]
        texts = dict(zip((row[0] for row in rows), gitobjects.blobs(
            self.clone.top, [entry[1] for _, entry, _ in rows])))
        try:
            for (situation, _), group in self._shelf.items():
                folder = None
                for path, entry, _ in group:
                    text = texts[path]
                    if text is None:  # a link to a commit of another repository
                        text = b"Subproject commit " + entry[1].encode() + b"\n"
                    made = shelf.lay(
                        self.clone, path, text, self.look.ours, folder,
                        gone=None if self.look.follow(path) else self.look.up)
                    if folder is None:
                        folder = made
                        self.laid.append(folder)
                self.notes.append((situation, dict(
                    group[0][2], file=[path for path, _, _ in group], shelf=folder,
                    number=os.path.basename(folder))))
        except BaseException:  # this merge does not go out, so nothing of it stays
            self.take_back()
            raise


class Pushed:
    """The merges of one send that went out and that the server has said nothing about yet.
    It can still be at work with them, and takes one as long as its branch stands where it
    stood. What a merge has laid on the shelf goes only if the merge is neither on the
    server nor in the branch here, and can come to neither any more.

    rows  [(the commit, the common state, where the server stood, its Merge or None)]
    """

    def __init__(self, clone):
        self.clone, self.rows = clone, []

    def add(self, new, base, up, merge):
        """Right before the push: from now on nobody knows."""
        self.rows.append((new, base, up, merge))

    def again(self, ours, up):
        """The merge of just these two, to be pushed once more: whichever comes, it is it."""
        return next((merge for *_, was, merge in self.rows
                     if merge and was == up and merge.look.ours == ours), None)

    def answered(self, yes):
        """The last push has an answer -> its merge, None if an earlier push of the same one
        has none yet.
        """
        merge = self.rows[-1][-1]
        if merge and yes:
            merge.out = True
        self.rows.pop()
        if yes:
            self._settled(merge)
        return merge if all(row[-1] is not merge for row in self.rows) else None

    def come(self, up):
        """Now the server stands at `up` -> (the commit, the common state, the Merge) of the
        one that it has, or None.
        """
        for new, base, _, merge in self.rows:
            if up and gitobjects.contains(self.clone.top, up, new):
                if merge:
                    merge.out = True
                self._settled(merge)
                return new, base, merge
        if any(was != up for _, _, was, _ in self.rows):
            self._settled(None)
        return None

    def _settled(self, but):
        old, self.rows = self.rows, []
        for *_, merge in old:
            if merge is not but:
                self.forget(merge)

    def forget(self, merge):
        if not merge or merge.out or os.path.exists(self.clone.moving):
            return
        here = self.clone.head()  # None in a clone that has no commit yet
        if not (here and merge.made and gitobjects.contains(self.clone.top, here, merge.made)):
            merge.take_back()


_EXPORTS = [
    "TITLE",
    "join",
    "only_added",
    "Merge",
    "Pushed",
]

__all__ = list(_EXPORTS)
