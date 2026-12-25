# Changelog

## 0.4.1 - 2026-12-25

The pak viewer `ree-pak-gui` became `REE Pak Tool` in its version 0.7.

- `mhforge tools` finds it under its new and its old program name. A fresh install of 0.7 was reported as missing.
- It is listed as optional now. The list said that extracting needs it, although `mhforge game find | extract` read the
  game's paks, encrypted ones included, without this viewer since 0.4.0.

## 0.4.0 - 2026-12-22

From a request to a mod seen loading in the running game, without leaving the forge: find, extract, edit, build, test.

- Find anything by name: `mhforge find` (armor, weapons, monsters, characters with their outfits, items),
  `mhforge game find | extract` (every file in the game's paks, encrypted ones included), `mhforge text` (every line
  of game text and the GUID that data files use).
- Edit anything: `mhforge query` and `mhforge edit` for data tables, prefabs, materials and text; `mhforge decode`
  and `mhforge encode` for the same files as JSON and for textures as `.png` or `.dds`, with mips and the original's
  format. A file that does not come back byte for byte is refused unless forced.
- Models: `mhforge mesh info | import | preview | run | export` through a headless Blender, with materials, textures
  and, with `--physics`, the jiggle and cloth chains.
- The running game: `mhforge live start` puts a project's files in place and launches, `live run` executes Lua and
  returns the values, `live check` says whether the engine took the models, materials and textures, `live shot`
  takes a picture of the game window, `live stop` closes that game and takes the files out again.
- `mhforge types`: fields, enums and, after one `live dump`, every method of the game's classes.
- `mhforge tools --install`: Blender with the RE Engine add-ons, texconv, path and type lists. Each download is
  pinned to a version and a hash and kept in the user's home folder.
- `mhforge validate` opens the files: unreadable content, resources that neither the project nor the game has,
  tables with fewer rows than the game's, textures without mips. `mhforge conflicts --project` lists the installed
  mods that ship the same files.
- `mhforge install --loose` for a quick test without a mod manager.

Fixed

- `install --force` over a file that a mod manager had deployed as a link changed the manager's own copy. Existing
  files are now renamed aside and renamed back by `uninstall`; the receipt is written before each file, so an
  interrupted install can be undone.
- An installed file that was edited in the game folder is no longer overwritten without a word: `install` stops and
  names it, and `--force` keeps the edited copy beside it. An edit made during a live session is moved to
  `~/.mhforge/live-edits`, and the game folder gets its own file back. `uninstall` leaves a script's settings file alone when it
  was there before the install.
- The current `.jcns` version is 102, not 29. `mhforge doctor` now compares the version list with the installed game.
- Presets, facts and steps say how each file is found and made instead of naming a separate program for it.

## 0.3.0 - 2026-12-22

The Lua API as REFramework really registers it, and routing that understands more requests.

- New `mhforge api [name]`: the members of every Lua table, object and enum (`sdk`, `imgui`, `REManagedObject`,
  `RETypeDefinition`, `imgui.ImGuiKey` ...), and `--find <word>` across all of them. The list is generated from
  REFramework's and reframework-d2d's source by `tools/gen_lua_api.py`, not collected from other scripts.
- `mhforge lint` no longer accepts 12 imgui calls REFramework never registers (`selectable`, `radio_button`,
  `combo_box`, `dummy`, `is_window_hovered` ...), which stop a script at run time. The warning names the close
  real calls. Calls it wrongly flagged before (window and foreground draw lists, `imnodes`, `imguizmo`,
  `reframework:save_config`, `d2d.outline_ring` ...) pass, and the removed `os` functions are reported.
- `mhforge plan` routes requests it used to miss or misread: unlocking layered armor, armor skills, new quests,
  pouch size, monster health, part and capture overlays, transmog, see-through armor, photo mode, broken mods
  after an update. Plurals match. The steps no longer contain a command with an unfilled `<id>`.
- A name or type with quotes appears as typed in the generated script's header comment.

## 0.2.2 - 2026-12-18

Install command that runs under the Windows default execution policy.

