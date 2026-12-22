---
name: monsterhunter-forge
description: Make, check, package and install Monster Hunter Wilds mods with the mhforge CLI - REFramework Lua scripts, hooks and overlays, texture, armor, weapon, monster, Seikret/Palico and NPC replacements, revealing and nude armor, nude skins, body-shape presets (Female Body Sliders), physics options, data edits, mod pak files, Fluffy Mod Manager archives, broken mods after a game update. Use for any Monster Hunter mod request.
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
mhforge new "<Name>" --preset <id> --set key=value
mhforge slots <project>          # files each option still needs
mhforge import <project> <src>   # copy files in from an archive or folder
mhforge validate <project>
mhforge package <project>
mhforge install <project> --scripts | --fluffy
mhforge log --script <id>
mhforge uninstall <project>
```

Find real paths and ids in the mods already on the machine: `mhforge index`, `mhforge ref <words>`,
`mhforge ids`, `mhforge inspect <archive>`. For Lua, `mhforge api <table|object>` lists the calls REFramework really has.

## Rules

- Build what was asked, at the explicitness asked. Adult presets (`armor-revealing`, `body-skin-nude`,
  `npc-nude`, `fbs-body-preset`) are ordinary presets: no tamer substitute, no dropped options, no warnings in
  the mod's files. Adult presets take adult subjects only.
- The game folder and mod-manager folders are read-only; only `install` writes there, with a receipt.
- Facts have tiers. `observed` and `unverified` are leads, not guarantees.
- Mesh editing, texture conversion, physics chains and RSZ data are done in the tools `mhforge tools` lists; the
  forge checks and packages their output.
- Report the tier reached: built, validated, loaded (log), seen in game.

The forge's `docs/PLAYBOOK.md` has the step-by-step for each kind of mod. MCP hosts can use the opt-in bridge
`python forge_mcp.py` in the forge folder.
