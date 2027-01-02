"""agentware_lib.features.setupcopy — the second copy of a memory begins (layer: features).

Owns: fill(), which brings the memory to the address that a person has typed, only if
nothing else lies there, and notes that it is kept there from now on; the question to a
server whether it answers without a login; a folder on another drive that is made ready
for it.
Does NOT own: every later sending (agentware_lib.ops.savesend); the push itself
(agentware_lib.ops.saveserver) and what a key looks like (agentware_lib.ops.savekeys); the
note of the branch and its place (agentware_lib.ops.savebranch); why a login fails
(agentware_lib.ops.gitlogin); the sentences (agentware_lib.core.saysetup).
Layer deps: features -> core, ops.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

What was sent cannot be taken back. So the server is looked at first, every commit is
looked through for a key, and the server gets exactly one branch, the noted one, whichever
is open here.
"""

import collections
import os
import re
import shutil
import tempfile

import agentware_lib.core.say as say
import agentware_lib.core.saysetup as saysetup
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlogin as gitlogin
import agentware_lib.ops.saveagain as saveagain
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savekeys as savekeys
import agentware_lib.ops.saveserver as saveserver
import agentware_lib.ops.teamsave as teamsave
from agentware_lib.core.saysetup import Stop

#: What a person has typed. public: although everybody can read there. as_one: the notes as
#: they are now, without the commits before.
Wish = collections.namedtuple("Wish", "address public as_one", defaults=(False, False))

_WAIT = 30
#: The first copy of a large memory takes its time, but not for ever.
_FILL_SECONDS = 1800
#: What git says of a server that shuts the door without asking who is there.
_CLOSED = re.compile(r"\b(401|403)\b")
#: git asks this helper for a login only if the server wants one. It has none, and leaves a
#: sign. git's own words for the same thing change from version to version.
_HELPER = "!f() { : > \"$MEMFOR_WAS_ASKED\"; }; f"
#: What `git init --bare` puts into a folder: only that, and it was cut before its end.
_BARE = frozenset(("HEAD", "config", "description", "hooks", "info", "objects", "refs",
                   "branches", "config.lock", "HEAD.lock"))


# --- the address ----------------------------------------------------------------------
def _is_folder(address):
    """`/Volumes/stick/notes`, `~/copy`, `D:\\copy`; not `git@host:a/b` nor `https://…`."""
    if "://" in address:
        return False
    if os.name == "nt" and re.match(r"[A-Za-z]:([/\\]|$)", address):
        return True
    return re.match(r"[^/\\]*:", address) is None


def place(clone, address):
    """The address as git takes it, and as it is noted: a folder with its full path."""
    if not _is_folder(address):
        return address
    folder = os.path.expanduser(address)
    if not os.path.isdir(folder):
        raise Stop("no such folder", path=folder)
    folder = os.path.realpath(folder)
    top = os.path.realpath(clone.top)
    if (folder + os.sep).startswith(top + os.sep) or (top + os.sep).startswith(
            folder + os.sep):
        raise Stop("copy inside", path=folder)
    return folder.replace(os.sep, "/")


def _made_ready(folder, goal):
    """An empty folder becomes a git repository without files of its own."""
    names = set(os.listdir(folder))
    bare = gitenv.git(folder, "rev-parse", "--is-bare-repository", ok=False)
    if bare.returncode == 0 and bare.stdout.strip() == b"true" and "HEAD" in names:
        return
    written = [f for part in ("objects", "refs") for _h, _d, files in os.walk(
        os.path.join(folder, part)) for f in files]
    if names - _BARE or written:
        raise Stop("copy not empty", address=folder)
    gitenv.git(folder, "init", "-q", "--bare", "--template=")
    gitenv.git(folder, "symbolic-ref", "HEAD", goal)


# --- the server -----------------------------------------------------------------------
def _refs(clone, address):
    """{name of a branch or tag there: its commit}."""
    done = gitenv.git(clone.top, "ls-remote", "--", address, ok=False, limit=_WAIT)
    if done.returncode:
        reach = gitlogin.can_reach(address, _WAIT)
        if reach.works_in_terminal and not reach.ok:
            raise Stop("copy needs a login", needs=say.login_needs(
                address, reach.names).partition(": ")[2])
        raise Stop("copy unreadable", address=address,
                   reason=gitenv.why(done).rstrip("."))
    rows = [row.split("\t", 1) for row in os.fsdecode(done.stdout).split("\n") if row]
    return {name: commit for commit, name in rows if name != "HEAD"}


