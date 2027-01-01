"""The parity rows of ONE START: which processes live, the record, which
repositories and teams are mine, may a folder be used, which one a command means,
that every lookup asks, the typed line, `memfor`, and its setup.

Rows and probes in one file, as in `_parity_saving_rows.py`, whose words on the
grammar and on the number 22 hold here too. This file imports nothing.
"""

LOCAL = ["local"]

START_ROWS = (
    ("kb:a-process-is-its-number-and-its-start", "kb_integrity",
     "Every living process with its parent and a start time that no time zone, no "
     "language and no clock changes (`core.livingprocs`), and one number for this "
     "computer that a copied home folder does not bring along",
     LOCAL, 22, "tests.unit.core.test_livingprocs",
     "take a program that has ended and is not cleared away for a living one: an "
     "ended session looks like somebody else's, and every command is refused"),
    ("kb:a-record-is-whole-and-mine-or-refused", "kb_integrity",
     "One file says what a start has decided (`core.startrecord`): written whole, "
     "never changed, refused if it is half, planted, somebody else's or from a newer "
     "memfor; `alive` tells the own session from another one and from an ended one",
     LOCAL, 22, "tests.unit.core.test_startrecord",
     "take a record that others can write: another user of this computer then chooses "
     "where the notes go"),
    ("kb:a-session-uses-one-memory", "kb_integrity",
     "One question before every read and write (`core.mayuse`): record, session, id of "
     "the team, chat, variables, typed words, engine, place, and for writing the "
     "member list and the lock of the team",
     LOCAL, 22, "tests.unit.core.test_mayuse",
     "do not compare the id in the folder: after a rename the notes of one team go "
     "into the folder of another"),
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
     "read on behind an empty line of config.env: `memfor` then opens another memory "
     "than `agentware` uses"),
    ("kb:the-first-word-decides-the-memory", "kb_integrity",
     "One order for every command (`core.config.whichteam`): session, typed, "
     "variables, default; what cannot be used stops the command",
     LOCAL, 22, "tests.unit.core.test_whichteam",
     "let a session go on with another team that is typed in it: its note goes "
     "to a memory that this chat may not write"),
    ("kb:a-chat-from-before-is-told-where-its-notes-go", "kb_integrity",
     "A chat that memfor did not open goes on in its memory, and where somebody has typed "
     "`memfor setup` its person reads one line (`core.config.whichteam.old_start`): that "
     "memory, and the start that opens the same one",
     LOCAL, 26, "tests.unit.core.test_whichteam_before",
     "name `memfor` alone whatever the default is: who types that line works in another "
     "memory than before"),
    ("kb:every-lookup-asks-the-session-first", "kb_integrity",
     "The lookups of before (memory, repository, team, name) ask one place first "
     "(`core.config.sessionplace`): in a session its record, else the settings; who takes "
     "the variable of the start away is still inside",
     LOCAL, 23, "tests.unit.core.test_sessionplace",
     "go on without the record: `AGENTWARE_TEAM=ui agentware recall` in a chat of ops "
     "then reads the notes of ui"),
    ("kb:the-record-has-one-answer-in-two-languages", "kb_integrity",
     "`scripts/aw-record` reads the start record for shell programs: the same folder or "
     "the same refusal as `core.mayuse` for reading, and no if Python cannot start",
     LOCAL, 24, "tests.integration.test_record_twin",
     "let bash take a memory whose id is another one: the hooks then log into another "
     "team than the chat works for"),
    ("kb:hooks-and-loop-ask-the-session-too", "kb_integrity",
     "`scripts/aw-knowledge-dir` says the folder or the refusal of the Python lookup; "
     "after a refusal no hook writes a file and no run begins",
     LOCAL, 24, "tests.integration.test_session_shell",
     "let the hooks take a refusal for \"there is no memory\": the prompts then go into "
     "the engine folder"),
    ("kb:a-job-has-a-record-of-its-own", "kb_integrity",
     "A child that needs another memory or engine on purpose gets a start record "
     "(`core.jobrecord`), and only for a memory that this very process has made",
     LOCAL, 23, "tests.unit.core.test_jobrecord",
     "take any folder for a job: a lane then works in the memory of another team"),
    ("kb:the-logs-of-a-session-are-private", "kb_integrity",
     "Prompts, chat texts, the tool log and the metrics of a session go to the private "
     "files of its team (`core.kblayout.logs_dir`, `scripts/aw-knowledge-dir logs`), "
     "never into the memory, which others can read",
     LOCAL, 25, "tests.unit.core.test_kblayout",
     "ask only for the memory: a pushed link publishes what was typed in the chat"),
    ("kb:every-report-reads-the-old-logs-and-the-new", "kb_integrity",
     "Usage, retrieval, loop and night reports, the dashboard, the miner and the queue "
     "of preferences read the private logs and those of before below the memory",
     LOCAL, 25, "tests.integration.test_private_logs",
     "read only the first place: after the switch every number stands still"),
    ("kb:a-refusal-ends-the-command", "kb_integrity",
     "Every command of the parser ends with its refusal and exit code 125 if the session "
     "may not use the memory, also if some part of it took that for \"no memory\"; no file "
     "changes",
     LOCAL, 23, "tests.integration.test_session_lookup",
     "forget a refusal that was caught on the way: the command says 0 and has read or "
     "saved nothing"),
    ("cli:the-words-arrive-as-they-were-typed", "kb_integrity",
     "No shortened option on any level, `--team` and `--repo` before each command, and "
     "`--args-file`, whose words arrive byte for byte (`core.cmdline`); a note is not "
     "saved into the default team if there are several",
     LOCAL, 27, "tests.unit.core.test_cmdline",
     "take any file for `--args-file`: a file of the person is deleted after the command"),
    ("cli:memfor-opens-a-chat", "kb_integrity",
     "`memfor [FOLDER]` decides, writes the record and becomes the harness, or waits for "
     "it on Windows; it gets the variables outside without one named list, and a wrong "
     "word leaves no file behind (`ops.startcmd`)",
     LOCAL, 28, "tests.unit.ops.test_startcmd",
     "let the variables of the calling shell through: a surrounding chat and an old "
     "team name reach the new one"),
    ("kb:every-other-memory-is-closed", "kb_integrity",
     "What a session may not read (`ops.closedplaces`): the other teams of my "
     "repository, its history, every other repository, the flat memory, the private "
     "files and the skills of other teams, never a folder that holds my own notes",
     LOCAL, 29, "tests.unit.ops.test_closedplaces",
     "close a folder as a whole although my notes lie in it: the session cannot read "
     "its own memory any more"),
    ("kb:the-status-says-wall-or-guard", "kb_integrity",
     "`memfor status` (`ops.statuscmd`): the team, the memory, what is not in git or not "
     "sent and why, and what closes the other memories to this chat; it says \"wall\" "
     "only if nothing is known that leads out",
     LOCAL, 22, "tests.unit.ops.test_statuscmd",
     "call a chat that was opened before the sandbox was on closed by a wall: the person "
     "trusts a lock that is not there"),
    ("kb:a-harness-is-opened-locked", "kb_integrity",
     "The options, variables and files of one start (`ops.harnessopts`): the "
     "hand-over, the closed places, no memory of the harness's own; no file of the "
     "person is changed, and a word that would undo the lock is refused",
     LOCAL, 29, "tests.unit.ops.test_harnessopts",
     "let `--settings` through: only the last one counts, and Claude Code opens "
     "without a lock"),
    ("kb:the-gate-knows-whose-chat-it-is", "kb_integrity",
     "The hook of a start in Claude Code (`scripts/hooks/gate.sh`, `ops.gate`): it "
     "notes the chat, asks the checks before each prompt, and with another memory a "
     "chat that nobody knows never reaches the model; one memory is never stopped",
     LOCAL, 30, "tests.unit.ops.test_gate",
     "let a chat without a chat file go on: an old chat of another team is continued "
     "with the notes of this one"),
    ("kb:a-command-names-no-other-memory", "kb_integrity",
     "What a tool call names (`ops.namedplaces`): another memory in any spelling, a "
     "search from above one, the history of all teams and the chats of others are "
     "refused; a guard, no wall",
     LOCAL, 30, "tests.unit.ops.test_namedplaces",
     "look only at the full path: a relative path and a link lead into the other "
     "memory"),
    ("kb:codex-shows-only-one-memory", "kb_integrity",
     "The permission profile for Codex (`ops.codexopts`): what is open is named, never "
     "what is closed, so that a rule still lets `agentware learn` out; the engine and "
     "the notes can only be read, a leading chat writes nothing",
     LOCAL, 31, "tests.unit.ops.test_codexopts",
     "build on `:workspace` with another memory there: the whole drive is open for "
     "reading"),
    ("cli:a-text-on-windows-comes-from-a-file", "kb_integrity",
     "scripts/agentware.cmd and scripts/memfor.cmd start our programs from PowerShell and "
     "`cmd`; learn, decide, relate and prefer are refused there without `--args-file`",
     LOCAL, 33, "tests.unit.core.test_cmdline",
     "take the text from the line: after a line break the rest of a note is lost, and it "
     "is still reported as saved"),
    ("kb:a-new-memory-is-ready-or-not-there", "kb_integrity",
     "One function makes a memory (`ops.memorymake`): repository, member list, folder, "
     "id, templates and today's form, in one commit; whoever calls again goes on where a "
     "kill has cut, and nobody else's folder is touched",
     LOCAL, 22, "tests.unit.ops.test_memorymake",
     "leave out `.initialized`: the first chat of a new memory hears FIRST_RUN and is "
     "sent into the onboarding"),
    ("cli:memfor-setup", "kb_integrity",
     "`memfor setup` (`features.placesetup`): on an empty computer one question and then "
     "there is a memory, on another one only what is missing; it looks and asks before it "
     "writes, and a no has changed nothing",
     LOCAL, 22, "tests.unit.features.test_placesetup",
     "let it run in a chat: an agent could then name another default memory, or send the "
     "notes to a public address"),
    ("kb:a-memory-is-entered-with-one-id-everywhere", "kb_integrity",
     "An existing memory is entered (`features.setuprepo`): the id of a team is calculated, "
     "so that every computer writes the same one, nobody is added to the member list, and a "
     "branch that is not clear is asked about, never guessed",
     LOCAL, 22, "tests.unit.features.test_setuprepo",
     "calculate the id in a clone without its beginning: this computer then calls the team "
     "by another id than all the others"),
    ("kb:a-second-copy-goes-to-an-empty-place", "kb_integrity",
     "`--address` (`features.setupcopy`) sends one branch, the noted one, to a place where "
     "nothing else lies, and to one that everybody can read only with `--public`",
     LOCAL, 22, "tests.unit.features.test_setupcopy",
     "do not ask the server without a login: the notes of a person then stand open to "
     "everybody"),
    ("kb:setup-leaves-what-was-there", "kb_integrity",
     "`memfor setup` on a computer where memfor is in use (`features.setupfound`, "
     "`features.placesetup`) shows what it found, takes one yes, and changes no shell file, "
     "no hook and no byte of config.env; an old memory without teams stays the one that "
     "commands use; without settings.json everything is as before",
     LOCAL, 22, "tests.integration.test_setup_old_memory",
     "enter the team before the old memory is noted: the team becomes the default, and "
     "every command of before writes into another memory"),
    ("cli:memfor-setup-harness", "kb_integrity",
     "`memfor setup harness claude|codex` (`features.setupharness`) opens one chat in Claude "
     "Code and says if the hook of memfor did not run in it; for Codex it writes one file of "
     "our own, tried with Codex before it counts, and changes nothing of the person",
     LOCAL, 22, "tests.unit.features.test_setupharness",
     "do not look for the mark of the gate: with hooks switched off every chat then opens "
     "and can save nothing"),
    ("kb:only-our-programs-leave-the-sandbox", "kb_integrity",
     "The rule file of Codex (`ops.codexrules`) names the words that save and the two "
     "programs they may start; a start says so if the file is missing or old",
     LOCAL, 22, "tests.unit.ops.test_codexrules",
     "leave out `host_executable`: a program called agentware in a project then runs "
     "outside of the sandbox without a question"),
    ("kb:no-word-names-a-place-in-another-memory", "kb_integrity",
     "In a session every option and free word that names a file or a folder is looked at "
     "before the command runs (`core.placewords`): another memory is refused, an ordinary "
     "folder goes through, but not as the memory itself",
     LOCAL, 38, "tests.unit.core.test_placewords",
     "look at no word: `ingest --path` copies the notes of another team into this one"),
    ("kb:no-row-and-no-link-leads-into-another-memory", "kb_integrity",
     "A file that the index names, or that a walk through a folder finds, is refused if it "
     "lies in another memory (`sessionplace.may_open`, `may_read`)",
     LOCAL, 38, "tests.integration.test_lock_reading",
     "open what the index names: a row with `..` prints the note of another team"),
    ("kb:an-approved-skill-belongs-to-one-team", "kb_integrity",
     "Every entry of the skill lock file says whose it is (`features.skillowner`): a sync "
     "touches only its own, and a second team with a skill of the same name is refused",
     LOCAL, 22, "tests.unit.features.test_skillowner",
     "take every entry for the own one: the sync of one team removes the approved "
     "skills of the other"),
    ("kb:a-chat-does-not-move-a-terminal", "kb_integrity",
     "`init` in a chat makes the folder and leaves the settings of the computer alone, as "
     "`config --set-knowledge-dir` does there: a plain terminal goes on in its own memory",
     LOCAL, 22, "tests.unit.features.test_setupcmd",
     "write the settings in a chat too: the next plain terminal saves into the folder that "
     "an agent has made"),
    ("cli:one-door-opens-a-harness", "kb_integrity",
     "Every place in the engine that starts a program is known, and a chat is opened in one "
     "of them only (`ops.startcmd`): `open_child` where a start waits, on Windows",
     LOCAL, 22, "tests.gates.test_one_harness_door",
     "open Claude Code from a second place: it has no record and no lock"),
    ("cli:a-run-belongs-to-one-memory", "kb_integrity",
     "`./agentware.sh` (`scripts/loop/record.sh`, `ops.runstart`) decides whose memory it is "
     "before it makes anything, writes a record of its own (KIND=run) and opens each step "
     "with the options of a start; a step in the other program has a record of its own",
     LOCAL, 22, "tests.unit.ops.test_runstart",
     "use the one record for both programs: a step in Codex then works all its time and "
     "every save is refused"),
    ("cli:a-run-ends-without-our-hook", "kb_integrity",
     "A run whose Claude Code opened without the hook of memfor ends after that step and "
     "says so (`ops.runstart` check), and so does one whose step was refused",
     LOCAL, 22, "tests.unit.ops.test_runstart",
     "do not look for the chat that the hook notes: the run goes on and nothing that it "
     "finds is saved"),
    ("cli:a-run-without-its-plan-has-failed", "kb_integrity",
     "A plan.md that is gone ends a run with an error (`scripts/loop/markers.sh`), and the "
     "gates at its end ask in the memory with which it began",
     LOCAL, 22, "tests.integration.test_loop_guards",
     "answer 0 open tasks for a plan that is not there: the run says that it is complete"),
    ("cli:org-lint-stops-nobody-for-a-neighbour", "kb_integrity",
     "What `org lint` finds in the files of another team is a warning for mine, and a "
     "session looks at its own team only",
     LOCAL, 22, "tests.unit.ops.test_orglint",
     "count the mistakes of every team: the runs of all teams stand still until one of "
     "them has mended its file"),
    ("cli:the-night-visits-every-memory", "kb_integrity",
     "`dream` and `tick` of a scheduler go to each of my teams (`ops.nightround`), each with "
     "a start record of its own (KIND=job), and to a memory of the old kind without one",
     LOCAL, 22, "tests.unit.ops.test_nightround",
     "let the default hold at night too: the other teams are never tended"),
    ("cli:no-update-under-an-open-session", "kb_integrity",
     "The updater waits while a chat or a run of whatever team is alive "
     "(`core.startrecord.any_start_alive`)",
     LOCAL, 22, "tests.unit.core.test_startrecord",
     "look for runs in one memory only: a chat of another team gets a new engine while it "
     "works"),
)

