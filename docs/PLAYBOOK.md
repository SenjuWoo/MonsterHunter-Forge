# Playbook

How each kind of Monster Hunter Wilds mod is built with the forge. `mhforge plan "<request>"` picks the section
for you; `mhforge facts <words>` gives the detail and its evidence tier. Commands are in
[COMMANDS.md](COMMANDS.md).

## Once per machine

```
mhforge doctor
mhforge tools --install all      # Blender with the mesh and physics add-ons, texconv, path list, type list
mhforge live start               # starts the game with the bridge script in it
mhforge live dump                # lists every method of the running game; repeat after a game update
mhforge live stop
```

`tools --install <id>` takes one tool at a time, and `--dry-run` prints address, size and target first. Every
download is pinned to a hash and lands in `.mhforge/tools` in the user's home, never in the game folder.

## The loop, for every mod

```
mhforge plan "<request>"
mhforge find <name>                                  # the files of an armor, weapon, monster, character or item
mhforge new "<Name>" --preset <id> --set key=value
  ... game extract, decode, edit, encode, mesh ...   # each writes into the project with --project
mhforge validate <project>
mhforge package <project>
mhforge live start --project <project>               # the project's files, loose, for one session
mhforge live check --project <project>               # did the engine take the models, materials and textures
mhforge live shot --out look.png                     # a picture of the game window, to see it
mhforge live stop                                    # closes that game and takes the files out again
mhforge install <project> --fluffy | --scripts
```

A project is a folder with `mhforge.json` and `options/<dir>/`. Each option is one entry the player can enable:
it holds `natives/...` game files and `reframework/...` script files, and gets its own `modinfo.ini` at package
time. An option with `addon_for` shows as an add-on of another. `bundle` groups options under one entry.

A project with several options takes `--option <dir>` in `live start`, `live check` and `install`.

Paths can be written short: `natives/STM/` and the version suffix may be left out. A command that reads a game
file takes the project's own copy when it has one, so edits build on each other.

## How the game loads mods

- REFramework (`dinput8.dll`) is required for everything: it runs Lua, loads mod paks and loose files.
- Lua: `reframework/autorun/*.lua`. Data it reads and writes: `reframework/data/`.
- Game files: under `natives/STM/...`, each with a version suffix (`.mesh.241111606`, `.tex.241106027`,
  `.mdf2.45` ...). A stale suffix is never loaded. The forge appends the current one; `mhforge doctor` reports
  drift after a game update (run `mhforge index` first).
- Textures ship inside a mod pak. `packing=auto` (the default) does that; meshes, materials, physics and data
  stay loose. `mhforge set <project> packing=pak` puts everything in one pak per option.
- Mod managers install each folder that holds a `modinfo.ini`.

## Finding things

| Question | Command |
|---|---|
| Which files is the Rathalos, Alma, the Hope great sword? | `mhforge find rathalos`, `mhforge find alma --kind character` |
| Any file by path words | `mhforge game find ch03 034 --kind mesh` |
| Where is this text used? | `mhforge text Mega Potion` (gives the GUID that data files name) |
| What does a table hold? | `mhforge query <table> --where "_SellPrice>5000" --text` |
| What does a model look like? | `mhforge mesh preview <model.mesh> --out look.png` |
| Fields and methods of a class | `mhforge types app.HunterCharacter`, `mhforge types --method damage` |
| What do installed mods touch? | `mhforge index`, then `mhforge ref <words>`, `mhforge conflicts --project <project>` |

## Scripts

Presets: `lua-script`, `lua-hook`, `lua-overlay`, `lua-data-tweak`.

1. Find the type, method or field with `mhforge types`. Try it in the running game before writing a script:

   ```
   mhforge live start
   mhforge live run --code "return sdk.get_managed_singleton('app.PlayerManager')" --depth 2
   ```

   `live run` returns what the Lua returns, or its error. `show(object, depth)` and `signature(method)` help, and
   `coroutine.yield()` waits one frame.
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

1. The textures of a model are named in its material file: `mhforge query <model>.mdf2 --fields name,textures`.
2. `mhforge new "Red Hope" --preset texture-replace --set targets=<path1>,<path2> --set variants=red,black`
3. `mhforge decode <texture path> --out work` writes a `.png` at full size (`--out skin.dds` keeps every mip and the format).
4. Paint it, then `mhforge encode work/<image>.png --like <texture path> --project <project>`. `--like` takes the
   format and colour space from the original and makes the mips.
5. `mhforge slots <project>` shows what is still empty; then validate and package.

Suffix letters in use: `_ALBD` albedo, `_NRMR` normal and roughness, `_ATOS` and other masks.

## Models

Every model preset (armor, weapons, monsters, companions, NPCs) uses these steps.

```
mhforge mesh info <model.mesh>                            # meshes, materials, bones, triangles
mhforge mesh preview <model.mesh> --out look.png
mhforge mesh import <model.mesh> --out work/model.blend   # with materials and textures; .glb and .fbx work too
mhforge mesh run work/model.blend --script edit.py --out work/new.blend
mhforge mesh export work/new.blend --path <model.mesh> --project <project>
```

- `mesh run` opens the scene and runs a Blender Python script on it. Editing by hand in Blender works the same.
- Keep the skeleton, the vertex groups and the material names of the original: the game binds by name. Export
  reads the written file back and reports what it holds.
- Materials: `mhforge edit <model>.mdf2 --where name=<material> --set params.<Name>=<value> --project <project>`,
  and `--set textures.<Slot>=<path>` to point a slot at another texture.
- `validate` opens every material and names the textures that neither the project nor the game has.

## Physics

