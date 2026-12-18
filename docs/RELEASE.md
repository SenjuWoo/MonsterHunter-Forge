# Release

The one release path. Asset format: a source zip of the runtime payload plus `SHA256SUMS`, built by
`tools/build_release.py`. The checkout is the install (standard library, no venv), so the zip is the same tree a
user would clone, minus maintainer records (`STATE.md`, `PLAN.md`, `QUALITY.md`, `WORKSPACE_OWNERSHIP.md`,
`.github/`). No wheel: `data/`, `templates/`, the skill and the launchers live beside `src/`, not inside the
package.

1. Version. Raise `__version__` in `src/mhforge/__init__.py` (patch for fixes, minor when behaviour or the
   CLI contract changes) and mirror it in `pyproject.toml`, `STATE.md` (`Current version: X.Y.Z`) and a new top
   entry in `CHANGELOG.md`, headed exactly `## X.Y.Z - YYYY-MM-DD`; the builder takes the release notes from
   that entry. Never bump by repo-wide replace.
2. Gate: `mhforge verify` exits 0 (`python -I tools/gen_docs.py` first if the CLI changed). Re-assess
   `QUALITY.md` against the commit you will tag.
3. Commit, push `main`, wait for `ci` and CodeQL to pass on that exact SHA, and check open alerts
   (`gh api repos/SenjuWoo/MonsterHunter-Forge/code-scanning/alerts?state=open`, the same for
   `dependabot/alerts` and `secret-scanning/alerts`).
4. Tag that SHA `vX.Y.Z` and push the tag. Never move a published tag.
5. Build from the clean tree: `python -I tools/build_release.py` writes `dist/monsterhunter-forge-X.Y.Z.zip`,
   `dist/SHA256SUMS` and `dist/RELEASE-NOTES.md`.
6. Publish: `gh release create vX.Y.Z dist/monsterhunter-forge-X.Y.Z.zip dist/SHA256SUMS --title "Monster Hunter Forge X.Y.Z" --notes-file dist/RELEASE-NOTES.md`.
   Download both assets back (`gh release download vX.Y.Z -D <empty temp folder>`) and check the zip against
   `SHA256SUMS`. Never `--clobber` a published asset; a mistake gets a new patch version.
7. Install on this PC: `powershell -NoProfile -ExecutionPolicy Bypass -File Install.ps1 -SkipTests` from the checkout (skill copies and
   PATH), then `mhforge doctor`: `groups.skills.ok` is true (installed skill matches source by content hash) and
   `mhforge --version` prints X.Y.Z.
8. Record the release in `STATE.md` (last known-good: version, tag SHA, asset sha256) and keep `dist/` to the
   newest build plus one rollback.
