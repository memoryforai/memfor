# Metrics, part 1: the numbers in the report are right

- **Plan:** `261229-right-numbers`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan, which is part 1 of 7 of the metrics

## Goal

`scripts/agentware metrics` shows the right tokens, prices and loop steps. This part collects
nothing new and sends nothing.

Three faults, measured on the chat logs of one PC with `main` at `de34e10`:

| # | Fault | Seen |
|---|---|---|
| 1 | One message stands in several lines of the chat log, each with the same usage, and every line was added | 3,306 lines were 1,119 messages, so about three times too much |
| 2 | Newer models had no price and silently got another one. A cache write kept for one hour was priced like one of five minutes | 1,111 of 1,119 messages were of a model without a row; Opus 4.5 to 4.8 cost three times too much |
| 3 | A chat counted as a loop step if the text `AGENTWARE_STAGE=loop-...` stood anywhere in it | 4 of 15 loop chats had the label, and one ordinary chat had it wrongly |

Done means:

- [x] On real logs the token total equals the sum by message id.
- [x] Every Claude model of the price table below finds its own price, and a model without a price
      is named.
- [x] All loop steps have the right label, and no other chat has one.
- [x] Apart from the report nothing behaves differently. In `scripts/` only `sessionusage.py` and
      `metricspricing.py` are changed; no hook, prompt, rule, agent or loop file.
- [x] No test was skipped or made weaker, and the suite has no new failure.

Not part of this plan: any new number, records of stopped loops, changes to hooks, fewer logs.

## Does the engine behave differently?

No. The two files are used by the command `metrics` and by the pages and warnings of the dashboard.
The loop, the hooks, search, the plan checks, the release checks and the nightly run do not use them.

One indirect use: the instructions of the planner allow it to cite `metrics` for baselines. It would
see the right numbers in place of numbers that are too high. Nothing is decided by them
automatically. The owner of the engine was asked whether this is wanted and said yes on
29 December 2026.

## Design

**1. Tokens** (`scripts/agentware_lib/ops/sessionparse/sessionusage.py`)

- A message id counts once in a chat log. If a later line with the same id has other numbers, the
  later one counts; numbers that it leaves out stay. A line without an id counts as a message of its
  own. A number without end (`1e999`, `NaN`) is no count.
- The last usage and model of each id are collected and added after the last line. Adding at once
  and taking back later would leave a wrong peak.
- Only the usage and the turn count once. Each line holds another part of the message, so tool
  calls, edited files and the promise are still read from every line.
- A subagent's file is counted on its own.

**2. Prices** (`scripts/agentware_lib/ops/metrics/metricspricing.py`)

- The table has the rows below. Rows for older models that are not listed and the default are
  unchanged.
- Whether a prompt is long can only be decided for one message. So `sessionusage.py` writes one
  extra field, `price_split`, into the usage of a model, and only if there is something in it: the
  one-hour tokens and the tokens of messages with more than 100,000 prompt tokens. They are part of
  the four known counts, never extra tokens. In the report `tokens` has the four keys as before.
- A newer version must not take the price of an older one unseen, which is how fault 2 came about.
  If the matching key ends in a number and the id goes on with another short number, the model
  keeps that price and is named in `unpriced_models`. An id with a date is not named.
- A price file of the person wins over the new rows. A file with only `claude-opus-4` priced
  Opus 4.8 before and still does. With `claude-opus` in the file the new versions take the price of
  the file, and never the built-in one of an older version.
- If several keys match a model id, the one that reaches furthest into the id wins, then the longer
  one. So a file may write `opus-5-6` without the `claude-` in front.
- A wrong `long_prompt` or `cache_creation_1h` is refused when the file is read.

