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
It begins on your computer when you type `memfor setup`. A few things change without it; they
stand below. If you share a memory, read the first lines under "Changed" too. In
this text `memfor` and `agentware` stand for the two programs in the folder `scripts/` of
this repository.

**New: one start**

- **`memfor`** opens Claude Code or Codex in your project with your memory. With more than
  one team, `--team`, `--repo` and `--harness` say which.
- **`memfor setup`** sets up a computer: it makes a memory or enters the one you have, asks
  once, and never deletes one. It can be typed again at any time. If it stops halfway, no
  note goes into another memory than before. Until you type it again, a run can be refused, and
  with several teams a command that saves without naming one; the refusal prints the line that
  helps.
- **`memfor status`** says where your notes go, what is not in git or not sent and why, and
  whether the other memories are closed to your chat by a wall or only by a guard.
- **A chat belongs to one memory from its start to its end**, with all it starts: helpers,
  hooks, a resumed or compacted conversation. Two chats with two teams can be open side by
  side. Within a chat the notes of the other memories on this computer are closed, and it
  cannot switch. What this does not cover stands below, under "What it does not do".
- **So does a run.** `./agentware.sh` takes `--team`, `--repo` and `--harness`. Started from
  a chat, it takes the memory of that chat.
- **The night visits every memory** with the one scheduled line, one after the other. Its
  log is `~/.memfor/private/.night/dream-scheduler.log` then.
- **No update while you work.** The updater waits while a chat or a run of any team is open.
- **An approved skill belongs to the team whose memory it comes from.** A sync touches only
  the skills of its own team. Two teams on one computer cannot have a skill of one name yet:
  the second is refused, with the reason. An older version on the same computer does not
  know this and takes out the skills of the other teams.
- **Prompts, logs and what lies aside** are kept in `~/.memfor/private/`, outside of every
  memory, for chats that `memfor` opens and for runs. A command typed in a plain terminal
  logs in `logs/` of the memory, as before; git never sends that folder.
- **The words have one meaning each**: [`docs/names.md`](docs/names.md).
- **The Quickstart of the README leads to `memfor setup`**, and the onboarding names it first.
  The onboarding still makes a memory of the older kind, which `memfor` cannot open yet.

These things change without `memfor setup` too:

- **A run whose plan is gone or empty has failed**, with exit code 1. It used to count as
  finished.
- **`org lint` ends with 1 only for mistakes of your own team, in `shared/` or in the member
  list.** Those in the folder of another team are warnings with its name (`neighbour` in the
  JSON), and they no longer stop a run.
- **If all notes of a memory of one person are gone from the folder at once**, their deletion
  waits, as it does for a team. In a memory that `agentware init` had made it went out to
  everybody.
- **Options have to be written out.** `recall pot --top 3` and `learn --summ …` used to work
  and now end with exit code 2: type `--top-k` and `--summary`. `agentware recall --help`
  shows the whole names. Look through your own scripts.
- **An approved skill belongs to the team that approved it**, where a repository holds several.
  `skill sync` of the other team no longer takes it out, so its text stays visible in
  `~/.claude/skills` for a chat of the other team too, and a second skill of the same name is
  refused. A skill from before, of which nobody can say whose it is, stays, and the start of a
  chat names it.
- **`team create` makes the team ready for its first chat**: no onboarding, and its templates are
  there.
- **If a colleague has given your team another name and you have typed `git pull` yourself**, the
  next save takes everything that lies unsaved in the old folder to the new one, as it does when
  memfor brings the name. What an ignore list or a filter held back there stays on your
  computer, and the save and `memfor status` name it.

**How to switch over**

Chats and runs that are open go on as they began, and so do scripts that set the old
variables. Only a run that you start in the same minute can meet both: wait with it.

1. Type `memfor setup`. It shows what it found and asks once.
2. Put the lines that it prints in the place of your old ones for `WORK_AW` and `PLAN_AW`.
   memfor does not change the files of your shell.
3. Start new chats with `memfor`. Close the old ones when it suits you.

