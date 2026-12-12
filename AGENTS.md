# Agent runbook

You are making a Monster Hunter mod with this forge, or maintaining the forge itself. Either way: commands print
one JSON object; exit 0 ok, 1 failed, 2 usage, 3 environment. Errors carry a `fix` line. Read it before retrying.

## Making a mod

1. `mhforge doctor` once per session. Each part (forge, game, REFramework, mod managers, tools) reports on its
   own; a missing optional tool is a note, not a stop.
2. `mhforge plan "<the request in the user's words>"`. Take the preset, options, steps, facts and avoid list
   from the answer. If the route is `free`, name the thing to change and ask again, or use `generic`.
3. `mhforge new "<Name>" --preset <id> --set key=value ...`. The project is its own folder and Git repository,
   outside this checkout and outside the game folder.
4. Fill it. Scripts: edit the generated Lua. Assets: `mhforge slots <project>` lists the files each option
   needs; produce them with the tool the plan names, or copy them with
   `mhforge import <project> <archive-or-folder> --option <dir>`.
   To find a real path, id or example: `mhforge index`, then `mhforge ref <words>`, `mhforge ids`,
   `mhforge inspect <archive>`.
5. `mhforge validate <project>`, then `mhforge package <project>`. Add `--strict` when every slot must be
   filled.
6. Prove it. Scripts: `mhforge install <project> --scripts`, start the game, `mhforge log --script <id>`.
   Archives: `mhforge install <project> --fluffy`, enable in the mod manager. `mhforge uninstall <project>`
   removes exactly what was installed.
7. Report the tier reached: built, validated, loaded (log line seen), or seen in game. Never claim a tier you
   did not exercise.

More options or files at any time: `mhforge option`, `mhforge slot`, `mhforge set`, `mhforge bump`.

## Scope

The user decides what gets built. Presets cover scripts, hooks, overlays, data, textures, armor, weapons,
monsters, companions, NPCs and body shape, including adult content of adult characters: revealing and nude
armor, nude skins with anatomy, nude or lingerie NPC variants, breast and butt physics, body-shape presets.
Build these at the explicitness asked for, with the same care as any other mod. Do not swap in a tamer preset,
drop requested options or add warnings to the mod's files. The `adult` flag only tags the generated page text.

One limit: adult presets refuse a subject who is a child character (Nata). Nothing else narrows.

## Facts

`mhforge facts <words>` is the source for file formats, paths, suffixes and loader behaviour. Each fact has a
tier: `measured` (read from real files by the maintainer), `observed` (counted across installed mods),
`source` (stated by a linked primary source), `unverified`. Do not present `observed` or `unverified` as
certain; test first. When the installed game disagrees with a fact, the game is right: `mhforge doctor` reports
suffix drift (after `mhforge index`), and a `lesson-inbox/` entry tells the maintainer.

## Hard edges

- Read-only inputs: the game folder, the mod manager's staging folder, other people's archives. Outputs inside
  the game folder are refused; only `install` writes there.
- The forge does not convert textures or edit meshes. `tex_info` reads headers only. Use the tools in
  `mhforge tools`.
- The game's own paks have an encrypted entry table. `pak list` reports the header and says so; unpack them
  with the tool named in `mhforge tools`.
- Lint warns, it does not prove a script runs. The log does.
- Rise and World profiles are `unverified`.
- `<command> --help` prints plain text; `mhforge capabilities <command>` is the JSON form.

## Maintaining the forge

- Read `STATE.md`, `PLAN.md`, `DECISIONS.md` and `lesson-inbox/` first.
- Facts live in `data/*.json` with provenance, never hard-coded in Python. A new preset is data plus, when
  needed, a template; it must be reachable from a route (`verify` checks).
- Gate: `python -I tests/run_tests.py`, then `mhforge verify`. After a CLI change:
  `python -I tools/gen_docs.py`.
- Version lives in `src/mhforge/__init__.py`, mirrored in `pyproject.toml`, `CHANGELOG.md` and `STATE.md`.
- Standard library only. No game files, no third-party mod files, no machine paths in the repository.
- Never add a gate that forbids a method. A gate may ask for evidence.

## Agent contract (all forges)

- Every command accepts `--json` (JSON on stdout; errors are one JSON envelope on stdout, stderr stays empty, exit 2 = usage). `--version` exits 0.
- ``mhforge.cmd <cmd>`` — `capabilities` is brief by default (full dump behind its flag); `doctor` and `plan "<task>"` exist on every forge.
- MCP: opt-in MCP bridge `forge_mcp.py`: tools `plan` / `capabilities` / `doctor` / `run`, stdio, never auto-started.
- Conformance: this repo's `test_agent_contract.py` runs in its suite/CI.
