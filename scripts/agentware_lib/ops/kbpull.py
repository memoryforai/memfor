"""agentware_lib.ops.kbpull -- the KB git PULL path and its post-pull reconciliations (layer: ops).

Owns: `kb-git pull`: its guards, the handler `cmd_kb_git_pull`, the read-only
`git_fetch` of `update --check`, and the two RECONCILIATIONS a pull must trigger (`_rebuild_kb_after_pull`,
`_skill_reconcile_after_pull`, plus the `_kb_entry_files_changed` predicate that
decides whether the first is needed).
Does NOT own: how the news come into the folder (`ops.typedword`, `ops.savesend`), nor
the rebuild of each folder they touch (`ops.savelists`); the commit/push/merge paths or the scoped stage allowlist (those
stay in `ops.staging`); the rebuild itself (`knowledge.index.indexrebuild`); the
skills reconcile (`features.skillsync`).

WHY A SEPARATE MODULE
---------------------
Task 54 restored the two post-pull reconciliations, which this tree's modular
copy had never had, and that pushed `ops.staging` past the HARD 600-line file cap
(no debt is available for a file). The pull path is the natural seam: it is the
only half of kb-git that MUTATES the knowledge base as a side effect of a git
operation, and the reconciliations are why.

WHAT THE RECONCILIATIONS PROTECT
--------------------------------
A pull brings in a teammate's entry FILES; the index that makes them
recallable is DERIVED and is not in the pull. Without `_rebuild_kb_after_pull`
those entries exist on disk and are invisible to `recall` until someone happens
to rebuild — a silent, unbounded window in which the KB under-reports itself, and
the failure looks like "my teammate's note never synced". `_skill_reconcile_after_pull`
is the same story for skills: a pulled skill that never reaches the
pending-approval roster is simply not there. Both are best-effort by design and
NEITHER may ever raise or block the pull: a reconciliation that breaks the sync it
follows is worse than the staleness it fixes.

Layer deps: DOWNWARD only -- core.config/gitio/kblayout/placecheck/sayteam, knowledge.index,
ops.kbgit, and inside the handler ops.typedword; `features.skillsync` is reached
FUNCTION-LOCALLY inside the skills reconcile because that module reaches back into
this surface and a module-scope edge would close the cycle.
"""

import contextlib
import os
import subprocess  # noqa: F401 — resolves the by-name-imported gitio._git's LOAD_GLOBAL 'subprocess' (global-resolve gate)
import sys

import agentware_lib.core.config as config
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.sayteam as sayteam
from agentware_lib.core.config import require_knowledge_dir
from agentware_lib.core.gitio import (
    _git, git_is_work_tree)
from agentware_lib.knowledge.index import (
    KNOWLEDGE_SUBDIRS, build_index_from_frontmatter, rebuild_kb,
    _is_sync_candidate)
from agentware_lib.features.skilllock import (
    _skill_cache_dir, load_skill_lock, save_skill_lock)
from agentware_lib.ops.kbgit import git_has_server


def git_fetch(target):
    """Read-only `git fetch` of the configured upstream; non-interactive.

    Returns the CompletedProcess. `GIT_TERMINAL_PROMPT=0` makes an offline /
    auth-required fetch fail fast instead of hanging for credentials
    (R-SHELL-01). A fetch updates only the remote-tracking refs — it NEVER
    touches the work tree, so it is safe to run for a read-only `update --check`
    (and as a SessionStart updates-available nudge).
    """
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return _git(target, "fetch", "--quiet", env=env)


def _kb_entry_files_changed(target, old_ref, new_ref):
    """True iff any INDEXABLE entry `.md` file changed between two refs.

    Rosters (`<sub>/index.md`) and non-knowledge files are ignored — only real
    entry files (`<KNOWLEDGE_SUBDIRS>/…md`, minus the roster) drive an index
    rebuild. On any git error the diff is UNKNOWN, so we conservatively return
    True (rebuild rather than risk a stale index). Pure git; no new dependency.
    """
    cp = _git(target, "diff", "--name-only", "%s..%s" % (old_ref, new_ref))
    if cp.returncode != 0:
        return True
    for rel in cp.stdout.splitlines():
        rel = rel.strip().strip('"')
        if not rel.endswith(".md"):
            continue
        parts = rel.split("/")
        if parts and parts[0] in KNOWLEDGE_SUBDIRS and _is_sync_candidate(rel):
            return True
    return False


