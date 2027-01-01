"""agentware_lib.ops.savelist — which files a save takes along (layer: ops).

Owns: listed(), the files of one team that may go into git and those that are left
out, each with its reason; which deletions wait: only_renamed(), carried_away(),
named_badly(), emptied(), lost_id(); old_name(), the folder that a renamed team has left; hidden(), what git ignores and holds the text of a missing note;
may_stay(), which of the files that a hook has added may stay in the commit; and
filters(), the filters of this clone, which have to work for each file, and
filters_now(), which one each file has.
Does NOT own: types, sizes and sinks (agentware_lib.ops.kbstage, asked here); names
(agentware_lib.core.notenames); the commit (agentware_lib.ops.saver). It only looks,
and writes nothing but the list of the deletions that wait.
Layer deps: ops -> core (kblayout, linkedpath, notenames, teamid, wholefile) and ops
(fetchedlook, gitenv, gitobjects, kbstage).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

One file never stops the others: what cannot go is left out and named. And a note
never vanishes for the others because its new name or its new place stays out: as
long as the text has no other place in git, the deletion of the old name waits.
"""

import collections
import json
import os

import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.notenames as notenames
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.kbstage as kbstage

LITERAL = "--literal-pathspecs"  # a name with a star is a name, no pattern
IGNORED = "git ignores it"
HALF_OUT = ("it is half out of git, by  git rm --cached . If it is to stay on this computer "
            "only, name it in .gitignore too. If not, type  git add  and its name")
OUTSIDE = ("memfor sends by itself what lies in its own folders. This file lies beside "
           "them, so you decide. If it is for everybody, type  git add  and its name, then "
           "the next save takes it along")
#: Above this a left-out file is read only if its size is that of a missing note.
_READ_AT_MOST = 1 << 22


# --- one file ----------------------------------------------------------------
def read(path):
    """The bytes of a file, where a link leads, None if nothing is there."""
    if os.path.islink(path):
        return os.fsencode(os.readlink(path))
    try:
        with open(path, "rb") as f:
            return f.read()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return None


def _link(clone, path):
    """("a link" or "behind a link", the link itself) inside the memory, or (None, None)."""
    here, end = clone.on_disk(path), len(clone.top) + len(clone.pre)
    up = here
    found = None
    while len(up) > end:
        if linkedpath.is_link(up):
            found = up
        up = os.path.dirname(up)
    if not found:
        return None, None
    return ("a link" if found == here else "behind a link",
            path[:len(path) - len(here) + len(found)])


def _size(path):
    """(its size or None if it is gone, why it cannot be read or None)."""
    try:
        with open(path, "rb"):
            return os.path.getsize(path), None
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, "it cannot be read: %s" % (exc.strerror or exc)


def left_out(clone, path):
    """Why this file cannot go into git, or None. A deletion always can."""
    if path.endswith("/"):
        return "a git folder of its own"
    link, here = _link(clone, path)[0], clone.on_disk(path)
    if link or not os.path.lexists(here):
        return link
    if os.path.isdir(here):
        return "a folder has taken its name"
    inner = clone.inner(path)
    if inner is None:
        return None
    base = inner.rsplit("/", 1)[-1]
    sink = kbstage._is_committed_sink(inner, base)
    ending = os.path.splitext(base)[1].lower()
    if ending in kbstage._KB_STAGE_REJECT_EXTS and not sink:
        return "type %s" % ending
    size, unreadable = _size(here)
    if size is not None and size > kbstage.KB_BLOB_MAX_BYTES and not sink:
        return "larger than %d KiB" % (kbstage.KB_BLOB_MAX_BYTES >> 10)
    return unreadable


def twins(clone, known):
    """{name: the other one}: two names in git that are one file on this system.

    Either would be saved with the text of the other.
    """
    first, out = {}, {}
    for path in known:
        other = first.setdefault(notenames.same_name(path), path)
        a, b = clone.on_disk(path), clone.on_disk(other)
        if (other != path and os.path.exists(a) and os.path.exists(b)
                and os.path.samefile(a, b)):
            out[path], out[other] = other, path
    return out


# --- the filters -------------------------------------------------------------
def filters(clone):
    """The names of the filters that are set up in this clone, for instance `lfs`."""
    said = gitenv.asked(clone.top, "config", "-z", "--get-regexp",
                        r"^filter\..*\.(clean|process)$") or ""
    rows = [row.split("\n", 1) for row in said.split("\0") if "\n" in row]
    return sorted({key.split(".", 1)[1].rsplit(".", 1)[0] for key, value in rows if value})


