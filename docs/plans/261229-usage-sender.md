# Metrics, part 7: the question, the message and the sender

- **Plan:** `261229-usage-sender`
- **Date:** 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** part 7 of 7 of the metrics. It is built on part 6,
  `261229-failure-card`
- **Changed later:** the form of the message and the rules of the yes, by
  [`261230-metrics-repairs`](261230-metrics-repairs.md)

## Goal

Everything between "a day is added up" and "it lies on a server" exists and is tested, **and as shipped nothing
of it can happen:** the main switch is off, the address of the server is empty, and nobody is asked anything.

Done means:

- [x] As shipped nothing is asked, counted or sent, no network module is loaded, and no output, exit code or
      file differs from the version before the counter, apart from one field of the installation record.
- [x] Each of the five conditions below alone stops the sending.
- [x] Nothing leaves before the question was answered with yes, and nothing after a no.
- [x] A message with anything that is not in the closed form is not sent.
- [x] The daily message holds no id that another message holds.
- [x] A day of a memory arrives once, also after a failure, and a command never waits for it.
- [x] No file of a checkout and no variable of memfor, of a proxy or of certificates can switch the sending on
      or change where it goes.
- [x] A no in the person's own file stops the counting and the sending, whatever the environment says.
- [x] Network code stands in one file, as before.
- [x] No test was skipped or made weaker.

## Does the engine behave differently?

No, while the main switch is off. With it on, `register-install` asks one question, and a counted command starts
one short process a day in the background.

One rule of part 2 is stricter now: a no in the person's own file holds. Before, a variable could turn it into
a yes.

## Design

**Five things have to be true at once:**

1. The main switch is on, or `AGENTWARE_USAGE_GATE=1` for our own trials.
2. The yes stands in the person's own `~/.agentware/config.env`. For counting a variable is enough, for sending it
   is not, because a project can set variables for the programs that an agent starts there.
3. `AGENTWARE_METRICS_EMIT` is not `0`.
4. There is an address: the constant `SERVER` in the sender, which is empty, or the address of a trial.
5. The message has exactly the form that stands in the code.

Whoever can set `HOME`, `PATH` or `PYTHONPATH` for a program can run programs of his own anyway. Nothing here
helps against that.

**The question** (`usagenotice.py`)

> memfor counts how it is used, so that we can make it better: how many searches, notes, plans and loops, how
> loops ended, what kind of errors came up, which models and how many tokens. With it go the version of memfor, the
> system and how the installation went.
> Never your chats, notes, code, commands, file names or your name.
> See all numbers: `scripts/agentware metrics --summary`
> Stop at any time: `scripts/agentware config --set-usage-metrics off`
> Is that all right? [Y/n]

- Enter and `y` are a yes, `n` is a no. Anything else is asked once more; after that it is no answer.
- Ctrl+C and the end of the input are no answer. Then nothing is counted and the installation goes on.
- Without a terminal, for example when an agent runs the command, the same words come with the two commands for yes
  and no, and nobody has answered. `--format json` never asks.
- The same answer decides about the record of the installation. It needed a second yes at first, see
  [`261230-one-yes`](261230-one-yes.md).
- The words above were the first ones. Those of today, and who may answer, stand in
  [`261231-metrics-before-switching-on`](261231-metrics-before-switching-on.md).

**The message:** one for each memory and day, with a random id of that memory. It is not the id of the
installation, and it is a new one after each no and yes.

```json
{"schema": 1, "type": "daily", "id": "…", "day": "2026-12-28", "complete": true, "team": "2-5",
 "client": {"version": "0.0.1", "platform": "windows", "architecture": "x64", "harness": ["claude"]},
 "memory": {"searches": 12}, "plans": {"made": 1}}
```

- Beside the numbers of the summary it holds the version, the system and the size of the team as one of four
  ranges.
- Every key, every word and a limit for every number stand in the code. **With anything else the whole day is
  not sent.** At most 32 KB.
- `register-install --day YYYY-MM-DD` prints exactly what a day would send, and sends nothing.

**When:** a day is due six hours after its end in UTC, or when it is over on the clock of the computer if that is
later, plus up to two hours that differ from computer to computer. The next counted command starts the sending in
the background and does not wait for it. At most 14 messages each time, at most 30 days back.

| Answer of the server | What happens |
|---|---|
| 201, 200 | the day is done |
| 400, 413 | the day is done and never comes again |
| 410 | nothing is ever sent again, until the person says yes anew |
| anything else, or none within 5 seconds | the day comes again the next day |

**The address of a trial** is read only from the person's own file and only while the main switch is opened there
too. It has to be `http://`, a number of the own network and a port, and never goes through a proxy. If it is set,
the constant is not used, so trial data never reaches the real server.

**The modules**

| File | What |
|---|---|
| `scripts/agentware_lib/ops/metrics/usagemessage.py` (new) | the closed form and the check |
| `scripts/agentware_lib/ops/metrics/usagedue.py` (new) | which day is due, `usage/sent.json`, the start in the background |
| `scripts/agentware_lib/features/usagesend.py` (new) | makes the messages and gives them to the sender |
| `scripts/agentware_lib/features/usagenotice.py` (new) | the question |
| `scripts/agentware_lib/ops/metrics/usageswitch.py` | what the sending asks for; a no holds |
| `scripts/agentware_lib/features/installrecord.py` | asks before it makes the record; two options, hidden while the main switch is off |
| `scripts/agentware_register.py` | the second kind of message and the answers. It stays the only file with network code |

## Tasks

- [x] **1. The message and its check.** Tests first.
      *Check:* `tests/unit/ops/test_usagemessage.py`; days of real logs pass the check, and a marked word in any
      place is refused.
- [x] **2. The sender.** Tests first.
      *Check:* `tests/integration/test_register_sender.py`.
- [x] **3. Which day, when, and in the background.** Tests first.
      *Check:* `tests/unit/ops/test_usagedue.py`, `tests/unit/features/test_usagesend.py`; a counted command takes at
      most 20 ms longer.
- [x] **4. The question.** Tests first.
      *Check:* `tests/unit/features/test_usagenotice.py`, `tests/unit/features/test_installrecord.py`; switched off,
      `register-install` says the same as before.
- [x] **5. End-to-end test** from the question to a server on the same computer.
      *Check:* what arrived is what was written down before the run, with all 29 numbers; nothing arrives after a no,
      without an answer, or with one of the switches off.
- [x] **6. Parts 1 to 7 together** against the version before them, switched off; `gate release`.
      *Check:* the same outputs, exit codes and files; the whole suite has no failure that the version before does not have
      (on Windows).
- [x] **7. Knowledge base.**

## Decisions

| Decision | Why |
|---|---|
| Only the person's own settings file can allow the sending | A variable of a project must not decide it |
| The first day that is sent is the day after the yes | The day of the yes is only half counted |
| After a 410 the installation record does not leave either | The server wants nothing more from here |
| A place or class of a crash that this version does not know becomes `other` | Otherwise one update would cost the whole day |
| Nobody is asked while `AGENTWARE_METRICS_EMIT=0` | The answer would change nothing |

## Before it is switched on

The words of the question need a yes of the makers of memfor. A page that says what is collected, a look by a lawyer
and the server are still missing.

## How to undo it

Revert this pull request. The folder `usage/` beside `config.env` can be deleted by hand.
