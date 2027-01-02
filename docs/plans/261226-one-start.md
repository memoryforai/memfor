# One start: a save is safe, and a chat belongs to one memory

- **Plan:** `261226-one-start`
- **Date:** 2026-12-26, this document 2027-01-02
- **Type:** change to the package itself (self-extension)
- **Part 1**, a save is safe: tasks 1 to 18, merged on 2026-12-30.
- **This pull request delivers part 2**, one start: tasks 19 to 47 of 48. Task 48 only writes
  down what was learned and changes nothing here.

## Goal

**Part 1.** A note that memfor writes is saved in git and sent at once, without a word from anybody. No
save loses text. "Sent" is said only if the note is on the server. Nothing private goes out by itself.

**Part 2.** `memfor` opens a chat, and from then on one small file decides team, harness and memory for
everything in it. Chats of different teams work side by side, and none of them gets into the memory of
another one by mistake. Somebody with one memory notices one new line.

What was wrong before:

| Fault | What happened |
|---|---|
| Only `kb-git` committed | Notes of `learn` and the others lay in the folder until the end of a run, often for days |
| Sending used `git pull --rebase` | Two texts for one line paused it, started a model, and a run that had done its work ended as failed |
| No lock, no matter | A command that did not get the lock went on without it, and one of two notes was gone |
| Files were written over in place | A computer that stopped in that moment left half a note |
| The first note of a new team | It was never committed |
| One misspelled team name | It became a new folder, then a new team on the server |
| One default team for the whole computer | `team create` changed it, and the next note of an open chat went to the other team |
| Prompts and logs lay inside the memory | Their folder is one whose files are sent, and only a list kept them back |
| Hooks went by the open folder | They stopped when a chat changed its folder |
| A run without its plan | It counted as "0 tasks open", so as finished |

## Does the engine behave differently?

Yes, and that is the purpose. `CHANGELOG.md` says what is new, how to switch over, how to go back, and
what everybody who shares a memory has to know.

**Part 2 begins on a computer when somebody types `memfor setup`.** Without it, commands, chats, runs
and scheduled lines go on as before, but for these changes:

- A run whose plan is gone or empty has failed, with exit code 1.
- `org lint` ends with 1 only for mistakes of one's own team, in `shared/` or in the member list. Those of
  another team are warnings.
- If all notes of a memory of one person are gone from the folder at once, their deletion waits, as it
  did for teams. In a memory made by `agentware init` it went out.
- A file added with `git add -f` against an ignore list is named by the next save and stays staged. It was
  taken out of the index without a word.
- Options have to be written out. A shortened one (`recall pot --top 3`, `learn --summ …`,
  `config --knowledge-dir`) is refused with exit code 2.
- An approved skill belongs to the team that approved it. `skill sync` of another team leaves it alone, so its
  text stays visible to the chats of both, and a second skill of the same name is refused.
- `team create` makes the team ready for its first chat, without the onboarding.
- If a colleague has given the team another name and the person has typed `git pull` herself, the next save takes
  everything that lies unsaved in the old folder to the new one, as when memfor brings the name. What an ignore
  list or a filter held back there stays on the computer and is named.

What a search returns, and in which order, is not changed.

**Part 1** kept the words and options of `kb-git`; `--on-prose-conflict` and `--max-retries` are
accepted and have no effect. One exit code is new: a `kb-git push` that the server refuses ends with 0 and says
"not sent yet" with the reason, where it ended with 1. The notes are safe here, and the next save tries
again. A script has to read the answer. An older engine can work beside this one in the same memory.

**One change was asked for separately, because it is about private files.** memfor sends by itself
only what lies in the folders it makes (`work/`, `learnings/`, `projects/` and so on). Any other new
file stays here, is named, and waits for one `git add`. The owner of the engine approved it on
29 December 2026. Who puts a private file into one of memfor's own folders carries the risk himself.

**Before part 1 the hole was wider.** Every new file below the folder of a team went to everybody at the
next save. Part 1 closed that for all files outside memfor's folders. A private file that somebody puts
into `learnings/` is still sent, unless git ignores it there.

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