def must_work(names):
    """In front of an `add` and a `commit`: a filter that fails stops its file.

    By default git then takes the text as it lies there and only warns, and what a
    filter encrypts would go out in plain text.
    """
    return tuple(word for name in names
                 for word in ("-c", "filter.%s.required=true" % name))


def own(clone, path):
    """Does this file lie where memfor itself writes (notenames.own_place)? On a Mac or on
    Windows `Learnings` can be the folder into which `learn` writes, and git spells it so.
    """
    inner = clone.inner(path)
    if notenames.own_place(inner):
        return True
    first, below, _ = inner.partition("/")
    above, lower = path[:len(path) - len(inner)], first.lower()
    if not below or lower == first or not notenames.own_place(lower + "/x"):
        return False
    try:
        return os.path.samefile(clone.on_disk(above + first), clone.on_disk(above + lower))
    except OSError:
        return False


def filters_now(clone, files, gone=False):
    """{file: the name of its filter}, as .gitattributes says it here now. `gone`: such a
    list is deleted here, and that goes along. git would ask the one in its index still.
    """
    said = gitenv.in_groups(gitenv.git(
        clone.top, "check-attr", "-z", "--stdin", "filter", inp=gitenv.feed(files),
        index=clone.own + "/memfor/no-index" if gone else None).stdout) if files else []
    return {path: name for path, name in zip(said[0::3], said[2::3])
            if name not in ("unspecified", "unset", "set", "")}


def _unfiltered(clone, files, names):
    """{file: why}, those that .gitattributes gives a filter that is not set up here."""
    return {path: "its filter `%s` is not set up on this computer" % name
            for path, name in filters_now(clone, files).items()
            if name not in names}


# --- all of them -------------------------------------------------------------
def is_file(clone, path):
    """Does a file lie here, or a link? A folder that has taken its name is none."""
    here = clone.on_disk(path)
    return os.path.islink(here) or os.path.isfile(here)


def against_a_list(clone, added):
    """Those among these new and staged files that an ignore list names: a person has typed
    `git add -f`. No save takes them along; see savehidden.against_a_list. What lies here no
    more is none of them: it would look like a file that he has deleted, once the same one
    comes from the server.
    """
    added = [f for f in added if not notenames.local(clone.inner(f))
             and os.path.lexists(clone.on_disk(f))]
    said = gitenv.git(clone.top, "check-ignore", "--no-index", "-z", "--stdin", ok=False,
                      inp=gitenv.feed(added)) if added else None
    if said and said.returncode not in (0, 1):  # no answer is no "no"
        raise gitenv.GitError(gitenv.why(said))
    return sorted(gitenv.in_groups(said.stdout)) if said else []


def _pending(clone, area, beside=()):
    """What git status names below `area` and of `beside` -> (files, those that are half
    out of git: staged as deleted, and they still lie there).
    """
    rows = gitenv.names(clone.top, LITERAL, "status", "--porcelain", "-z",
                        "--no-renames", "--untracked-files=all", "--", area or ".",
                        *beside)
    half = {row[3:] for row in rows if row[:2] == "D " and is_file(clone, row[3:])}
    stay = half.union(against_a_list(clone, [r[3:] for r in rows if r[0] == "A"]))
    return [row[3:] for row in rows if row[3:] not in stay], half


def _may_go(clone, path):
    """Neither a local file nor half of a write, and it belongs to the memory."""
    inner = clone.inner(path)
    return (bool(inner) and not notenames.local(inner) and not wholefile.is_side_file(path)
            and (clone.mem == ["."] or any((path + "/").startswith(part.rstrip("/") + "/")
                                           for part in clone.mem)))


def _as_a_link(clone, path):
    """A new file and why it cannot go into git. git goes into a junction of Windows and
    names what lies in the other place: then it is the junction that is named.
    """
    why = left_out(clone, path)
    if why == "behind a link":
        return _link(clone, path)[1], "a link"
    return path, why


