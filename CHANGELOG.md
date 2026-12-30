# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

**A released version is a signed tag.** Every heading below other than
`[Unreleased]` corresponds to an annotated, SSH-signed `vX.Y.Z` tag verified
against a pinned publisher key — the shape the updater will accept and nothing
else (see [`docs/release-signing.md`](docs/release-signing.md)). There is no
tagged release yet, so everything shipped so far sits under `[Unreleased]`.

## [Unreleased]

### Changed

- **README, SECURITY and the guide say "100% private memory"** in place of "no
  account, no telemetry". Nothing is sent anywhere as of this change.

### Fixed

- **CI can be green with more than one contributor.** The history gates audited
  every commit up to `HEAD` as part of the original single-author series, so any
  merged pull request failed them. The series is now pinned at both ends and
  keeps its rules; later commits are graded by a `contributions` arm that allows
  other authors and merges and still refuses unpublishable addresses, attribution
  trailers, bad dates and junk subjects.
- **The object-store gate accepts unmerged topic branches.** A local branch built
  on the whole published series may have any author with a publishable address;
  a branch holding older or superseded history is still refused.
- **Commit dates are compared as instants**, not as text, so a commit authored
  east of UTC and merged by the forge in UTC is not "committed before authored".
- **The loop-index performance guard counts filesystem operations** instead of
  timing them, which had made it fail at random on shared runners.
- **`metrics` counted the tokens of one message several times.** A transcript repeats
  the usage on every line of a message, and every line was added, which gave about three
  times too much. Tokens, turns and the peak now count each message once.
- **`metrics` priced newer Claude models wrongly.** They took the price of an older model
  or the default without a word, and cache writes kept for one hour were priced like those
  for five minutes. Today's models have their own prices, and `--format json` names a
  model without one in `unpriced_models`. A price file may set `cache_creation_1h` and
  `long_prompt`; existing files work as before.
- **`metrics` mixed up steps of the loop and ordinary sessions.** Any session that quoted
  the loop's marker counted as a step, and most real steps did not. Now only the beginning
  of the first message decides.

### Added

- **An installation ends with a clear word.** `agentware register-install` is the
  last step of the onboarding. It checks that git, bash, jq and Claude Code or
  Codex are there, saves a small record of the installation on this computer and
  says "Installation successful." or what is missing.
- **A counter for memfor's own use is prepared and switched off.** The code can count
  seven things on your computer: searches, saved notes, plans made, the time for a
  plan, failed plan checks, new skills and crashes of memfor. In this version nothing
  is counted, collected or sent. It would count only with a main switch that is off here
  **and** your yes (`config --set-usage-metrics on|off`; "off" deletes what was counted).
  No variable can say yes for you.
  `--help` does not show the options while the main switch is off. The record of an
  installation has a new field `usageMetrics` with your choice: `yes`, `no` or `not-asked`. The whole plan:
  [`docs/plans/261229-usage-counter.md`](docs/plans/261229-usage-counter.md).
- **The summary of that counter also knows loops, plans and models, still switched off.**
  For one day: how the loops ended and how long their parts took, how many tasks were
  finished at the first try, what the review found, what became of the plans, and which
  tokens each model used for finished tasks, around them and without a result. It reads
  logs that memfor writes today anyway; the only new thing written is one line for the
  start of a loop, and only when the counting is on. No name of a plan, task, file or chat
  is in it. The whole plan:
  [`docs/plans/261229-loop-numbers.md`](docs/plans/261229-loop-numbers.md).
- **The summary also knows failures, the use of the memory and skills, still switched off.**
  For one day: which actions of the agent failed, by group of tool and kind; whether the
  same failure came again and what the agent did next; whether a limit stopped it; in how
  many chats a note that was found was opened too, how many older notes were opened and how
  many searches found nothing; and which of memfor's skills were used. It reads the copies
  of the chats that memfor makes today anyway and writes nothing. No command, error text,
  path, or name of a note, server or own skill is in it. The whole plan:
  [`docs/plans/261229-failures-and-memory-use.md`](docs/plans/261229-failures-and-memory-use.md).
- **The summary also says what the memory did for the loops, still switched off.** For one
  day and each model: in how many tries of a task a note was opened, only shown by a search,
  searched for without a result, or none of it; the tasks in which a skill was used beside
  the others; how many learnings a loop saved, and how many of them a later chat opened. The
  one new thing written is a short line when a step of a loop saves a learning, and only when
  the counting is on. Each line now also says which memory it belongs to, by a fingerprint,
  so with two memories on one computer each counts only its own. No name of a note, skill,
  plan or chat is in the summary. The whole plan:
  [`docs/plans/261229-joined-numbers.md`](docs/plans/261229-joined-numbers.md).