Part 2:

9. **The start record** (`core/startrecord.py`). One start writes one file, `~/.memfor/starts/<id>.env`,
   once. It says the team, the harness, the repository and the person. Everything that the chat starts
   reads it: commands, hooks, helpers, a resumed conversation. The shell scripts have a reader of their
   own, `scripts/aw-record`, and a test holds both to the same answers.
10. **One question before each read and write** (`core/mayuse.py`). May this session use this folder? It
    compares the ids of teams, never names. A refusal ends with exit code 125 and says what to type.
11. **Who decides** (`core/config/whichteam.py`). One order for every command: the session, what is typed,
    the variables, the settings. If that gives no clear answer, memfor asks for a name and guesses nothing.
12. **A wall where the system or the harness holds one, else a guard.** Claude Code's file tools and
    Codex's sandbox on macOS and Linux close the other memories. Shell commands in Claude Code are only
    guarded: a hook refuses what names another memory. `memfor status` says which of the two one has.
13. **`memfor setup`** (`features/placesetup.py`) makes a memory or enters the one that is there. It shows
    what it found, asks once, changes no file of the shell and nothing in `config.env`, and deletes nothing.
14. **Private files** of chats that `memfor` opens and of runs lie in `~/.memfor/private/<team id>/`,
    outside every memory. A command in a plain terminal logs in `logs/` of the memory, as before.
15. **Runs and the night** have a record too. The one scheduled line visits every memory, one after the other.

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
| 16 | The older engine beside the new one; load; programs that try to break a save | `test_older_engine.py`, `tests/load/`, see below |
| 17 | Rehearsal of the day of the change | `test_day_of_change.py`, and a rehearsal on a copy of a memory in use |
| 18 | This document, the guide, the changelog, all checks on one commit | The checks named below |
| 19 | Who is alive: processes with parent and start time, on three systems | `test_livingprocs.py` |
| 20 | The start record | `test_startrecord.py` |
| 21 | The settings `~/.memfor/settings.json`, with one writer | `test_mysettings.py` |
| 22 | The one question before each read and write | `test_mayuse.py` |
| 23 | Every lookup in Python asks the session first | `test_session_lookup.py` |
| 24 | The reader of the record for shell scripts and hooks | `test_record_twin.py` |
| 25 | Private logs | `test_private_logs.py`; `test_one_logs_dir.py` reads the whole engine |
| 26 | Who decides, in one order | `test_whichteam.py`: 106 cases, the living sessions with real processes |
| 27 | `--team` and `--repo` before each command, words from a file | `test_cmdline.py` |
| 28 | `memfor` | `test_startcmd.py`, `test_start.py` |
| 29 | Claude Code opens with the lock | `test_harnessopts.py`, `test_start_harness.py`: the real program, a stand-in for the model |
| 30 | The gate: three hooks that know whose chat it is | `test_start_gate.py` |
| 31 | Codex opens with the lock | `test_codexopts.py`, `test_start_codex.py`: the real program and its real sandbox |
| 32 | `memfor status` | `test_statuscmd.py`, `test_start_status.py` |
| 33 | Windows: `memfor.cmd`, PowerShell, notes from a file | `test_start_windows.py` |
| 34 | One function makes a memory | `test_memorymake.py` |
| 35 | `memfor setup` on an empty computer | `test_placesetup.py`, `test_setup.py` |
| 36 | `memfor setup` where memfor is in use | `test_setup_before.py`, `test_setup_old_memory.py` |
| 37 | `memfor setup harness` | `test_setup_harness.py` |
| 38 | No command of a session reads in another memory | `test_lock_reading.py` |
| 39 | An approved skill belongs to one team | `test_skillowner.py` |
| 40 | Every command and option is tried in a locked chat | `test_lock_matrix.py`: the list comes from the parser, so a new word without a row is red. `test_read_wall.py` with both real programs |
| 41 | A run belongs to one memory | `test_run_record.py`, `test_runstart.py` |
| 42 | A run without its plan has failed; a neighbour's mistake stops nobody | `test_loop_guards.py`, `test_orglint.py` |
| 43 | The night visits every memory; the updater waits for chats and runs | `test_night.py`, `test_nightround.py` |
| 44 | The rules, and [the words](../names.md) | `steering lint`, `gate release` |
| 45 | Rehearsal of the day of part 2, and load with records | See "Test proof" |
| 46 | This document, the changelog, all checks on one commit | The checks named below |
| 47 | The first hour of a newcomer, from the clone to a second team and back | `test_first_start_e2e.py`, with each of the two real programs alone. It types the Quickstart of the README, the lines of the guide and what memfor prints, and nothing else |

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

