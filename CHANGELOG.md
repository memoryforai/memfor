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

**In short: one word opens a chat that remembers, and each chat belongs to one memory.**
Who shares a memory with others should update, and ask them to: an older version can read
and write the same notes, but it knows neither the new lock nor what lies aside.

**New: one start**

- **`memfor`** opens Claude Code or Codex in your project with your memory. With more than
  one team, `--team`, `--repo` and `--harness` say which.
- **`memfor setup`** sets up a computer: it makes a memory or finds the one you have, asks
  once, and never deletes one. It can be typed again at any time.
- **`memfor status`** says where your notes go, what is not saved or not sent and why, and
  which other memories are closed to a session, by a wall or only by a guard.
- **A chat belongs to one memory from its start to its end**, with all it starts: helpers,
  hooks, `resume`, `/clear`. Two chats with two teams can be open side by side. Within a
  chat the other memories of this computer are closed, and it cannot switch.
- **So does a run.** `./agentware.sh` takes `--team`, `--repo` and `--harness`. A run whose
  plan or memory is gone has failed; it used to count as finished. A mistake in the folder
  of another team is a warning at its end and stops it no more.
- **The night visits every team** with the one scheduled line, each on its own.
- **No update while you work.** The updater waits while a chat or a run of any team is open.
- **The words have one meaning each**: [`docs/names.md`](docs/names.md).

**How to switch over**

Nothing changes until you type `memfor setup`. Chats and runs that are open then go on as
they began, and so do scripts that set the old variables.

1. Type `<this folder>/scripts/memfor setup`. It shows what it found and asks once.
2. Put the lines that it prints in the place of your old ones for `WORK_AW` and `PLAN_AW`.
   memfor does not change the files of your shell.
3. Start new chats with `memfor`. Close the old ones when it suits you.

A memory without teams goes on as it is. If it is your only one, `setup` changes nothing.
With several teams and no default, a command that writes and is typed outside of a chat
needs `--team`.

**How to go back**

1. Close the chats and runs that `memfor` has opened.
2. `agentware kb-git push` has to say that all is sent, and `agentware kb-git aside` must
   list nothing: an older version does not know what lies aside. With several teams, do
   this for each one, with `--team`.
3. Rename `~/.memfor/settings.json`, and delete `~/.codex/rules/memfor.rules` if it is
   there: with that file Codex goes on running memfor's words without a question.
4. Put your old lines back into the file of your shell.

Your notes are plain files in git and stay as they are. The files `.team-id` stay too;
older versions pay no attention to them.

**What it does not do**

- **It stops mistakes, not intent.** Whoever works as you on this computer can do what you
  can. Other memories are closed by a wall only where the system or the harness holds one;
  otherwise a command that hides the name of a folder can still read it. That is so on
  Windows, in Claude Code as long as its sandbox is off, and in Codex with full access,
  which a run uses. `memfor status` says what holds for you.
- **Hooks, local servers (MCP) and the code of a project you trust** run as you, outside of
  every sandbox.
- **The port of the dashboard** can be read by every program that runs as you.
- **Codex's rule file** `~/.codex/rules/memfor.rules` counts for every Codex chat on this
  computer, also for one that memfor did not open: there too the words in it run without a
  question.
- **Everybody who can send to a memory can write what your agents read.** memfor does not
  judge texts. Share a memory only with people you trust.
- **What was sent stays in the history of git.** memfor keeps known forms of keys out, but
  not every key and no plain password. If one was sent, change it.
- **Conversations, logs and what lies aside are never sent.** If this computer is lost, they
  are lost, and so are the notes if there is no second copy.
- **Lost access to the server looks like no network** until somebody else has sent something.
- **Desktop apps, editors and cloud sessions** are not opened by `memfor` and work as
  before. With a second memory on this computer, chats of Claude Code that `memfor` opens
  take no messages from other chats.
- **There is no command** to rename or archive a team or to move a note to another one.
- **A second user of the same computer, and Windows and WSL on one memory,** were not tried.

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
- **Every note, list and plan of a memory is written whole.** They all go through
  one writer now: a file beside the note, flushed to the drive, then moved into
  place. A computer that stops in the middle leaves the old text, not half of the
  new one, and a half-written file never gets into a save.
