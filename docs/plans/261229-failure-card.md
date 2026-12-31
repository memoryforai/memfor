# Metrics, part 6: the failure card

- **Plan:** `261229-failure-card`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** part 6 of 7 of the metrics. It is built on part 5,
  `261229-joined-numbers`

## Goal

For each loop that did not finish, the summary of its day holds one card with codes from fixed lists: how it
ended, where, after how many tries, and the kind of the last failed action. **Never a text and never a log.**
Like parts 2 to 5 it ships **switched off for everybody**, and nothing is sent.

Done means:

- [x] As shipped no output, exit code or file differs from part 5.
- [x] Each loop that did not finish has exactly one card, up to 20 a day, and one that finished has none.
- [x] Every value on a card is a number or a word from a list in the code.
- [x] No text of an error, command, path, name of a plan or of an unknown program is on a card.
- [x] No hook, prompt, rule, agent or file of the loop changed; no test was skipped or made weaker.

## Does the engine behave differently?

No. While the main switch is off nothing is counted and no chat is opened. With it on, only `metrics --summary`
says more. Nothing new is written: a card is worked out from what parts 3 and 4 read already.

## Design

```json
"failedLoops": [{"outcome": "stopped", "part": "tasks", "openTasks": 1, "tries": 0, "emptySteps": 3,
                 "tool": "command", "kind": "exit-code", "exitCode": 1, "program": "git",
                 "model": "claude-opus-5-6"}]
```

| Field | Values |
|---|---|
| `outcome` | the words of part 3, all except `completed` |
| `part` | `start` (refused before it began), `before`, `tasks`, `after`, `review`: the last part that had begun |
| `openTasks` | tasks not done after the last step that wrote its line |
| `tries` | tries of the last open task that finished nothing |
| `emptySteps` | empty steps at the very end; two or more usually mean the usage limit |
| `tool`, `kind` | the lists of part 4, for the last failed action in the last chat of the loop |
| `exitCode` | 0 to 255, else `other`; only for a command whose answer names one |
| `program` | the first program of the command that is on a list of 23 common ones, else `other` |
| `model` | the model of the last chat |

- **Only a failure at the very end counts.** The four fields of the failed action are there only if at most three
  actions came after it. In a real loop the last failure lay 23 minutes before the end and was long repaired; the
  card would have named a wrong reason.
- An action without an answer came after the failure, because the loop can have been killed in it. So did an
  action the person refused. What somebody did with the chat after the loop does not count.
- **The program:** the command is cut into its pieces outside of quotes, and only the first word of a piece can be
  a name, without its folder, ending and capital letters. Nothing in quotes is ever looked at. A program that is not
  on the list could say where somebody works, so it is `other`.
- At most 20 cards a day, the latest ones, in the order of their end. `failedLoopsLeftOut` is the number of the others.
- Inside a card a 0 stays, everywhere else in the summary it is left out.
- The text form prints each card as its own group: `failedLoops.1.outcome: stopped`.

**The modules**

| File in `scripts/agentware_lib/ops/` | What |
|---|---|
| `metrics/usagecards.py` (new) | makes the cards; the list of programs; it reads no file |
| `metrics/usagefailures.py` | the exit code and the program of a failed command |
| `metrics/usageday.py` | puts the cards into the summary |
| `metricscmd.py` | the text form can print them |

## What cannot be known

- The last failed action is only what was last, no proof of why the loop ended.
- `program` is the first known one of the command. In `make && git push` it is `make`, whichever failed.
- The step at which a loop gives up writes no line, so three empty steps in a row give 2 on the card.
- A loop that was killed gets its card with the next start of its plan, or 24 hours after its last sign of life.
- An update that failed and a memfor that was removed leave no trace, so neither is counted.

## Tasks

- [x] **1. The card.** Tests first.
      *Check:* `tests/unit/ops/test_usagecards.py`, `tests/unit/ops/test_usageday_cards.py`; on real logs the cards
      equal a separate count.
- [x] **2. End-to-end test.** Stopped, killed, refused and finished loops against expected cards; switched off,
      part 5 and this one against each other; `gate release`.
- [x] **3. Knowledge base.** The notes about the metrics say what is built and what a card cannot say.

## Decisions

| Decision | Why |
|---|---|
| Nothing is stored for a card | Everything on it stands in what the summary reads already |
| What happened in a chat after the end of its loop is left out | Somebody can go on with the chat, and that says nothing about the loop |
| No line number of a crash | Together with the version the place is enough |
