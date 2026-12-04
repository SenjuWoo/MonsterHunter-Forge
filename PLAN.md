# Plan: 0.1.0

Evidence format: `cmd:<command> @ <commit> exit=<n>`. `GATE` = `mhforge verify`, `TESTS` =
`python -I tests/run_tests.py`. Evidence commit: the commit tagged `v0.1.0`'s parent content (see the tag
message for the exact run).

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T1 | Orientation: ownership record, machine maps, forge standard, sibling forges | done | - | file:WORKSPACE_OWNERSHIP.md | file present, fields set |
| T2 | Measure the real install: pak layout, hashes, suffixes, armor paths, modinfo keys, FBS presets, REFramework log | done | T1 | cmd:TESTS (test_real) | EVIDENCE-TESTS |
| T3 | Core: pak, game, formats, modinfo, project, lint, validate, package | done | T2 | cmd:TESTS | EVIDENCE-TESTS |
| T4 | Data: games, facts with tiers, tools, Lua API, presets, routes | done | T2 | cmd:GATE (data files) | EVIDENCE-GATE |
| T5 | CLI, JSON contract, exit codes, generated command reference | done | T3, T4 | cmd:GATE (command reference) | EVIDENCE-GATE |
| T6 | Study commands: scan, inspect, index, ref, ids, conflicts, import | done | T3 | cmd:TESTS | EVIDENCE-TESTS |
| T7 | FBS preset maths | done | T3 | cmd:TESTS | EVIDENCE-TESTS |
| T8 | Deploy: install, uninstall, receipts; log analysis | done | T3 | cmd:TESTS | EVIDENCE-TESTS |
| T9 | Every preset scaffolds, validates and packages reproducibly | done | T4, T5 | cmd:GATE (presets scaffold) | EVIDENCE-GATE |
| T10 | Docs, skill, installer, CI, repo hygiene | done | T5 | cmd:GATE (version mirrors) | EVIDENCE-GATE |
| T11 | Runtime tier: a forge-built script loads in the real game | RUNTIME-STATUS | T8 | cmd:mhforge log --script mhforge_load_probe | RUNTIME-EVIDENCE |
| T12 | Independent verifier pass | VERIFIER-STATUS | T1-T11 | verifier verdict | VERIFIER-EVIDENCE |
| T13 | Commit, tag v0.1.0, install on this machine, doctor by name | INSTALL-STATUS | T12 | cmd:mhforge doctor | INSTALL-EVIDENCE |

## Decisions

See DECISIONS.md.

## Assumptions

- "Monster Hunter" means Wilds first: it is the installed game. Rise and World ship as unverified profiles.
- "Take inspiration of the folders I attached for story maker preambles": the attached material's preamble
  texts are instructions for a model, not mod tooling. Read as: the forge must state plainly, in its own
  runbook and skill, that adult content of adult characters is in scope and is built as asked. The preamble
  texts themselves are not copied into the repository. If the owner meant something else (for example a
  preset system for written lore or quest text), that is a later task.
- "Presets and options and all": presets are data, every preset takes options, every project takes more
  options and file slots after creation, and `generic` covers what no preset names.
- The repository stays local until the owner asks for publication.

## Risks

- A game update can raise a version suffix: `mhforge index` reports drift; `data/games.json` is one edit.
- `observed` facts are counted across community mods, not specified by the game.
- REFramework API names in `data/lua-api.json` are a snapshot; lint warns only.
- Visual correctness of an asset mod cannot be checked by the forge; it stops at structure and load.
