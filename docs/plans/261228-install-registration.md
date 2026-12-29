# Installation: check it, keep a small record, say that it worked

- **Plan:** `261228-install-registration`
- **Date:** 2026-12-28
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan

## Goal

Today nothing tells a person that the installation worked, and nothing remembers how
memfor got onto the computer. After this change the last step of an installation checks
it, keeps one small record on the computer and says one clear sentence.

Done means:

- [x] After a complete installation the last line is "Installation successful."
- [x] If a program is missing, the command names it and ends with exit code 1.
- [x] The computer has one record with the ten fields below and nothing else about the
      person. The id stays the same when the command runs again.
- [x] Nothing leaves the computer.
- [x] It works from a checkout and from an installed copy without git.
- [x] No test is skipped or made weaker.

Not part of this plan: a server, a question to the person, a sign-in, and the installer
that will call this command.

## Design

- **The command.** `scripts/agentware register-install` looks for git, bash, `jq`, and
  Claude Code or Codex, writes `install.json` beside `config.env` and prints the result.
  `--show` prints the record and saves nothing. `--method` says how memfor was installed.
- **The record.**

  | Field | Values |
  |---|---|
  | `installId` | a random UUID, made once for each computer |
  | `installedAt` | the day of the first complete installation |
  | `platform` | `windows`, `mac`, `linux`, `wsl`, `other` |
  | `architecture` | `x64`, `arm64`, `other` |
  | `packageVersion` | the release number, else `main@<commit>`, `changed` or `unknown` |
  | `pythonVersion` | for example `3.13` |
  | `harnessInstalled` | a list of `claude`, `codex` |
  | `installMethod` | `npm`, `install.sh`, `install.ps1`, `clone` |
  | `result` | `successful`, `incomplete` |
  | `missingPrograms` | names from the fixed list of programs |

  A commit is named only when it lies on the public main branch and nothing was edited,
  because the commit of a private copy could point to one person. An installed copy has no
  git of its own, so its number comes from a file `VERSION`; git is not asked there, since
  it would answer for a home folder that is kept in git.
- **The registration is prepared and switched off.** `scripts/agentware_register.py` is a
  program of its own, because the command line tool may hold no network code. The address
  in it is empty. While it is empty no connection is opened and the network module is not
  loaded. With an address it would still send only if the person had agreed (`consent` in
  `install.json`), only the ten fields, only over https, and without following a redirect.
  The address is a constant and not a variable of the environment, so that nobody can lead
  a record to another place.
- **It never spoils an installation.** Whatever the registration does, a complete
  installation is reported as successful.

**Before an address is ever filled in,** the person has to be asked, and `README.md`,
`SECURITY.md` and `docs/GUIDE.md` have to say so. They promise that there is no telemetry
and no account. That stays true with this change.

## Tasks

- [x] **1. The command.** New `scripts/agentware_lib/features/installrecord.py`.
      *Check:* `tests/unit/features/test_installrecord.py`: each system and processor, one
      id for good, a damaged file, a missing program, a folder that cannot be written, a
      copy without git, no name and no path in the record.
- [x] **2. The registration, switched off.** New `scripts/agentware_register.py`.
      *Check:* `tests/integration/test_register_sender.py` with a server on the loopback
      address: without an address or without consent no connection is opened; with both the
      record arrives once and holds only the ten fields; a server that refuses, redirects,
      is silent or is gone changes nothing.
- [x] **3. The onboarding calls it** as one of its last steps. Guide and changelog.
      *Check:* the tests that read the onboarding skill, `steering lint`, the link check.
- [x] **4. End to end on a Windows PC** in throwaway home folders: a complete installation,
      one without `jq`, and a local npm package that puts the engine into a folder without
      git and calls the command, through `npx`, `npm install -g` and PowerShell.
      *Check:* the printed lines, the exit codes and the saved file.

## Risks

- **macOS and Linux were not tried by hand.** The unit tests stand in for them, and the
  checks of this repository run on macOS.
- **An installer that is not written yet has to call the command** at its end with its
  `--method`, and has to say itself when Python is missing, because then this command
  cannot run.

## Test proof

| What, on Windows 11 | Result |
|---|---|
| All four test tiers | 7,599 tests. 41 failures, and the same 41 fail on `main` |
| Help texts, with Python 3.13.7 | pass; they are one of the 41 only because the PC has Python 3.10 |
| The new tests, with Python 3.9 | pass |
| Structural checks, `steering lint --strict`, `gate release` | pass |
| Complete installation; the same without `jq` | exit code 0; exit code 1 and "Missing: jq" |
| Local npm package: `npx`, `npm install -g`, PowerShell | "Installation successful.", and the number of its `VERSION` file in the record |
| The same, called a second time | the same id, `install.json` unchanged |
| With a server on the loopback address | nothing arrives without consent; with it the record arrives once |

**Not run on macOS or Linux before this pull request.** The checks of this repository run on
macOS.

## What turned out differently

- An installed copy without git said `changed` instead of its number. The try with the npm
  package showed it, and the file `VERSION` is read now.
- The four tiers showed two places that also have to know a new command: the quotation in
  `docs/add-a-feature.md`, and the list in `tests/_org_writer_rows.py`.

## How to undo it

Revert the commit `feat(install): check an installation and keep a small record of it`. The
file `install.json` may stay on a computer; nothing else reads it.
