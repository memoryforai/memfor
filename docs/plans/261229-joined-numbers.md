# Metrics, part 5: joined numbers

- **Plan:** `261229-joined-numbers`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** part 5 of 7 of the metrics. It is built on part 4,
  `261229-failures-and-memory-use`

## Goal

Three numbers that need two of the earlier parts at once. With them the summary of a day has all 29
numbers. Like parts 2 to 4 it ships **switched off for everybody**, and nothing is sent.

| Number | Joined from |
|---|---|
| How far a note got in each try of a loop, for each model | the tries of part 3, the searches and opened notes of part 4 |
| Tasks with a skill and without one: first try and tokens | the tasks of part 3, the skills of part 4 |
| Learnings that a loop saved, and how many were opened later | one new line of the counter, the opened notes of part 4 |

Done means:

- [x] As shipped nothing is counted, and no output, exit code or file differs from part 4.
- [x] All 29 numbers stand in the summary of a made-up day, equal to those worked out by hand.
- [x] No log of a chat is read twice for one summary.
- [x] With two memories on one computer each line counts for exactly one of them.
- [x] No name of a note, own skill, plan, task or chat is in the summary.
- [x] No hook, prompt, rule, agent or file of the loop changed; no test was skipped or made weaker.

## Does the engine behave differently?

No. While the main switch is off nothing is counted and no chat is opened. With it on, a step of a loop that
saves a learning writes one more short line, and `metrics --summary` says more.

## Design

**Which memory a line belongs to.** The lines of all memories of a computer lie in one folder, and until now
none said which memory it was from, so two memories would both count every search. Each line now has the
fingerprint of its memory. `state.json` has the path and a random id for each one, and the single id is gone.
A summary counts only the lines of its own memory. A crash where no memory is set up belongs to none of them
and can be asked for by itself.

**How far a note got in a try**

- Every step is given `MAIN.md` and the saved rules, so these do not count, or nearly every try would look as
  if the memory had helped.
- Each try gets the furthest of four words: `opened` (a note was opened), `shown` (a search found something),
  `searched` (it found nothing), `none`.
- For each model and word: how many tries, and how many of them finished a task. A try that finished two
  tasks is one.
- All chats of a step count together, with their helpers. A try without a chat is left out.
- Tries, models and days are those of part 3; searched, shown and opened are those of part 4.

**Tasks with a skill and without:** a task is "with" if a skill was used in one of its tries, whoever made the
skill. A task without any chat is in neither group. **This is no proof that a skill helps:** hard tasks may get
skills more often.

**Learnings of a loop**

- A note does not say that a loop saved it. So the counter writes a line when `learn` ended well in a step of
  a loop, with the fingerprint of the file.
- Opened later means: a chat that began after that line opened the note. Reviews do not count. It counts once,
  on the day of the first opening.
- The counter keeps its lines for 35 days, so "later" means within 35 days.

**Older chats.** The walk through the logs goes back only to the day before, so an opening of last week would
not be seen and the same note would count again. Reading 35 days each time would be too slow. So older chats
are looked at only if such a note was opened on the day and its line is from before the walk: first their
files are searched for the name of the note, which is fast, and only the hits are read.

**One chat, two views.** Part 3 knows a chat by its times and tokens, part 4 by its actions. Both now have the
name of its folder, or two chats that begin at the same moment would be mixed up. It is never printed.

```json
"memory": {"stepNotes": {"claude-opus-5-6": {
    "opened": {"tries": 15, "finished": 15}, "shown": {"tries": 7, "finished": 7}}}},
"skills": {"tasksWith": {"done": 5, "firstTry": 5,
                         "tokens": {"new": 210000, "cached": 3100000, "written": 36000}},
           "tasksWithout": {"done": 17, "firstTry": 17,
                            "tokens": {"new": 702000, "cached": 9900000, "written": 130000}},
           "loopLearnings": 3, "loopLearningsOpened": 1}
```

What did not happen is left out.

**The modules**

| File in `scripts/agentware_lib/ops/metrics/` | What |
|---|---|
| `usagejoined.py` (new) | the three numbers; it reads no file |
| `usagecount.py`, `usageswitch.py` | the memory of a line, the line for a learning of a loop |
| `usagechats.py`, `usagefailures.py` | the name of the folder of a chat; the look into older chats |
| `usageday.py` | only the lines of one memory; the new parts of the summary |

