# Commands

Generated from the parser by `python -I tools/gen_docs.py`; do not edit by hand.

Every command prints one JSON object. Exit codes: 0 ok, 1 failed, 2 usage, 3 environment (game, REFramework
or a tool is missing). `--game <wilds|rise|world>` and `--game-dir <folder>` are accepted by every command.
`mhforge <command> --help` prints that command's entry below as JSON (the same as `mhforge capabilities <command>`).

## doctor

Health of the forge, the game install, REFramework, mod managers and tools, each reported on its own.

```
mhforge doctor [-h] [--game GAME] [--game-dir GAME_DIR]
```

Example: `mhforge doctor`

## plan

Route a request in plain words: preset, options, steps, facts that matter, what to avoid.

```
mhforge plan [-h] [--game GAME] [--game-dir GAME_DIR] request [request ...]
```

| Argument | Meaning |
|---|---|
| `request` | what you want to make |

Example: `mhforge plan "revealing version of the Bale armor with jiggle physics"`

## capabilities

Every command; with a command name, its options and an example. --examples adds one working call per command.

```
mhforge capabilities [-h] [--game GAME] [--game-dir GAME_DIR] [--examples] [--full] [command]
```

| Argument | Meaning |
|---|---|
| `command` | command to describe |
| `--examples` | add one working call per command (off by default: worked toy calls in default context anchor the next task) |
| `--full` | everything: each command's usage line and example |

Example: `mhforge capabilities package`

## facts

Verified facts about the game's files and loaders, each with its evidence tier.

```
mhforge facts [-h] [--game GAME] [--game-dir GAME_DIR] [--limit LIMIT] [--full] [query ...]
```

| Argument | Meaning |
|---|---|
| `query` | words to search for (without words: one line per fact) |
| `--limit` | most matching facts to print in full |
| `--full` | every fact in full |

Example: `mhforge facts pak`

## api

REFramework's Lua API, read from its source: which members a table, object or enum really has.

```
mhforge api [-h] [--game GAME] [--game-dir GAME_DIR] [--find FIND] [--limit LIMIT] [name]
```

| Argument | Meaning |
|---|---|
| `name` | table, object or enum, e.g. sdk, imgui, REManagedObject, RETypeDefinition, imgui.ImGuiKey |
| `--find` | search every member name for this text |
| `--limit` | most --find hits to print |

Example: `mhforge api REManagedObject`

## tools

External tools the routes use: what each is for, which are on this machine, and a pinned installer.

```
mhforge tools [-h] [--game GAME] [--game-dir GAME_DIR] [--install ID [ID ...]] [--from PATH] [--dry-run] [--force] [--remove ID]
```

| Argument | Meaning |
|---|---|
| `--install` | fetch these tools (or: all) at the pinned version, hash checked, into the forge's home folder |
| `--from` | with --install: take the files from here instead of downloading; the hash must match |
| `--dry-run` | with --install: show address, size and folder, fetch nothing |
| `--force` | with --install: replace a copy that is already there |
| `--remove` | delete a copy the forge installed |

Example: `mhforge tools --install rsz-types path-list`

## presets

List the mod presets, or show one preset's options and steps.

```
mhforge presets [-h] [--game GAME] [--game-dir GAME_DIR] [--adult] [id]
```

| Argument | Meaning |
|---|---|
| `id` | preset id |
| `--adult` | list only the adult presets |

Example: `mhforge presets armor-replace`

## new

Create a mod project from a preset (its own folder and Git repository).

```
mhforge new [-h] [--game GAME] [--game-dir GAME_DIR] --preset PRESET [--set KEY=VALUE] [--dir DIR] [--version VERSION] [--no-git] name
```

| Argument | Meaning |
|---|---|
| `name` | the mod's name, as players will see it |
| `--preset` | preset id (mhforge presets) |
| `--set` | set a preset option; repeat for more (lists: a,b,c) |
| `--dir` | project folder (default: ./<name>) |
| `--version` | first version |
| `--no-git` | do not create a Git repository |

