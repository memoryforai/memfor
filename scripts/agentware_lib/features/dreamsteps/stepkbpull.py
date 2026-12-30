"""agentware_lib.features.dreamsteps.stepkbpull -- dream step "1", kb-pull: bring the news of the others into the KNOWLEDGE BASE (layer: features).

Owns: dream step "1" (_dream_step_kb_pull): when there is nothing to receive from, how
long the step may take, and what its result says.
Does NOT own: the receiving itself. That is the word `kb-git pull`
(agentware_lib.ops.typedword.received): it merges beside the folder, sends nothing,
writes over no unsaved text and lays the text that loses a clash on the shelf. The
package repository is NEVER pulled or reset (see the RETIRED note below). The other
steps -> dreamsteps.step<step>; the ordered registry that binds this handler to id "1"
-> dreamsteps.registry. See catalog/modules.json.
Layer deps: core (gitio, BY NAME) + ops (kbgit, typedword) -- all DOWNWARD -- plus ONE
dreamsteps SIBLING (dreamgit), which imports no step module, so the package graph stays
acyclic.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
Determinism: what waits for a network or for a person degrades to a SKIP with its
reason, so an unattended cron never crashes (INV-2). Only a fault of memfor itself is a
FAIL. Timeout: DREAM_PULL_TIMEOUT seconds.
"""

import agentware_lib.ops.kbgit as kbgit
import agentware_lib.ops.typedword as typedword

from agentware_lib.core.gitio import DREAM_PULL_TIMEOUT

from .dreamgit import _dream_said, _dream_short_head


# RETIRED — dream step "0", the PACKAGE-repository pull, and the two helpers that
# existed only to serve it (its post-pull syntax check and its hard-reset revert).
# It was a rival UNSIGNED updater: a `git pull` to tip-of-main on the package root,
# guarded only by py_compile and reverted with a hard reset of the repository root.
# That (a) defeated the signed-tag thesis of the dedicated updater, (b) could stamp a
# higher schema out-of-band so the updater's brick-guard then refused rollback and
# stranded the machine, and (c) raced the periodic tick on the same tree with
# non-cross-checking locks.
#
# The INVARIANT it violated, and which this package now restores: a dream cycle is
# KB maintenance and convergence sync ONLY — it never mutates the package tree, so
# it can never race or brick the updater. ALL package updates are delegated to the
# dedicated, VERIFIED signed-tag updater, the ONLY code path that may advance the
# repository root.
#
# ACCEPTED trade-off (documented): the updater no-ops fail-closed until the first
# signed tag is cut, so there is NO package auto-update until then — that is the
# intended no-unsigned-updates posture, NOT a regression.


def _dream_step_kb_pull(kdir, dry_run):
    """Step 1 — bring the news of the teammates (learnings, configs, profiles).

    It sends nothing; step f does. A clean skip without git or without a server, and,
    with the reason, if the server does not answer in time, a person has work open or
    unsaved text lies in the way. `said` holds what a person has to know, for instance
    that a text was laid aside.
    """
    if dry_run:
        return {"status": "planned",
                "would": "kb-git pull (%s)" % kdir}
    if not kbgit.git_is_work_tree(kdir):
        return {"status": "skipped", "reason": "KB is not a git work tree"}
    if not kbgit.git_has_server(kdir):
        return {"status": "skipped", "reason": "KB has no upstream"}
    before = _dream_short_head(kdir)
    word = typedword.received(kdir, limit=DREAM_PULL_TIMEOUT)
    after = _dream_short_head(kdir)
    if word.went:
        result = {"status": "ok", "from": before, "to": after,
                  "updated": before != after}
    else:
        result = {"status": "fail" if word.fault else "skipped",
                  "reason": _dream_said([word.why])[0]}
    if word.said:
        result["said"] = _dream_said(word.said)
    return result


_EXPORTS = [
    "_dream_step_kb_pull",
]