A memory without teams goes on as it is: commands without `--team` go there as long as
`config.env` names it. If it is your only one, `setup` changes nothing.
With several teams, a command that saves a note and is typed outside of a chat has to name
one: `agentware --team TEAM learn …`. That holds for your scripts and scheduled lines too, but
not for the nightly job, and not where an old variable names the memory.

A chat that you open without `memfor` goes on in the memory that `~/.agentware/config.env` or
an old variable names. If nothing names one, it has no memory: it says so, and names the line
that opens one. Within a chat of `memfor`, `agentware init` makes a folder and leaves your
settings alone.

**How to go back**

1. Close the chats and runs that `memfor` has opened.
2. The last line of `agentware kb-git push` has to say "pushed" or "up to date", and
   `agentware kb-git aside` must list nothing: an older version does not know what lies aside. With several teams, do this for each one:
   `agentware --team TEAM kb-git push`. A memory without a server has nothing to send.
3. Two files have to go. Rename `~/.memfor/settings.json`, and delete
   `~/.codex/rules/memfor.rules` if it is there: with it Codex goes on running memfor's words
   without a question.
4. Put your old lines back into the file of your shell.

Your notes are plain files in git and stay as they are. The files `.team-id` stay too;
older versions pay no attention to them.

**What it does not do**

- **It stops mistakes, not intent.** Whoever works as you on this computer can do what you
  can. Other memories are closed by a wall only where the system or the harness holds one.
  Elsewhere a command that hides the name of a folder can still read it: on Windows, in
  Claude Code as long as its sandbox is off, in Codex with a sandbox of your own choice, and
  in every run. In Codex on Windows nothing holds back a command that names the folder openly
  either. `memfor status` says what holds for you.
- **Hooks, local servers (MCP) and the code of a project you trust** run as you, outside of
  every sandbox.
- **The port of the dashboard** can be read by every program that runs as you.
- **Codex's rule file** `~/.codex/rules/memfor.rules` counts for every Codex chat on this
  computer, also for one that memfor did not open: there too the words in it run without a
  question.
- **With several memories, Codex needs a list of all that is open to it.** It does not open if
  very many files lie directly beside a memory; memfor names the folder. On Linux it can also
  fail to open if another program deletes a folder there at that very moment: start it again.
- **In Codex memfor keeps the notes, not the conversation.**
- **If a second memory comes to your computer while a chat is open**, by a pull or by
  `memfor setup repo`, and you had one until then, that chat can read the new notes until you
  close it. memfor says so at your next prompt. The next chat cannot.
- **With several teams, a chat of Claude Code can read the plans** that chats of your other
  teams have left in `~/.claude/plans`, and long texts that were pasted into chats, which
  Claude Code keeps in `~/.claude/paste-cache`.
- **With several memories, a chat of Claude Code does not go on after the left arrow** has
  moved it into the background. It gets a new number there, and nothing says yet from which
  chat it comes, so memfor refuses it, also when you open it again. Your notes are safe. The
  chat as it was before the left arrow goes on with `memfor -- --resume NUMBER`; the files
  in `~/.memfor/chats` have the numbers as names, and the list of `--resume` leaves that
  chat out. A chat that begins in the background, with `--bg`, works.
- **With a second memory, chats of Claude Code that `memfor` opens take no messages** from
  other chats, not even from those of the same team. Your harness still lists the names of
  all chats.
- **What a chat leaves running by itself cannot save** (`nohup`, `( … & )`): it is refused.
- **A folder of a team that you make by hand**, with a name that a renamed team had before, is
  taken for that team: its notes go to the new name, and are sent there. Begin a team with
  `agentware team create NAME`.
- **A new team that gets the name of an old one without a `.team-id`** is taken for the same
  team. If somebody has renamed the folder of the old one, files that only its ignore list
  held back on your computer go out with the next save there. Look into the folder first.
- **Two teams swap their names and you type `git pull` yourself:** save your own ignore lists
  first. A file that only an unsaved list held back can go out with the next save, if the
  other team has an unsaved file of the same name.
- **Two agents that write the same note with an editor tool** at the same time: on this
  computer the later one wins.
- **`MEMFOR_TEAM` counts, whoever set it**, also a tool that reads files of a project.
- **Everybody who can send to a memory can write what your agents read.** memfor does not
  judge texts. Share a memory only with people you trust.
