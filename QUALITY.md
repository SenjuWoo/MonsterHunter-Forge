# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 0.4.1
Commit: eee3d3f4d6e2
Date: 2026-12-25
Assessor: claude-opus-5-6; 0.4.1 changes how `mhforge tools` finds one viewer (REE Pak Tool 0.7.1), checked with its real download list, the suite and an independent reviewer; the game was not started again
Verdict: solid
Bar: this forge's own v0.3.0 release; for each format, the community tool that handles it

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | run: in the live game an edited item price and name read back, a script ran, an exported model with edited material and texture was taken by the engine, a painted texture was seen on screen (`mhforge live shot`); the documented data, texture, model and physics steps were run as written |
| Output quality (look, feel, sound, craft against the bar) | 4 | compare: 1500 of 1500 user files, 1323 of 1323 text files, 2500 of 2500 materials byte for byte, 677 of 677 textures pixel for pixel against the game's own files; model export and re-import equal in triangles, meshes and bones |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | run: linked files of a mod manager stay untouched under `--force`, an interrupted install is undone, files edited after an install or during a live session are kept (tests); the game folder was the same before and after four live sessions; an independent review found 15 defects, 3 of them serious, all fixed and tested; a wrong download hash installs nothing |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: `mhforge verify` data, template, mirror and command-reference checks; facts re-measured on the installed build, one wrong suffix (jcns) found and corrected |
| Install, docs and packaging (a stranger can use it) | 4 | run: every command block of the playbook's data, texture, model and physics sections; the suite on Python 3.12 and 3.14 |
| Evidence (what was really run or seen, not assumed) | 4 | run: every line above was executed on 0.4.0; for 0.4.1 `mhforge verify` passed on the final tree |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Physics chains are proven by read-back, not by watching them move.
- Models are proven loaded by the engine at the title screen, not worn in play.
- Routing is by keywords; an unusual phrasing still falls to the free route (which says so).

## Not checked
- An edited armor or body in motion on the player's own hunter.
- Rise and World profiles (no install to measure).
- Tool downloads on a machine other than the maintainer's.

## Next to raise the score
- Play one session with an edited armor and its physics (PLAN P3).
