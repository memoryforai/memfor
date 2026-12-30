"""agentware_lib.ops.kbsync -- the words of `kb-git` that send + the nothing-lost gate (layer: ops).

Owns: the handlers of `kb-git push`, `merge-continue` and `branch`, the guards of a word
that sends (_resolve_sync_target), and the `kb-git` parser registrar register_kb_git
(which wires ALL kb-git sub-verbs: status -> kbgit, commit/pull -> staging, aside ->
asideword); and the mechanical nothing-lost gate kb_nothing_lost_gate, which the sender
calls before each push.

Does NOT own: what push does (agentware_lib.ops.typedword, agentware_lib.ops.savesend);
on which branch a memory is kept (agentware_lib.ops.branchword); who is a person
(agentware_lib.core.personterminal); the sentences (agentware_lib.core.say); the readers
of entry ids (agentware_lib.ops.staging); the read-only git state
(agentware_lib.ops.kbgit); the index rebuild the gate calls (knowledge.index).

Layer deps: ops.kbsync -> core (config/paths/personterminal/say) + knowledge.index +
the same-layer siblings asideword, branchword, gitenv, kbgit, saverundo, staging and
typedword.

Determinism: no agent, no LLM, no RNG (INV-1).

_EXPORTS is imported BY NAME onto the scripts/agentware facade so the resident fanout
merge-queue gate (kb_nothing_lost_gate) + the dream repoint step (cmd_kb_git_push) resolve
them as bare names, and load_cli tests reach them as CLI.<name>. register_kb_git is NOT
exported (it is declared in this module's `__verbs__`).
Fan-in: 2 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
"""

import os
import sys

import agentware_lib.core.config as config
import agentware_lib.core.personterminal as personterminal
import agentware_lib.core.say as say
import agentware_lib.knowledge.index as index
import agentware_lib.ops.asideword as asideword
import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.kbgit as kbgit
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.staging as staging
import agentware_lib.ops.typedword as typedword
from agentware_lib.core.paths import REPO_ROOT


def _entry_ids(target, ref):
    """The ids at a ref; a set of ids stays as it is."""
    if isinstance(ref, (set, frozenset)):
        return ref
    return staging.git_entry_ids_at_ref(target, ref)


def kb_nothing_lost_gate(target, parent_refs, base=None, merged=None):
    """Mechanical "nothing lost" gate after a merge resolution (C-2).

    Runs ON the resolved work tree, BEFORE the network push, so a lossy or
    invalid merge is REJECTED before it can reach the remote:

      1. index rebuild → index validate: re-derive the index from frontmatter
         (`build_index_from_frontmatter`, read-only — writes nothing) and validate
         it. Any frontmatter / validation error fails the gate.
      2. entry-ID superset check: the merged entry-ID set MUST be a SUPERSET of
         the UNION of every resolvable parent's entry-ID set. A parent ref that
         does not resolve is skipped (not counted as empty). If any id was dropped
         the gate fails. With `base`, what both parents had last, an id may be
         missing if one of them has deleted it since then.

    `merged`: the ids of a commit that was merged beside the folder. Then the work
    tree says nothing about it, and only (2) is asked. Each parent, `base` and
    `merged` is a ref or a set of ids.

    Returns (ok, note). On a False result the caller sends nothing and says why
    — no silent loss. Deterministic, no agent, no new dependency.
    """
    if merged is None:
        data, errors = index.build_index_from_frontmatter(target)
        if errors:
            return False, ("nothing-lost gate: invalid frontmatter after merge: %s"
                           % "; ".join(errors))
        verrs = index.validate_index(target, data)
        if verrs:
            return False, ("nothing-lost gate: index invalid after merge: %s"
                           % "; ".join(verrs))
        merged = {e.get("id") for e in data["entries"] if e.get("id")}
    else:
        merged = _entry_ids(target, merged) or set()

    # A parent ref that is unavailable gives None: skip.
    parents = [ids for ids in (_entry_ids(target, ref) for ref in parent_refs
                               if ref not in (None, "")) if ids is not None]
    union = set().union(*parents)
    dropped = union - merged
    if dropped and base:
        had = _entry_ids(target, base) or set()
        dropped -= {i for i in had if any(i not in ids for ids in parents)}
    if dropped:
        return False, ("nothing-lost gate: merge would DROP entry id(s): %s — "
                       "merged set is not a superset of the parents (C-2 abort)"
                       % ", ".join(sorted(dropped)))
    return True, ("nothing-lost gate: ok (%d merged id(s) ⊇ %d parent id(s))"
                  % (len(merged), len(union)))


