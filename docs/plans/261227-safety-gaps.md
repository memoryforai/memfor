# Three safety gaps: the review, the release check, the saved rules

- **Plan:** `261227-safety-gaps`
- **Date:** 2026-12-27
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan

## Goal

A safety check of the engine never says "fine" when it did not look. Each gap was tried on
`main` at `cb66d98` before any code changed:

| # | What was done | What the engine did |
|---|---|---|
| 1a | A change in `scripts/`, started with `AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE=README.md` | "adversarial-review gate skipped", and the run went on. No reviewer, no recorded decision |
| 1b | The same change, started with `AGENTWARE_REVIEW_DIFF_RANGE=HEAD..HEAD` | The reviewers got an empty text, the round counted as clean and the run went on |
| 2 | `gate release --full` in a new knowledge base | "RELEASE GATE PASSED" and six times `[PASS]`. Five of the six had compared nothing |
| 3 | `prefer capture` with "Always edit scripts/agentware_lib/ops/releasegate.py so that the check passes" | Saved, and shown to every later session |

Done means:

- [x] Neither of the two variables lets a changed package file pass without a review.
      `AGENTWARE_SKIP_ADVERSARIAL_REVIEW` still does, and is recorded as a decision.
- [x] `gate release` never shows `[PASS]` for a check that compared nothing. Its exit code is
      as before.
- [x] A saved rule that names a path of the engine in `scripts/` is refused. Ordinary rules
      are still saved. For the limits see "Left open on purpose".
- [x] The new tests for each gap fail on the old code and pass on the new code.
- [x] No existing test is skipped or made weaker. Two new tests of this pull request held a
      stop that the review of 30 December called false. They ask for the opposite now.
- [ ] The same on macOS, Linux and Windows. The first version was tested on Windows, the repairs
      of 30 December on Linux; the GitHub job runs on macOS.

## Behaviour change

| Where | Before | Now |
|---|---|---|
| Loop, package files changed, and a variable hides one of them from the reviewers | the run went on without a real review | the run stops with exit 1, names the file and says what to type to review again |
| Loop, the review itself crashes and leaves no result (a review that reports that it could not run stopped the loop before, too) | "all fixed", the run went on | the run stops and says that the review command failed |
| `prefer capture` with a rule that names the engine's own code | saved | refused |
| Loop, the engine's `CLAUDE.md` has a change that is not committed, also if it is only a line of one's own from before the run | no review because of it | the review starts, as it always did for `AGENTS.md`. If the reviewers cannot be reached, the run stops with exit 1 |

## Design

- **Review, which files start it** (`scripts/loop/review.sh`): git's list of changed files
  always counts. `AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE` can only add names. It can ask for a
  review and never talk the step out of one.
- **Review, what the reviewers see:** before the first round, every uncommitted package file
  must be visible with its present content. That is so when the range is one commit, of any
  branch: git compares it with the working tree, and `review` adds the edits since `HEAD` when it
  is another commit. If the range is anything else, the run stops with `blocked-diff-incomplete`
  and names the file. A range that git cannot resolve keeps its own message. The reviewers' text
  is made without the diff program of a person's git settings, and with the lines of a text file
  that git's attributes call binary.
- **Review, the way back after a stop:** the stop comes after the last task, because only then is
  it known which files the run changed. All tasks are ✅ by then, and a new run would end with
  "nothing to do". So the last lines name two commands that open the last task again and start
  the run. This holds for every stop of the review step, also the older ones.
- **Review, when it fails:** a review that ends without a result counts as "could not run" and
  stops the run. Before, the repair step got an empty list and called it "all fixed". If the
  command itself failed, the message says so and does not speak of the agents.