Part 2:

- **A chat cannot switch its team.** A new chat is one line; a switch in the middle would put notes of two
  teams into one conversation.
- **A start sets nothing up.** Whoever has not typed `memfor setup` is told to, and nothing is written.
- **memfor does not switch on Claude Code's sandbox.** ssh, docker and database programs fail in it until
  each is allowed. `memfor status` names the two settings for whoever wants the wall.
- **With one memory the gate stops nobody.** No note can go to a wrong place there.
- **With several memories and no answer, a save is refused** and names the option to type. The default team
  counts for chats, not for a note that is typed outside of one.
- **A chat that memfor did not open has no memory after `setup`**, unless `config.env` or an old variable
  names one. It says so. It used to start the first steps and make a second memory.
- **In a chat, `agentware init` makes the folder and leaves the settings of the person alone.**
- **The engine is open to a run**, closed to a chat of Codex: a plan may be about memfor itself.
- **Another model that approves commands in Codex makes the wall a guard**, since it may let one out.

## Audits and reviews

Before the first line of code the plan was read by several agents that tried to refute it, in five
groups: can it be built, does it fit the other plans, security, notes in the wrong memory, and what
people expect. Of 63 findings 62 were right. The ones that shaped the work:

| Finding | Answer |
|---|---|
| "Sent" was assumed | It is looked up at the server |
| A name is not bound to its team | Teams have ids, and memfor compares only these |
| The lock protects a write, not the open folder | The folder follows only after the merge was made beside it |
| Settings of a downloaded project can reach git and the harness | Git gets a fixed environment; a project is handed over without its skills and settings |
| A chat of before could be continued in a locked chat | It is refused at the first prompt |
| Many options can name another memory | The list of them comes from the parser, and each is tried |
| The night would be skipped beside any open chat | Only the updater waits for chats |

The finished save was then tried in many rounds by agents that had not built it: they wrote programs to lose
a text, to publish a private one, or to make "sent" untrue. What was high in part 1 was repaired before the
merge, but for what stands under "Known", and five fresh readers went through the whole difference.

For part 2 all programs of these rounds ran again, and one more round on the save. Where that round found
something, `main` does the same. It is not repaired here: it stands below under "Known", and a plan of its own
follows before the release.

Then fresh readers compared the whole difference with `main`, and here they found places where part 2 did worse.
Each is repaired, with a test that fails without the repair:

| What was worse than on `main` | Now |
|---|---|
| A command typed in a folder that has been removed ended with an error of Python, and its note was lost | It is saved |
| A team had a new name, and the person had typed `git pull` herself: everything unsaved in the old folder went along, also what was not meant for the others | It goes along, and what was held back in the old folder is held back in the new one |
| A new team with the free old name, without a `.team-id`: its notes went to the renamed team or to the shelf | It keeps them |
| An older chat of which nobody knows the team was stopped, but had been shown the notes of this team before | It is shown one sentence |
| A skill of before that a colleague had changed stayed active with its old text and could not be approved | It is asked about again |