def listed(clone, area, known, beside=(), names=None):
    """(files for the commit, [(file that is left out, why)]).

    `area`: the folder that is saved, that of a team or a part of it. `known`: all
    that git has of the memory. `beside`: files that belong to no team and go along,
    because the command that saves has written them: the member list. `names`: those of
    filters(), if they are known.
    """
    found, half = _pending(clone, area, beside)
    files = [f for f in _as_git_spells(clone, found, known)
             if f in beside or _may_go(clone, f)]
    double = twins(clone, known) if files else {}
    have, go, no = set(known), [], [
        (f, HALF_OUT) for f in _as_git_spells(clone, sorted(half), known)
        if _may_go(clone, f)]
    for path in files:
        path, why = _judged(clone, path, have, double)
        if why:
            no.append((path, why))
        else:
            go.append(path)
    plain = _unfiltered(clone, [f for f in go if os.path.lexists(clone.on_disk(f))],
                        filters(clone) if names is None else names)
    no += plain.items()
    return [f for f in go if f not in plain], list(dict.fromkeys(no))


def texts_as_git(clone, texts, have):
    """{git's name: text}. A command that renames only the case hands over both
    names: the text counts, not the deletion of the other one.
    """
    out = {}
    for path, spelled in zip(texts, clone.spelled(texts, have)):
        out[spelled] = out.get(spelled) if texts[path] is None else texts[path]
    return out


def _as_git_spells(clone, files, known):
    """Without those that git knows under another spelling: they are listed there."""
    return [f for f, spelled in zip(files, clone.spelled(files, known)) if f == spelled]


def _judged(clone, path, have, double):
    """-> (the file that is named, why it is left out or None)."""
    if path in double:
        return path, ("git has a second name for it, %s, that differs only in upper and "
                      "lower case" % double[path])
    if path in have:
        return path, left_out(clone, path)
    path, why = _as_a_link(clone, path)
    if not why and os.path.lexists(clone.on_disk(path)):
        why = notenames.bad_name(clone.inner(path) or path)
    return path, why


def not_taken(clone, path, text):
    """Why a text that was written has not gone into git, though nothing has refused it."""
    link = _link(clone, path)[0]  # behind one git gives no answer at all
    if link or gitenv.asked(clone.top, "check-ignore", "--no-index", "--", path):
        return link or IGNORED
    here = read(clone.on_disk(path))
    if gitobjects.same(here) != gitobjects.same(text):
        return "somebody has written another text there since"
    return flagged(clone, path) or "git has not taken it along"


def flagged(clone, path):
    """Is git told not to look at this file? Then no save ever takes it along."""
    flag = "".join(gitenv.names(clone.top, LITERAL, "ls-files", "-v", "-z", "--", path))[:1]
    return ("git is told not to look at this file, see  git update-index"
            if flag == "S" or flag.islower() else None)


def missing(clone, files):
    """Those of them that are deleted here."""
    return [f for f in files if not os.path.lexists(clone.on_disk(f))]


# --- deletions that wait -----------------------------------------------------
def _candidates(clone, path, names):
    """The files that `path` stands for: itself, or those in a left-out folder that
    are called like a missing note. A git folder of its own can be large.
    """
    here = clone.on_disk(path).rstrip("/")
    if not os.path.isdir(here):
        return [here]
    out = []
    for folder, folders, files in os.walk(here):
        folders[:] = [d for d in folders if d != ".git"]
        out += [os.path.join(folder, f) for f in files if f in names]
    return out


def _holds(path, notes, sizes):
    """The names of the notes whose text lies in this file."""
    try:
        size = os.path.getsize(path)
        text = b""
        if size in sizes or size < _READ_AT_MOST:
            with open(path, "rb") as f:
                text = f.read()
    except OSError:  # it cannot be read: then its size decides
        size = os.path.getsize(path) if os.path.exists(path) else None
        return [f for f, note in notes.items() if len(note) == size]
    return [f for f, note in notes.items() if gitobjects.carries(text, note)]


def only_renamed(clone, gone, no):
    """{note that is missing here: the left-out file that holds its text}.

    It has only got another name or another place. If its deletion went out, the
    note would vanish for the others.
    """
    if not gone or not no:
        return {}
    notes = {f: t for f, t in gitobjects.texts(clone.top, "HEAD", gone).items()
             if t and t.strip()}
    sizes = {len(t) for t in notes.values()}
    names = {f.rsplit("/", 1)[-1] for f in notes}
    out = {}
    for path, _why in no if notes else ():
        for candidate in _candidates(clone, path, names):
            for note in _holds(candidate, notes, sizes):
                out.setdefault(note, path)
    return {**_carried_off(clone, notes, [f for f, why in no if why == OUTSIDE]), **out}


def _says_something(line):
    """More than a heading, a mark or a `key: value` that many notes have."""
    return not line.startswith((b"#", b"-" * 3, b"`" * 3)) and len(line.split()) > 2


