# Plan

Pending and active rows only. Finished work leaves at release: CHANGELOG.md and `git log` are the archive
(the 0.1.0 plan T1-T13 is in the history before 0.2.0).

| ID | Task | Status | Blocked on | Verify |
|---|---|---|---|---|
| P2 | Measure the Rise and World profiles and lift them from `unverified` | pending | an install of either game | `tests/test_real.py` style checks against that install; facts re-tiered in `data/facts.json` |
| P3 | Judge an edited physics chain in motion | pending | a play session wearing the edited armor (Hope body, `mesh export --physics only`) | the difference between two damping values is visible in game; fact `physics-chains` updated |
