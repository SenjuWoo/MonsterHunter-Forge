# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 0.2.2
Commit: b911218
Date: 2026-12-18
Assessor: claude-opus-5-5; 0.2.2 fixes the documented install command (`-ExecutionPolicy Bypass`) and the doctor skill fix string: `mhforge verify` exit 0 on b911218 (all 7 checks, 26 combinations, suite OK); the old README and RELEASE commands reproduced "running scripts is disabled" on this PC (effective policy Restricted), the new one ran with the policy left Restricted; the 0.2.1 scores carry over
Verdict: solid
Bar: this forge's own v0.1.2 release (tag at 8b1e9ae, CI and CodeQL green on that SHA, source zip published)

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | cmd: `mhforge verify` exit 0, all 7 checks ok, 26 preset/option combinations scaffolded, validated and packaged twice; the offline suite inside it passes (count: see the verify output) |
| Output quality (look, feel, sound, craft against the bar) | 4 | run: piped output is one compact JSON line; default `capabilities`, `facts`, `presets`, `tools`, `plan`, `ref`, `ids`, `conflicts`, `doctor` measured under 8 KB on this PC and held there by a test on a synthetic 60-mod index; `<command> --help` answers in JSON for every command (tested) |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: usage errors from a real process exit 2 with empty stderr and `error`/`fix`/`next` (tested); a test file planted with a failing assert made `mhforge verify` exit 1 with the failure named; gh api open alerts dependabot 0, code-scanning 0, secret-scanning 0 |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: `verify` command-reference and version-mirror checks ok; the agent contract has one home (AGENTS.md), the duplicated block is gone from the skill; the release builder is standard library only |
| Install, docs and packaging (a stranger can use it) | 4 | run: the README command `powershell -NoProfile -ExecutionPolicy Bypass -File .\MonsterHunter-Forge\Install.ps1` ran under a Restricted policy where the 0.2.1 form failed; `Install.ps1 -SkipTests` exit 0, then `mhforge doctor` by name from another folder exit 0 with `skills.ok` true (both installed copies match source by content hash); `tools/build_release.py` builds the same zip twice, ships every documented runtime file including `forge_mcp.py` and no maintainer records (tested) |
| Evidence (what was really run or seen, not assumed) | 4 | run: every line above was executed on this tree; release `v0.2.0` at e9786e0: ci (Windows, py3.12 and py3.14) and CodeQL (actions, python) green on that SHA, asset downloaded back and matched `SHA256SUMS`, a local rebuild gives the same sha256; in-game behaviour was not run (see below) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No asset mod produced by this forge has been seen in game; every score rests on offline gates and the local install (PLAN P1, blocked on REFramework).
- `ref` default limit dropped from 40 to 25 and `facts` without words now lists one line per fact: an agent that relied on the old shapes must pass `--full` or words.

## Not checked
- In-game behaviour of any forge-produced mod: the game crashes on its own with the current REFramework nightly.
- Rise and World profiles (no install to measure).

## Next to raise the score
- Build one asset mod and see it in game (PLAN P1, once a REFramework nightly survives the current game build).
