"""agentware_lib.ops.savehidden — what is to stay on this computer stays here (layer: ops).

Owns: taken_out() and leaving(), which files a person has taken out of git by hand, and
which only half; and Rules, the older lists of .gitignore and .gitattributes that still
count here: hold(), the files that they keep, and note().
Does NOT own: the lines as one list and what the news did to them
(agentware_lib.ops.savelines), and what one means (agentware_lib.ops.gitrules); which
files go into git otherwise (agentware_lib.ops.savelist); the commit
(agentware_lib.ops.saver); the move of the folder (agentware_lib.ops.savemove).
Layer deps: ops -> core (notenames, wholefile) and ops (gitenv, gitobjects, gitrules,
savelines, savelist).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A line of .gitignore keeps a private file here, and a line of .gitattributes sends it
through a filter that encrypts it. The news of the others can end both: the line goes, a
line with `!` comes, or the folder of the team gets another name. By hand a person would
see the file in `git status`. memfor adds by itself, so for memfor the old lists go on
counting. Not the files are written down but the lists: so a file that comes later, or
that was away for a day, is as private as the others.

Two questions, never one: what did the old lists say, each whole and in its own order,
and what do those of today say. What an old one keeps and today's do not, waits.

News is whatever lies between the commit of the last look and the one that is open now,
whoever has brought it. Released is a file that a person has added with git, as long as
it is staged and lies here with the same text; and a line that he takes out in the open
folder, if git does not know the text from elsewhere. In doubt the file stays here.
"""

import json
import os
import re

import agentware_lib.core.notenames as notenames
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.gitrules as gitrules
import agentware_lib.ops.savelines as savelines
import agentware_lib.ops.savelist as savelist
from agentware_lib.ops.savelines import READ

_NOTE = "/memfor/rules"  # below the git folder of this one worktree
_COMMIT = re.compile(r"[0-9a-f]{40,64}")
_MANY = 60               # so many lines that go at once are weighed as a whole
_RELEASE = "If it is for everybody, type  git add  and its name, then the next save takes it along"
_IGNORED = "git has ignored it here until now: %s. " + _RELEASE
_FILTER = "it would go out without its filter `%s`: %s. " + _RELEASE
_GONE, _CAME = "the line `%s` of %s is gone", "the line `%s` has come into %s"
_OLD = "a line that is gone has done it"
_RENAMED, _OUT = "its folder has another name now", "you have taken it out of git"


# --- taken out of git by hand -------------------------------------------------
def taken_out(clone, gone):
    """The files that a person has taken out of git by hand, among `gone` -> (those that
    git ignores, those that it does not ignore yet).

    `git rm --cached` and a line in .gitignore: the last commit has them, the index
    does not, they lie here and git ignores them. Between the two steps they are half
    out: nobody puts them back, or what is written there later goes to everybody.
    Without an index file nobody has taken out anything.
    """
    def here(path):  # not behind a link: there git gives no answer at all
        full = clone.on_disk(path)
        folder = os.path.join(os.path.realpath(clone.top), os.path.dirname(path))
        return (os.path.isfile(full) and os.path.realpath(os.path.dirname(full))
                == os.path.normpath(folder))

    out = [f for f in gone if here(f)]
    if not out or not os.path.exists(clone.own + "/index"):
        return [], []
    have = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
    out = [f for f, spelled in zip(out, clone.spelled(out, have))
           if f == spelled and not notenames.local(clone.inner(f))]
    if not out:
        return [], []
    done = gitenv.git(clone.top, "check-ignore", "-z", "--stdin", inp=gitenv.feed(out),
                      ok=False)
    if done.returncode not in (0, 1):  # no answer is no "no"
        raise gitenv.GitError(gitenv.why(done))
    ignored = [os.fsdecode(f) for f in done.stdout.split(b"\0") if f]
    return ignored, [f for f in out if f not in ignored]


def leaving(clone, commit):
    """All files that `commit` has and that a person has taken out of git since, half or
    whole.
    """
    ignored, half = taken_out(clone, gitenv.names(
        clone.top, "diff-index", "--cached", "-z", "--name-only", "--no-renames",
        "--diff-filter=D", commit, "--", *clone.mem) if commit else [])
    return {*ignored, *half}


