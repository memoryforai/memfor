"""The parity rows of SAVING: a note is written whole, git is asked in one way.

`_parity_curated.py` makes the rows with `_row(*r)`. Each has its probe in
`_parity_saving_probes.py`: `python3 tests/_parity_sweep.py --row <id>` must print
`PASS`. This file imports nothing, so nobody makes a circle.

The number 22 is the task of the merge that landed the durable index write; these
rows widen the same promise to every note.
"""

LOCAL = ["local"]

SAVING_ROWS = (
    ("kb:every-note-is-written-whole", "kb_integrity",
     "One writer for every note, list and plan (`core.wholefile`): side file with "
     "a short name of its own, flush to the drive, move. A name of 250 bytes has "
     "room, a killed writer leaves the old file, and one pattern knows all side "
     "files, so that no save takes one along",
     LOCAL, 22, "tests.unit.core.test_wholefile",
     "call the side file like the note plus an ending: a note with a long name can "
     "never be written again"),
    ("kb:git-gets-only-the-listed-variables", "kb_integrity",
     "One door to git for a memory (`ops.gitenv`): an environment of its own, "
     "answers in files, real flushes, no lock handed on, a login that needs more "
     "is named",
     LOCAL, 22, "tests.unit.ops.test_gitenv",
     "hand on the whole environment: a project's XDG_CONFIG_HOME then decides where "
     "the notes go"),
    ("kb:one-table-of-sentences", "kb_integrity",
     "One table for every answer after a save (`core.say`), and one function that "
     "builds a line to type, quoted for the shell",
     LOCAL, 22, "tests.unit.core.test_say",
     "do not quote the words of a suggested line: a folder with a space becomes two "
     "words in the person's terminal"),
    ("kb:no-lock-no-write", "kb_integrity",
     "A command whose file goes into git has the memory's lock within ten seconds or "
     "is refused with exit code 125; so is one on a drive without locks",
     LOCAL, 22, "tests.unit.knowledge.test_indexlock",
     "go on without a lock where there is none: two saves at once lose one of the "
     "two notes, and both are told that it is saved"),
    ("kb:a-local-file-never-goes-out", "kb_integrity",
     "One place says what a file name means (`core.notenames`): files that "
     "stay on this computer, names that another system cannot hold, two names "
     "that are one file on a Mac or on Windows",
     LOCAL, 22, "tests.unit.core.test_notenames",
     "forget the names that Windows keeps for itself: one note called `aux.md` "
     "and no colleague on Windows can fetch any more"),
    ("kb:a-team-has-one-id-everywhere", "kb_integrity",
     "The id of a team that was made before there were ids (`core.teamid`) is "
     "the same on every computer, and a clone without its first commit is "
     "refused with the command that completes it",
     LOCAL, 22, "tests.unit.core.test_teamid",
     "calculate it in a shallow clone too: that computer gets another id for "
     "the same team"),
    ("kb:a-save-takes-one-team-and-stops-for-no-file", "kb_integrity",
     "`save()` (`ops.saver`) commits what one team has written, on the one "
     "branch, beside whatever the person has staged; a file that a hook "
     "refuses is left out and named, the others go",
     LOCAL, 22, "tests.unit.ops.test_saver",
     "do not look for the refused file: one text that a hook does not like "
     "holds up all others"),
    ("kb:a-note-never-vanishes-for-the-others", "kb_integrity",
     "What a save takes along (`ops.savelist`): each left-out file has a "
     "reason, and a deletion waits as long as the text of the note lies only "
     "in a file that stays out",
     LOCAL, 22, "tests.unit.ops.test_savelist",
     "let the deletion go out at once: a note with a new name that is left out "
     "is gone for all colleagues"),
    ("kb:a-memory-has-one-branch", "kb_integrity",
     "The branch of a memory (`ops.savebranch`) is noted with the address of "
     "its server, or it is obvious, or a person says it once; it is never "
     "guessed",
     LOCAL, 22, "tests.unit.ops.test_savebranch",
     "compare only the name of the branch on the server: a remote that leads "
     "to another server then gets the notes"),
    ("kb:the-word-for-the-branch-brings-nothing-back", "kb_integrity",
     "The function behind `kb-git branch` (`ops.branchword`) prints a `git "
     "merge` only if the new branch holds every state of a server that the old "
     "one has had",
     LOCAL, 22, "tests.unit.ops.test_branchword",
     "print it always: the typed line brings back a password that a colleague "
     "has taken out"),
    ("kb:open-work-of-a-person-is-never-ended", "kb_integrity",
     "What a person has open in git (`ops.saverundo`) is seen, named and left "
     "alone; the lock file of a dead git goes, that of a living one is waited "
     "for",
     LOCAL, 22, "tests.unit.ops.test_saverundo",
     "take a living git for a dead one: its lock file is deleted while it "
     "writes"),
    ("kb:a-cut-move-is-put-right-before-anything-is-saved", "kb_integrity",
     "If a kill has cut the move of the folder to the merged commit, "
     "`ops.saverundo` gives its files the text of the branch again and git "
     "compares them; while one differs nothing goes into git",
     LOCAL, 22, "tests.unit.ops.test_saverundo",
     "believe that git has written every file: half a text goes to everybody"),
    ("kb:what-git-may-throw-away-has-a-second-place", "kb_integrity",
     "While something is open in git, `ops.savecopy` hands what is written to "
     "the shelf, because `git rebase --abort` puts the folder back to an older "
     "state",
     LOCAL, 22, "tests.unit.ops.test_savecopy",
     "copy only what git would take: a note that has grown too large has no "
     "second place when the person ends the open work"),
    ("kb:a-commit-is-made-beside-the-folder", "kb_integrity",
     "Texts and commits are read and made with an index of their own "
     "(`ops.gitobjects`), with one git call for thousands of files",
     LOCAL, 22, "tests.unit.ops.test_gitobjects",
     "take git's empty answer for a folder as its text: a folder is no note"),
    ("kb:a-login-that-needs-more-is-named", "kb_integrity",
     "`can_reach` (`ops.gitlogin`) tries the login where memfor calls git and "
     "names the variables that are missing, never a value",
     LOCAL, 22, "tests.unit.ops.test_gitlogin",
     "take the first answer: the person only reads that it does not work, and "
     "never which variable is missing"),
    ("kb:a-new-entry-knows-its-team", "kb_integrity",
     "An entry that `learn` or `index add` makes in a team memory has its "
     "`origin` and `team`, as after `index rebuild`, so the recall of that "
     "team finds it at once",
     LOCAL, 22, "tests.unit.features.test_indexcmd",
     "leave the two keys out: after a rebuild the next note is not found until "
     "the one after"),
    ("kb:a-key-is-known-by-its-form", "kb_integrity",
     "`ops.keyscan` names the lines of a text that hold a key, by forms that nothing "
     "else has, and apart from them those that may hold a password; the answer never "
     "holds what was found",
     LOCAL, 22, "tests.unit.ops.test_keyscan",
     "take each long word behind `sk-` for a key: a link to a news page then keeps "
     "the note out of git"),
    ("kb:a-key-stays-out-of-git", "kb_integrity",
     "A save looks for keys in the new lines of its files (`ops.savekeys`): the file "
     "with a key stays out whole, the others go, and what somebody writes between the "
     "look and the commit is looked at again",
     LOCAL, 22, "tests.unit.ops.test_savekeys",
     "trust the first look: a key that an editor writes at the moment of the commit "
     "goes into git"),
    ("kb:what-the-person-ignores-everywhere-stays-here", "kb_integrity",
     "The person's own lists for git (`ops.gitlists`), of ignored files and of "
     "attributes, count for memfor too when a variable of the shell leads to them, like "
     "`XDG_CONFIG_HOME`; no other setting is taken from there",
     LOCAL, 22, "tests.unit.ops.test_gitlists",
     "forget them: a file that the person's git ignores in every folder goes to all "
     "colleagues"),
    ("kb:a-new-file-goes-by-itself-only-from-memfor-s-folders", "kb_integrity",
     "A new file goes into git by itself only if it lies in a folder that memfor makes "
     "(`core.kblayout.OWN_DIRS`, `OWN_FILES`). Every other one is left out and named "
     "(`ops.savehidden`), whoever adds it, until a person has typed `git add` for that "
     "file; what git has already goes on",
     LOCAL, 22, "tests.unit.ops.test_savehidden",
     "add whatever lies in the folder of a team: a private file beside the notes goes to "
     "all colleagues, for good"),
    ("kb:a-hook-adds-nothing-that-nobody-has-seen", "kb_integrity",
     "What a hook has added to the commits of a save (`ops.saveadded`) leaves them again "
     "if it may not stay, also after a kill in between; words, author and the commits of "
     "a person stay",
     LOCAL, 22, "tests.unit.ops.test_saveadded",
     "believe that a commit holds what was listed: a hook with `git add -A` publishes "
     "the open text of another team"),
    ("kb:a-text-that-git-does-not-have-lies-on-the-shelf", "kb_integrity",
     "A text of a person that git does not have lies below the home, by the id of its "
     "team (`ops.shelf`): never over another one, never in a git folder, and a path "
     "that is too long there gets a short name",
     LOCAL, 22, "tests.unit.ops.test_shelf",
     "take the id of a team as it is written: a colleague's `.team-id` with `../..` "
     "leads out of the shelf"),
    ("kb:a-copy-goes-when-the-server-has-its-text", "kb_integrity",
     "A copy of what git may throw away (`ops.shelfcopy`) covers an older one only if "
     "it holds all its new lines, and stays until nothing is open any more and the "
     "server has the text",
     LOCAL, 22, "tests.unit.ops.test_shelfcopy",
     "let a newer text always cover the older one: what `git rebase --skip` has "
     "thrown away is gone for good"),
    ("kb:nothing-that-lies-nowhere-else-goes-without-a-yes", "kb_integrity",
     "`kb-git aside` (`ops.asideword`) looks at every clone of this computer before it "
     "answers, and `--done all` clears what lies nowhere else only after a yes to "
     "exactly those texts",
     LOCAL, 22, "tests.unit.ops.test_asideword",
     "clear it without the yes: the last copy of a note is gone with one typed line"),
    ("kb:a-team-is-found-by-its-id-in-the-news", "kb_integrity",
     "What the fetched state says before anything is merged (`ops.fetchedlook`): a "
     "team is found by its id, one that was never sent is new and not gone, and the "
     "member list is joined row by row",
     LOCAL, 22, "tests.unit.ops.test_fetchedlook",
     "take a team that the server does not have for a gone one: a new team is set "
     "aside when a colleague's news arrive first"),
    ("kb:a-merge-never-loses-a-text", "kb_integrity",
     "Two sides are merged beside the folder (`ops.savemerge`): where both changed "
     "one line the server's stands and mine goes to the shelf, a line that somebody "
     "took out of a log does not come back, and names that are one file elsewhere "
     "never stand side by side",
     LOCAL, 22, "tests.unit.ops.test_savemerge",
     "keep both ends of every log: a line that a colleague has taken out comes back "
     "with the next save of anybody"),
    ("kb:the-folder-gets-all-the-news-or-none", "kb_integrity",
     "The folder follows to the merged commit (`ops.savemove`): with unsaved text in a "
     "file that has news nothing is written and the file is named, a file that is only "
     "missing holds nothing up, and unsaved files follow the id of their team",
     LOCAL, 22, "tests.unit.ops.test_savemove",
     "take a missing file for an open one: one note deleted by hand then stops the "
     "news of everybody"),
    ("kb:the-server-is-asked-for-one-branch", "kb_integrity",
     "What is asked of the server (`ops.saveserver`): the state of one branch, and a "
     "push of exactly one commit, only while the server stands where it was looked at "
     "and only if that commit contains its state",
     LOCAL, 22, "tests.unit.ops.test_saveserver",
     "push without the question whether the commit contains the server's state: the "
     "notes of a colleague are written over"),
    ("kb:what-was-taken-out-never-comes-back", "kb_integrity",
     "Before anything is merged or sent (`ops.savelook`): if somebody has taken "
     "something back, made the memory anew or given its branch another name, nothing "
     "is mixed, and a person reads what to type",
     LOCAL, 22, "tests.unit.ops.test_savelook",
     "take a take-back for a server that is only behind: a password that somebody "
     "took out of the memory comes back with the next save of anybody"),
    ("kb:a-file-that-may-not-go-out-stays-here", "kb_integrity",
     "Unsent commits are made again (`ops.saveagain`): without the files that the "
     "server refuses, or as one with only the last texts; the folder is not touched",
     LOCAL, 22, "tests.unit.ops.test_saveagain",
     "make `--as-one` without a look at the last texts: a key goes to the server"),
    ("kb:sent-is-only-said-of-what-is-there", "kb_integrity",
     "One send (`ops.savesend`): fetch, merge beside the folder, push, then the folder "
     "follows; two computers never lose a text, and `sent` is only said of a file that "
     "the server has",
     LOCAL, 22, "tests.unit.ops.test_savesend_shelf",
     "clear the shelf although the answer to a push was lost: a text that lost a "
     "conflict is nowhere any more"),
    ("kb:a-note-that-came-is-found-at-once", "kb_integrity",
     "After news (`ops.savelists`): the index and the lists of each folder whose "
     "entries have changed are made anew, and what fails is named and ends nothing",
     LOCAL, 22, "tests.unit.ops.test_savelists",
     "make no list anew: the note of a colleague lies here and no search finds it"),
    ("kb:a-note-is-saved-and-sent-by-itself", "kb_integrity",
     "One place (`features.aftercommand`, called by `cli.main`) saves and sends what a "
     "command has written, once, whatever command it was; the commands that never do "
     "this stand in one constant with their reasons",
     LOCAL, 22, "tests.unit.features.test_aftercommand",
     "do it for no command: each note stays on one computer until somebody thinks of "
     "`kb-git push`"),
    ("kb:every-writer-names-its-files", "kb_integrity",
     "Each way to change a file of a memory (`core.wholefile`) puts it on the list of "
     "what this process has written, with its text",
     LOCAL, 22, "tests.unit.core.test_wholefile",
     "forget the removed files: a note that somebody forgets stays for all others"),
    ("kb:sent-is-not-said-of-a-text-that-lies-aside", "kb_integrity",
     "What a person reads after a save (`ops.saveanswer`): written, saved and sent are "
     "each said only when they are true, also when memfor itself has failed",
     LOCAL, 22, "tests.unit.ops.test_saveanswer",
     "call a file sent although the server's line stands and mine lies aside: nobody "
     "looks for the text that is missing"),
    ("kb:a-lost-folder-comes-back-with-one-word", "kb_integrity",
     "A typed `kb-git pull` or `push` (`ops.typedword`) brings back what is missing in "
     "a team folder that has lost its id, and never writes over a file",
     LOCAL, 22, "tests.unit.ops.test_typedword",
     "bring nothing back: the answer of every save names a word that does not help"),
    ("kb:only-a-person-names-the-branch", "kb_integrity",
     "A person in a terminal (`core.personterminal`): input and error output are one, "
     "no chat has started the command, and nothing switches the question off",
     LOCAL, 22, "tests.unit.core.test_personterminal",
     "ask only for the terminal: the shell of a chat has one too, and an agent then "
     "hides the notes of a team on another branch"),
    ("kb:one-place-writes-git", "kb_integrity",
     "No git commit, merge or push in Python or shell outside the saver, except in "
     "five files with a reason; nothing rebases, and no message can destroy a text",
     LOCAL, 22, "tests.gates.test_one_git_writer",
     "let a script of the loop send by itself: what the server has meanwhile gets lost "
     "or the run stops half-way"),
    ("kb:the-night-goes-through-the-saver", "kb_integrity",
     "The dream steps receive, save and send like everybody else, wait while a person "
     "has work open, and call nothing sent that the server does not have",
     LOCAL, 22, "tests.unit.features.test_stepkbgit",
     "say `pushed` after every try: a memory whose server is away for weeks looks "
     "like one that is backed up each night"),
    ("kb:a-wrong-name-makes-nothing", "kb_integrity",
     "If the settings lead to no folder, or to a team without a row and without a file "
     "for git (`core.placecheck`), no command and no hook writes there",
     LOCAL, 22, "tests.unit.core.test_placecheck",
     "count a log as a note: the hook of a misspelled name makes a team, and the next "
     "push sends it"),
    ("kb:a-refused-name-is-followed-by-the-line-that-helps", "kb_integrity",
     "The refusal (`core.sayteam`) names the nearest team, and its line changes the "
     "very setting that is wrong",
     LOCAL, 22, "tests.unit.core.test_sayteam",
     "always name the option of `config`: the variable of the terminal goes on winning"),
    ("kb:a-new-team-has-a-name-for-every-system", "kb_integrity",
     "The name of a new team (`core.teamname`) is a plain word, no name that Windows "
     "keeps for itself and no word of memfor; a name that is there stays valid",
     LOCAL, 22, "tests.unit.core.test_teamname",
     "forget the words of memfor: a team called `setup` can never be started"),
    ("kb:the-member-list-goes-along", "kb_integrity",
     "One save and one send behind a command (`ops.savewritten`), also for a file that "
     "belongs to no team, as the member list",
     LOCAL, 22, "tests.unit.ops.test_savewritten",
     "leave out the file beside the teams: the colleague's list never names the team"),
    ("kb:two-teams-of-one-name-never-share-a-folder", "kb_integrity",
     "`team create` (`ops.teamsave`) looks at the server after the send: whoever was "
     "first has the name, and the other one is told who it is",
     LOCAL, 22, "tests.unit.ops.test_teamsave",
     "do not look: two people believe that they have made the same team"),
    ("kb:git-s-own-lock-is-held-while-memfor-works", "kb_integrity",
     "While memfor saves or moves the folder it holds git's own lock of the index and "
     "works in a copy (`ops.saveindex`), so no git of a person's gets in between; what a "
     "kill leaves there the next save clears up. The copy is in its place before the "
     "branch moves, so no git takes a note for deleted that is just new",
     LOCAL, 22, "tests.unit.ops.test_saveindex",
     "look for open work and then begin: a pull that starts between the two loses what "
     "the others have written"),
    ("kb:git-s-calls-work-in-the-copy", "kb_integrity",
     "Which index a call of git uses is asked in one place (`ops.gitindex`), for this "
     "thread and this repository",
     LOCAL, 22, "tests.unit.ops.test_gitindex",
     "forget one call: it waits for the lock that memfor itself holds"),
    ("kb:a-merge-that-merged-nothing-is-closed", "kb_integrity",
     "A merge of a person's that has met memfor's lock is open for git and holds nothing "
     "of the others. `ops.emptymerge` closes that one, says so, and touches no other",
     LOCAL, 22, "tests.unit.ops.test_emptymerge",
     "leave it open: the person commits, as git tells him to, and all of the others' "
     "work is gone with his push"),
    ("kb:a-hook-gives-no-word-for-a-person", "kb_integrity",
     "What a git hook stages during memfor's commit or push is taken out of the index "
     "again (`ops.hookadds`); what a person had staged stays",
     LOCAL, 22, "tests.unit.ops.test_hookadds",
     "take it for his `git add`: a private file beside memfor's folders goes to all"),
    ("kb:a-hook-after-the-commit-sees-the-ordinary-state", "kb_integrity",
     "A post-commit hook of a person's runs when the index is in its place and git's lock "
     "is gone (`ops.hookadds.PostCommit`), and the other hooks run where git calls them",
     LOCAL, 22, "tests.unit.ops.test_hookadds",
     "let git call it: a `git pull &` in there writes the others' news into a copy that is "
     "thrown away, and the next commit deletes them for all"),
    ("kb:a-project-that-was-there-first-is-no-memory", "kb_integrity",
     "The memory of one person at the top of a repository that had other work before "
     "(`ops.savebranch.narrow`): memfor commits only its own folders and files, and sends "
     "nothing until a person has said it",
     LOCAL, 22, "tests.unit.ops.test_saver_places",
     "take the whole repository for the memory: what is open in the code is committed with "
     "the next note, and goes out"),
    ("kb:a-team-s-new-name-goes-to-the-others", "kb_integrity",
     "A team that has got another name here takes along what the others write into the old "
     "folder meanwhile (`ops.savelook.view`)",
     LOCAL, 22, "tests.unit.ops.test_savelook",
     "take their old name for the newer one: my rename is undone here, or the team stands "
     "there twice"),
    ("kb:memfor-s-own-staging-is-no-word", "kb_integrity",
     "What memfor has staged itself is no longer staged after a kill or an error "
     "(`ops.hookadds.settle`)",
     LOCAL, 22, "tests.unit.ops.test_hookadds",
     "take it for the person's `git add`: a file goes to all that the others have just "
     "made private"),
    ("kb:a-merge-that-git-told-him-to-commit-is-undone", "kb_integrity",
     "After a kill the next save looks at the unsent merges since memfor took the lock. "
     "One that has left out all of the others' work is made an ordinary commit "
     "(`ops.emptymerge.committed`)",
     LOCAL, 22, "tests.unit.ops.test_emptymerge",
     "leave it: git told the person to remove the lock and to commit, and with his next "
     "push all of the others' work is gone"),
    ("kb:the-status-says-what-waits", "kb_integrity",
     "What is written and cannot go into git now, and why (`ops.savewaits`), without a "
     "lock and without a change",
     LOCAL, 22, "tests.unit.ops.test_savewaits",
     "say nothing: a person believes that a note with a key in it was sent"),
    ("kb:a-foreign-folder-keeps-what-its-git-ignores", "kb_integrity",
     "A command that brings a folder into the memory (`core.foreignfolder`) leaves its "
     "`.git`, all that any ignore list in it names and links to other places where they "
     "are, and names them; `skill promote` does the same inside the memory",
     LOCAL, 22, "tests.unit.core.test_foreignfolder",
     "copy the folder as it is: the `.env` in it goes to everybody"),
    ("kb:what-others-made-private-does-not-come-back", "kb_integrity",
     "A note that the others have taken out of git and that a list there ignores leaves "
     "my unsent commits too (`savelook.private`): my text stays in my folder and is named",
     LOCAL, 22, "tests.unit.ops.test_savelook",
     "merge my change of it: the note that became private is on the server again"),
    ("kb:a-folder-of-teams-alone-makes-no-teams", "kb_integrity",
     "A memory with its own documents at the top is one without teams, also if a folder "
     "`teams` lies in it, with whatever notes, until one of them holds a `.team-id` or "
     "`.initialized` (`core.kblayout.flat`)",
     LOCAL, 22, "tests.unit.core.test_kblayout",
     "ask only whether the folder is there: a note about football ends every save"),
    ("kb:a-plan-that-git-ignores-is-not-named", "kb_integrity",
     "A run on a plan that git ignores leaves its line in `fleet/` and its commit without "
     "the name and the title of the plan (`scripts/loop/kbsync.sh`)",
     LOCAL, 22, "tests.integration.test_loop_fleet_sink",
     "ask nothing: the title of a private plan is the message of a commit"),
    ("kb:a-rebase-never-meets-the-lock", "kb_integrity",
     "Before memfor takes git's lock it looks whether a rebase of the person is running "
     "(`saveindex.Held.take`), for git takes that lock anew for each commit of it",
     LOCAL, 22, "tests.unit.ops.test_saveindex",
     "look only inside the lock: a running rebase breaks off in the middle"),
    ("kb:a-note-follows-its-team", "kb_integrity",
     "A colleague gives a team another name while a command waits or writes: nothing is "
     "written into what is left of the old folder, or the save finds the team by the id "
     "that git last had there and takes the note along (`ops.savehome`)",
     LOCAL, 22, "tests.unit.ops.test_savehome",
     "save it where it lies: the server gets a team that nobody has made, and the person "
     "reads that the note is sent"),
)
