# agentware — User Guide

How to use agentware day-to-day: the three agents, the persistent memory layer
that you own completely, and how everything is tracked deterministically.

---

## What you get

- **A persistent memory layer that is 100% yours.** Your knowledge, learnings,
  project context, agent-created skills, work plans, and a full log of every
  session all live as plain **Markdown + JSON files in a directory you choose**,
  on your own disk. 100% private memory, and no fee. You can read it, edit it,
  grep it, back it up, or put it in your own private git repo.
  If you delete the agentware package tomorrow, your knowledge base still stands
  on its own.
- **An orchestrator that never changes as you work.** The cloned package is
  read-only during normal use. Everything mutable goes to *your* directory.
- **Deterministic recall.** A small toolkit (`scripts/agentware`) is the only
  thing that writes structured data, and agents look things up with ranked
  `recall` (BM25, token-budgeted) plus exact `query` / `audit` instead of
  re-reading the whole base — so memory doesn't cost a fortune in tokens. Quality
  is **measured**, not assumed: `eval` benchmarks recall against a gold set and
  records a commit-stamped trend. See "Recall, benchmarking & metrics" below.

---

## From the clone to the second chat

For a computer on which nothing is set up yet. You need git, jq, Python 3 and Claude Code or
Codex, signed in. `memfor` alone is no command yet, so each line here begins with the folder
of the clone. The lines that memfor prints do so too: copy them as they are. On Windows
they are for PowerShell and Git Bash, not for the old command prompt.