# --- what has been written down -----------------------------------------------
def _rows(said):
    """One list of savelines, as it was written down."""
    if not all(len(row) == 3 and isinstance(row[0] + row[2], str)
               and isinstance(row[1], (str, type(None))) for row in said):
        raise ValueError(said)
    return said


def _read(clone):
    """The note of the last look. One that cannot be read is none: then this look is the
    first one.
    """
    nothing = {"at": None, "ignored": [], "out": [], "plain": {}, "here": {}, **{
        key: {kind: [] for kind in READ} for key in ("then", "less", "more")}}
    try:
        data = json.loads(savelist.read(clone.own + _NOTE) or b"{}")
        if not data:
            return nothing
        if data["at"] is not None and not _COMMIT.fullmatch(data["at"]):
            return nothing
        out = {"at": data["at"], "plain": dict(data["plain"]),
               "ignored": [name + "" for name in data["ignored"]],
               "out": [name + "" for name in data["out"]],
               "then": {kind: [_rows(one) for one in data["then"][kind]] for kind in READ}}
        for key in ("here", "less", "more"):
            out[key] = {kind: _rows(data[key][kind]) for kind in READ}
        return out
    except (ValueError, TypeError, KeyError, AttributeError):
        return nothing


# --- the lines that count here ------------------------------------------------
def _keys(rows):
    return {(row[0], row[2]) for row in rows}


def _opens(kind, row):
    """Can this line, when it comes, end what another one keeps here? Of attributes each
    one can.
    """
    return kind == gitrules.ATTRIBUTES or row[0][0] == "!"


