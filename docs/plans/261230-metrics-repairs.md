# Metrics: the repairs after the review of all seven parts

- **Plan:** `261230-metrics-repairs`
- **Date:** 2026-12-30
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the repairs that came out of three reviews of the parts 2 to 7 of the metrics. It
  is built on part 7, `261229-usage-sender`

## Goal

What the seven parts promise is true: a no holds however it was given, nothing of a person's own code is in a
message, no file is touched that memfor did not make, and a day that is sent is right. **It stays switched off for
everybody, and there is still no address of a server.**

Done means:

- [x] As shipped nothing is asked, counted or sent, and no output, exit code or file differs from the version
      before the counter, apart from one field of the installation record.
- [x] Nothing is counted before the person answered, and no variable can answer for them.
- [x] After a no nothing is counted or sent, and no chat of that time is counted later.
- [x] A message names only places and errors that stand in the public code of memfor.
- [x] One odd file, line or number costs only itself, and no summary takes longer than 10 seconds.
- [x] No day is sent twice while the clock is right, and none while an answer that worked on it is still open.
- [x] Each limit that stays is written down below.
- [x] No test was skipped or made weaker.

## Does the engine behave differently?

No, while the main switch is off. Two things are stricter also then: `config --set-usage-metrics off` deletes only
in a folder that memfor made itself, and the version in the record of the installation is named only if git brought it
from the address of memfor. Else it says `changed`. That record stays on the computer, as before.

## Design

**1. A yes needs its proof.** A yes was one word in `config.env`. Now it counts only together with
`usage/state.json`, and only two things make that file: the question, and `config --set-usage-metrics on`.

| What the person's own file says | What happens |
|---|---|
| yes, and the proof is there | it is counted |
| yes, without the proof | not asked yet: nothing is counted, and the next installation asks |
| no, in any place of the file | everything that was counted is deleted, by the option or by the next command |
| nothing, a slip, or it cannot be read now | a pause: nothing is counted and nothing is deleted |

- A variable can only say no. Under `AGENTWARE_USAGE_METRICS=no` or `AGENTWARE_METRICS_EMIT=0` a command notes the
  day for its memory, and that day is never sent, because a chat of that time could be in it.
- `off` writes the no first and deletes then. If something cannot be written or deleted, it says exactly what is
  still there and ends with 1.
- What was typed before the question appeared is no answer to it.
- A no is understood in the words of other programs too, `set NAME=no` or `NAME: no`. Any other line that names the
  setting and is not understood is no yes.
- A folder `usage/` belongs to memfor only if each file in it looks like one that memfor wrote.

**2. The message holds only what is public.** The place and the error of a crash are named only if they stand in
the last public commit of memfor that this copy is built on; anything else is `other`. Public is a commit that git
wrote down as brought from the address of memfor by a fetch. The mark `origin/main` is no proof, because a push moves
it too, also one to a private address. A clone alone is no proof for a name either, because a setting of git can lead
the address somewhere else. So a new clone names no place before its first `git pull`. Git is asked without the network,
and the files are read as they lie in git.

The version is the number of a release or `unreleased`. The type of the processor is not in the daily message any
more. It and the exact commit are in the record of the installation, which is sent once.

```json
{"schema": 1, "type": "daily", "id": "…", "day": "2026-12-28", "complete": true, "team": "2-5",
 "client": {"version": "unreleased", "platform": "windows", "harness": ["claude"]},
 "memory": {"searches": 12}, "plans": {"made": 1}}
```

**3. Odd files cost only themselves.** A damaged line of a log is a hole. The rest of the day is counted, and a day
with a hole is not complete, so it is not sent. A damaged row of the index is worked out from the notes. A day that
cannot be worked out is tried on three days and then given up; its error is counted once.

**4. The right day.** A day waits while an answer that worked on it is still open, three days at most, also if the
answer only waits for a permission yet. Of a memory
only the days after its first counted line are sent, so a memory with a new name sends nothing twice. A clock that
was wrong for a while costs no later day.

**5. What is counted**

