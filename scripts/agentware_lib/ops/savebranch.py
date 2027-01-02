"""agentware_lib.ops.savebranch — the one branch on which a memory is kept (layer: ops).

Owns: memfor's note of that branch (written, note, begin, keep), what is obvious
without a note (obvious, home, noted), the question if nothing is (unknown), the
refusal on another branch (elsewhere), the place of a memory (lead, spot), another
one that git pushes to (pushes), and whether the memory lies in a larger repository
(beside, larger, not_sent, narrow).
Does NOT own: the word `kb-git branch` (agentware_lib.ops.branchword); commits
(agentware_lib.ops.saver); any question to a server, for none is asked here.
Layer deps: ops -> core (kblayout, say, wholefile) and ops.gitenv.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The branch is never guessed. It is noted, or it is obvious, or a person says it
once. The note holds the address of the server and not only the name of the
remote, because a name can lead to another server tomorrow.

The note is a line of JSON: branch, remote, goal (the branch on the server), place
(the address), and what this clone has seen there: state, had, look, empty.
"""

import json
import os
import re

import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.say as say
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv

HEADS = "refs/heads/"
REMOTES = "refs/remotes/"
#: What memfor has fetched last; no name of git's own, so no typed git moves it.
SERVER = "refs/memfor/server"
#: Beside a memory these are no other work: `logs` and `index.json` of an old one.
_NO_WORK = ("LICENSE", "logs", "index.json")
#: Every memory has some of these and hardly anything else has: with the first of them the
#: memory of one person has begun.
_BEGINS = (kblayout.MAIN_REL, kblayout.SENTINEL_REL, kblayout.SCHEMA_REL, "learnings",
           "decisions")
_OWN = kblayout.OWN_DIRS + kblayout.OWN_FILES
_KEYS = ("branch", "remote", "goal", "place")


def short(ref):
    """`main` for refs/heads/main."""
    return ref[len(HEADS):] if ref.startswith(HEADS) else ref


def known(clone, name):
    """The id of a commit, a branch or `commit:path`, None if there is none."""
    return gitenv.asked(clone.top, "rev-parse", "-q", "--verify", name)


# --- what a branch holds -----------------------------------------------------
def holds(clone, rev):
    """Does this commit hold a memory of this kind?"""
    return known(clone, "%s:%s" % (rev, "" if clone.flat else clone.mem[0])) is not None


def _at_the_top(clone, tree):
    """The names in this tree that can be other work."""
    return [name for name in gitenv.names(
        clone.top, "ls-tree", "-z", "--full-tree", "--name-only", tree)
        if not (name[0] == "." or name.endswith(".md") or name in _NO_WORK)]


def _before(clone, rev):
    """The state in which the memory of one person was made, at the top of a repository that
    had other work: a commit; "" if it began with the repository; None if a shallow clone
    does not show it.
    """
    first = gitenv.line(clone.top, "log", "--format=%H", rev, "--", *_BEGINS).split("\n")[-1]
    if not first:
        return rev  # not in git yet
    return known(clone, first + "^") or (None if gitenv.asked(
        clone.top, "rev-parse", "--is-shallow-repository") == "true" else "")


def _older_work(clone, rev):
    """What was at the top of the repository before somebody made his memory there, a code
    project for instance -> a name, or None. After it he can keep there what he wants.
    """
    names = [name for name in _at_the_top(clone, rev) if name not in _OWN]
    was = _before(clone, rev) if names else ""
    if was:
        have = _at_the_top(clone, was)
        names = [name for name in names if name in have]
    return names[0] if names and was != "" else None


def narrow(clone):
    """At the top of a repository with older work, only memfor's own folders and files are
    the memory, and of these none that was there before. Else the save of a note would
    commit what the person has open in his code.
    """
    if not clone.known or not clone.flat or clone.pre or not beside(clone, "HEAD"):
        return
    was = _before(clone, "HEAD")
    have = gitenv.names(clone.top, "ls-tree", "-z", "--full-tree", "--name-only",
                        was) if was else ()
    clone.mem = [name for name in _OWN if name not in have]


