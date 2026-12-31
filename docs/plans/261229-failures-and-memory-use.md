# Metrics, part 4: failures, use of the memory, skills

- **Plan:** `261229-failures-and-memory-use`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan, which is part 4 of 7 of the metrics. It is built on
  part 3, `261229-loop-numbers`

## Goal

The summary of a day also says what went wrong for the agent, whether the memory was used, and which skills.
Like parts 2 and 3 it ships **switched off for everybody**, and nothing is sent. It reads the copies of the
chats that memfor makes today and writes nothing.

| Number | What it says |
|---|---|
| Failed actions | by group of tool and kind of failure |
| The same failure again | in the same chat |
| After a failure | what the agent did next |
| Stopped from outside | limit, login or network |
| Chats with an opened note | a search showed the note, then the agent opened it |
| Older notes opened | notes from before the chat |
| Empty searches | nothing in the memory about it |
| Skills used | by name only if memfor ships them |

Done means:

- [x] As shipped no chat is opened, and no output, exit code or file differs from part 3.
- [x] A made-up day equals the numbers worked out by hand.
- [x] On real chats the numbers equal a separate script, and samples looked at by hand are right.
- [x] A "no" of the person is not counted as a failure.
- [x] No command, error text, path, name of a note, project, server or own skill, and no id is in the
      summary or in a file.
- [x] No hook, prompt, rule, agent or file of the loop changed; the search for lessons stays as it is.
- [x] No test was skipped or made weaker, and the suite has no new failure.

Not part of this plan: whether skills and notes help (part 5), reports of failures (part 6), and sending
(part 7).

## Does the engine behave differently?

No. While the main switch is off no chat is opened. With it on, only `metrics --summary` says more.

## Design

**One walk.** The logs are large, so they are read once. `usagechats.py` hands each line on to a collector.
It keeps of an action its group, its times, the kind of its failure, the notes and skills it used, and
fingerprints to compare two of them. No text of a command, an answer or an error is kept.

**Actions**

- An action counts once, by the id of its call, on the day (UTC) on which its answer came. One without an
  answer does not count. Helpers' chats count with the chat they belong to.
- Groups: `command`, `read`, `edit`, `search`, `web`, `mcp`, `other`. Never the name of an MCP server.
- Kinds: `exit-code`, `not-found`, `timeout`, `missing-file`, `edit-conflict`, `bad-input`, `other`. They are
  read from the beginning of Claude Code's own answer. The sentences stand in one table with an example each;
  if a version words them anew, `other` rises and nothing breaks.
- A "no" of the person or of a permission rule is no failure. It is counted as `refused`.

**The same again:** the same tool and the same error in the same chat; for files also the same file. The line
that names the error is compared, without times, paths, ids and long numbers. The first line alone would
not do: for a shell command it is only `Exit code 1`.

**After a failure:** the actions of the next message, written when the agent knew of the failure. A search in
the memory is `note`, a web search `web`, exactly the same action `same`, everything else `other`, and
nothing `none`. Whether the agent tried "a new input" or "another way" cannot be told: nearly all actions are
shell commands.

**Stopped from outside:** several stops without an answer between them are one.

**Notes**

- Opened means: the Read tool, or a piece of a shell command that reads and does not write, with the path of a
  note that is in the index. The Read tool alone would show nearly nothing.
- `chatsWithOpenedNote`: the note stood in the answer of a search, and a later message opened it.
- `notesReused`: different notes in a chat that were saved before the day on which the chat began, by
  anybody in the team.
- Chats of the review hardly use the memory and do not count here. Their failures and searches do.
- `emptySearches`: nothing was found, and nothing was left out because it was too long.

**Skills:** the Skill tool, or a `SKILL.md` shown from its first line on, 50 lines or more, once for each
chat. A skill that memfor does not ship is `own`.

```json
"memory": {"searches": 12, "chatsWithSearch": 4, "notesSaved": {"learning": 2},
           "chats": 6, "chatsWithOpenedNote": 3, "notesReused": 2, "emptySearches": 1},
"skills": {"new": {"proposed": 1}, "used": {"modular-development": 2, "own": 1}},
"failures": {"total": 340, "refused": 1, "repeated": 1,
             "actions": {"command": {"exit-code": 3}, "read": {"missing-file": 1}},
             "after": {"note": 1, "other": 3}, "stoppedBy": {"limit": 1}}
```

What did not happen is left out of the real summary. `total` is there as soon as one action was read, so "no
failures" and "nothing known" look different.

**The modules**

| File in `scripts/agentware_lib/ops/metrics/` | What |
|---|---|
| `usagefailures.py` (new) | the collector, the kinds of failures, what came next |
| `usagenotes.py` (new) | which notes and skills were shown, opened and used |
| `usagechats.py` | hands each line of its walk on |
| `usageday.py` | puts the new parts into the summary |

## What cannot be known

