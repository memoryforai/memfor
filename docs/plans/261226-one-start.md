# One start, part 1: a save is safe

- **Plan:** `261226-one-start`
- **Date:** 2026-12-26, this document 2026-12-30
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** phase A, tasks 1 to 18 of 48. Phase B, one start that fixes team,
  harness and memory for a chat, is a second pull request and not in here.

## Goal

A note that memfor writes is saved in git and sent at once, without a word from anybody. No save
loses text. "Sent" is said only if the note is on the server. Nothing private goes out by itself.

What was wrong before:

| Fault | What happened |
|---|---|
| Only `kb-git` committed | Notes of `learn` and the others lay in the folder until the end of a run, often for days |
| Sending used `git pull --rebase` | Two texts for one line paused it, started a model, and a run that had done its work ended as failed |
| No lock, no matter | A command that did not get the lock went on without it, and one of two notes was gone |
| Files were written over in place | A computer that stopped in that moment left half a note |
| The first note of a new team | It was never committed |
| One misspelled team name | It became a new folder, then a new team on the server |

## Does the engine behave differently?

Yes, and that is the purpose. `CHANGELOG.md` begins with what everybody who shares a memory has to
know. The words and options of `kb-git` stay; `--on-prose-conflict` and `--max-retries` are accepted
and have no effect. One exit code is new: a `kb-git push` that the server refuses ends with 0 and says
"not sent yet" with the reason, where it ended with 1. The notes are safe here, and the next save tries
again. A script has to read the answer. An older engine can work beside this one in the same memory.

**One change was asked for separately, because it is about private files.** memfor sends by itself
only what lies in the folders it makes (`work/`, `learnings/`, `projects/` and so on). Any other new
file stays here, is named, and waits for one `git add`. The owner of the engine approved it on
29 December 2026. Who puts a private file into one of memfor's own folders carries the risk himself.

**Today's `main` has the same hole, and a wider one.** There every new file below the folder of a team
goes to everybody at the next save. This pull request closes it for all files outside memfor's folders. A
private file that somebody puts into `learnings/` is still sent, unless git ignores it there.

Other changes to what is sent:

- The nightly step writes no words of chats into its proposals and its workorder any more.
- The preview of `ingest` lies in `logs/`, which is never sent.
- `skill add --source` leaves out `.git`, what git ignores there, hidden files, and files that may
  hold a key or a password, and names them.

## Design in short

1. **Save** (`ops/saver.py`). Under the lock of the memory and a lock of the clone. memfor makes a
   list of the files that may go, looks at the new lines for keys, and commits exactly that list in a
   copy of git's index. What a person has staged stays staged.
2. **Send** (`ops/savesend.py`, `ops/savemerge.py`). Fetch, merge beside the folder, push exactly that
   commit, begin again if a colleague was faster. No rebase, no stash and no `reset --hard` ever runs
   in the folder of a person. Only then the folder follows. "Sent" is said after a look at the server's
   state.
3. **Conflict** (`ops/shelf.py`). The server's line stands. The whole other text goes to a shelf
   outside git, and the answer names the place. No model takes part.
4. **After a kill** (`ops/saverundo.py`). Each step leaves a note of what it is about to do. The next
   command ends the work or takes it back, and never writes over a text without a copy.
5. **Which branch, which server** (`ops/savebranch.py`, `ops/saveserver.py`). A memory is kept on one
   branch and goes to one place. If git shows something else, notes wait for a word of a person.
6. **Keys** (`ops/keyscan.py`). A known form of a key keeps the file out of git. Only the file, the
   line and the kind are named, never the text.
7. **Teams have ids** (`core/teamid.py`), so a new name or two teams of one name mix nothing.
8. **One place writes git.** `tests/gates/test_one_git_writer.py` reads the whole engine for it.

## Tasks and their checks