1. Clone this repository into your home folder, as the [README](../README.md#quickstart) says.
   It lies in `~/memfor` then and stays there.
2. Type `~/memfor/scripts/memfor setup`. If both programs are on your computer, it first asks
   which one you want to use. Then it shows what it would do: where your memory goes
   (`~/memfor-notes/personal`), what you are called in it, and which program opens. Answer
   `y`. You already have a memory on a server? Answer `n`; it prints the two lines for that.
3. Go to the folder of a project and type `~/memfor/scripts/memfor`. A chat opens. The first
   time, Claude Code or Codex asks whether you trust the folder `~/memfor`. Say yes: from
   there it gets the rules of memfor, and without them no chat opens and nothing is saved.
   Your project stays open to the chat beside it.
4. Work in the chat. When something is worth keeping, say so: "remember that …". Close the
   chat and type the same line again, in this project or another one. The new chat knows what
   the first one has kept.
5. Your memory lies only on this computer so far. A second copy, on a private git server or
   in a folder on another drive:
   `~/memfor/scripts/memfor setup repo personal --address ADDRESS-OR-FOLDER`

`~/memfor/scripts/memfor status` says at any time where your notes go, and what keeps a note
from git or from the second copy. `~/memfor/scripts/memfor setup` can be typed again whenever
you like: it does only what is missing, and it never deletes a memory.

What is prepared for the two programs:

- **Claude Code** (2.1.295 or later): `setup` tries one chat, which uses one short message of
  your account. Is nobody signed in, or are hooks switched off, it says so, and tries again
  the next time you type it.
- **Codex**: `setup` writes one file, `~/.codex/rules/memfor.rules`. With it the words that
  save and look up notes, such as `agentware learn`, run without a question, in every Codex
  chat on this computer. Your own rules stay as they are. If a start says "Codex will ask
  before each save", the file is missing or older than your memfor: type
  `~/memfor/scripts/memfor setup harness codex`.

| You want | Type |
|---|---|
| go on with the last chat, in Claude Code | `~/memfor/scripts/memfor -- --continue` |
| go on with the last chat, in Codex | `~/memfor/scripts/memfor -- resume --last` |
| a memory of its own for other work, here called ui | `~/memfor/scripts/agentware team create ui` |
| a chat in that memory | `~/memfor/scripts/memfor --team ui` |
| another team or program for new chats | `~/memfor/scripts/memfor setup default --team TEAM --harness codex` |
| set up the other program, or try one again | `~/memfor/scripts/memfor setup harness codex` |
| enter a memory that you have cloned | `~/memfor/scripts/memfor setup repo NAME FOLDER --me HANDLE` |
| name the new folder of a memory | `~/memfor/scripts/memfor setup repo NAME NEW-FOLDER` |

### You have used memfor before

Type `~/memfor/scripts/memfor setup` here too, with the folder in which your clone lies. It
lists what it has found in `~/.agentware/config.env` and in the variables of your terminal,
says what it would do, and asks once. It changes no file of your shell, no hook and nothing
in `config.env`; what runs now goes on. It prints the lines that take the place of `WORK_AW`
and `PLAN_AW`, and you put them there yourself.

A memory without teams stays the one that commands use if you name no team, as long as
`config.env` names it. If only a variable names it, it is used where that variable is set.
Is it the only one, `memfor setup` changes nothing at all.

Did the folder of that memory move? Every command then prints the line that says where it is
now: `~/memfor/scripts/agentware config --set-knowledge-dir NEW-FOLDER`.

The way back: close the chats that `memfor` has opened. Type
`~/memfor/scripts/agentware --team TEAM kb-git push` for each of your teams until its last line
says "pushed" or "up to date" (a memory without a server has nothing to send), and
`~/memfor/scripts/agentware --team TEAM kb-git aside` until nothing lies there: older
versions do not know that place. Then put your old lines back into the file
of your shell, rename `~/.memfor/settings.json` and delete `~/.codex/rules/memfor.rules`, if
it is there: with it Codex saves notes without a question. Everything is as before. The files
`.team-id` in your memory stay; older versions pay no attention to them.

What the words mean, and what lies where in `~/.memfor`: [names.md](names.md).

---

## One-time setup

This is the way of before. It makes a memory that `memfor` cannot open yet. For a new
memory take [From the clone to the second chat](#from-the-clone-to-the-second-chat).

1. Clone the package and `cd` into it.
2. Run your agent runtime — `claude` (Claude Code) or `codex` (OpenAI Codex).
   On first launch Claude Code asks you to **trust this folder's hooks/settings** —
   approve it once (a security step).
3. Onboarding starts automatically. It will:
   - ask **which runtime** to use (Claude Code or OpenAI Codex) and persist it via
     `scripts/agentware config --set-cli`,
   - ask **where to store your knowledge base** (e.g. `~/agentware-knowledge`),
   - run `scripts/agentware init` to build that directory,
   - interview you briefly + look at your system,
   - install the two aliases below and **verify they work**,
   - write the `.initialized` sentinel.

After that you never run onboarding again.

> Your knowledge dir is pinned in `~/.agentware/config.env` (in your HOME, not the
> package). Override per-shell anytime with `export AGENTWARE_KNOWLEDGE_DIR=...`.

> **The end of an installation.** `scripts/agentware register-install` checks that
> git, bash, jq and Claude Code or Codex are there and says "Installation
> successful." It keeps a small record in `~/.agentware/install.json`: a random id,
> the day, system, processor, version, Python version, which of the two agents is
> installed, how memfor was installed, and whether you allowed the usage numbers
> (`usageMetrics`: `yes`, `no` or `not-asked`). No name, path or address. Look at it
> with `scripts/agentware register-install --show`. It stays on your computer.
> Usage numbers are prepared and switched off in this version: nothing is counted
> and nobody is asked, so it says `not-asked`. A `yes` or `no` in the record is the
> answer at the installation; it stays there when you change the setting later.

---

## The three commands (run from anywhere)

| Command | Agent | What it does |
|---------|-------|--------------|
| `PLAN_AW` | planner | Designs a feature plan with you, using `scripts/agentware recall` to surface relevant prior learnings. Writes only `plan.md`. **Never executes.** |
| `WORK_AW` | execution | Implements the work: `recall` at task start, verifies each step, promotes learnings before the completion promise, runs `audit --stale` before KB writes. The loop's POST phase self-assesses via this agent. |

Each alias is `(cd /your/agentware && claude --agent … --dangerously-skip-permissions)`:
- The `cd` subshell means you can run them from **any directory** — they always
  load agentware's agents/steering/hooks from the package, and your terminal's
  current directory is left unchanged.
- `--dangerously-skip-permissions` means the session never stops to ask you to
  approve commands. (Plain `claude` in the repo is also low-friction: the project
  `settings.json` pre-allows the toolkit and auto-accepts edits.)

**Autonomous loop** (fire-and-forget, multi-iteration) is run from the package:
```bash
cd /your/agentware
./agentware.sh <feature>          # runs pre → main → post phases
./agentware.sh <feature> --dry-run   # preview without spawning anything
```

---

## A typical session

1. `PLAN_AW` → "I want to add X to project Y." The planner researches, asks a few
   questions, and saves a plan to `<knowledge-dir>/work/<YYMMDD-feature>/plan.md`.
2. Execute it, either way:
   - Interactive: `WORK_AW`, then point it at the plan; or
   - Autonomous: `cd /your/agentware && ./agentware.sh <YYMMDD-feature>`.
   The agent works task-by-task, verifies with your project's own commands, and
   writes a `worklog.md` next to the plan.
3. The loop's POST phase self-assesses via the execution agent (PASS/FAIL + any
   learnings to capture).
4. Anything learned along the way is saved to your knowledge base automatically.

---

## How the memory is built (and how to use it)

Everything lives under your knowledge dir (`scripts/agentware config` shows where):

```
<knowledge-dir>/
├── MAIN.md          # your profile + active work — injected into every session
├── index.json       # DERIVED cache — regenerable from entry frontmatter (toolkit-only)
├── FEATURES.md      # generated table of contents
├── learnings/       # gotchas + facts (one file per topic)
├── projects/        # per-project context
├── configurations/  # service/env configs
├── prompts/ references/
├── skills/          # reusable procedures the agent learns as you work
├── work/<feature>/  # plans, worklogs, assessments, loop state
├── logs/            # full audit trail (see below)
└── templates/       # entry templates (installed for you)
```

You don't have to manage any of this — agents do it as they work. When you want
to look something up yourself:

```bash
scripts/agentware query --tag <tag>          # find entries by tag
scripts/agentware query --category learnings # everything in a category
scripts/agentware index validate             # check integrity
scripts/agentware audit                      # full consistency sweep
```

You may freely read or hand-edit the Markdown files. If you change which entries
exist, run `scripts/agentware index validate` afterward. Never hand-edit
`index.json` — use `scripts/agentware index add|remove` so it stays consistent.

### The index is a derived cache (frontmatter is the source of truth)

Every entry file carries a machine-readable **YAML frontmatter** block at the top
— the canonical source of truth for that entry:

```yaml
---
id: learn-some-topic
title: Some Topic
category: learnings
tags: [alpha, beta]
created: 2026-06-25
summary: One-line summary.
author: <your-handle>
source: agent
last_verified: 2026-06-25
---
```

Because of this, `index.json` (plus the per-section `index.md` rosters and
`FEATURES.md`) is a **derived cache** — 100% regenerable from the entry files:

```bash
scripts/agentware index rebuild   # reconstruct index.json + rosters + FEATURES.md
```

`rebuild` is deterministic and idempotent (pure stdlib, no network/LLM): on a
clean tree a second run changes nothing. This is what makes the knowledge base
safe to sync over git — a conflict in the derived `index.json` is resolved by
**rebuilding from the entry frontmatter**, never by a fragile hand-merge.
`learn` / `index add` / `index rebuild` remain the **only** writers of the index;
hand-editing `index.json` is still forbidden. (One-time, after upgrading a KB that
predates frontmatter: `scripts/agentware index migrate-frontmatter` backfills it.)

---

## Syncing the knowledge base over git (team mode)

Your knowledge dir is plain files, so you can keep it in **its own private git
repo** and share it across machines or teammates. agentware makes that safe with a
deterministic sync model: the only file that two agents can realistically collide
on — the derived `index.json` (and the per-section rosters + `FEATURES.md`) — is
**never hand-merged**; it is **regenerated from the entry frontmatter** (the source
of truth). Everything below is scoped to your knowledge repo only — it never
touches the agentware package or your code projects.

### On by default (with a persisted opt-out)

Auto-commit + push is **ON by default**. Every note is committed as soon as it is
written, and sent if the repository has a server. Without a server or offline it is
committed all the same and waits on this computer. A knowledge dir that isn't
git-tracked is a **clean no-op**: nothing is committed, the run is never blocked. So
fresh clones whose KB isn't a repo see no behavior change until you opt into git; once
you do, versioning + backup just happen.

Two independent settings control the behavior, each resolving with this precedence:

1. **Per-run env** — `AGENTWARE_KB_AUTOCOMMIT=0|1` / `AGENTWARE_KB_PUSH=0|1` set on
   the command line wins for that one run (the escape hatch).
2. **Config file** — the same key persisted in `~/.agentware/config.env` (the same
   file that stores your knowledge dir).
3. **Default** — **ON (`1`)** when neither is set.

| `AGENTWARE_KB_AUTOCOMMIT` | `AGENTWARE_KB_PUSH` | Result |
|---|---|---|
| `1` (default) | `1` (default) | commit + push — **the default** |
| `1` | `0` | **commit locally, do NOT push** (teammates won't see until you push yourself) |
| `0` | (ignored) | neither commit nor push |

Persist a choice (writes the config file without clobbering your knowledge-dir
setting), and read the resolved value the loop uses:

```bash
scripts/agentware config --set-autocommit off   # persist commit opt-out (or: on|yes)
scripts/agentware config --set-push off         # persist push opt-out (commits still happen)
scripts/agentware config --kb-autocommit-only    # prints the resolved 1 / 0
scripts/agentware config --kb-push-only          # prints the resolved 1 / 0
```

Disable for a single run without changing your saved preference:

```bash
AGENTWARE_KB_AUTOCOMMIT=0 ./agentware.sh <feature>   # no commit, no push
AGENTWARE_KB_PUSH=0 ./agentware.sh <feature>         # commit locally, skip push
```

Onboarding asks once whether to enable auto-commit (recommended: yes) and, when
auto-commit is on, a separate push-consent question (recommended: push). Most
operators never touch these flags by hand.

> **Team-mode implication:** with `AGENTWARE_KB_PUSH=0`, your committed knowledge
> stays local until you run `git -C "$KDIR" push` yourself. Teammates on the same
> shared KB will NOT see your latest learnings until that push.

> **`logs/` is never committed or pushed.** Your knowledge dir's `logs/` (full
> session transcripts) is **gitignored and untracked**, so auto-commit only ever
> versions *knowledge* — learnings, the index, the scorecard, `MAIN.md` — never
> your transcripts. New knowledge dirs get this `.gitignore` at init; an existing
> KB is fixed once with `git -C "$KDIR" rm -r --cached logs/`.

The same plumbing is available as direct commands if you'd rather drive it by hand
(all default to the resolved knowledge dir; `--path` points at any other KB repo):

```bash
scripts/agentware kb-git status     # is_work_tree / has_upstream / is_clean
scripts/agentware kb-git pull        # bring the news of the others, send nothing
scripts/agentware kb-git commit      # one feat|chore(tag): commit, KB repo only
scripts/agentware kb-git push        # send all that is in git here, and bring the news
scripts/agentware kb-git aside       # list the texts that lie aside, outside of git
scripts/agentware kb-git branch      # on which branch this memory is kept, and where it goes
```

**What lies aside.** While you have a rebase, merge or cherry-pick open, git can throw
away what is written meanwhile. So `kb-git commit` keeps a copy below
`~/.memfor/private/`, outside every git folder. If a text lies nowhere else any more,
each save and `kb-git status` end with one sentence about it. `kb-git aside` lists all
entries with their folder. Put what is missing into the note, then clear the entry with
`kb-git aside --done <number>`. `--done all` leaves every text that lies nowhere else,
unless you say yes to its question in a terminal.

### The cadence

1. **Pull at the start.** The loop brings the news of the others before it does any
   work. Nothing leaves this computer with a pull. Your own unsent notes are merged
   with the news in the folder's repository, beside the folder; text that you have not
   saved is never touched. If a file with news holds unsaved text of yours, the news
   wait and the file is named. Without a server or a network the pull is a
   **graceful skip**: it prints why and never blocks the run.

2. **Commit at the end (after learnings are promoted).** When a run wrote to the KB,
   the commit fires at the **tail of the post-phase, only after the zero-knowledge-
   loss gate passes** — i.e. every `> LEARNED:` marker has been promoted and the
   index validates. It stages **only** files under your knowledge dir and makes
   **one** conventional commit: `feat|chore(<tag>): <message>` (the `<tag>` is
   derived from the feature/dominant category). The `<message>` is built
   **deterministically** (no LLM) to say *what was worked on*: the plan's one-line
   title (`# Plan: <title>`) plus a ` — learnings: <topics>` suffix naming the
   changed knowledge entries — i.e. `feat|chore(<feature>): <plan title>
   [— learnings: …]`, truncated to one valid ≤100-char line. With no plan title it
   falls back to the changed-knowledge topics, and with neither to a
   `sync <dirs> (N files)` summary (never empty). See `docs/loop.md`.
   It can never stage your code project or the agentware package — a scope guard
   refuses if the target's work-tree root is the package repo.

3. **Push (separately gated on `AGENTWARE_KB_PUSH`).** With the push switched off
   (`AGENTWARE_KB_PUSH=0`) the commit still happens, and the notes stay on this
   computer until the next push. A push fetches first, merges beside the folder and
   sends exactly that commit; if a colleague was faster, it begins again. There is no
   rebase, and nothing ever stops half-way. The index and the lists are not in git:
   they are made anew from the entries on each computer. A push that could not happen
   is said with its reason and is no error; the next save tries again.

### Every note is saved and sent by itself

Not only the loop does this. Each command that writes a note (`learn`, `decide`,
`relate`, `prefer`, `index add`, `plan new` and the others) saves and sends it when it
is done, and says so on the error output:

```text
memfor: saved and sent: teams/ops/learnings/kettle.md.
```

*Written* means on this disk, *saved* means in git on this computer (or only on the
disk, if the folder is in no git repository), and *sent* means that the server has it. `AGENTWARE_KB_AUTOCOMMIT=0` and `AGENTWARE_KB_PUSH=0` switch the
two halves off. The exit code is 0, or 1 if your text was saved but laid aside, or 125
if nothing was written. If memfor itself fails, the note is written all the same, the
command keeps its exit code, and the trace goes to `logs/memfor-errors.log`.

### The rare case: two people change the same line

The server's line stands, all your other lines are merged, and your whole text lies
aside. The answer names the place and the line to type (see *What lies aside*). No mark
of a clash ever gets into a note, and no agent is asked to merge anything.

What was saved once goes along, also if you change it. To send only the last state:
`agentware kb-git push --as-one`. All that waits then goes out as one commit with the
last texts; if anything that waits has other text here than in git, it stops and names
it. If a password was already sent, change the password: it stays in the history.

`kb-git push` sends what is in git here. A note that you have changed by hand and not
saved is not in git yet; `kb-git commit` saves it.

### On which branch a memory is kept

A memory is kept on one branch. `kb-git branch` names it, with the address where it
goes. `kb-git branch NAME` notes another one, only when a person types it in a terminal:
whoever sets it wrongly hides the notes of a whole team from the others.

What you write while another branch is open stays in its file and waits. It goes into git
at the next save on the branch of the memory. A `kb-git branch NAME` is needed once if

- git does not show which branch is meant, for example because several branches of the
  clone follow a server;
- the memory has a new place. Change it in git first, for a fork or a new server with
  `git remote set-url origin ADDRESS`, then type `kb-git branch NAME`. Until then nothing
  goes out, so that no note lands on a server that nobody has chosen;
- the main branch on the server has another name now. The answer then names the two lines
  to type.

A new server that is still empty is not filled by itself, for somebody may have emptied
it. If it is yours, type `git push -u origin NAME` once.

### Which files go, and which stay here

| File | What happens |
|---|---|
| New, in a folder that memfor makes (`work/`, `learnings/`, `projects/` and so on) | It goes by itself |
| New, anywhere else in the folder of your team | It stays here and is named. `git add FILE` is your yes |
| Ignored by git and not in git yet, or in `logs/` | It stays here. A file that git has already goes on being sent, also if you ignore it now: see below |
| Working files of editors (`.swp`, `~` and so on) | They never go |
| Larger than 256 KiB, or a type that stays out (archives, films, PDF, `.har`, `.trace`) | It stays here and is named |
| A name that Windows or Linux cannot hold: `a:b.md`, `aux.md`, a dot or a space at the end, a name that is not UTF-8 | It stays here and is named. Give it another name |
| Two names that differ only in capital letters | Only one of them goes. The other is named, or lies aside. Give it another name |
| A new line in it looks like a key | The file stays out of git, all others go |
| A new line in it may hold a password | It goes, and the line is named once |

**Keys.** memfor knows the usual forms: private keys, and the tokens of AWS, GitHub,
OpenAI, Anthropic, Slack, Google, Stripe and npm. It does not know every form. A key of
another company, one that is broken over two lines, and every plain password go into git,
some of them with a warning. A colleague's note is not looked at, nor what you commit and
push with git alone. So keep keys out of notes. To show an example of one, write it in two
parts, like `"npm_" + "abc…"`.

**A file that others must not see.** Type `git rm --cached FILE` and put its name into the
`.gitignore` in the folder of your team, `teams/NAME/.gitignore`. The next save does the
rest: the file leaves git for everybody, also the folders of all other computers, and
stays in yours. What was sent before stays in the history. Do not use the `.gitignore` at
the top of the repository for this, unless you commit it yourself: it belongs to no team,
so memfor does not send it. As long as the others do not have that line, the file comes
back for everybody as soon as one of them has changed it.

**A file that holds up the news of the others.** If a colleague has changed a file and
yours holds text that is not saved, the news wait, and each save names the file. Mostly
the next save ends this. It does not end by itself if the file cannot go into git, because
it is too large or refused: put it right, or move it out of the memory. The same for a file
of no team, like the `README.md` at the top: commit it yourself, or move your text away.

### Deleting the notes of a team, and bringing them back

If all notes of a team are gone from the folder at once, memfor takes it for a mistake.
They stay for the others, and the answer has two lines: `kb-git pull` brings them back
here, and `git commit -m "old notes deleted" -- teams/ops` says that they are meant to go.
After that commit the next save deletes them for everybody. To bring them back later, take
that commit back with `git revert COMMIT` and type `kb-git push`.

### If a rebase, a merge or another branch is open

Notes stay in their files and wait; nothing is committed into your open work. Give a rebase
up with care: `git rebase --abort` throws away what was written into known notes since it
began. memfor keeps a copy of such text below `~/.memfor/private/`, and `kb-git aside`
lists and clears it (see *What lies aside*).

While memfor saves it holds git's own lock for a moment. A git command that you type just
then answers with `index.lock: File exists`. Type it once more, and do not delete that file
by hand: while memfor saves, this takes the protection away, and what your git command has
just done can be undone by the save.

### Your git hooks and signatures

The hooks of the memory's own clone run for your notes. Hooks and signing from your
settings for all repositories do not, because a key that asks for a password would stop
every save. `git config memfor.hooks true` in the folder of the memory lets all of them
run, `false` none.

### A memory inside a larger repository

If the repository also holds something else, for example code, memfor commits the notes on
the open branch and neither fetches nor sends: it cannot do that without deciding about
your other work. `kb-git pull` and `push` say so too. The notes are commits like all others
there, so they go out with your own next `git push` of the code. The way out is a repository
of its own for the memory.

The same holds for a memory of one person that somebody has made at the top of an older folder,
a code project or a collection of files: memfor commits only its own folders there and sends
nothing. If all of it is to go to everybody with the notes, type `kb-git branch NAME` once with
the name of the open branch. A shallow clone, which does not show how the folder began, asks too.

### Per-user provenance contract (team mode)

In team mode, every KB artifact carries an **author** handle for attribution:

- **Resolution**: `AGENTWARE_USER_HANDLE` env → `~/.agentware/config.env` →
  `_operator_handle(kdir)` (power-user fallback). The per-machine config is
  authoritative and never committed to the KB repo.
- **Writers that stamp `author`**: `learn`, `decide`, `index add` (frontmatter
  backfill), `plan new`/`add-task`, profiles, system-profile entries. Each has an
  `--author` override; without it, the config-level handle is used.
- **Author is RECORD-ONLY attribution**: it answers "who wrote this?" for audit
  and provenance. It has **zero effect on retrieval**: the ranking formula is
  `final = bm25_relevance × acr(entry, as_of)` where `acr = source_weight ×
  freshness`. `source_weight` depends on `source` (user/agent/imported), NOT on
  `author`. Two members running the SAME query against the SAME KB state get
  **byte-identical results** regardless of their handle.
- **EXECUTOR ≠ AUTHOR**: A plan's `author` is provenance metadata (who designed
  it). The EXECUTOR is resolved at runtime from the per-machine config and
  determines which profile overlay is injected. The LLM is told explicitly that
  author is provenance only and must never adopt the author's identity/paths.