- **The summary also has a card for each loop that did not finish, still switched off.** It
  says how the loop ended, in which part, how many tasks were open, after how many tries and
  empty steps, and with which model. If an action failed right before the end, it says the
  group of the tool, the kind of the failure, the exit code, and the program if it is one of
  23 common ones; any other program is `other`. At most 20 cards a day. Nothing new is
  written, and no error text, command, path or name of a plan is on a card. The whole plan:
  [`docs/plans/261229-failure-card.md`](docs/plans/261229-failure-card.md).
- **Asking for these numbers and sending them is prepared too, and switched off.** The code
  that could send the summary of a day to a server of memfor is in this version. Nothing
  is sent: the main switch is off, the address of the server is empty, and nobody is asked
  yet. Once all of that changes, `register-install` asks first, and Enter means yes. A day
  would leave only after a yes in your own settings file, one message for each memory and
  day, with a random id that stands in no other message. A list in the code says which words
  and numbers a message may hold; with anything else the whole day stays here. The same
  answer decides about the record of the installation: after a yes it is sent once, after a
  no nothing is sent. No file of a checkout and no
  variable of memfor can switch the sending on. The whole plan:
  [`docs/plans/261229-usage-sender.md`](docs/plans/261229-usage-sender.md).
- **All of that was reviewed and repaired before it is ever switched on.** A yes counts only
  with its proof, which only the question and the option make, and a no holds however it was
  given. A message names only versions, places and errors of the public code of memfor. A
  damaged file costs only itself, a day is sent when it is really over, and loops, reviews,
  refusals and searches are counted as what they are. The whole plan, with the limits that
  stay: [`docs/plans/261230-metrics-repairs.md`](docs/plans/261230-metrics-repairs.md), and
  a last one: [`docs/plans/261230-one-yes.md`](docs/plans/261230-one-yes.md).
- **Team setup is documented.** The README and `docs/GUIDE.md` now cover org mode:
  per-team folders, joining, the curated shared space, and its current limits.
- **A layered, stdlib-only package.** All domain code moved out of a single
  entrypoint into `scripts/agentware_lib/`, a package whose layers import
  strictly downward (`core → knowledge → retrieval → ops → features → cli`).
  The entrypoint is now a `sys.path` bootstrap and a dispatch tail.
- **Per-module verb declaration.** Each CLI verb is declared by the module that
  owns it and discovered by walking the package, so adding a verb touches
  exactly one file instead of a central registry.
- **`agentware scaffold new|check`** — emits a compliant unit (module, mirrored
  owning test, router row, parity row) and runs the generators, plus an audit
  mode that answers the same wiring questions from the outside.
- **Org / team mode.** An optional multi-team knowledge root with per-team
  shards, provenance stamping, cross-team write isolation, curator-gated shared
  writes, and deterministic fleet reporting. With the org keys unset, resolution
  is byte-identical to a flat single-operator install.
- **A five-surface vendor-neutrality gate plus its two task-83 companions.** The
  scan grades the tree, its paths, its empty directories, its git metadata and
  the branch commit range; `tests/_neutrality_redact.py` is the WRITE side, so a
  generator that commits captured output neutralises it through the same needle
  set rather than leaving a token no later wave can clear; and
  `tests/_portability_store.py` adds the object-store census, which classifies
  every commit beyond the base ref by the weakest `git push` that could publish
  it — reachability is not publishability, and a store keeps every abandoned
  rewrite and fetched tip a range walk never sees.
- **A generated module manifest** (`catalog/modules.json`) enumerating every
  Python and shell file with its layer, ceiling and owning test, and the ratchets
  that keep the tree modular: per-file and per-function ceilings, the layer
  direction rule, test-ownership, and a negative test proving each violation
  shape reddens the suite.
- **A web dashboard** (`webui/`) served by the stdlib sidecar, which binds
  loopback only and confines every served path through a dedicated kernel.
- **Contributor documentation**: [`docs/architecture.md`](docs/architecture.md)
  (rendered from the manifest and gated against it) and
  [`docs/add-a-feature.md`](docs/add-a-feature.md), which is executed in a
  scratch checkout by its own test rather than proofread.
- **Community-health documents**: this changelog, `CONTRIBUTING.md`,
  `SECURITY.md`, `CODE_OF_CONDUCT.md`, and issue and pull-request templates.