Example: `mhforge new "Quick Carve" --preset lua-hook --set type=app.GUIManager --set method=lateUpdateApp`

## slots

Which expected files each option has and which are still missing.

```
mhforge slots [-h] [--game GAME] [--game-dir GAME_DIR] project
```

| Argument | Meaning |
|---|---|
| `project` | project folder |

Example: `mhforge slots .`

## option

Add an installable option (a variant or an add-on) to a project.

```
mhforge option [-h] [--game GAME] [--game-dir GAME_DIR] [--addon-for ADDON_FOR] [--description DESCRIPTION] project name
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `name` | option name, as shown in the mod manager |
| `--addon-for` | name or folder of the option this one extends |
| `--description` | one line for modinfo.ini |

Example: `mhforge option . "My Mod - Red" --addon-for main`

## slot

Add an expected game file to an option; the current version suffix is appended.

```
mhforge slot [-h] [--game GAME] [--game-dir GAME_DIR] [--note NOTE] project option path
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `option` | option name or folder |
| `path` | in-game path, with or without natives/STM/ and the suffix |
| `--note` | what goes here |

Example: `mhforge slot . main Art/Model/Character/ch03/034/001/2/tex/a_ALBD.tex`

## set

Change project fields: name, author, description, category, packing, bundle, homepage, screenshot, adult.

```
mhforge set [-h] [--game GAME] [--game-dir GAME_DIR] project KEY=VALUE [KEY=VALUE ...]
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `pairs` | field=value |

Example: `mhforge set . author=Me packing=pak`

## lint

Check Lua scripts: syntax (a real parser when StyLua is installed) and REFramework API names.

```
mhforge lint [-h] [--game GAME] [--game-dir GAME_DIR] [--no-parser] path
```

| Argument | Meaning |
|---|---|
| `path` | script or project folder |
| `--no-parser` | skip StyLua even when present |

Example: `mhforge lint .`

## validate

Structural check of a project or a built zip: paths, suffixes, file contents, scripts, packaging.

```
mhforge validate [-h] [--game GAME] [--game-dir GAME_DIR] [--strict] path
```

| Argument | Meaning |
|---|---|
| `path` | project folder or .zip |
| `--strict` | warnings fail too |

Example: `mhforge validate .`

## package

Build the installable zip into dist/ (reproducible; runtime files only) and check it.

```
mhforge package [-h] [--game GAME] [--game-dir GAME_DIR] [--out OUT] [--strict] [--force] project
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `--out` | output folder (default: <project>/dist) |
| `--strict` | fail when an expected file is missing |
| `--force` | package even with validation errors |

Example: `mhforge package .`

## bump

Raise the version everywhere it is written (mhforge.json, script header, CHANGELOG).

```
mhforge bump [-h] [--game GAME] [--game-dir GAME_DIR] [--part {major,minor,patch}] [--to TO] project
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `--part` | which number to raise (default: patch) One of: major, minor, patch. |
| `--to` | set an exact version |

Example: `mhforge bump . --part minor`

## install

Deploy on request: --scripts copies reframework/ files into the game, --loose every file for a test, --fluffy hands the zip to Fluffy Mod Manager.

```
mhforge install [-h] [--game GAME] [--game-dir GAME_DIR] [--scripts] [--loose] [--fluffy] [--option OPTION] [--force] project
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `--scripts` | copy the option's reframework/ files into <game>/reframework |
| `--loose` | place the option's natives/ and reframework/ files directly, to test without a mod manager (uninstall removes them) |
| `--fluffy` | copy the built zip into Fluffy Mod Manager's Mods folder |
| `--option` | which option (needed when the project has several) |
| `--force` | replace a file the forge did not install (it is moved aside and put back on uninstall) |

Example: `mhforge install . --scripts`