### Several teams in one repository (org mode)

One shared knowledge base suits one team. When several teams share a repository,
give each its own folder:

```text
<org-repo>/
  teams/registry.json     who belongs to which team
  teams/platform/         a full knowledge base, written by platform only
  teams/payments/         a full knowledge base, written by payments only
  shared/                 org-wide knowledge, written by named curators only
  shared/OWNERS.md        the list of curators
```

It is self-hosted and experimental: a git repository you control, and no service.
Nothing changes for a single-operator install, because every rule here is off until
`AGENTWARE_ORG_ROOT` is set.

**Set up the first team.** Clone an empty private repository, then:

```bash
scripts/agentware config --set-org-root ~/org-kb   # the clone
scripts/agentware config --unset-knowledge-dir     # a personal knowledge dir would win over the team
scripts/agentware team create platform             # makes teams/platform/, adds you, saves and sends it
```

The name of a new team has only `a`-`z`, digits and `-`, begins with a letter and has at
most 40 characters. If a colleague has just made a team of this name, the command says
who, and makes nothing.

**Join a team.** Each teammate clones the same repository, then:

```bash
scripts/agentware config --set-org-root ~/org-kb
scripts/agentware config --unset-knowledge-dir
scripts/agentware team list
scripts/agentware team register platform
```

`team create` and `team register` commit and send the team folder and the member list
`teams/registry.json` by themselves, also as the first commit of a new repository. Both
write the id of the team into `teams/platform/.team-id`. There is no command that gives a
team another name. If you have copied a team folder, give the copy an id of its own:
`scripts/agentware team register COPY --new-id`. The team becomes the default of this
computer only if it has none yet. The first agent session in a team folder runs onboarding; when it
asks where the knowledge base lives, give it the team folder that
`scripts/agentware config --knowledge-dir-only` prints.

**A wrong name makes nothing.** If your settings name a team or a folder that is not
there, no hook writes a log, and every command that needs a memory ends with exit code
125, the teams that are there, and the line to type. `kb-git pull` still works: your
clone may be older than the team.

After that, `learn`, `recall` and the loop work as usual, inside the team folder:

| What you get | How it works |
|---|---|
| Provenance | Every entry records its `author`, `origin` and `team` |
| Teams keep to their own folder | `kb-git commit` skips any path outside the caller's team, and says so |
| Curated shared space | Writing to `shared/` needs `--to-shared` and a handle listed in `shared/OWNERS.md` |
| A check on the whole repository | `scripts/agentware org lint`. Only mistakes of your own team, in `shared/` or in the member list end with exit code 1; those of other teams are warnings |
| Loop outcomes across teams | `scripts/agentware fleet issues` and `fleet impact` |

**Shared knowledge.** A curator writes it by pointing one command at the folder,
then commits it by hand. Anyone can recall from it the same way, with `--scope shared`:

```bash
AGENTWARE_KNOWLEDGE_DIR=~/org-kb/shared scripts/agentware learn --to-shared \
  --topic code-review --summary "Two reviewers on payments code" \
  --tags review --content "Payments code needs two reviewers."

AGENTWARE_KNOWLEDGE_DIR=~/org-kb/shared scripts/agentware recall --scope shared "payments review"
```

**Limits today**

- `recall` searches one folder at a time. Run from a team folder, `--include-shared`,
  `--scope shared` and `--team <other>` are accepted but find nothing in the other
  folders, because each folder has its own index.
