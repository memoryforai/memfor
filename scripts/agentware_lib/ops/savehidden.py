"""agentware_lib.ops.savehidden — what is to stay on this computer stays here (layer: ops).

Owns: taken_out() and leaving(), which files a person has taken out of git by hand, and
which only half; and Rules, the lines of .gitignore and .gitattributes that others have
taken away and that still count here: hold(), the files that they keep, and note().
Does NOT own: what a line means (agentware_lib.ops.gitrules); which files go into git
otherwise (agentware_lib.ops.savelist); the commit (agentware_lib.ops.saver); the move
of the folder (agentware_lib.ops.savemove).
Layer deps: ops -> core (notenames, teamid, wholefile) and ops (fetchedlook, gitenv,
gitobjects, gitrules, savelist).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A line of .gitignore keeps a private file here, and a line of .gitattributes sends it
through a filter that encrypts it. The news of the others can end both: the line goes, a
line with `!` comes, or the folder of the team gets another name. By hand a person would
see the file in `git status`. memfor adds by itself, so for memfor the old line goes on
counting. Not the files are written down but the lines: so a file that comes later, or
that was away for a day, is as private as the others.

News is whatever lies between the commit of the last look and the one that is open now,
whoever has brought it. Released is a file that a person adds with git, and a line that
he changes himself in the open folder. A line that he has open there, and that goes
together with its file or when others bring this file, he has not changed himself.
"""

import json
import os

import agentware_lib.core.notenames as notenames
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.gitrules as gitrules
import agentware_lib.ops.savelist as savelist

_NOTE = "/memfor/rules"  # below the git folder of this one worktree
_MANY = 60               # so many lines that go at once are weighed as a whole
_READ = {gitrules.IGNORE: gitrules.ignoring, gitrules.ATTRIBUTES: gitrules.giving}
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


# --- the lines ---------------------------------------------------------------
def _where(path):
    """(which of the two files it is or None, its folder)."""
    folder, _, name = path.rpartition("/")
    return name if name in _READ else None, folder + "/" if folder else ""


def _gather(texts):
    """{kind: {line from the top: (the line, its file)}} of these files {path: text}, the
    ones further up first: a line further down counts more.
    """
    out = {kind: {} for kind in _READ}
    for path in sorted(texts, key=lambda path: (path.count("/"), path)):
        kind, folder = _where(path)
        for anew, line in _READ[kind](texts[path] or b"", folder).items():
            out[kind].pop(anew, None)
            out[kind][anew] = line, path
    return out


def _opens(kind, line):
    """Can this line, when it comes, end what another one keeps here? Of attributes each
    one can.
    """
    return kind == gitrules.ATTRIBUTES or line.startswith("!")


# --- what has been written down -----------------------------------------------
def _table(table, fits):
    """{kind: {line: what belongs to it}}, without all that does not fit."""
    table = table if isinstance(table, dict) else {}
    return {kind: {line: what for line, what in table[kind].items() if fits(what)}
            if isinstance(table.get(kind), dict) else {} for kind in _READ}


def _read(clone):
    """The note of the last look. What is no list or no table in it is empty."""
    try:
        data = json.loads(savelist.read(clone.own + _NOTE) or b"{}")
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    out = {"at": data.get("at") if isinstance(data.get("at"), str) else None}
    for key in ("lines", "here"):  # {line: [the line, its file]}
        out[key] = _table(data.get(key), lambda row: isinstance(row, list) and len(row) == 2)
    for key in ("kept", "against", "less"):
        out[key] = _table(data.get(key), lambda why: isinstance(why, str))
    out["more"] = {kind: {line: row for line, row in out["here"][kind].items()
                          if line not in out["lines"][kind]} for kind in _READ}
    for key in ("ignored", "released"):
        names = data.get(key) if isinstance(data.get(key), list) else []
        out[key] = {f for f in names if isinstance(f, str)}
    return out