Prices in dollars for a million tokens, read on 29 December 2026 from
[Anthropic's price page](https://platform.claude.com/docs/en/about-claude/pricing):

| Model | Input | Cache write 5 min | Cache write 1 h | Cache read | Output |
|---|---|---|---|---|---|
| Fable 5.2 | 8 | 10 | 16 | 0.20 | 40 |
| Fable 5.1 | 10 | 12.50 | 20 | 0.25 | 50 |
| Fable 5 | 10 | 12.50 | 20 | 1 | 50 |
| Opus 5.6, 5.5 | 4 | 5 | 8 | 0.20 | 20 |
| Opus 5, 4.8, 4.7, 4.6, 4.5 | 5 | 6.25 | 10 | 0.50 | 25 |
| Opus 4.1, 4 | 15 | 18.75 | 30 | 1.50 | 75 |
| Sonnet 5.6, 5.5 | 2 | 2.50 | 4 | 0.10 | 10 |
| Sonnet 5 | 2 | 2.50 | 4 | 0.20 | 10 |
| Sonnet 4.6, 4.5, 4 | 3 | 3.75 | 6 | 0.30 | 15 |
| Haiku 5.5, prompt up to 100,000 tokens | 0.10 | 0.125 | 0.20 | 0.01 | 0.50 |
| Haiku 5.5, longer prompt | 0.50 | 0.625 | 1 | 0.05 | 2.50 |
| Haiku 4.5 | 1 | 1.25 | 2 | 0.10 | 5 |

Fast mode and US-only prices are left out. The guide says so.

**3. Loop steps** (`sessionusage.py`)

- The label comes from the beginning of the first message only: one of the loop's four prompts, or
  the marker. A test compares the four beginnings with `scripts/loop/prompts.sh` and
  `prompts-post.sh`, so that a changed prompt cannot break this unseen. A new prompt fails a test
  until somebody decides whether it has a label.
- The outputs of the start hook stand before the first message. If a note there quotes the marker,
  it gives no label.
- The review and merge steps of the loop have no label. They are not steps of its three parts.
- Steps run with Codex have no label: their transcript does not hold the prompt.

## Tasks

- [x] **1. Tokens: each message counts once.** Tests first, then the change.
      *Check:* the unit tests of the report; on a copy of real logs the total equals the sum by
      message id from a separate script.
- [x] **2. Prices: today's models and the one-hour cache.** Tests first, then the change.
      *Check:* the unit tests of the prices; the price of one real chat worked out by hand equals
      the report.
- [x] **3. The loop label comes from the first message only.** Tests first, then the change.
      *Check:* the unit tests; on a copy of real logs all 13 steps of two known loops have the
      right label and no ordinary chat has one.
- [x] **4. Guide, changelog and this document.**
      *Check:* links, personal data, `scaffold check`, `steering lint --strict` and the checks of the
      generated files.
- [x] **5. End-to-end test.** The whole report before and after on made-up chat logs, a run of the
      loop with a stand-in agent on both versions, the whole suite compared with `main`, and
      `gate release`.
      *Check:* the report shows the numbers worked out by hand; apart from tokens, turns, prices and
      labels both reports are the same; no new failure in the suite.
- [x] **6. Knowledge base.** The notes about these faults say what was repaired.
      *Check:* `index validate` and `worklog scan` pass.

## Decisions

| Decision | Why |
|---|---|
| A model without a price is named only in `metrics --format json`, not in the text report | The text report is printed by a third file, and this plan changes two. One more line can follow if it is wanted |
| Built-in rows that are a longer version of a key in a price file give way to it, except the nine rows from before | The file prices exactly what it priced before. Otherwise a file with `gpt-5` would also price `gpt-5-mini` |
| The marker counts only at the beginning of the first message, not anywhere in it | The first message of a review holds a whole diff, and a diff can quote the marker |

## Test proof

On copies of the real logs of one Windows PC, which grew from task to task:

| What | `main` | This change | Separate script |
|---|---|---|---|
| Turns, 45 chats | 3,482 | 1,177 | 1,177 |
| Tokens, 45 chats | 632,082,462 | 221,147,694 | 221,147,694 |
| Tool calls, 45 chats | 1,762 | 1,762 | |
| Price, 46 chats | 422.82 dollars | 156.70 dollars | 156.70 dollars |
| Loop steps of two known loops that have the right label, 47 chats | not all | 13 of 13 | 13 of 13 |

- The new tests for each fault failed on the old code, apart from a few that describe what was right
  before.
- Not seen in the real logs: a prompt of Haiku 5.5 above 100,000 tokens. Only tests cover it.

**The whole report on five made-up chats:** one loop of three parts with a subagent, one ordinary chat
that quotes the marker, one chat with two models without a price. The right numbers were worked out by
hand before the first run, and the new report shows exactly these, for each chat, for each model and in
the total:

| | `main` | This change | By hand |
|---|---|---|---|
| Turns | 23 | 15 | 15 |
| Tokens | 790,960 | 417,725 | 417,725 |
| Price in dollars | 1.535070 | 0.529315 | 0.529315 |
| Label of the three loop steps | main (wrong), none, none | pre, main, post | pre, main, post |
| Label of the ordinary chat | main (wrong) | none | none |
| Named as without a price | | `acme-large-1`, `claude-opus-5-7` | the same two |

Apart from tokens, turns, prices, labels and what is worked out from them, both reports are the same.

**Everything else, `main` against this change, in the same folder:**

- The start hook, `recall`, `query`, `audit`, `checkup`, `plan lint`, `index validate`,
  `metrics --retrieval` and the dry run of the loop give the same output and exit code.
- A whole run of the loop with a stand-in agent, review step included, leaves the same files with the
  same content, the same log and exit code 0. Only clock times, durations and commit ids differ.
- The dashboard: all 17 data addresses answer on both, 11 with the same data. Agents, context tax, cost
  and the token figures of the loop pages show the new numbers. The page of agents lists sessions
  outside of a loop, so with the right labels the loop steps are gone from it and the ordinary chat is
  back.

**The whole suite on Windows**, one process for each test file: 7,570 tests on `main` and 7,617 with
this change. 41 fail on `main`, and exactly the same 41 with this change. No assertion of an existing
test was changed or removed.

**Release checks:** `gate release` passes. The search comparison (`eval --gate --ab`) shows 0.4823 on
both sides, no difference.

**After the review and together with `main` at `23f05ec`:** 7,667 tests in 367 files on Windows. 12 files
fail, all with the same tests as on `main`. On the real logs (257,236,409 tokens, 1,396 turns, 187.51
dollars) the report equals the separate script again.

Not tried: macOS and Linux, and a real agent in the loop.

## What turned out differently

- The lookup searches for text, and `claude-fable-5-2` also stands in `claude-fable-5-20261201`. A
  key that ends in a version number no longer matches if another digit follows.
- The plan let the marker count anywhere in the first message. See "Decisions".

**The review** (five reviewers, 28 findings, several of them the same) found two real mistakes in how a
price file of the person was laid over the new rows, and some small ones. Each is repaired with a test
that failed before. The second look at the findings by independent reviewers stopped at a usage limit,
and nobody else has looked at the repairs yet.

Left open on purpose, all were so before this change:

- **Transcripts in subfolders of `subagents/`** are not read, so their tokens are missing.
- **An id that only adds a word** (`gpt-5-nano`) takes the price of the shorter one and is not named.

- **The trace of a loop in the dashboard** gives every line of a message its full output tokens. The
  token shares of single steps are too high when a message has several tool calls.
- **The size of the context window** is not known for Fable, and 200,000 is taken for it.

## How to undo it

Revert the commits of this pull request. Nothing was migrated and no saved file has a new format.