- **What was sent stays in the history of git.** memfor keeps known forms of keys out, but
  not every key and no plain password. If one was sent, change it.
- **Conversations, logs and what lies aside are never sent.** If this computer is lost, they
  are lost, and so are the notes if there is no second copy.
- **Lost access to the server looks like no network** until somebody else has sent something.
- **Desktop apps, editors and cloud sessions** are not opened by `memfor`. What is said above
  about a chat without `memfor` holds for them.
- **There is no command** to rename or archive a team or to move a note to another one. If a
  team is gone from this computer, the names of its skills stay taken.
- **A second user of the same computer, and Windows and WSL on one memory,** were not tried.

### Changed

**If you share a memory, read this first: everybody who shares it should update.** An
older engine goes on working beside this one, but it does not know the new rules: it
rebases, sends the working files of editors, and can bring back what somebody has taken
out.

- **Every note is now committed and sent at once.** The first one takes along what lay
  uncommitted. `agentware config --set-push off` keeps notes on this computer.
- **A memory inside a larger repository**, for example beside code, is only committed
  there. It is no longer fetched, merged or sent, neither by a save nor by `kb-git pull`
  and `kb-git push`. The way out is a repository of its own. The same holds for a memory of
  one person that was made at the top of an older folder with other files, which was sent
  whole until now: type `agentware kb-git branch NAME` once if that is what you want.
- **A file that you take out of git by hand leaves it for everybody** at the next save,
  also from the folders of all other computers. Working files of editors are never sent.
- **A memory is kept on one branch.** What is written while another one is open waits and
  goes in on that branch. If git does not show which branch that is (two servers, or
  several branches that follow one), or if git now sends it to another server than before
  (a fork, a new address), notes wait until a person types `agentware kb-git branch NAME`
  once.
- **If all notes of a team are gone from the folder at once**, they are not deleted for
  the others until somebody does it in git.
- **End a rebase that an older engine has left open with care.** `git rebase --abort`
  throws away what was written since. memfor keeps a copy (`agentware kb-git aside`).
- **Hooks and signing from your settings for all repositories do not run for notes**, only
  the hooks of the memory's own clone. `git config memfor.hooks true` in the memory changes
  that. If a save was killed, a merge commit and later commits that were not sent yet can be
  made anew: they get a new number, and a signature on them is lost.
- **memfor keeps a note with a known form of a key out of git, and only warns of what may
  be a password.** It does not know every form: a key of another company, or one that is
  broken over two lines, goes in. If a password was sent, change the password.
- **While memfor saves, a git command that you type can answer `index.lock: File exists`.**
  Type it once more. Do not delete that file by hand while memfor saves.
- **An older schedule for the night has to be made anew** if you use `GIT_CONFIG_GLOBAL`,
  `GIT_CONFIG_COUNT` or `XDG_CONFIG_HOME`.

**What no person has tried:** Windows and macOS by hand (both were tested by programs on
GitHub's computers only), and a chat with a real Codex model (the tests use the real Codex
program with a stand-in for the model).

