# Contributing

Thanks for helping. The bar is simple: every change comes with evidence.

1. `python -I tests/run_tests.py` passes (offline, no game install needed).
2. `mhforge verify` passes.
3. A new or changed behaviour has a test in `tests/`.
4. If you changed a command or option: `python tools/gen_docs.py` and commit `docs/COMMANDS.md`.
5. If you changed a template: scaffold a project from it, run `mhforge verify`, and paste the result in the pull
   request. Facts about the game or REFramework go in `data/` with where you verified them (installed files, a live
   run, official docs). Facts read from the installed game beat documentation.
6. No machine paths, keys, Steam data or game files in the diff.
7. Version bump for a release: `src/mhforge/__init__.py` is the source of truth; `pyproject.toml`, the top
   `CHANGELOG.md` entry and `STATE.md` must match (the tests check).

## Game files

Never commit game files, third-party mod files or extracted assets. Tests use synthetic bytes.

Style: Python standard library only, type hints, JSON on stdout for every command, stable exit codes
(0 ok, 1 check failed, 2 usage, 3 environment). PowerShell and batch files use CRLF; everything else LF.