def beside(clone, rev, word=False):
    """A path in `rev` that is no memory, or None if the repository is its own.

    Looked for at the top and in each folder on the way to the memory. The memory of one
    person at the top of a repository that had other work is such a case until a person has
    said on which branch it is kept. `word`: he says it now.
    """
    if clone.flat and not clone.pre:
        return (None if word or not known(clone, rev) or written(clone)
                else _older_work(clone, rev))
    at = ""
    for part in clone.pre.split("/")[:-1] + [None]:
        tree = "%s:%s" % (rev, at)
        if known(clone, tree):
            for name in _at_the_top(clone, tree):
                if not _is_memory(clone, name, part):
                    return at + name
        at += (part or "") + "/"
    return None


def _is_memory(clone, name, part):
    """`part` is the next folder on the way, None in the memory's own folder."""
    if part:
        return name == part
    return clone.flat or name in ("teams", "shared")


def alone(clone, more):
    """The branches, and the server's main one, that hold the memory and no other
    work. `more`: what the open branch holds beside it.
    """
    refs = gitenv.line(clone.top, "for-each-ref", "--format=%(refname)", "refs/heads",
                       "refs/remotes/*/HEAD").split("\n")
    opened = clone.branch()
    refs = [r for r in refs if r and r != opened]
    if refs and "\n" not in more:  # most of them hold it too, and one git says which
        said = gitenv.git(clone.top, "cat-file", "--batch-check", inp=b"".join(
            os.fsencode("%s:%s\n" % (r, more)) for r in refs)).stdout.splitlines()
        refs = [r for r, row in zip(refs, said) if row.endswith(b" missing")]
    return [r for r in refs if holds(clone, r) and not beside(clone, r)]


def larger(clone):
    """What this repository holds beside the memory, or None.

    The open branch may be a side branch of a memory's own repository: then the
    memory is noted, obvious or alone on another one, and this is None.
    """
    more = beside(clone, "HEAD")  # None too before the first commit
    if not more or not clone.branch():
        return more
    kept = home(clone).get("branch")
    if kept:
        return None if kept != clone.branch() and not beside(clone, kept) else more
    if clone.flat and not clone.pre:
        return more
    return None if written(clone) or alone(clone, more) else more


def not_sent(clone, more):
    """Why nothing goes out of a repository that holds `more` beside the memory: a NotYet."""
    return gitenv.NotYet(
        "larger repository, one person" if clone.flat and not clone.pre else
        "larger repository", path=more, open=short(clone.branch() or "(none)"),
        folder=where(clone))


# --- where git sends a branch ------------------------------------------------
def follows(clone):
    """{branch: [remote, branch there], or [] if it follows no server}, all here.

    From the settings themselves: git's own list says nothing about a branch that
    a narrow clone does not fetch. The remote "." is a branch here, no server.
    """
    rows = gitenv.asked(clone.top, "config", "-z", "--get-regexp",
                        r"^(branch\..*\.(remote|merge)|remote\..*\.url)$") or ""
    said = dict(row.split("\n", 1) for row in rows.split("\0") if "\n" in row)
    here = gitenv.line(clone.top, "for-each-ref", "--format=%(refname)",
                       "refs/heads").split("\n") + [clone.branch()]
    out = {}
    for branch in filter(None, here):
        remote, goal = (said.get("branch.%s.%s" % (short(branch), key))
                        for key in ("remote", "merge"))
        server = remote and goal and "remote.%s.url" % remote in said
        out[branch] = [remote, goal] if server else []
    return out


def lead(clone, remote):
    """The address that git takes for this remote now, without a password.

    A person can type it again. Before an https address no user either, for that
    can be a token. A name that git does not know comes back as it is.
    """
    return say.without_login(gitenv.line(clone.top, "ls-remote", "--get-url", remote))


def pushes(clone, remote):
    """"" if git pushes to the address that it fetches from, else both addresses.

    A `pushurl` leads to another one, and so does a `url.….pushInsteadOf`, which mostly
    stands in the settings of the person. Only git itself knows which one counts. For
    what a push says beside that, see astray().
    """
    if not gitenv.asked(clone.top, "config", "--get-regexp",
                        r"^(remote\.%s\.pushurl|url\..*\.pushinsteadof)$"
                        % re.escape(remote)):
        return ""
    from_, to = (say.without_login(gitenv.line(
        clone.top, "remote", "get-url", *way, "--all", remote)) for way in ((), ("--push",)))
    return "" if from_ == to else "%s -> %s" % (from_, to)