**Known faults:** do not use `graph resume` and `fanout merge-queue` on a memory you need.
They can delete unfinished work, and `fanout merge-queue` can send a private file that lies
beside memfor's folders. This is not new, and a later version refuses them in a memory with
teams. Two more to know: after `git mv` of a note to another team, save in that team too, or
the note is gone for the others; and after a `git reset` that undoes how you took a private file
out of git, take it out again before the next save. The full list, with what to do:
[`docs/plans/261226-one-start.md`](docs/plans/261226-one-start.md#known-and-not-repaired-here).

- **README, SECURITY and the guide say "100% private memory"** in place of "no
  account, no telemetry". Nothing is sent to memfor as of this change.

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
  If the server refuses or cannot be reached, `kb-git push` says so and ends with exit
  code 0: the notes are safe in git here. A script of yours has to read the answer.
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
- **`work stamp` changes nothing outside your `work/` folder.** It used to write its
  header into the file or folder that a link in there leads to.
- **A save that is killed on Windows leaves no git behind.** In one short moment the git
  that it had just made stood still for ever, and each later save said that another git
  command is running, until somebody ended it by hand.
- **After a killed save on Windows the next one does not wait for a git of another
  folder.** Each `git.exe` of the computer counted as one that still writes here.
- **What you write after a killed save is never written over without a copy.** If the save
  was cut while it brought the news of the others, and you then shortened a note, the next
  command took your text for half a file of git and wrote the old text over it. Now a copy
  goes to the shelf, and the answer names it.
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
- **More forms of a key are known**: a Google key that ends in `-`, a refresh token of
  Google (`1//0…`), a temporary key of AWS (`ASIA…`), its short key for Bedrock
  (`bedrock-api-key-…`), and the address of a Slack webhook.
- **A memory in a repository with SHA-256 ids goes on after a deletion.** One deleted note
  used to stop every later send there.
- **What was laid aside is named also if the team has another id now.** If two people
  create a team of one name, the first one on the server stands and the notes of the
  other one go to the shelf. `kb-git aside` did not find them there. The same if somebody
  has deleted `.team-id`.
- **memfor sends by itself what lies in its own folders. Anything else it names, and you
  decide.** Until now every new file below the folder of a team went to everybody, also a
  private one that somebody had put there, for instance as soon as its line in
  `.gitignore` was gone. Now a new file goes by itself only from a folder that memfor
  makes (`work/`, `learnings/`, `projects/` and the others that its commands write into),
  and memfor's own files at the top of the team. Every other new file stays here and is
  named, with what to type: `git add` for that one file. If several wait, the answer names
  the first and their number; `git status` lists all. It stops neither the other notes nor a loop. Files that git has already go as
  before, and if you move a note to such a place, the old one stays for the others until
  you have decided. Who puts a private file into one of memfor's folders sends it, unless
  git ignores it there.
- **A note is not lost if something takes it out of the folder during a save**, for
  instance `git stash` or `git reset --hard`. Its text goes to the shelf and is named.
- **Two people who each delete another copy of one entry do not delete both.** The copy
  of the second one stays and is named. Before, the entry was gone, and nobody could send.
- **A name that is not UTF-8 is left out and named.** One such file from an old archive
  stopped the index of the whole team.
- **The empty folder of a team that was renamed by hand is no team any more.** A look
  under the old name used to make it anew, and notes went there.
- **`kb-git push` in a hook of another repository looks at the memory**, not at that one.
- **A key that a hook has put into a branch of yours is named.** memfor takes it out of
  its own commit; a branch that you opened in that moment still had it, without a word.
- **A conflict in your other clone is not called one of this clone.** Both have one shelf.
- **Git that you type while memfor saves waits for its turn.** memfor looked first whether
  you had something open, and then worked: a pull, a `git rm --cached` or a `git stash` that
  began between the two could drop the work of the others, or come back undone. Now memfor
  holds git's own lock of the index meanwhile and works in a copy. Git answers with
  `index.lock: File exists` for this moment; type the command once more. A merge that git
  calls open although it could not merge anything is closed again, and memfor says so.
  At no moment does git take a note for deleted that memfor has just saved or received,
  also not after a kill, so a commit of yours right then deletes nothing for the others.
- **What a hook stages is not your `git add`.** A `post-commit` or `pre-push` hook with
  `git add -A` could give a private file beside memfor's folders the word to go out.
- **Your `post-commit` hook finds git as after a commit of your own.** During a save git
  works in a copy of its index, and a `git pull &` or a commit in the hook wrote into that
  copy. The hook runs now when the index is in its place and git's lock is gone.
- **memfor puts nothing from outside into a folder that is sent, unless you chose it.** The
  nightly step no longer writes words of your chats into its proposals and its workorder.
  The preview of `ingest` lies in `logs/`, which stays here, not in `work/`; an old preview
  is removed at the next run. `ingest` rejects what the git of that folder ignores.
- **`skill add --source` leaves what you have not meant where it is**, and names it: `.git`,
  what git ignores there, hidden files, and files that may hold a key or a password. A skill
  out of a clone used to stay unsent for good, and an `.env` in it went along.
- **All ignore lists of such a folder count, and no link leads out of it.** Each list
  counts, from the top of the clone down to the inner folders, also if you name a folder
  that git ignores as a whole. `ingest` and `skill add` read nothing through a link that
  leads elsewhere, and if you name the folder by a link, the lists at its real place count.
  So do `core.excludesFile` and `core.ignoreCase` of that project and the settings that
  `GIT_CONFIG_GLOBAL` names. If git cannot answer, nothing is brought in. `skill promote` leaves
  what git ignores in the old folder too and names it.
- **A renamed team takes its rules along.** What git ignored or encrypted under the old name
  of a team stays here under the new one too, also if two teams swap their names. Who renames
  the team himself changes the old name in his `.gitignore` himself, before the next save.
- **All notes gone at once always stops the save**, also if one of them is held for another
  reason. And a deletion is held for a copy only if the two have a line in common.
- **A note that was taken out of git, deleted and written anew goes out again**, as soon
  as a save has seen that it is gone. After `git mv` and a commit it goes at once.
- **Taken out of git stays taken out** also with `git commit --amend`, after `git reset
  --soft`, in a merge that you finish by hand, and if you erase it from the history.
- **A note that somebody else has taken out of git and ignores does not come back.** If you
  had changed it meanwhile, your save brought it back for everybody. Your text stays on this
  computer now and is named, and the other notes go; also after `kb-git pull`, and while the
  news of the others wait. If a commit of your own waits beside it, nothing goes until you
  type `kb-git push --as-one`, for the text would stand in the history. Without a line in
  `.gitignore` the changed note goes as before.
- **What git ignores is named nowhere.** The night's proposals and the workorders of
  `checkup` name no such note or plan. After a run on a plan that git ignores, neither the
  commit nor the line in `fleet/` has its name or its title.
- **A folder `teams` in a memory of one person changes nothing.** Every save there ended
  without a word: the note stayed on this computer. memfor takes the memory for one with
  teams only if there is a member list, or a `.team-id` or `.initialized` in one of them.
- **A rebase of yours is not broken off by a save.** git takes its lock anew for each
  commit, and could meet that of memfor, which only looked. It looks before that now.
- **What you do by hand in git stays as it is**: `FETCH_HEAD` (from git 2.29 on), so
  `git merge FETCH_HEAD` merges what you have fetched, and the words of a commit that has
  failed, in `.git/COMMIT_EDITMSG`.
- **A kill can no longer leave a lock file of a branch that stops all saves.**
- **A file that you add with `git add -f`, although an ignore list names it, is no longer
  dropped without a word.** memfor still does not send it by itself. The next save names it
  once, with the line that sends it all the same, and it stays staged.
- **An old encoding in a `.gitignore` stops no command.** One `ü` from an old editor ended
  the night and the first note of a new clone.
- **A branch that gets another name stops no save**, also right after a kill.
- **A pull that a save has cut short stops no save any more.** `git pull --rebase
  --autostash` then left an almost empty folder in `.git`, and memfor took it for an open
  rebase until somebody typed `git rebase --quit`.
- **A full disk is said in a sentence.** If there was no room even for git's answer, a save
  ended with a Python error. The note is in its file, and the next save takes it along.
- **After a killed save you can do what git tells you.** If a merge of yours meets the lock
  that is left, git says that you should remove it and commit the result, and that commit
  left out all the others had written. The next save makes an ordinary commit of it and
  says that nothing was merged, as long as you have not pushed it.
- **After a killed save the next one does not wait for your `git log`.** Only a git that
  memfor has started itself is waited for, not one that stands open in another window.
- **A note that a program puts aside and writes anew is not deleted for the others** if
  git looks into the folder just at that moment.
- **A refused note holds up the others no longer** if the server prints its name in quotes,
  as git does for `Pr\303\274fung.md`, or needs many seconds to say no.
- **What lost a conflict stays on the shelf until its merge has surely arrived or failed**,
  also if the line breaks during a push or you press Ctrl-C.
- **More forms of keys are known** and stay out of git, in a text in UTF-16 too. Ordinary
  words that end in `-ghs` or `-xapp` are none.
- **A file that a git filter encrypts does not go out in plain text** when its line in
  `.gitattributes` is gone, changed or loses a conflict. It is left out and named too,
  also if the git of a colleague has sent an older text of it in plain meanwhile, or if
  the whole `.gitattributes` is deleted.
- **A key of Stripe for tests (`sk_test_…`) is named** as something that may be a password.
- **Your own list of ignored files counts wherever your shell keeps it**, with
  `XDG_CONFIG_HOME`, `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_COUNT` too. memfor's git did not
  know such a list, so a file that you ignore everywhere went out. Only the two lists are
  read there, of ignored files and of attributes, no other setting. A schedule for the
  night does not know your shell, so both places are written into it now. If you use one
  of these variables, make an older schedule anew: `agentware dream --install-schedule`,
  or `agentware tick --install-schedule`.
- **A file whose git filter does not work here is left out and named.** If a memory
  encrypts its files with a filter and this computer lacks it, git takes the plain text
  without a word.
- **What a hook adds to a save never goes out unseen**, also if the save is killed right
  after the commit. Only what does not belong there leaves the commit. The list that a
  hook keeps in the folder of your team stays in it, the message and the author are kept,
  and so is a commit that you have made meanwhile.
- **Nothing is sent if git's settings lead a push somewhere else**: a second address, a
  `pushRemote`, a `pushDefault` or a `push` line for another branch. memfor names the
  settings and waits, where it used to send to an address that nobody had looked at.
- **A hook that refuses a note and stages files itself lets nothing slip in.** The refused
  note went along in the commit of another one, and nobody was told.
- **More keys are recognised**: beside an underscore, a letter or a line of code, in
  quotes and in a table, in the name of a file, in the message of a commit that waits and
  in a commit that `git replace` has covered. Whichever way a sign is written, by
  Markdown (`\_`), in a link, a mail, JSON or HTML, the key is read as the page shows it.
- **A key in an old file name no longer stops the sending of everybody.** memfor wrote the
  name into the title of its own commit, and then refused to send that.
- **A key that is written in the same moment as the look stays out of git.** memfor
  compares the texts now, not the times of the files.
- **A note that you are taking out of git is not put back.** After `git rm --cached` and
  before the line in `.gitignore`, also after a `git commit`, a save of an agent added the
  note again, and what you wrote into it later went to everybody. memfor leaves it alone
  now and says what is missing: the line in `.gitignore`, or `git add` if it is to stay in
  git after all.
- **"Saved and sent" is not said of a note that has just left git.** And if a text was not
  saved because somebody has written over it, the answer says so. It used to say that the
  file has gone.
- **A file that cannot follow the new name of its team holds nobody up.** Its text is laid
  aside and named. Before, each later save of every team failed with "File exists".
- **Kate's swap file, the `.swp` of a vim without a file name, and the side files of GNOME's and JetBrains' editors**, never go
  into git. They hold text that nobody has saved yet.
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
- **`kb-git status` says that something waits, and why**: on stderr, in words, beside the
  unchanged fields and the unchanged `--format json`.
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
- **Three safety checks no longer say "fine" without looking.**
  - *Review step of the loop.* `AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE` can only add names
    now, so it can no longer hide a changed package file from the review. A run stops, and
    names the file, when a package change is not committed and `AGENTWARE_REVIEW_DIFF_RANGE`
    is not one commit. Any commit will do, also one of another branch. The run also stops
    when the review crashes, and says that. After each stop of the review step it prints what
    to type to review again.
  - **A change to `CLAUDE.md` starts the review**, like a change to `AGENTS.md` always did.
    Your own line in the engine's `CLAUDE.md` that is not committed does so too, in every run.
  - The reviewers also see the lines of a text file that git's attributes call binary.
  - *Release check.* `gate release` shows `[NOT CHECKED]` in place of `[PASS]` for a check
    that compared nothing, only the present code with itself, or only with zeros, and lists
    those names under the headline and as `not_checked` in the JSON output. The exit code
    and `passed` are as before.
  - *Saved rules.* `prefer capture` now also refuses a rule that names
    `scripts/agentware_lib/`, `scripts/loop/`, `scripts/agentware_dashboard/` or another
    file of the engine in `scripts/` that was missing from its list. A rule about a file of
    your own, such as `frontend/scripts/loop/start.sh`, and one about opening the dashboard
    are saved. Rules that are already saved stay as they are.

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
