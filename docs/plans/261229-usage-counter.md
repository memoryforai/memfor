# Metrics, part 2: the switch, the counter and the summary of a day

- **Plan:** `261229-usage-counter`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan, which is part 2 of 7 of the metrics. It is built on
  part 1, `261229-right-numbers`

## Goal

memfor can count seven things about its own use on the person's computer and add up a day. It is
complete and tested, **and switched off for everybody.** Nothing is sent. There is no address and no
network code in it.

| Number | From |
|---|---|
| Searches, and chats with at least one search | `recall` and `query` |
| Notes saved, by kind | the headers of the notes in the memory |
| Plans made | `plan new` |
| Time for each plan, without the breaks | from `plan new` to the first passed `plan lint` |
| Failed checks before a plan passed | `plan lint` |
| New skills, proposed and approved | `skill propose`, `skill promote` |
| Crashes of memfor itself | any command that ends with an unexpected error |

Done means:

- [x] As shipped nothing is counted, no folder is made, and no output, exit code or file differs from
      before, apart from one new field of the installation record.
- [x] With both switches on, the summary of a made-up day equals the numbers worked out by hand.
- [x] With the choice "no" or "not asked" nothing is written; switching off deletes what was counted.
- [x] No search word, text, name, path or error message is in the folder or in the summary.
- [x] A counter that fails never changes a command.
- [x] No network code, no address, no hook, prompt, rule, agent or loop file changed.
- [x] No test was skipped or made weaker, and the suite has no new failure.

Not part of this plan: the question to the person, sending, and the other metrics. They are parts 3 to 7.

## Does the engine behave differently?

Not while the main switch is off, and that is how it ships. `cli.main` calls the counter after every
command; with the main switch off its first line returns. The counter never raises and never prints.
A command that crashes shows the same error and has the same exit code as before.

One known difference: argparse accepts shortened options. `config --set-us` used to mean
`--set-user-handle`. It is now refused as ambiguous, because `--set-usage-metrics` begins the same way.
Nothing in this repository uses the short form.
`metrics --su` and `metrics --d` were unknown before and are now taken as `--summary` and `--day`.

## Design

**Two switches** (`scripts/agentware_lib/ops/metrics/usageswitch.py`)

| Switch | Who | Value | Where |
|---|---|---|---|
| Main switch | the makers of memfor | off, a constant in the code. For trials `AGENTWARE_USAGE_GATE=1` | the environment or the person's own `config.env` |
| The choice | the person | `yes`, `no`, or not asked yet | `AGENTWARE_USAGE_METRICS`, set by `config --set-usage-metrics on\|off` |

- It counts only if the main switch is on **and** the choice is `yes` **and** `AGENTWARE_METRICS_EMIT` is
  not `0`. Not asked yet counts nothing.
- Both values are read only from the environment and from the person's own file. The `config.env` of a
  checkout is not read for them: a file in a project must never switch the counting on for somebody.
- While the main switch is off, `--help` does not show the three new options
  (`config --set-usage-metrics`, `metrics --summary`, `metrics --day`). The changelog and this document say
  openly that they are there.
- Switching off deletes the numbers at once. Switching on again starts with a new id and a new
  beginning. `on` when it is on already changes nothing.
- If both switches are on and `state.json` is missing or damaged, the first event makes a new one and
  deletes the old lines, because their fingerprints no longer fit.

**What is written.** Folder `usage/` beside `config.env`, readable for this person only, never in a
memory, so git never sees it. `state.json` holds the time of switching on, a random id of its own (not
the one of the installation) and a random key. Each day has one file, `2026-12-29.jsonl`, with one line for
each event, days in UTC:

| Event | Written after | Fields beside the time |
|---|---|---|
| `search` | `recall`, `query` ended with 0 | chat |
| `plan-new` | `plan new` ended with 0, not with `--auto` | plan, chat |
| `plan-check` | `plan lint`, not with `--readiness`, and only if the file is there | plan, passed or not |
| `skill` | `skill propose` for a new skill, `skill promote` | `proposed` or `approved` |
| `crash` | a command that ends with an unexpected error | place in our code, class of the error |