- **No lock, no write.** Two saves at once could each read the old state, and the
  later one then dropped the earlier one without a word. Every command whose file
  goes into git now takes the lock of the memory first. If another save still holds
  it after ten seconds, or the drive has no locks, the command ends with exit code
  125 and the words "Nothing was saved." Before, it went on without the lock.
- **One file never stops a save.** `kb-git commit` leaves out what cannot go into
  git (too large, a type that stays out, a name Windows cannot hold, a file a hook
  refuses), names it, and commits the rest. It takes only the files of the team,
  also beside what you have staged yourself, and never ends a rebase or merge you
  have open. A note never vanishes for the others because its new name stays out.
- **A memory is kept on one branch.** Nothing is committed on another branch by
  accident; if it is not clear which one is meant, `kb-git commit` asks once.
- **The first `kb-git commit` in a new team repository takes the notes along.** It
  used to stage nothing, because git names a new folder and not its files. Names
  with a space or an accent are read right too.
- **`kb-git push` sees a lost entry in a team too.** Its check before a push looked
  at the top of the repository only, so in a team it found nothing and always said
  yes. And a note that somebody has deleted on purpose no longer counts as lost.
- **A note added after an `index rebuild` is found at once** by the recall of its
  team; its entry lacked the team until the next rebuild.

- **A pull or a push never stops half-way.** `kb-git push` merges beside the folder and
  sends exactly that commit; it no longer rebases. If two people have changed the same
  line, the server's line stands and your whole text lies aside, with its place named.
  `kb-git merge-continue` still answers and has nothing to do; `--on-prose-conflict` and
  `--max-retries` are accepted and have no effect.
- **`kb-git pull` brings the news beside your own unsent notes**, and sends nothing.
  It used to skip as soon as both sides had something new. `pull` and `push` also bring
  back what is missing in a team folder that has lost its `.team-id`.
- **A finished run no longer fails because its notes could not be sent.** Without a
  network, or if two people changed the same line, `./agentware.sh` ends with exit code
  0, says why, and its last line is `finished, not sent yet` instead of `fully complete`.
  It no longer starts an agent to merge two texts.
- **A run that stops before its first ticked task leaves its line in `fleet/` too.** An
  error in counting lost it, so exactly these runs were missing in the reports.
- **Every run writes a file of its own in `fleet/`**, `<name>.<run id>.jsonl`. Two runs
  of one person on two computers used to add to one file, so one of the two lines was
  laid aside as a conflict. `fleet issues` and `fleet impact` read old and new files.
- **A note is saved where it was written**, also if somebody changes the default team or
  memory while the command runs. It used to stay in the folder without a word, until the
  next save there.
- **What lies behind a folder junction of Windows is no note of yours.** Everybody may
  make a junction there, and git goes into one as into an ordinary folder. So the notes
  of another memory, or private files, could be saved, sent and indexed as notes of
  your team. A junction is named as "a link" now, like a link on macOS and Linux, and
  nothing goes into it. A skill with a junction in it is refused, like one with a link.
  In a chat that is locked to one team, a command that meets a link or a junction into
  another team or memory is refused and says so. It never gives a shorter list instead.
- **`work stamp` changes nothing outside your `work/` folder.** It used to write its
  header into the file or folder that a link in there leads to.
- **A save that is killed on Windows leaves no git behind.** In one short moment the git
  that it had just made stood still for ever, and each later save said that another git
  command is running, until somebody ended it by hand.
- **A git hook cannot add files to a save.** Many a pre-commit hook formats and then
  runs `git add -A`. The commit then took along what memfor had just named as left out:
  a `.har`, a large file, the open note of another team. The commit holds only the files
  on the list now, whatever the hook has added.
- **A key that somebody types while ending a merge by hand is not sent.** memfor looked
  at all unsent commits but the merges.
- **"Sent" is true with a `pushInsteadOf` too.** This setting of git leads a push to
  another address than the one it fetches from, and memfor called the note sent. It is
  handled like a `pushurl` now, and the printed line shows both, with the file in which
  they stand.
- **A new private key between two old lines stays out of git.** Only the first line of
  such a block counted, and that one can be old. Each line of the key counts now.
- **A key behind an escaped line break stays out of git.** In a JSON line, as in
  `"a token:\nghp_..."`, a letter stands right before the key, and so it was not seen.
