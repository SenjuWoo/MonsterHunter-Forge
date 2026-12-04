# Decisions

| # | Decision | Why |
|---|---|---|
| 1 | Standard library Python, checkout is the install | Runs on any agent host with Python; nothing to download or pin |
| 2 | Wilds first; Rise and World as `unverified` profiles | Only Wilds is installed to measure against. The profile table keeps the others one data edit away |
| 3 | Facts, presets, routes, tools and API names are data with provenance | A game patch or a correction is a JSON edit, visible in review, checked by `verify` |
| 4 | Evidence tiers on every fact (measured, observed, source, unverified) | An agent must know what it can rely on |
| 5 | Mod projects live outside the forge, each its own Git repository | The forge stays a tool; a mod has its own history and release |
| 6 | Option model mirrors how large mods ship: one folder and one `modinfo.ini` per selectable option, add-ons via `AddonFor`, grouping via `NameAsBundle` | Matches what the mod manager shows; counted across installed bundles |
| 7 | The forge writes mod paks (v4.0, stored) and reads only the header of the game's encrypted paks | Proven byte-identical on real mod paks; decrypting game paks is another tool's job |
| 8 | No texture conversion, mesh editing or RSZ editing inside the forge | Mature tools exist; the forge routes to them and checks their output. Texture payloads can be compressed, so the forge reads headers only |
| 9 | Lint warns and never fails a build on API names | The API table is a snapshot; a newer REFramework must not be blocked. Syntax errors do fail |
| 10 | Only `install` writes to the game folder, with a receipt; natives and paks go through the mod manager | Clean removal; no fight with the manager's own bookkeeping |
| 11 | Uninstall removes only files whose hash still matches and folders the install created | Never deletes a user's edit or a shared folder |
| 12 | Adult presets are first-class and complete; the `adult` flag only tags page text | The brief: anything the user wants, with presets and options, nothing watered down |
| 13 | Adult presets refuse a child subject by name | The one content limit |
| 14 | Index cache under the user's home (`MHFORGE_HOME` overrides), not under app data | App-store-packaged hosts redirect app data, hiding the cache from other terminals |
| 15 | StyLua, when present, is the Lua parser | No Lua interpreter is needed; absent, the balance checker still runs |
| 16 | Route ties go to the more specific route (`priority`) | "topless armor" must reach the adult preset, "rathalos armor textures" the texture preset |