## uninstall

Remove exactly what install wrote, restoring anything it replaced.

```
mhforge uninstall [-h] [--game GAME] [--game-dir GAME_DIR] project
```

| Argument | Meaning |
|---|---|
| `project` | project folder |

Example: `mhforge uninstall .`

## log

Read REFramework's log of the last session: build, scripts and paks loaded, errors by source.

```
mhforge log [-h] [--game GAME] [--game-dir GAME_DIR] [--script SCRIPT] [--file FILE] [--tail TAIL]
```

| Argument | Meaning |
|---|---|
| `--script` | report on one script (part of its file name) |
| `--file` | a log file other than the game's |
| `--tail` | how many recent lines to include |

Example: `mhforge log --script quick_carve`

## scan

What is installed in the game folder: scripts, plugins, mod paks, loose files, mod managers.

```
mhforge scan [-h] [--game GAME] [--game-dir GAME_DIR]
```

Example: `mhforge scan`

## inspect

Study a mod zip, folder, pak or single game file: options, file types, stale suffixes, models, references.

```
mhforge inspect [-h] [--game GAME] [--game-dir GAME_DIR] [--names NAMES] path
```

| Argument | Meaning |
|---|---|
| `path` | zip, folder, .pak or game file |
| `--names` | for a pak: list file, folder or zip whose paths name the entries |

Example: `mhforge inspect "Some Mod.zip"`

## index

Index every local mod archive: which mod provides which game file. Feeds ref, ids and conflicts.

```
mhforge index [-h] [--game GAME] [--game-dir GAME_DIR] [--add PATH]
```

| Argument | Meaning |
|---|---|
| `--add` | extra archive or folder to include; repeatable |

Example: `mhforge index`

## ref

Find game file paths in the index by words (all must match the path or the mod name).

```
mhforge ref [-h] [--game GAME] [--game-dir GAME_DIR] [--limit LIMIT] [--full] words [words ...]
```

| Argument | Meaning |
|---|---|
| `words` | words to match |
| `--limit` | most results to print |
| `--full` | every match |

Example: `mhforge ref ch03 034 mesh`

## conflicts

Mods that ship the same game file.

```
mhforge conflicts [-h] [--game GAME] [--game-dir GAME_DIR] [--project PROJECT] [--limit LIMIT] [--full]
```

| Argument | Meaning |
|---|---|
| `--project` | only what overlaps with this mod project |
| `--limit` | most pairs to print |
| `--full` | every pair |

Example: `mhforge conflicts`

## ids

Id tables read from local mods (armor folders and the mods that replace them).

```
mhforge ids [-h] [--game GAME] [--game-dir GAME_DIR] [--limit LIMIT] [--full] [table]
```

| Argument | Meaning |
|---|---|
| `table` | armor |
| `--limit` | most ids to print |
| `--full` | every id |

Example: `mhforge ids armor`

## import

Copy natives/ and reframework/ files from a mod zip or folder into a project option.