class Rules:
    """What git kept here until now, at this moment. It only looks; note() writes.

    here    {kind: rows}: the lists as they lie here now
    then    {kind: [rows]}: older lists that still keep something here, each one whole
    out     the files that a person has taken out of git with a commit of his own
    """

    def __init__(self, clone, head=None):
        self.clone, self.was = clone, _read(clone)
        self.at = head or clone.head()
        self._known, self._yes, self._lists_of_his, self._texts_in_git = None, None, {}, {}
        self._look()
        news = savelines.News(clone, self.was["at"] or savelines.oldest(clone), self.at)
        self.then, self.less, self.more = {}, {}, {}
        for kind in READ:
            self._learn(kind, news)
        self._taken_out(news)
        self.plain = self._plain_in_git() if self.was["plain"] else {}

    # --- the lists here
    def _look(self):
        """What is in git (`saved`) and what lies here (`disk`). A file that is missing as a
        whole is no wish, and git itself can have left it out of the folder: its lines
        count all the same.
        """
        paths = self._lists()
        saved = gitobjects.texts(self.clone.top, "HEAD", paths) if self.at else {}
        disk = {path: savelist.read(self.clone.on_disk(path)) for path in paths}
        self.disk = {path: text for path, text in disk.items() if text is not None}
        self.saved = {kind: savelines.rows(kind, saved) for kind in READ}
        self.here = {kind: savelines.rows(kind, {**saved, **self.disk}) for kind in READ}

    def _lists(self):
        """Each file of lines that git reads here: also one that is not in git, and one that
        ignores itself, for a pull writes over it without a word. Not one in a folder that
        is ignored as a whole: there git reads none.
        """
        rows = gitenv.names(self.clone.top, "ls-files", "-z", "-t", "-c", "-o", "--", *(
            ":(top,glob)**/" + name for name in READ))
        folders = {row: savelines.where(row[2:])[1][:-1] for row in rows if row[0] == "?"}
        closed = self._ignored_now(sorted({*folders.values()} - {""}))
        return list(dict.fromkeys(row[2:] for row in rows
                                  if folders.get(row) not in closed))

    def _own(self, kind):
        """The lines of the person's own lists: the one for all clones, then the one of
        this clone, which goes before it.
        """
        if kind not in self._lists_of_his:
            setting, usual, here = (
                ("core.excludesFile", "ignore", "exclude") if kind == gitrules.IGNORE
                else ("core.attributesFile", "attributes", "attributes"))
            path = gitenv.asked(self.clone.top, "config", "--type=path", setting)
            texts = [savelist.read(at) for at in (path or os.path.join(
                gitenv.environment().get("HOME") or "", ".config", "git", usual),
                self.clone.common + "/info/" + here)]
            self._lists_of_his[kind] = [line for text in texts
                                        for line in READ[kind](text, "")]
        return self._lists_of_his[kind]

    def _whole(self, kind, rows):
        return [*self._own(kind), *(row[0] for row in rows)]

    # --- the person's own word for a line
    def _typed(self, path):
        """Has a person written the text that this list has here? Not if git knows it from
        elsewhere: from the last commit, another branch, a stash, or as staged. Then git has
        put it here, and what is missing in it is no wish of anybody.
        """
        if path not in self.disk or "\n" in path:
            return False
        if path not in self._texts_in_git:
            top = self.clone.top
            places = ["", "HEAD", "ORIG_HEAD", self.was["at"] or "HEAD", *gitenv.line(
                top, "for-each-ref", "--format=%(refname)").split()]
            self._texts_in_git[path] = {gitobjects.same(text) for text in gitobjects.blobs(
                top, ["%s:%s" % (place, path) for place in places]) if text is not None}
        return gitobjects.same(self.disk[path]) not in self._texts_in_git[path]

    def _his(self, kind, old):
        """(the lines of the last commit that he has taken out here, those that he has put
        in here and that can open something). `old`: the lists of the last look.
        """
        saved, here, old = self.saved[kind], self.here[kind], _keys(old)
        less, more = _keys(self.was["less"][kind]), _keys(self.was["more"][kind])
        return ([row for row in saved if (row[0], row[2]) not in _keys(here)
                 and ((row[0], row[2]) in less
                      or (row[0], row[2]) in old and self._typed(row[2]))],
                [row for row in here if _opens(kind, row)
                 and (row[0], row[2]) not in _keys(saved)
                 and ((row[0], row[2]) in more
                      or (row[0], row[2]) not in old and self._typed(row[2]))])

    # --- the older lists
    def _learn(self, kind, news):
        """Which older lists count on: those of the last looks, that of the last one, and
        each one that has come and gone since.
        """
        here = self.here[kind]
        before = self.was["here"].get(kind, here)
        less, more = self._his(kind, before if self.was["here"] else self.saved[kind])
        self.less[kind], self.more[kind] = less, more
        less = _keys(less + self.was["less"][kind])
        more = more + self.was["more"][kind]
        new = [before] + [savelines.with_text(kind, base, path, text)
                          for path, text in news.texts if savelines.where(path)[0] == kind
                          for base in ((here, before) if before != here else (here,))]

        def his_word(rows):
            rows = [row for row in rows if (row[0], row[2]) not in less]
            return rows + [row for row in more if row not in rows]

        old, new = ([his_word(self._other_names(kind, rows, news.names)) for rows in some]
                    for some in (self.was["then"][kind], new))
        new = [rows for rows in new if not self._says_no_more(kind, rows)]
        if kind == gitrules.IGNORE and new:
            new = self._weighed(new, news.names)
        self.then[kind] = []
        for rows in old + new:
            if rows not in self.then[kind] and not self._says_no_more(kind, rows):
                self.then[kind].append(rows)

    def _other_names(self, kind, rows, names):
        """The lines that name the old folder of a team count for the new one too: also those
        of the person's own lists, and whatever was ignored there.
        """
        if not names:
            return rows
        own = [[new, None, ""] for new in (gitrules.renamed(line, names)
                                           for line in self._own(kind)) if new]
        there = [[new, None, ""] for new in (
            gitrules.renamed("/" + gitrules.literal(path), names)
            for path in self.was["ignored"]) if new] if kind == gitrules.IGNORE else []
        return own + savelines.renamed(rows, names) + there

    def _says_no_more(self, kind, rows):
        """Do the lists of today keep all that these rows keep, by their words alone?"""
        here = self.here[kind]
        if kind == gitrules.ATTRIBUTES and not any("[attr]" in x[0] for x in rows + here):
            rows, here = ([x for x in some if "filter" in x[0]] for some in (rows, here))
        if kind == gitrules.ATTRIBUTES and not rows:
            return True
        lines = [row[0] for row in rows]
        return lines == [row[0] for row in here if row[0] in lines] and not any(
            _opens(kind, row) for row in here if row[0] not in lines)

    def _weighed(self, new, names):
        """Those that keep something here, each without the lines that are gone and that
        kept nothing: else nobody could make a kind of files common again without a word of
        each person for each of them.
        """
        kind, shown = gitrules.IGNORE, self._shown(names)
        found = gitrules.deciding(self.clone, [self._whole(kind, x) for x in new], shown)
        new = [rows for rows, files in zip(new, found) if files]
        here = {row[0] for row in self.here[kind]}
        gone = [(at, row) for at, rows in enumerate(new) for row in rows
                if row[0] not in here and row[0][0] != "!"]
        if len(gone) > _MANY:  # one list for each of them would be too many
            return new
        found = gitrules.deciding(self.clone, [
            [x[0] for x in new[at] if x == row or x[0][0] == "!"] for at, row in gone], shown)
        idle = [(at, row) for (at, row), files in zip(gone, found) if not files]
        return [[row for row in rows if (at, row) not in idle]
                for at, rows in enumerate(new)]

    def _shown(self, names):
        """What git would show now of the files that lie here or were ignored here."""
        new = [f for f in gitenv.names(self.clone.top, "ls-files", "-z", "-o",
                                       "--exclude-standard", "--", *self.clone.mem)
               if self._counts(f)]
        old = {f + "x" if f.endswith("/") else f for f in self.was["ignored"]}
        old |= {new_folder + f[len(folder):] for folder, new_folder in names.items()
                for f in old if f.startswith(folder)}
        return new + sorted(old - self._ignored_now(sorted(old)))

    def _ignored_now(self, files):
        done = gitenv.git(self.clone.top, "check-ignore", "--no-index", "-z", "--stdin",
                          inp=gitenv.feed(files), ok=False).stdout if files else b""
        return {os.fsdecode(f) for f in done.split(b"\0") if f}

    def _counts(self, path):
        inner = self.clone.inner(path)
        return bool(inner) and not notenames.local(inner + ("x" if path[-1] == "/" else ""))

    # --- the files that a person has named himself
    def yes(self):
        """The files that he has added with git, with just the text that lies here."""
        if self._yes is None:
            self._yes = {row[3:] for row in gitenv.names(
                self.clone.top, savelist.LITERAL, "status", "--porcelain", "-z",
                "--no-renames", "--untracked-files=no", "--", *self.clone.mem)
                if row[0] in "AMT" and row[1] == " "}
        return self._yes

    def tracked(self):
        """All that the last commit has of the memory."""
        if self._known is None:
            self._known = set(gitenv.names(
                self.clone.top, "ls-tree", "-r", "-z", "--full-tree", "--name-only",
                self.at) if self.at else ())
        return self._known

    def _taken_out(self, news):
        """`git rm --cached`, and then a commit by hand: the file lies here still. Not one
        like `.team-id`: that is no note, and memfor has made it anew. Nor one that the
        command has made just now, where none was: that is a new note with an old name.
        """
        out = {*self.was["out"], *(f for f in news.gone if self._counts(f)
                                   and self.clone.inner(f)[0] != "."
                                   and savelist.is_file(self.clone, f)
                                   and not wholefile.is_fresh(self.clone.on_disk(f)))}
        out |= {new + f[len(old):] for old, new in news.names.items()
                for f in out if f.startswith(old)}
        self.out = sorted(out - self.tracked()) if out else []

    def _ids(self, *words):
        """{file: the id of its text}, from `ls-tree` or `ls-files -s`."""
        return {row.split("\t", 1)[1]: row.split("\t", 1)[0].split() for row in
                gitenv.names(self.clone.top, savelist.LITERAL, *words)}

    def _plain_in_git(self):
        """{file: ""}: a person has once added its text though its filter is gone, and that
        text is in git. So git has it as plain text, and the next one need not wait again,
        as long as the file stays in git and gets no filter.
        """
        was = self.was["plain"]
        files = [f for f in was if f in self.tracked()]
        have = self._ids("ls-tree", "-z", "--full-tree", self.at, "--", *files) if files else {}
        now = gitrules.filters_now(self.clone, files)
        return {f: "" for f in files if f not in now and was[f] in ("", have[f][2])}

    # --- the files that wait
    def _why(self, kind, rows, number, today):
        """Why a file waits that the row `number` of this older list keeps."""
        number = -1 if number is None else number - len(self._own(kind))
        here = _keys(self.here[kind])
        if number >= 0:
            line, path = rows[number][1:]
            if line is None:
                return _RENAMED
            if today or (rows[number][0], path) not in here:
                return _GONE % (line, path)
        lines = [row[0] for row in rows]
        return next((_CAME % (row[1], row[2]) for row in self.here[kind]
                     if _opens(kind, row) and row[0] not in lines), _OLD)

    def _new_ones(self, files):
        """{file: why} of the new files that an older list ignores. Today's is asked too: it
        can have changed since this look, by a pull at this moment.
        """
        kind = gitrules.IGNORE
        lists = [*self.then[kind], self.here[kind]]
        found = gitrules.deciding(self.clone, [self._whole(kind, x) for x in lists], files)
        out = {f: _IGNORED % _OUT for f in files if f in self.out}
        for at, (rows, some) in enumerate(zip(lists, found)):
            for path, number in some.items():
                if path not in out:
                    out[path] = _IGNORED % self._why(kind, rows, number, at == len(lists) - 1)
        return out

    def _unfiltered(self, files):
        """{file: why} of those that an older list gives a filter, and today's do not."""
        kind, out = gitrules.ATTRIBUTES, {}
        for rows in filter(None, [*self.then[kind], self.here[kind]] if files else []):
            old = gitrules.filtered(self.clone, self._whole(kind, rows), files)
            now = gitrules.filters_now(self.clone, sorted(old))
            for path, name in old.items():
                if now.get(path) != name:
                    out.setdefault(path, (name, rows))
        first = next(iter(sorted(out)), None)  # only this one is told with its reason
        if first is None:
            return {}
        name, rows = out[first]
        number = next((at for at, row in reversed(list(enumerate(rows))) if gitrules.filtered(
            self.clone, [row[0]], [first])), None)
        why = self._why(kind, rows, None if number is None else number + len(
            self._own(kind)), rows is self.here[kind])
        return {path: _FILTER % (out[path][0], why) for path in sorted(out)}

    def hold(self, files, known=None, word=True):
        """{file: why}, those among `files` that stay here. `known`: all that git has, if it
        is not the last commit of this look. `word` False: whether or not a person has
        added them.
        """
        files = [f for f in files if os.path.lexists(self.clone.on_disk(f))]
        known = self.tracked() if known is None else set(known)
        out = self._unfiltered([f for f in files if f not in self.plain])
        out.update(self._new_ones([f for f in files if f not in known]))
        return {f: why for f, why in out.items() if f not in self.yes()} if word and out else out

    def note(self):
        """Write down what counts here now, and what git ignores."""
        plain = dict(self.plain)
        said = self._unfiltered(sorted(self.yes())) if self.then[gitrules.ATTRIBUTES] else ()
        if said:
            plain.update((f, row[1]) for f, row in self._ids(
                "ls-files", "-s", "-z", "--", *said).items() if f not in plain)
        old = sorted(self.was["ignored"])
        still = self._ignored_now([f + "x" if f.endswith("/") else f for f in old])
        ignored = {f for f in old if (f + "x" if f.endswith("/") else f) in still}
        ignored |= {f for f in gitenv.names(
            self.clone.top, "ls-files", "-z", "-o", "-i", "--exclude-standard",
            "--directory", "--", *self.clone.mem) if self._counts(f)}
        text = json.dumps(dict(
            at=self.at, here=self.here, then=self.then, less=self.less, more=self.more,
            out=self.out, plain=plain, ignored=sorted(ignored))).encode()
        if text != savelist.read(self.clone.own + _NOTE):
            wholefile.write_whole(self.clone.own + _NOTE, text)


_EXPORTS = [
    "taken_out",
    "leaving",
    "Rules",
]

__all__ = list(_EXPORTS)
