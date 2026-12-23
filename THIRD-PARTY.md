# Third-party notices

This repository bundles no third-party code or binaries. It is Python standard library only.

`mhforge tools --install` can fetch external tools and data files from their projects' own pages; `data/tools.json`
names each one with its version, address, hash and licence. They are kept in the user's home folder, keep their own
licences and are never redistributed here. StyLua is used only when it is found on PATH.

File-format knowledge was checked against these open-source projects and then measured on the game's own files:

| Project | Licence | Used for |
|---|---|---|
| [ree-pak-rs](https://github.com/eigeen/ree-pak-rs) | MIT | pak headers, encrypted entry tables, chunk tables |
| [REasy](https://github.com/seifhassine/REasy) | MIT | data (RSZ) and material layouts; the class layouts and path list it publishes are fetched as data |
| [REMSG_Converter](https://github.com/dtlnor/REMSG_Converter) | MIT | text file layout |
| [REE-Lib-Resources](https://github.com/kagenocookie/REE-Lib-Resources) | MIT | enum names, fetched as data |
| [RE Mesh Editor](https://github.com/NSACloud/RE-Mesh-Editor) | GPL-3.0 | mesh import and export inside Blender; the GDeflate library it ships packs textures |
| [REFramework](https://github.com/praydog/REFramework), [reframework-d2d](https://github.com/cursey/reframework-d2d) | MIT | names registered for Lua, listed in `data/lua-api.json` |

The code here was written for this forge; none was copied.