START_PROBES = {
    "kb:a-chat-does-not-move-a-terminal": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/setupcmd.py",
        "find": "    points = not (place and place.team_id)\n",
        "replace": "    points = True\n"
    },
    "cli:one-door-opens-a-harness": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/statuscmd.py",
        "find": "import os\n",
        "replace": "import os\nimport subprocess\n\n\ndef _second():\n    subprocess.run([\"claude\"])\n"
    },
    "kb:no-word-names-a-place-in-another-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/placewords.py",
        "find": "                sessionplace.may_read(place)\n",
        "replace": "                pass\n"
    },
    "kb:no-row-and-no-link-leads-into-another-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/sessionplace.py",
        "find": "        if not real.startswith(memory + os.sep):\n",
        "replace": "        if False:\n"
    },
    "kb:a-process-is-its-number-and-its-start": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/livingprocs.py",
        "find": "    if words[0] in (b\"Z\", b\"X\", b\"x\"):",
        "replace": "    if False:"
    },
    "kb:a-record-is-whole-and-mine-or-refused": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/startrecord.py",
        "find": "            if not _private(about):",
        "replace": "            if False:"
    },
    "kb:a-session-uses-one-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/mayuse.py",
        "find": "    if known != record[\"TEAM_ID\"]:",
        "replace": "    if False:"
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
        "find": "            if words:  # an empty one",
        "replace": "            if words and words[0]:  # an empty one"
    },
    "kb:the-first-word-decides-the-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/whichteam.py",
        "find": "        if mayuse.bound(q.record, q.typed._asdict(), q.command):",
        "replace": "        if True:"
    },
    "kb:a-chat-from-before-is-told-where-its-notes-go": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/whichteam.py",
        "find": "    words = [\"memfor\"] + ([] if by_itself else",
        "replace": "    words = [\"memfor\"] + ([] if True else"
    },
    "kb:every-lookup-asks-the-session-first": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/config/whichteam.py",
        "find": "    mayuse.not_lost(q.command)\n",
        "replace": ""
    },
    "kb:the-record-has-one-answer-in-two-languages": {
        "kind": "replace",
        "path": "scripts/aw-record",
        "find": "  [ \"$REPLY\" = \"$AW_RECORD_TEAM_ID\" ] || _aw_record_no \"id gone\"",
        "replace": "  return 0"
    },
    "kb:hooks-and-loop-ask-the-session-too": {
        "kind": "replace",
        "path": "scripts/hooks/common.sh",
        "find": "    aw_refused || printf '%s' \"$AW_REPO_ROOT/.agentware-logs\"",
        "replace": "    printf '%s' \"$AW_REPO_ROOT/.agentware-logs\""
    },
    "kb:the-logs-of-a-session-are-private": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/kblayout.py",
        "find": "    if place is not None and place.team_id \\\n",
        "replace": "    if False and place.team_id \\\n"
    },
    "kb:every-report-reads-the-old-logs-and-the-new": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/kblayout.py",
        "find": "        found.append(private)\n",
        "replace": "        pass\n"
    },
    "kb:a-job-has-a-record-of-its-own": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/jobrecord.py",
        "find": "    if root in _made:",
        "replace": "    if True:"
    },
    "kb:a-refusal-ends-the-command": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/cmdline.py",
        "find": "        if self.command.refused:",
        "replace": "        if False:"
    },
    "cli:the-words-arrive-as-they-were-typed": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/cmdline.py",
        "find": "    if not _FILE_NAME.fullmatch(name):",
        "replace": "    if False:"
    },
    "cli:memfor-opens-a-chat": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/startcmd.py",
        "find": "                known in _GONE or known.startswith(_GONE_BEGINNINGS)\n",
        "replace": "                False\n"
    },
    "kb:every-other-memory-is-closed": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/closedplaces.py",
        "find": "        if not any(below(k, place) for k in self.keep):",
        "replace": "        if True:"
    },
    "kb:a-harness-is-opened-locked": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/harnessopts.py",
        "find": "        if name in _CLAUDE_NEVER:",
        "replace": "        if False:"
    },
    "kb:the-gate-knows-whose-chat-it-is": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gate.py",
        "find": "    known = startrecord.chat(number)\n    if not known and case.strict:",
        "replace": "    known = startrecord.chat(number)\n    if False:"
    },
    "kb:a-command-names-no-other-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/namedplaces.py",
        "find": "        if any(_below(real, place) for place in lock.closed + lock.written):",
        "replace": "        if False:"
    },
    "kb:the-status-says-wall-or-guard": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/harnessopts.py",
        "find": "    if now == \"wall\" and lock != \"wall\":",
        "replace": "    if False:"
    },
    "kb:codex-shows-only-one-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/codexopts.py",
        "find": "        profile = {}\n",
        "replace": "        profile = {\"extends\": \":workspace\"}\n"
    },
    "cli:a-text-on-windows-comes-from-a-file": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/cmdline.py",
        "find": "        if places != [at] or len(self.typed) > behind:",
        "replace": "        if False:"
    },
    "kb:a-new-memory-is-ready-or-not-there": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/memorymake.py",
        "find": "    initialized(folder, me)\n    # Written",
        "replace": "    # Written"
    },
    "cli:memfor-setup": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/placesetup.py",
        "find": "            _by_a_person(line)\n",
        "replace": "            pass\n"
    },
    "kb:a-memory-is-entered-with-one-id-everywhere": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/setuprepo.py",
        "find": "teamid.calculate(first, team, shallow)",
        "replace": "teamid.calculate(first, team)"
    },
    "kb:a-second-copy-goes-to-an-empty-place": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/setupcopy.py",
        "find": "    if not wish.public:\n        _nobody_else",
        "replace": "    if False:\n        _nobody_else"
    },
    "kb:setup-leaves-what-was-there": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/placesetup.py",
        "find": "            entry.do(before.edit, ask=_may_ask(words))\n",
        "replace": "            entry.do(ask=_may_ask(words))\n"
    },
    "cli:memfor-setup-harness": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/setupharness.py",
        "find": "    if not _has_mark(number, record):",
        "replace": "    if False:"
    },
    "kb:only-our-programs-leave-the-sandbox": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/codexrules.py",
        "find": "        + [\"host_executable(name=%s, paths=[%s])\"",
        "replace": "        + [\"# %s %s\""
    },
    "cli:a-run-belongs-to-one-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/runstart.py",
        "find": "    if harness == record[\"HARNESS\"] and record[\"KIND\"] != \"chat\":",
        "replace": "    if True:"
    },
    "cli:a-run-ends-without-our-hook": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/runstart.py",
        "find": "    if opened and not _has_a_chat(",
        "replace": "    if False and not _has_a_chat("
    },
    "cli:a-run-without-its-plan-has-failed": {
        "kind": "replace",
        "path": "scripts/loop/markers.sh",
        "find": "  [[ -f \"$DOCS_DIR/plan.md\" && -s \"$DOCS_DIR/plan.md\" ]] || return 1",
        "replace": "  true"
    },
    "cli:org-lint-stops-nobody-for-a-neighbour": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/orglint.py",
        "find": "    if mine in team_names:",
        "replace": "    if False:"
    },
    "cli:the-night-visits-every-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/nightround.py",
        "find": "    if os.environ.get(_VISIT) or not whichteam.nobody_says():",
        "replace": "    if True:"
    },
    "cli:no-update-under-an-open-session": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/startrecord.py",
        "find": "                 if record[\"KIND\"] != \"job\" and alive(record, sight) != ENDED), None)",
        "replace": "                 if False), None)"
    },
    "kb:an-approved-skill-belongs-to-one-team": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/skillowner.py",
        "find": "            mine = entry[FIELD] == lock.team",
        "replace": "            mine = True"
    }
}