def _carried_off(clone, notes, files):
    """{note: the file outside of memfor's folders that is probably the same}: it has most
    of its lines, or its name and one line that says something. Whoever moves a note can
    also write in it, and nothing but a word of that person brings the file to the others
    again. A name alone says nothing: each skill has a SKILL.md.
    """
    names, lines, out = {}, {}, {}
    for note, text in notes.items():
        names.setdefault(notenames.same_name(note.rsplit("/", 1)[-1]), []).append(note)
        for line in {*gitobjects.lines(text)} - {b""}:
            lines.setdefault(line, []).append(note)
    size = collections.Counter(note for some in lines.values() for note in some)
    for path in files:
        same = names.get(notenames.same_name(path.rsplit("/", 1)[-1]), [])
        if (_size(clone.on_disk(path))[0] or 0) < _READ_AT_MOST:
            texts = {*gitobjects.lines(read(clone.on_disk(path)))}
            found = collections.Counter(note for line in texts for note in lines.get(line, ()))
            says = {note for line in texts if _says_something(line)
                    for note in lines.get(line, ())}
            same = [note for note in same if note in says] + [
                note for note, n in found.items() if 2 * n > size[note]]
        else:  # too large to be read here
            same = [note for note in same if clone.team_of(note) == clone.team_of(path)]
        for note in same:
            out.setdefault(note, path)
    return out


def carried_away(clone, area, gone):
    """[(file, OUTSIDE)], those of the other teams that hold the text of a missing note of
    `area`. Their own save names them, but it does not know this note.
    """
    files = [f for f in gitenv.names(
        clone.top, LITERAL, "ls-files", "-z", "-o", "--exclude-standard", "--", *clone.mem)
        if not f.startswith(area) and _may_go(clone, f)
        and not own(clone, f)] if gone else []
    held = only_renamed(clone, gone, [(f, OUTSIDE) for f in files])
    return [(f, OUTSIDE) for f in sorted(set(held.values()))]


def named_badly(clone, gone, no, known):
    """{note that is missing here: a new file left out because of its name}.

    It may be the same note under a corrected name and with other lines, and
    nobody can tell. So no deletion of this team goes out before that is put right.
    """
    have, first = set(known), {}
    for path, _why in no:
        if path not in have and notenames.bad_name(clone.inner(path) or ""):
            first.setdefault(clone.team_of(path), path)
    return {f: first[clone.team_of(f)] for f in gone if clone.team_of(f) in first}


def hidden(clone, area, gone, forced=()):
    """The files that hold the text of a missing note under a name git ignores.

    They are named, no more: whoever gives a note such a name may mean it. `forced`: those
    that are staged against the ignore list; git does not count them as ignored.
    """
    if not gone:
        return []
    ignored = [f for f in gitenv.names(
        clone.top, LITERAL, "ls-files", "-z", "-o", "-i", "--exclude-standard", "--",
        area or ".") if _may_go(clone, f)] + [f for f in forced if f.startswith(area)]
    found = only_renamed(clone, gone, [(f, IGNORED) for f in ignored])
    return sorted(set(found.values()))


def ignored(folder, paths):
    """Those of these paths in `folder` that git ignores there; none if git says nothing. A
    plan or a proposal goes to everybody, so it must not name them.
    """
    clone = gitenv.Clone(folder)
    if not clone.known or not paths:
        return set()
    # Not one that git has all the same: that counts as shared, so no --no-index.
    said = gitenv.git(clone.top, "check-ignore", "-z", "--stdin", ok=False,
                      inp=gitenv.feed(sorted({clone.pre + path for path in paths})))
    return {path[len(clone.pre):] for path in gitenv.in_groups(said.stdout)}


def without_ignored(folder, data):
    """The data of an index without the notes that git ignores in `folder`."""
    left_out = ignored(folder, {e["path"] for e in data["entries"] if e.get("path")})
    return dict(data, entries=[e for e in data["entries"] if e.get("path") not in left_out])


# --- what a hook has added ---------------------------------------------------
def may_stay(clone, area, rows):
    """Which of the files that a hook has put into memfor's commit may stay there: those
    that a save of `area` could take along itself, for instance a list of the notes that
    the hook keeps. Not an open text of another team, nor what is left out.

    `rows`: {file: (its entry before, its entry now)}.
    """
    out = [path for path, (_, now) in rows.items()
           if now and path.startswith(area) and _may_go(clone, path)
           and not left_out(clone, path)
           and (rows[path][0] or own(clone, path)
                and not notenames.bad_name(clone.inner(path) or path))]
    new = [path for path in out if not rows[path][0]]
    ignored = gitenv.git(clone.top, "check-ignore", "--no-index", "-z", "--stdin",
                         inp=gitenv.feed(new), ok=False).stdout if new else b""
    out = set(out) - {os.fsdecode(f) for f in ignored.split(b"\0")}
    return out - set(_unfiltered(clone, sorted(out), filters(clone)))