| # | Task | Checked by |
|---|---|---|
| 1 | Tests run in an empty environment with a throw-away home: `tests/clean.sh` | `tests/gates/test_clean_wrapper.py` with planted variables that lead to a decoy |
| 2 | Tools for this work: a check that the tests change no settings, and one that no private name is pushed | Planted faults, each has to be found |
| 3 | Jobs on macOS, Linux and Windows: `.github/workflows/start.yml` | The jobs themselves |
| 4 | Git gets a fixed environment, files are written whole, all sentences in one place | `test_gitenv.py`, `test_wholefile.py`, `test_say.py` |
| 5 | No lock, no write | `test_no_lock_no_write.py`: a row for every command |
| 6 | The half of a save on this computer, with the look for keys | `test_saver.py`, `test_keyscan.py` |
| 7 | The shelf, and the look into what was fetched | `test_shelf.py`, `test_fetchedlook.py` |
| 8 | Merging and sending | `test_savemerge.py`, `test_savesend.py`, `test_two_clones.py` |
| 9 | After a killed save | `test_saverundo.py`, and a kill after every single step |
| 10 | Every command that writes saves and sends | `test_writers_save.py`: a row for every command |
| 11 | The functions of the old way are gone | The old tests that protected a behaviour have a new one with its name, else the gate is red |
| 12 | The loop: "not sent" is a line and no failed run | `test_loop_wiring.py`, `test_loop_fleet_sink.py` |
| 13 | The night uses the same save; one place writes git | `test_stepkbgit.py`, `test_one_git_writer.py` |
| 14 | Teams with ids; `team create` and `team register` save by themselves | `test_teamid.py`, `test_team_made.py` |
| 15 | One file per run in `fleet/` | `test_fleetshard.py`, `test_day_of_change.py` |
| 16 | The older engine beside the new one; load; attacks | `test_older_engine.py`, `tests/load/`, see below |
| 17 | Rehearsal of the day of the change | `test_day_of_change.py`, and a rehearsal on a copy of a memory in use |
| 18 | This document, the guide, the changelog, all checks on one commit | The checks named below |

## Decisions

- **Plain git, no own format.** Everything memfor does can be done and undone with git by hand.
- **The server's line stands in a conflict.** The other text is never thrown away. It lies aside.
- **A deletion of all notes at once is taken for a mistake** until somebody commits it in git.
- **memfor takes back only what is its own.** A commit of a person that waits is never changed; then
  memfor stops and says what to type.
- **Hooks of the clone run for one's own text, but not for a merge.** There one word of a colleague
  would stop everybody's sending. Hooks and signing from the settings for all repositories do not run,
  because a key with a password would stop each save. `git config memfor.hooks true` changes that.
- **memfor holds git's lock while it saves.** Before, a `git pull` or `git rm --cached` that a person
  typed in that moment could come back undone. The price is `index.lock: File exists` for a command
  typed just then.
- **A merge that git calls open although nothing could be merged is closed**, and memfor says so.
- **If git cannot be started, memfor stops** and does not take silence for "nothing is ignored".

## Audits and attacks

Before the first line of code the plan was read by several agents that tried to refute it, in five
groups: can it be built, does it fit the other plans, security, notes in the wrong memory, and what
people expect. Most of their findings were right. The ones that shaped this part: "sent" must be looked
up and not assumed; a name is not bound to its team, so teams have ids; the lock protects a write, not
the open folder; settings of a downloaded project must not reach memfor's git.

The finished save was then attacked in more than twenty rounds. In each one agents that had not built it wrote
programs to lose a text, to publish a private one, or to make "sent" untrue. What was high was
repaired, and the program ran again until it found nothing. Most of what they found concerned: a kill
between two steps, git typed beside memfor, private files whose rule had gone, hooks that change a
commit, renamed teams, and keys written in unusual ways.

**The last round had high findings too.** They are repaired and its programs find them no more, but no
further round followed. The review of the whole difference before the merge begins with these repairs.

## Test proof

The results for exactly the commit that is offered stand in the text of the pull request. The checks:

| Check | What it does |
|---|---|
| Full test | All tests, all gates of `tests/_ci_gate.py`. A skipped test that is not on a fixed list is red |
| Load | 305 cases, and nine series: among them a kill after every step, two and more computers at once, a full disk, slow and refusing servers, a person who types git at every step |
| `tests/load/` | Many saves at once, with a kill (at least 290 of them), with disturbances, and by hand |
| Three systems | The jobs `start` on macOS, Linux and Windows; the full test on macOS; load on macOS |
| The older engine | The engine of `c8ca279` and this one save and send in turn on two clones |
| Rehearsal | Copies of a memory in use: the day of the change, with a loop of the old engine at work, and the way back |
| Two versions of git | 2.43 and 2.56 |

No test was skipped or made weaker for this. Before there were 7,676 tests, now there are 8,895. 116
are gone: most of them described the old way with its rebase, the others functions that nothing calls
any more. What they protected has tests of the new way.

## What turned out differently

- Six modules for the save were planned. It became many small ones, because no file may be longer than
  600 lines and each kind of trouble (hooks, hidden files, renamed teams, branches) needed a place.
- memfor did not lock out a person's git at first. The attacks showed that looking first and working
  then is not enough, so it holds git's own lock now.
- Remembered lines of `.gitignore` were built to keep private files in, and taken out again. The rule
  "only memfor's own folders go by themselves" is simpler and does more.
- The full test on GitHub runs in parts beside each other, since one job took too long.

## What no person has tried

