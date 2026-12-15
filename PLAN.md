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

## v1.9.0 (audit 2026-12-15, v1.8.2 @ e4b7bd7, game build 1.1.4190311)

| ID | Task | Status | Verify | Evidence |
|---|---|---|---|---|
| R1 | Phys readback composes `set` ops over `add_chain` params (build stopped PHYS_READBACK_FAILED on a legitimate edit; fix text no longer sends users to `phys reset`) | complete | cmd:python tools/verify.py --quick | tests test_set_after_add_chain_verifies_the_composed_value, test_set_after_add_chain_builds (see VALIDATION v1.9.0) |
| R2 | `rebase` drops gone unedited packages (lock packages + texture/material/physics records, warning, `dropped_unedited`); gone edited ones keep REBASE_PACKAGE_GONE | complete | cmd:python tools/verify.py --quick | tests test_rebase_drops_gone_unedited_package, test_rebase_refuses_gone_edited_package |
| R3 | Records to current truth: PLAN live rows, STATE, QUALITY | complete | file: this file, STATE.md, QUALITY.md | quality_record.py check |
| R4 | Agent contract: brief `capabilities` + `--full`, bounded listings (`facts`, `mods list`, `conflicts`, `clean`), usage envelope `error`/`fix`/`next`, `phys presets` without a project, doctor skill drift by content hash + vanished config paths, one contract home (AGENTS.md, CLAUDE.md = `@AGENTS.md`) | complete | cmd:python tools/verify.py | tests test_default_listings_stay_under_the_ceiling, test_usage_error_envelope_names_the_next_command, test_listings_stay_under_the_ceiling, test_installed_skill_drift_by_content_hash, test_agent_contract_has_one_home |
| R6 | Field lessons into knowledge/skill: closest-triangle cloth weights, physics-only loop, isolate the winner, hash sweep, PowerShell 5.1 note; owner verdict on Tinsel Tail Acorn verbatim (VALIDATION, QUALITY) | complete | file: knowledge/quality.md, SKILL.md, VALIDATION.md | lesson.py done for both inbox files |
| R7 | `conflicts` and V-CONFLICT name a `predicted_winner` per package (later-sorted path, labelled assumption A3) and warn when ours is predicted to lose | complete | cmd:python tools/verify.py --quick | tests test_conflicts_name_the_predicted_winner, test_scan_flags_and_conflicts; live `conflicts --mine` on forge-v1-test |
| R8 | Public test carried a private account literal; extra private tokens now come from `MRFORGE_PRIVATE_TOKENS` | complete | cmd:git grep -i for the old literal (none) | test_no_machine_paths_in_tracked_files |
| R9 | Warn-only outlier check on `phys add-chain`/`set` (Radius > 6, Stiffness < 0.02, GravityScale/DummyBoneLength 0 on an added chain) | complete | cmd:python tools/verify.py --quick | test_outlier_warnings |
| R10 | `clean` lists Unreal cook output (Saved/Cooked, MaterialStats*, older logs), reports the plugin cache size only; `build_release.py` keeps the current zip plus one rollback | complete | cmd:python tools/verify.py --quick | test_unreal_cook_output_listed_plugin_cache_kept, test_release_keeps_current_and_one_rollback_zip |
| R5 | Release v1.9.0 by the documented path (AGENTS.md, Developing the forge): push, CI + CodeQL green on the SHA, alerts, tag, `tools/build_release.py`, all four assets, hash check, `Install.ps1 -Skills`, doctor `skill_copies` ok | pending | cmd:gh release view v1.9.0 | - |

## Open

| ID | Task | Status | Verify | Evidence |
|---|---|---|---|---|
| A3 | Prove or refute "the later-sorted `~mods` folder wins" (the `predicted_winner` basis): owner deploys a mod that overlaps an installed one and looks in game; first candidate: the Tinsel Tail Acorn isolation test (move AAA-Universal Jiggle Physics and AFG-FemaleJiggle out of `~mods`, relaunch, screenshot side/3-4/lobby) | owner | user: in-game look, `mrforge check-load --confirm` | - |
| O1 | `mrforge clean --apply` on this PC (report 2026-12-15: 54+ items, old builds 4042190/4066382, exited-process files, unpinned repak-gui, Unreal cook output) | owner | cmd:mrforge clean | - |
| O2 | Old lesson/eval projects under `projects/` (donoreval, lesson-1032304, lesson-mesh-1032304, forge-v1-test; ~625 MB): keep or delete | owner | - | - |
| L1 | Look in game at a mod built on build 4190311 (nothing built on the current build has been seen) | owner | user: check-load --confirm | - |
| F1 | Cooked meshes have LOD0 only (vanilla 4): LOD import or generation | idea | - | - |
| F2 | Animation route (per-skin lobby/MVP animations) | idea | - | - |
| F3 | Galacta authoring (`GAL_ModSkinConfig`/`GAL_ModVFXConfig` from `build`) | idea | - | - |
| F4 | Wwise metadata-FX stride (6 bytes) in the bank parent parser: verify on a bank that has metadata FX | idea | - | - |
| F5 | Unreal-side failure paths (fatal skeleton rename) exercised beyond the `selftest mesh --lobby` success path | idea | - | - |
| F6 | Release ZIP without `docs/presentation/*.png` (README-only, ~700 KB of 1.8 MB) | idea | - | - |