- The install command in `README.md` and `docs/RELEASE.md` is now
  `powershell -NoProfile -ExecutionPolicy Bypass -File ...\Install.ps1`. The old form failed with "running
  scripts is disabled on this system" where the policy is Restricted (the Windows PowerShell default) or where a
  downloaded zip's script is blocked. The bypass applies to that one process; the policy is not changed.
- `mhforge doctor`'s skill-drift fix carries the same `-ExecutionPolicy Bypass`.

## 0.2.1 - 2026-12-18

Learning loop in the agent contract.

- `AGENTS.md` gains a Learning loop section: anything an agent learns that the next agent should not have to
  rediscover goes to the owner of that tool, forge or skill (this forge included) with `lesson.py drop`, not
  only defects. The maintainer section says how to take each `lesson-inbox/` entry on its merits and close it.

## 0.2.0 - 2026-12-15

Agent surface brought to the fleet standard.

- `mhforge <command> --help` prints that command's description as JSON (same as `capabilities <command>`);
  no command prints argparse text any more.
- Usage errors carry `next`, the exact command to run next (`mhforge capabilities <command>`, or
  `mhforge capabilities` for an unknown command). The unknown-command `fix` no longer ends in a dangling
  `capabilities `.
- JSON is compact (one line) when stdout is not a terminal, indented for a person at a console.
- Bounded listings: `facts` without words lists one line per fact; `facts <words>` prints up to `--limit`
  (12) matches in full; `ids --limit` (40), `ref --limit` now 25. `--full` on `facts`, `ref`, `ids`,
  `conflicts` and `capabilities` returns everything. A test holds every default listing under 8 KB.
- `doctor` reports installed skill copies (`~/.claude/skills`, `~/.agents/skills`) against the source by
  content hash in a `skills` group with a fix; a missing agent folder is skipped, drift never changes the exit
  code. A `--game-dir` or `MHFORGE_GAME_DIR` that names a folder without the game is a game-group warning
  instead of ending the report.
- One gate: `mhforge verify` runs the offline suite once; CI no longer runs it twice.
- Release path documented in `docs/RELEASE.md`; asset is `monsterhunter-forge-<version>.zip` plus
  `SHA256SUMS`, built reproducibly by `tools/build_release.py` without maintainer records. Tests check the
  archive ships every documented runtime file (including `forge_mcp.py`) and that tracked text carries no
  personal paths.
- `AGENTS.md` is the one home of the agent contract (`CLAUDE.md` points at it); the duplicated contract block
  left `AGENTS.md` and the skill.

## 0.1.2 - 2026-12-11

AI-first contract: --json accepted on every command, capabilities and plan on every forge, an opt-in stdio MCP bridge (python forge_mcp.py: plan, capabilities, doctor, run), and an agent-contract test in the suite.

## 0.1.1 - 2026-12-11

Context rot: `capabilities` (and bare `--help`, which prints the same listing) no longer carry a worked
example per command by default; add `--examples` for one working call per command. Describing one command
(`mhforge capabilities <command>`) still includes its example.

## 0.1.0

First release. Monster Hunter Wilds is the measured target; Rise and World profiles are unverified.

- `plan`: routes a request in plain words to a preset, its options, ordered steps, facts and an avoid list.
- 16 presets: Lua script, hook, overlay and data tweak; texture, armor, weapon, monster, companion and NPC
  replacement; data edit; generic; adult presets for revealing armor, nude skin, nude NPC variants and Female
  Body Sliders body shape.
- Projects with any number of options and add-ons, file slots, per-option `modinfo.ini`.
- `validate` and `lint`: path, suffix and content checks; Lua balance and REFramework API name checks, with a
  real parser when StyLua is installed.
- `package`: reproducible zips; textures packed into a mod pak, the rest loose, or all in one pak.
- `pak`: list, pack, unpack and path hash for mod paks. Rebuilds real mod paks byte for byte.
- `scan`, `inspect`, `index`, `ref`, `ids`, `conflicts`, `import`: study the mods on this machine and reuse
  their paths and files.
- `fbs`: list, inspect, scale, set, blend and mirror Female Body Sliders presets.
- `install` and `uninstall` with a receipt; `log` reads the REFramework log for a script's load line and errors.
- `doctor`, `capabilities`, `facts`, `tools`, `verify`.