And `memfor setup` said "Nothing was changed" in two cases where something was, and after a move of the folder
of a memory with teams it printed a line that would have begun a second one. Both are right now. A setup that
stopped or was killed halfway could leave commands without a memory, or send them into another one, until it
was typed again. It was tried with a stop at each step and five kinds of memories from before: now no note
goes into another memory than before. Until it is typed again, a run can be refused, and with several teams a
command that saves without naming one. The refusal prints the line that helps.

## Test proof

The results for exactly the commit that is offered stand in the text of the pull request. The checks:

| Check | What it does |
|---|---|
| Full test | All tests, all gates of `tests/_ci_gate.py`. A skipped test that is not on a fixed list is red |
| Load | 305 cases, and nine series: among them a kill after every step, two and more computers at once, a full disk, slow and refusing servers, a person who types git at every step |
| `tests/load/` | Many saves at once, with a kill (nearly 300 of them), with disturbances, and by hand. Each runs twice: once in plain terminals, once in chats with a start record |
| Three systems | The nine jobs `start` on macOS, Linux and Windows; the full test on macOS; load on macOS |
| The older engine | The engine of `c8ca279` and this one save and send in turn on two clones |
| Rehearsal | Copies of a memory in use: the day of the change, with a chat and a loop of the old engine at work, and the way back. For part 2 with two kinds of settings, begun once with the engine from before part 1 and once with part 1: 230 steps |
| Real programs | Claude Code 2.1.358 and Codex 0.180.0 on three systems, with a stand-in for the model. By a program on one Linux computer also Claude Code with its real model |
| Two versions of git | 2.43 and 2.56 |

No test was skipped or made weaker for this.

- **Part 1:** 7,676 tests before, 8,895 after. 116 are gone: most of them described the old way with its
  rebase, the others functions that nothing calls any more. What they protected has tests of the new way.
- **Part 2:** 10,009 tests on `main`, 11,289 here. 11 names of `main` are gone. Nine tests have moved or ask
  the start record now; two described the former jobs on GitHub, and the new jobs have tests of their own.

## What turned out differently

- Six modules for the save were planned. It became many small ones, because no file may be longer than
  600 lines and each kind of trouble (hooks, hidden files, renamed teams, branches) needed a place.
- memfor did not lock out a person's git at first. The review showed that looking first and working
  then is not enough, so it holds git's own lock now.
- Remembered lines of `.gitignore` were built to keep private files in, and taken out again. The rule
  "only memfor's own folders go by themselves" is simpler and does more.
- The full test on GitHub runs in parts beside each other, since one job took too long.

Part 2:

- **No wall on Windows.** A lock by Windows itself was planned. In the trial on GitHub's computers it kept
  the other memory closed, but git over https and other programs that sign in through Windows did not
  work inside it. So it is not built, and `memfor status` says "guard" there.
- **On Windows Codex has only the guard too**, and nothing holds back a command that names the other folder
  openly. None of its sandboxes that can close a folder started on GitHub's computers.
- **Codex needs a list of what is open.** With several memories the list can get too long for the system.
  memfor says so and names the folder, where Codex ended with an error of the system.
- **A chat that begins in the background came too early.** Claude Code runs its hooks side by side, so such a
  chat asked for its memory before memfor knew it. Found with the real program. It waits up to 5 seconds now.
- **Two repairs of the save belong to part 2**, both described above: the deletion that waits, and the file
  added against an ignore list.
- **The usage metrics came into `main` meanwhile.** They were joined with this and stay switched off: nobody
  is asked, nothing is counted, nothing is sent.

## What no person has tried

- **Windows and macOS by hand.** Both were tested by programs on GitHub's computers only.
- **A chat with a real Codex model.** The tests use the real Codex program with a stand-in for the model.
- **An editor with windows that is opened from a chat.** A small program stood in for it.
- **`/resume` on the screen on Windows.** Its hook is tested there, the screen is not.

## Known, and not repaired here

### One start (part 2)

- **On macOS and Linux a shell command in Claude Code can read another memory** if it hides the folder's name,
  as long as Claude Code's own sandbox is off. In a run such a command can read it everywhere, and on Windows
  Codex can read it also if the command names the folder openly.
  memfor stops mistakes, not intent. `CHANGELOG.md` has the whole list under "What it does not do".
