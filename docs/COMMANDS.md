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

External tools the routes use, what each is for and which are on this machine.

```
mhforge tools [-h] [--game GAME] [--game-dir GAME_DIR]
```

Example: `mhforge tools`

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

Deploy on request: --scripts copies reframework/ files into the game, --fluffy hands the zip to Fluffy Mod Manager.

```
mhforge install [-h] [--game GAME] [--game-dir GAME_DIR] [--scripts] [--fluffy] [--option OPTION] [--force] project
```

| Argument | Meaning |
|---|---|
| `project` | project folder |
| `--scripts` | copy the option's reframework/ files into <game>/reframework |
| `--fluffy` | copy the built zip into Fluffy Mod Manager's Mods folder |
| `--option` | which option (needed when the project has several) |
| `--force` | overwrite a file the forge did not install (it is backed up) |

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
mhforge conflicts [-h] [--game GAME] [--game-dir GAME_DIR] [--limit LIMIT] [--full]
```

| Argument | Meaning |
|---|---|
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

## verify

The forge's own gate: data, version mirrors, command reference, every preset scaffolded and packaged twice, tests.

```
mhforge verify [-h] [--game GAME] [--game-dir GAME_DIR] [--quick]
```

| Argument | Meaning |
|---|---|
| `--quick` | skip the test suite and the real-install checks |

Example: `mhforge verify --quick`
