# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 0.3.0
Commit: 3d57e13d62a0
Date: 2026-12-22
Assessor: claude-opus-5-6
Verdict: solid
Bar: this forge's own v0.2.2 release

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | cmd: `mhforge verify` exit 0, all 7 checks ok, 26 preset/option combinations scaffolded, validated and packaged twice; run: a scratch overlay mod with a quoted name went from `plan` to a built zip |
| Output quality (look, feel, sound, craft against the bar) | 4 | compare: 39 everyday requests before and after 0.3.0: 15 that fell to the free route or a less fitting preset now reach a better one (20 requests are pinned by a test); `mhforge api` answers from REFramework's source under 8 KB |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | compare: the 0.2.2 lint list against REFramework at d8f215ac: 12 imgui calls it accepted do not exist, 70+ real ones were missing; now generated from that source and tested; usage errors stay one JSON envelope with exit 2 (tested) |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: `verify` data, template, mirror and command-reference checks ok; three tests that ran the gate's own checks a second time are gone |
| Install, docs and packaging (a stranger can use it) | 4 | run (0.2.2): the README install command under a Restricted policy, `Install.ps1` and doctor; run (0.3.0): the release-archive test builds the zip twice with one hash and finds every documented file |
| Evidence (what was really run or seen, not assumed) | 4 | run: every line above was executed; in-game behaviour was not (see below) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No asset mod produced by this forge has been seen in game; every score rests on offline gates and the local install (PLAN P1, blocked on REFramework).
- Routing is by keywords; an unusual phrasing still falls to the free route (which says so).

## Not checked
- In-game behaviour of any forge-produced mod: the game crashes on its own with the current REFramework nightly.
- Rise and World profiles (no install to measure).

## Next to raise the score
- Build one asset mod and see it in game (PLAN P1, once a REFramework nightly survives the current game build).