- **With several memories, a chat of Claude Code that the left arrow has moved into the background is
  refused.** It gets a new number and no sign of where it came from. The chat from before goes on with
  `memfor -- --resume NUMBER`; the files in `~/.memfor/chats` have the numbers as names.
- **With several memories, Codex does not open if very many files lie directly beside a memory** (on Linux more
  than about 700; for Windows about 250, which is calculated and not tried). memfor names the folder.
- **On Linux, with several memories, Codex may not open if another program deletes a folder beside a memory at
  that very moment.** Start it again.
- **If a second memory comes to your computer while a chat is open,** by a pull or by `memfor setup repo`, and you
  had one until then, that chat can read the new notes until you close it. memfor says so at your next prompt.
  The next chat cannot.
- **With several teams, a chat of Claude Code can read the plans** that chats of your other teams have left in
  `~/.claude/plans`, and long texts that were pasted into chats, which Claude Code keeps in
  `~/.claude/paste-cache`.
- **Two teams on one computer cannot have a skill of one name yet.** If a team is gone from the computer, the
  names of its skills stay taken. A skill from before that was deleted before it belonged to a team goes with
  `agentware skill sync --uninstall NAME`. An older version on the same computer takes out the skills of
  other teams.
- **Without `memfor setup`, somebody with several teams** who changes the default while a run is going on finds
  the rest of its notes in the new team. As before; read in the code, not tried.
- **`./agentware.sh` has to be typed in the folder of the engine.** From another folder it says that no memory
  is set up. As before.
- **Each visit of the night runs the whole audit**, now once for each memory and without a time limit.

- **A skill of before whose text a colleague has changed stays active with its old text** if another team in the
  repository has a skill of the same name, also a team in which you are no member. The start of a chat names it.
  Type `agentware skill sync --uninstall NAME` and approve it again.
- **A skill of before that is in no memory any more stays installed** if there are several teams. The start of a
  chat names it, with the line that takes it out. On `main` the next sync took it out.
- **If two folders of teams swap their names while a chat is open,** close the chat and
  open a new one.
- **A chat that is opened out of a run keeps two variables of it**, `AGENTWARE_LIVE_LOG` and `AGENTWARE_ORIGIN`, so
  memfor can take it for a part of the run in its counts. Read in the code, not tried.
- **A folder of a team that somebody makes by hand, with a name that a renamed team had before,** is taken for
  that team: its notes go to the new name, and are sent there. `agentware team create NAME` begins a team of its
  own.
- **What lay in the folder of a team before the name went to another team** waits if an ignore list or a filter
  of then held it back. git's own log of this clone says which lists those were. Where that log is switched off
  or too old, the last state that memfor has seen is asked, and the history. Six limits:
  - A team from before the ids, that is, without a `.team-id`, is not recognised as another team. If somebody
    renames its folder and a new team gets the old name, what only the old list held back goes out with the next
    save, as on `main`. Look into the folder before you save there.
  - A file of today also waits once, at the first look, if an old list names it. The save says so, and
    `git add` and its name lets it go.
  - If you delete a file that waits, a later note of the same name waits too, with the same way out.
  - It is one look. What a program writes into the folder later, under a name that the old list named, goes out.
  - Two teams swap their names, and you type `git pull` yourself. If one of them keeps a file here only through an
    ignore list that you have not saved yet, in a folder inside the team's, and an unsaved file of the same name
    lies in the other team, the first one can go out with the next save, as on `main`. Save your list before. If
    memfor brings the new names, the file stays.
  - After an earlier new name and then such a swap with a typed `git pull`, a new note with the name of a file that
    waits is left out too, with a reason that is not true for it. `git add` and its name lets it go.
- **If `config.env` and a variable of this terminal both name a team that is gone,** `memfor setup` prints only the
  line for `config.env`. After it setup goes through, and commands in this terminal are refused, with the name of
  the variable. Set that anew or open a new terminal.
