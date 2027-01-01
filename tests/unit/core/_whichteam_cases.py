"""The 106 cases of the reference model, and where each of them is judged.

They come from the lab of the design (`judge/cases.py`), where a small model of
memfor answered them. Five tables hold every case once, by its old name:

  JUDGED   asked in `test_whichteam.py`. Where the model and the design differ, the
           design counts; a comment says so.
  INSIDE   a save or a start inside a session whose record, chat or place is not what
           it should be; judged there too, by both questions: which team is meant, and
           may this place be used.
  LINES    a line that is wrong before anybody asks for a team; judged beside the parser
           that reads it, by the task that built it.
  OTHERS   belongs to another task of the same plan: its number stands behind it.
  LATER    belongs to a word that a later plan brings: `resume` and the setting of a
           project (plan 2), `loop start` (plan 1).

The session of a case: "alive" (its process runs), "ended" (its process has ended), or
"none", a terminal of the person's own.
"""

NONE, ALIVE, ENDED = "none", "alive", "ended"

#: (name, world, session, the line as typed, variables, what must come out). A text is
#: the choice, `repository/team why`; a list is a refusal that says all of this. In a
#: variable `{tmp}` is the folder of the test.
JUDGED = (
    ("1 nothing set up", "empty", NONE, "memfor", {},
     ["nothing is set up on this computer yet", "Nothing was started."]),
    ("3 the daily start", "one", NONE, "memfor", {}, "memories/personal default"),
    # The model said "would go to personal"; D 4, 3: a wrong name makes nothing.
    ("60 one team, own terminal, a script names its own folder", "one", NONE,
     "agentware learn t0", {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/test-memory"},
     ["there is no memory at", "(AGENTWARE_KNOWLEDGE_DIR)", "Nothing was saved."]),
    ("one team, own terminal", "one", NONE, "agentware learn t0", {},
     "memories/personal default"),
    ("12 mistyped team", "one", NONE, "memfor --team persnal", {},
     ['there is no team "persnal" on this computer.',
      "Did you mean:  memfor --team personal", "team create persnal"]),
    ("12 the same by variable", "one", NONE, "memfor", {"MEMFOR_TEAM": "persnal"},
     ['"persnal" on this computer (MEMFOR_TEAM).', "Did you mean:  memfor --team personal"]),
    ("7 harness not set up", "one", NONE, "memfor --harness codex", {},
     ["Codex is not set up for memfor.", "memfor setup harness codex",
      "Or start:   memfor --harness claude"]),
    ("7 set up, program gone", "program gone", NONE, "memfor", {},
     ["Codex is set up, but the program is not at", "memfor setup harness codex"]),
    ("9 mistyped harness", "one", NONE, "memfor --harness cluade", {},
     ['there is no harness "cluade". Did you mean:  memfor --harness claude']),
    ("9 old value by variable", "one", NONE, "memfor", {"MEMFOR_HARNESS": "gemini"},
     ['there is no harness "gemini" (MEMFOR_HARNESS).', "memfor --harness claude"]),
    ("16 path as a team", "one", NONE, "memfor --team ../../x", {},
     ['there is no team "../../x"', "team create NAME"]),
    ("30 memory folder moved", "one, moved", NONE, "memfor", {},
     ["your memory memories is not at", "setup repo memories NEW-FOLDER"]),
    ("30 the same again, no ghost", "one, moved", NONE, "memfor", {}, ["is not at"]),
    ("settings cannot be read", "broken settings", NONE, "memfor", {},
     ["settings.json cannot be read"]),
    # --- several teams, repositories, harnesses
    ("10 one start for another team", "several", NONE, "memfor --team ops", {},
     "work/ops typed"),
    ("10 the next plain start", "several", NONE, "memfor", {}, "memories/personal default"),
    ("15 one name, two repositories", "several", NONE, "memfor --team ui", {},
     ['you have 2 teams called "ui". Say which one:', "memfor --team client/ui",
      "memfor --team work/ui"]),
    ("15 the full name", "several", NONE, "memfor --team=client/ui", {}, "client/ui typed"),
    ("15 the same by variable", "several", NONE, "memfor", {"MEMFOR_TEAM": "ui"},
     ['called "ui" (MEMFOR_TEAM)', "memfor --team work/ui"]),
    # The model named the way to join. D 4: only my own teams are known.
    ("14 not a member", "several", NONE, "memfor --team black", {},
     ['there is no team "black" on this computer.', "Your teams:"]),
    ("variable", "several", NONE, "memfor", {"MEMFOR_TEAM": "ops"}, "work/ops variable"),
    ("empty variable", "several", NONE, "memfor", {"MEMFOR_TEAM": ""},
     "memories/personal default"),
    ("18 typed settles it", "several", NONE, "memfor --team ops",
     {"MEMFOR_TEAM": "personal"}, "work/ops typed"),
    # The model compared the variable with the default. D 4: the variable stands above
    # it and decides.
    ("58 old variable, other place", "several", NONE, "memfor",
     {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/work/teams/ops"}, "work/ops variable"),
    # The folder of the repository is missing, not that of the team: only its own variable
    # can put that right. Before, this named AGENTWARE_TEAM, the wrong one.
    ("58 old variables, unknown place", "several", NONE, "memfor",
     {"AGENTWARE_ORG_ROOT": "{tmp}/nowhere", "AGENTWARE_TEAM": "x"},
     ["there is no memory at", "(AGENTWARE_ORG_ROOT)"]),
    ("58 old variable, same place", "several", NONE, "memfor",
     {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/memories/teams/personal"},
     "memories/personal variable"),
    ("58 typed beats the old variable", "several", NONE, "memfor --team work/ui",
     {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/work/teams/ops"}, "work/ui typed"),
    ("no default", "no default", NONE, "memfor", {},
     ["you have 4 teams. Say which one:", "memfor --team client/ui",
      "memfor --team personal", "memfor --team ops", "memfor --team work/ui"]),
    # --- inside a chat
    ("40 plain memfor keeps the team of the chat, not of the project, not the default",
     "several", ALIVE, "memfor", {}, "work/ops chat"),
    ("40 a variable set inside the chat that names another team", "several", ALIVE,
     "memfor", {"MEMFOR_TEAM": "personal"},
     ["MEMFOR_TEAM=personal is set inside this session, but the session belongs to ops.",
      "Nothing was started."]),
    ("26 a note for another team, by variable", "several", ALIVE, "agentware learn v1",
     {"MEMFOR_TEAM": "personal"}, ["the session belongs to ops.", "Nothing was saved."]),
    # The model opened the other team. D 4, 1: a session is locked (M7).
    ("41 typed team in a chat", "several", ALIVE, "memfor --team client/ui", {},
     ["this session is locked to ops, Claude Code.", 'You asked for team "client/ui".',
      "memfor --team client/ui", "Nothing was started."]),
    ("save in a chat", "several", ALIVE, "agentware learn n1", {}, "work/ops chat"),
    ("26 save for another team in a chat", "several", ALIVE,
     "agentware --team personal learn n2", {},
     ["this session is locked to ops", "agentware --team personal learn n2",
      "Nothing was saved."]),
    ("52 terminal of an ended chat, other default", "several", ENDED, "memfor", {},
     ["opened by a session that has ended", "memfor --team ops"]),
    ("52 typed settles it", "several", ENDED, "memfor --team personal", {},
     "memories/personal typed"),
    # --- saving
    ("own terminal, several teams", "several", NONE, "agentware learn t1", {},
     ["you have 4 teams. Say where this goes:", "agentware --team ops learn t1",
      "Nothing was saved."]),
    ("own terminal, named", "several", NONE, "agentware --team ops learn t2", {},
     "work/ops typed"),
    ("own terminal, by variable", "several", NONE, "agentware learn t3",
     {"MEMFOR_TEAM": "ops"}, "work/ops variable"),
    ("58 own terminal, an old variable names another folder", "several", NONE,
     "agentware learn t5",
     {"MEMFOR_TEAM": "ops", "AGENTWARE_KNOWLEDGE_DIR": "{tmp}/work/teams/ui"},
     ["MEMFOR_TEAM says ops, AGENTWARE_KNOWLEDGE_DIR says work/ui. Say it once:",
      "agentware --team ops learn t5"]),
    ("58 the same, team typed", "several", NONE, "agentware --team ops learn t6",
     {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/work/teams/ui"}, "work/ops typed"),
    # The model refused. D 6.1: until plan 3b a chat without a record is an old start.
    ("48 chat without memfor", "several", NONE, "agentware learn t4",
     {"CLAUDECODE": "1", "MEMFOR_TEAM": "ops"}, "work/ops variable"),
    ("settings file broken: a start", "broken settings", NONE, "memfor", {},
     ["settings.json cannot be read", "Nothing was started."]),
    ("settings file broken: an open chat goes on", "broken settings", ALIVE,
     "agentware learn h3", {}, "work/ops chat"),
    ("46 the same, right team", "several", NONE,
     "memfor --team ops -- --resume chat-0001", {}, "work/ops typed"),
    # --- renamed, replaced, copied, gone
    # The model knew only the new name. D 4: the name in my settings, then the id.
    ("33 the old name typed", "renamed", NONE, "memfor --team ops", {}, "work/ops typed"),
    ("a team made by an older memfor", "legacy", NONE, "memfor --team legacy", {},
     ['there is no team "legacy" on this computer.', "Your teams:"]),
    # The model stopped everything. D 7.1: copies in other repositories do not matter.
    ("32 the same repository twice", "copied", NONE, "memfor", {},
     "memories/personal default"),
    ("31 one repository gone, plain", "client gone", NONE, "memfor", {},
     "memories/personal default"),
    ("31 the missing one", "client gone", NONE, "memfor --team client/ui", {},
     ['the repository "client" is not at', "setup repo client NEW-FOLDER"]),
)

#: (name, session, the line as typed, what is wrong, what must come out). In a session
#: of work/ops in the world "several". What is wrong: a word that the test knows, or
#: the variables that were set. As in the model only MEMFOR_START is handed over.
INSIDE = (
    ("record is gone", ENDED, "memfor", {"MEMFOR_START": "{record}x"},
     ["has lost its start record", "Nothing was started."]),
    ("record from elsewhere", ENDED, "memfor", {"MEMFOR_START": "{tmp}/evil.env"},
     ["has lost its start record", "Nothing was started."]),
    ("a half record", ALIVE, "agentware learn h1", "half",
     ["has lost its start record", "Nothing was saved."]),
    ("60 a test inside a chat names its own folder", ALIVE, "agentware learn t5",
     {"AGENTWARE_KNOWLEDGE_DIR": "{tmp}/test-memory"},
     ["AGENTWARE_KNOWLEDGE_DIR=", "but the session belongs to ops."]),
    ("another copy of the engine", ALIVE, "agentware learn t6", "engine",
     ["belongs to another copy of memfor"]),
    ("note outside of the memory", ALIVE, "agentware learn x", "outside",
     ["belongs to another team. This session is locked to ops."]),
    ("note through a link into another team", ALIVE, "agentware learn x", "link",
     ["belongs to another team. This session is locked to ops."]),
    # The model compared the lines of the record with each other. D 6.1, 3: the id.
    ("a record changed to the folder of another team", ALIVE, "agentware learn h2",
     "folder", ["does not carry the id of ops any more", "memfor --team ops"]),
    # The model named the new name. D 3.3, M12: the folder is not this team's any more.
    ("33 open chat after a rename", ALIVE, "agentware learn r1", "rename",
     ["does not carry the id of ops any more"]),
    ("33 another team took the old name", ALIVE, "agentware learn r2", "replaced",
     ["does not carry the id of ops any more"]),
)

#: Task of this plan -> (name, the words as typed, exit code, what must come out).
#: 27 in `test_cmdline.py`, 28 in `test_startcmd.py`: one team, personal, and both
#: programs; the folder of the terminal is `code`, in it lies `shop`.
LINES = {
    # The model spoke of memfor alone; a wrong line of agentware ends with 2, as before.
    27: (("--team without a name", ["agentware", "--team"], 2, ["expected one argument"]),
         # The model refused it. D 3.2, 5: the last one counts, as in every parser.
         ("--team twice", ["agentware", "--team", "personal", "--team", "x", "recall", "q"],
          125, ['there is no team "x" on this computer.', "Your teams:  personal"]),
         ("shortened option", ["agentware", "--te", "personal", "recall", "q"], 2,
          ["agentware: error: "])),
    28: (("5 a word that is a folder", ["memfor", "shop"], 125,
          ["The folder:  memfor ./shop"]),
         ("5 the folder with a slash", ["memfor", "./shop"], 0,
          ["memfor: shop, Claude Code."]),
         ("5 the folder as the shell completes it", ["memfor", "shop/"], 0,
          ["memfor: shop, Claude Code."]),
         ("5 a word that is a team", ["memfor", "personal"], 125,
          ["The team:  memfor --team personal"]),
         ("5 a word that is a harness", ["memfor", "codex"], 125,
          ["The harness:  memfor --harness codex"]),
         ("5 a word that is nothing", ["memfor", "banana"], 125, ["with a slash"]),
         ("5 a mistyped command", ["memfor", "stauts"], 125,
          ["Did you mean:  memfor status"]),
         ("6 a question", ["memfor", "why", "does", "the", "login", "fail"], 125,
          ["With a first message:  memfor -- 'why does the login fail'"]),
         ("6 a sentence in quotes", ["memfor", "fix the header"], 125,
          ["memfor -- 'fix the header'"]),
         ("6 first message for the harness", ["memfor", "--", "fix the header"], 0,
          ["memfor: code, Claude Code."]),
         # The model knew options of an older draft. Now they are words like any other.
         ("no --store", ["memfor", "--store", "work"], 125,
          ["there is no option --store."]),
         ("no --personal", ["memfor", "--personal"], 125, ["memfor --team personal"]),
         ("no --codex", ["memfor", "--codex"], 125, ["memfor --harness codex"]),
         ("option of the harness", ["memfor", "--model", "opus"], 125,
          ["memfor -- --model opus"]),
         ("other variables of the project are taken out", ["memfor"], 0,
          ["memfor: code, Claude Code."])),
}

#: Task of this plan -> (name, session). Each becomes a test of that task.
OTHERS = {
    29: (("own --settings", NONE),),
    30: (("start of a chat", ALIVE), ("the next prompt of that chat", ALIVE),
         ("the same chat opened for another team", ALIVE),
         ("46 the chat with the harness' own word, other team", NONE),
         ("hook after a rename", ALIVE)),
    31: (("codex: ours last, after its own words", NONE),),
}

#: Plan -> (name, session).
LATER = {
    1: (("43 the plan leads to its team, not the default", NONE),  # D 4 turns it round
        ("plan of today without Team-id", NONE), ("44 same plan name in two teams", NONE),
        ("with the team", NONE), ("plan copied to another team", NONE),
        ("old plan in the wrong team", NONE), ("copy inside the team", NONE),
        ("in a chat: a plan of another team", ALIVE), ("in a chat: typed", ALIVE),
        ("no such plan", NONE)),
    2: (("project setting, from a subfolder", NONE),
        ("42 project setting in a git worktree", NONE), ("typed beats the project", NONE),
        ("18 variable against project", NONE), ("variable and project agree", NONE),
        ("45 the last chat of this folder, default is another team", NONE),
        ("45 by number, from elsewhere", NONE), ("resume with another team", NONE),
        ("resume, unknown chat", NONE), ("resume, none here", NONE),
        ("33 the chat goes on under the new name", NONE)),
}