```
mhforge import [-h] [--game GAME] [--game-dir GAME_DIR] [--option OPTION] [--from-option FROM_OPTION] [--filter FILTER] [--force] project source
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `source` | mod zip or folder |
| `--option` | project option to copy into (default: the first) |
| `--from-option` | only source folders whose name contains this text |
| `--filter` | only paths matching this regular expression |
| `--force` | overwrite files already in the project |

Example: `mhforge import . "Some Mod.zip" --from-option "Body 1" --filter "\.mdf2\."`

## pak

Mod pak files: list, pack a natives/ folder, unpack, or hash a path.

```
mhforge pak [-h] [--game GAME] [--game-dir GAME_DIR] [--out OUT] [--names NAMES] {list,pack,unpack,hash} target
```

| Argument | Meaning |
|---|---|
| `action` | what to do One of: list, pack, unpack, hash. |
| `target` | pak file, folder to pack, or path to hash |
| `--out` | output pak (pack) or folder (unpack) |
| `--names` | list file, folder or zip whose paths name the pak's entries |

Example: `mhforge pak pack options/main --out my_mod.pak`

## fbs

Female Body Sliders presets: list installed ones, show, scale, set, blend or mirror values.

```
mhforge fbs [-h] [--game GAME] [--game-dir GAME_DIR] [--match MATCH] [--factor FACTOR] [--only ONLY] [--with OTHER] [--t T] {list,info,scale,set,blend,mirror} [target] [KEY=VALUE ...]
```

| Argument | Meaning |
|---|---|
| `action` | what to do One of: list, info, scale, set, blend, mirror. |
| `target` | preset .json or project folder |
| `values` | for set |
| `--match` | scale: regular expression over key names, e.g. Bust\|Pec |
| `--factor` | scale: multiplier |
| `--only` | scale: only keys containing this text, e.g. Scalevec |
| `--with` | blend: the other preset |
| `--t` | blend: 0 keeps this preset, 1 copies the other |

Example: `mhforge fbs scale . --match Bust --factor 1.3 --only Scalevec`

## game

The game's own files: search all of them by path, and extract originals to work from.

```
mhforge game [-h] [--game GAME] [--game-dir GAME_DIR] [--kind KIND] [--match MATCH] [--limit LIMIT] [--refs N] [--project PROJECT] [--option OPTION] [--out OUT] [--force] {info,find,extract} [words ...]
```

| Argument | Meaning |
|---|---|
| `action` | what to do One of: info, find, extract. |
| `words` | words the path must hold, or exact paths (natives/STM/ and the version suffix may be left out) |
| `--kind` | only this file type: mesh, tex, mdf2, user, pfb, scn, msg ... |
| `--match` | only paths matching this regular expression |
| `--limit` | find: most results to print (25); extract: most files to write (200) |
| `--refs` | extract: follow references N steps (1: a mesh brings its material; 2: the textures too) |
| `--project` | mod project to write into (its copy of the file is used when it has one) |
| `--option` | with --project: which option (default: the first) |
| `--out` | folder to write into instead |
| `--force` | extract: overwrite files that are already there |

Example: `mhforge game find ch03 034 --kind mesh`

## decode

A game file as something editable: data, material and text files as JSON, textures as .png, .tga or .dds.

```
mhforge decode [-h] [--game GAME] [--game-dir GAME_DIR] [--project PROJECT] [--option OPTION] [--out OUT] source
```

| Argument | Meaning |
|---|---|
| `source` | a file, or a path in the game (natives/STM/ and the version suffix may be left out) |
| `--project` | read this mod project's copy when it has one |
| `--option` | with --project: which option (default: the first) |
| `--out` | output file or folder (default: beside the file, or here for a game path) |

Example: `mhforge decode GameDesign/Text/Excel_Data/ArmorSeries.msg --out work`

## encode

The way back: JSON from decode to its game file, or an image to a .tex.

```
mhforge encode [-h] [--game GAME] [--game-dir GAME_DIR] [--project PROJECT] [--option OPTION] [--out OUT] [--path PATH] [--like TEX] [--format FORMAT] [--no-mips] source
```

| Argument | Meaning |
|---|---|
| `source` | .json from mhforge decode, or an image (.png .tga .jpg .bmp .tif .hdr .dds) |
| `--project` | mod project to write into (its copy of the file is used when it has one) |
| `--option` | with --project: which option (default: the first) |
| `--out` | folder to write into instead |
| `--path` | in-game path of the result (default: where the JSON or --like came from) |
| `--like` | image: take format and in-game path from this texture (a file or a path in the game) |
| `--format` | image: BC7_UNORM_SRGB, BC7_UNORM, BC1_UNORM_SRGB, BC5_UNORM, BC4_UNORM, R8G8B8A8_UNORM ... |
| `--no-mips` | image: store the full size only (the default when --like has no smaller ones, as UI images do) |

Example: `mhforge encode skin.png --like ch03_034_0012_ALBD.tex --project . --option main`

## query

Look inside a data, material or text file: find objects by their values and print chosen fields.

```
mhforge query [-h] [--game GAME] [--game-dir GAME_DIR] [--where FIELD=VALUE] [--type TYPE] [--fields FIELDS] [--text] [--project PROJECT] [--option OPTION] [--limit LIMIT] source
```

| Argument | Meaning |
|---|---|
| `source` | a file, or a path in the game |
| `--where` | only objects where this holds; repeat to narrow; also != ~ > < >= <=, and a.b[0] paths |
| `--type` | only objects whose class name contains this |
| `--fields` | comma-separated fields to print (default: all, shortened) |
| `--text` | show the English text behind each text GUID |
| `--project` | mod project to write into (its copy of the file is used when it has one) |
| `--option` | with --project: which option (default: the first) |
| `--limit` | most matches to print |

Example: `mhforge query GameDesign/Common/Item/ItemData.user --where "_SellPrice>5000" --fields _ItemId,_SellPrice`

## edit

Change values in a data, material or text file and write the result into a mod project.

```
mhforge edit [-h] [--game GAME] [--game-dir GAME_DIR] [--where FIELD=VALUE] [--type TYPE] [--set FIELD=VALUE] [--clone] [--remove] [--dry-run] [--in-place] [--force] [--project PROJECT] [--option OPTION] [--out OUT] [--limit LIMIT] source
```

| Argument | Meaning |
|---|---|
| `source` | a file, or a path in the game |
| `--where` | only objects where this holds; repeat to narrow; also != ~ > < >= <=, and a.b[0] paths |
| `--type` | only objects whose class name contains this |
| `--set` | new value (JSON or text); *= += -= change a number; repeat for more |
| `--clone` | copy each match to the end of its list and apply --set to the copy |
| `--remove` | delete each match from its list |
| `--dry-run` | show the changes, write nothing |
| `--in-place` | write a file on disk back to itself |
| `--force` | edit even when the file does not survive a decode and encode unchanged |
| `--project` | mod project to write into (its copy of the file is used when it has one) |
| `--option` | with --project: which option (default: the first) |
| `--out` | folder to write into instead |
| `--limit` | most matches to print |

Example: `mhforge edit GameDesign/Common/Item/ItemData.user --where _ItemId=ITEM_0001 --set _SellPrice=100 --project .`

## find

From a name to its files: armor sets, weapons, monsters, characters and items, with the models that show them.

```
mhforge find [-h] [--game GAME] [--game-dir GAME_DIR] [--kind {armor,weapon,monster,character,item}] [--limit LIMIT] words [words ...]
```

| Argument | Meaning |
|---|---|
| `words` | part of the English name, or an id such as EM0002 or ch03_034 |
| `--kind` | only this kind One of: armor, weapon, monster, character, item. |
| `--limit` | most results to print |

Example: `mhforge find Alma --kind character`

## text

Search the game's text: names of items, monsters, skills, armor, with the GUID the data files use for them.

```
mhforge text [-h] [--game GAME] [--game-dir GAME_DIR] [--limit LIMIT] words [words ...]
```

| Argument | Meaning |
|---|---|
| `words` | words the text or its entry name must hold |
| `--limit` | most results to print |

Example: `mhforge text Mega Potion`

## types

The game's classes and enums: fields, parents, values, and methods to hook.

```
mhforge types [-h] [--game GAME] [--game-dir GAME_DIR] [--find FIND] [--method METHOD] [--filter FILTER] [--limit LIMIT] [name]
```

| Argument | Meaning |
|---|---|
| `name` | full name, e.g. app.HunterCharacter or app.ItemDef.ID |
| `--find` | list class and enum names containing this |
| `--method` | search method names in every class (a name or --find narrows the classes) |
| `--filter` | only members whose name contains this |
| `--limit` | most entries to print per list |

Example: `mhforge types app.HunterCharacter`

## mesh

Models through a headless Blender: import a .mesh (with materials and textures), look at it, run a script on it, export it.

```
mhforge mesh [-h] [--game GAME] [--game-dir GAME_DIR] [--out OUT] [--script SCRIPT] [--args [ARGS ...]] [--path PATH] [--project PROJECT] [--option OPTION] [--physics [{with,only}]] [--material MDF2] [--collection COLLECTION] [--first-lod] [--no-textures] [--views VIEWS] [--size SIZE] [--timeout TIMEOUT] {info,import,preview,run,export} source
```

| Argument | Meaning |
|---|---|
| `action` | what to do One of: info, import, preview, run, export. |
| `source` | a .mesh file, a .mesh path in the game, or a .blend |
| `--out` | import, run: .blend, .glb or .fbx; preview: .png; export: a .mesh.<version> file |
| `--script` | run (import and export accept it too): a Blender Python script; it finds the scene open |
| `--args` | arguments for the script (sys.argv[1:]) |
| `--path` | export: the in-game file it replaces |
| `--project` | mod project: its files are preferred when reading, and export writes into it |
| `--option` | with --project: which option (default: the first) |
| `--physics` | take the model's .chain2 and .clsp along (import, info, export); export --physics only writes just those One of: with, only. |
| `--material` | use this material file instead of the one beside the mesh |
| `--collection` | export: the mesh collection, when the .blend holds several |
| `--first-lod` | export: only the most detailed level |
| `--no-textures` | skip decoding textures (faster) |
| `--views` | preview: camera angles in degrees; 0 is the front |
| `--size` | preview: pixels per view |
| `--timeout` | seconds before Blender is stopped |

Example: `mhforge mesh preview Art/Model/Character/ch03/034/001/2/ch03_034_0012.mesh --out look.png`

## live

The running game: start it, run Lua inside it and read the result, take a picture of it, list its methods, close it again.

```
mhforge live [-h] [--game GAME] [--game-dir GAME_DIR] [--code CODE] [--depth DEPTH] [--timeout TIMEOUT] [--max-chars MAX_CHARS] [--project PROJECT] [--option OPTION] [--force] [--no-launch] [--out OUT] [--size SIZE] [--keep-game] {start,status,run,shot,check,dump,stop} [file]
```

| Argument | Meaning |
|---|---|
| `action` | start: place the bridge script and launch; run: Lua in, values out; shot: a picture of the game window; check: load the project's models in the engine; dump: index every method (once per game update); stop: remove the bridge, close the game if start launched it One of: start, status, run, shot, check, dump, stop. |
| `file` | run: a .lua file |
| `--code` | run: Lua text; what it returns is the result. show(object, depth) and signature(method) help; coroutine.yield() waits a frame |
| `--depth` | run: how many levels of an object's fields to return |
| `--timeout` | seconds to wait (start 300, run 30, dump 600) |
| `--max-chars` | run: longest result to print |
| `--project` | start: place this mod project's files loose for the session; stop takes them out again |
| `--option` | start: which option of the project |
| `--force` | start: move files that are already there aside for the session |
| `--no-launch` | start: only place the bridge |
| `--out` | shot: the .png to write (default: game.png) |
| `--size` | shot: widest picture in pixels |
| `--keep-game` | stop: leave the game running |

Example: `mhforge live run --code "return sdk.get_managed_singleton('app.PlayerManager')"`

## verify

The forge's own gate: data, version mirrors, command reference, every preset scaffolded and packaged twice, tests.

```
mhforge verify [-h] [--game GAME] [--game-dir GAME_DIR] [--quick]
```

| Argument | Meaning |
|---|---|
| `--quick` | skip the test suite and the real-install checks |

Example: `mhforge verify --quick`