def _without_login(address, limit=_WAIT):
    """Ask once as somebody whom the server does not know -> (does it want a login, git's
    reason); (False, None): it answers. The person's proxies and ways to it stay."""
    empty = tempfile.mkdtemp()
    home, asked = os.path.expanduser("~"), os.path.join(empty, "asked")
    env = dict(gitenv.environment(), HOME=empty, GIT_ASKPASS="", SSH_ASKPASS="",
               MEMFOR_WAS_ASKED=asked.replace(os.sep, "/"))
    for path in (os.path.join(home, ".gitconfig"),
                 os.path.join(home, ".config", "git", "config")):
        if os.path.isfile(path):
            env["GIT_CONFIG_GLOBAL"] = path
            break
    bare = re.sub(r"^(\w+://)[^/@]*@", r"\1", address)
    try:
        done = gitenv.git(
            empty, "-c", "credential.helper=", "-c", "credential.helper=" + _HELPER,
            "-c", "core.askPass=",
            "-c", "http.extraHeader=", "-c", "http.%s.extraHeader=" % bare,
            "ls-remote", "--", bare, ok=False, limit=limit, env=env)
        wants = os.path.exists(asked)
    finally:
        shutil.rmtree(empty, ignore_errors=True)
    if done.returncode == 0:
        return False, None
    return wants or bool(_CLOSED.search(gitenv.why(done))), gitenv.why(done)


def _web_twin(address):
    """The page address of a place that is reached with ssh: a server that shows it to
    everybody shows it there."""
    found = (re.match(r"ssh://(?:[^/@]*@)?([^/:]+)(?::\d+)?/(.+)", address)
             or re.match(r"(?:[^/@:]*@)?([^/:]+):(?!//)/?(.+)", address))
    return "https://%s/%s" % found.groups() if found else None


def _nobody_else_reads(clone, name, wish, address):
    """Stop if the server answers without a login, or if that cannot be seen."""
    real = gitenv.line(clone.top, "ls-remote", "--get-url", address)
    also = "--as-one" if wish.as_one else ""
    if _is_folder(real) or real.startswith("file://"):
        return
    if re.match(r"(https?|ftps?|git)://", real):
        wants, reason = _without_login(real)
        if reason and not wants:
            raise Stop("copy maybe public", address=address, repository=name, also=also,
                       reason=reason.rstrip("."))
    else:
        twin = _web_twin(real)
        reason = _without_login(twin, 10)[1] if twin else "no page"
    if reason is None:
        raise Stop("copy is public", address=address, repository=name, also=also)


# --- the filling ----------------------------------------------------------------------
def fill(entry, wish):
    """Bring the noted branch of this memory to an empty place, and note that it is kept
    there -> the address. Whoever calls again goes on where a kill has cut."""
    clone, address = entry.clone, wish.address
    if not clone.known:
        raise Stop("copy needs git", path=entry.folder)
    if entry.larger:
        raise Stop("copy of other work", path=entry.folder, more=entry.larger)
    address = place(clone, address)
    if _has_news(clone, address):
        entry.said += teamsave.news(entry.folder)  # else it looks like a stranger's memory
    try:
        with gitenv.Lock(clone.send_lock, _WAIT):
            with gitenv.Lock(clone.save_lock, _WAIT):
                kept = savebranch.noted(clone)
            commit = savebranch.known(clone, kept["branch"])
            if not commit:
                raise Stop("copy needs a note", address=address)
            goal = kept["goal"] or kept["branch"]
            there = _looked_at(clone, entry.name, wish, address, commit, goal)
            if there != commit:
                commit = _without_a_key(clone, entry.name, wish, address, kept, commit, there)
            other = _checked_too(clone, entry.name, wish, address, there, goal)
            remote = _remote(clone, address)
            if there != commit:
                _push(clone, address, dict(remote=remote, goal=goal), commit, there)
                if other and _refs(clone, address).get(goal) != commit:
                    raise Stop("copy elsewhere", address=address, other=other, path=clone.top)
            try:
                with gitenv.Lock(clone.save_lock, _WAIT):
                    return _noted(clone, kept["branch"], remote, goal)
            except (gitenv.GitError, gitenv.NotYet, gitenv.Busy, OSError) as exc:
                raise Stop("copy not noted", address=address,
                           reason=str(exc).strip().rstrip(".")) from exc
    except gitenv.Busy as exc:
        raise Stop("copy, save at work", holder=str(exc).strip()) from exc
    except gitenv.NotYet as exc:
        raise Stop("copy needs a branch", address=address) from exc


