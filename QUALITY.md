# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 0.1.2
Commit: c99cc2da0687ed1c15d3bb4a780763c940b46867
Date: 2026-12-11
Assessor: the Hermes session that built 0.1.1 (meta/muse-ember-1.1 via OpenRouter), scored from runs and API read-backs it executed this session
Verdict: solid
Bar: this forge's own v0.1.0 release — tagged at e2b59f9, wheel and sdist published, CI green on that SHA

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | cmd: `python -I tests/run_tests.py` 62 tests OK, including the rewritten capabilities contract (default listing carries no example; `--examples` and single-command description do); cmd: GitHub check-runs on ccc3a6f all success (windows py3.12 + py3.14, Analyze python/actions) |
| Output quality (look, feel, sound, craft against the bar) | 4 | cmd: CI `mhforge verify` gate success on ccc3a6f; run: `python -I tools/gen_docs.py` regenerated docs/COMMANDS.md from the parser and the diff is the capabilities help/flag lines only |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: 62-test offline suite green, including usage-error JSON contracts; cmd: gh api open alerts on the repo — dependabot 0, code-scanning 0, secret-scanning 0 |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: CI `verify` gate success on the exact SHA; the 0.1.1 diff is one conditional in cmd_capabilities plus the --examples flag, EXAMPLES table retained for docgen and single-command descriptions |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: check-runs on ccc3a6f 5/5 success; packaging is the unchanged pyproject that produced v0.1.0's published wheel and sdist. This version's own artifacts are built and download-verified after this assessment (see Weakest points) |
| Evidence (what was really run or seen, not assumed) | 4 | run: full offline suite, gen_docs regeneration, exact-SHA GitHub check-runs and alert counts all executed or read this session; in-game behavior not exercised (see below) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- 0.1.1's wheel/sdist are not yet built or download-verified at assessment time (this file is what the release gate required before tagging), so packaging evidence for this version is inherited from 0.1.0's proven build, not yet from 0.1.1 artifacts.
- No asset mod produced by this forge has been seen in game yet (STATE.md says so plainly); every score above rests on offline gates and CI.
- An agent that previously read worked examples out of the default `capabilities` listing must now pass `--examples`; intentional (context rot), documented in the skill, but noticeable.

## Not checked
- In-game behavior of any forge-produced mod: the game-side crash note in STATE.md (REFramework vs the updated game) is still open, and no asset mod has been seen in game.
- Whether a cold small model still discovers the forge as well with examples gated: the contract test proves the flag works, not that discovery quality is unchanged.

## Next to raise the score
- Build one asset mod (texture or armor preset) and see it in game — STATE.md's own next step — then re-assess with runtime evidence.
