# State

- Goal: a forge that lets any AI agent make any Monster Hunter mod, with presets and options, adult content
  included, from request to packaged and verified.
- Current version: 0.2.0 (not yet released: pushed, tagged and published by the release path in
  `docs/RELEASE.md`).
- Last known-good release: 0.1.2, tag `v0.1.2` at `8b1e9ae`, CI and CodeQL green on that SHA, asset
  `monsterhunter-forge-0.1.2.zip` sha256 `184368194f131e0fc83800c0ed8a125ed480aab3af99bf42585767c7d5742c87`.
- Publication: GitHub public, MIT (https://github.com/SenjuWoo/MonsterHunter-Forge).

## Next action

Release 0.2.0 by `docs/RELEASE.md` (push, CI and CodeQL green on the SHA, tag, build, publish, install, doctor).

Then, when a REFramework nightly survives the game build of 2026-12-03 (the game crashes about 70 s after start
with nightly 01466, with or without forge files): `mhforge doctor` (no crash warning after a session), build one
asset mod (a texture or armor preset) and take it to the "seen in game" tier.

## Open limits

- Runtime tier reached "loaded" for scripts (`mhforge log --script` exited 0 on a real session). No asset mod
  has been seen in game; blocked on REFramework, see PLAN.md.
- Rise and World profiles are unverified (no install to measure).
- No texture conversion or mesh authoring in the forge; routed to external tools (`mhforge tools`).
- `validate` lets unknown bytes pass under a known suffix (by design: it flags a known magic of another
  format, it does not block what it cannot identify).

## Dead ends

- Wheel/sdist releases (0.1.0, 0.1.1): `data/`, `templates/`, the skill and the launchers sit beside `src/`,
  so an installed wheel cannot find them. The release asset is the source zip (`tools/build_release.py`).

## Map

- `src/mhforge/`: CLI (`cli.py`), gate (`verify.py`), formats, pak, project, deploy, scan, routes.
- `data/*.json`: games, facts with tiers, presets, routes, tools, Lua API names.
- `templates/lua/`: script templates. `skills/monsterhunter-forge/`: the agent skill.
- `tests/`: offline suite (`run_tests.py`), real-install checks (skip without the game), repo checks.
- `tools/`: `gen_docs.py` (command reference), `build_release.py` (release asset).

## Commands

- Run: `mhforge <command>` (PATH) or `mhforge.cmd` in the checkout.
- Gate: `mhforge verify` (runs the offline suite once; `--quick` skips it and the real-install checks).
- Suite alone: `python -I tests/run_tests.py`. Counts: see the verify output.
- Command reference: `python -I tools/gen_docs.py`.
- Release: `docs/RELEASE.md`. Install: `Install.ps1` (`-SkipTests` when the gate already ran).
- Game log read by `mhforge log`: `re2_framework_log.txt` in the game folder.
- Index cache: `.mhforge` in the user's home (`MHFORGE_HOME` overrides).