- The write rules prevent mistakes; they are not access control. Handles are
  self-declared, and anyone who can push to the repository can change any file. Use
  your git host's permissions and reviews to enforce them.
- Synced content is not signed yet, so share a repository only with people you trust.

---

## Recall, benchmarking & metrics (deterministic — you own the numbers)

`query`/`audit` find entries by **exact** tag, id, or category. On top of that,
agentware ships a deterministic, **stdlib-only** retrieval + measurement spine.
Every command below is **read-only** over your knowledge base (it never writes
`index.json` or any entry — the toolkit's `learn`/`index add` stay the sole
writers), and every ranking is reproducible: identical inputs produce
byte-identical output. In the **default mode (Mode A)** there is **no LLM, no
embedding model, and no network** in any of it. An **opt-in** local-semantic mode
(Mode B) adds a LOCAL embedding model you install yourself — still **no LLM in the
retrieval path and no remote API** (see *Retrieval modes* below). Mode A stays the
default and is never affected by Mode B.

### `recall` — ranked relevance retrieval

```bash
scripts/agentware recall "<free-text query>" \
  [--top-k 5] [--token-budget 1500] [--category learnings] [--format text|json] \
  [--strategy bm25|bm25+acr] [--acr] [--as-of YYYY-MM-DD]
```

`recall` ranks every entry (built from its title + summary + tags + file body)
with a hand-rolled **BM25** scorer (`k1=1.5`, `b=0.75`) over a fixed tokenizer
(lowercase, split on non-alphanumeric, no stemming), then trims the result so the
cumulative estimated context (≈ chars/4) stays under `--token-budget`. Ordering is
deterministic: score desc → `created` desc → `id` asc. This is what the execution
agent runs at task start (`R-CTX-05`) to inject a **small, focused** set instead of
dumping all of `MAIN.md` — it reduces context cost, it never increases it. Use
`--format json` for a stable machine-readable schema (`id`, `path`, `score`,
`summary`, `estimated_tokens`, `strategy`, `as_of`).

`--strategy` chooses the ranker: `bm25` is the plain keyword baseline; `bm25+acr`
layers the **ACR provenance + freshness prior** over it (see *ACR re-ranking* below).
`--acr` is shorthand for `--strategy bm25+acr`. When you pass neither, bare `recall`
inherits the **gated default**: `bm25+acr` iff the most recent recorded ACR win gate
passed, else plain `bm25` — so agents get the better ranker for free the moment it
earns it, with zero steering edits. `--as-of YYYY-MM-DD` pins the date ACR uses for
freshness decay (default: today); pin it for byte-identical reproducible runs.

### `eval` — measure recall quality against a gold set

```bash
scripts/agentware eval [--strategy tag|bm25|bm25+acr] [--top-k 5] \
  [--gold <path>] [--ablate] [--baseline tag|bm25|bm25+acr] [--treatment tag|bm25|bm25+acr] \
  [--record] [--gate] [--tolerance 0.02] [--as-of YYYY-MM-DD] \
  [--acr-gate] [--acr-margin 0.01] [--acr-alpha 0.05] [--format text|json]
```

`eval` scores a retrieval strategy against an operator-owned gold set
(`<knowledge-dir>/benchmarks/recall-gold.json`, a list of
`{ "query": …, "expected_ids": [ … ] }`) and reports **Recall@k**, **precision@k**,
**nDCG@k**, **MRR**, mean/p50 **latency**, and the **context-token footprint** the
returned set injects. `--strategy tag` scores the legacy exact-tag path (the
untouched-agentware baseline); `--strategy bm25` scores `recall`; `--strategy
bm25+acr` scores the ACR-re-ranked path.

- `--ablate` runs the same gold set through **both** `--baseline` and `--treatment`
  strategies and prints the per-metric lift. Defaults are `tag` vs `bm25` (the proof
  BM25 beats tag-only); pass `--baseline bm25 --treatment bm25+acr` to measure the
  ACR lift over plain BM25.
- `--as-of YYYY-MM-DD` pins the date ACR uses for freshness decay (default: today).
  **Pin it for reproducible benchmarks** — the same gold set + same `as_of` yields
  byte-identical numbers.
- `--record` appends one **immutable, commit-SHA + UTC-date-stamped** row (with a
  0–100 composite reliability score) to `<knowledge-dir>/benchmarks/history.jsonl`.
  The ledger is strictly **append-only**: rows are never edited or deleted.
- `--gate [--tolerance T]` compares this run to the best prior comparable row and
  **exits non-zero** if any headline metric (or the reliability score) regresses
  beyond tolerance; it implies `--record`, and seeds + passes on the first run.
- `--acr-gate` runs the bm25-vs-bm25+acr ablation at `--as-of` and applies the
  deterministic **5-part ACR win gate** (see below); it **exits non-zero on FAIL**
  and is distinct from `--gate`. `--acr-margin` (default `0.01`) tunes the primary
  nDCG-lift threshold and `--acr-alpha` (default `0.05`; table supports `0.05`,
  `0.01`) the paired-t significance level. Add `--record` to log the decision +
  evidence and auto-flip the `recall` default on a PASS.

### ACR re-ranking — provenance + freshness prior (benchmark-gated default)

`bm25+acr` layers a gentle, deterministic **ACR** (Authority · Confidence ·
Recency) prior over the BM25 score so trusted, fresher entries get a nudge —
**without** overriding relevance and **without** breaking reproducibility.

- **Formula.** `acr(entry, as_of) = source_weight(entry.source) × freshness(entry.last_verified, as_of)`.
  `source_weight` is a provenance prior (`user=1.0`, `agent=0.9`, `imported=0.8`;
  unknown/missing → `0.9`). `freshness = max(FLOOR, 0.5 ** (age_days / H))` with
  half-life `H=90` days and `FLOOR=0.85`, where `age_days = as_of − last_verified`
  (clamped ≥ 0; `last_verified` falls back to `created`). All constants are tunable.
- **Blend.** `final = bm25_relevance × acr`. The blend is **relevance-dominant** and
  multiplicative: a near-zero BM25 entry stays near-zero, so ACR only **reorders
  within the set BM25 already surfaced** — it never injects a zero-relevance entry.
- **The `as_of` determinism contract.** Decay needs a "now", but a wall-clock would
  break byte-identical output. So `as_of` is an **explicit parameter** of `recall`
  and `eval` (default = today; **pin it** in tests/benchmarks). ACR is then a pure
  stdlib function of `(last_verified, as_of)` — no hidden clock, no LLM, no network.
  At a fixed `as_of`, `recall --strategy bm25+acr` is **byte-identical across runs**.
  Date-awareness (ranking shifts as entries age) is an intended feature, not a
  regression — the input is explicit, so reproducibility is preserved.