| Before | Now |
|---|---|
| A loop without a sign of life was given up after 24 hours | after 4 days, so a laptop can sleep over a weekend |
| A step without a chat was empty if another step had one | each step for itself: empty is one that took less than a minute |
| Without the part "after" a review belonged to no loop | to the loop that was in its review |
| A stopped loop with Codex could name the model of an older chat | it names none |
| Six sentences meant "a person or a rule said no" | twelve, also those of a hook and of an action that was stopped before it was done |
| Exit code 127 always meant "not found" | only with its text; "not recognized" of PowerShell and Windows means it too |
| `timeout 60 npm test` was `other` | `npm`; also behind `sudo`, `env`, `time`, `nohup` and words like `if` |
| Every text that looked like a search counted as one | only the answer to a search |
| A path that `grep` looked for counted as an opened note | only the files that it reads |

**The modules**

| File | What |
|---|---|
| `scripts/agentware_lib/ops/metrics/usageconsent.py` (new) | what a yes and a no do |
| `scripts/agentware_lib/ops/metrics/usagesource.py` (new) | which release, places and errors are public |
| `usageswitch.py`, `usagecount.py`, `usagedue.py`, `usagenotice.py` | the proof, the pauses, which day is due, the question |
| `usagechats.py`, `usageday.py`, `usagesend.py` | holes, waiting, a day that cannot be worked out |
| `usageloops.py`, `usagecards.py`, `usagefailures.py`, `usagenotes.py` | the table above |

## Tasks

- [x] **1. The folder and the proof of the yes.** Tests first.
      *Check:* `tests/unit/ops/test_usageswitch.py`, `test_usageconsent.py`, `test_usagecount_pauses.py`; an end-to-end
      test with the real commands: nine ways of a no, two of a pause, a variable, a folder of somebody else.
- [x] **2. The question and the message.** Tests first.
      *Check:* `tests/unit/features/test_usagenotice.py`, `tests/unit/ops/test_usagemessage.py`, `test_usagesource.py`; a copy with
      an own module, an own tag and an own commit sends none of their names.
- [x] **3. Odd files and the right day.** Tests first.
      *Check:* `tests/unit/ops/test_usageday_odd.py`, `test_usagechats.py`, `test_usagedue.py`; 16,000 actions in one chat take
      less than 5 seconds.
- [x] **4. Loops, failures and notes.** Tests first, with the right numbers written down before.
      *Check:* `tests/unit/ops/test_usageloops.py`, `test_usagecards.py`, `test_usagefailures.py`, `test_usagenotes.py`; the
      slowest day of a real memory takes less than 10 seconds.
- [x] **5. Everything again,** switched off and on, against the version before the counter.
- [x] **6. A second look** by somebody who did not build it.
- [x] **7. Knowledge base.**

## Decisions

| Decision | Why |
|---|---|
| A variable can only take the yes away | A project can set variables for the programs that an agent starts there |
| The day on which a memory is seen first is not sent | Nobody can tell a new memory from one with a new name |
| A release counts only if it stands in the changelog of the public commit | Else a tag that somebody made would be a name |
| An installed copy without git names no place of a crash | It cannot know what is public |
| A new clone names no place of a crash before its first `git pull` | A clone does not prove where it came from |
| A loop that was really killed shows up 4 days later | The number is right, only later |

## Limits that stay

Each is rare, and only a number is wrong:

- a step in which a chat changes the memory it works in;
- one memory on two computers: each counts its own part (notes too since
  [`261231-metrics-before-switching-on`](261231-metrics-before-switching-on.md));
- the days before a memory got a new name;
- a log that begins with a copy of an older one;
- a person who goes on in the chat of a step;
- a loop killed between ticking a task and writing its line;
- two user names in two memories of one computer;
- commands that go on in the background;
- two loops that are in their review at the same moment;
- a clock that was more than a month ahead: days are sent again. Whoever receives them has to count each day once.

## Before it is switched on

The same as in part 7: the words of the question need a yes of the makers of memfor, and a page that says what is
collected, a look by a lawyer and the server are still missing.

## How to undo it

Revert this pull request. The folder `usage/` beside `config.env` can be deleted by hand.
