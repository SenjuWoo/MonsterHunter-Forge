# Playbook

How each kind of Monster Hunter Wilds mod is built with the forge. `mhforge plan "<request>"` picks the section
for you; `mhforge facts <words>` gives the detail and its evidence tier. Commands are in
[COMMANDS.md](COMMANDS.md).

## The loop, for every mod

```
mhforge doctor
mhforge plan "<request>"
mhforge new "<Name>" --preset <id> --set key=value
  ... fill the project ...
mhforge validate <project>
mhforge package <project>
mhforge install <project> --scripts | --fluffy
mhforge log --script <id>
```

A project is a folder with `mhforge.json` and `options/<dir>/`. Each option is one entry the player can enable:
it holds `natives/...` game files and `reframework/...` script files, and gets its own `modinfo.ini` at package
time. An option with `addon_for` shows as an add-on of another. `bundle` groups options under one entry.

## How the game loads mods

- REFramework (`dinput8.dll`) is required for everything: it runs Lua, loads mod paks and loose files.
- Lua: `reframework/autorun/*.lua`. Data it reads and writes: `reframework/data/`.
- Game files: under `natives/STM/...`, each with a version suffix (`.mesh.241111606`, `.tex.241106027`,
  `.mdf2.45` ...). A stale suffix is never loaded. The forge appends the current one; `mhforge doctor` reports
  drift after a game update (run `mhforge index` first).
- Textures ship inside a mod pak. `packing=auto` (the default) does that; meshes, materials, physics and data
  stay loose. `mhforge set <project> packing=pak` puts everything in one pak per option.
- Mod managers install each folder that holds a `modinfo.ini`.

## Scripts

Presets: `lua-script`, `lua-hook`, `lua-overlay`, `lua-data-tweak`.

1. Find the type, method or field in the REFramework menu: DeveloperTools > ObjectExplorer.
2. `mhforge new "Fast Carve" --preset lua-hook --set type=<Type> --set method=<method> --set mode=replace-return`
3. `mhforge api sdk`, `mhforge api REManagedObject`, `mhforge api --find <word>`: the calls that exist, read from
   REFramework's source. Many imgui calls known from C++ (`selectable`, `radio_button`, `dummy`) are not registered.
4. Edit the generated file in `options/main/reframework/autorun/`. The template already has the settings panel,
   config load and save, and `pcall` around per-frame code.
5. `mhforge lint <project>`: syntax errors fail, a call REFramework never registered warns with the close names.
6. `mhforge install <project> --scripts`, then start the game or use ScriptRunner > Reset Scripts.
7. `mhforge log --script <id>`: `script.ran: true` means REFramework ran it; `script.verdict` and `script.lines` carry any errors.

Hook shape: `sdk.hook(method, pre, post)`. `pre(args)` returns `sdk.PreHookResult.CALL_ORIGINAL` or
`SKIP_ORIGINAL`; `post(retval)` returns the value to use. Convert arguments with `sdk.to_managed_object`,
`sdk.to_int64`, `sdk.to_float`.

## Textures

Preset: `texture-replace` (and the `targets` option of the reskin presets).

1. Get the paths: `mhforge ref <words>` over your installed mods, or `mhforge inspect <archive>`.
2. `mhforge new "Red Hope" --preset texture-replace --set targets=<path1>,<path2> --set variants=red,black`
3. Unpack the original from the game's paks (tool: `mhforge tools`), convert to an editable image, paint,
   convert back to `.tex` at the same size and format. `mhforge inspect <file.tex>` shows size, mips and format.
4. Put each file at its slot path (`mhforge slots <project>`), then validate and package.

Suffix letters in use: `_ALBD` albedo, `_NRMR` normal and roughness, `_ATOS` and other masks.

## Armor

Presets: `armor-replace`, `armor-revealing`.

Path: `natives/STM/Art/Model/Character/ch03/<armor id>/<variant>/<part>/ch03_<id>_<variant><part>.mesh` with a
matching `.mdf2`. Part digit: 1 arm, 2 body, 3 helm, 4 leg, 5 waist. Variant `000` is the male-type model and
`001` the female-type model; `mhforge ids` lists the armor ids your installed mods touch, with their names.

