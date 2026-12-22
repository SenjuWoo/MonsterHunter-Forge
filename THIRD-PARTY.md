# Third-party notices

This repository bundles no third-party code or binaries. It is Python standard library only.

External tools that `mhforge` can call when they are present are listed by `mhforge tools` (`data/tools.json`); each
keeps its own licence and is never redistributed here. StyLua is used only when it is found on PATH.

File-format knowledge was cross-checked against the open-source ree-pak-rs project (MIT,
https://github.com/eigeen/ree-pak-rs) and the REFramework documentation (https://cursey.github.io/reframework-book/).
`data/lua-api.json` lists the names REFramework and reframework-d2d (both MIT) register for Lua, read from their
source. No code was copied.
