"""agentware_lib.ops.staging — the words around a commit and a pull of the KB repo (layer: ops).

Owns: `kb-git commit` (cmd_kb_git_commit): which memory is meant (_memory_of), the
subject and its rules (COMMIT_MSG_RE / COMMIT_SUBJECT_MAX / COMMIT_TOPICS_LIMIT /
kb_changed_knowledge_topics / _format_topics_label / _truncate_subject), what is
printed; the pull of `kb-git` by name (git_fetch / cmd_kb_git_pull, from ops.kbpull);
what an open merge or rebase of a person has left (git_unmerged_paths /
git_rebase_in_progress); and the entry ids that the nothing-lost gate compares
(git_entry_ids_at_ref / entry_ids_of).

Does NOT own: what goes into a commit and what stays out (agentware_lib.ops.saver);
the team-scoped allowlist and the caps (agentware_lib.ops.kbstage, re-exported here).
Nor what is sent and when (ops.savesend), nor the nothing-lost gate
kb_nothing_lost_gate, cmd_kb_git_push / cmd_kb_git_merge_continue and the `kb-git`
registrar register_kb_git (ops.kbsync, which reads the ids here). Also does NOT own the
git state queries (ops.kbgit) or the git runners (core.gitio, and ops.gitenv for a commit).

Layer deps: ops.staging -> core (config/frontmatter/orgkeys/paths/gitio/say) + knowledge
(index) + same-layer ops edges to gitenv, kbgit, kbstage, keyscan, saveanswer, savelists and saver.

Determinism: read-only git introspection + deterministic string ops over the staged diff
(INV-1). No new dependency (shells `git` only); every helper takes an explicit target dir and degrades gracefully.

_EXPORTS is imported BY NAME onto the scripts/agentware facade so the nothing-lost
gate, the cmd_* handlers, the loop-sync / org-lint callers and the kb-git registrar
resolve these as bare names, and load_cli tests reach them as CLI.<name>.
Fan-in: 8 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
"""

import os
import re
import subprocess  # noqa: F401 — resolves the by-name-imported gitio._git's LOAD_GLOBAL 'subprocess' (global-resolve gate)
import sys

import agentware_lib.core.config as config
import agentware_lib.core.frontmatter as frontmatter
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.say as say
# The staging ALLOWLIST moved to its own module when this file crossed the 600-line
# cap (a hard cap: no debt rows). Re-exported BY NAME so `cmd_kb_git_commit`, the
# entrypoint facade and every existing caller resolve exactly as before.
from agentware_lib.ops.kbstage import (   # noqa: F401  (re-export)
    KB_BLOB_MAX_BYTES,
    _KB_BENCH_LEDGER_REL,
    _KB_STAGE_REJECT_EXTS,
    _is_committed_sink,
    _is_derived_rel,
    _is_derived_rel_scoped,
    _strip_rel_prefix,
    kb_git_stage_allowlist,
    kb_git_stage_scoped,
    kb_rel_prefix,
)
import agentware_lib.knowledge.index as index
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.keyscan as keyscan
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.savelists as savelists
import agentware_lib.ops.saver as saver
from agentware_lib.core.gitio import (
    _git, _git_head)
# Bound BY NAME because the ported pull path is the preserved monolith's body
# verbatim and calls these bare. The two POST-PULL RECONCILIATIONS it restores
# are the reason this port matters: without them a fast-forward that brought in
# a teammate's entries left the DERIVED index untouched, so `recall` silently
# dropped every pulled entry until someone happened to rebuild, and a pulled
# SKILL never reached the pending-approval roster at all. Both are best-effort
# and neither may ever break a pull.
from agentware_lib.core.config import require_knowledge_dir
from agentware_lib.knowledge.index import (
    KNOWLEDGE_SUBDIRS, build_index_from_frontmatter, rebuild_kb,
    _is_sync_candidate)
from agentware_lib.features.skilllock import (
    _skill_cache_dir, load_skill_lock, save_skill_lock)
from agentware_lib.core.paths import REPO_ROOT
# The PULL path moved to ops.kbpull when restoring its post-pull reconciliations
# pushed this file past the hard 600-line cap. Re-exported BY NAME so every
# pre-split caller and monkeypatch target (`staging.cmd_kb_git_pull`) resolves
# unchanged.
from agentware_lib.ops.kbpull import (   # noqa: F401  (re-export)
    cmd_kb_git_pull, git_fetch, _kb_entry_files_changed,
    _rebuild_kb_after_pull, _skill_reconcile_after_pull)