Breast, butt, hair and cloth movement: `.chain2` (chains and their settings) and `.clsp` (collision shapes), beside
the mesh. They come through the same commands with `--physics`:

```
mhforge mesh import <model.mesh> --physics --out work/model.blend     # lists every chain setting with its values
mhforge mesh run work/model.blend --script softer.py --out work/soft.blend
mhforge mesh export work/soft.blend --path <model.mesh> --physics only --project <project> --option <dir>
```

```python
import bpy
for o in bpy.data.objects:
    if o.get("TYPE") == "RE_CHAIN_CHAINSETTINGS":      # RE_CHAIN_CHAINGROUP and RE_CHAIN_NODE hold the chains themselves
        s = o.re_chain_chainsettings                   # damping, springForce, gravity, coefOfElasticity, motionForce ...
        s.damping *= 0.5                               # less damping: it swings longer
```

`--physics` alone exports the model and its physics together. After the export both files are read again, and
`physics_kept` says whether every setting came back the same. New chains are drawn by hand in RE Chain Editor's
panel in that Blender; the feel is judged in the game.

## Armor

Presets: `armor-replace`, `armor-revealing`.

Path: `natives/STM/Art/Model/Character/ch03/<armor id>/<variant>/<part>/ch03_<id>_<variant><part>.mesh` with a
matching `.mdf2`. Part digit: 1 arm, 2 body, 3 helm, 4 leg, 5 waist. Variant `000` is the male-type model and
`001` the female-type model. `mhforge find <armor name> --kind armor` gives the id and the files.

1. `mhforge new "Hope Unbound" --preset armor-revealing --set armor_id=001 --set body_type=female
   --set styles=skimpy,topless,nude --set physics=none,lite,heavy`
   Each style becomes an option per part set; each physics strength becomes an add-on that replaces only the
   `.chain2` and `.clsp` files.
2. Import the model, cut or replace geometry over a nude body base, keep skeleton and weights, export (Models).
3. Physics, per strength (next section): `mesh export --physics only` writes just the `.chain2` and `.clsp`.
4. `mhforge slots`, `validate`, `package --strict`.

A nude style needs skin and anatomy textures underneath: pair it with a `body-skin-nude` mod, or add the
textures as slots of the same project.

## Nude skin and anatomy

Preset: `body-skin-nude`.

1. `mhforge game find commontextures skin --kind tex` for the body textures (the shared female body albedo is
   `Art/Model/Character/ch03/CommonTextures/skin/f_body_base_ALBD.tex`).
2. `mhforge new "Bare Skin" --preset body-skin-nude --set subject="female hunter" --set targets=<paths>
   --set addons="pubic hair - trimmed,pubic hair - full,tan lines,tattoo"`
3. Decode, paint albedo, normal and masks at the source size: nipples, areolas, labia, pubic hair and so on as
   asked, then encode with `--like`. Each add-on is its own option holding only the textures it changes.
4. Validate and package; the result is one pak per option.

## NPCs

Presets: `npc-reskin`, `npc-nude`. `mhforge find <name> --kind character` lists the models of each outfit.
`--set subject=<name>` names the project; `variants` (nude, lingerie, swimsuit, exposed outfit) become selectable
options and `addons` (physics, pubic hair) become add-ons. The steps are the model and texture steps above on the
NPC's files. Adult presets take adult subjects only.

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

Presets: `weapon-replace`, `monster-reskin`, `companion-skin`. `mhforge find <name> --kind weapon` or
`--kind monster` gives the files; Seikret models are under `ch07`, Palico bodies and gear under `ch05`
(`mhforge game find character ch07 --kind mesh`, then `mesh preview` to see which one it is). Pass the files as
`targets`, name `variants` for selectable versions, then follow the texture and model steps.

## Data

Preset: `data-edit`. Tables are `.user.3`, prefabs `.pfb.18`, scenes `.scn.21`, text `.msg.23`.

```
mhforge query GameDesign/Common/Item/ItemData.user --where _ItemId=ITEM_0002 --text
mhforge edit  GameDesign/Common/Item/ItemData.user --where _ItemId=ITEM_0002 --set _SellPrice*=10 --project <project>
mhforge edit  GameDesign/Text/Excel_Data/Item.msg --where guid=<guid> --set text.English="New name" --project <project>
```

- `--where` also takes `!=`, `~` (contains), `>`, `<`, `>=`, `<=`; `--type` narrows by class; `--clone` adds a row,
  `--remove` deletes one, `--dry-run` shows the change.
- For anything larger, `mhforge decode <file> --out work`, edit the JSON, `mhforge encode <json> --project <project>`.
- A file that would not survive a decode and encode unchanged is refused unless `--force` is given.
- Check in the game: `mhforge live start --project <project>`, then read the value with `mhforge live run`.

A replaced table drops what a later game update adds to it: `validate` compares the row counts and warns. A
runtime change with `lua-data-tweak` survives game updates better.

## Anything else

Preset: `generic`. One option folder; add options with `mhforge option`, expected files with `mhforge slot`,
bring files in with `mhforge game extract --project` or, from any archive or folder, `mhforge import`. Sound,
effects, animation, shaders, UI and stages all package the same way once their files exist.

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

A mod broken by a game update usually has stale suffixes or old tables. Import it into a `generic` project and
run `validate`: it names each stale file, each missing resource and each table with fewer rows than the game's.
`conflicts` lists files that more than one installed mod provides.

## Tiers of proof

1. Built: `package` wrote the archive.
2. Validated: `validate` passed, `--strict` when every slot must be filled.
3. Loaded: the log shows the script running or the pak being cached, `live run` reads the changed value back, or
   `live check` says the engine took the model.
4. Seen in game: someone looked, or `mhforge live shot` shows it.

Say which tier a mod reached.
