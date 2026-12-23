# State

- Goal: a forge that lets any AI agent make any Monster Hunter mod, with presets and options, adult content
  included, from request to packaged and verified.
- Current version: 0.4.0 (candidate)
- Last known-good release: 0.3.0, tag `v0.3.0` at `1b40345`, CI and CodeQL green on that SHA, open alerts
  0/0/0, asset `monsterhunter-forge-0.3.0.zip` sha256
  `b2ba7e58a416ea254d6b7cbcad06a2e8e54269352217821604d231642561a207` (downloaded back and matched
  `SHA256SUMS`), installed and `mhforge doctor` ok. Previous: 0.2.2 at `1873f0a`.
- Rollback: 0.2.1, tag `v0.2.1` at `e0c7b6b`.
- Publication: GitHub public, MIT (https://github.com/SenjuWoo/MonsterHunter-Forge).

## Next action

Release 0.4.0 (`docs/RELEASE.md`). After that nothing is blocked: PLAN P2 needs a Rise or World install, P3 a play
session.

## Open limits

- Runtime tiers on game build 26623353 with REFramework 01466: scripts ran, edited data and text were read back,
  an exported model with edited materials and texture was taken by the engine, and a painted texture was seen on
  screen (startup logo). Physics chains are proven by read-back only, not judged in motion (PLAN P3).
- Rise and World profiles are unverified (no install to measure).
- A few files do not survive a round trip and are refused for editing: about 8% of scene files saved with older class
  layouts, and rare prefabs with odd padding.
- `live check` needs a model on screen (the title scene has some).

## Dead ends

- Wheel/sdist releases (0.1.0, 0.1.1): `data/`, `templates/`, the skill and the launchers sit beside `src/`,
  so an installed wheel cannot find them. The release asset is the source zip (`tools/build_release.py`).

- A new GameObject with a `via.render.Mesh` made from Lua never becomes ready, with the game's own mesh either.
  `live check` swaps the mesh of an object that is already on screen.
- The highest version number is not always the live file (shader files went back): the newest pak decides.

## Map

- `src/mhforge/`: CLI (`cli.py`), gate (`verify.py`), project, deploy, scan, routes, validate, `content.py` (opens
  shipped files). Formats: `pak`, `gamepak` (index of the game's paks), `rsz`, `msg`, `mdf`, `tex`, `convert`.
  Commands on them: `datacmds.py`, `names.py`, `mesh.py` + `blender_job.py` (runs inside Blender). Live game:
  `live.py` + `bridge.lua`, `shot.py`, `tdb.py`. External tools: `toolbox.py`.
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
- Caches, tools and the live state: `.mhforge` in the user's home (`MHFORGE_HOME` overrides).