from agentware_lib.ops.kbgit import (
    _sanitize_commit_tag, git_changed_paths, git_has_upstream, git_is_clean,
    git_is_work_tree, git_toplevel)


# Conventional-commit subject the auto-commit must satisfy: feat|chore(scope): msg
COMMIT_MSG_RE = re.compile(r"^(feat|chore)\([a-z0-9._-]+\): .+")

# A commit subject stays one sane line; cap its total length (C-1) and truncate
# with an ellipsis rather than spill the dir list / topic list across the line.
COMMIT_SUBJECT_MAX = 100
# How many knowledge topics to name before collapsing the tail to "+N more".
COMMIT_TOPICS_LIMIT = 5


def kb_changed_knowledge_topics(changed):
    """Knowledge entry 'topics' (basenames) among the changed paths.

    `learnings/<topic>.md` -> `<topic>`; `skills/<topic>/...` or
    `skills/<topic>.md` -> `<topic>`. De-duplicated, sorted, deterministic — used
    to make the autocommit subject name WHAT knowledge changed instead of the
    generic top-level dir list. Pure string ops over the staged diff (no LLM /
    network), so the moat is preserved (feature 260625-autocommit-message-fix).
    """
    seen = set()
    for p in changed:
        parts = p.split("/")
        if len(parts) < 2:
            continue  # top-level file (MAIN.md, index.json) — not a knowledge entry
        topic = None
        if parts[0] == "learnings" and parts[-1].endswith(".md"):
            topic = parts[-1][:-3]
        elif parts[0] == "skills":
            seg = parts[1]
            topic = seg[:-3] if seg.endswith(".md") else seg
        if topic:
            seen.add(topic)
    return sorted(seen)


def _format_topics_label(topics, limit=COMMIT_TOPICS_LIMIT):
    """`learnings: a, b, c` (first `limit`, tail collapsed to `+N more`)."""
    shown = topics[:limit]
    label = ", ".join(shown)
    extra = len(topics) - len(shown)
    if extra > 0:
        label += ", +%d more" % extra
    return "learnings: %s" % label


def _truncate_subject(subject, limit=COMMIT_SUBJECT_MAX):
    """Clamp a commit subject to one sane line ≤ `limit` chars (C-1)."""
    subject = subject.splitlines()[0] if subject else subject
    if len(subject) > limit:
        subject = subject[:limit - 3].rstrip().rstrip(",") + "..."
    return subject


def _kb_commit_subject(args, changed):
    """Derive the ENFORCED conventional-commit subject, or None to refuse.

    Extracted from `cmd_kb_git_commit` rather than declared as more ceiling debt:
    subject derivation is a pure function of (args, changed paths) with no git
    state in it, and it was the single densest branch cluster in a handler that
    had grown past both the line and branch caps. The anti-monolith rule is that a
    new monolith may not hide behind an existing declared residual, so growth gets
    decomposed at the point it is noticed.
    """
    tag = _sanitize_commit_tag(getattr(args, "tag", None))
    ctype = getattr(args, "type", None) or "chore"
    message = getattr(args, "message", None)
    if message and keyscan.scan(message.encode("utf-8", "replace"))[0]:
        sys.stderr.write("kb-git commit: refusing — the message holds what looks like a "
                         "key, and it would go to everybody. Nothing was committed.\n")
        return None
    # Name WHAT knowledge changed (deterministic, from the staged diff). Used as
    # the default summary, or appended as a compact suffix to a caller --message.
    topics = kb_changed_knowledge_topics(changed)
    if not message:
        if topics:
            # Default summary describes the changed knowledge entries...
            message = _format_topics_label(topics)
        else:
            # ...else fall back to the changed top-level dir list (C-2, never empty).
            tops = sorted({p.split("/", 1)[0] for p in changed})
            n = len(changed)
            message = "sync %s (%d file%s)" % (
                ", ".join(tops), n, "" if n == 1 else "s")
    elif topics:
        # A caller-supplied title (e.g. the plan title from agentware.sh) gets a
        # compact knowledge suffix so the subject names BOTH feature + knowledge.
        message = "%s — %s" % (message, _format_topics_label(topics))

    subject = _truncate_subject("%s(%s): %s" % (ctype, tag, message))
    if not COMMIT_MSG_RE.match(subject):
        sys.stderr.write(
            "kb-git commit: refusing — message '%s' does not match "
            "feat|chore(<tag>): <summary>.\n" % subject)
        return None
    return subject


