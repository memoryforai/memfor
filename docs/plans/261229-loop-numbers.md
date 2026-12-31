# Metrics, part 3: loops, plans and models

- **Plan:** `261229-loop-numbers`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan, which is part 3 of 7 of the metrics. It is built on
  part 1, `261229-right-numbers`, and part 2, `261229-usage-counter`

## Goal

The summary of a day also says how the loops went, what became of the plans, and what each model
achieved and cost in tokens. Like part 2 it is complete and tested, **and switched off for everybody.**
Nothing is sent. No file of the loop changes: everything stands in logs that memfor writes today, or passes
the counter of part 2.

| Number | From |
|---|---|
| Loops, and how they ended | one new line of the counter, and `logs/metrics.jsonl` |
| Time for each part of a loop and for each task | `logs/metrics.jsonl`, the logs of the chats |
| Tasks finished at the first try, also for each model | the same |
| Repairs, and what the review found | `logs/metrics.jsonl`, the review files beside the plan |
| Tasks in a plan, tasks added on the way, what became of a plan | `logs/metrics.jsonl`, `plan.md` |
| Tokens for finished tasks, around the tasks, and without a result | the logs of the chats |
| Size of the start text | the logs of the chats |

Done means:

- [x] As shipped nothing is counted, and no output, exit code or file differs from part 2.
- [x] No file in `scripts/loop/`, not `agentware.sh`, no hook, prompt, rule or agent changed.
- [x] Each started loop is counted once in `started` and once in `ended`, whatever way it ended.
- [x] On real logs all tokens of the loops are in the summary exactly once, and the numbers equal those of
      a separate script that was written before the code.
- [x] A step that died at the usage limit is no failed try; a step that stopped the loop is not lost.
- [x] The summary of a finished day does not change later.
- [x] A made-up day equals the numbers worked out by hand.
- [x] No name of a plan, task, file, chat or person and no text of a finding is in the summary.
- [x] No test was skipped or made weaker, and the suite has no new failure.

Not part of this plan: failed actions, used skills and notes, and sending. They are parts 4 to 7.

## Does the engine behave differently?

Not while the main switch is off, and that is how it ships. With it on, the start of a loop writes one
more short line into the folder `usage/`: the time and a fingerprint of the plan.

## Design

**The start of a loop** is a `plan claim` that ended with 0 and was made by the loop itself. The loop sets
`AGENTWARE_LIVE_LOG` before it claims and `AGENTWARE_STAGE` only afterwards; a claim typed by hand has
neither. A test runs the real `agentware.sh` with a stand-in agent, so a change of that order is noticed.

**Runs**

- A run goes from its start to the first end of the same plan, and at the latest to its next start.
- A loop refused before it begins (`pre_hook_abort`, `premise_falsified`) is a run of its own without steps
  and never closes another one.
- Without an end it is `interrupted`: at the next start of the plan, or 24 hours after its last sign of life
  (start, line of a step, line of one of its chats).
- A start whose plan is not in this memory is left out.

**Steps, chats and tries**

- A chat is a step of a loop if it begins with one of the loop's own prompts and names a plan there. It
  belongs to the step with which it shares the most time. A chat of the loop without a step is a step
  whose line is missing, because the loop stopped in it.
- A main step is a try. It is none if it only promotes learnings after the last task, or if it finished
  nothing and has no chat (at the usage limit no chat is copied).
- The tries of a task are the steps since the last finished one. `done` and `firstTry` go to the model of
  the finishing step, `failedTries` to the model of each other try.
- The model of a step is the one with the most messages in its last chat, helpers not counted.
- A silence of more than 60 minutes in the chats of a step is a sleeping computer and is no time.

**Tokens**

- Each message counts once, helpers included. `new` is input and cache writes, `cached` cache reads,
  `written` output.
- `models`: all tries of the tasks that were finished, under the model that used them. `aroundTasks`: the
  parts before and after, steps that only promote, and the review. `unfinished`: tries that finished
  nothing before the loop ended.
- Names of models come only from the built-in price table. Every other model is `other`.
- Without any chat log, as with Codex, loops, times and tries count, the model is `unknown` and the
  summary says `"tokens": "none"`.

