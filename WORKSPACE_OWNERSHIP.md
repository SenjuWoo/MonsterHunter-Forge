# Workspace ownership

- Project root: `.` (this file's directory; one owner shared by every agent).
- Active source: `.` (version in `src/mhforge/__init__.py`; state in STATE.md).
- Versioning: one source tree under Git at the project root, a tag per release (local Git works offline; GitHub only when publication is asked for). No version-copy folders; a project already in snapshot folders keeps only its active and previous folder.
- Repository: local Git on `main`, no remote yet.
- Publication intent: local/private by default. A build or release candidate is not permission to publish.
- Explicit GitHub publication: public and MIT for original work by default, subject to rights/platform terms; preserve existing licences. Generic publication uses the appropriate destination (Nexus for Skyrim); do not create duplicate source hosting for mods needing no compilation.
- Existing-repository maintenance: preserve its remote/visibility and follow the requested update, documentation, push and release scope.
- Read-only inputs: the game install, mod-manager staging and mod archives, supplied references. Mod projects made with the forge live outside this tree.
- Release staging: separate runtime payload from source, ownership notes, STATE/PLAN/validation, changelogs, logs and backups. Keep required licences.
- Recovery: read STATE.md and version/build/run metadata before continuing; keep one last known-good artifact (the previous release) and prune older release archives, snapshots and backups (bundle `TOOLS/prune_backups.py`).