def astray(clone, noted_):
    """Is git told to push the noted branch to several places, or under another name or
    by another remote than memfor has noted? Then a typed `git push` would not do what a
    save does, and a person says which one is meant.
    """
    branch, remote = short(noted_["branch"]), noted_["remote"]
    said = gitenv.asked(
        clone.top, "config", "-z", "--get-regexp",
        r"^(branch\.%s\.pushremote|remote\.pushdefault|remote\.%s\.(push|url|pushurl))$"
        % (re.escape(branch), re.escape(remote))) or ""
    rows = {}
    for row in said.split("\0"):
        key, _, value = row.partition("\n")
        rows.setdefault(key, []).append(value)
    way = "remote.%s." % remote
    if any(len(set(map(spot, rows.get(way + key, ())))) > 1 for key in ("url", "pushurl")):
        return True
    usual = rows.get("remote.pushdefault", [remote])[-1]
    if usual != remote and gitenv.asked(
            clone.top, "config", "remote.%s.url" % usual) is None:
        usual = remote  # a setting for all clones, and this one has no such remote
    to = rows.get("branch.%s.pushremote" % branch, [usual])[-1]
    if to != remote and spot(lead(clone, to)) != spot(noted_["place"]):
        return True
    specs = rows.get(way + "push")
    return bool(specs) and noted_["goal"] not in filter(None, (
        _pushed_as(spec, noted_["branch"]) for spec in specs))


def _pushed_as(spec, branch):
    """The name that this branch gets on the server by a `remote.….push`, or None."""
    from_, _, to = spec.lstrip("+").partition(":")
    if from_ in ("HEAD", "@", "", short(branch)):  # ":" alone is every branch as it is called
        from_ = branch
    to = to or from_
    if "*" in from_:
        front, back = from_.split("*", 1)
        if not (branch.startswith(front) and branch.endswith(back)):
            return None
        to = to.replace("*", branch[len(front):len(branch) - len(back)], 1)
    elif from_ != branch:
        return None
    return to if to.startswith("refs/") else HEADS + to


def spot(address):
    """What the ways of writing one place have in common.

    git@host:a/b.git, ssh://git@host/a/b and https://host/a/b/ are one place, and on
    Windows D:\\a\\b and D:/a/b. Any other difference is another place, and a person is
    asked.
    """
    address = address.replace(os.sep, "/")
    text = re.sub(r"^\w[\w+.-]*://", "", address)
    if text == address:
        text = re.sub(r"^([^/:]+):(?!//)", r"\1/", text)
    return re.sub(r"/*(\.git)?/*$", "", re.sub(r"^git@", "", text))


def leads_on(clone, noted_, goes):
    """Does git send to the noted place, whatever the remote is called now?"""
    return bool(goes) and _one_place(noted_, now(clone, "", goes))


def _one_place(noted_, fresh):
    return (fresh["goal"], spot(fresh["place"])) == (
        noted_["goal"], spot(noted_["place"]))


def now(clone, branch, goes):
    """What would be noted for this branch now. `goes`: its row of follows()."""
    if not goes:
        return dict(branch=branch, remote="", goal="", place="")
    return dict(branch=branch, remote=goes[0], goal=goes[1], place=lead(clone, goes[0]))


def tracking(noted_):
    """git's own name here for the noted branch of the server."""
    return "%s%s/%s" % (REMOTES, noted_["remote"], short(noted_["goal"]))


def mains(clone):
    """The main branch of each server, as git here knows it."""
    rows = gitenv.line(clone.top, "for-each-ref", "--format=%(refname) %(symref)",
                       "refs/remotes").split("\n")
    pairs = [row.split(" ") for row in rows if row.count(" ") == 1]
    return [main for name, main in pairs if name.endswith("/HEAD") and main]


