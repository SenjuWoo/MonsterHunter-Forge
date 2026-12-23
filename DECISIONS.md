# Decisions

| # | Decision | Why |
|---|---|---|
| 1 | Standard library Python, checkout is the install | Runs on any agent host with Python; the forge itself needs no download |
| 2 | Wilds first; Rise and World as `unverified` profiles | Only Wilds is installed to measure against. The profile table keeps the others one data edit away |
| 3 | Facts, presets, routes, tools and API names are data with provenance | A game patch or a correction is a JSON edit, visible in review, checked by `verify` |
| 4 | Evidence tiers on every fact (measured, observed, source, unverified) | An agent must know what it can rely on |
| 5 | Mod projects live outside the forge, each its own Git repository | The forge stays a tool; a mod has its own history and release |
| 6 | Option model mirrors how large mods ship: one folder and one `modinfo.ini` per selectable option, add-ons via `AddonFor`, grouping via `NameAsBundle` | Matches what the mod manager shows; counted across installed bundles |
| 7 | The forge writes mod paks (v4.0, stored) and reads the game's own paks, encrypted tables and chunks included | Every kind of mod starts from an original file; finding and extracting it by name must not need a separate program (replaces the 0.1.0 choice to leave it out) |
| 8 | Data, text, material and texture files are read and written by the forge; meshes and physics chains go through a headless Blender with RE Mesh Editor and RE Chain Editor | The formats are small and checkable byte for byte. Mesh import and export is a mature add-on's work, and the result can be edited by hand too (replaces the 0.1.0 choice to route all of it out) |
| 9 | Lint warns and never fails a build on API names | The API table is a snapshot; a newer REFramework must not be blocked. Syntax errors do fail |
| 10 | Only `install` and `live` write to the game folder, with a receipt written before each file; packaged mods go through the mod manager | Clean removal even after a crash; no fight with the manager's own bookkeeping. A live session has a receipt of its own, so ending it leaves installed mods as they were |
| 11 | Uninstall removes only files whose hash still matches and folders the install created | Never deletes a user's edit or a shared folder |
| 12 | Adult presets are first-class and complete; the `adult` flag only tags page text | The brief: anything the user wants, with presets and options, nothing watered down |
| 13 | Adult presets refuse a child subject by name | The one content limit |
| 14 | Index cache under the user's home (`MHFORGE_HOME` overrides), not under app data | App-store-packaged hosts redirect app data, hiding the cache from other terminals |
| 15 | StyLua, when present, is the Lua parser | No Lua interpreter is needed; absent, the balance checker still runs |
| 16 | Route ties go to the more specific route (`priority`) | "topless armor" must reach the adult preset, "rathalos armor textures" the texture preset |
| 17 | An edit is refused when the file does not decode and encode back byte for byte (`--force` overrides) | A silent loss in a table shows up in game hours later |
| 18 | Downloads are pinned to a version and a hash, run only on `mhforge tools --install`, and land in `.mhforge/tools` | The user sees what is fetched; a changed upstream file fails instead of installing |
| 19 | A file already in the way is renamed aside and renamed back, never copied over | Mod managers deploy links: writing through one would change the manager's own copy |
| 20 | The live link is a Lua script and JSON files under `reframework/data/mhforge` | Needs nothing but REFramework, leaves no open port, and is gone after `live stop` |
| 21 | `live check` puts the project's model on an object already on screen instead of creating one | A new object with a mesh component never became ready in tests, even with the game's own mesh |
| 22 | The version suffix the newest game pak uses is the current one | After a format change the paks hold both `.chain2.13` and `.chain2.14`; the highest number is not always the live one (shader files went back) |
| 23 | `live shot` asks Windows for the game window's own picture | Works while other windows cover the game, and nothing else on the screen is read |
