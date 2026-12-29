# Public words: "100% private memory"

- **Plan:** `261229-private-memory-words`
- **Date:** 2026-12-29
- **Type:** change to the package itself (documentation only)
- **This pull request delivers:** the whole plan
- **Behaviour change:** none

## Goal

`README.md`, `SECURITY.md` and `docs/GUIDE.md` said "no account" and "no telemetry". A voluntary
sign-in and numbers about memfor itself are planned, so these two sentences would soon be wrong.
They leave before anything of that kind exists. What stays true, and is what people care about, is
said instead: the memory is 100% private.

**As of this change nothing is sent anywhere.** The installation record stays on the computer, and
the program that could register it has no address.

Done means:

- [x] No page of the package promises "no account" or "no telemetry" for memfor as a whole.
- [x] The three places say what is private, and name the two ways in which a memory leaves the
      computer: the git server that the person chose, and the model provider of their agent.
- [x] "No account or token needed" stays where it is about repeating the benchmark. It means the
      dataset there and is still true.

## Design

| File | Before | Now |
|---|---|---|
| `README.md`, introduction | "nothing phones home, and there's no account or hosted service in the loop" | "Your memory is **100% private**: it stays in that directory and in the git server you choose for it" |
| `README.md`, comparison | "Local-first — your data in plain files, no account/SaaS" | "100% private memory — plain files on your own disk" |
| `SECURITY.md` | "Local by default. No account, no hosted service, no telemetry." | "100% private memory", with the git server and the model provider named |
| `docs/GUIDE.md` | "No service, no account, no fee, nothing phoned home." | "100% private memory, and no fee." |

Not chosen: announcing the sign-in or the numbers here. Neither exists yet; the text that explains
them comes with them, and before the first number leaves a computer.

## Tasks

- [x] **1** Change the three files. *Check:* a search for "no account", "no telemetry" and
  "phones home" finds only the two sentences about the benchmark.
- [x] **2** Run the checks for documents. *Check:* links, claims and the merged README pass.

## Test proof

- `tests.gates.test_readme_union`, `tests.gates.test_repo_standard`, `tests.gates.test_markdown_links`
  and `tests.gates.test_plan_artifact_refs` give the same result as on `main`.
- The whole suite runs in the checks of this pull request.

## Undo

Revert the commit. Nothing else depends on it.