def _memory_of(target):
    """The folder of the memory, the team and the part of it that `target` is.

    `teams/<team>` is that team, `shared` beside `teams/` is what belongs to all.
    Anything else is a whole memory.
    """
    clone, here = gitenv.Clone(target), os.path.realpath(target)
    if clone.known:
        above = os.path.dirname(here)
        team = re.search(r"(?:^|/)%s/([^/]+)/$" % orgkeys.ORG_TEAMS_DIR, clone.pre)
        if team:
            kblayout.has_teams(os.path.dirname(above))
            return os.path.dirname(above), team.group(1), None
        if (os.path.basename(here) == orgkeys.ORG_SHARED_DIR and clone.pre
                and os.path.isdir(os.path.join(above, orgkeys.ORG_TEAMS_DIR))):
            return above, None, orgkeys.ORG_SHARED_DIR
    return here, None, None


def _tell(folder, team, answer, lists):
    """What a person reads of this save besides its commit: on the error output."""
    said = [say.saved(situation, **parts) for situation, parts in answer.notes + lists
            if not saveanswer.is_fault(situation, parts)]
    said += saveanswer.faults(saveanswer.memory_of(folder, team), (
        "the notes are written" if answer.failed else "the notes are saved"))
    if answer.aside:
        said.append(say.saved(answer.aside[0], **answer.aside[1]))
    for line in said:
        sys.stderr.write(line + "\n")


def cmd_kb_git_commit(args):
    """Save ONLY the knowledge-base repo, as one conventional commit; no network.

    What goes along, and what is said of the rest, is `saver.save`. This command
    finds the memory, derives the subject and prints. It refuses if the target's
    work-tree root resolves to the agentware package repo (C-3), so the package can
    never be staged. No-ops (rc 0) on a non-tracked KB (C-4) or a clean tree; rc 1
    only if something could not be committed. `--only fleet` takes that folder alone.

    Message format is ENFORCED: `feat|chore(<tag>): <summary>`. The tag is
    derived deterministically (caller-supplied --tag, sanitized); when --message
    is omitted a deterministic summary of the changed top-level dirs is built.
    """
    override = getattr(args, "path", None)
    if override:
        target = os.path.abspath(os.path.expanduser(override))
    else:
        target = config.require_knowledge_dir()
        if not target:
            return 1

    # C-4: degrade to local-only (no failure) when the KB is not a git repo.
    if not git_is_work_tree(target):
        print("kb-git commit: %s is not a git work tree — skipping commit "
              "(local-only)." % target)
        return 0

    # C-3 scope guard: NEVER commit the agentware package repo. The KB is a
    # separate repo; if the target somehow resolves to this package's work-tree
    # root, refuse loudly rather than stage package/project files.
    top = git_toplevel(target)
    pkg_top = git_toplevel(REPO_ROOT)
    if top and pkg_top and top == pkg_top:
        sys.stderr.write(
            "kb-git commit: refusing — target resolves to the agentware "
            "package repo (%s); commits are scoped to the KB repo only "
            "(C-3).\n" % top)
        return 1
    only = getattr(args, "only", None)
    folder, team, area = _memory_of(target)
    if only:
        area = "/".join([orgkeys.ORG_TEAMS_DIR, team, only] if team else [only])

    def title(files):
        subject = _kb_commit_subject(args, files)
        if subject is None:
            raise saver.Refused()
        return subject

    with index._index_lock(target):
        answer = saver.save(folder, team, area=area, title=title)
        clone = gitenv.Clone(folder)
        lists = savelists.renew(clone, savelists.touched(clone, answer.came))
    _tell(folder, team, answer, lists)
    if answer.new:
        print("kb-git commit: %s — %s" % tuple(gitenv.line(
            target, "log", "-1", "--abbrev=9", "--format=%h%x00%s",
            answer.commit).split("\0")))
    elif not answer.failed:
        print("kb-git commit: nothing to commit — %s." % (
            "what is left out stands above" if answer.out else "work tree clean"))
    return 1 if answer.failed else 0