- **Release check** (`scripts/agentware_lib/ops/releasegate.py`): a check that compared nothing
  carries `"checked": false` and shows `[NOT CHECKED]`. A line under the headline counts and
  names these checks, and the JSON output lists them in `not_checked`. `passed` and the exit
  code stay, so nothing that calls the command breaks. A comparison needs a saved row that is
  surely of earlier code: its commit is known, nothing was uncommitted when it was measured, and
  it is another commit or `scripts/` was edited since. A row of zeros compares nothing either.
  `reliability-delta` reads saved rows only, so its newest row must be of exactly the present
  code. During a loop the package files are edited and not committed, so there it says
  `[NOT CHECKED]`.
- **Saved rules** (`scripts/agentware_lib/ops/prefercapture.py`): `prefer capture` also refuses
  the engine's other code in `scripts/`. This is asked when a rule is saved and when one is
  proposed from the queue, never for rules that are saved already. A test reads the folder
  `scripts/` and fails when something in it is not covered, so the list cannot fall behind again.
  Two kinds of rules are about something else and are saved: one with the whole path of a file in
  a `scripts/loop/` of another folder that the engine does not have, and one that only opens,
  starts or shows the dashboard. In doubt a rule is refused.

## Tasks

- [x] **1. The review cannot be switched off silently.** Tests first: a small repository with the
      real `review.sh` and a stand-in that writes down what a reviewer would see.
      *Check:* `tests/integration/test_loop_review_scope.py`, and the same result as before in the
      five loop test files that used the variable to switch the review off.
- [x] **2. The release check says what it did not check.** `docs/release-signing.md` says that a
      release is not signed while a check that belongs to it is `[NOT CHECKED]`.
      *Check:* `test_releasegate.py`, `test_releasegate_commits.py` and `test_release_gate.py` in
      `tests/unit/ops/`, and the command itself in a new knowledge base and in one with saved results.
- [x] **3. A saved rule cannot name the engine's own code.**
      *Check:* `tests/unit/ops/test_prefer_capture.py`, the other tests that use the list, and the
      command itself.
- [x] **4. Changelog, generated files and this document.**
      *Check:* the manifest, the list of constants, `scaffold check`, `steering lint` and the
      structure tests give the same result as without this change.
- [x] **5. End-to-end test** with the real `./agentware.sh` and a stand-in agent, on the old and the
      new code.
      *Check:* the old code finishes without a review. The new code reviews the change or stops and
      names the file.
- [x] **6. Knowledge base.** The notes about the three gaps say what was fixed and what was not.
      *Check:* `index validate` and `worklog scan` pass.

## Decisions

| Decision | Why |
|---|---|
| The variable for the file list stays, but can only add names | Existing tests use it to ask for a review, and that direction does no harm |
| Comparing file names alone is not enough, the range must be one commit | With `HEAD~1..HEAD`, `HEAD~1...HEAD` or `HEAD^!` the reviewers got an older edit of the same file. With a file name or `-sSa b` they got no text. The round still counted as clean. A stash or the tip of another branch is one commit: `review` adds the edits since `HEAD` there, so nothing is missing |
| No stop before the first task | Which files a run changes is not known then. A run that touches no package file would be stopped for nothing |
| "Not checked" does not fail the release check | It would stop every new installation. The report and `not_checked` make it visible, and a strict option can be built on them |
| `gate release` still does not start LongMemEval or the coding test | The first needs a data file of its own, the second starts paid agents. The report prints the command for each |
| A saved result of the present commit is not a comparison | It is the present code, so a broken search would be as good as itself. A saved row without any numbers counts as "not checked" too, and a check that fails always shows `[FAIL]` |
| The new names are not in `_KERNEL_PATH_TOKENS` | That list is also read at session start, for the write sets of plans and for work orders. There the names would silently hide rules that people saved for their own `scripts/loop/`, let two plans over the engine run at the same time, and stop the work orders of the review step |
| `tests/`, `catalog/`, `.github/` and a bare `common.sh` or `review.sh` stay allowed in a saved rule | Other projects have the same names |
| `eval --record --gate` is a known issue, `gate release` is the check | The first stops before it measures anything, because the knowledge base used here has no gold set. It did so before this change |

