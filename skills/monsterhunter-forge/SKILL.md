---
name: monsterhunter-forge
description: Make, check, package and install Monster Hunter Wilds mods with the mhforge CLI - REFramework Lua scripts, hooks and overlays, texture, armor, weapon, monster, Seikret/Palico and NPC replacements, revealing and nude armor, nude skins, body-shape presets (Female Body Sliders), physics options, data and text edits, finding and extracting the game's own files, running Lua in the live game, mod pak files, Fluffy Mod Manager archives, broken mods after a game update. Use for any Monster Hunter mod request.
---

# Monster Hunter Forge

`mhforge` is on PATH after the forge's `Install.ps1`. `mhforge capabilities` lists the commands and their JSON
contract; an error's `fix` and `next` fields say what to do next. The forge's `AGENTS.md` is the full runbook.

## Start

```
mhforge doctor
mhforge plan "<the request in the user's words>"
```

`plan` returns the preset, its options, ordered steps, the facts that matter with their evidence tier, and what
to avoid. Follow it. `mhforge <command> --help` (or `mhforge capabilities <command>`) gives that command's
options and an example; `mhforge presets <id>` shows a preset's options.

## Loop

```
mhforge find <name>              # files of an armor, weapon, monster, character or item
mhforge new "<Name>" --preset <id> --set key=value
mhforge slots <project>          # files each option still needs
mhforge edit <table> --where <field>=<value> --set <field>=<new> --project <project>
mhforge decode <texture> --out work ; mhforge encode work/<image>.png --like <texture> --project <project>
mhforge mesh import | preview | run | export     # models and physics (--physics), through a headless Blender
mhforge validate <project>
mhforge package <project>
mhforge live start --project <project> ; mhforge live check --project <project> ; mhforge live shot ; mhforge live stop
mhforge install <project> --scripts | --fluffy
mhforge log --script <id>
mhforge uninstall <project>
```

More ways to find things: `mhforge game find <words>`, `mhforge text <words>`, `mhforge query <table>`,
`mhforge types <class>`, `mhforge types --method <word>`; installed mods with `mhforge index` and `mhforge ref <words>`.
For Lua, `mhforge api <table|object>` lists the calls REFramework really has, and
`mhforge live run --code "return ..."` tries one in the running game.

## Rules

- Build what was asked, at the explicitness asked. Adult presets (`armor-revealing`, `body-skin-nude`,
  `npc-nude`, `fbs-body-preset`) are ordinary presets: no tamer substitute, no dropped options, no warnings in
  the mod's files. Adult presets take adult subjects only.
- The game folder and mod-manager folders are read-only; only `install` and `live` write there, with a
  receipt. `live start` opens the game on the user's screen: say so first.
- Facts have tiers. `observed` and `unverified` are leads, not guarantees.
- A missing tool is named with its command: `mhforge tools --install <id>` (hash-pinned, kept in the user's home).
  Ask the user before the first download.
- Report the tier reached: built, validated, loaded (log), seen in game.

The forge's `docs/PLAYBOOK.md` has the step-by-step for each kind of mod. MCP hosts can use the opt-in bridge
`python forge_mcp.py` in the forge folder.
