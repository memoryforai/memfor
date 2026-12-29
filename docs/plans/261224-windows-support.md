# Windows: install, save and run on a normal PC

- **Plan:** `261224-windows-support`
- **Date:** 2026-12-24 to 2026-12-25, merged on 2026-12-26
- **Type:** change to the package itself (self-extension)
- **Delivered by:** pull request 14, merge commit `c8ca279`, 22 commits, 206 files

**Written after the merge.** No plan document was written before the work. This one is put
together from the commits, the pull request and the reports made at each step. The numbers
were measured then, unless a line says otherwise.

## Goal

On a standard Windows PC agentware did not start, and where it did start it could lose data:

1. **Start.** The usual Python installer brings no `python3`, and the one Windows has is only
   a placeholder for its store. The CLI did not start and the hooks failed without a word.
2. **Saving.** The file locks need `fcntl`, which Windows does not have. Two saves at the same
   time could both report success and keep only one entry.
3. **Paths.** Git Bash read `C:\...` as a relative path. Every session looked like a first run,
   and its logs went to a stray folder inside the project.
4. **Text.** Output and files used the old Windows code page and CR LF. `recall` stopped at a
   symbol such as ✓, and transcripts were empty.

Done means:

- [x] Agentware starts with whichever Python 3 really runs, and says so when there is none.
- [x] What reports "saved" is saved, also when several processes save at once.
- [x] Windows paths mean the same in Bash and in Python.
- [x] All text that agentware's Python code writes is UTF-8 and ends its lines with LF. What
      the hooks and the loop write through `jq` followed in pull request 15.
- [x] The guard on agentware's own files recognises Windows paths.
- [x] The test suite runs on Windows, and every failure that is left is known.
- [x] macOS and Linux still run plain `python3` and keep `fcntl`.

Not part of this plan: the updater on Windows, scheduling on Windows, shortcuts for PowerShell,
and CI on Windows or Linux.

## Design

- **Locks:** `core/filelock.py` stands in for `fcntl.flock` with `msvcrt`, only where `fcntl`
  is missing. Windows frees the lock when its holder dies.
- **Busy files:** Windows refuses to replace or open a file that another process is using. One
  helper, `retry_busy`, tries again for about two seconds. macOS and Linux do not retry.
- **Python:** `scripts/hooks/python.sh` looks for a Python 3 that really runs (`python3`,
  `python`, then `py`) for the CLI, the hooks and the loop.