- **The win gate (`eval --acr-gate`) decides the default.** ACR becomes the default
  **only if** it wins a rigorous gate; **all five** parts must hold:
  1. **Primary** — mean `nDCG@k(bm25+acr) − nDCG@k(bm25) ≥ MARGIN` (default `+0.01`).
  2. **Significant** — a stdlib **paired t-test** on per-query nDCG deltas
     (`df = n−1`, `|t| ≥ t_crit(α)` from a critical-value table; no scipy, no bootstrap).
  3. **Win-rate** — queries improved > queries regressed (descriptive sign check).
  4. **No-harm guardrails** — `Recall@k` and `MRR` not worse (within ε), p50 latency
     within budget, and determinism holds (byte-identical at fixed `as_of`).
  5. **Age-stratified no-regression** — split the gold set by whether the correct
     answer is a RECENT vs OLD entry; ACR must **not** regress nDCG on the
     **OLD-answer** stratum (so it can't "win" merely by boosting recent entries).
- **Ledger-driven auto-flip.** `eval --acr-gate --record` writes one immutable
  `mode="acr-gate"` row (full decision + both strategies' numbers, t-stat,
  per-stratum) to `history.jsonl` and regenerates `SCORECARD.md`. Bare `recall` then
  derives its default by reading the **most recent** acr-gate row: PASS → `bm25+acr`,
  FAIL → `bm25`. There is no config flag to drift — one append-only source of truth.
  Plain `--strategy bm25` always stays reachable for baselining / eval reproducibility.

> On a provenance/freshness-**homogeneous** KB (e.g. mostly recent, agent-authored
> entries) ACR is a near-constant multiplier, so the gate honestly **FAILs** and the
> default stays `bm25` — the flip earns its way in only when ACR delivers measurable
> lift. The reorder + flip behaviour is proven on diverse synthetic fixtures in
> `tests/unit/retrieval/test_recall.py` and `tests/unit/retrieval/test_acr_gate.py`.

### Retrieval modes — A (deterministic, default) / B (local semantic, opt-in)

agentware ships **two** retrieval modes. You pick one at onboarding (or switch any
time); the choice is a product decision, not a quality compromise — Mode A is a
genuinely strong, top-competitive baseline (see the numbers below), and Mode B
trades zero-install portability for extra paraphrase recall.

| | **Mode A — Pure Deterministic** (default) | **Mode B — Local Semantic** (opt-in) |
|---|---|---|
| Ranker | BM25 (+ ACR), pure stdlib | BM25 **+** a LOCAL embedding model, fused by **RRF** (`bm25+embed`) |
| Install | **Zero** — works with nothing installed | You install a LOCAL embedding model yourself |
| Reproducibility | **Byte-identical forever** | Reproducible given the **pinned model id + derived vector cache** |
| LLM in retrieval | **None** | **None** (an embedding model is not an LLM; no generation, no prompts) |
| Network | **None** | **None at query time** — LOCAL model only, no remote API |
| Best for | Max auditability, portability, determinism | Max accuracy / paraphrase recall |

- **Picking / switching.** Onboarding asks once. To change later, use the
  **SETTINGS_AW** aliases: `scripts/agentware config --set-retrieval bm25|semantic`
  (or the equivalent `--set-mode deterministic|semantic`). It persists to
  `~/.agentware/config.env`; the `AGENTWARE_RETRIEVAL_MODE` env var overrides
  per-run. Inspect the resolved state with `scripts/agentware config --format json`
  (`retrieval_mode` = what you chose, `effective_retrieval_mode` = what actually
  runs) or the bare `scripts/agentware config --retrieval-mode-only` for shell use.
  The switch takes effect on the **next** recall/eval (config is read per-run — no
  daemon, no restart).
- **The local embedder is a REGISTERED extension point, LAZILY imported.** Mode B
  reads `AGENTWARE_EMBEDDER_BACKEND`, which takes a **registered name** —
  `fastembed` or `ollama` — or, still, a dotted module / path to one. Two backends
  ship: the default real backend `scripts/agentware_embedder_fastembed.py` (pinned
  **`fastembed==0.8.0`**, ONNX / no PyTorch, default model
  `BAAI/bge-small-en-v1.5`, opt up to `BAAI/bge-base-en-v1.5`) and a reference
  `scripts/agentware_embedder_ollama.py` (talks to a LOCAL Ollama serving e.g.
  `nomic-embed-text`). The module is imported **only** when Mode B is active, so
  Mode A carries **zero** import cost and never depends on anything being
  installed.
- **The embedder contract is declared and validated in one place** —
  `scripts/agentware_lib/core/embedderapi.py`. A backend module exposes
  `get_embedder(model=None) -> Embedder` and the Embedder exposes
  `embed(texts) -> list[list[float]]`; `dim` is optional. **Absence is silent,
  breakage is loud**: with nothing installed you get Mode A and no noise, but a
  backend you *did* configure which fails the protocol is named on stderr
  (`embedder backend 'x' does not satisfy the embedder protocol: missing embed`)
  and repeated in the mode-fallback notice — so "I turned on semantic retrieval
  and got BM25" always comes with a reason.
- **The determinism contract (A unconditional / B within-machine, honestly stated).**
  Mode A is byte-identical for all time — same inputs, same bytes, no exceptions.
  Mode B is deterministic **GIVEN a pinned model id + cached vectors ON A GIVEN
  MACHINE**: the backend rounds every component to a fixed precision and RRF fuses on
  **integer ranks**, so residual float jitter can never reorder results, and
  delete+rebuild yields a byte-identical vector cache file on that machine. We do NOT
  claim Mode B is unconditionally cross-machine deterministic: ONNX float math can
  differ across CPUs/architectures, so the vector cache + the recorded benchmark
  numbers are **reproduced per-machine** (the pinned model id + `VECTOR_CACHE_VERSION`
  are recorded so a mismatch invalidates the cache rather than silently mixing). The
  vector cache is a **derived, gitignored, regenerable** artifact written **only** by
  `index rebuild` (INV-2) — never a hand-edited source of truth; change the model and
  you must rebuild it.
- **Honest fallback (Mode B never crashes).** If you configure `semantic` but **no
  local model is reachable**, the effective mode degrades to **Mode A** and a notice
  is printed to **stderr** — `retrieval_mode=semantic requested but no local
  embedding model is available; falling back to deterministic (Mode A / BM25).
  Install a local model and rebuild the vector cache to enable semantic retrieval.`
  Stdout/JSON stays Mode-A byte-identical, so capture pipelines are unaffected.
- **No new HARD dependency.** Nothing about Mode B is required to use agentware; it
  is strictly additive and off the Mode-A path.

### SETTINGS_AW — the single, extensible settings layer

All retrieval-strategy choices live in **one** config-backed store —
`~/.agentware/config.env` — that `recall`/`eval` consult per-run. This is the
**single source of truth** for the retrieval choice (and the slot for future
flags). Every key resolves **env → `config.env` → default**:

| Key | Setter | Reader | Default | Meaning |
|---|---|---|---|---|
| `AGENTWARE_RETRIEVAL_MODE` | `config --set-retrieval bm25\|semantic` (alias of `--set-mode deterministic\|semantic`) | `config --retrieval-mode-only` (effective) | `deterministic` (Mode A) | Which retrieval mode runs |
| `AGENTWARE_EMBEDDER_BACKEND` | `config --set-embedder <name\|dotted-name\|path>` | `config --embedder-only` | _unset_ (no semantic backend) | The LOCAL embedder backend: a registered name (`fastembed`, `ollama`), a dotted module or a path |
| `AGENTWARE_EMBED_MODEL` | `config --set-embed-model <id>` | `config --embed-model-only` | `nomic-embed-text` | The embedding model id passed to the backend |
| `AGENTWARE_DREAM` | `config --set-dream on\|off` | `config --dream-only` | `off` (opt-in) | Enable the unattended `dream` maintenance cycle |
| `AGENTWARE_DREAM_SCHEDULE` | `config --set-dream-schedule HH:MM\|<cron>` | `config --dream-schedule-only` | _unset_ | Nightly run time the scheduler installs |
| `AGENTWARE_DREAM_MAX_RUNTIME` | `config --set-dream-max-runtime <N\|Ns\|Nm\|Nh\|off>` | `config --dream-max-runtime-only` | `1800` (30m) | Best-effort wall-clock cap; a cycle that exceeds it stops remaining steps, records a PARTIAL cycle, and exits non-zero (`off`/`0` = disabled) |
| `AGENTWARE_KB_PUSH` | `config --set-push on\|off` | `config --kb-push-only` | `1` (on) | Gate the push step independently of commit; `0` = commit locally without pushing (team KB: peers don't see until you push) |

- **Resolution order** for every key: the environment variable wins (per-run
  override), then `~/.agentware/config.env` (the persisted choice), then the
  documented default. Invalid setter tokens exit non-zero and never corrupt the
  store. `config --format json` surfaces every key (`retrieval_mode`,
  `effective_retrieval_mode`, `embedder_backend`, `embed_model`,
  `semantic_embedder_available`).
- **Effect timing.** A change takes effect on the **next** recall/eval — config is
  read per-run; setters reset the lazy embedder cache so a backend/model switch is
  picked up immediately. No daemon, no restart.
- **Extensibility contract.** A future feature flag slots into the SAME store via
  the identical get/set pattern: add a `*_KEY` constant + a strict parse helper, a
  `--set-<flag>` / `--<flag>-only` pair in `cmd_config` mirroring
  `_set_config_value`, and surface it in `config --format json`. No new storage, no
  new file — SETTINGS_AW is the one place settings live.

### Per-phase runtime routing — the hybrid local-executor profile

The same SETTINGS_AW store also carries **per-phase** runtime selection, so the
loop can run each phase (pre / main / post) on a different runtime + model. The
headline use is the **hybrid profile**: keep *plan* and *assess* on cloud Claude
and run *execute* on a **local model** (`gpt-oss-20b` via LM Studio + Codex).

| Key (each phase) | Setter | Reader | Default | Meaning |
|---|---|---|---|---|
| `AGENTWARE_{PRE,MAIN,POST}_CLI` | `config --set-<phase>-cli claude\|codex` | `config --<phase>-cli-only` | global `AGENTWARE_CLI` → `claude` | Runtime for that phase |
| `AGENTWARE_{PRE,MAIN,POST}_MODEL` | `config --set-<phase>-model <id>` | `config --<phase>-model-only` | global `AGENTWARE_MODEL` → _unset_ | Model id for that phase |
| `AGENTWARE_{PRE,MAIN,POST}_LOCAL` | `config --set-<phase>-local lmstudio\|ollama` | `config --<phase>-local-only` | _unset_ | Local provider (appends `--oss --local-provider <p>` to the codex spawn) |

- **Resolution** mirrors the rest of SETTINGS_AW — phase env → phase `config.env`
  → global (`AGENTWARE_CLI`/`AGENTWARE_MODEL`) → default — except `LOCAL`, which is
  inherently per-phase (no global fallback). **No per-phase keys ⇒ byte-identical
  all-cloud.** Routing is **resolved once at run start and immutable mid-loop**;
  invalid setter tokens exit 2 and never corrupt the store. `config --format json`
  surfaces a `phase_routing` object (`{pre,main,post}×{cli,model,local}`).
- **Enable the hybrid profile** (effective next run):
  `config --set-main-cli codex && config --set-main-local lmstudio &&
  config --set-main-model gpt-oss-20b` (pre+post left unset → cloud).
- **Safety net** for a weak local executor: a no-progress circuit breaker prints
  `AW_NOPROGRESS_ABORT` and aborts cleanly after `AGENTWARE_NOPROGRESS_LIMIT`
  (default 3) stalled main iterations; opt-in `AGENTWARE_MAIN_FALLBACK=claude`
  retries a stalled iteration on cloud; pre+post stay cloud; revert with
  `config --set-main-cli claude`.
- **Per-run model flags, per-task tags, and escalation:** pass `--pre-model`,
  `--main-model`, or `--post-model` for a single run, tag open tasks directly
  after their number (`- ⬜ **1** [model: haiku] ...`), and add
  `--fallback-model M --escalate-after N` (default `2`, capped by
  `AGENTWARE_NOPROGRESS_LIMIT`) to escalate an incomplete open task to `M` after
  `N` iterations (resolving CLI + provider together, while passing unrecognised
  runtime model IDs through unchanged and letting `--main-model` override plan
  tags). See [docs/loop.md](loop.md#per-phase-routing--the-hybrid-local-executor-profile).
- **One-time LM Studio PRE-FLIGHT**, **benchmark KB-isolation** (sandbox KB at
  `$HOME/.agentware-bench-sandbox`, never `init`/onboarding, env passed per-command
  only), the **cost/billing-safety invariant** (subscription-only, no API key, no
  spend cap), and the **verified 24 GB pitfalls** are all documented in
  [docs/loop.md → Per-phase routing & the hybrid local-executor profile](loop.md#per-phase-routing--the-hybrid-local-executor-profile).

### Dream mode — unattended, idle-gated KB maintenance (opt-in)

agentware's **interactive** path is flat as the KB grows: recall is ranked +
token-budgeted, so a query is O(query-terms), not O(corpus). The only work that
scales with size is **maintenance** (re-index/re-cache, PII redact, reliability
eval, staleness detection, git backup). **Dream mode** moves all of that OFF the
hot path into a scheduled, idle-gated, **deterministic** background cycle so the
KB stays fresh/compacted/backed-up and you never feel the cost.

> **Dream is KB-maintenance only — NOT the package-update channel.** An unsigned
> tip-of-main package auto-pull (old dream "step 0") was **retired** for
> supply-chain hardening. agentware **code/skill** updates now arrive exclusively
> via the verified signed-tag **self-update** on the shared tick (next section) —
> the ONLY code path that advances the package tree. Dream never mutates the
> package, so it can never race or brick the updater.

**Phase 1 is strictly deterministic + sanctioned-mutation-only — no LLM, no
destructive deletes/merges, no auto-promotion.** It runs one cycle in fixed
order, each step idempotent and individually skippable:

| Step | What it does | Mutation |
|---|---|---|
| **1** kb pull | bring the news of the others, as `kb-git pull` does; sends nothing. A text that loses a clash lies aside and is named in the journal | the memory's folder, through the saver |
| **2** health-gate | check settings, profile, schedule and structure; fill in a missing setting, a stale schedule, a new template | settings with a default, never which memory is meant |
| **a** index rebuild | regenerate index.json + rosters + FEATURES + BM25 cache | derived caches (sole writer) |
| **b** bench redact | scrub `gold_path` PII from the benchmark ledger | ledger `gold_path` only |
| **c** audit `--with-tests` | full health check (incl. unittest + gate) | none (read-only) |
| **d** eval `--record` | append ONE reliability row, then redact it | one append-only ledger row |
| **e** detect & report | `audit --stale` + worklog scan → writes an actionable `logs/dream-report-latest.md` | **none** — REPORTS only |
| **f** kb-git commit | nightly backup (+ optional push), gated on autocommit; push separately gated on `AGENTWARE_KB_PUSH` | one KB commit |

Steps **1**, **a** and **f** wait while you have a rebase or a merge open in the memory:
they are skipped, and the journal says why. The night never ends your open work. If the
server cannot be reached, step 1 is skipped and step f says that nothing was sent.

```bash
scripts/agentware dream --dry-run            # show the ordered plan; mutate nothing
scripts/agentware dream --steps a,b          # run a subset
scripts/agentware dream --force              # bypass the idle-gate (lock still honored)
scripts/agentware dream                      # one full cycle (idle-gated)
```

- **Default OFF / opt-in.** Nothing runs until you enable it:
  `config --set-dream on`.
- **All your memories.** After `memfor setup`, `dream` and `tick` go to each of your teams,
  one after the other, and to a memory of the old kind. One that cannot be opened is named
  and stops no other. In a chat, or with `--team NAME` right behind `agentware`, they stay
  with that one team. They also work beside an open chat.
- **Idle-gate.** The cycle **skips with a logged reason** when an agentware loop
  session is active or system load is high, and runs at low priority (`nice`) so
  it never competes with interactive work. `--force` bypasses the idle-gate for a
  manual run; a single-writer lockfile (under the gitignored `.cache/`) is always
  honored so two dreams never overlap.
- **Idempotent.** Two dreams over an unchanged KB are a no-op beyond a journal
  entry + one reliability row (index rebuild is byte-stable; redact no-ops on a
  clean ledger).
- **Journal + observability.** Each cycle appends a deterministic entry to
  `logs/dream-journal.md` (machine-local, gitignored) and emits one `dream` event
  to `logs/metrics.jsonl`. Both are **enriched with failure detail**: step c
  carries `tests_ran`, `tests_failed`, and the `failed_tests` names (parsed from
  the unittest `FAIL:`/`ERROR:` lines), and the metric event records per-step
  `failed_checks` + `failed_tests` — so "which tests failed?" is answerable the
  morning after with **zero re-runs**. A read-only `dream_health` audit check is
  **inert** when dream is OFF and **warns** when it is ON but the last cycle is
  stale **or did not finish clean** — it reports the last cycle's **age (hours)**
  and **outcome** (`ok` | `partial` | `fail`, parsed from `logs/metrics.jsonl`),
  and the dashboard's `dream_health` panel surfaces both.

**Observability artifacts (all machine-local + gitignored under `logs/`).** A
dream cycle is **self-explaining**: failures and the already-detected
duplicates/markers land on disk in actionable form so the morning-after answer
needs no re-derivation.

| Artifact | Written by | Granularity | Content |
|---|---|---|---|
| `logs/dream-journal.md` | every cycle | step | per-step status + duration, plus step c's `tests_ran`/`tests_failed`/`failed_tests` and a `triage_log` pointer; `timed_out` reason on a guard trip |
| `logs/metrics.jsonl` (`dream` event) | every cycle | step | per-step `status`/`duration_s` + `failed_checks`/`failed_tests`; top-level `timed_out`/`timeout_reason` on a trip — the source `dream_health` reads for age + outcome |
| `logs/dream-failures/<started>.log` | step c, on a **material** audit failure | full output | the COMPLETE captured audit + unittest stdout/stderr for that cycle — "which 5 of 791 failed?" answered verbatim, no re-run |
| `logs/dream-report-latest.md` | step e, every cycle | item | byte-stable enumeration of each **stale** entry (id, category, age), each **duplicate/conflict** pair (ids + jaccard + category), and every **unpromoted** worklog marker (`work/<feature>/worklog.md:<line>` + kind + text). **Report-only (INV-2)** — never promotes/merges/deletes; it just makes the existing counts self-serve |
| `logs/dream-scheduler.log` | the scheduler (launchd/cron) | raw stdout/stderr | see below |

- **Scheduler output is no longer discarded.** The installed launchd plist now
  sets `StandardOutPath` + `StandardErrorPath`, and the cron line **appends**
  (`>> <log> 2>&1`) instead of the old `>/dev/null 2>&1` — both point at
  `<knowledge-dir>/logs/dream-scheduler.log` (gitignored), whose dir is created on
  install (launchd will not create it itself). After `memfor setup` it is
  `~/.memfor/private/.night/dream-scheduler.log`, one file for all your memories, and no
  chat that is locked to one of several memories can read it. A scheduled run that fails is now
  fully recoverable from disk.
- **Best-effort max-runtime guard.** `AGENTWARE_DREAM_MAX_RUNTIME`
  (default 30m, `off` to disable) caps the cycle's wall-clock so a hung/runaway
  step cannot stack nightly. The guard is a **between-steps** check — it never
  interrupts a step already running (interrupting a sanctioned writer mid-`index
  rebuild`/git-commit risks a torn KB). On trip it stops the remaining steps,
  records a **PARTIAL** cycle + the trip reason to the journal + metric, and exits
  non-zero.
- **No external monitoring.** The only server that dream asks is the one of your
  memory (steps 1 and f), and only if it has one. There is **no** outbound-ping / dead-man's-switch
  integration (e.g. healthchecks.io) anywhere in the code — this was considered
  and **deliberately dropped** to preserve the no-new-dependency boundary
  (`R-DEP-01`). The **local** `dream_health` heartbeat (age + outcome) is the
  in-box signal; an operator who wants off-box alerting points **their own**
  monitor at the local artifacts (`logs/metrics.jsonl`, `logs/dream-failures/`).

**Install the nightly schedule (opt-in).** The portable artifact is the `dream`
command; the installer is a thin, fully non-interactive wrapper that writes ONLY
into your `HOME`:

```bash
scripts/agentware config --set-dream on
scripts/agentware config --set-dream-schedule 03:30   # or a 5-field cron expr
scripts/agentware dream --install-schedule            # launchd (macOS) / cron (else)
scripts/agentware dream --uninstall-schedule          # remove it (idempotent)
```

On macOS this writes a `LaunchAgent` plist to
`~/Library/LaunchAgents/com.agentware.dream.plist`; elsewhere it writes a crontab
fragment to `~/.agentware/dream.cron` and installs it. On Windows, where
memfor does not support scheduling yet, and on a Linux without a `crontab` command,
it refuses with exit code 2 and writes nothing. **Manual setup** on an
unsupported platform: schedule any task runner to invoke
`nice -n 10 <repo>/scripts/agentware dream` at your chosen time — the command is
self-contained and non-interactive. To disable entirely:
`config --set-dream off` then `dream --uninstall-schedule`.

**Making a dream cycle effective (research-informed).** Two bodies of practice
shaped this design:

- **Agent sleep-time consolidation.** The field treats agent downtime as compute:
  during idle time an agent consolidates insights, promotes recurring **episodic →
  semantic** memory, extracts reusable skills, dedups/merges, and reflects — so
  test-time needs less reasoning. agentware's `dream` is that idle window. Phase 1
  does the deterministic groundwork (re-index, redact, eval, **detect** duplicates
  + unpromoted markers) and now makes that detection **actionable** via
  `dream-report-latest.md`; the LLM-driven consolidation is Phase 2 (below). _(Letta
  — Sleep-time Compute, letta.com/blog/sleep-time-compute; "Memory for Autonomous
  LLM Agents", arxiv.org/html/2603.07670v1.)_
- **Scheduled-job observability.** Best practice for cron/launchd jobs = structured
  logs (job, run-id, duration, exit_code, **failing items**) + clean exit codes + a
  **heartbeat / dead-man's-switch** ("logs tell you what happened; a heartbeat tells
  you when a job *didn't* run") + a **timeout** so a job can't run forever. The
  artifacts above add the structured failure logs + stop discarding scheduler
  output; the max-runtime guard is the timeout; `dream_health` (age + outcome) is
  the **local** heartbeat. The off-box external monitor is intentionally left to the
  operator. _(CronBeacon — Cron Job Best Practices,
  cronbeacon.dev/guides/cron-job-best-practices.)_

> **Phase 2 (deferred, NOT in Phase 1):** all LLM-driven curation lives behind a
> future review queue — dedup-MERGE of duplicate learnings, re-summarize/compaction,
> skill extraction, and AUTO-PROMOTE (episodic→semantic) of
> `> LEARNED:`/`> DECISION:` markers. Phase 1 only REPORTS those (the
> `dream-report-latest.md` enumeration is the deterministic on-ramp to that
> curation).

### Self-update — the signed-tag package updater + shared tick (opt-in)

agentware updates itself through a **dedicated, hardened updater** that tracks a
**signed SemVer tag channel only** (`vX.Y.Z`) — never `@{upstream}`/tip-of-main.
Auto-pulled executable code is the primary supply-chain surface at scale, so the
updater **verifies before any pulled code executes** and **auto-rolls-back** on
failure — an update can fail but never strands the machine.

**How it applies (strict, non-reorderable).** `git fetch --tags` (read-only) →
verify the tag's SSH signature against the HOME-pinned publisher key → no-downgrade
(refuse a version ≤ last-applied) → record last-good BEFORE advancing → ff-only
apply the verified **concrete SHA** → assert `HEAD==SHA` → **smoke-test** →
(pass) `migrate --apply`. A smoke failure triggers a scoped, backward-only,
clean-tree-guarded `git reset --hard` to the recorded **last-good SHA** (the one
authorized R-GIT-02 exception), re-smokes to confirm restoration, and
**quarantines** the failed tag so it is not re-attempted. The client apply gate is
**smoke only**; `eval --record --gate` is a publisher pre-tag concern
(`gate release --full`), never re-run here.

**The shared 30-min tick.** A single sleep-proof scheduler (launchd
`StartInterval=1800` / cron `*/30`, a label distinct from dream, its own
`logs/tick-scheduler.log`) dispatches a job-agnostic registry. The updater is the
first job — it due-gates in-band (~6h since last check, wall-clock so a slept
machine self-corrects), holds a single-writer lock distinct from `dream.lock`, and
**defers while a loop session is active** so an apply never lands mid-loop. After
`memfor setup` it also waits for every open chat and run of any team, and so does a typed
`update`, which names what is open. As with
dream, the install needs launchd or `crontab`, so it refuses on Windows for now.

```bash
scripts/agentware config --set-updater on      # opt-in (default OFF; a runtime kill switch)
scripts/agentware tick --install-schedule      # install the shared tick
scripts/agentware update --check               # read-only: is a verified update available?
scripts/agentware update                       # apply now (manual; same lock as the tick)
scripts/agentware config --updater-only        # prints: on/off
scripts/agentware tick --uninstall-schedule    # remove the tick (or --set-updater off to just skip)
```

**HOME state + trust anchor (outside the tree the updater rewrites).**
`~/.agentware/update-state.json` holds `last_good_sha`, `last_applied_version`,
`last_check_ts`/`last_fetch_ts`, quarantined tags, and a `pending_apply`
crash-window marker (gitignored, 0600; symlink/wrong-owner/group-writable →
fail-closed). `~/.agentware/allowed_signers` is the pinned publisher key
(multi-key, honoring `valid-after`/`valid-before` for zero-downtime rotation).
Manage it with `scripts/agentware trust pin|list|rotate|verify`.

**Two safety layers around it.** (1) A loop **reverse-guard** refuses/defers a
loop start while an updater/tick apply is live (and self-heals a stale lock). (2)
An on-use **staleness pre-hook** (`update --staleness-check`) does a read-only tag
fetch + WARN when the last fetch is >24h old, non-blocking (exit 0 always) — so a
scheduler-OFF but active machine cannot stay stale. A `pkg_version` heartbeat + a
this-machine `audit` check report rollout status locally (the cross-machine fleet
sink is team-mode-deferred).

**Go-live.** Until the publisher cuts the first signed tag the updater **no-ops
fail-closed** (verifies-and-declines). Check readiness with
`scripts/agentware release preflight` (a hermetic sign→verify self-test with a
throwaway key). The publisher runbook — key custody, `tag.gpgsign`, cutting the
first `v2.0.0` after `gate release --full`, client pinning, rotation + revocation —
is `docs/release-signing.md`. **Freeze/withholding** (a mirror that hides a newer
signed security tag) is an accepted v1 residual; cross-machine peer-freshness
detection is deferred to team-mode.

### Benchmark methodology & numbers (LongMemEval)

The `eval --suite longmemeval` scorer is **strategy-agnostic** and reports the one
**directly-comparable** public number the agent-memory field uses: **Recall@5** on
**LongMemEval-S (cleaned)** — same metric, same dataset variant, same "no LLM in the
retrieval loop" rule. The protocol is **session-level** (the gold unit is the
evidence session), **k = 5**, with **abstention questions scored separately** from
answerable ones (never blended into the headline). Pin `--as-of` for byte-identical
reproduction.

| Mode | LongMemEval-S Recall@5 | Notes |
|---|---|---|
| **A (BM25, default)** | **0.9140** | 470 answerable, 30 abstention separated; per-category: single-session-assistant 1.000, etc. Own gold-set Recall@5 0.9554. |
| **B (local semantic)** | _pending_ | Requires an operator-installed LOCAL embedding model; the headline is recorded by the Phase 6/8 tuning + E2E run once a model is available. With no model, Mode B falls back to A (above). |

**Reproduce from scratch (anyone, no account or token needed).** The dataset is
not shipped (it is ~277 MB); it is fetched from Hugging Face pinned to an exact
commit + sha256, so the bytes you score are provably the bytes we scored.

```bash
# 1. Fetch the cleaned variant into your knowledge dir, pinned to an exact commit.
#    KDIR="$(scripts/agentware config --knowledge-dir-only)"
mkdir -p "$KDIR/benchmarks/longmemeval" && cd "$KDIR/benchmarks/longmemeval"
curl -sS -L -o longmemeval_s_cleaned.json \
  "https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_s_cleaned.json"

# 2. Verify the bytes (MUST match, or the comparison is not apples-to-apples).
shasum -a 256 longmemeval_s_cleaned.json
#   → d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442

# 3. Run the benchmark (pure stdlib — nothing else to install for Mode A).
cd -  # back to the agentware repo
scripts/agentware eval --suite longmemeval --strategy bm25 --top-k 5 --as-of 2026-06-25
#   → Recall@5 0.9140 · nDCG@5 0.8831 · MRR 0.9104 · 470 answerable · 30 abstention separate
```

The scorer is **deterministic and read-only**: no LLM, no network, no embeddings at
score time, and it re-scores a sample to assert byte-identical ordering
(`determinism_ok`). The 30 `_abs` abstention questions are excluded from the Recall
aggregate and reported separately (Recall@k is undefined for them). Add `--record`
to append the run to the append-only ledger (`benchmarks/history.jsonl`); commit
your working tree first so the row is pinned to a clean commit rather than a dirty
tree. The full provenance (both variants, pinned commits, sha256s, schema, category
counts) is regenerated as `benchmarks/longmemeval/DATASET.md` in your knowledge dir.

For context, agentmemory's published hybrid headline is **95.2% Recall@5** — so
Mode A's **91.4%** is already top-competitive with a pure-stdlib, zero-install,
byte-identical ranker. Mode B targets closing the remaining gap; its real number is
reported honestly when measured (never fabricated, never from a test stub).

### `bench scorecard` — human-readable trend

```bash
scripts/agentware bench scorecard
```

Regenerates `<knowledge-dir>/benchmarks/SCORECARD.md` from the ledger: a table of
commit · date · Recall@5 · nDCG@5 · MRR · p50 latency · token footprint ·
reliability, newest first, plus the latest ablation delta. The `.md` is a derived
**view**; `history.jsonl` is the source of truth.

### `audit --stale` — freshness & conflict flagging (advisory)

```bash
scripts/agentware audit --stale [--max-age-days 120]
```

Lists entries in volatile categories (`learnings`, `configurations`) whose
`last_verified` is older than the window, plus same-category near-duplicate/conflict
pairs (token-set Jaccard ≥ 0.6). It is **advisory only** — it reports, never deletes
or rewrites, and never flips the audit exit code.

### `metrics` — execution observability

```bash
scripts/agentware metrics [--session <sid> | --feature <name> | --since YYYY-MM-DD] \
  [--prices <file.json>] [--format text|json]
```

Parses your own session transcripts (`logs/sessions/<sid>/main.jsonl` plus
`subagents/*.jsonl`) into per-session + aggregate rows: turn count, wall time, token
usage (input / output / cache-creation / cache-read), estimated cost, tool-call counts
by tool, and subagent count. Read-only; tolerant of malformed or missing fields.

**What is counted.** A transcript writes one message of the model as several lines, one
for each part, and repeats the token usage on every line. The report counts each message
once: `turns` is the number of messages, and its tokens are added once. If a later line
of the same message has other numbers, the later ones count. Tool calls are read from
every line. A subagent has its own transcript, which is counted on its own and added to
its session. Transcripts in subfolders of `subagents/` are not read yet.

**What the cost is.** Tokens times the list price of the model, in dollars. The built-in
Claude prices were read on 29 December 2026 from
[Anthropic's price page](https://platform.claude.com/docs/en/about-claude/pricing). They
tell apart cache writes kept for five minutes and for one hour, and prompts above 100,000
tokens where a model charges more for them (Haiku 5.5). Fast mode and the prices for
US-only processing are left out, so such use costs more than the report says. It is an
estimate, not your bill; with a subscription you do not pay by token.

**Models without a price.** A model that is not in the price table still gets a cost: that
of an older version if its id matches one, otherwise the default row. `--format json`
names every such model in `aggregate.unpriced_models`; the list is empty if all have a
price of their own. The text report does not show it. An id that only adds a word to one
in the table, such as `gpt-5-nano`, takes that price and is not named.

**Your own prices.** `--prices <file.json>` takes dollars for a million tokens, keyed by
a part of the model id. If several keys match, the one that reaches furthest into the id
wins, then the longer one:

```json
{
  "claude-opus-5-6": {
    "input": 4, "output": 20,
    "cache_creation_input_tokens": 5,
    "cache_read_input_tokens": 0.2,
    "cache_creation_1h": 8
  }
}
```

- `cache_creation_input_tokens` is the price of a cache write for five minutes.
  `cache_creation_1h` is the one for an hour. It is optional: without it, all cache writes
  have the first price.
- `long_prompt` is optional too: an object with the same fields, for messages with more
  than 100,000 prompt tokens (input, cache writes and cache reads together).
- The file is laid over the built-in table, and your row wins: a row `claude-opus-4` also
  prices Opus 4.8, which is then named in `unpriced_models`, because the price is that of
  another version. A file with a row `default` replaces the built-in table completely.

**Which sessions are steps of the loop.** The first message of a session decides, and
nothing after it: it begins with one of the loop's own prompts, or with the marker
`AGENTWARE_STAGE=loop-pre`, `loop-main` or `loop-post`. Quoting either later on changes
nothing. The label is the field `stage` of a session, and `aggregate.phase_costs` adds up
the cost for each. The loop's review and merge steps are not part of these three and have
no loop label. Steps run with Codex have none either: their transcript does not hold the
prompt.

### Every package update is benchmarked

`scripts/agentware audit --with-tests` runs the full `unittest` suite **and** the
benchmark gate, so a package change cannot ship a beyond-tolerance regression
(`R-PKG-05` makes `eval --record --gate` a mandatory post-edit step). That is how
"reliability" stays a **recorded, trended number** rather than a claim.

> **v1 is BM25; embeddings are a future, pluggable boundary.** Ranking is
> deterministic BM25 by deliberate design — it protects the non-hallucinated,
> reproducible, git-versioned memory that is agentware's edge. A vector/embedding
> or graph backend, if ever added, stays **optional and pluggable behind the same
> `recall` interface**, with the deterministic stdlib path remaining the default;
> the package never hard-requires a model or network service.

---

## The audit log (never lose a prompt or a session)

A session that was opened with `memfor` logs outside of the memory, into the private
files of its team: `~/.memfor/private/<team id>/logs/`, which only you can open. Every
other session logs into `<knowledge-dir>/logs/`, as before. The reports (`metrics`, the
dashboard, …) read both. Below, `logs/` means the one or the other, and
`scripts/aw-knowledge-dir logs` prints it in its second line.

Five hooks record everything to your dir, timestamped. Two are **boundary**
captures (they fire at lifecycle edges and write the lossless record), one is a
**streaming** capture (it fires after every tool call and writes the live view):

| Hook | Fires when | Writes |
|---|---|---|
| `UserPromptSubmit` (`log-prompt.sh`) | a prompt is submitted | `logs/prompts.log` |
| `PostToolUse` (`log-tool.sh`) | **after every single tool call** (live) | `sessions/<sid>/live.{md,jsonl}` |
| `SubagentStop` (`log-subagent.sh`) | a subagent finishes | `sessions/<sid>/subagents/<agent-id>.{jsonl,md}` |
| `Stop` (`log-stop.sh`) | an assistant turn finishes | `sessions/<sid>/main.{jsonl,md}` + `full.md` |
| `SessionStart` (`session-start.sh`) | a session starts | injects your `MAIN.md` context |

- `logs/prompts.log` — **every prompt you submit**, appended immediately, so you
  never lose something you typed.
- `logs/sessions/<session-id>/` — one folder per session:
  - `live.md` / `live.jsonl` — the **streaming view**: one line appended **per
    tool call, as it happens** (so you can `tail -f` a run in real time, before
    the turn ends). `live.md` is human-readable
    (`[ts] 🔧 <tool> <input summary> → ok|ERR`); `live.jsonl` is its
    machine-readable twin. Large tool input/response is truncated (~1500 chars)
    for size; the lossless copy lives in `main.jsonl`.
  - `main.jsonl` — the **complete, lossless** transcript of the main agent
    (prompts, assistant text, thinking, every tool call with file names, results).
  - `main.md` — readable, timestamped render of the above.
  - `subagents/<agent-id>.jsonl` + `.md` — the **full transcript of every
    subagent** the session spawned (its own thinking + tool calls), one per agent.
  - `full.md` — the main transcript with **every subagent appended at the end**,
    so one file shows the entire session including all delegated work.
- `logs/activity.log` — one line per turn / tool call / subagent (quick index).

Go back and read any session anytime. It's your data; nothing is hidden.

> **Boundary vs streaming.** `main.{jsonl,md}` and the `subagents/` snapshots are
> written at lifecycle *edges* (turn / subagent end) — lossless, but they only
> land once the turn finishes. `live.{md,jsonl}` is written *as each tool runs*,
> so you can watch progress mid-turn; it is a truncated **view**, not the record
> of truth. `PostToolUse` fires for subagent tool calls too (attributed to the
> parent session), so `live.*` reflects full-depth activity. To watch a run live,
> see "Watch a run live" in `docs/loop.md`.

> The lossless `.jsonl` files are the source of truth; the `.md` renders truncate
> only individual very-long blocks for readability. (Very large tool outputs that
> Claude Code spills to its own `tool-results/` cache are referenced, not copied.)

---

## You own your data

- It's plain files on your disk — back it up like anything else (`cp -r`,
  `rsync`, Time Machine, or your own private git repo inside the knowledge dir).
- It's portable — point a new machine's `~/.agentware/config.env` (or the
  `AGENTWARE_KNOWLEDGE_DIR` env var) at the same directory and you're back.
- The agentware package never stores any of it; you can update or re-clone the
  package without touching your knowledge.

---

## Changing agentware itself (advanced)

The package is read-only by default. If you explicitly want to change how
agentware behaves (its steering, agents, skills, or the loop), just say so — the
agent will show a **`!! WARNING !!`** that self-extension can destabilize the
system, then make the change on your confirmation. This is intentional: your
day-to-day work can never silently alter the orchestrator.

---

## Troubleshooting

- **It tries to onboard again / says FIRST_RUN** — the knowledge dir isn't
  configured or its `.initialized` sentinel is missing. Run
  `scripts/agentware config` to check; re-run onboarding if needed.
- **It says NO_MEMORY, or a command ends with exit code 125** — your settings name a
  folder or a team that is not on this computer. The line names the setting, and any
  command names the way out. Do not onboard again: nothing is lost.
- **It says "your memory is set up, at ..."** — `memfor setup` has made your memory, and
  this chat was opened without `memfor`. Open it with the line that stands there. For a
  second memory on purpose, type `scripts/agentware init --knowledge-dir <path>` in a
  terminal: a chat is refused, because its notes would go there unseen.
- **An alias "command not found"** — run `source ~/.zshrc` (or your rc) or open a
  new terminal; confirm the block between `# >>> agentware aliases >>>` markers
  exists.
- **Claude keeps asking permission in a plain session** — use the `*_AW` aliases
  (they skip permissions), or approve the one-time folder-trust prompt.
- **Hooks/logging not running** — make sure you launched Claude Code from the
  package directory (the aliases handle this) and that `jq` + `python3` are on
  your PATH (on Windows, `python` or `py` will do). Under **OpenAI Codex** there are no `.claude/*` hooks; the loop
  reconstructs the same log sinks by piping `codex exec --json` through
  `scripts/hooks/codex-stream.py` (see [docs/loop.md](loop.md#runtime-adapter-claude-code--openai-codex)).

---

## Requirements

An agent runtime — Claude Code (`claude`) or OpenAI Codex (`codex`), chosen at
onboarding and overridable via `AGENTWARE_CLI=claude|codex` — plus a POSIX shell
with `bash` + `jq` + Python 3 (macOS / Linux / WSL). See the
[README](../README.md) for the full list.
