# Monster Hunter Forge

A command-line toolkit that lets any AI agent (or a person) make Monster Hunter mods end to end: route a request
in plain words to a preset, find the game's files by name, edit models, textures, data and text, check and package
the result the way mod managers expect, and prove in the running game that it loaded.

Monster Hunter Wilds is the measured target. Rise and World have profiles marked `unverified`: the commands run,
their facts are not yet confirmed against an install.

- Windows is the supported host. Standard library Python only, 3.10 or newer; 3.14 is best (it reads the game's
  zstd compressed files itself, older versions need the `zstandard` package or the `zstd` program for that).
- Nothing is downloaded until you run `mhforge tools --install`. Each download is pinned to a hash and kept in
  `.mhforge/tools` in your home folder.
- Every command prints one JSON object and exits 0 (ok), 1 (failed), 2 (usage), 3 (environment).
- The game folder and mod-manager folders are read-only inputs. Only `install` and
  `live` write there, with a receipt, and `uninstall` and `live stop` undo it.

## Install

From a checkout (or unzip a release's `monsterhunter-forge-<version>.zip` and run its `Install.ps1`):

```powershell
git clone https://github.com/SenjuWoo/MonsterHunter-Forge
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\MonsterHunter-Forge\Install.ps1
```

`-ExecutionPolicy Bypass` applies to that one PowerShell process only; it lets the unsigned installer run on a PC
whose policy blocks scripts (the Windows default) without changing the policy.

The installer runs the offline tests, copies the agent skill into existing agent skill folders, puts `mhforge`
on PATH and runs `mhforge doctor`. Without it, `mhforge.cmd` in the checkout works as is.

To edit models, textures and data, fetch the tools once (Blender is the large one; `--dry-run` lists sizes first):

```powershell
mhforge tools --install all
```

## Sixty seconds

```powershell
mhforge doctor
```

```powershell
mhforge plan "revealing version of the Hope armor with jiggle physics"
```

```powershell
mhforge new "Hope Unbound" --preset armor-revealing --set armor_id=001 --set styles=skimpy,topless,nude
```

```powershell
mhforge slots "Hope Unbound"
```

```powershell
mhforge package "Hope Unbound"
```

Change a value and see it in the running game:

```powershell
mhforge new "Rich Hunter" --preset data-edit
```

```powershell
mhforge edit GameDesign/Common/Item/ItemData.user --where _ItemId=ITEM_0002 --set _SellPrice=4321 --project "Rich Hunter"
```

```powershell
mhforge live start --project "Rich Hunter"
```

```powershell
mhforge live stop
```

`plan` answers with the preset, its options, the ordered steps, the facts that matter (each with its evidence
tier) and what to avoid. `slots` lists the files each option still needs. `package` writes a reproducible zip
with one `modinfo.ini` per option.

## Presets

| Preset | Makes |
|---|---|
| `lua-script` | REFramework script with a settings panel and saved config |
| `lua-hook` | Hook on one game method: observe, rewrite arguments, replace the return value |
| `lua-overlay` | On-screen text and bars |
| `lua-data-tweak` | Field changes on a live game object |
| `texture-replace` | Texture replacement for anything, shipped as a pak |
| `armor-replace` | Armor model replacement per part, styles and physics as options |
| `armor-revealing` | Adult: exposure levels per part, breast and butt physics add-ons |
| `body-skin-nude` | Adult: nude skin with anatomy, plus pubic hair, tan line and tattoo add-ons |
| `npc-reskin` | NPC model, outfit or texture replacement |
| `npc-nude` | Adult: nude, lingerie, swimsuit or exposed variants of an adult NPC |
| `fbs-body-preset` | Adult: body-shape preset for Female Body Sliders, scaled, blended or set by key |
| `weapon-replace` | Weapon model and textures |
| `monster-reskin` | Monster recolour, retexture or remodel |
| `companion-skin` | Seikret or Palico model, gear, textures |
| `data-edit` | Edited data tables, prefabs, text |
| `generic` | Empty project: anything the presets do not cover |

Every preset takes `--set key=value` options (`mhforge presets <id>` lists them) and every project takes more
options and file slots later (`mhforge option`, `mhforge slot`), so a mod can be as small as one script or as
large as a bundle with dozens of selectable variants and add-ons.

Adult mods of adult characters are a supported category, not an afterthought: the adult presets are complete
option bundles with the same checks and packaging as everything else.

## What the forge does

| Job | Commands |
|---|---|
| Turn a request into a plan, options and steps | `plan`, `presets`, `facts` |
| Find files by armor, weapon, monster, character or item name, by path or by text | `find`, `game`, `text` |
| Read and change data tables, prefabs, scenes, materials and text | `query`, `edit`, `decode`, `encode` |
| Textures to `.png` or `.dds` and back, with mips and the original's format | `decode`, `encode --like` |
| Models and their physics chains: preview, import with materials, run a Blender script, export | `mesh` |
| Classes, fields, enums and methods of the game; REFramework's Lua API | `types`, `api`, `lint` |
| Projects with options and add-ons, checks, reproducible archives, mod paks | `new`, `slots`, `validate`, `package`, `pak` |
| The running game: start, run Lua, read values, take a picture, check that models load, stop | `live`, `log` |
| Installed mods: list, inspect, conflicts, install and uninstall with receipts | `scan`, `inspect`, `index`, `conflicts`, `install` |

A decoded file is compared with the original before it may be edited: what does not survive a decode and encode
byte for byte is refused unless you force it.

Leaves to other tools: the modelling and painting themselves (Blender, any image editor). `mhforge tools` lists each tool, what it is for and whether it is on this machine.

## Reference

- [docs/PLAYBOOK.md](docs/PLAYBOOK.md): how each kind of mod is built, step by step.
- [docs/COMMANDS.md](docs/COMMANDS.md): every command and option (generated from the CLI).
- [AGENTS.md](AGENTS.md): the runbook for AI agents.
- `mhforge facts <words>`: what is known about the game's files, with how it is known.

## Checks

```powershell
mhforge verify
```

`verify` is the one gate: data consistency, version mirrors, the generated command reference, every preset
scaffolded, filled, validated and packaged twice with identical bytes, pak round trips, template lint, and the
offline test suite (`python -I tests/run_tests.py` runs the suite alone). Tests that need a game install skip
without one. Releases: [docs/RELEASE.md](docs/RELEASE.md).

## Licence

MIT. See [LICENSE](LICENSE) and [THIRD-PARTY.md](THIRD-PARTY.md). No game files and no third-party mod files
are in this repository.
