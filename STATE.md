# State

- Goal: a forge that lets any AI agent make any Monster Hunter mod, with presets and options, adult content
  included, from request to packaged and verified.
- Current version: 0.1.2. Last good version: 0.1.1 (tag `v0.1.1` at `3c77f10`).
- Publication: GitHub public, MIT (https://github.com/SenjuWoo/MonsterHunter-Forge). Tag `v0.1.0` pushed 2026-12-05. Tag `v0.1.1` pushed 2026-12-11 with a verified wheel+sdist release.

## Done

- 0.1.1: examples on demand — default `capabilities`/`--help` listings carry syntax only; `--examples`
  (or one command by name) carries the worked calls.
- CLI `mhforge` with 28 commands (see docs/COMMANDS.md), 16 presets, 18 routes, facts with evidence tiers.
- Mod pak reader and writer, proven byte-identical on real mod paks.
- Offline test suite and real-install tests; `mhforge verify` gate.
- Docs: README, AGENTS, PLAYBOOK, COMMANDS (generated), skill, installer.

## Next action

Paused on REFramework: the game was updated on 2026-12-03 and crashes about 70 s after start even with the
newest REFramework nightly (01466), with or without forge files. When a nightly that survives the new build is
out: `mhforge doctor` (no crash warning after a session), then build one asset mod (a texture or armor preset)
and take it to the "seen in game" tier.

## Open items

- Runtime tier reached "loaded" for scripts: `mhforge log --script` exited 0 on a real session. Nothing past
  load was observed because the game crashes on its own until REFramework supports the new build.
- No asset mod has been seen in game yet.
- Rise and World profiles are unverified (no install to measure).
- No texture conversion or mesh authoring in the forge; routed to external tools.

## Build and run

- Run: `mhforge <command>` (PATH) or `mhforge.cmd` in the checkout.
- Tests: `python -I tests/run_tests.py`
- Gate: `mhforge verify` (`--quick` skips the test suite and real-install checks)
- Command reference: `python -I tools/gen_docs.py`
- Game log read by `mhforge log`: `re2_framework_log.txt` in the game folder.
- Index cache: `.mhforge` in the user's home (`MHFORGE_HOME` overrides).

## Log

- 2026-12-04: 0.1.0 built, verified, tagged.
- 2026-12-05: Published to GitHub (public, MIT). Tag `v0.1.0` at `e2b59f9`; CI green on that SHA.
- 2026-12-11: 0.1.1 tagged and released. Tag `v0.1.1` at `3c77f10`; CI green on that SHA (run 48723056889);
  wheel/sdist downloaded back and hash-matched (whl sha256 `19a6d8ef…`, tar.gz `5f146f73…`). QUALITY.md
  assessment added (solid).
