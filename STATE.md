# State

- Goal: a forge that lets any AI agent make any Monster Hunter mod, with presets and options, adult content
  included, from request to packaged and verified.
- Current version: 0.1.0 (tag `v0.1.0`). Last good version: 0.1.0.
- Publication: local Git only. Not pushed; no GitHub repository exists yet.

## Done

- CLI `mhforge` with 28 commands (see docs/COMMANDS.md), 16 presets, 18 routes, facts with evidence tiers.
- Mod pak reader and writer, proven byte-identical on real mod paks.
- Offline test suite and real-install tests; `mhforge verify` gate.
- Docs: README, AGENTS, PLAYBOOK, COMMANDS (generated), skill, installer.

## Next action

Finish the runtime tier once the game starts again: update REFramework to the current nightly (the installed
build is older than the game's last update and the game crashes at start with or without mods), then
`mhforge new "Load Probe" --preset lua-script`, `mhforge install <project> --scripts`, start the game,
`mhforge log --script load_probe` must exit 0, `mhforge uninstall <project>`.

## Open items

- Runtime tier is partial: REFramework ran a forge-built script ("Running script" line seen), then the game
  crashed for an unrelated reason, so `mhforge log --script` has not yet exited 0 on a real session.
- Rise and World profiles are unverified (no install to measure).
- No texture conversion or mesh authoring in the forge; routed to external tools.
- Publication to GitHub waits for the owner's word.

## Build and run

- Run: `mhforge <command>` (PATH) or `mhforge.cmd` in the checkout.
- Tests: `python -I tests/run_tests.py`
- Gate: `mhforge verify` (`--quick` skips the test suite and real-install checks)
- Command reference: `python -I tools/gen_docs.py`
- Game log read by `mhforge log`: `re2_framework_log.txt` in the game folder.
- Index cache: `.mhforge` in the user's home (`MHFORGE_HOME` overrides).

## Log

- 2026-12-04: 0.1.0 built, verified, tagged.