- **Continuous integration, through one entrypoint.** `python3 tests/_ci_gate.py`
  declares every gate CI runs — the four tier-scoped suite runs, the portability,
  parity, body-differ, constant-differ and modularity-ratchet gates, the
  modularity negative test and steering lint — and
  [`.github/workflows/ci.yml`](.github/workflows/ci.yml) calls exactly that, with
  no gate command of its own. A red in CI is reproduced locally by running the
  same line, and a gate cannot be added to one side without the other.
- **A publishable-history gate.** `python3 tests/_commit_series.py` reads the
  whole branch range and fails on a second author identity — in the author
  field, the *committer* field, or a `Co-Authored-By:` / `Generated with`
  trailer — on a date outside the declared window or committed before it was
  authored, on a junk or non-conventional subject, and on a merge commit or a
  range that got shorter. The portability gate scans the commit range for vendor
  *tokens*; this scans the *shape* of the series, which is where a stray
  identity survives a perfectly scrubbed working tree.
- **A fresh-clone bootstrap proof.** One documented command,
  `python3 tests/_ci_gate.py --profile bootstrap`, takes a brand-new clone to a
  verified working state with no install step and no network — asserted from a
  directory proven empty, under a patched `HOME` so a real knowledge base is
  never touched.
- **Per-run model flags, `[model: <id>]` task tags, and iteration escalation in
  the loop.** `./agentware.sh` accepts `--pre-model`, `--main-model`,
  `--post-model`, `--fallback-model`, and `--escalate-after` (default `2`), reads
  optional `[model: <id>]` prefix tags on open `plan.md` tasks (`--main-model`
  wins), resolves runtime CLI/provider together with the model while passing
  unrecognised model IDs through unchanged, and upgrades stuck tasks once after
  `N` iterations before resetting on the next task. A configured model keeps its
  configured runtime, and a bad tag written during a run is logged, never fatal.

### Fixed

- **Installing a schedule reported success where nothing could run it.** On Windows,
  and on a Linux without `crontab`, `dream --install-schedule` and
  `tick --install-schedule` wrote a file that nothing reads and said "installed".
  They now refuse with exit code 2 and write nothing. memfor does not support
  scheduling on Windows yet, and onboarding no longer offers it there.
- **`jq` put Windows line endings into the logs.** `jq.exe` ends every line with a
  carriage return, which reached `logs/metrics.jsonl` and `live.jsonl`. The hooks
  and the loop now ask it for plain ones, which needs jq 1.7 or newer; an older jq
  works as before.
- **The test suite now runs on Windows.** Most failures were tests that assumed
  Linux or macOS. They also uncovered backslash paths in three places: the periodic
  checkup counted its own reports as new work, and the personal-data scan, the
  shared-folder check and the skill lockfile named files differently per platform.
  Some tests replaced the operator's own settings file; they no longer touch it.
  `.gitattributes` keeps every checkout on LF line endings.
- **Merge checks could not run on Windows.** `fanout merge-queue` and `graph run`
  gave their checks to `cmd.exe`, so every merge stopped there. They now run in
  Git's bash. The Codex log writer also ignored the configured knowledge folder.
- **The loop refused a plan with two or more target folders on Windows.** It read
  the list the CLI prints with Windows line endings, and reported folders that
  exist as missing. The CLI now ends every line it prints with a bare LF.
- **Agents changing one plan at the same time.** On every platform, two agents
  editing a plan or a plan graph at once could each drop the other's edit, and both
  could be told they had claimed the same plan. These commands now take turns.
- **The guard on agentware's own files missed Windows paths.** A machine-written
  plan or a captured preference that named `scripts\agentware` or `C:\...` inside
  the package was let through; it is now refused like `scripts/agentware`.
- **Windows paths and processes.** `plan lint` rejected a target such as
  `C:\code\app`; a skill added from a checkout with Windows line endings was dropped
  by the next `index rebuild`, and its index path held backslashes; the check for
  personal data missed a Windows home folder inside JSON; a timed-out git command
  crashed instead of being stopped; and the update smoke test and the review gate
  chain could not start the CLI.
- **Text went wrong on Windows.** `recall` and `query` crashed when a result held a
  symbol such as an arrow or a check mark, text piped into `learn --content -` was
  saved garbled if it was not plain English, session transcripts came out empty,
  and `relate` refused every entry saved there because of its line endings. Input
  and output are now UTF-8, and files are written with LF, on every platform.
