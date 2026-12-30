# The loop: a model for each task, and a stronger one when a task gets stuck

- **Plan:** `261224-model-per-task`
- **Date:** 2026-12-24, state of 2026-12-29
- **Type:** change to the package itself (self-extension)
- **This pull request delivers:** the whole plan, issue 3
- **State:** all tasks complete; ready for final review

The change was contributed from outside. This document was written by the maintainers from the
code, the pull request and their own checks.

## Goal

Planning needs a strong model. Many tasks do not, and a smaller or local model does them faster
and for less. Until now the loop knew one model for each phase, set in the configuration. Issue
3 asks for a model for each task, and for a stronger one when the small one does not get there.

Done means:

- [x] A task in `plan.md` can name its model.
- [x] The models of the three phases can be set for one run, without changing the configuration.
- [x] A task that stays open after a number of tries goes on with a stronger model, once. The
      next task starts with its own model again.
- [x] The step from a local model to a cloud model works: program, provider and model change
      together.
- [x] A wrong model tag or a missing value stops the loop at the start, with a message.
- [x] **Every model name that works without this change still works.** Fixed: unknown IDs
      pass through to the configured runtime, refusing only known cross-runtime mismatches.

Not part of this plan: choosing a model automatically, and new settings in the environment or
in `config.env`.

## Design

- **Tag:** `- ⬜ **1** [model: haiku] ...`, only directly after the task number. A tag elsewhere
  in the text is just text. Names with `[1m]`, with `@` and with a program in front, such as
  `codex/lmstudio:NAME`, are read. A broken tag stops the loop.
- **Flags:** `--pre-model`, `--main-model`, `--post-model`, `--fallback-model`, and
  `--escalate-after` (default 2).
- **What wins:** for the main phase the stronger model after a stall, then `--main-model`, then
  the tag, then the configuration. What a person types for a run beats the plan, because the
  agent edits the plan itself.
- **Program and model together:** `_apply_model_spec` in `scripts/loop/spawn.sh` turns one name
  into program, local provider and model. Claude names go to `claude`, OpenAI cloud names to
  `codex`, other names stay with the program that is set.
- **Stronger model:** `check_task_escalation` in `scripts/loop/safety.sh` counts the tries on
  the same open task, also when files changed. It is separate from the stop after several tries
  without any progress.
- **At the start:** `validate_model_routing` checks the four models and all tags of open tasks
  before anything runs, in the preview too.

## Tasks

- [x] **1. Flags for one run.** `args.sh`, `usage.sh`, `routing.sh`, `dryrun.sh`.
      *Check:* `test_cli_flags_reject_missing_values_and_validate_escalate_after`.
- [x] **2. A tag for each task.** `markers.sh`, `mainloop.sh`, and one sentence for the planner.
      *Check:* `test_current_task_model_matches_prefix_only`,
      `test_current_task_model_accepts_complex_ids_and_reports_malformed`, and a plan with tags
      that passes `plan lint --strict`.
- [x] **3. Program, provider and model change together.** `spawn.sh`.
      *Check:* `test_resolve_role_axes_and_validation_handle_codex_local_and_cloud`.
- [x] **4. A stronger model when a task stays open.** `safety.sh`, `mainloop.sh`.
      *Check:* two tests that run the real `run_main_loop` with stand-ins for `claude` and
      `codex`, and compare the model of each try.
- [x] **5. Answer the review.** `ff235a0`, `ecc9980`.
      *Check:* the eight points below, each tried again by the maintainers.
- [x] **6. Keep every model name that works today.**
      *Check:* `test_unknown_and_alias_models_pass_through_in_dryrun` verifies `fable`,
      `opusplan`, `best`, `glm-4.6`, and a Bedrock inference profile ARN pass through to
      `claude` unchanged in `--dry-run`.
- [x] **7. Say it in the documents.** Updated `docs/loop.md`, `docs/GUIDE.md`, and
      `CHANGELOG.md` with the five flags, `[model: <id>]` prefix tag, and escalation rules.

All tests of tasks 1 to 4 are in `tests/integration/test_loop_model_routing.py`.
Those of task 8 are in `tests/integration/test_loop_modelspec.py`.

- [x] **8. Two last edge cases, by the maintainers.** `modelspec.sh`, `spawn.sh`, `mainloop.sh`.
      *Check:* `test_configured_model_keeps_its_configured_runtime` and
      `test_tag_written_during_the_run_never_stops_the_loop`.

## Decisions

