"""agentware_lib.ops.kbgit -- pure-git KB work-tree STATE helpers (layer: ops).

Owns: the read-only git work-tree STATE queries the conflict-safe KB sync is built on
(feature 260625-kb-git-sync) -- the three state booleans (git_is_work_tree /
git_has_upstream / git_is_clean), their combined dict shape (git_status) + its CLI
(cmd_kb_git_status), the toplevel / changed-path introspectors (git_toplevel /
git_changed_paths) and the conventional-commit scope-tag sanitizer (_sanitize_commit_tag).
Every helper takes an explicit target dir, shells the operator's `git` via
core.gitio._git, and NEVER raises on a non-repo dir (degrades to a safe default) so
tests drive throwaway temp repos and the loop never blocks.

Does NOT own: the scoped-staging engine + commit/pull workflow (agentware_lib.ops.staging,
which imports THESE helpers downward as a same-layer ops->ops edge); the low-level git
runners (core.gitio -- _git/_git_capture/_git_noninteractive_env/_git_upstream_name); and
the push/merge-continue handlers that rebuild the index (kb_nothing_lost_gate /
kb_git_push_once / kb_git_push_synced / kb_git_merge_continue + cmd_kb_git_push /
cmd_kb_git_merge_continue) -- those stay RESIDENT in scripts/agentware until
rebuild_kb / build_index_from_frontmatter leave the monolith (they forward-reference
those resident index functions; NO-FORWARD-REFERENCE).

Layer deps: ops.kbgit -> core (core.config for the knowledge-dir resolver;
core.gitio._git; core.say) and, function-local, ops.saver + ops.staging for the line of
`kb-git status` about what waits. ops.staging imports it (same-layer ops).

Determinism: read-only git introspection (INV-2). No new dependency (shells `git` only);
never raises on a non-repo target.

_EXPORTS is imported BY NAME onto the scripts/agentware facade so the resident deferred
push/merge handlers + the many resident git callers (loop-sync / dream / fanout) + the
kb-git registrar resolve these as bare names, and load_cli tests reach them as CLI.<name>.
Fan-in: 10 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
"""

import json
import os
import re
import subprocess  # noqa: F401 — resolves the by-name-imported gitio._git's LOAD_GLOBAL 'subprocess' (global-resolve gate)
import sys

import agentware_lib.core.config as config
import agentware_lib.core.say as say
import agentware_lib.ops.gitenv as gitenv
from agentware_lib.core.gitio import _git, git_status_lines
from agentware_lib.core.kblayout import KB_INDEX_LOCK_REL


def git_is_work_tree(target):
    """True iff `target` is inside a git work tree."""
    cp = _git(target, "rev-parse", "--is-inside-work-tree")
    return cp.returncode == 0 and cp.stdout.strip() == "true"


def git_has_upstream(target):
    """True iff the current branch has a configured upstream tracking branch.

    This is the precise precondition for a fast-forward pull / push: a bare
    remote alone is not enough — the branch must track an upstream (`@{u}`).
    """
    if not git_is_work_tree(target):
        return False
    cp = _git(target, "rev-parse", "--abbrev-ref",
              "--symbolic-full-name", "@{upstream}")
    return cp.returncode == 0 and bool(cp.stdout.strip())


def git_has_server(target):
    """True iff this clone names a server at all, whichever branch follows it."""
    cp = _git(target, "remote")
    return cp.returncode == 0 and bool(cp.stdout.strip())


def git_is_clean(target):
    """True iff the work tree has no staged/unstaged/untracked changes."""
    if not git_is_work_tree(target):
        return False
    return git_status_lines(target) == []


def git_status(target):
    """Report the three KB git-state booleans as a dict.

    has_upstream / is_clean are forced False on a non-work-tree so the shape is
    always the same regardless of the target.
    """
    iwt = git_is_work_tree(target)
    return {
        "is_work_tree": iwt,
        "has_upstream": git_has_upstream(target) if iwt else False,
        "is_clean": git_is_clean(target) if iwt else False,
    }


