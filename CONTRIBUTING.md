# Contributing

Thanks for helping. The bar is simple: every change comes with evidence.

1. `mhforge verify` passes. It is the one gate: data, version mirrors, command reference, every preset built
   twice, and the offline test suite (no game install needed). `mhforge verify --quick` skips the suite while
   you iterate; `python -I tests/run_tests.py` runs the suite alone.
2. A new or changed behaviour has a test in `tests/`.
3. If you changed a command or option: `python -I tools/gen_docs.py` and commit `docs/COMMANDS.md`.
4. If you changed a template: scaffold a project from it, run `mhforge verify`, and paste the result in the pull
   request. Facts about the game or REFramework go in `data/` with where you verified them (installed files, a live
   run, official docs). Facts read from the installed game beat documentation.
5. No machine paths, keys, Steam data or game files in the diff (`tests/test_repo.py` guards tracked text).
6. Releases follow `docs/RELEASE.md` (version files, CHANGELOG format, builder, install).

## Game files

Never commit game files, third-party mod files or extracted assets. Tests use synthetic bytes.

Style: Python standard library only, type hints, JSON on stdout for every command, stable exit codes
(0 ok, 1 check failed, 2 usage, 3 environment). PowerShell and batch files use CRLF; everything else LF.
