"""agentware_lib.features.dreamsteps.stepkbgit -- dream step "f", kb-git-commit: the nightly knowledge-base backup (layer: features).

Owns: dream step "f" (_dream_step_kb_git) -- the cycle's LAST step and its only
durable-backup action: commit the knowledge base through the shared kb-git
commit verb and, when the KB has a server, optionally send it. Owns the two
independent gates that make the step a clean no-op rather than a failure on an
ordinary host: autocommit (AGENTWARE_KB_AUTOCOMMIT) governs the commit, and
AGENTWARE_KB_PUSH governs ONLY the push, so a machine that commits locally but
never pushes is a first-class configuration. Owns the before/after HEAD compare
that decides whether anything was actually committed.
Does NOT own: the words it re-enters (cmd_kb_git_commit -> ops.staging, pushed ->
ops.typedword); the work-tree / server probes -> ops.kbgit; what counts as open
work, and its sentence -> dreamsteps.dreamgit; the other steps -> dreamsteps.step<step>; the ordered registry that binds this
handler to id "f" -> dreamsteps.registry. See catalog/modules.json.
Layer deps: core (config, and gitio BY NAME) + ops (kbgit, staging, typedword) --
all DOWNWARD -- plus ONE dreamsteps SIBLING (dreamgit, which imports no step), so
the package graph stays acyclic.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
Determinism: guarded and best-effort (INV-2). It NEVER stages the package repo
-- the underlying helper refuses (C-3) -- and every gate that is off degrades to
a structured "skipped" payload instead of raising into an unattended cron. The
--dry-run branch is a PURE plan: it probes NO environment-specific state, so
`dream --dry-run` stays byte-stable (INV-1) regardless of the host KB's git
status.
"""

import argparse
import contextlib
import io

import agentware_lib.core.config as config
import agentware_lib.ops.kbgit as kbgit
import agentware_lib.ops.staging as staging
import agentware_lib.ops.typedword as typedword

from agentware_lib.core.gitio import DREAM_PULL_TIMEOUT, _git, _git_head

from .dreamgit import _dream_open_work, _dream_said


def _dream_commit(kdir):
    """`kb-git commit` for the whole folder -> (exit code, its sentences)."""
    args = argparse.Namespace(path=kdir, tag="dream", type="chore", message=None)
    heard = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(heard):
        rc = staging.cmd_kb_git_commit(args)
    return rc, heard.getvalue().splitlines()


def _dream_send(kdir, result):
    """Send it, and write into the result what became of it -> the sentences."""
    if config.resolve_kb_push() != "1":
        result["push_skipped"] = "AGENTWARE_KB_PUSH=0"
        return []
    word = typedword.pushed(kdir, limit=DREAM_PULL_TIMEOUT)
    result["pushed"] = word.went
    if word.why:
        result["reason"] = _dream_said([word.why])[0]
    if word.fault:
        result["status"] = "fail"
    return word.said


def _dream_waits(kdir):
    """Is something in git here that no server is known to have? A day without a network."""
    said = _git(kdir, "rev-list", "--count", "HEAD", "--not", "--remotes")
    return said.returncode == 0 and said.stdout.strip() != "0"


def _dream_step_kb_git(kdir, dry_run):
    """Step f — nightly backup: kb-git commit (+ optional push), gated on
    autocommit; push is separately gated on AGENTWARE_KB_PUSH (default ON).
    A non-tracked KB / autocommit OFF / no server degrades to a clean no-op, and so
    does work that a person has open here. `pushed` is true only if the server has all
    of it; else `reason` says why not, and the next save sends it.
    NEVER stages the package repo (the helper refuses, C-3)."""
    # Dry-run is a PURE plan: report the intended step uniformly with every other
    # step and probe NO environment-specific state (autocommit / git work tree),
    # so `dream --dry-run` is byte-stable regardless of the host KB's git status.
    if dry_run:
        return {"status": "planned", "would": "kb-git commit (+ optional push)"}
    if config.resolve_kb_autocommit() != "1":
        return {"status": "skipped", "reason": "kb autocommit OFF"}
    if not kbgit.git_is_work_tree(kdir):
        return {"status": "skipped", "reason": "KB not a git work tree"}
    work = _dream_open_work(kdir)
    if work:
        return {"status": "skipped", "reason": work}
    before = _git_head(kdir)
    rc, said = _dream_commit(kdir)
    after = _git_head(kdir)
    committed = bool(after) and after != before
    result = {"status": "ok" if rc == 0 else "fail", "committed": committed,
              "sha": after[:9] if committed else "-", "pushed": False}
    if (committed or _dream_waits(kdir)) and kbgit.git_has_server(kdir):
        said += _dream_send(kdir, result)
    if said:
        result["said"] = _dream_said(dict.fromkeys(said))
    return result


_EXPORTS = [
    "_dream_commit",
    "_dream_send",
    "_dream_waits",
    "_dream_step_kb_git",
]