def _rebuild_kb_after_pull(target, before, after):
    """After a HEAD-advancing pull, rebuild the DERIVED index iff tracked entry
    files changed. Best-effort; NEVER raises. Returns True iff it rebuilt.

    The rebuilt files (index.json / rosters / FEATURES.md) are gitignored, so this
    reconciliation never dirties the git tree or blocks the next pull/commit.

    NOTHING-LOST at the SYNC boundary: unlike the push paths (guarded by
    kb_nothing_lost_gate), this pull reconcile has no gate, and rebuild_kb
    quarantines a malformed / duplicate-id (same-id-different-file) entry the pull
    introduced instead of failing. Such an entry stays on disk but is dropped from
    the index (unrecallable until resolved), so we surface it LOUDLY here rather
    than report a clean success — the drop is REPORTED, never silent.
    """
    if not (before and after and before != after):
        return False
    if not _kb_entry_files_changed(target, before, after):
        return False
    try:
        data, _rosters, errors = rebuild_kb(target)
    except Exception:  # noqa: BLE001 — reconciliation must never break a pull
        return False
    if errors or data is None:
        return False
    # Re-derive the quarantine list (deterministic; rebuild_kb already logged it to
    # stderr, but the pull-level summary must reflect a lossy sync, not silent OK).
    try:
        quarantined = build_index_from_frontmatter(target)[1]
    except Exception:  # noqa: BLE001
        quarantined = []
    if quarantined:
        sys.stderr.write(
            "agentware: kb-git pull: WARNING — %d pulled entr%s QUARANTINED from "
            "the index (on disk but UNRECALLABLE until the id collision/malformed "
            "frontmatter is resolved): %s\n"
            % (len(quarantined), "y" if len(quarantined) == 1 else "ies",
               "; ".join(quarantined)))
    return True


def _skill_reconcile_after_pull(kdir):
    """Quarantine-only reconcile invoked at the tail of a kb-git pull so a freshly
    pulled skill reaches the pending-approval roster. NEVER installs, NEVER
    raises, NEVER blocks the pull (best-effort, mirrors _rebuild_kb_after_pull)."""
    # Function-local: `features.skillsync` reaches back into the staging/kb-git
    # surface, so a module-scope edge from here would close the cycle. Deferring
    # it also keeps the skills machinery entirely off the import path of a pull
    # that never needs it.
    import agentware_lib.features.skillowner as skillowner
    from agentware_lib.features.skillsync import _skill_reconcile, _skill_sync_lock
    try:
        with _skill_sync_lock():
            lock = skillowner.load(kdir)
            _skill_reconcile(kdir, lock, _skill_cache_dir(None, lock))
            skillowner.save(lock)
    except Exception:  # noqa: BLE001 - reconciliation must never break a pull
        return False
    return True


def _pull_preconditions(target):
    """What a pull requires, IN ORDER: a git repository, then a server.

    Returns True when the pull may proceed. Each unmet precondition PRINTS its own
    notice and returns False, which the caller turns into a graceful rc-0 skip — an
    unmet precondition never blocks work (C-4). Open files are none: the news come
    around them, or the sentence names the file that they wait for.
    """
    if not git_is_work_tree(target):
        print("kb-git pull: %s is not a git work tree — skipping pull "
              "(local-only)." % target)
        return False

    if not git_has_server(target):
        print("kb-git pull: no upstream tracking branch — skipping pull "
              "(local-only).")
        return False
    return True


def cmd_kb_git_pull(args):
    """Bring the news of the others into this folder. Nothing is sent.

    What it does is `typedword.receive`: a loop, the start of a chat and a person call
    it at any time, also beside unsaved text, which nothing here writes over. Offline
    and news that have to wait are no error (rc 0 and the reason): a pull NEVER blocks
    work. The index of each folder that has changed is rebuilt, and a skill that came
    along reaches the pending-approval roster.
    """
    # In here, for the sender behind it calls the lists, and they this module.
    import agentware_lib.ops.typedword as typedword
    override = getattr(args, "path", None)
    if override:
        target = os.path.abspath(os.path.expanduser(override))
    else:
        typedword.folder_again(config.resolve_knowledge_dir())
        above = _team_to_come()
        target = above or require_knowledge_dir()
        if not target:
            return 1
    if not _pull_preconditions(target):
        return 0
    with (contextlib.nullcontext() if override or not above
          else typedword.teams_to_come(target)):
        summary, went = typedword.receive(target)
    if not override:  # the folder of the team may have come only now
        wrong = placecheck.look()
        target = target if wrong else config.resolve_knowledge_dir()
        if wrong:
            sys.stderr.write(sayteam.wrong_place(wrong, None) + "\n")
    if went:  # whether or not an entry came: a skill of an earlier day may still wait
        _skill_reconcile_after_pull(target)
    print("kb-git pull: %s" % summary)
    return 0


def _team_to_come():
    """The folder of the whole memory, if the settings name a team that is not in it:
    this clone may be older than the team. No folder is made for it here.
    """
    wrong = placecheck.look()
    return wrong.root if wrong and wrong.team is not None else None


_EXPORTS = ["git_fetch", "_pull_preconditions",
             "cmd_kb_git_pull", "_kb_entry_files_changed",
             "_rebuild_kb_after_pull", "_skill_reconcile_after_pull"]

__all__ = list(_EXPORTS)