def cmd_kb_git_status(args):
    """Print the KB git-state booleans (is_work_tree / has_upstream / is_clean).

    Targets the resolved knowledge dir by default; `--path` overrides it so the
    loop (and tests) can point at a throwaway repo. NEVER mutates anything.
    """
    override = getattr(args, "path", None)
    if override:
        target = os.path.abspath(os.path.expanduser(override))
    else:
        target = config.require_knowledge_dir()
        if not target:
            return 1
    st = git_status(target)
    if getattr(args, "format", "text") == "json":
        json.dump(st, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        print("is_work_tree: %s" % ("yes" if st["is_work_tree"] else "no"))
        print("has_upstream: %s" % ("yes" if st["has_upstream"] else "no"))
        print("is_clean:     %s" % ("yes" if st["is_clean"] else "no"))
        _say_what_waits(target)
    return 0


def _say_what_waits(target):
    """To the error output: on which branch the memory is kept, what is written and
    cannot go into git now, and what holds up the news of the others, each with why.
    """
    # Function-local: the saver stands on kbstage, and that on this module.
    import agentware_lib.ops.branchword as branchword
    import agentware_lib.ops.saver as saver
    import agentware_lib.ops.staging as staging
    import agentware_lib.ops.typedword as typedword
    folder, team, area = staging._memory_of(target)
    if not git_is_work_tree(target) or saver.is_engine(gitenv.Clone(folder)):
        return
    waits = _refusal(saver.waiting(folder, team, area))
    # If it is not known on which branch the memory is, both have the same answer.
    said = [line for line in (say.saved(s, **parts) for s, parts in
                              branchword.branch(folder)[1]) if line not in waits]
    said += waits + [say.saved(s, **parts) for s, parts in
                     saver.keys_waiting(folder, team, area)
                     + typedword.what_waits(target)]
    aside = saver.lies(folder, team)
    if aside:
        said.append(say.saved(aside[0], **aside[1]))
    if said:
        sys.stderr.write("\n".join(said) + "\n")


def _refusal(waits):
    """The lines for the answer of saver.waiting()."""
    if waits is None:
        return []
    refusal, files = waits
    situation, parts = refusal.situation, dict(refusal.parts)
    if files and situation == "not in git":
        situation, parts["n"] = "files not in git", len(files)
    elif files:
        parts["file"] = files
    said = [say.saved(situation, **parts)]
    if situation.startswith("other branch"):
        said.append(say.saved("other branch, wrong one", **parts))
    return said


def git_toplevel(target):
    """Absolute path of `target`'s git work-tree root, or None if not a repo."""
    cp = _git(target, "rev-parse", "--show-toplevel")
    if cp.returncode != 0:
        return None
    top = cp.stdout.strip()
    return os.path.realpath(top) if top else None


def git_changed_paths(target):
    """Repo-relative paths with pending changes (staged, unstaged, untracked).

    Reads `git status -z`, where every name stands as it is on the disk: a space, a
    quote or an accent changes nothing. Files in a new folder are named one by one.
    A rename contributes the NEW path. Returns a de-duplicated, sorted list.
    """
    cp = _git(target, "status", "--porcelain", "-z", "--untracked-files=all")
    if cp.returncode != 0:
        return []
    paths, rows = set(), iter(cp.stdout.split("\0"))
    for row in rows:
        if len(row) < 4:
            continue
        # The lock file of a memory is no change, see gitio.git_status_lines.
        if row[:2] != "??" or os.path.basename(row[3:]) != KB_INDEX_LOCK_REL:
            paths.add(row[3:])
        if "R" in row[:2] or "C" in row[:2]:
            next(rows, None)  # the old name stands behind the new one
    return sorted(paths)


def _sanitize_commit_tag(tag):
    """Lowercase + restrict a commit scope tag to [a-z0-9._-] (collapsed `-`)."""
    tag = (tag or "kb").strip().lower()
    tag = re.sub(r"[^a-z0-9._-]+", "-", tag).strip("-._")
    return tag or "kb"


def _first_line(text, fallback):
    """First NON-BLANK line of `text`, or `fallback` when there is none.

    The ONE definition of an idiom the KB-git sync path writes at six sites —
    four in `ops.kbsync` and two in `ops.kbpull` — where a git CompletedProcess's
    stderr (or stdout) must be reduced to one line for a human note.

    TWO-STAGE by design, and the two stages are NOT interchangeable. Callers
    pass `cp.stderr or OUTER` as `text` and a possibly-DIFFERENT INNER as
    `fallback`, because the sites distinguish an ABSENT stderr from a BLANK one:
    an empty stderr means git said nothing and the caller supplies its own
    description of what failed ("rebase failed"), while a stderr that is truthy
    but whitespace-only means git DID write something that carried no
    information, which the callers report differently again ("unknown", or the
    empty string). Collapsing the two into one fallback silently rewrites those
    notes, so the parameterization is the contract rather than an artifact of
    the extraction — `tests/unit/ops/test_kbgit.py` pins both directions.

    Blank interior lines are dropped rather than merely stripped, which matches
    the `[l for l in … if l.strip()]` spelling two of the six sites used; the
    other four spelled it without the filter, and the two agree on every input
    because `.strip()` already removes every leading line boundary.
    """
    lines = [l for l in (text or "").strip().splitlines() if l.strip()]
    return lines[0] if lines else fallback


_EXPORTS = [
    "git_is_work_tree",
    "git_has_server",
    "git_has_upstream",
    "git_is_clean",
    "git_status",
    "cmd_kb_git_status",
    "git_toplevel",
    "git_changed_paths",
    "_sanitize_commit_tag",
    "_first_line",
]

__all__ = list(_EXPORTS)


def git_tracked_paths(target, rels):
    """Subset of `rels` (repo-relative) that git currently TRACKS in `target`.

    Used by the commit path to detect DERIVED artifacts a pre-de-commit history
    still tracks, so they can be untracked (`git rm --cached`) exactly once.
    Empty on any git error. NUL-delimited so unusual paths are safe.
    """
    if not rels:
        return []
    cp = _git(target, "ls-files", "-z", "--", *rels)
    if cp.returncode != 0:
        return []
    return [p for p in cp.stdout.split("\0") if p]