| Decision | Why |
|---|---|
| Flags and tags only, no new `AGENTWARE_*` settings | The tables that compare all settings stay as they are |
| `--main-model` beats the tag | The person who starts the run decides, not the plan |
| `--escalate-after` may not be higher than `AGENTWARE_NOPROGRESS_LIMIT` | The loop would stop before the stronger model gets its turn |
| Tries are counted for each task, also when files changed | A small model that keeps editing and failing is the case issue 3 is about |
| A tag that cannot be read is refused at the start. In a running loop it is logged and the default model is used | The person is still there at the start. A started loop is trusted to finish |
| A model from the configuration keeps its configured program | Behind a gateway `claude` can serve `gpt-5.5`, and `codex` can serve a Claude name |

## Audit findings

**The review of 2026-12-26** asked for eight changes. Tried again on 2026-12-27 on `ecc9980`
merged with `main` at `cb66d98`:

| Point | Now |
|---|---|
| 1. A tag changed the model but not the program | Fixed. With a local main phase, `[model: haiku]` starts `claude`. `codex/lmstudio:opus` is refused |
| 2. `--escalate-after 4` never took effect | Fixed. Refused with both numbers. 3 is accepted |
| 3. A model that tries and fails never got a stronger one | Fixed. Two tries that edit files, then the stronger model |
| 4. Tags were misread | Fixed. A tag in the text is ignored, `[1m]` and `@` are read, an unclosed tag stops the loop |
| 5. A tag beat `--main-model` | Fixed. The preview shows which one wins |
| 6. `--fallback-model --dry-run` started a real run | Fixed for the five new flags |
| 7. The change in `mainloop.sh` had no test | Fixed. Without that change both new tests fail |
| 8. Two tests depended on the machine | Fixed. They pass with team mode, Codex and a model set in the environment |

**New on 2026-12-27, fixed in `9d3ff3f`.** The loop refused to start with model names that
work today, even when none of the new flags or tags is used. Each name was set as
`AGENTWARE_MODEL`, with the preview (`--dry-run`):

| Name | `main` | This change |
|---|---|---|
| `opus`, `claude-opus-5-6` | works | works |
| `fable`, which `claude --help` names as an alias | works | refused |
| `opusplan`, `best` | works | refused |
| the address of an own model profile at a cloud provider | works | refused |
| a model behind a gateway, for example `glm-4.6` | works | refused |

"Works" means that the preview passes the name on to `claude` unchanged. No model was called.

*Cause:* `_is_claude_model_name` is a fixed list, and with `claude` every other name is an
error. `docs/loop.md` promises "any runtime model id". *Proposal:* with `claude` set, pass a
name that is not known on as it is, and refuse only what surely belongs to another program.

**Small, does not block.** The preview's line "Runtime (main)" still names the program from the
configuration, also when a tag or a model name chose another one. The command printed below it is
right.

**New on 2026-12-29, fixed by task 8.** A configured `gpt-5.5` with `claude` started `codex`, and
`gpt-oss-120b` was refused at the start. A broken tag that an agent wrote during a run ended the
loop. Now 26 combinations of program, provider and configured model give the same preview as `main`.

**Behaviour change:** none without the new flags and tags, except one sentence for the planner and
one log line for each step when a model is set. Approved by the owner on 2026-12-29.

## Test proof

- **macOS:** the required GitHub job passed on `ecc9980` merged with `main` at `cb66d98`, all 21
  stages. That includes pull requests 14 and 15.
- **Windows,** the same merged state:
  - The 9 new tests and the 35 tests of `plan lint` pass.
  - 17 of 18 other test files about the loop pass. The one failure is the updater's trust
    check, which refuses Windows. It is the same on `main`.
  - The test file of the review step has 8 failures in 14 tests, the same 8 as on `main`.
    Seven use a stand-in that Windows cannot start, and one needs the right to make links.
- `steering lint`, `scaffold check`, the manifest, the size limits, the layer rules, the test
  ownership and `gate release` pass.
- **Not tested:** a real run with paid or local models, and Linux. All runs used stand-ins or
  the preview.

## What turned out differently

- The first version changed only the model. Since the review, program and provider change too.
- The first version gave a task a stronger model only when nothing at all had happened. Now it
  counts the tries.
- An OpenAI or Claude name chooses the program only when it is given for the run: by a flag, a
  tag or `--fallback-model`. For a while it did so in the configuration too, and `gpt-5.5` with
  `claude` started `codex`.
- The rules for model names have a file of their own, `scripts/loop/modelspec.sh`.

Left open on purpose:

- The older flags, such as `--agent`, still take the next flag as their value. That fault is
  older than this change and is repaired separately.

## How to undo it

Revert the merge commit of this pull request with `git revert -m 1 <commit>`. Tried on the
merged state above: it reverts cleanly, and the result is the same as `main` before. Tags that
are already in plans can stay. Without this change they are just text.

Nothing is migrated and no saved file has a new format.