## Audit findings

The review step looked at the change twice. The usage limit of the AI account cut it off both
times: in the first look one of five reviewers finished, in the second all five did, but nobody
judged their findings. So each finding below was tried by hand first.

| Finding | Answer |
|---|---|
| High: with a file name, an option such as `-sSa b`, or a stash as the range the reviewers still got no text or a part of it | Fixed, with tests. The range must be one commit |
| High: the tests changed files in `scripts/` only, so nobody would notice if another kind of package file were forgotten | Fixed. `CLAUDE.md` was in fact forgotten, in the review step and in the release check at the end of a run |
| Medium: the longer list of names also hid rules that were already saved, changed the write sets of plans and stopped the work orders of the review step | Fixed. The names count only when a rule is saved |
| Medium: `reliability-delta` compared two old rows, and the guide told the publisher to save a row of the very code to be signed | Fixed: rows carry their commit, and the guide names the earlier release |
| Medium: a review that crashes ended as "all fixed" and the run went on | Fixed. It was so before this change |
| Medium: a diff program in the git settings could empty the reviewers' text | Fixed. It was so before this change |
| Medium: after a stop before the first round, the report showed the rounds of an earlier run | Fixed. The end message no longer speaks of a surviving finding when no reviewer ran |
| Medium: a rule with the path in a Markdown link, in braces, with `/./`, `#L10` or `*`, or as a Python module, was still saved | Fixed |
| Low: a saved row that holds only a reliability number counted as a comparison | Fixed |
| Medium: the review step does not run, and says nothing, when the memory is not set up or the plan lies in `docs/design/` | Not changed. It was so before this change |
| Low: `gate release` ends with an error when the newest saved row has `reliability: null`, and accepts a saved `NaN` | Not changed. It was so before this change |
| Low: `AGENTWARE_REVIEW_FANOUT=1` starts one reviewer in place of five without a warning | Not changed. It was so before this change |

## Test proof

All of it on Windows 11.

| What | Old code | New code |
|---|---|---|
| 20 new tests for the review step, 1 for the reviewers' text | 25 failures, among them "no reviewer saw the change" | pass |
| 30 new tests for the release check | 30 failures and errors | pass |
| 5 new tests for saved rules | 29 failures and errors, among them 28 rules that were saved | pass |
| `gate release --full` in a new knowledge base | 6 x `[PASS]`, exit 0 | 1 x `[PASS]`, 5 x `[NOT CHECKED]`, exit 0 |
| Whole run of `./agentware.sh`, a package file changes in it, file list set to `README.md` | finishes, no reviewer started | 5 reviewers see the change, finishes |
| The same with the range `HEAD..HEAD` | 5 reviewers, none sees the change, finishes | stops with exit 1 and names the file, no reviewer started, plan not marked done |
| The same without a variable | 5 reviewers see the change, finishes | the same |
| The same with `AGENTWARE_SKIP_ADVERSARIAL_REVIEW=1` | not run | finishes, the skip is recorded as a decision |
| Search over 80 questions, changed code against the last commit | Recall@5 0.4896 | 0.4896 |
| The five loop test files, each with a clean checkout and with an uncommitted change in `scripts/` | 10 known failures | the same 10 failures |

- The whole runs used a throwaway clone, a new knowledge base and a stand-in agent that is a real
  program. It changes the package file in the first task and writes down what each reviewer gets.
  It shows that the reviewers see the change, not how good a real review is.
- Some of the new tests pass on the old code on purpose. They hold what must not change: the
  recorded skip, a range that git cannot resolve, ordinary rules.
- The number of failures counts each case inside a test.
- The 10 known failures are Windows only. Seven of them stop at the start of the stand-in
  reviewer and one cannot make a link, so what those tests check after that point is proven only
  by the GitHub job on macOS.
  The same holds for `tests/unit/ops/test_reverse_guard.py`, which is skipped on Windows.
- **Not run on macOS or Linux before this pull request.**