def git_unmerged_paths(target):
    """Repo-relative paths currently in a conflicted (unmerged) state, sorted."""
    cp = _git(target, "diff", "--name-only", "--diff-filter=U")
    if cp.returncode != 0:
        return []
    return sorted({l.strip().strip('"') for l in cp.stdout.splitlines()
                   if l.strip()})


def git_rebase_in_progress(target):
    """True iff a rebase is currently paused/in progress in `target`.

    Checks both git rebase backends (merge → `rebase-merge`, am → `rebase-apply`)
    via `rev-parse --git-path`, which respects worktrees. The saver never starts one:
    an open one is the work of a person, and whoever writes has to see it.
    """
    for marker in ("rebase-merge", "rebase-apply"):
        cp = _git(target, "rev-parse", "--git-path", marker)
        if cp.returncode != 0:
            continue
        p = cp.stdout.strip()
        if not p:
            continue
        if not os.path.isabs(p):
            p = os.path.join(target, p)
        if os.path.isdir(p):
            return True
    return False


def git_entry_ids_at_ref(target, ref, rel_prefix=None):
    """Set of entry frontmatter IDs present at a git ref's tree, or None.

    Lists the tree at `ref` WITHOUT a checkout (`git ls-tree -r`), keeps only
    indexable entry files (the same `<sub>/…md` candidate rule as
    `scan_entry_files`, minus the `<sub>/index.md` rosters), reads all of them with
    one git, and parses the frontmatter `id` of each. Returns None when
    `ref` does not resolve, so the nothing-lost gate can SKIP an unavailable
    parent (e.g. `@{upstream}` during a detached-HEAD rebase) rather than
    mis-count it as empty. Pure git — no new dependency (C-5).

    rel_prefix: when the KB is a repo SUBDIR (org mode), the tree
    lists repo-relative paths; strip rel_prefix so the flat `<sub>/…` candidate
    rule matches, and count ONLY entries under this KB's prefix. rel_prefix='' /
    None (flat KB) → byte-identical to before.
    """
    if rel_prefix is None:
        rel_prefix = kb_rel_prefix(target)
    # --full-tree: in a team's folder git lists only that folder else, by names that
    # begin there, and then no entry matches the prefix.
    # Through gitenv: in the hook of another repository GIT_DIR would lead git there.
    ls = gitenv.git(target, "ls-tree", "-r", "-z", "--full-tree", ref, ok=False)
    if ls.returncode != 0:
        return None
    numbers = []
    for row in os.fsdecode(ls.stdout).split("\0"):
        head, _, rel = row.partition("\t")
        if not rel.endswith(".md"):
            continue
        inner = _strip_rel_prefix(rel, rel_prefix)
        if inner is None:  # outside this KB's prefix (another team / shared)
            continue
        parts = inner.split("/")
        if parts[0] not in index.KNOWLEDGE_SUBDIRS:
            continue
        if not index._is_sync_candidate(inner):
            continue
        numbers.append(head.split()[2])
    # By number: for each name git would read the whole folder again, in seconds.
    return entry_ids_of(gitobjects.blobs(target, numbers))


def entry_ids_of(texts):
    """The ids in the frontmatter of these texts (bytes, None for a missing one)."""
    ids = set()
    for text in texts:
        fields, _body = frontmatter.split_frontmatter(
            (text or b"").decode("utf-8", "replace"))
        if fields and fields.get("id"):
            ids.add(fields["id"])
    return ids


_EXPORTS = [
    "KB_BLOB_MAX_BYTES", "_KB_BENCH_LEDGER_REL", "_KB_STAGE_REJECT_EXTS",
    "_is_committed_sink", "kb_rel_prefix", "_strip_rel_prefix",
    "_is_derived_rel_scoped", "kb_git_stage_allowlist", "kb_git_stage_scoped",
    "COMMIT_MSG_RE",
    "COMMIT_SUBJECT_MAX", "COMMIT_TOPICS_LIMIT", "kb_changed_knowledge_topics",
    "_format_topics_label", "_truncate_subject", "cmd_kb_git_commit",
    "git_fetch", "cmd_kb_git_pull", "_is_derived_rel", "git_unmerged_paths",
    "git_rebase_in_progress", "git_entry_ids_at_ref", "entry_ids_of",
    "_kb_commit_subject",
]

__all__ = list(_EXPORTS)