def _resolve_sync_target(args, verb, skip_tail, require_upstream=False):
    """Resolve and GUARD the sync target the two kb-git write verbs share.

    Returns `(target, rc)`. A non-None target means every precondition passed
    and the caller may proceed; a None target means the caller must return `rc`
    immediately (the notice has already been printed on the right stream).

    The four steps are the ones `push` and `merge-continue` have always shared,
    and their ORDER is load-bearing rather than incidental:

      1. `--path` override, else the resolved knowledge dir (rc 1 when unset —
         the ONE fail-loud arm, because a target that cannot be named at all is
         a configuration error rather than an absent repo).
      2. C-4: a non-work-tree degrades to a local-only rc-0 SKIP, never a block.
      3. C-3: a target resolving to the agentware PACKAGE repo is REFUSED (rc 1)
         — and this refusal precedes the optional upstream check, so a package
         repo that also has no upstream refuses instead of skipping quietly.
      4. push only: no upstream tracking branch is a second rc-0 skip.

    `verb` is the message prefix ("kb-git push"), `skip_tail` the verb-specific
    tail of the not-a-work-tree notice ("skipping push" / "nothing to continue")
    — the two places the two callers' wording genuinely differs.
    """
    override = getattr(args, "path", None)
    if override:
        target = os.path.abspath(os.path.expanduser(override))
    else:
        target = config.require_knowledge_dir()
        if not target:
            return None, 1

    # C-4: degrade to local-only (never block) when the KB is not a git repo.
    if not kbgit.git_is_work_tree(target):
        print("%s: %s is not a git work tree — %s (local-only)."
              % (verb, target, skip_tail))
        return None, 0

    # C-3 scope guard: NEVER write to the agentware package repo.
    top = kbgit.git_toplevel(target)
    pkg_top = kbgit.git_toplevel(REPO_ROOT)
    if top and pkg_top and top == pkg_top:
        sys.stderr.write(
            "%s: refusing — target resolves to the agentware package "
            "repo (%s); sync is scoped to the KB repo only (C-3).\n"
            % (verb, top))
        return None, 1

    if require_upstream and not kbgit.git_has_server(target):
        print("%s: no upstream tracking branch — skipping push "
              "(local-only)." % verb)
        return None, 0
    return target, 0


def cmd_kb_git_push(args):
    """Send all that is in git here, and bring the news of the others.

    What it does is `typedword.push`. Preconditions: the target is a git work tree
    (C-4) with a server, and is NOT the agentware package repo (C-3), all of them
    resolved by `_resolve_sync_target`. Not sent, offline and laid aside are no error
    (rc 0): the reason is said, and the next save tries again. `--as-one` sends all
    that is unsent as one commit with the last texts. `--on-prose-conflict` and
    `--max-retries` are still accepted and have no effect.
    """
    if not getattr(args, "path", None):
        typedword.folder_again(config.resolve_knowledge_dir())
    target, rc = _resolve_sync_target(args, "kb-git push", "skipping push",
                                      require_upstream=True)
    if target is None:
        return rc
    index.wait_for_turn(target)
    print("kb-git push: %s" % typedword.push(target, getattr(args, "as_one", False)))
    return 0


def cmd_kb_git_merge_continue(args):
    """There is nothing to continue any more: no merge ever stops half-way here.

    The word still answers, for a loop script of an older day calls it. An older engine
    can have left a rebase open and named this word as the way out: then it says how git
    ends it. Same guards as push, through the SAME `_resolve_sync_target`.
    """
    target, rc = _resolve_sync_target(args, "kb-git merge-continue",
                                      "nothing to continue")
    if target is None:
        return rc
    clone = gitenv.Clone(target)
    work = saverundo.opened(clone) if clone.known else None
    if work and work.work:
        print("kb-git merge-continue: a %s is open here, and git ends it. In %s, for each "
              "file with both texts:  git add FILE  and then:  git %s --continue"
              % (work.work, clone.top, work.work))
        return 1
    print("kb-git merge-continue: nothing to continue")
    return 0


def cmd_kb_git_branch(args):
    """Say on which branch the memory is kept and where it goes, or note it.

    A name is noted only for a person in a terminal: whoever sets it wrongly hides
    the notes of a whole team from the others.
    """
    override, name = getattr(args, "path", None), getattr(args, "name", None)
    target = (os.path.abspath(os.path.expanduser(override)) if override
              else config.require_knowledge_dir())
    if not target:
        return 1
    if name and not personterminal.is_person_terminal():
        code, notes = branchword.REFUSED, [("a person says this", dict(branch=name))]
    else:
        code, notes = branchword.branch(staging._memory_of(target)[0], name)
    for situation, parts in notes:
        sys.stderr.write(say.saved(situation, **parts) + "\n")
    return code