## What cannot be known

- The limits of parts 3 and 4 hold here too: opened notes and used skills are lower bounds, and Codex leaves no
  chats that memfor can read.
- If the summary of an old day is made only weeks later, `loopLearningsOpened` can be too low.
- A learning that was deleted or renamed later is not seen as opened.
- A damaged line can be of any memory, so its day is not complete for all of them.

## Tasks

- [x] **1. Every line knows its memory.** Tests first.
      *Check:* `tests/unit/ops/test_usagecount_memories.py`, `tests/unit/ops/test_usageday_memories.py`; two
      throw-away memories with three searches and one give 3 and 1, before it was 4 and 4.
- [x] **2. The learnings of a loop.** Tests first.
      *Check:* `tests/unit/ops/test_usagecount_loopnotes.py`, `tests/unit/ops/test_usagejoined.py`; a real
      `learn` leaves one line in a step of a loop and none in a chat.
- [x] **3. Notes and skills in the tries, and all three into the summary.** Tests first.
      *Check:* `tests/unit/ops/test_usagejoined.py`, `tests/unit/ops/test_usageday_joined.py`; on real chats
      the numbers equal separate counts.
- [x] **4. End-to-end test.** One made-up day with all 29 numbers; switched off, part 4 and this one against
      each other; `gate release`.
- [x] **5. Knowledge base.** The notes about the metrics say what is built.

## Test proof

**Real chats** of one PC, 88 of them, with the starts of ten loops:

| | Result |
|---|---|
| Tasks with a skill and without | 4 and 32, together all 36 tasks of part 3; their tokens together are all tokens of tasks |
| How far a note got | `opened` 27, `shown` 9 |
| Learnings saved by loops, opened later | 26 and 6; one walk over all chats at once gives the same for each day |
| Everything else in the summary | the same as in part 4 |
| Reading | each log once, the older chats too |
| Time | 3.4 seconds for the slowest day |

A separate script with simpler rules calls five of the 36 tries `shown` instead of `opened`: it cuts commands at
signs inside quotes too. In each of the five the agent really opened a note.

**One made-up day with all 29 numbers**, both switches on, in a throw-away memory: the day of part 2, the chats
of part 4 and the seven starts of the real `agentware.sh` of part 3, whose stand-in agent now also searches,
opens notes, uses skills and saves learnings. The expected summary was written down before the first run and not
changed afterwards.

| | By hand | Summary |
|---|---|---|
| Tries: a note opened, shown, only searched, none | 3, 1, 1, 10 | 3, 1, 1, 10 |
| The one try of the other model | none | none |
| Tasks with a skill, at the first try | 2, 1 | 2, 1 |
| Tasks without a skill, at the first try | 12, 12 | 12, 12 |
| Learnings saved by loops, opened later | 2, 1 | 2, 1 |
| All other numbers of parts 2 to 4 | the expected ones | the same |

- Both groups of tasks together have exactly the tokens of all tasks.
- The next day another chat opens the same learning: the finished day does not change, and it does not count again.
- **Every name held a marked word.** It is not in the summary, and none of 46 ids and keys is.

**Two memories on one computer:** three searches in one and one in the other give 3 and 1.

**Before against after with the main switch off, in the same folder:** the start hook, the commands, the dry run of
the loop and a whole run of the loop. 99 outputs and files were compared with part 4: 98 are the same, and the one
other file is the search cache, which holds a signature of file times.

**Tests on Windows:** the tests of the changed modules and all of `tests/gates`, 85 files with 2,278 tests. Six
failed: one fails without this change too, and five had found two generated files that were not renewed. They
are renewed, and both test files pass. `gate release` passes, and the search over our own notes finds the same as
before (0.4792). The whole suite runs once at the end of part 7, for all parts together.
Not run: macOS and Linux.

## Decisions

| Decision | Why |
|---|---|
| The line is written before the memory is noted in `state.json` | If that file cannot be written at the moment, no line is lost, and the next one notes the memory |
| Learnings of a loop are counted as notes, from lines of the last 35 days | Deleted and saved again is one note, and the number does not depend on when it is asked for |
| The file of an older chat is searched for the name of the note only, not its folder | A path of Windows stands in the log with two signs between them |
