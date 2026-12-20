# PLAN - MarvelRivals-Forge

Open and active work only. Finished rows leave at the release that ships them; CHANGELOG.md and git are the
archive, older tables and planning notes are in `docs/PLAN-HISTORY.md`, decisions in `DECISIONS.md`.

Rules
- One row at a time, in order. A row is `complete` only when its Verify passed and Evidence records
  `cmd:<command> @ <sha> exit=<n>` (or `seen:`/`user:` for an in-game look). Update `STATE.md` NEXT ACTION after it.
- Every fix starts with a failing test; `python tools/verify.py --quick` stays green and offline.
- Game folder, `~mods`, mod-manager staging and adopted tool copies are read-only; the only game write is
  `mrforge deploy`. Never commit game files or anything extracted from them. Public files carry no machine paths or
  personal names (`LOCAL.md` is private).
- Status: `pending`, `active`, `complete`, `owner` (needs the owner: an in-game look or a decision), `idea`.

v1.9.0 (rows R1-R10) shipped at f468bfc; its table is in `docs/PLAN-HISTORY.md`. v1.10.0 (rows S1-S11, the
lessons round) shipped at 3a5ec3b: cmd:python tools/verify.py --live @ 3a5ec3b exit=0, CI + CodeQL green on
3a5ec3b; the rows are in the 1.10.0 CHANGELOG entry and VALIDATION.md.

## Open

| ID | Task | Status | Verify | Evidence |
|---|---|---|---|---|
| A3 | Prove or refute "the later-sorted `~mods` folder wins" (the `predicted_winner` basis): owner deploys a mod that overlaps an installed one and looks in game; first candidate: the 1032304 field mod isolation test (move the two rival jiggle-physics mods out of `~mods`, relaunch, screenshot side/3-4/lobby) | owner | user: in-game look, `mrforge check-load --confirm` | - |
| O1 | `mrforge clean --apply` on this PC (report 2026-12-15: 54+ items, old builds 4042190/4066382, exited-process files, unpinned repak-gui, Unreal cook output) | owner | cmd:mrforge clean | - |
| O2 | Old lesson/eval projects under `projects/` (donoreval, lesson-1032304, lesson-mesh-1032304, forge-v1-test; ~625 MB): keep or delete | owner | - | - |
| L1 | Look in game at a mod built on the current build 4228930 (nothing built on it has been seen) | owner | user: check-load --confirm | - |
| F1 | Cooked meshes have LOD0 only (vanilla 4): LOD import or generation | idea | - | - |
| F2 | Animation route (per-skin lobby/MVP animations) | idea | - | - |
| F3 | Galacta authoring (`GAL_ModSkinConfig`/`GAL_ModVFXConfig` from `build`) | idea | - | - |
| F4 | Wwise metadata-FX stride (6 bytes) in the bank parent parser: verify on a bank that has metadata FX | idea | - | - |
| F5 | Unreal-side failure paths (fatal skeleton rename) exercised beyond the `selftest mesh --lobby` success path | idea | - | - |
| F6 | Release ZIP without `docs/presentation/*.png` (README-only, ~700 KB of 1.8 MB) | idea | - | - |