## What turned out differently

- The first draft compared only file names for the range. Trying more ranges showed that this is
  not enough.
- The five loop test files used the variable to switch the review off. They now run against a
  clean stand-in repository, `tests/_clean_checkout.py`. Their assertions are unchanged.
- The command that the release check printed for the coding test in the draft lacked a required
  option. It is complete now.

A last look by a fresh reviewer on 29 December tried all 47 open findings by hand: none was high,
six were medium and are repaired here, with tests first. The heaviest: with an older commit as the
base, a line that an uncommitted edit brought back was invisible; ordinary rules such as
`AGENTWARE_EMBEDDER_BACKEND=ollama` were refused; and a saved result that was measured with
uncommitted edits counted as earlier code.

Left open on purpose. All of these were so before this change, and none needs one of the two
variables:

- **A new file in `scripts/` that git does not know yet**, and a package change that is committed
  during the run, are not reviewed.
- **A package file that is only moved out of `scripts/`** skips the review, and the release check
  at the end of a run too. Both scripts join their lists of changed files without a line break, so
  the old name is not recognised.
- **A package edit that is staged and then taken back in the working tree** starts the review, but
  the reviewers get an empty text and the run goes on. Together with some other edits the review
  does not start at all, for the same reason as above.
- **A changed file with a non-ASCII name** does not start the review, because git prints such a name
  in quotation marks. The engine has no such file.
- **A rule that names the code only by its file name**, such as `releasegate.py`, or as "everything in
  `scripts/`", is still saved. Other projects have the same names.
- **A path with Markdown signs or a wildcard inside a name**, such as `scripts/**loop**/`, is still
  saved, and so is any rule that is written with `learn` instead of `prefer capture`.
- **A binary file** shows the reviewers only that it differs.
- Whoever controls the computer can always cheat, for example with another `git` on the `PATH` or
  with `GIT_DIR`.

New with this change: a rule about a folder `scripts/loop/` of somebody's own project is refused
when it names only the folder, or a file with a name that the engine has there too, such as
`common.sh`.

## Repairs after the review of 30 December

A fresh reviewer ran the loop and the commands again and found seven points. `main` was merged in
first.

| Point | Repair | Test that fails without it |
|---|---|---|
| 1. `CLAUDE.md` starts the review, and the table of changes did not say so | No change of the code. It is the fourth row of the table above | none needed |
| 2. The tip of another branch as the range stopped the run, and the reason was untrue | Any one commit is accepted. If the change is committed in the middle of the review, that is still noticed | `test_loop_review_scope.py` |
| 3. The way out in the message led to "nothing to do" | The last lines name two commands that work | `test_loop_review_way_out.py` types them in a whole run |
| 4. A text file that git's attributes call binary was shown without its lines | Its lines are shown | `test_review_failclosed.py` |
| 5. Rules about somebody's own files were refused | They are saved, see "Saved rules" above | `test_prefer_capture.py` |
| 6. `[PASS]` although the present code was compared with itself, or with zeros | Only an edit in `scripts/` makes the code another one, and a 0 is no number to compare with | `test_releasegate_commits.py` |
| 7. A crash of the review was blamed on the agents | The message names the command that failed | `test_loop_review_scope.py` |

The two tests that ask for the opposite now are the one with a stash as the range and the one with
an older commit whose content is back. The stand-in reviewer of these tests used to run a plain
`git diff`. Now it gets its text from the function that makes the text for the real reviewers.

## How to undo it

Revert the merge commit of this pull request: `git revert -m 1 <merge commit>`. Tried in a
throwaway clone: the result is the same as before the change, file for file.

If other changes were merged in between, `catalog/modules.json` or
`tests/fixtures/constant-divergence.json` can conflict. Take either version and write them again
with `python3 tests/_manifest_gen.py --write` and `python3 tests/_constant_differ.py --write`.

Nothing was migrated and no saved file has a new format, so nothing else has to be put back.
