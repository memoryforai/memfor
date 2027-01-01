# From one large script to small modules

- **Plan:** `260813-modular-core-adoption`
- **Date:** 2026-08-13 to 2026-11-10, merged on 2026-11-10
- **Type:** change to the package itself (self-extension)
- **Asked for in:** [issue 9](https://github.com/memoryforai/memfor/issues/9)
- **Delivered by:** 146 commits pushed to `main`, without a pull request. They can be read
  together at [`3c25cdd...97e6040`](https://github.com/memoryforai/memfor/compare/3c25cdd...97e6040)

**Written after the merge.** Issue 9 asks for the design document of this change, and the
repository had none. This one is put together from the issue, the commits and
[`docs/architecture.md`](../architecture.md). File sizes and start-up times were measured
again on 2027-01-01. The other numbers come from the commit messages.

## Goal

Issue 9 was opened about `agentware.sh`, the script that runs the loop, with 1,961 lines. The
larger part of the problem was `scripts/agentware`: 34,792 lines (1.5 MB) in one file. The issue
names what that cost:

1. **Reviews.** Changes were hard to review.
2. **Context.** An agent had to read the whole script to understand one part of it, and every
   task paid for that again.
3. **Risk.** Contributing was slow, and a change could easily break something else.

Done means:

- [x] Every command lives in a module of its own area, and the large file is gone.
- [x] Every command and option that existed before still exists.
- [x] A new command is added in one module, not in a central list.
- [x] Tests enforce the limits, so the code cannot grow back into one file.

## Design

### Two copies become one

The modules did not start from nothing. A second copy of agentware had already been split into
modules. The commits call it the donor. The two copies had drifted apart, and each could do
things that the other could not. So this was a merge as much as a split, and the rule was that
the result keeps what either copy could do.

### Layers

The code lives in `scripts/agentware_lib/`. A module may import only from its own layer and the
layers above it in this table:

| Layer | Holds |
|---|---|
| `core` | small, stable parts that every layer may use |
| `knowledge` | reading and writing the knowledge base |
| `retrieval` | search, ranking, and the checks on both |
| `ops` | metrics, team tools, checks, plans |
| `features` | optional parts, such as fanout, the nightly run and skills |
| `cli` | builds the command line |

An import in the other direction fails a test. That is what makes it possible to change one
module without reading the rest. Each module also says at its top what it owns and what it does
not own.

### Limits

A module has at most 600 lines, and a function has at most 120 lines and 12 branches. The
entrypoint has at most 120 lines and only starts the program.

### Commands

Each module declares its own commands, and the program finds them by walking through the package.
In the first version, one central list named all 44.

### The move, one command at a time

1. The modules landed beside the old file, and nothing used them yet.
2. A small router decided for each command which side answers. Its list of moved commands started
   empty, so every command still ran the old code.
3. A command joined the list only when a test showed that the new version accepts every option
   that either copy had. Then its old code was deleted.
4. When all 44 commands had moved, the old file was deleted.

This is known as the strangler pattern: the new code grows around the old code until nothing uses
the old code any more.

## Tasks

- [x] **1. Write down what exists before moving anything:** commands, options, settings and tests
      of both copies. `334d17f`, `5d3a997`, `c35dc76`, `a92efc9`, `21141fd`.
      *Check:* `tests/gates/test_surface_union.py`, `tests/gates/test_env_config_parity.py`,
      `tests/gates/test_preserved_surface.py`, `tests/gates/test_parity_manifest.py`.
- [x] **2. Put the modules beside the old file.** `4bc5bf9`.
      *Check:* `tests/gates/test_module_manifest.py`.
- [x] **3. Add the router, with an empty list.** `bd7f8ce`.
      *Check:* `tests/integration/test_strangler_routing.py`.
- [x] **4. Split `agentware.sh`** into `scripts/loop/`. `3f0c60b`.
      *Check:* `tests/integration/test_loop_wiring.py`.
- [x] **5. Move the 44 commands.** From `a6ab704` to `4c9f4e2`.
      *Check:* `tests/gates/test_promotion_gate.py`, `tests/gates/test_body_differ.py`,
      `tests/gates/test_constant_differ.py`.
- [x] **6. Delete the old file.** `7f0446e`, `75c8fc6`, `fac817e`.
      *Check:* `tests/gates/test_legacy_ratchet_terminal.py`.
- [x] **7. Split the dashboard,** the next largest script. `4c686d0`.
      *Check:* `tests/integration/test_dashboard_api.py` and `tests/unit/dashboard/`.
- [x] **8. Keep it that way:** limits for the whole tree, the layer rule, a test file for each
      module, commands declared by their module, a scaffold for new modules, and the rules
      `R-MOD-01` to `R-MOD-12` in `AGENTS.md`. `a01320c`, `e2a591c`, `17f75ec`, `268420e`,
      `e308bd7`, `8133968`.
      *Check:* `tests/gates/test_module_ceilings.py`, `tests/gates/test_modularity_rules.py`,
      `tests/gates/test_modularity_negative.py`, `tests/gates/test_test_ownership.py`,
      `tests/gates/test_verb_discovery.py`.
- [x] **9. Document it, and run every check with one command.** `18d2f05`, `3ba7117`, `9d447dd`.
      *Check:* `tests/gates/test_doc_architecture.py`, `tests/gates/test_ci_workflow.py`.
- [x] **10. Repair the worst of what the new limits found.** From `55b45e2` to `2bf68c5`. The rest
      is listed under "Still open".

## Decisions

| Decision | Why |
|---|---|
| The router's list of moved commands starts empty | The obvious rule, "use the module if it has the command", would have lost 28 options and subcommands without any error (`bd7f8ce`) |
| While both existed, the old code ran inside the new entrypoint | With a normal import, a test that replaces a function would replace a copy that nothing uses, and still pass (`4bc5bf9`) |
| No module in the package may go over 600 lines, without exceptions | One allowed exception is enough for the next large file (`1f6400f`) |
| Each module declares its own commands | The central list was the one file that all parallel tasks had to edit. The price was a slower `--help`, 88.8 ms after 80.0 ms (`268420e`) |
| Only a module's own test file counts as its test | Most test files reach the code through the same entry, so "some test mentions it" was always true (`17f75ec`) |
| The lists of allowed exceptions can only get shorter | A list that may grow turns into a permission (`55b45e2`) |

## Test proof

| | Before (`0a525f2`) | As merged (`97e6040`) | 2027-01-01 (`4c7aaa0`) |
|---|---|---|---|
| `scripts/agentware` | 34,792 lines | 64 | 85 |
| Modules in `scripts/agentware_lib/` | 0 | 210 | 273 |
| Largest module | | 593 lines | 600 |
| Median module | | 260 lines | 257 |
| `agentware.sh` | 1,961 lines | 187, and 22 files in `scripts/loop/` | 196, and 23 files |
| Dashboard | 1 file, 1,075 lines | 15 modules | 15 modules |
| `agentware --help` | 146 ms | 70 ms | 85 ms |

Modules are counted without `__init__.py`. The times are the median of 25 runs on one Mac.

- **The old file, step by step:** 34,792 lines at the start, 20,690 on 2026-08-16, 16,885 when all
  44 commands had moved, then deleted in `fac817e`.
- **The router with an empty list:** 79 calls gave the same exit code, output and errors as the
  old program (`bd7f8ce`).
- **The last full run recorded in the commits:** 7,422 tests, no failures (`2bf68c5`).

**Not measured:** how much less an agent reads for one task. The file sizes are the only evidence
for that here.

## What turned out differently

Moving a command could lose part of it without any error. These losses were found and repaired
before the merge:

| Found | Repaired in |
|---|---|
| Four steps of the nightly run were missing in the second copy | `2f493a5` |
| So were the search rules that pin skills and rank outdated entries lower | `8711e95` |
| `skill add` no longer refused a skill that contains a symbolic link | `6b2ff5c` |
| Ten options of `config` would have been accepted and done nothing | `4c9f4e2` |
| The nightly run repeated almost four minutes of work that it should skip | `25e2d0a` |

Also:

- Two commands kept their old code after the move, so for a while there were two versions of each
  (`50ebeae`).
- The list of modules said that it was generated, but its generator did not exist (`a01320c`).
- Three checks could not fail. They reported success without checking anything (`9d447dd`).

Still open on 2027-01-01, each in a list that can only get shorter:

- 45 entries for functions over the limits. 29 may stay, each with its reason, and 16 are to be
  repaired (`tests/fixtures/ceiling-debt.json`).
- 15 modules that import in the wrong direction (`tests/fixtures/modularity-debt.json`).
- 122 modules without a test file of their own (`tests/fixtures/test-ownership-debt.json`).

## How to undo it

There is no practical way back, because everything merged since then builds on the modules. The old
file can still be read with `git show 0a525f2:scripts/agentware`.

To work with the result, start with [`docs/architecture.md`](../architecture.md) and
[`docs/add-a-feature.md`](../add-a-feature.md).