**Plans** are decided once: `finished`; `stopped`, 14 days after the last loop; or, 14 days after they were made
and without a loop, `dropped`, `withoutLoop` (done by hand) or `neverStarted`.

**The day** is in UTC. A task with all its tries counts on the day on which it was finished, a loop and its
review on the day on which it ended, tokens around the tasks when the step or the review chat ended, the
start text when the chat began. Nothing that happened after the day is looked at, so a finished day stays
the same.

```json
"plans": {"made": 1, "tasks": 6, "tasksAddedMidway": 1, "ended": {"finished": 1}},
"loops": {"started": 2, "ended": {"completed": 1, "stopped": 1},
          "minutes": {"count": 2, "total": 142, "longest": 101},
          "partMinutes": {"before": 7, "tasks": 98, "after": 7, "review": 30},
          "taskMinutes": {"count": 9, "total": 64, "longest": 15},
          "emptySteps": 3, "selfRepairs": 1, "reviewRounds": 1, "reviewsIncomplete": 1,
          "reviewFindings": {"correctness": {"medium": 1, "low": 3}}},
"models": {"claude-opus-5-6": {"done": 6, "firstTry": 6, "failedTries": 1,
           "tokens": {"new": 640000, "cached": 9400000, "written": 118000}}},
"aroundTasks": {"tokens": {"new": 560000, "cached": 4300000, "written": 76000}, "minutes": 44},
"unfinished": {"tokens": {"new": 9000, "cached": 80000, "written": 1000}},
"startText": {"chats": {"count": 6, "middle": 53591}, "steps": {"count": 9, "middle": 48235}}
```

**The modules**

| File in `scripts/agentware_lib/ops/metrics/` | What |
|---|---|
| `usageloops.py` (new) | runs, steps, tries, times, reviews, models, tokens. One function knows the form of the loop's log |
| `usagechats.py` (new) | which chat is what, its times, model, tokens and start text |
| `usageplans.py` (new) | what became of the plans, their tasks and the added ones |
| `usagecount.py` | one row: the start of a loop |
| `usageday.py` | puts the new parts into the summary. Older logs are read only for a loop that still ran on the day |

## What cannot be known

- A step killed from outside leaves neither a line nor a chat. Its tokens are missing, so the tokens are a
  lower bound.
- A review started by hand belongs to no loop. Its tokens stand in no number.
- A loop stopped with Ctrl+C during the part after the tasks or the review says `completed` in its own log.
- The next loop of the same plan writes over the review file. A summary made days later may miss it.
- Whether a task of a plan without a loop is done, a status typed by hand into a plan, and a chat in its
  first turn at midnight are read as they are when the summary is made.

## Tasks

- [x] **1. The start of a loop, and runs.** Tests first.
      *Check:* `tests/unit/ops/test_usageloops.py`, `test_usagecount.py`,
      `tests/integration/test_loop_start_counted.py`.
- [x] **2. Which chat is what.** Tests first, with the prompts taken from the engine's own source.
      *Check:* `tests/unit/ops/test_usagechats.py`; on real logs as many chats of each kind as the separate
      script finds.
- [x] **3. Steps, tries and times.** Tests first.
      *Check:* `tests/unit/ops/test_usageloops_steps.py`; on real logs the same tasks, tries and minutes as
      the separate script.
- [x] **4. Plans and reviews.** Tests first.
      *Check:* `tests/unit/ops/test_usageplans.py`; on real logs the findings equal a count by hand.
- [x] **5. Tokens, models, and into the summary.** Tests first.
      *Check:* `tests/unit/ops/test_usageloops_tokens.py`, `test_usageday_loops.py`; on real logs the tokens
      equal those of the separate script and the sum by message id.
- [x] **6. End-to-end test.** Seven starts of a loop with a stand-in agent against a summary written down before the run;
      switched off, the version before and this one against each other; the whole suite; `gate release`.
- [x] **7. Knowledge base.** The notes about the metrics say what is built.

## Decisions