- **A hook of the memory that asks git with a pattern sees the notes.** For
  `git diff --cached -- '*.md'` there was nothing during a save, so a hook that keeps
  private words out let everything pass.
- **`kb-git commit --message` refuses a message with a key in it.**
- **Two more forms of a key are known**: a Google key that ends in `-`, and a temporary
  key of AWS (`ASIA…`).
- **A memory in a repository with SHA-256 ids goes on after a deletion.** One deleted note
  used to stop every later send there.
- **What was laid aside is named also if the team has another id now.** If two people
  create a team of one name, the first one on the server stands and the notes of the
  other one go to the shelf. `kb-git aside` did not find them there.
- **A sparse checkout without the team's `.team-id` can save.** Git had left the file out
  itself, and memfor took the folder for an emptied one.
- **The night saves, receives and sends like everybody else.** `dream` used to rebase the
  open folder and to call a backup sent that had not left the computer. Now it goes
  through the same save as every command, waits while you have a rebase or a merge open,
  and says in its journal what was laid aside or not sent. It no longer advises
  to give up an open rebase, which threw away what was written meanwhile, and it no
  longer writes a memory folder into your settings.
- **A wrong team name makes nothing.** One misspelled `AGENTWARE_TEAM` used to become a
  folder with a log, then a memory with a note, and at last a team on the server. If the
  settings lead to a folder or a team that is not there, no hook writes, and every
  command except `init`, `config`, `team` and `kb-git pull` ends with exit code 125 and
  the line that puts it right.
- **One place writes git in a memory.** A test reads the whole engine and fails if a
  script or a module commits, merges or pushes by itself.

### Added

- **Every note is saved and sent by itself.** `learn`, `decide`, `relate`, `prefer`,
  `index add`, `plan new` and every other command that writes into the memory commits
  and sends its file when it is done, and says in one line what became of it. Exit
  code 1 means: saved, but your text was laid aside. `AGENTWARE_KB_AUTOCOMMIT=0` and
  `AGENTWARE_KB_PUSH=0` switch the two halves off, as before.
- **The older engine goes on working beside this one** in the same memory. It ignores
  the ids of teams and sends as before. A test runs both in turn on two computers.
- **`team create NAME` and `team register NAME`** save and send the team and the member
  list by themselves, also as the first commit of a new repository (`--name` still
  works). Each team has an id in `.team-id`, so a new name or two teams of one name never
  mix their notes; `team register NAME --new-id` gives a copied folder its own. The name
  of a new team is a plain word of at most 40 characters. The default team of a computer
  is written only if it has none.
- **`kb-git push --as-one`** sends all that waits as one commit with the last texts, for
  a word that was saved and must not go out.
- **`kb-git branch [NAME]`** says on which branch the memory is kept and where it goes.
  Another branch is noted only for a person in a terminal, and so is the yes to
  `kb-git aside --done all`; a chat gets exit code 125 and the line to type.
- **A key stays out of git.** Before a commit memfor looks at the new lines of the
  notes. A file with a private key or a token of AWS, GitHub, OpenAI, Anthropic,
  Slack, Google, Stripe or npm is not committed, all others are; the answer names
  the file, the line and the kind, never the text. What may be a password is
  committed and named once.
- **`kb-git commit --only fleet`** commits only the run log of a team.
- **What git may throw away has a second place.** While you have a rebase, merge or
  cherry-pick open, `kb-git commit` keeps a copy of what is written below
  `~/.memfor/private/`. It goes by itself when it is no longer needed. **`kb-git
  aside`** lists what lies there and `kb-git aside --done N` clears one entry; a text
  that lies nowhere else never goes without your word.
- **`kb-git status` says what waits and why**: on stderr, in words, beside the
  unchanged fields and the unchanged `--format json`.
- **An installation ends with a clear word.** `agentware register-install` is the
  last step of the onboarding. It checks that git, bash, jq and Claude Code or
  Codex are there, saves a small record of the installation on this computer and
  says "Installation successful." or what is missing.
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
  [`.github/workflows/ci.yml`](.github/workflows/ci.yml) calls exactly that, in
  three parts side by side and with one last job that is green only if every part
  is, with no gate command of its own. A red in CI is reproduced locally by running the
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
