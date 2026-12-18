# Plan

Pending and active rows only. Finished work leaves at release: CHANGELOG.md and `git log` are the archive
(the 0.1.0 plan T1-T13 is in the history before 0.2.0).

| ID | Task | Status | Blocked on | Verify |
|---|---|---|---|---|
| P1 | Take one asset mod (texture or armor preset) to the "seen in game" tier | blocked | REFramework nightly that survives the game build of 2026-12-03 (crash about 70 s in with 01466; 01474, which carries the #1916 Wilds crash fix from 01473, is the next to try) | `mhforge doctor` with no crash warning after a session; mod visible in game; `mhforge log` clean |
| P2 | Measure the Rise and World profiles and lift them from `unverified` | pending | an install of either game | `tests/test_real.py` style checks against that install; facts re-tiered in `data/facts.json` |
| P3 | Generated Lua header comment shows `"` and `\` in a name, author or type escaped (the code is correct) | pending | - | a test scaffolding a name with `"` reads it unescaped in the header comment; `mhforge verify` |
| P4 | Install docs (`README.md`, `docs/RELEASE.md` step 7) run `Install.ps1` without `-ExecutionPolicy Bypass`; on a PC whose policy blocks unsigned scripts it fails (seen on the maintainer PC at 0.2.1) | pending | next shipped change | the documented install command runs on a Restricted-policy PC; `mhforge doctor` exit 0 |