- **The short chat that `memfor setup` tries is opened in the first team of the list**, not in the default. It says
  fixed words, and nothing of it is kept in the memory.
- **If `memfor setup repo NAME --address PLACE --as-one` is refused by the place,** nothing was sent, but the
  history here is one commit already. The answer does not say that. The notes are all there.

### Saving, found while part 2 was built

On `main` each of these is the same.

- If you undo by hand, with `git reset`, the commit that took a private file out of git, take it out again
  before the next save.
- If you move a note with `git mv` to another team or to `shared/`, it goes away for the others with your next
  save, and nobody tells you that its new place has not been sent. Save in the other team right after it;
  what lies in `shared/` waits for a review.
- If all files of a team are gone from your folder, do not save with `--path` and the whole memory: the
  deletion goes to everybody then. A save of the one team lets it wait.
- If your own list of ignored files (`.git/info/exclude`, or the one for all repositories) names a note that
  the others have, memfor does not send your changes to it and says that the others have made it private.
  Take the line out of your list.
- A file with the name `HEAD` at the top of a memory of one person stops the news of others. Give it
  another name.
- If a save is ended from outside while it clears up, git can answer `index.lock: File exists` until the
  next save of memfor. Save once more.
- A team with very many notes (15,000 in the trial) cannot be saved after its folder has got another name.
  Give it the old name back.
- After you undo the saves of two teams with `git reset --soft`, memfor can say that you have taken a note out
  of git though you have not. The note stays in the folder; `git add` and its name puts it back.
- If a worklog has Windows line ends here and others there, and both have added lines, the old lines can
  stand in it twice.
- A note that you move to `logs/` or beside memfor's folders goes away for the others; the answer does not say
  where it stays.
- If a script of yours types `git pull; git add -A; git commit; git push`, join the commands with `&&`. If its
  pull meets a save of memfor and fails, the rest takes the news of the others off the branch, and they
  stand only in git's history.
- If memfor saves while your `git pull` still fetches, git can break the pull off and advise
  `git reset --hard`. Do not type that: it throws away what is not in git yet. Save or commit your own
  changes and type the pull again.
- If you clear a note away with `git rm` and a file of the same name is written before the next save, memfor
  asks once whether it is for everybody: type `git add` and its name.

### Saving (part 1)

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
- If the disk is full, the answer holds git's own words, and `learn` can end with the error text of Python.
- A few cases on Windows: a lock file of a `git.exe` that was started elsewhere stays until that ends.

## How to undo it

**Part 2, on one computer:**

1. Close the chats and runs that `memfor` has opened.
2. For each team, the last line of `agentware --team TEAM kb-git push` has to say "pushed" or "up to
   date" (a memory without a server has nothing to send), and `agentware --team TEAM kb-git aside` must
   list nothing.
3. Rename `~/.memfor/settings.json`, and delete `~/.codex/rules/memfor.rules` if it is there: with it Codex
   goes on running memfor's words without a question.
4. Put the old lines back into the file of your shell. Logs and what lies aside stay in `~/.memfor/private/`.

**Part 2, for everybody:** first take the jobs that it brought out of the required checks, if they were made
required, then revert the merge commit of this pull request. It goes before part 1.

**Part 1, for everybody:**

1. In every clone: the last line of `agentware kb-git push` has to say "pushed" or "up to date", and
   `agentware kb-git aside` that nothing lies aside. The older engine knows neither the shelf nor `--as-one`.
2. **In every clone, look at `git status` and move every file that must not go to the others out of the
   memory, or ignore it.** The older engine sends every new file at its next save: also those that this
   version has kept back and named, for example a private file or a note with a key.
3. Take the jobs `start (…)` out of the required checks, if they were made required.
4. Revert the merge commit of part 1 (pull request 30).

Nothing was converted, so there is nothing to convert back: the history is plain git. `.team-id` and
the ids in the member list stay, and the older engine ignores them. It will send working files of
editors again, and names that Windows cannot hold.
