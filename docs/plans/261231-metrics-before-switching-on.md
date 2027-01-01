# Metrics: what has to be right before they are switched on

- **Plan:** `261231-metrics-before-switching-on`
- **Date:** 2026-12-31, built on 2027-01-01
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** nine repairs that came out of two more reviews of the metrics in `main`

## Goal

Before somebody switches the metrics on, three things have to be true: who says yes has read what is sent, a yes holds
only for the person and the computer it was given on, and the numbers are right. **This switches nothing on. There is
still no address of a server, and nobody is asked.**

Done means:

- [x] Who says yes has read that it is sent, to whom, and every kind of number that is in it.
- [x] Only a person can say yes, and only for the computer they sit at.
- [x] Each field of a message holds a word or number of a closed form, whatever stands in the file it comes from.
- [x] No command waits for the counter, switched on or off.
- [x] As shipped nothing is different, except that commands start a little faster and `install.json` has one more line.
- [x] No test was skipped or made weaker.

## Does the engine behave differently?

No: not for an agent, a loop or a memory. Three files that are not of the metrics have a small addition that nobody
else notices: `core/wholefile.py` (a writer can say how long it waits for a busy file; without that it waits as
before), `ops/saver.py` (a fault of memfor itself is also counted, if the counting is on) and `verbs.py` (a package can
name modules without a command, and a start does not load them).

## The repairs

| No. | What was not right yet | What it is now | Where |
|---|---|---|---|
| 1 | The question said "counts" and did not say that something is sent; some fields had no word in it | New words, below. A test takes every field of both messages and wants a word for it in the text, so no new field can come in silently | `features/usagenotice.py` |
| 2 | `config --set-usage-metrics on` did not say what it lets go | It shows the same words first, and its help says it too. While the main switch is off it shows nothing, because then nothing is counted | `features/configcmd` |
| 3 | The question only looked for a terminal | It is asked only where a person sits: no chat and no automatic build has started the command. Else the words come with the two commands, as before | `features/usagenotice.py` |
| 4 | A copy of the home folder took the yes and the ids along | Both are tied to the settings folder in which they were made, by the number that the file system gives it. A copy has another number: there the person is asked again, and the installation gets its own id. The number is never sent | `usageswitch.py`, `usageconsent.py`, `installrecord.py` |
| 5 | Two fields of the record were sent as they stood in `install.json` | The sender has a form for each field: a date, one of the known words, a version number. What does not fit is not sent, and the engine makes it anew | `agentware_register.py`, `installrecord.py` |
| 6 | On Windows, a counter file that another program had open held each command up for 2.4 seconds | The counter waits about 50 ms, then lets this one number go. A yes, a no and the sending wait as before | `core/wholefile.py`, `core/filelock.py`, `usageswitch.py` |
| 7 | One person with two computers: a note counted on both, because a save brings it to the other | A command that saves a note (`learn`, `decide`, `prefer capture`, `index add`) leaves a line with its fingerprint, as `learn` in a loop did already. A day counts only the notes with such a line | `usagecount.py`, `usageday.py` |
| 8 | A fault of memfor inside the automatic save was not counted as a crash, because it ends no command | It is counted where the save notes it down. What git or the disk says no to, and a lock that somebody holds, are still no crash | `ops/saver.py` |
| 9 | Switched off, a command started about 25 ms later than before the metrics | What makes and checks the message of a day is loaded only by the three commands that need it | `verbs.py`, `installrecord.py`, `metricscmd.py` |

**Small ones that go with them:** after the answer "stop" of a server the record is not sent again before a new yes; a
second yes never sends a record that has arrived; no yes is taken if the settings folder lies inside a memory; a
version number has at most three digits in each part.

**The words of the question**

> memfor sends its makers once a day how it is used, so that they can make it better: how many chats, searches, notes,
> plans, tasks and loops, how loops and their reviews ended, what kind of errors came up, which models and which skills
> of memfor, how many tokens, how long things took, and roughly how large your team is (1, 2 to 5, 6 to 20, or more).
> With it go random numbers instead of your name, the version of memfor, the system and the kind of processor, which
> agent and which Python you have, when and how memfor was installed, which programs were missing then, and this answer.
> Never your chats, notes, code, what you typed, file names or your name. If a loop failed, the name of a common program
> such as npm can be in it.
> See exactly what is sent of a day: `scripts/agentware register-install --day YYYY-MM-DD`
> Stop at any time: `scripts/agentware config --set-usage-metrics off`
> Is that all right? [Y/n]

## Two things that turned out differently than planned

- **Loading late is not enough.** At each start memfor looks through all its modules for commands, and that loads them
  all. So two packages now name their modules without a command in `__without_verbs__`, and the look leaves those alone.
  A command in such a module would vanish from `--help`, so a test loads each one that is named and refuses it.
- **The save catches its faults in six places**, not in one. They all go through one function of `ops/saver.py`, so the
  count stands there and `features/aftercommand.py` stays as it was.

## Tasks

- [x] **1. What a person says yes to:** repairs 1 to 3. *Check:* `tests/unit/features/test_usagenotice.py`,
      `test_usage_config.py`
- [x] **2. What the yes is good for:** repairs 4 and 5 and the small ones. *Check:* `tests/unit/ops/test_usageconsent.py`,
      `test_usageswitch.py`, `tests/unit/features/test_installrecord.py`, `tests/integration/test_register_sender.py`
- [x] **3. What the counter does to a command:** repairs 6 and 9. *Check:* `tests/unit/ops/test_usageswitch.py`,
      `tests/unit/core/test_filelock.py`, `test_wholefile.py`, `tests/unit/cli/test_verbs.py`
- [x] **4. Right numbers:** repairs 7 and 8. *Check:* `tests/unit/ops/test_usageday_memories.py`,
      `test_usagecount_loopnotes.py`, `test_usagecount_saving.py`
- [x] **5. Each repaired line weakened once:** 55 changes, and each one turns a test red.
- [x] **6. The whole way:** a made-up new person gets memfor, answers, works for two days with real commands, hooks and
      loops, and says no at the end. Everything goes to a server on the same computer and is compared with what was
      written down before.

## Limits that stay

- The image of a whole disk takes the yes along: there the folder has the same number.
- On some drives of a network a folder can get another number. Then the person is asked once more.
- A record that an earlier version has saved does not say which folder it is of, and keeps its id.
- A note counts only if a command of memfor has saved or registered it. After a file written by hand and an
  `index rebuild` alone it does not.
- Two setups in the same second can send two ids.
- Who says no at the installation and yes later has a record that says no: it is the answer at the installation.