class _News:
    """What has come between two commits."""

    def __init__(self, clone, before, now):
        self.clone, self.texts, self.gone, self.names = clone, [], [], {}
        steps = self._steps(before, now) if before and before != now else None
        if steps is None:
            return
        ids = [(path, number) for path, number in steps if _where(path)[0]]
        texts = gitobjects.blobs(clone.top, [number for _, number in ids])
        self.texts = [{path: text} for (path, _), text in zip(ids, texts)]
        if any(path.endswith("/" + teamid.FILE)
               for path in gitobjects.changed(clone.top, before, now)):
            self.names = {clone.folder(old): clone.folder(new) for old, new in
                          fetchedlook.moved(fetchedlook.teams(clone, before),
                                            fetchedlook.teams(clone, now)).items() if new}

    def _steps(self, before, now):
        """[(file, the id of its text)] of all commits between the two, the last ones first;
        and the files that a commit of a person's own hand has taken out of git, in `gone`.
        None: git does not have the first commit any more.
        """
        said = gitenv.git(
            self.clone.top, "log", "-z", "--raw", "--no-renames", "--no-abbrev", "--root",
            "--format=%x01%ce%n%(trailers:key=Saved-by,valueonly,separator=%x2C)",
            before + ".." + now, ok=False)
        if said.returncode:
            if gitenv.asked(self.clone.top, "rev-parse", "-q", "--verify",
                            before + "^{commit}") is None:
                return None
            raise gitenv.GitError(gitenv.why(said))
        out, hand, words = [], None, map(os.fsdecode, said.stdout.split(b"\0"))
        for word in words:
            word = word.lstrip("\n")
            if word.startswith("\x01"):
                email, _, saved = word[1:].partition("\n")
                hand = None if "memfor" in saved else email
            elif word.startswith(":"):
                path, (_, _, old, new, kind) = next(words), word[1:].split()
                out += [(path, number) for number in (new, old) if number.strip("0")]
                if kind == "D" and hand:
                    self.gone.append((path, hand))
        return out


