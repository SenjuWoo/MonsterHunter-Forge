# Plan: 0.1.0

Evidence format: `cmd:<command> @ <commit> exit=<n>`. `GATE` = `mhforge verify`, `TESTS` =
`python -I tests/run_tests.py`. The tag `v0.1.0` adds only this evidence on top of e99e9ff.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T1 | Orientation: ownership record, machine maps, forge standard, sibling forges | done | - | file:WORKSPACE_OWNERSHIP.md | file present, fields set |
| T2 | Measure the real install: pak layout, hashes, suffixes, armor paths, modinfo keys, FBS presets, REFramework log | done | T1 | cmd:TESTS (test_real) | cmd:python -I tests/run_tests.py @ e99e9ff exit=0 (62 tests) |
| T3 | Core: pak, game, formats, modinfo, project, lint, validate, package | done | T2 | cmd:TESTS | cmd:python -I tests/run_tests.py @ e99e9ff exit=0 (62 tests) |
| T4 | Data: games, facts with tiers, tools, Lua API, presets, routes | done | T2 | cmd:GATE (data files) | cmd:mhforge verify @ e99e9ff exit=0 |
| T5 | CLI, JSON contract, exit codes, generated command reference | done | T3, T4 | cmd:GATE (command reference) | cmd:mhforge verify @ e99e9ff exit=0 |
| T6 | Study commands: scan, inspect, index, ref, ids, conflicts, import | done | T3 | cmd:TESTS | cmd:python -I tests/run_tests.py @ e99e9ff exit=0 (62 tests) |
| T7 | FBS preset maths | done | T3 | cmd:TESTS | cmd:python -I tests/run_tests.py @ e99e9ff exit=0 (62 tests) |
| T8 | Deploy: install, uninstall, receipts; log analysis | done | T3 | cmd:TESTS | cmd:python -I tests/run_tests.py @ e99e9ff exit=0 (62 tests) |
| T9 | Every preset scaffolds, validates and packages reproducibly | done | T4, T5 | cmd:GATE (presets scaffold) | cmd:mhforge verify @ e99e9ff exit=0 |
| T10 | Docs, skill, installer, CI, repo hygiene | done | T5 | cmd:GATE (version mirrors) | cmd:mhforge verify @ e99e9ff exit=0 |
| T11 | Runtime tier: a forge-built script loads in the real game | done (load only) | T8 | cmd:mhforge log --script mhforge_load_probe | log line "Running script ...mhforge_load_probe.lua" 2026-12-04 00:41:42 @ 95d7d70; probe then uninstalled. The game itself crashed 13 s later, and again without the probe (stale REFramework), so nothing past load was observed. cmd:mhforge log --script mhforge_load_probe @ 95d7d70 exit=1 (it counted a first-run config read as an error; reclassified as a note in ba7a9e4, not yet rerun on a real session). Rerun with REFramework nightly 01466 and the fix: cmd:mhforge log --script mhforge_load_probe @ 49d934e exit=0 ("loaded, no error line mentions it"); the game still crashed about 70 s in on its own |
| T12 | Independent verifier pass | done | T1-T11 | verifier verdict | pass 1 FAIL @ 95d7d70 (2 major, 13 minor), fixed in c921483. Pass 2 @ b861e2c: both majors and the staging guard confirmed fixed, 1 new major (fbs list aborted on an empty game file) and 4 minor, fixed in e99e9ff with tests; cosmetic escaping in generated Lua comments left. No third pass |
| T13 | Commit, tag v0.1.0, install on this machine, doctor by name | done | T12 | cmd:mhforge doctor | cmd:mhforge doctor (by name, from another folder) @ e99e9ff exit=0 |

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

- A game update can raise a version suffix: `mhforge doctor` reports drift (after `mhforge index`); `data/games.json` is one edit.
- `observed` facts are counted across community mods, not specified by the game.
- REFramework API names in `data/lua-api.json` are a snapshot; lint warns only.
- Visual correctness of an asset mod cannot be checked by the forge; it stops at structure and load.

## Not done in 0.1.0

- A `"` or `\` in a name, author or type shows escaped in the generated Lua's header comment (the code is correct).
- `<command> --help` prints argparse text, not JSON (`capabilities <command>` is the JSON form).
- `validate` flags a file whose magic belongs to another known format; unknown bytes under a known suffix pass.
- Zips whose entry names use backslashes are read as written.
- Asset presets were proven on sample bytes and on real third-party archives (read-only), not on a new
  hand-made asset seen in the game.