# --- memfor's note -----------------------------------------------------------
def _on_disk(clone):
    """The note as it stands there; {} if there is none or it cannot be read."""
    try:
        with open(clone.branch_note, "rb") as f:
            data = json.loads(f.read() or b"{}")
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def written(clone):
    """The note, or {}: a power cut can leave one that is half."""
    data = _on_disk(clone)
    whole = data.get("branch") and all(isinstance(data.get(k), str) for k in _KEYS)
    return data if whole else {}


def note(clone):
    """The note, or {} also if its branch does not exist here any more."""
    data = written(clone)
    branch = data.get("branch")
    return data if branch and (known(clone, branch)
                               or branch == clone.branch()) else {}


def _candidate(clone, every):
    """The branch that would be the obvious one, before anyone looks into it."""
    up = {b: goes for b, goes in every.items() if goes}
    if len(up or every) == 1:
        return next(iter(up or every))
    if len({goes[0] for goes in up.values()}) != 1:
        return None
    # Several follow one server: the one that git here knows as its main branch.
    remote = next(iter(up.values()))[0]
    prefix = "%s%s/" % (REMOTES, remote)
    main = gitenv.asked(clone.top, "symbolic-ref", "-q", prefix + "HEAD") or ""
    main = main.replace(prefix, HEADS, 1)
    fit = [b for b in up if up[b][1] == main]
    if len(fit) == 1:
        return fit[0]
    return main if main in fit else None  # its name decides between two


def obvious(clone, every):
    """What nobody has to be asked about, else {}. `every`: see follows().

    The only branch that follows a server, or without a server the only branch. It
    holds the memory and no other work, or it is open and holds nothing yet. If
    the main branch of its server is another one that holds the memory alone, a
    person says which one is meant.
    """
    branch = _candidate(clone, every)
    if not branch:
        return {}
    remote, goal = every[branch] or (None, branch)
    for main in mains(clone):
        server, name = main[len(REMOTES):].split("/", 1)
        if (remote in (server, None) and name != short(goal)
                and holds(clone, main) and not beside(clone, main)):
            return {}
    if beside(clone, branch) or not (branch == clone.branch() or holds(clone, branch)):
        return {}
    return now(clone, branch, every[branch])


def home(clone):
    """The noted branch, else the obvious one, else {}. It writes nothing."""
    data, every = written(clone), follows(clone)
    branch = data.get("branch")
    if not branch:
        return obvious(clone, every)
    if branch not in every:
        return _moved_here(clone, data, every)
    goes = every[branch]
    if not goes:
        return data
    fresh = now(clone, branch, goes)
    # Not data["remote"]: a server has come since. A remote with a new name and
    # the old address is the old one.
    if data["remote"] and not _one_place(data, fresh):
        return data
    return dict(data, **fresh)


def _moved_here(clone, data, every):
    """The noted branch is gone here: only one that goes to the same place is it."""
    fit = [b for b, goes in every.items()
           if not data["remote"] or leads_on(clone, data, goes)]
    if len(fit) != 1 or not holds(clone, fit[0]) or beside(clone, fit[0]):
        return {}
    goes = every[fit[0]]
    return dict(data, branch=fit[0], remote=goes[0] if goes else "")


def noted(clone):
    """The note of this memory's branch, written down now if it is only obvious.

    NotYet with the question if it is neither noted nor obvious.
    """
    data = home(clone)
    if not data:
        raise unknown(clone)
    return data if data == _on_disk(clone) else begin(clone, data)


def begin(clone, new):
    """Write down that the memory is kept there from now on -> the note.

    `state`, the last state of the server that is part of this branch, stays if
    the same branch goes to another place: git's logs can be cleaned, this cannot.
    What was seen under another branch goes into `had`. `look` says that the memory
    goes on in another place than before, and is asked about before the next merge.
    """
    was = written(clone)
    same_place = bool(was) and was["goal"] == new["goal"] and (
        not was["remote"] or spot(was["place"]) == spot(new["place"]))
    data = _what_stays(was, new, same_place)
    data.update((key, new[key]) for key in _KEYS)
    had = _had(was, new)
    if had:
        data["had"] = had
    if not was and not known(clone, new["branch"]):
        data["empty"] = True
    if was.get("goal") and not same_place:
        data["look"] = was.get("look") or tracking(_as_it_is_called(clone, was))
    if new["remote"] and not data.get("state"):
        data["state"] = gitenv.asked(clone.top, "merge-base", new["branch"],
                                     tracking(new))
    return keep(clone, data)