#: Verb declaration — the ONE place this verb is registered. Discovered by
#: `agentware_lib.verbs`, whose docstring explains the dunder name and the
#: sparse order key (the key IS the top-level --help position).
__verbs__ = (
    ("kb-git", 2800, "register_kb_git"),
)


def register_kb_git(sub, fmt_parent):
    # kb-git -----------------------------------------------------------------
    p_kbgit = sub.add_parser(
        "kb-git", help="knowledge-base git sync (detection, commit, pull/push)")
    kbgit_sub = p_kbgit.add_subparsers(dest="kb_git_command", metavar="<subcommand>")
    kbgit_sub.required = True
    p_kbstatus = kbgit_sub.add_parser(
        "status", parents=[fmt_parent],
        help="report is_work_tree / has_upstream / is_clean for the KB repo")
    p_kbstatus.add_argument(
        "--path", default=None,
        help="repo dir to inspect (default: the resolved knowledge dir)")
    p_kbstatus.set_defaults(func=kbgit.cmd_kb_git_status)

    p_kbcommit = kbgit_sub.add_parser(
        "commit",
        help="stage + commit ONLY the KB repo as one feat|chore(tag): commit")
    p_kbcommit.add_argument(
        "--path", default=None,
        help="KB repo dir to commit (default: the resolved knowledge dir)")
    p_kbcommit.add_argument(
        "--tag", default=None,
        help="commit scope tag (sanitized to [a-z0-9._-]; default: kb)")
    p_kbcommit.add_argument(
        "--type", choices=("feat", "chore"), default="chore",
        help="conventional-commit type (default: chore)")
    p_kbcommit.add_argument(
        "--message", default=None,
        help="commit summary (default: deterministic changed-dirs summary)")
    p_kbcommit.add_argument(
        "--only", choices=("fleet",), default=None,
        help="commit only this folder of the knowledge base")
    p_kbcommit.set_defaults(func=staging.cmd_kb_git_commit)

    p_kbaside = kbgit_sub.add_parser(
        "aside",
        help="list the texts of this team that git does not have, or clear them")
    p_kbaside.add_argument(
        "--path", default=None,
        help="KB repo dir (default: the resolved knowledge dir)")
    p_kbaside.add_argument(
        "--done", metavar="N|all", default=None,
        help="clear entry N, or all that lie there now")
    p_kbaside.set_defaults(func=asideword.cmd_kb_git_aside)

    p_kbpull = kbgit_sub.add_parser(
        "pull",
        help="bring the news of the others into this folder; nothing is sent, "
             "and no unsaved text is written over")
    p_kbpull.add_argument(
        "--path", default=None,
        help="KB repo dir to pull (default: the resolved knowledge dir)")
    p_kbpull.set_defaults(func=staging.cmd_kb_git_pull)

    p_kbpush = kbgit_sub.add_parser(
        "push",
        help="send all that is in git here and bring the news of the others "
             "(offline or no server: said, never an error)")
    p_kbpush.add_argument(
        "--path", default=None,
        help="KB repo dir to push (default: the resolved knowledge dir)")
    p_kbpush.add_argument(
        "--on-prose-conflict", dest="on_prose_conflict",
        choices=("abort", "pause"), default="abort",
        help="accepted, without effect: of two texts for one line the server's "
             "stands, and yours is kept (see `kb-git aside`)")
    p_kbpush.add_argument(
        "--max-retries", dest="max_retries", type=int, default=3,
        help="accepted, without effect")
    p_kbpush.add_argument(
        "--as-one", dest="as_one", action="store_true",
        help="save the open text, then send all that is unsent as one commit with "
             "the last texts")
    p_kbpush.set_defaults(func=cmd_kb_git_push)

    p_kbcont = kbgit_sub.add_parser(
        "merge-continue",
        help="nothing is ever left to continue; it still answers for older scripts")
    p_kbcont.add_argument(
        "--path", default=None,
        help="KB repo dir to continue (default: the resolved knowledge dir)")
    p_kbcont.set_defaults(func=cmd_kb_git_merge_continue)

    p_kbbranch = kbgit_sub.add_parser(
        "branch",
        help="say on which branch the memory is kept and where it goes, or set it")
    p_kbbranch.add_argument(
        "name", nargs="?", metavar="NAME", default=None,
        help="keep the memory on this branch (only a person in a terminal)")
    p_kbbranch.add_argument(
        "--path", default=None,
        help="KB repo dir (default: the resolved knowledge dir)")
    p_kbbranch.set_defaults(func=cmd_kb_git_branch)


_EXPORTS = [
    "kb_nothing_lost_gate", "_resolve_sync_target",
    "cmd_kb_git_push", "cmd_kb_git_merge_continue", "cmd_kb_git_branch",
]

__all__ = list(_EXPORTS)