# --- the lines that count here ------------------------------------------------
class Rules:
    """What git kept here until now, at this moment. It only looks; note() writes."""

    def __init__(self, clone, head=None):
        self.clone, self.was = clone, _read(clone)
        self.now = {key: {kind: dict(self.was[key][kind]) for kind in _READ}
                    for key in ("kept", "against")}
        self.at = head or clone.head()
        self.released = set(self.was["released"])
        self._look()
        self._learn(_News(clone, self.was["at"], self.at))

    def _look(self):
        """What is in git (`saved`) and what lies here (`here`); of the lines that a person
        has open here `less` and `more`. A file that is missing as a whole is no wish: its
        lines are `lost`.
        """
        top = self.clone.top
        rows = self._lists()
        saved = gitobjects.texts(top, "HEAD", [row[2:] for row in rows]) if self.at else {}
        disk = {}
        for row in rows:
            text = savelist.read(self.clone.on_disk(row[2:]))
            # "S": git itself has left it out of the folder, and counts it all the same.
            disk[row[2:]] = saved.get(row[2:]) if text is None and row[0] == "S" else text
        self.there = {path for path, text in disk.items() if text is not None}
        self.lost = _gather({path: text for path, text in saved.items()
                             if text and disk[path] is None})
        self.saved = _gather(saved)
        self.here = _gather(disk)
        self.less = {kind: {x: "" for x in self.saved[kind] if x not in self.here[kind]
                            and x not in self.lost[kind]} for kind in _READ}
        self.more = {kind: {x: "" for x in self.here[kind] if x not in self.saved[kind]}
                     for kind in _READ}

    def _lists(self):
        """Each file of lines that git reads here, with the letter of its state: also one
        that is not in git, and one that ignores itself, for a pull writes over it without
        a word. Not one in a folder that is ignored as a whole: there git reads none.
        """
        rows = gitenv.names(self.clone.top, "ls-files", "-z", "-t", "-c", "-o", "--", *(
            ":(top,glob)**/" + name for name in _READ))
        folders = {row: _where(row[2:])[1][:-1] for row in rows if row[0] == "?"}
        closed = self._ignored_now(sorted({*folders.values()} - {""}))
        return [row for row in rows if folders.get(row) not in closed]

    def _learn(self, news):
        """The lines that the news have taken away or brought."""
        for kind in _READ:
            kept, against = self.now["kept"][kind], self.now["against"][kind]
            maybe, came = self._gone(kind, news), self._came(kind, news)
            self._other_names(kind, news, maybe, {**against, **came})
            self._weigh(kind, maybe, came)
            for line in [x for x in kept if x in self.here[kind] or x in self.less[kind]]:
                del kept[line]
            for line in [x for x in against if x not in self.here[kind]]:
                del against[line]
        self._taken_out(news)

    def _gone(self, kind, news):
        """{line: why it counts on}, those that no person here has taken out himself. What
        stood there last comes last, for a later line goes before an earlier one.
        """
        out = {line: _GONE % row for line, row in self.lost[kind].items()}
        others = {path for texts in news.texts for path in texts}
        his = {**self.was["less"][kind], **self.less[kind], **{
            line: "" for line, row in self.was["more"][kind].items()
            if line in self.here[kind] or row[1] in self.there and row[1] not in others}}
        for lines in [_gather(texts)[kind] for texts in news.texts] + [
                self.was["here"][kind], self.was["lines"][kind]]:
            out = {**{line: _GONE % tuple(row) for line, row in lines.items()
                      if line not in self.saved[kind] and line not in his
                      and line not in out}, **out}
        return out

    def _came(self, kind, news):
        """{line: why it does not count}, those that no person here has added himself."""
        if not self.was["at"]:
            return {}  # the first look: nobody knows what was there before
        had = self.was["lines"][kind]
        had = {*had, *(gitrules.renamed(line, news.names) for line in had),
               *self.was["more"][kind], *self.more[kind]}
        return {line: _CAME % row for line, row in self.saved[kind].items()
                if _opens(kind, line) and line not in had and line in self.here[kind]}

    def _own(self, kind):
        """The lines of the person's own lists: the one for all clones, then the one of
        this clone, which goes before it.
        """
        setting, usual, here = (
            ("core.excludesFile", "ignore", "exclude") if kind == gitrules.IGNORE
            else ("core.attributesFile", "attributes", "attributes"))
        path = gitenv.asked(self.clone.top, "config", "--type=path", setting)
        texts = [savelist.read(at) for at in (path or os.path.join(
            gitenv.environment().get("HOME") or "", ".config", "git", usual),
            self.clone.common + "/info/" + here)]
        return [line for text in texts for line in _READ[kind](text, "")]

    def _other_names(self, kind, news, maybe, without):
        """The lines that name the old folder of a team count for the new one too: those
        that are gone, those that lie here and those of the person's own lists.
        """
        if not news.names:
            return
        lists = [self._own(kind), self.was["kept"][kind], dict(maybe), self.here[kind]]
        if kind == gitrules.IGNORE:
            lists.append(["/" + gitrules.literal(path) for path in self.was["ignored"]])
        for line in [line for some in lists for line in some if line not in without]:
            new = gitrules.renamed(line, news.names)
            if new:
                maybe.setdefault(new, _RENAMED)

    def _weigh(self, kind, maybe, came):
        """A line counts on only if it covers something here: else nobody could make a
        kind of files common again without a word of each person for each of them.
        """
        kept, against = self.now["kept"][kind], self.now["against"][kind]
        if kind == gitrules.ATTRIBUTES:
            kept.update(maybe)
            against.update(came)
        elif maybe or came:
            here = [x for x in (*self._own(kind), *self.here[kind]) if x not in against]
            shown = self._shown()
            against.update(self._opened_by(came, here, shown))
            kept.update(self._kept_by(maybe, [x for x in here if x not in came], shown))

    def _opened_by(self, came, here, shown):
        """Those of the lines `came` that have ended what another line `here` keeps."""
        def ignored(but=(), only=None):
            return gitrules.ignored(self.clone, [
                x for x in here if x == only or x not in but], shown)

        kept = ignored(but=came) if came else set()
        if not kept:
            return {}
        out = {line: why for line, why in came.items() if kept - ignored(came, line)}
        # Or only several of them together have done it: then none of them counts.
        return out if kept <= ignored(but=out) else came

    def _kept_by(self, maybe, here, shown):
        """Those of the lines `maybe` that cover something, and the exceptions beside them."""
        no = [line for line in maybe if line[0] == "!"]
        base = gitrules.ignored(self.clone, here, shown) if maybe else set()
        if len(maybe) > _MANY:  # one question for each would take too long
            return maybe if gitrules.ignored(self.clone, [*maybe, *here], shown) - base else {}
        out = {line for line in maybe if line not in no and gitrules.ignored(
            self.clone, [x for x in maybe if x == line or x in no] + here, shown) - base}
        return {line: why for line, why in maybe.items()
                if out and (line in out or line in no)}

    def _shown(self):
        """What git would show now of the files that lie here or were ignored here."""
        new = [f for f in gitenv.names(self.clone.top, "ls-files", "-z", "-o",
                                       "--exclude-standard", "--", *self.clone.mem)
               if self._counts(f)]
        old = [f + "x" if f.endswith("/") else f for f in self.was["ignored"]]
        return new + sorted(set(old) - self._ignored_now(old))

    def _ignored_now(self, files):
        done = gitenv.git(self.clone.top, "check-ignore", "--no-index", "-z", "--stdin",
                          inp=gitenv.feed(files), ok=False).stdout if files else b""
        return {os.fsdecode(f) for f in done.split(b"\0") if f}

    def _counts(self, path):
        inner = self.clone.inner(path)
        return bool(inner) and not notenames.local(inner + ("x" if path[-1] == "/" else ""))

    def _taken_out(self, news):
        """`git rm --cached`, and then a commit by hand: the file lies here still. Not one
        like `.team-id`: that is no note, and memfor has made it anew.
        """
        rows = [(path, email) for path, email in news.gone
                if self._counts(path) and self.clone.inner(path)[0] != "."
                and savelist.is_file(self.clone, path)]
        if not rows:
            return
        me = gitenv.asked(self.clone.top, "config", "user.email")
        have = set(gitenv.names(self.clone.top, "ls-files", "-z", "--", *self.clone.mem))
        for path, email in rows:
            if email == me and path not in have:
                self.now["kept"][gitrules.IGNORE]["/" + gitrules.literal(path)] = _OUT

    # --- the files
    def _new_ones(self, files):
        """{file: why} of the new files that the old lines ignore."""
        kind = gitrules.IGNORE
        kept, against = self.now["kept"][kind], self.now["against"][kind]
        if not files or not kept and not against:
            return {}
        rules = [x for x in (*self._own(kind), *kept, *self.here[kind]) if x not in against]
        found = gitrules.deciding(self.clone, rules, files)
        return {path: _IGNORED % (kept.get(line) or next(iter(against.values()), _OLD))
                for path, line in sorted(found.items())}

    def _unfiltered(self, files):
        """{file: why} of those that the old lines give a filter, and today's do not."""
        kind = gitrules.ATTRIBUTES
        kept, against = self.now["kept"][kind], self.now["against"][kind]
        if not files or not kept and not against:
            return {}
        rules = [x for x in (*self._own(kind), *kept, *self.here[kind]) if x not in against]
        old = gitrules.filtered(self.clone, rules, files)
        now = gitrules.named(gitenv.names(
            self.clone.top, "check-attr", "-z", "--stdin", "filter",
            inp=gitenv.feed(sorted(old)))) if old else {}
        out = {path: name for path, name in sorted(old.items()) if now.get(path) != name}
        first = next(iter(out), None)  # only the first one is told with its reason
        why = next((why for line, why in kept.items() if first and gitrules.filtered(
            self.clone, [line], [first])), next(iter(against.values()), _OLD))
        return {path: _FILTER % (name, why) for path, name in out.items()}

    def hold(self, files, known):
        """{file: why}, those among `files` that stay here. `known`: all that git has."""
        files = [f for f in files if f not in self.released
                 and os.path.lexists(self.clone.on_disk(f))]
        out = self._unfiltered(files)
        out.update(self._new_ones([f for f in files if f not in set(known)]))
        return out

    def release(self, added, known=()):
        """A person has added these files with git. It is remembered until they are in it,
        for the save of another team takes back what is staged.
        """
        self.released |= self.hold(added, known).keys()

    def note(self):
        """Write down what counts here now, and what git ignores."""
        known = set(gitenv.names(self.clone.top, "ls-files", "-z", "--",
                                 *self.clone.mem)) if self.released else ()
        if not self.now["kept"][gitrules.ATTRIBUTES] and not self.now["against"][
                gitrules.ATTRIBUTES]:  # else its next text would wait again
            self.released -= set(known)
        old = sorted(self.was["ignored"])
        still = self._ignored_now([f + "x" if f.endswith("/") else f for f in old])
        ignored = {f for f in old if (f + "x" if f.endswith("/") else f) in still}
        ignored |= {f for f in gitenv.names(
            self.clone.top, "ls-files", "-z", "-o", "-i", "--exclude-standard",
            "--directory", "--", *self.clone.mem) if self._counts(f)}
        new = dict(self.now, at=self.at, lines=self.saved, here=self.here, less=self.less,
                   ignored=sorted(ignored), released=sorted(self.released))
        text = json.dumps(new).encode()
        if text != savelist.read(self.clone.own + _NOTE):
            wholefile.write_whole(self.clone.own + _NOTE, text)


_EXPORTS = [
    "taken_out",
    "leaving",
    "Rules",
]

__all__ = list(_EXPORTS)