- **Paths:** `scripts/aw-knowledge-dir` reads drive, network and `~\` paths under Git Bash and
  prints `C:/kb`, a form that Bash and Windows programs both accept.
- **Text:** the CLI and the hooks set UTF-8, and every text file is opened with an explicit LF.

## Tasks

- [x] **1. A real lock for the index.** `05e354f`, `c01e952`.
      *Check:* `tests/unit/core/test_filelock.py`, `tests/unit/knowledge/test_atomic_save.py`.
- [x] **2. The four other locks:** preference queue, skill sync, updater state, dream. `3b76d57`.
      *Check:* `tests/integration/test_cross_process_locks.py`.
- [x] **3. Every save waits for a busy file, and joining a team takes a lock.** `a979f47`.
      *Check:* `tests/integration/test_saves_under_contention.py`.
- [x] **4. UTF-8 and LF in all text that the Python code writes.** `1896da6`.
      *Check:* `tests/integration/test_text_is_utf8_and_lf.py`.
- [x] **5. Windows paths and child processes.** `c98ce52`, `50e1166`.
      *Check:* `tests/integration/test_windows_paths_and_processes.py`.
- [x] **6. One plan or graph command at a time.** `2d6ef41`.
      *Check:* `tests/integration/test_plan_writers_take_turns.py`.
- [x] **7. The guard on agentware's own files reads Windows paths.** `1884eba`.
      *Check:* `tests/gates/test_g1harden.py`.
- [x] **8. The knowledge folder is found under Git Bash.** `e0d6b52`.
      *Check:* `tests/integration/test_resolver_windows.py`, with Python's own Windows path
      rules as the reference.
- [x] **9. Merge gates and the Codex log run in the Bash that came with Git.** `012b9b1`.
      *Check:* `tests/integration/test_gates_run_in_bash.py`.
- [x] **10. The test suite runs on Windows,** and the tests that were then found to write to
      the real home folder use a temporary one. Two more were found after the merge, see the
      end of "What turned out differently". `e69c92d`, `960a496`, `ec69851`.
      *Check:* all four tiers on Windows.
- [x] **11. Start without `python3`, repair the `PLAN_AW` and `WORK_AW` shortcuts, and check
      the tools before onboarding.** `394f461`, `66d9dcf`, `4fa8694`, `2b7328c`. Shortcuts that
      already exist have to be replaced by hand, `CHANGELOG.md` says how.
      *Check:* `tests/integration/test_windows_python_lookup.py`, and a run on a clean
      Windows 11 machine.
- [x] **12. Repair what the review found.** `44b80fd`, `c1079b8`, `6ed1425`, `6fe245d`.
      *Check:* the tests of tasks 3, 4, 7 and 8, extended.

## Decisions

| Decision | Why |
|---|---|
| The Windows lock asks again and again, and does not use the blocking mode of `msvcrt` | That mode gives up after about ten seconds. The caller would then go on without a lock |
| Plan and graph commands take the index lock that was already there, on every system | They had no lock at all. Six agents at once lost 100 of 120 tasks that were reported saved |
| Merge gates run in the Bash that came with Git, found through Git itself | The first `bash` on the path can belong to WSL, which sees other paths |
| Session start warns about a broken Python or folder, and the loop refuses to start without Python | Hooks never fail loudly, and some gates of the loop read "did not run" as a pass |
| The updater keeps refusing on Windows | Its trust check reads every Windows folder as writable by everyone. That is a security decision and was left alone |
| `core/filelock.py` has no parity row of its own, although `R-MOD-11` asks for one | The table was one row below its limit, and a test needs that row. The row for the index lock covers it. Can be added later |
| `eval --record --gate` was not run | The knowledge base used here has no gold set |

## Audit findings

**From a clean Windows 11 machine,** all fixed in task 11:

| Finding | Answer |
|---|---|
| Newer Git for Windows calls itself `cygwin`, not `msys`, so the path fix did not apply | Both names count |
| There is no `python3` on a fresh PC | The search for a Python that runs |
| Without Python the loop said "run onboarding" | Python is checked first |
| Claude Code was installed but not on the path | Onboarding looks in its folder and offers the line that adds it |

**From the review of the branch,** all fixed in task 12:

| Finding | Answer |
|---|---|
| The loop refused a plan with two or more target folders, because of a carriage return | Every line the CLI prints ends with LF |
| The lock file of the member list lay in the shared repository, so every later `kb-git pull` was skipped | It lies beside `config.env` |
| The Codex log writer got a folder and a Bash that do not work | It gets a Windows path, and the Bash that came with Git |
| The guard let `python.sh` through when only its name was given | The name is refused |

## Test proof

| On one Windows 11 laptop | Before (`041e3a7`) | After (`ec69851`) |
|---|---|---|
| `python3` is only the placeholder | the CLI does not start (exit 49) | starts |
| New session after onboarding | reports a first run | profile loaded |
| 100 saves, five processes at once | 82 reported saved, 64 kept | 100 and 100 |
| 20 plan edits, five processes at once | 15 reported saved, 13 kept | 20 and 20 |
| Five agents claim one plan, 5 rounds | two owners in 4 rounds | one owner in all 5 |
| `recall` of an entry with ✓ | stops with `UnicodeEncodeError` | works |
| `scripts\agentware` and `C:\...` against the guard | let through | refused |

The counts depend on timing, so the "before" numbers change from run to run. The first row was
measured with a stand-in for the placeholder of the Windows store. The clean Windows 11 machine
had the real one.

- **Windows, all four tiers:** 7,553 tests, 32 failures. 30 are the updater, one expects the
  help text of Python 3.13, and one fails only with a throwaway home folder. Part of the run
  was on `6fe245d`, part on an earlier version that differs only in two test support files.
- **macOS:** the required GitHub job passed on `6fe245d` merged with `main`, all 21 stages. The
  job on `ec69851` shows as failed because GitHub had no free Mac. No test ran.
- **Linux** (Ubuntu 24.04, Python 3.13): `ec69851` and `main` give the same result in every
  stage. Three stages fail on both. On `ec69851` only the stages that its last commit could
  affect were run again, the others ran before it. The last four commits were not run on Linux.
- **Clean Windows 11 machine:** start, hooks, a real onboarding, saving, search, shortcuts and
  the preview of the loop passed. That was six commits before the end.
- **`gate release`** was not run before the merge. It passed on Windows on the same day, on the
  merge commit `c8ca279`. That proves little: two of its three checks (`gold-fixture` and
  `reliability-delta`) had no earlier result to compare with, and then they pass.

**Not tested before the merge:** a complete loop run on Windows, the shortcuts with a real
Claude session, and user names with spaces or accents on the newest Git. A complete loop run
with a stand-in agent followed in pull request 15.

## What turned out differently

- It began as a repair of the index lock. The same fault stood in four more locks, and the
  team list and the plan commands had no lock on any system.
- The first repair of saving was not enough. With readers that never pause, 2 of 18 saves still
  failed. The second commit made that 0 of 152.
- Three faults were not about Windows at all and are now fixed everywhere: agents that
  overwrote each other's plan edits, team members who were lost when several joined at once,
  and the shortcuts `PLAN_AW` and `WORK_AW`, which always said "no project resolved".

Left open on purpose:

- The updater does not run on Windows.
- An agent that edits `plan.md` directly in an editor does not take the lock.
- Entries saved on Windows before this change keep CR LF, and `relate` still refuses them.
- An old copy of agentware ignores the new lock, so every copy in use must be updated.

Found after the merge and still open:

- The test modules `test_decommit` and `test_kbpull` still write to
  `~/.agentware/skills.lock.json` in the real home folder, and the first one can empty it.
- Without `jq`, the hooks still write carriage returns on Windows for values with several lines.

Followed later: schedules that said "installed" and never ran, and carriage returns from `jq`
(pull request 15).

## How to undo it

Pull request 15 builds on this one, so it goes first:

1. `git revert -m 1 cb66d98` (pull request 15)
2. `git revert -m 1 c8ca279` (this change)

Tried on 2026-12-27 on `main` at `cb66d98`: both revert cleanly, and the result is the same as
`main` before the change. Without step 1 three files conflict. Anything merged later that
touches the same files has to go before both.

Nothing was migrated and no saved file has a new format. After an undo, saving at the same time
on Windows can lose entries again. `agentware index rebuild` brings back entries whose files
still exist.
