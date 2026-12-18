# State

- Goal: a forge that lets any AI agent make any Monster Hunter mod, with presets and options, adult content
  included, from request to packaged and verified.
- Current version: 0.2.2
- Last known-good release: 0.2.2, tag `v0.2.2` at `1873f0a`, CI (Windows, Python 3.12 and 3.14) and CodeQL
  green on that SHA, open alerts 0/0/0, asset `monsterhunter-forge-0.2.2.zip` sha256
  `70700f1f15bcca21976b4432588df76e3c17da57e49b9d9c6bc51266096d6932` (downloaded back and matched
  `SHA256SUMS`). The documented install command now passes `-ExecutionPolicy Bypass`: the 0.2.1 form failed on
  the maintainer PC (effective policy Restricted), the new README command ran there with the full suite, exit 0,
  policy unchanged. `mhforge doctor` exit 0, `skills.ok` true, `mhforge --version` 0.2.2.
- Rollback: 0.2.1, tag `v0.2.1` at `e0c7b6b`.
- Publication: GitHub public, MIT (https://github.com/SenjuWoo/MonsterHunter-Forge).

## Next action

When a REFramework nightly survives the game build of 2026-12-03 (the game crashes about 70 s after start
with nightly 01466, with or without forge files): `mhforge doctor` (no crash warning after a session), build one
asset mod (a texture or armor preset) and take it to the "seen in game" tier. Next candidate: nightly 01474
(carries the 01473 Wilds 1.43 startup-crash fix, REFramework #1916, plus the #1902 IntegrityCheckBypass job
fix), untested here; `upstreams.json` holds the nightly row at 01474 until a session on it is clean.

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