- **Never written:** search words, texts and titles of notes, names of plans, projects, files or skills,
  messages of errors, paths, arguments. A test puts a marked word into the arguments and error texts
  and looks for it in the folder.
- **Plan** is a fingerprint: HMAC-SHA256 of the path with the random key, 16 characters. **Chat** is the
  id of the chat. Both stay on the computer and never stand in a summary.
- **A crash** keeps the innermost place in the engine's own code as `module:function`, and the name of the
  class. A class that is neither Python's nor memfor's becomes `other`. Exits, Ctrl-C and a reader of the
  output that stops early are no crash.
- **Two agents at the same moment:** each line is one write under a lock. It waits at most 200 ms, then the
  line is dropped and never the command.
- **No growth without end:** files older than 35 days are deleted at the first line of a new day; a file
  stops at 1 MB.

**The counter** (`usagecount.py`) has one table: command to event, one row each. The trial search that
memfor runs by itself after an update is not counted.

**The summary** (`usageday.py`) only reads:
`scripts/agentware metrics --summary [--day YYYY-MM-DD] [--format json]`

```json
{"day": "2026-12-29", "complete": true,
 "memory": {"searches": 12, "chatsWithSearch": 4, "notesSaved": {"learning": 2, "decision": 1}},
 "plans": {"made": 1, "minutes": {"count": 1, "total": 86, "longest": 86}, "failedChecks": 2},
 "skills": {"new": {"proposed": 1}},
 "failures": {"crashes": [{"place": "retrieval.recallcmd:cmd_recall", "error": "KeyError", "count": 1}]}}
```

- What did not happen is left out. Only numbers and words from fixed lists.
- **Saved notes** are not counted by commands, because a refused command saves nothing. They are read from
  the memory: notes with this day and this person in the header. The day of switching on is left out,
  because the header has a date and no time.
- **The time for a plan** adds up only the times between two lines of the chat that are at most five minutes
  apart. Without a log of the chat for the whole time the plan has no minutes: never guess.
- **Failed checks** count between `plan new` and the first passed check. A plan over midnight belongs to the
  day on which it passed.
- `complete` is false if a line is damaged, the file is full, the day is not over in UTC and on the
  computer's own clock, or nobody counted on that day.
- With a switch off, one sentence says so, with exit code 0. Nothing is read.

**The installation record** gets an eleventh field, `usageMetrics`: `yes`, `no` or `not-asked`. It is the
choice at the installation. Once it is `yes` or `no` it stays, and a later change is not reported. This word lets
nothing go: what counts is the yes that holds at the moment of sending. Sending the record is still switched off.

**Not counted, on purpose:** searches through the MCP server (they do not pass the command line tool), a
search whose reader stops early, and whether a search found something.

## Tasks

- [x] **1. The two switches and the folder.** Tests first, then `usageswitch.py`.
      *Check:* `tests/unit/ops/test_usageswitch.py`; as shipped there is no folder `usage/` afterwards.
- [x] **2. The setting `config --set-usage-metrics on|off`.** Tests first.
      *Check:* `tests/unit/features/test_usage_config.py`; `config --help` is the same as before; the file
      holds the value after `on` and after `off`.
- [x] **3. The counter.** Tests first, then `usagecount.py`, the call in `cli.py` and one variable in
      `pkgapply.py`.
      *Check:* `tests/unit/ops/test_usagecount.py`; real commands in a throw-away memory leave exactly the
      expected lines.
- [x] **4. The summary of a day.** Tests first, then `usageday.py` and the two options in `metricscmd.py`.
      *Check:* `tests/unit/ops/test_usageday.py`; `metrics` without the new options gives the same output as
      before.
- [x] **5. The field in the installation record, guide, changelog and this document.** Tests first.
      *Check:* `tests/unit/features/test_installrecord.py`, `tests/integration/test_register_sender.py`, links,
      personal data, `scaffold check`, `steering lint --strict` and the checks of the generated files.
- [x] **6. End-to-end test.** One whole made-up day with both switches on. The old and the new version
      against each other with the main switch off, on, and on with a folder that cannot be written. The time
      of a command. The whole suite compared with the version before, and `gate release`.
      *Check:* the summary equals the one written down before the run; switched off everything is the same; a
      command takes at most 20 ms longer; no new failure.
