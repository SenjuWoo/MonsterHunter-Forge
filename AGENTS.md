# Agent runbook

You are making a Monster Hunter mod with this forge, or maintaining the forge itself.

Every command prints one JSON object on stdout (compact when piped) and exits 0 ok, 1 failed, 2 usage,
3 environment (game, REFramework or a tool missing). `--json` is accepted everywhere. A usage error is one
envelope with `error`, `fix` and `next` (the exact command to run next), stderr empty, exit 2. Read `fix` before
retrying. `mhforge capabilities` lists the commands briefly; `mhforge <command> --help` or
`mhforge capabilities <command>` gives that command's options and an example in JSON; `--examples` or `--full`
adds every command's call. Listings stay under 8 KB by default; `--full` returns everything (`facts`, `ref`,
`ids`, `conflicts`, `capabilities`). `--help` and `--version` never start an action.
Optional MCP bridge: `python forge_mcp.py` (stdio; tools plan, capabilities, doctor, run), never auto-started.

## Making a mod

1. `mhforge doctor` once per session. Each part (forge, installed skill copies, game, REFramework, mod managers,
   tools) reports on its own; a missing game or optional tool is a named warning with a fix, not a stop.
2. `mhforge plan "<the request in the user's words>"`. Take the preset, options, steps, facts and avoid list
   from the answer. If the route is `free`, name the thing to change and ask again, or use `generic`.
3. Find what the mod touches: `mhforge find <name>` (armor, weapon, monster, character, item), `mhforge game find
   <words>`, `mhforge text <words>`, `mhforge types <class>`. Then `mhforge new "<Name>" --preset <id> --set key=value ...`. The project is its own folder and Git repository,
   outside this checkout and outside the game folder.
4. Fill it. Scripts: edit the generated Lua; `mhforge api <table|object>` lists what REFramework really registers
   (`sdk`, `imgui`, `REManagedObject` ...), so no call is written from memory. Assets: `mhforge slots <project>`
   lists the files each option needs. Write them with `--project <project>`: `mhforge edit` (tables, text,
   materials), `mhforge decode` and `encode` (textures as .png, data as JSON), `mhforge mesh import | run | export`
   (models, and with
   `--physics` their jiggle and cloth chains, through a headless Blender), `mhforge game extract` (originals). `mhforge mesh preview` renders a model
   so you can look at it. Copy from an archive or folder with `mhforge import <project> <source> --option <dir>`.
   A missing tool is one command away and the error names it: `mhforge tools --install <id>` (ask the user before
   the first download; `--dry-run` prints address and size).
   Examples from installed mods: `mhforge index`, then `mhforge ref <words>`, `mhforge inspect <archive>`.
5. `mhforge validate <project>`, then `mhforge package <project>`. Add `--strict` when every slot must be
   filled.
6. Prove it. `mhforge live start --project <project>` starts the game with the project's files in place,
   `mhforge live check --project <project>` says whether the engine took the models, materials and textures,
   `mhforge live run --code "return ..."` reads any value back, `mhforge live shot` takes a picture of the game
   window, `mhforge live stop` closes that game and removes the
   files. The game window opens on the user's screen: say so first. Scripts for keeps: `mhforge install <project> --scripts`, start the game, `mhforge log --script <id>`.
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
suffix drift (after `mhforge index`); tell the maintainer as in Learning loop.

## Hard edges

- Read-only inputs: the game folder, the mod manager's staging folder, other people's archives. Outputs inside
  the game folder are refused; only `install` and `live` write there, with a receipt.
- An edit starts from a file that decodes and encodes back byte for byte. When a command says a file is not exact,
  look for another copy or edit it at run time with Lua; `--force` is there when you accept the difference.
- Export a model with the skeleton, vertex groups and material names it came with. The game binds by name.
- The game's own files come from `mhforge game`, not from `pak unpack`, which is for mod paks.
- `live stop` closes only a game that `live start` launched. Never close the user's own session.
- Lint warns, it does not prove a script runs. The log does.
- Rise and World profiles are `unverified`.

## Learning loop

Anything you learn that the next agent should not have to rediscover goes to the owner of that tool, forge or
skill, this forge included, with the bundle's `lesson.py drop <owner>`. A defect is one such finding, not the
limit.

## Maintaining the forge (from the Git checkout)

- Read `STATE.md`, `PLAN.md`, `DECISIONS.md` and `lesson-inbox/` first. Take each lesson on its merits: reproduce
  and fix a defect (with a test where the change needs one), apply anything else that holds, or reject it with a
  reason; close it with `lesson.py done <file> --into "<commit or file>"` (or `--into "rejected: <reason>"`).
- Facts live in `data/*.json` with provenance, never hard-coded in Python. A new preset is data plus, when
  needed, a template; it must be reachable from a route (`verify` checks).
- Gate: `mhforge verify` (it runs the offline suite once, `tests/test_agent_contract.py` included);
  `mhforge verify --quick` while iterating. After a CLI change: `python -I tools/gen_docs.py`.
  `data/lua-api.json` is generated: `tools/gen_lua_api.py` with the REFramework commit of the nightly in use.
- Version lives in `src/mhforge/__init__.py`, mirrored in `pyproject.toml`, `CHANGELOG.md` and `STATE.md`.
- Standard library only. No game files, no third-party mod files, no machine paths in the repository.
- Never add a gate that forbids a method. A gate may ask for evidence.
- Release: `docs/RELEASE.md` is the one path (builder `tools/build_release.py`, ends with `Install.ps1` and
  `mhforge doctor`).
