"""The parity rows of SAVING: a note is written whole, git is asked in one way.

Rows and probes in one file, because `_parity_mutation_rows.py` is nearly full
and these grow together. `_parity_curated.py` makes the rows with `_row(*r)`,
`_parity_mutation_rows.py` merges the probes into `MUTATION_PROBES`. Same
grammar, same rule: `python3 tests/_parity_sweep.py --row <id>` must print
`PASS`. This file imports nothing, so neither of the two makes a circle.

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
    ("kb:a-private-file-stays-private-when-the-news-come", "kb_integrity",
     "The lists that have kept a file here or encrypted it (`ops.savehidden`) count on, "
     "each whole and in its own order, when the news change them: the file is left out and "
     "named, also a new one, until a person adds it with git or takes the line out himself",
     LOCAL, 22, "tests.unit.ops.test_savehidden",
     "ask git only what it ignores now: the news of a colleague publish a private file "
     "of this computer"),
    ("kb:a-line-of-git-means-the-same-from-the-top", "kb_integrity",
     "A line of `.gitignore` or `.gitattributes` (`ops.gitrules`) is written so that it "
     "says the same from the top of the repository, also under the new name of a folder; "
     "whether it covers a file is asked of git",
     LOCAL, 22, "tests.unit.ops.test_gitrules",
     "take each line as if it stood at the top: `private/` of a team's folder then covers "
     "only a folder at one place, and a private file below it goes out"),
    ("kb:a-list-of-git-keeps-its-order", "kb_integrity",
     "All lines of the `.gitignore` and `.gitattributes` files of a memory are read as one "
     "list in git's own order (`ops.savelines`), and what the news did to it between two "
     "commits is seen, whoever has brought it",
     LOCAL, 22, "tests.unit.ops.test_savelines",
     "take the lines in any order: one with `!` that stood above the private file's own "
     "line then ends it, and the file goes out"),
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
     LOCAL, 22, "tests.unit.ops.test_savesend",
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
)

SAVING_PROBES = {
    "kb:every-note-is-written-whole": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/wholefile.py",
        "find": "    side = os.path.join(folder, \".tmp-\" + uuid.uuid4().hex[:8])",
        "replace": "    side = \"%s.tmp-%s\" % (path, uuid.uuid4().hex[:8])"
    },
    "kb:git-gets-only-the-listed-variables": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitenv.py",
        "find": "    env = {n: look(n) for n in names if look(n) is not None}",
        "replace": "    env = dict(source)"
    },
    "kb:one-table-of-sentences": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/say.py",
        "find": "    return \" \".join(quote(w) for w in words)",
        "replace": "    return \" \".join(words)"
    },
    "kb:no-lock-no-write": {
        "kind": "replace",
        "path": "scripts/agentware_lib/knowledge/index/indexlock.py",
        "find": "        raise filelock.NoLock(\"no locks\", folder, "
                "reason=\"this Python has none\")",
        "replace": "        return None"
    },
    "kb:a-local-file-never-goes-out": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/notenames.py",
        "find": "    if any(_NOT_ON_WINDOWS.search(p) for p in parts):",
        "replace": "    if False:"
    },
    "kb:a-team-has-one-id-everywhere": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/teamid.py",
        "find": "    if shallow:\n"
                "        raise Shallow()\n",
        "replace": ""
    },
    "kb:a-save-takes-one-team-and-stops-for-no-file": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saver.py",
        "find": "            todo += [part[:middle], part[middle:]]",
        "replace": "            no += [(name, bad) for name in part]"
    },
    "kb:a-note-never-vanishes-for-the-others": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelist.py",
        "find": "                out.setdefault(note, path)",
        "replace": "                pass"
    },
    "kb:a-memory-has-one-branch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savebranch.py",
        "find": "    return (fresh[\"goal\"], spot(fresh[\"place\"])) == (\n"
                "        noted_[\"goal\"], spot(noted_[\"place\"]))",
        "replace": "    return fresh[\"goal\"] == noted_[\"goal\"]"
    },
    "kb:the-word-for-the-branch-brings-nothing-back": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/branchword.py",
        "find": "    if not holds_all(clone, old, branch):\n",
        "replace": "    if False:\n"
    },
    "kb:open-work-of-a-person-is-never-ended": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saverundo.py",
        "find": "        if time.monotonic() - start > LEFT_OVER and not (there and there & living(clone)):",
        "replace": "        if time.monotonic() - start > LEFT_OVER:"
    },
    "kb:a-cut-move-is-put-right-before-anything-is-saved": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saverundo.py",
        "find": "            raise _stuck(min(differ))",
        "replace": "            pass"
    },
    "kb:what-git-may-throw-away-has-a-second-place": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savecopy.py",
        "find": "        if not why or path in know and why != \"behind a link\":",
        "replace": "        if not why:"
    },
    "kb:a-commit-is-made-beside-the-folder": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitobjects.py",
        "find": "        out.append(said[at:at + size] if head[-2] == b\"blob\" else None)",
        "replace": "        out.append(said[at:at + size])"
    },
    "kb:a-login-that-needs-more-is-named": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitlogin.py",
        "find": "        return Reach(False, gitenv.why(first), True, _needed(works, sorted(more)))",
        "replace": "        return Reach(False, gitenv.why(first), True, [])"
    },
    "kb:a-new-entry-knows-its-team": {
        "kind": "replace",
        "path": "scripts/agentware_lib/knowledge/index/indexwrite.py",
        "find": "        entry[\"team\"] = team\n",
        "replace": "        pass\n"
    },
    "kb:a-key-is-known-by-its-form": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/keyscan.py",
        "find": "     r\"~sk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*[A-Za-z0-9]{20}\"",
        "replace": "     r\"~sk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*\""
    },
    "kb:a-key-stays-out-of-git": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savekeys.py",
        "find": "        return self._judge({path: text or b\"\" for path, text in texts}, before)",
        "replace": "        return set()"
    },
    "kb:what-the-person-ignores-everywhere-stays-here": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitlists.py",
        "find": "    if not own and not more:",
        "replace": "    if True:"
    },
    "kb:a-private-file-stays-private-when-the-news-come": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savehidden.py",
        "find": "        lists = [*self.then[kind], self.here[kind]]",
        "replace": "        lists = [self.here[kind]]"
    },
    "kb:a-line-of-git-means-the-same-from-the-top": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitrules.py",
        "find": "pattern if fixed else \"**/\" + pattern)",
        "replace": "pattern)"
    },
    "kb:a-list-of-git-keeps-its-order": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelines.py",
        "find": "    return row[2].count(\"/\"), row[2]",
        "replace": "    return -row[2].count(\"/\"), row[2]"
    },
    "kb:a-hook-adds-nothing-that-nobody-has-seen": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveadded.py",
        "find": "            if self.made == 1 and not self._suspicious(look, now):",
        "replace": "            if True:"
    },
    "kb:a-text-that-git-does-not-have-lies-on-the-shelf": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/shelf.py",
        "find": "    if not _PLAIN_ID.fullmatch(number) or notenames.bad_name(number):",
        "replace": "    if False:"
    },
    "kb:a-copy-goes-when-the-server-has-its-text": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/shelfcopy.py",
        "find": "           and _covers(s, files, new, stop)]",
        "replace": "           ]"
    },
    "kb:nothing-that-lies-nowhere-else-goes-without-a-yes": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/asideword.py",
        "find": "        elif which == ALL and entry.lost and entry.folder not in sure:",
        "replace": "        elif False:"
    },
    "kb:a-team-is-found-by-its-id-in-the-news": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/fetchedlook.py",
        "find": "        if not (new and now is None and base is not None):",
        "replace": "        if True:"
    },
    "kb:a-merge-never-loses-a-text": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savemerge.py",
        "find": "                log = path.endswith(_LOGS) and all(only_added(old, t)\n"
                "                                                   for t in (here, there))",
        "replace": "                log = path.endswith(_LOGS)"
    },
    "kb:the-folder-gets-all-the-news-or-none": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savemove.py",
        "find": "        if here(path):  # a missing file has no text, it comes back",
        "replace": "        if True:"
    },
    "kb:the-server-is-asked-for-one-branch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveserver.py",
        "find": "    if up and not gitobjects.contains(clone.top, new, up):",
        "replace": "    if False:"
    },
    "kb:what-was-taken-out-never-comes-back": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelook.py",
        "find": "    if back and up:",
        "replace": "    if False:"
    },
    "kb:a-file-that-may-not-go-out-stays-here": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveagain.py",
        "find": "    if found:",
        "replace": "    if False:"
    },
    "kb:sent-is-only-said-of-what-is-there": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savesend.py",
        "find": "        if self.merge and not self.unsure:",
        "replace": "        if self.merge:"
    },
    "kb:a-note-that-came-is-found-at-once": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelists.py",
        "find": "        if kind in kblayout.KNOWLEDGE_SUBDIRS:",
        "replace": "        if False:"
    },
    "kb:a-note-is-saved-and-sent-by-itself": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/aftercommand.py",
        "find": "    return (func in migratecmd._kb_writer_funcs()",
        "replace": "    return (False"
    },
    "kb:every-writer-names-its-files": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/wholefile.py",
        "find": "    os.remove(path)\n    _note(path, None)\n",
        "replace": "    os.remove(path)\n"
    },
    "kb:sent-is-not-said-of-a-text-that-lies-aside": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveanswer.py",
        "find": "        gone = [f for f in here if f not in sent.out and f not in laid]",
        "replace": "        gone = [f for f in here if f not in sent.out]"
    },
    "kb:a-lost-folder-comes-back-with-one-word": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/typedword.py",
        "find": "            if savelist.lost_id(clone, t.name)]",
        "replace": "            if False]"
    },
    "kb:only-a-person-names-the-branch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/personterminal.py",
        "find": "            and not any(os.environ.get(mark) for mark in CHAT_MARKS))",
        "replace": "            )"
    },
    "kb:one-place-writes-git": {
        "kind": "replace",
        "path": "scripts/loop/hooks.sh",
        "find": "    scripts/agentware kb-git pull || true",
        "replace": "    git pull || true"
    },
    "kb:the-night-goes-through-the-saver": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/dreamsteps/stepkbgit.py",
        "find": "    result[\"pushed\"] = word.went",
        "replace": "    result[\"pushed\"] = True"
    },
    "kb:a-wrong-name-makes-nothing": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/placecheck.py",
        "find": "                    and not notenames.local(front + name)):",
        "replace": "                    ):"
    },
    "kb:a-refused-name-is-followed-by-the-line-that-helps": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/sayteam.py",
        "find": "    if wrong.by_env:",
        "replace": "    if False:"
    },
    "kb:a-new-team-has-a-name-for-every-system": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/teamname.py",
        "find": "    if name in RESERVED:",
        "replace": "    if False:"
    },
    "kb:the-member-list-goes-along": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savewritten.py",
        "find": "title=self.title or _title(clone), beside=self.beside)",
        "replace": "title=self.title or _title(clone))"
    },
    "kb:two-teams-of-one-name-never-share-a-folder": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/teamsave.py",
        "find": "        if ids_there.get(team, made) != made:",
        "replace": "        if False:"
    },
}