- [x] **7. Knowledge base.** The notes about the metrics say what is built.
      *Check:* `index validate` and `worklog scan` pass.

## Decisions

| Decision | Why |
|---|---|
| The lock with the short wait is in `usageswitch.py` | `state.json` is made under the same lock, and the counter imports the switch, not the other way round |
| A value nobody understands in `AGENTWARE_USAGE_METRICS` means "not asked yet" and not "look into the file" | Otherwise a slip in a "no" would count somebody who said no |
| `config --set-usage-metrics off` ends with 1 and names the folder if a file could not be deleted; the "no" is saved | The person asked for deletion, so a success message would be untrue |
| A file of a day is full once it has reached 1 MB, not before the line that would go over it | Only so the summary can see that lines may be missing |
| A day on which nobody counted is not complete | It would look like a day on which nothing happened |
| Skills are not counted as notes | A new skill would count twice |
| A log that covers only a part of the time for a plan gives no minutes | It would give too little |

## Test proof

**One whole made-up day**, both switches on, with real commands in a throw-away memory: searches in two
chats and in none, notes of each kind and one of a colleague, a plan with two failed checks and one
passed, a proposed and an approved skill, a forced crash. In between came commands that must not count
(`--auto`, `--readiness`, `--dry-run`, a second `skill propose`, a plan that is not there). The expected
summary was written down before the run.

| | By hand | Summary |
|---|---|---|
| Searches, chats with a search | 5, 2 | 5, 2 |
| Notes: learning, decision, preference, other | 3, 1, 1, 1 | 3, 1, 1, 1 |
| Plans made, minutes without the break, failed checks | 1, 18, 2 | 1, 18, 2 |
| Skills proposed, approved | 1, 1 | 1, 1 |
| Crashes | 1 | 1 |

- The same day moved to yesterday gives the same numbers and `complete: true`.
- Every typed word held a marked word. Neither it nor a path or a name was in the folder or in the
  summary, and the ids of the chats and the key were not in the summary.
- Not asked, and "no": no folder. `off` deleted the folder.

**Before against after, in the same folder:** the start hook, 31 commands, the dry run of the loop and a
whole run of the loop with a stand-in agent, review step included. 95 outputs and files were compared.

| Main switch | Result |
|---|---|
| off | 94 are the same. The one other file is the search cache: it holds a signature of file times, which also differs between two runs of the version before |
| on | besides that only the folder `usage/`, the settings with the two switches, and the three options in `--help` |
| on, folder cannot be written | the same as on, and nothing was written |

**Time**, middle of 30 runs on Windows: `recall` 562 ms before, 569 ms switched off, 577 ms switched on.
`index validate`, which is not counted: 560, 569 and 568 ms. If the folder cannot be written, a counted
command takes 206 ms longer on Windows: there "not allowed" and "busy" look the same, so it waits the
whole 200 ms.

**The reports:** `metrics` as text and JSON, `metrics --retrieval`, `fleet issues` and what the hooks and
the loop write are the same on a copy of 67 real chats, deleted afterwards.

**The whole suite on Windows**, one process for each test file, on the final state: 7,667 tests before and
7,786 with this change. 41 fail before, and exactly the same 41 with this change. 185 are skipped in
both. In existing tests only the lists of fields of the installation record grew, and the tests of the
record read the settings from a temporary folder.

**Release checks:** `gate release` passes. The search comparison (`eval --gate --ab`) shows 0.4792 on
both sides, no difference.

Not tried: macOS, Linux and other versions of Python than 3.10. The checks of this pull request have to
show them. The dashboard was not opened; no file of it changed.

## What turned out differently

- The whole suite found one mistake that the tests of the single tasks had missed: the summary read the tags
  of a note directly instead of through the function that also stands damaged ones. Repaired, with a
  test that failed before.
- A skill is not counted as a note, a day that nobody counted is not complete, and a log that covers
  only a part of a plan gives no minutes. The plan had not said so; see "Decisions".

## How to undo it

Revert this pull request. The folder `usage/` beside `config.env` can be deleted by hand; nothing else reads
it. The field `usageMetrics` in `install.json` may stay.