def _had(was, new):
    """The last states of the server under the branches that were noted before."""
    had = dict(was.get("had") or {})
    if was.get("state") and was["branch"] != new["branch"]:
        had[was["branch"]] = was["state"]
    return had


def _what_stays(was, new, same_place):
    if same_place:
        return dict(was)
    if was.get("branch") == new["branch"]:
        return {k: was[k] for k in ("state", "empty") if was.get(k)}
    return {}


def _as_it_is_called(clone, was):
    """The old note with the name that a remote to its place has now."""
    for remote in gitenv.line(clone.top, "remote").split("\n"):
        if remote and spot(lead(clone, remote)) == spot(was["place"]):
            return dict(was, remote=remote)
    return was


def keep(clone, data, **new):
    """Write the note, with these changes. Whoever has seen a state of a server did
    not begin empty.
    """
    if new.get("state") or data.get("state"):
        data.pop("empty", None)
    if not new or any(data.get(k) != v for k, v in new.items()):
        data.update(new)
        wholefile.write_whole(clone.branch_note, json.dumps(data))
    return data


# --- what a person is told ---------------------------------------------------
def where(clone):
    """The folder in which a line is typed."""
    return (clone.top + "/" + clone.pre).rstrip("/")


def unknown(clone):
    """The question on which branch the memory is kept: a NotYet."""
    every, data = follows(clone), written(clone)
    names = sorted(short(b) for b in every)
    missing = []  # (branch, git's name for it): only here it is not
    if data and data["remote"]:
        missing = [(short(data["branch"]), tracking(data))]
    elif not data:
        missing = [(m[len(REMOTES):].split("/", 1)[1], m) for m in mains(clone)]
    for branch, there in missing:
        if HEADS + branch not in every and known(clone, there) and holds(clone, there):
            return gitenv.NotYet(
                "which branch, bring the noted one" if data else
                "which branch, bring it", branch=branch, folder=where(clone),
                upstream=there[len(REMOTES):], branches=names)
    if data and data["branch"] not in every:
        return gitenv.NotYet("which branch, noted one gone", folder=where(clone),
                             branch=short(data["branch"]), branches=names)
    return gitenv.NotYet("which branch", folder=where(clone), branches=names)


def folder_of(clone, branch):
    """The other folder of this clone in which `branch` is open (`git worktree`)."""
    said = gitenv.line(clone.top, "worktree", "list", "--porcelain")
    for block in said.split("\n\n"):
        rows = block.split("\n")
        folder = rows[0][len("worktree "):]
        if ("branch " + branch in rows and os.path.isdir(folder)
                and not os.path.samefile(folder, clone.top)):
            return (folder + "/" + clone.pre).rstrip("/")
    return None


def elsewhere(clone, opened, kept):
    """The refusal while another branch is open than the memory's own: a NotYet."""
    if not opened:
        return gitenv.NotYet("not in git", reason="no branch is open in this folder")
    there = folder_of(clone, kept)
    parts = dict(open=short(opened), branch=short(kept))
    if there:
        return gitenv.NotYet("other branch, other folder", there=there, **parts)
    return gitenv.NotYet("other branch", **parts)


_EXPORTS = [
    "HEADS",
    "REMOTES",
    "SERVER",
    "short",
    "known",
    "holds",
    "beside",
    "narrow",
    "alone",
    "larger",
    "not_sent",
    "follows",
    "lead",
    "pushes",
    "astray",
    "spot",
    "leads_on",
    "now",
    "tracking",
    "mains",
    "written",
    "note",
    "obvious",
    "home",
    "noted",
    "begin",
    "keep",
    "where",
    "unknown",
    "folder_of",
    "elsewhere",
]

__all__ = list(_EXPORTS)