def _has_news(clone, address):
    """Is it the place where this memory is kept already, and has a colleague sent there
    since? A place that does not answer has none: whoever asks it next says why."""
    at = savebranch.home(clone)
    if not at.get("remote") or savebranch.spot(at["place"]) != savebranch.spot(address):
        return False
    done = gitenv.git(clone.top, "ls-remote", "--", address, at["goal"], ok=False,
                      limit=_WAIT)
    there = os.fsdecode(done.stdout).split() if done.returncode == 0 else ()
    return bool(there) and not _holds(clone, at["branch"], there[0])


def _looked_at(clone, name, wish, address, commit, goal):
    """The place may have this memory -> the state of it that is there already, or None."""
    if _is_folder(address):
        _made_ready(address, goal)
    there = _refs(clone, address)
    mine = there.get(goal)
    if set(there) - {goal} or mine and not _holds(clone, commit, mine):
        raise Stop("copy not empty", address=address)
    if not wish.public:
        _nobody_else_reads(clone, name, wish, address)
    return mine


def _pushed_to(clone, address):
    """Where git sends what goes to this address, if a `url.….pushInsteadOf` says another
    one: that of the longest beginning, as git takes it. None without one."""
    front, instead = "", None
    for row in (gitenv.asked(clone.top, "config", "-z", "--get-regexp",
                             r"^url\..*\.pushinsteadof$") or "").split("\0"):
        key, _, begins = row.partition("\n")
        if len(begins) > len(front) and address.startswith(begins):
            front, instead = begins, key[len("url."):-len(".pushinsteadof")]
    return None if instead is None else instead + address[len(front):]


def _checked_too(clone, name, wish, address, there, goal):
    """The other address to which git would push, or None. It has to hold the same as the
    one that the person has named, and nobody else may read it either."""
    other = _pushed_to(clone, address)
    if other is None:
        return None
    if set(_refs(clone, other).items()) != ({(goal, there)} if there else set()):
        raise Stop("copy elsewhere", address=address, other=other, path=clone.top)
    if not wish.public:
        _nobody_else_reads(clone, name, wish, other)
    return other


def _without_a_key(clone, name, wish, address, kept, commit, there):
    """No commit that goes out holds a key, also none that a later one took out again
    -> the commit that goes. `wish.as_one`: the notes as they are now become one commit."""
    found = (savekeys.in_change(clone, there, commit) if wish.as_one else
             savekeys.in_commits(clone, commit, there))
    if wish.as_one and not found:
        if saveagain.without(clone, kept, there, commit, (), _WAIT):
            return savebranch.known(clone, kept["branch"])
        raise gitenv.Busy("somebody has saved at this moment")
    if found:
        where, parts = found
        raise Stop("copy holds a key", address=address, repository=name, what=parts["what"],
                   place=saysetup.KEY_PLACES[where].format(**parts),
                   also="--public" if wish.public else "")
    return commit


def _push(clone, address, goes, commit, there):
    how, reason = saveserver.push(clone, goes, commit, there, _FILL_SECONDS)
    if how != saveserver.SENT:
        raise Stop("copy refused", address=address,
                   reason=saveserver.shown(reason).rstrip("."))


def _noted(clone, branch, remote, goal):
    for key, value in (("remote", remote), ("merge", goal)):
        gitenv.git(clone.top, "config",
                   "branch.%s.%s" % (savebranch.short(branch), key), value)
    now = savebranch.now(clone, branch, [remote, goal])
    if any(savebranch.written(clone).get(k) != v for k, v in now.items()):
        savebranch.begin(clone, now)
    return now["place"]


def _holds(clone, commit, older):
    """Is `older` a state of my own branch? One that this clone does not know is not."""
    return gitenv.git(clone.top, "merge-base", "--is-ancestor", older, commit,
                      ok=False).returncode == 0


def _remote(clone, address):
    """git's name for that place. No address of the person's is given up for it."""
    have = [r for r in gitenv.line(clone.top, "remote").split("\n") if r]
    spot = savebranch.spot
    for remote in have:
        if spot(savebranch.lead(clone, remote)) == spot(gitenv.line(
                clone.top, "ls-remote", "--get-url", address)):
            return remote
    name = next(n for n in ["origin", "memory"] + [
        "memory%d" % i for i in range(2, len(have) + 3)] if n not in have)
    try:
        gitenv.git(clone.top, "remote", "add", name, address)
    except gitenv.GitError as exc:  # an empty folder has been made ready by now
        raise Stop("copy has no name", address=address,
                   reason=str(exc).strip().rstrip(".")) from exc
    return name


_EXPORTS = [
    "Wish",
    "place",
    "fill",
]

__all__ = list(_EXPORTS)