# --- a folder that was emptied, or has a new name ------------------------------
def old_name(clone, team, known):
    """The files of the folder that this team had before a person has renamed it, with
    `git mv` or in another way, and has not committed that yet: they go with the same save,
    or the others have the team twice. `known`: see listed().
    """
    path = clone.folder(team) + teamid.FILE if team and not clone.flat else None
    if not path or path in known or not is_file(clone, path):
        return []
    number = teamid.first_line(read(clone.on_disk(path)) or b"")
    old = [clone.folder(t.name) for t in fetchedlook.teams(clone, clone.head())
           if t.id == number and t.name != team]
    if len(old) != 1 or os.path.lexists(clone.on_disk(old[0] + teamid.FILE)):
        return []
    return missing(clone, [f for f in known if f.startswith(old[0])])


def lost_id(clone, team):
    """git has the id of this team, and its folder has not: it was emptied, and
    nobody can say which deletion is meant.
    """
    if not team or clone.flat:
        return False
    path = clone.folder(team) + teamid.FILE
    if (os.path.lexists(clone.on_disk(path)) or clone.head() is None
            or gitobjects.texts(clone.top, "HEAD", [path])[path] is None):
        return False
    # "S": git itself has left it out of the folder, by `git sparse-checkout`.
    return gitenv.names(clone.top, LITERAL, "ls-files", "-t", "-z", "--",
                        path) != ["S " + path]


def _waiting_list(clone):
    """The notes whose deletion waits. If the list cannot be read it is empty."""
    try:
        files = json.loads(read(clone.missing) or b"[]")
    except ValueError:
        return []
    return [f for f in files if isinstance(f, str)] if isinstance(files, list) else []


def _put_in_order(clone, go, old):
    """Those of the missing notes `old` whose text lies here under another name."""
    new = [set(gitobjects.lines(read(clone.on_disk(f)))) | {b""}
           for f in go if os.path.lexists(clone.on_disk(f))]
    return {f for f, text in gitobjects.texts(clone.top, "HEAD", old).items()
            if any(have.issuperset(gitobjects.lines(text)) for have in new)}


def _all_gone(clone, area, known, wrote, gone):
    """All notes of the team, or of a memory without teams, if they are all among the
    missing ones, else None. Each new team has templates. They are no notes, so that they
    still lie there says nothing; gone with one single note, that is the whole team too.
    """
    old = [f for f in known if f not in wrote and f.startswith(area)
           and not clone.inner(f).startswith((".", "fleet/"))
           and clone.inner(f) not in kblayout.OWN_FILES]  # memfor makes that one itself
    notes = [f for f in old if not clone.inner(f).startswith("templates/")]
    return next((files for files in (old, notes)
                 if len(files) > 1 and gone.issuperset(files)), None)


def emptied(clone, team, area, go, known, wrote, whole):
    """The deletions that wait because all known notes of the team are gone at once.

    More than one, and beside what this command has written itself (`wrote`). They
    stay for the others until they are back or somebody has deleted them in git.
    `whole` False: only a part of the team is saved, then nothing new waits.
    """
    gone = {f for f in missing(clone, go) if f not in wrote}
    before = _waiting_list(clone)
    hold = set(before) & gone
    if not whole:
        return hold
    team_gone = _all_gone(clone, area, known, wrote, gone)
    if team_gone and set(team_gone) - _put_in_order(clone, go, team_gone):
        hold = gone
    now = [f for f in before if clone.team_of(f) != team] + sorted(hold)
    if now != before:
        wholefile.write_whole(clone.missing, json.dumps(now))
    return hold


_EXPORTS = [
    "LITERAL",
    "IGNORED",
    "HALF_OUT",
    "OUTSIDE",
    "read",
    "left_out",
    "twins",
    "filters",
    "must_work",
    "own",
    "filters_now",
    "listed",
    "is_file",
    "not_taken",
    "flagged",
    "missing",
    "only_renamed",
    "carried_away",
    "named_badly",
    "hidden",
    "against_a_list",
    "ignored",
    "without_ignored",
    "may_stay",
    "old_name",
    "lost_id",
    "emptied",
]

__all__ = list(_EXPORTS)
