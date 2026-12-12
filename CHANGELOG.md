# Changelog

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