- **Teammates joining at once could drop each other.** `team create` and
  `team register` updated the member list without a lock, on every platform, so
  concurrent joins all reported success and some were lost. The lock is kept in
  `~/.agentware/locks`, so the shared repository stays clean.
- **Saving a plan, link, skill record or search cache failed on Windows** if another
  program had the file open at that moment. These saves now wait for it, as the
  index already did.
- **Four more locks did nothing on Windows.** The preference queue crashed there
  on every use, skill sync and updater state could lose concurrent updates, and
  the dream and updater lock could crash checking whether its holder was alive, or
  take a live holder for a dead one. All four now use the same Windows lock as the
  index.
- **Concurrent saves lost entries on Windows.** The index lock needed `fcntl`,
  which Windows lacks, so two processes saving at once could each report success
  while one entry never reached `index.json`. The lock now uses `msvcrt` there. A
  replace refused because a reader has the index open is retried, as is a read
  refused during a replace, and a save that still fails removes its entry file so
  it can be run again. Run
  `agentware index rebuild` to recover entries lost earlier.
- **agentware did not start on Windows without a `python3` command.** The standard
  Python installer provides `python` and `py` only, and Windows' own `python3` is a
  Microsoft Store placeholder. `scripts/agentware`, the hooks and the loop now use
  whichever Python 3 actually runs there. macOS and Linux still run `python3`.
- **Onboarding wrote shortcuts that needed `python3`.** `PLAN_AW` and `WORK_AW`
  also said "no project resolved" everywhere, because they parsed plain text as
  JSON. They now need no Python and name the project. To
  replace shortcuts you already have, delete the `# >>> agentware aliases >>>`
  block from your shell startup file and repeat onboarding step 7c.
- **Onboarding checks Git, Python, the runtime and `jq` first.** The loop needs
  `jq`, which Git for Windows does not include. If Claude Code is installed but
  not on PATH, onboarding says so and offers the line that fixes it.
- **Missing prerequisites were silent.** Session start now warns when Python does
  not work, or when the configured knowledge folder is missing or its logs cannot
  be written, and `agentware.sh` stops before a run it could not check.
- **Hooks lost the knowledge base on Windows (Git Bash).** `init` stores a
  `C:\...` path, which `scripts/aw-knowledge-dir` read as relative, so hooks
  wrote to a stray `C:` folder in the working directory and never saw the
  `.initialized` sentinel. Drive, UNC and `~\` paths now resolve to the same
  directory as the Python resolver, in older Git for Windows (which calls itself
  `msys`) and newer (`cygwin`). POSIX resolution is unchanged.
- **Three documented structural checkers could not fail.**
  `python3 tests/_ceiling_gate.py` and `python3 tests/_modularity_rules.py` had
  no `__main__` dispatch, so running either imported a module and exited 0;
  `python3 tests/_manifest_gen.py --check` ignored the flag and printed the
  manifest instead of comparing it. All three are named in `CONTRIBUTING.md` and
  `docs/architecture.md` as checks a contributor should run. Each now reports a
  verdict and exits non-zero on a finding, and a gate arm proves each goes red on
  a planted defect. (The invariants themselves were never unguarded — the gates
  tier enforced them throughout; it was the command-line form that was vacuous.)
- **The review step could not start on a medium-sized change on Windows.** A review
  text between about 32,000 and 65,536 characters was too long for a Windows command
  line, so every reviewer failed and the run was blocked. Such a text now goes through
  standard input. A command that is too long is also no longer reported as "agent not
  found". The time limit for a reviewer now also holds on Windows when the reviewer never
  reads a text sent that way; before, the review step waited for as long as it lived.
  macOS and Linux are unchanged.

### Changed

- **Knowledge retrieval is deterministic end to end.** No model writes or ranks
  memory; the BM25 retriever and its cache are the sole ranking path, gated
  against a recorded benchmark so a change that loses recall cannot merge.
- **The anti-monolith rules are always-on steering** (`R-MOD-01..12` in
  `AGENTS.md`), while the procedure for applying them is an on-demand skill.

### Removed

- **The single-file monolith.** The strangler migration completed: every verb
  moved to its owning module, the compatibility shim was deleted, and the
  routing tests now assert the legacy arm is unreachable.

### Security

- **A tree-wide personal-data guard.** `scripts/agentware audit` resolves the
  live operator identity at runtime and fails if any of it reaches a tracked
  file, so the published package ships zero operator data.
- **Verify-or-decline updates.** The updater is opt-in, off by default, and
  fails closed when no publisher key is pinned.