1. `mhforge new "Hope Unbound" --preset armor-revealing --set armor_id=001 --set body_type=female
   --set styles=skimpy,topless,nude --set physics=none,lite,heavy`
   Each style becomes an option per part set; each physics strength becomes an add-on that replaces only the
   `.chain2` and `.clsp` files.
2. Edit the mesh in Blender with RE Mesh Editor: import the original, cut or replace geometry over a nude body
   base, keep the skeleton and weights, export mesh and mdf2 to the slot paths.
3. Physics: tune breast, butt and cloth chains in RE Chain Editor per strength.
4. `mhforge slots`, `validate`, `package --strict`.

A nude style needs skin and anatomy textures underneath: pair it with a `body-skin-nude` mod, or add the
textures as slots of the same project.

## Nude skin and anatomy

Preset: `body-skin-nude`.

1. `mhforge ref skin` for the body texture paths (the shared female body albedo is
   `Art/Model/Character/ch03/CommonTextures/skin/f_body_base_ALBD.tex`).
2. `mhforge new "Bare Skin" --preset body-skin-nude --set subject="female hunter" --set targets=<paths>
   --set addons="pubic hair - trimmed,pubic hair - full,tan lines,tattoo"`
3. Paint albedo, normal and masks at the source size: nipples, areolas, labia, pubic hair and so on as asked.
   Each add-on is its own option holding only the textures it changes.
4. Validate and package; the result is one pak per option.

## NPCs

Presets: `npc-reskin`, `npc-nude`. NPC models are under `ch04`. `--set subject=<name>` names the project;
`variants` (nude, lingerie, swimsuit, exposed outfit) become selectable options and `addons` (physics, pubic
hair) become add-ons. The steps are the armor and texture steps above on the NPC's files. Adult presets take
adult subjects only.

## Body shape

Preset: `fbs-body-preset`, for the Female Body Sliders mod (must be installed; `mhforge scan` lists it).

```
mhforge fbs list
mhforge new "Thick" --preset fbs-body-preset --set base="<installed preset>.json"
mhforge fbs info <project>
mhforge fbs scale <project> --match Bust --factor 1.3
mhforge fbs set <project> <key>=<value>
mhforge fbs blend <project> --with "<other preset>.json" --t 0.5
mhforge fbs mirror <project>
mhforge install <project> --scripts
```

Then pick the preset in the Female Body Sliders panel in game. `--match` filters keys by bone name; `--only`
limits the change to `Scale`, `Pos` or `Euler` values.

## Weapons, monsters, companions

Presets: `weapon-replace`, `monster-reskin`, `companion-skin`. All three are target-driven: find the files with
`mhforge ref <name>` or `mhforge inspect` on a mod that touches the same thing, pass them as `targets`, name
`variants` for selectable versions, then follow the texture or armor steps.

## Data

Preset: `data-edit`. Tables are RSZ files (`.user.3`), prefabs `.pfb.18`, text `.msg.23`. Edit them in a data
editor (`mhforge tools`), drop the result on the slot path; `mhforge inspect` lists the resources a file refers
to. A runtime change with `lua-data-tweak` survives game updates better than a replaced table.

## Anything else

Preset: `generic`. One option folder; add options with `mhforge option`, expected files with `mhforge slot`,
copy files in from any archive or folder with `mhforge import`. Sound, effects, animation, shaders, UI and
stages all package the same way once their files exist.

## Studying and fixing existing mods

```
mhforge scan
mhforge inspect <archive | folder | file>
mhforge index
mhforge ref <words>
mhforge conflicts
mhforge pak list <file.pak>
mhforge pak unpack <file.pak> --out <folder> --names <path list>
```

A mod broken by a game update usually has stale suffixes: `validate` on its unpacked folder names each one.
`conflicts` lists files that more than one installed mod provides.

## Tiers of proof

1. Built: `package` wrote the archive.
2. Validated: `validate` passed, `--strict` when every slot must be filled.
3. Loaded: the log shows the script running, or REFramework caching the mod pak.
4. Seen in game: someone looked.

Say which tier a mod reached.