| Decision | Why |
|---|---|
| Plans in `work/auto/` count too | `agentware.sh` accepts them, and its log keeps only the last part of the name |
| A chat may begin 20 seconds before its step, and not after it | The next chat begins 8 to 9 seconds after a line; it would go to the step before |
| A refused loop gives no minutes | Nobody measured them, and a 0 would pull the average down |
| Repairs are counted from the steps, not from the number at the end | The loop sets that number back to 0 when a task is open again |
| The status of a plan at a moment comes from its status log | The header has today's status, so a finished day would change |
| An empty or damaged review file is a round that could not finish | The loop makes the file before the review begins |
| If a step has several chats, the last one says which model it was | The loop starts a second one only after the first did nothing |

## Test proof

- **Six real loops** (33 steps), counted by a separate script that was written before the code: tasks, first
  tries, minutes and empty steps are equal, and the tokens to the last one, 69,068,451. In each loop the
  parts add up to exactly the tokens counted by message id. The separate script had no limit of 24 hours for
  a loop without an end; for the tokens it got the same one.
- **A whole made-up day**, worked out by hand, over midnight and with a refused loop, a loop that stopped in a
  step without a line, a failed try by another model, an empty step, a repair and a review.
- **The same day** made one day and ten days later, with new loops, a new status and every chat continued:
  no number changes.
- **Every name and text held a marked word.** It is not in the summary, neither are the fingerprints and
  the key.
- **Seven starts of the real `agentware.sh`** with a stand-in agent, see below.
- The new code was changed in more than 300 places, one at a time; the tests noticed each change that can
  make a difference.

**The seven starts**, both switches on, in a throw-away memory. The expected summary was written down before
the run and not changed afterwards.

| Start | What the stand-in agent does | How it ended |
|---|---|---|
| 1 | four tasks, one of them added on the way, then a step that only promotes a learning | `completed` |
| 2 | an empty step as at the usage limit, 100 seconds without a result by another model, three tasks | `completed` |
| 3 | one task, then it stops the loop with a blocker | `blocked_on_ambiguity` |
| 4 | one task, then the loop is killed from outside | `interrupted` |
| 5 | the same plan again: two tasks | `completed` |
| 6 | a plan with a false premise | `premise_falsified` |
| 7 | three tasks that change the package; the review confirms one finding and refutes another | `completed` |

| | By hand | Summary |
|---|---|---|
| Started, ended | 7, 7 | 7, 7 |
| Tasks in the plans, added on the way, plans finished | 15, 1, 4 | 15, 1, 4 |
| Tasks done, at the first try | 14, 13 | 14, 13 |
| Tries without a result, for each of two models | 1, 1 | 1, 1 |
| Empty steps, repair steps, confirmed findings | 1, 1, 1 | 1, 1, 1 |
| Tokens of three models, around the tasks, unfinished | 12 numbers | the same 12 |

- The minutes cannot be known before the run. They fit the clock of the stand-in agent.
- The same day moved to yesterday gives the same numbers and `complete: true`.
- No marked word, name, path, id of a chat or key was in the summary.
- The made-up day of part 2 still gives the numbers of part 2.

**Before against after with the main switch off, in the same folder:** the start hook, 31 commands, the dry
run of the loop and a whole run of the loop, review step included. 95 outputs and files were compared with
part 2: 94 are the same, and the one other file is the search cache, which holds a signature of file times.
`metrics --summary` says the same as before, too.

**Time:** the summary of a day takes 2 to 5 seconds on Windows with 84 real chats (149 MB), while the test
suite was running beside it. The limit of the plan was 10.

**The reports:** `metrics` as text and JSON, `metrics --retrieval`, `fleet issues` and what the hooks and the
loop write are the same as in part 2 on a copy of 76 real chats, deleted afterwards.

**The whole suite on Windows**, one process for each test file: 7,786 tests in part 2 and 8,029 with this
change. The same 41 fail in both, 185 are skipped in both.

**Release checks:** `gate release` passes. The search comparison (`eval --gate --ab`) shows 0.4792 on both
sides, no difference.

Not tried: macOS, Linux and other versions of Python than 3.10. The checks of this pull request have to show
them.

## What turned out differently

- The seven starts found one mistake that the tests of the single tasks had missed. The log of the loop has
  whole seconds and a chat has fractions, so a chat that began in the very second in which its loop
  ended seemed to come after it, and its tokens were lost. Repaired, with tests that failed before.
