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
    ("kb:many-writers-one-settings-file", "kb_integrity",
     "One file says which repositories and teams are mine "
     "(`core.config.mysettings`), with one writer: lock, read anew, move into "
     "place; a key that nobody knows stays, a newer file is refused",
     LOCAL, 22, "tests.unit.core.test_mysettings",
     "write without the lock: of twenty teams that are entered at once most "
     "are missing afterwards"),
    ("kb:the-names-of-before-lead-to-the-same-folder", "kb_integrity",
     "Where the variables of before lead (`core.config.oldplace`): the folder that "
     "today's lookup finds, with the name that says it",
     LOCAL, 22, "tests.unit.core.test_oldplace",
     "count `.gitignore` as a note: a mistyped folder in which one `recall` ran "
     "then passes for a memory"),
    ("kb:the-first-word-decides-the-memory", "kb_integrity",
     "One order for every command (`core.config.whichteam`): session, typed, "
     "variables, default; what cannot be used stops the command",
     LOCAL, 22, "tests.unit.core.test_whichteam",
     "let a session go on with another team that is typed in it: its note goes "
     "to a memory that this chat may not write"),
    ("kb:a-refusal-names-the-way-out", "kb_integrity",
     "One table for every refusal about team, harness and memory "
     "(`core.saystart`): the typed line again, only the wrong word changed",
     LOCAL, 22, "tests.unit.core.test_saystart",
     "change words behind `--` too: what belongs to the harness is lost in the "
     "suggested line"),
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
        "find": "    return bool(goes) and goes[1] == noted_[\"goal\"] and (\n"
                "        spot(lead(clone, goes[0])) == spot(noted_[\"place\"]))",
        "replace": "    return bool(goes) and goes[1] == noted_[\"goal\"]"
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
        "find": "        if time.monotonic() - start > LEFT_OVER and not living(clone):",
        "replace": "        if time.monotonic() - start > LEFT_OVER:"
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
        "find": "     r\"\\bsk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*[A-Za-z0-9]{20}\"",
        "replace": "     r\"\\bsk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*\""
    },
    "kb:a-key-stays-out-of-git": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savekeys.py",
        "find": "        if not late:\n",
        "replace": "        if True:\n"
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
        "find": "        if (team.name, team.id) not in same and not new:",
        "replace": "        if (team.name, team.id) not in same:"
    },
    "kb:many-writers-one-settings-file": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/mysettings.py",
        "find": "    with _locked():\n        before = load()",
        "replace": "    if True:\n        before = load()"
    },
    "kb:the-names-of-before-lead-to-the-same-folder": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/oldplace.py",
        "find": "if not (name == \".gitignore\" or notenames.local(place)",
        "replace": "if not (notenames.local(place)"
    },
    "kb:the-first-word-decides-the-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/whichteam.py",
        "find": "    _refuse_another(q, _is_mine, lock, rec[\"TEAM\"])\n",
        "replace": ""
    },
    "kb:a-refusal-names-the-way-out": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/saystart.py",
        "find": "    end = line.index(\"--\") if \"--\" in line else len(line)",
        "replace": "    end = len(line)"
    }
}
