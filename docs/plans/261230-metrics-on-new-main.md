# Metrics: fitted to the new main

- **Plan:** `261230-metrics-on-new-main`
- **Date:** 2026-12-30
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the merge of the metrics with `main`, after "every note is saved in git and sent
  at once" (#30)

## Goal

Both work together: a command does its work, may be counted, and is then saved and sent. **The metrics stay switched
off, and there is still no address of a server.**

Done means:

- [x] As shipped every command goes exactly as in `main`.
- [x] With the counting on, a command that writes a note is counted once.
- [x] No test was skipped or made weaker.

## Does the engine behave differently?

No. While the main switch is off, nothing is counted, asked, started or sent.

## The one place that needed thought

`main()` in `scripts/agentware_lib/cli.py`. Two rules:

1. **The count comes right after the command, before the save.** A save can bring the notes of teammates into the
   folder, and what they bring is not what this command did. And after a save the exit code also says whether a note
   was laid aside, which is no failure of the command.
2. **An error is counted wherever it ends a command.** Since #30 the settings are read before the command begins, so
   an error in them comes earlier than it did. A refusal is no error: no memory at the place that the settings name,
   or somebody else is saving (both end with 125).

The other nine places that git could not merge by itself: five lists that are generated anew, and four where both sides
had added lines.

## One writer for every file

`main` has the rule that only `core/wholefile.py` may move a new text into place, and a test for it. The two small files
of the counter (`state.json`, `sent.json`) had a writer of their own; they use that one now. With it:

- The side file has another name, `.tmp-` and eight signs. A no deletes one that a killed write has left, as before.
- That writer makes a missing folder. The counter's folder must not come back by itself, because the state in it is the
  proof of a yes. So this is asked before.

## Three tests follow the new `main`

- A setting that leads to no memory ends a command with 125 and not with 1. The test that the switched-off summary
  reads nothing uses an empty folder now, and also looks that it stays empty.
- The loop has one prompt less, the one for a merge.
- The error for a lock that is held has its reasons with it.

## Tasks

- [x] **1. The merge**, with both rules in `cli.py`, and the generated lists anew.
- [x] **2. Tests for the place where both meet**, `test_usagecount_saving.py`: counted once and before the save; what a
  save brings is not counted; the same words and exit code, counted or not, with a real git memory; refusals and early
  errors. Each of ten weakened lines makes a test fail.
- [x] **3. All of it together:** the gates, the tests of the metrics, the live rows, the comparison with `main` while
  switched off, and a made-up new person from the installation to the numbers that arrive at a test server.

## Fitted once more, 31 December 2026

`main` went on to `f3cd367`: the safety checks of #25. Both sides changed four files, all of them the change log or
generated lists, and Git stopped at two numbers in those lists; they are made anew. No line of code meets.

- [x] **4. The merge with `f3cd367`**, the lists anew, and the checks of task 3 again, with the new tests of #25.

## Undo

Take the merge commit back. The metrics are then on the older `main` again.
