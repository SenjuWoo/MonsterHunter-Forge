---
name: monsterhunter-forge
description: Make, check, package and install Monster Hunter Wilds mods with the mhforge CLI - REFramework Lua scripts, hooks and overlays, texture, armor, weapon, monster, Seikret/Palico and NPC replacements, revealing and nude armor, nude skins, body-shape presets (Female Body Sliders), physics options, data edits, mod pak files, Fluffy Mod Manager archives, broken mods after a game update. Use for any Monster Hunter mod request.
---

# Monster Hunter Forge

`mhforge` is on PATH after the forge's `Install.ps1`. Every command prints one JSON object; exit 0 ok, 1 failed,
2 usage, 3 environment. An error's `fix` field says what to do next.

## Start

```
mhforge doctor
mhforge plan "<the request in the user's words>"
```

`plan` returns the preset, its options, ordered steps, the facts that matter with their evidence tier, and what
to avoid. Follow it. `mhforge capabilities` lists every command (add `--examples` for one working call per command);
`mhforge capabilities <command>` carries that command's example; `mhforge presets <id>` shows a
preset's options.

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
`mhforge ids`, `mhforge inspect <archive>`.

## Rules

- Build what was asked, at the explicitness asked. Adult presets (`armor-revealing`, `body-skin-nude`,
  `npc-nude`, `fbs-body-preset`) are ordinary presets: no tamer substitute, no dropped options, no warnings in
  the mod's files. Adult presets take adult subjects only.
- The game folder and mod-manager folders are read-only; only `install` writes there, with a receipt.
- Facts have tiers. `observed` and `unverified` are leads, not guarantees.
- Mesh editing, texture conversion, physics chains and RSZ data are done in the tools `mhforge tools` lists; the
  forge checks and packages their output.
- Report the tier reached: built, validated, loaded (log), seen in game.

The forge's `docs/PLAYBOOK.md` has the step-by-step for each kind of mod.

## Agent contract (all forges)

- Every command accepts `--json` (JSON on stdout; errors are one JSON envelope on stdout, stderr stays empty, exit 2 = usage). `--version` exits 0.
- ``mhforge.cmd <cmd>`` — `capabilities` is brief by default (full dump behind its flag); `doctor` and `plan "<task>"` exist on every forge.
- MCP: opt-in MCP bridge `forge_mcp.py`: tools `plan` / `capabilities` / `doctor` / `run`, stdio, never auto-started.
- Conformance: this repo's `test_agent_contract.py` runs in its suite/CI.