Windows and macOS by hand: both were tested by programs on GitHub's computers only. And a chat with a
real Codex model: the tests use the real Codex program with a stand-in for the model.

## Known, and not repaired here

- **Do not use `graph resume` and `fanout merge-queue` on a memory you need: they can delete
  unfinished work.** This is not new. Plan 2 refuses them in a memory with teams.
- **Do not delete git's `index.lock` by hand while memfor saves.** This takes the protection away.
  Measured: a person who deletes it in the middle of a save and takes a note out of git then has the
  note back in git in 8 of 231 steps.
- **After a kill, a merge commit and later commits that were not sent yet can be made anew.** They
  get a new number, and a signature on them is lost.
- **An older schedule for the night has to be made anew** if the shell sets `GIT_CONFIG_GLOBAL`,
  `GIT_CONFIG_COUNT` or `XDG_CONFIG_HOME`.
- **A `pre-merge-commit` hook of your own that takes seconds.** If memfor saves just while it runs, git
  shows no open merge, and the pull breaks off. If you then type `git commit`, as git advises, the
  news of the others leave the branch for everybody (`slow-merge-hook`, found in the last round). Type
  the pull once more instead.
- **A hook that reads its words from a variable of your shell** lets everything pass, for memfor's git
  does not get that variable. Keep the list in a file.
- **After a kill, do not end a merge that brought nothing.** If memfor is killed while it holds git's
  lock and git (older than 2.46) then says "commit the result", type the pull again instead. memfor
  puts such a commit right with its next save, but not if you have pushed it yourself before: then the
  news of the others are gone from the branch and stand only in its history.
- **After a kill, a real clash that you resolve with nothing but your own text** looks like the merge of
  the line above. With the next save the text of the others stands in the memory, and yours lies aside.
- After a kill, a note that a colleague deletes just then can come back if you commit git's empty merge
  as git advises and pull once more before memfor's next save. Nothing is lost.
- **Two teams that swap their names in one commit that was not sent yet** are swapped back, with all
  their notes. Take a third name in between, and let memfor send each step.
- **A hook that a setting of git names** (from git 2.54 on) and that runs before the commit gets
  memfor's own settings of git.
- **There is no command to rename a team.** And who renames the folder by hand has to change the old
  name in his `.gitignore` himself.
- **Save once right after you have renamed a team.** A `kb-git pull` or `push` before that brings the old
  folder back, and the team is there twice. Files outside memfor's own folders keep the old name until
  somebody moves them.
- A code project whose own `decisions/` or `learnings/` is as old as the project is taken for a memory,
  as before. Give the memory a repository of its own.
- New notes in a folder that the project had before the memory (`work/`, `projects/`) stay out of git, and
  memfor does not say so.
- The night sends nothing by itself if a second server, to which somebody has pushed by hand, already has
  it.
- `kb-git status` names no single file that waits; `git status` does.
- `skill promote` takes a file along that you have taken out of git without ignoring it.
- `ingest` reads hidden folders too, for example the bin of an Obsidian vault. Look at the preview.
- The name of a plan or note that memfor holds back can stand in the plans of the night, in the title
  of a commit of the loop and in `fleet/`. Its text does not.
- The look for keys does not know every form: a key of another company, in base64, in a packed file, or
  broken over two lines goes in. A test key of Stripe and what may be a password are only named.
- A rebase of yours with `--autostash` that ends just while memfor saves can break off at its last step:
  1 of 40 in a program made for it. Your open text lies in the stash then, and git says so.
- A schedule for the night that is older than this version does not know your shell's list of ignored
  files, so it can send a file that you ignore only there (see the line above about schedules).
- What was sent once stays in the history of git, also if the file is taken out later. The title of a
  note that memfor holds back can stand in an older commit.
- `fanout merge-queue` can publish a new file that lies beside memfor's folders.
- If the disk is full, the answer holds git's own words.
- A few cases on Windows: a lock file of a `git.exe` that was started elsewhere stays until that ends.
- The dashboard, `audit` and `eval` are not changed.

## How to undo it

1. In every clone: `agentware kb-git push` has to say that all is sent, and `agentware kb-git aside`
   that nothing lies aside. The older engine knows neither the shelf nor `--as-one`.
2. **In every clone, look at `git status` and move every file that must not go to the others out of the
   memory, or ignore it.** The older engine sends every new file at its next save: also those that this
   version has kept back and named, for example a private file or a note with a key.
3. Take the jobs `start (…)` out of the required checks, if they were made required.
4. Revert the merge commit of this pull request.

Nothing was converted, so there is nothing to convert back: the history is plain git. `.team-id` and
the ids in the member list stay, and the older engine ignores them. It will send working files of
editors again, and names that Windows cannot hold.