- All numbers about notes and skills are lower bounds. `for f in ...; do cat $f` is not seen.
- A note that was deleted or renamed later is missing in the summary of an older day.
- A skill that a person starts with `/name` is no action of the agent.
- A step of a loop that dies at the limit leaves no chat. Part 3 counts it as `emptySteps`.
- Codex writes other logs. There these numbers are missing.
- The same error is not seen as the same if a long number in it grows from six to seven digits: the mask,
  which the search for lessons uses too, takes the longer one for an id.
- A chat is copied at the end of an answer. An answer over midnight is copied after it, so the numbers of a
  day can still grow for some hours. Part 7 must not send a day right after midnight.

## Tasks

- [x] **1. Actions of a day and their failures.** Tests first.
      *Check:* `tests/unit/ops/test_usagefailures.py`; on real chats the numbers of each day equal the
      separate script.
- [x] **2. Notes and skills.** Tests first.
      *Check:* `tests/unit/ops/test_usagenotes.py`; on real chats the same, and ten chats read by hand.
- [x] **3. Into the summary.** Tests first.
      *Check:* `tests/unit/ops/test_usageday_failures.py`; the other reports of `metrics` are the same.
- [x] **4. End-to-end test.** Made-up chats copied by the real stop hook against a summary written down before
      the run; switched off, part 3 and this one against each other; `gate release`.
- [x] **5. Knowledge base.** The notes about the metrics say what is built.

## Test proof

- **Real chats** of one PC, 92 of them with 155 MB: for each of four days, 3,210 actions together, the summary
  equals a separate script that was written before the code. Its rules were corrected on the way,
  each time after looking at the logs themselves. Samples were read by hand: 18 failures, all refusals and 10
  whole chats.
- **Time** for the summary of a day: 1.9 to 2.7 seconds.
- **Every name and text of the made-up days held a marked word.** It is not in the summary.
- The new code was changed in 160 places, one at a time; the tests noticed each change that can make a
  difference.

**One day from beginning to end**, both switches on, in a throw-away memory. The chats lay where Claude Code
keeps its logs, the real stop hook copied them, and the answers of the searches are those of the real `recall`.
The expected summary was written down before the first run and not changed afterwards.

| Chat | What happens in it |
|---|---|
| 1 | began the evening before; ten of its actions fail or are refused, in every kind there is for a command, a file and an edit; it opens a note that a search showed, uses skills, and stops at the limit twice |
| 2 | searches that find nothing, that find a note too long to show, and in the plans; an MCP server, a web page, a search and an agent fail; the network fails; with a helper |
| 3 | an agent of the review |
| 4 | never gets further than the login |
| 5 | only on the day before |
| 6 | PowerShell, a search as JSON, paths of Windows, a note that is only written, a skill of somebody else |

| | By hand | Summary |
|---|---|---|
| Actions, refused, the same failure again | 42, 2, 2 | 42, 2, 2 |
| Failures, in nine groups of tool and kind | 15 | the same 15 |
| After a failure: note, same, web, nothing, other | 2, 1, 2, 2, 8 | 2, 1, 2, 2, 8 |
| Stops: limit, network, login, other | 2, 1, 1, 1 | 2, 1, 1, 1 |
| Chats, with an opened note, older notes, empty searches | 3, 2, 4, 2 | 3, 2, 4, 2 |
| Skills of memfor, `own` | 3, 2 | 3, 2 |

- The day before has its own numbers, and they are right too.
- Moved to yesterday, and with every chat going on today, both days keep their numbers. The new day
  was worked out by hand too, after its failures had been seen once.

**Before against after with the main switch off, in the same folder:** the start hook, 35 commands, the dry run
of the loop and a whole run of the loop, review step included. 99 outputs and files were compared with part 3:
98 are the same, and the one other file is the search cache, which holds a signature of file times. The summary
opens a chat only if both switches are on.

**The search for lessons:** the same 73 events went through the real hooks on part 3, on this version, and on
this version with both switches on and a summary before the search. It proposed the same each time.

**Loops:** the seven starts of the real `agentware.sh` of part 3 still give exactly the summary of part 3.

**Tests on Windows:** the tests of the changed modules and all of `tests/gates`, 80 files with 2,196 tests. One
fails, and it fails without this change too. The whole suite runs once at the end of part 7, for all parts
together. `gate release` passes, and the search over our own notes finds the same as before (0.4792).
Not run: macOS and Linux.

## Decisions

| Decision | Why |
|---|---|
| What came after a failure is judged by the message, not by the place in the log | A message with several actions can stand in the log around the answer of its first one |
| A skill counts if 50 lines or more were shown from the first one on | Every command with the path gave 31, mostly edits; only whole files gave 0; this gave 4 real ones |
| Skills in the memory are no notes | They stand in the index too and would count twice |
| A command is cut only outside of quotes | `grep "a\|b" note.md` was lost otherwise, and with it a third of the opened notes |
| Whether a note is older than its chat is asked by the clock of the PC | The header of a note has the date of that clock |
