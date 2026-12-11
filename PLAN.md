# PLAN - MarvelRivals-Forge

Goal: a GitHub repository an agent can be pointed at to make Marvel Rivals skin mods with the fewest steps:
one CLI (`mrforge`), pinned tools fetched by one command, facts read from the installed game, and a
build -> validate -> package -> deploy loop that reports evidence per tier.

Planned 2026-11-15 against game build `1.1.4042190` (Season 11.0). The builder starts here; machine paths
are in `LOCAL.md` (private, git-ignored). Read `WORKSPACE_OWNERSHIP.md`, `STATE.md`, this file, then `LOCAL.md`.

Rules for the builder
- One task at a time, in order. A task is done only when its Verify passes; write the result in Evidence and
  set Status to `done` (or `blocked: <exact reason>`). Update `STATE.md` NEXT ACTION after each task.
- Every fix starts with a failing test. `python tests/run_tests.py` stays green and offline.
- Game folder, `~mods`, mod-manager staging and the third-party tool collection are read-only. The only game
  write is `mrforge deploy` into its own `*-mrforge-*` folder.
- Never commit game files or anything extracted from them. Test fixtures are synthetic.
- Read tool behaviour from the tool (`--help`, real output) before coding against it. "Verified ground truth"
  below was observed on this machine; anything under "Assumptions" was not.
- No AI attribution in commits, docs or releases. Public files carry no machine paths or personal names.
- "live" in a Verify column means: run on this PC against the installed game and tools.

## Tasks

Completed tables T01-T52 (v0.1.0 - v1.4.0): `docs/PLAN-HISTORY.md`. Status is `pending` or `complete`; a task is
complete only when its Verify passes and Evidence records `cmd:<command> @ <sha> exit=<n>`.

### v1.5.0 (upgrade audit 2026-12-03, game build 1.1.4159728)

Ranked by cost to the owner: broken or untrue, fragile, slow or wasteful, untidy. Findings with file:line and
command output: "Audit findings 2026-12-03" under Decisions.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| U01 | Game patched to 4159728: sync mapping, build index, selftests texture/physics/mesh --lobby, rebase + rebuild + validate the live test mod | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 9fd7c93 exit=0 (doctor 4159728, selftest texture 19.9 s, physics 18.5 s); selftest mesh --lobby 414 s pass and test mod rebase/build/validate all pass on the pre-commit tree (VALIDATION.md) |
| U02 | `doctor` reported ok/exit 0 with no mapping for the installed build (3 routes unavailable): any failed check now fails doctor with its fix | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U03 | A plain install (`pip install .`, `uv tool install`) shipped without the tool pins and the Unreal plugin: lock moved into the package, package-data covers `unreal/**`, state falls back to `~/MarvelRivalsForge` outside a checkout; CI installs plain | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U04 | Reviewer defects in mesh/uebuild/uepost/tex/mat/phys/snd/blender scripts (list under Decisions) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U05 | Log could not explain a failure (exit code only): CLI errors and failed tool output tails are logged | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U06 | Mapping download accepted truncated files and wrote in place: size checked against the depot listing, atomic write | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U07 | One gate with a `failures` list and a quick mode: `tools/verify.py` (tests in parallel, CLI contract, wheel contents, reproducible release, `--live`); CI runs it | complete | U03 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U08 | Fresh mods scan ran one tool process at a time (19.7 s for 261 containers): parallel | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U09 | `home()` created six folders on every call (each log line, each tool run) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U10 | Usage errors pointed at `--help` only: usage line and closest command in `fix` | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U11 | Dead code: `mods.scan(exclude_prefix)`, `project.env_project` | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U12 | pyproject: deprecated license table, unused `wheel` requirement; CI on Python 3.10 + 3.14 (3.13 was the newest tested, the machine runs 3.14) | complete | U03 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U13 | `uabs-companion.json` (bundle registration, forge standard) | complete | - | file:uabs-companion.json | file:uabs-companion.json @ 9fd7c93; accepted by the bundle companion_registry --verify (verifier) |
| U14 | Lessons inbox (2 files): radial warp already in knowledge; inflate failure report | complete | U04 | file:lesson-inbox/ | inbox (then named lessons/) held README.md only; both closed with lesson.py done |
| U15 | Docs in step: AGENTS, README, SKILL, STATE, VALIDATION, CHANGELOG 1.5.0; PLAN history moved to `docs/PLAN-HISTORY.md` (PLAN.md was 48 KB) | complete | U01-U14 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U16 | Workspace: 10 `artifacts/v*.snapshot.zip` + 2 version folders (prune report, apply after the owner agrees) | complete | - | file:artifacts/ | The bundle `prune_backups.py` report lists 0 items here (it does not match `v*.snapshot.zip`; lesson filed with the bundle). By hand: keep `MarvelRivals-Forge-1.5.1.zip` + `MarvelRivals-Forge-1.5.0.zip` (rollback) and the three receipt files; delete `MarvelRivals-Forge-1.4.0.zip`, the `v0.1.0`..`v1.3.1` snapshot zips and the `v1.3.2`, `v1.4.0` folders (about 9 MB). Done 2026-12-03 with the owner's yes: `artifacts/` holds the 1.5.1 and 1.5.0 zips and the three receipt files (file:artifacts/ @ a09f600) |
| U17 | Release v1.5.0: gate, push, CI green on the exact commit, tag, release assets, hashes verified, skill copies updated, doctor | complete | U01-U15 | cmd:gh release view v1.5.0 | cmd:gh release view v1.5.0 @ ca2e693 exit=0 (tag v1.5.0 = ca2e693; CI run 47230436283 and CodeQL green on that commit; 0 open Dependabot/code-scanning/secret-scanning alerts; downloaded zip sha256 deb60e53...42d47b4f = SHA256SUMS = local build; skill copies replaced; `mrforge doctor` exit 0 on build 4159728) |
| U18 | Verifier on v1.5.0: 19 errors without a `fix` (cli handlers, catalog, checkload, project, tools, uat); guard test over every raise site | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py --live @ aae2089 exit=0 (123 tests, cli-contract, wheel 64 files, release reproducible, doctor build 4159728, selftest texture 17.2 s, physics 18.5 s); mrforge selftest mesh --lobby @ aae2089 exit=0 (320 s) |
| U19 | Verifier on v1.5.0: tool output reached error messages unredacted and was cut first; redacted once in `util.run` (and fmodel-mcp stderr lines) | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py --live @ aae2089 exit=0 (123 tests, cli-contract, wheel 64 files, release reproducible, doctor build 4159728, selftest texture 17.2 s, physics 18.5 s); mrforge selftest mesh --lobby @ aae2089 exit=0 (320 s) |
| U20 | Release v1.5.1 (same path as U17), live rerun on the released source | complete | U18, U19 | cmd:gh release view v1.5.1 | cmd:gh release view v1.5.1 @ ff2c1b1 exit=0 (tag v1.5.1 = ff2c1b1; CI run 47232925226 and CodeQL green on that commit; 0 open alerts; downloaded zip sha256 638e6bfc...7cab8e66 = SHA256SUMS; skill copies updated; `mrforge doctor` exit 0) |

## v1.6.0 (field lessons, 2026-12-04)

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| W01 | `tex replace` shipped the extracted top-mip size (1024) instead of the declared 2048 | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W02 | Zero-valued scalar edit wrote an unreadable material; validate crashed; build reads materials back | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W03 | `mat set --add` for parameters the instance does not override; `mat list` shows addable ones | complete | W02 | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W04 | `phys limits` (list / scale cloth collision capsules; replayed, rebased, reset, V-PHYS) | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W05 | `phys list` counts chains/springs/nodes per asset; warns on edits to an asset without chains; butt region on Leg_Fix_05 rigs | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W06 | `mesh export --from-mod` (donor/reference meshes, textures, materials, physics) | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W07 | `mesh check` seam test (jiggle-bone weight seams fail, others warn); `build` runs it before the cook | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W08 | `mesh preview` textured, posed, jiggled, close-ups, contact sheet | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W09 | Knowledge `quality` + SKILL quality bar; docs in step; lessons closed | complete | W01-W08 | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W10 | Release v1.6.0: gate, live, push, CI green on the commit, tag, assets verified, install, doctor | complete | W01-W09 | cmd:gh release view v1.6.0 | cmd:gh release view v1.6.0 @ 15e4c02 exit=0 (tag v1.6.0 = 15e4c02; CI run 47319863113 and CodeQL green on that commit; 0 open alerts; downloaded zip sha256 34b02e9e...62903f5c = SHA256SUMS; skill copies updated; `mrforge doctor` exit 0; live runs were on 925efcd, later commits change one error hint and docs) |

## v1.7.1 completion (lessons inbox 2026-12-05, Tinsel Tail Acorn 0.5.0 audit round)

v1.7.1 was committed and tagged locally (d5360dd) but never pushed/released when four lessons landed (01:44).
Validated against current code before folding: every lesson holds (detail in each lesson file; retoc pack of an
unchanged stage reproduced identical containers in testing, so the varying layer is the UE cook, and the docs say
so). The unpublished local tag moves to the completed commit; remote latest stays v1.7.0 until X05.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| X01 | Orphaned child processes: Windows job (KILL_ON_JOB_CLOSE) for `run` children and the fmodel-mcp client; timeout/interrupt kills the whole tree; regression tests (hard-killed parent, timeout grandchild). Live orphan UnrealEditor-Cmd PID 20444 (parent dead, CPU 5477 s and climbing) terminated and verified gone | complete | - | cmd:python tests/run_tests.py | cmd:python tools/verify.py --live @ 32e9527 exit=0 (152 tests incl. ProcessLifetime hard-kill + timeout-tree; doctor 4159728, selftest texture/physics pass); mrforge selftest mesh --lobby @ 32e9527 exit=0 (382.7 s, no UnrealEditor-Cmd left); orphan PID 20444 killed and verified absent |
| X02 | Deterministic claims scoped to zip assembly (packaging knowledge, package/variant docstrings and help, SKILL) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --live @ 32e9527 exit=0; retoc pack x2 over an unchanged stage byte-identical (live, this session) |
| X03 | `mrforge variant`: report per-entry sha256 (`files`); warn when explicit `--default` differs from the `dist/` triple | complete | X02 | cmd:python tests/run_tests.py | cmd:python tools/verify.py --live @ 32e9527 exit=0 (VariantZip hash + warning tests) |
| X04 | Deployed-folder-vanished doc line in packaging knowledge (low confidence, cause unconfirmed) | complete | - | file:src/mrforge/knowledge/packaging.md | file:src/mrforge/knowledge/packaging.md @ 32e9527 (forge deletion paths audited in deploy.py: undeploy only) |
| X05 | Release v1.7.1: full gate, push, CI green on the exact commit, move unpublished tag, release assets hash-verified, lessons closed, doctor | complete | X01-X04 | cmd:gh release view v1.7.1 | cmd:gh release view v1.7.1 @ e379ef2 exit=0 (tag v1.7.1 moved from unpublished local d5360dd to e379ef2 before first push; CI run 47487715008 + tag run 47487717061 + CodeQL 47487714478 green on e379ef2; downloaded asset sha256 89501e01...c0df = SHA256SUMS = local build; 0 alerts; Install.ps1 -Skills ok (152 tests, skill copies updated); mrforge doctor exit 0; lessons folder holds README only) |

## v1.7.2 + v1.7.3 (external edits validated 2026-12-05)

An agent in a mod-making session edited `unreal/import_mesh.py` directly instead of dropping a lesson: skip the
skeleton rename when UE's auto-created skeleton already sits at the vanilla target path (UE names it
`<Mesh>_Skeleton` beside the imported mesh; renaming an asset onto itself fails), same guard for the physics
asset. Validated before adopting: live UE probe confirmed the auto-names (`SK_ProbeMesh_Skeleton`,
`SK_ProbeMesh_PhysicsAsset` beside the mesh); `build_postprocess.py` needs no guard (its tmp skeleton source
can never collide with the vanilla path). Owner resolves the edit-vs-lesson process side separately.
The same session then committed 1.7.3 (bind-pose normals coverage skip) and pushed 1.7.2+1.7.3 to main
unreleased; reviewed here: coverage denominator is the `a[::7]` sample, backward-compatible when the key is
absent, with one rough edge fixed (`sampled: 0` must not skip). Five Angela-round lessons folded in the same pass.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| X06 | Validate the external edits (import_mesh guard, normals coverage) and fold the five new lessons | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 9b4b115 exit=0 (152 tests); mrforge selftest mesh --lobby @ 9b4b115 exit=0 (323.6 s); live UE naming probe (SK_ProbeMesh_Skeleton/_PhysicsAsset); mrforge conflicts --project exit=0 live; lessons closed into AGENTS/packaging/quality/mesh-route @ 9b4b115 |
| X07 | Release v1.7.3 (includes 1.7.2): gate, push, CI green on the exact commit, tag, assets verified, alerts, install, doctor | complete | X06 | cmd:gh release view v1.7.3 | cmd:gh release view v1.7.3 @ 171c8f9 exit=0 (CI main run 47582179661 + tag run 47582181788 + CodeQL 47582179157 green on 171c8f9; downloaded asset sha256 e77a01cc...11a2 = SHA256SUMS = local build; 0 alerts; Install.ps1 -Skills ok; doctor exit 0; lessons folder holds README only) |

## v1.7.4 (Project Galacta integration, 2026-12-06)

Owner request: integrate Project Galacta into the forge so an agent knows how to work with it. Evidence base:
the installed container inspected live (`!ProjectGalacta_9999999_P`, v1.5.0, 103 packages - 100 own under
`Marvel/Content/Marvel/ProjectGalacta/` plus 3 vanilla login/settings overrides; structs read back with
UAssetTool) and the upstream modder docs (projectgalacta.dev Skin Swapping / Skin VFX / Companion App,
NexusMods 12806). Scope decision: detection + routing + knowledge (the forge's existing AI-facing surface),
explicitly not a new build kind - no mrforge command authors `GAL_ModSkinConfig`/`GAL_ModVFXConfig` yet, and
the doc/route/skill say so instead of implying one.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| G01 | Galacta knowledge doc + six facts + `galacta` plan route + doctor `project_galacta` check + skill/AGENTS sections, plan-table entries, doctor test | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --live @ e323581 exit=0 (153 tests, CLI contract, wheel 67 files, release archive, doctor + texture/physics selftests); live: doctor `project_galacta` ok naming `!ProjectGalacta_9999999_P`, plan Galacta request -> `galacta`, `facts --grep galacta` = 6, `knowledge project-galacta` full text; container structs read back with UAssetTool (see VALIDATION v1.7.4) |
| G02 | Release v1.7.4: full gate, push, CI green on the exact commit, tag, assets verified, alerts, install, doctor | complete | G01 | cmd:gh release view v1.7.4 | cmd:gh release view v1.7.4 @ f620f05 exit=0 (CI main run 47620981227 + tag run 47621123477 + CodeQL 47620980715 green on f620f05; downloaded asset sha256 d9339405...4e9b = SHA256SUMS = local build; 0 alerts; Install.ps1 -Skills ok, installed 1.7.4 doctor exit 0 with `project_galacta` ok and plan -> `galacta`; lessons folder holds README only) |

## v1.8.0 (upgrade audit 2026-12-08, v1.7.4 @ 8c3d4e8, game build 1.1.4159728)

Ranked by cost to the owner: broken or untrue, fragile, slow or wasteful, untidy, then features. Findings with
file:line and numbers: "Audit findings 2026-12-08" under Decisions. Second opinion: local backroom model agreed
with the ranking (moved V05 up), found nothing new.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| V01 | `conflicts --mine` and V-CONFLICT miss mesh/lobby packages and hide every other forge project's deploy folder: packages from the build receipt (else lock + mesh export), exclude only this project's own `*-mrforge-<id>` folder | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (tests test_conflict_with_another_forge_project_and_not_with_itself + test_conflicts_project_counts_mesh_and_built_packages; live selftest sound V-CONFLICT names ZZZ-mrforge-forge-v1-test, hidden in 1.7.4); code @ 0a98ab4 |
| V02 | `selftest texture` ignores `--game` at its build step | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (selftest texture live pass); code @ 0a98ab4 |
| V03 | Blender lookup: PATH beat `MRFORGE_BLENDER`; doctor ignored `MRFORGE_BLENDER` | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (doctor mesh-export reports blender 5.3.1 via find_blender); code @ 0a98ab4 |
| V04 | Error contract: V-MESH errors without `fix`, empty selftest/MCP_TIMEOUT fixes, Ctrl+C leaves `errors[]` empty | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick @ 01768c3 exit=0 (test_interrupt_is_reported_with_a_fix, test_every_error_has_a_fix); code @ 0a98ab4 |
| V05 | Sound bank conflict scan: one unreadable pak skipped the whole check; bank lists uncached | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (test_tampered_pak_and_bank_conflict with an unreadable pak; live selftest sound 45.3 s -> 4.1 s cached); code @ 0a98ab4 |
| V06 | `plan` claimed the texture route available with no mapping for the installed build; tool probes re-run on every `plan`/`capabilities` (cache keyed on exe size+mtime) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0; median of 9: plan 644->367 ms, capabilities 685->346 ms, doctor 1533->588 ms; code @ 6a010e4 |
| V07 | Atomic writes: `save_json` fixed `.tmp` name collides across processes; tool download written in place | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick @ 01768c3 exit=0 (Tools download tests through .part); code @ 6a010e4 |
| V08 | Untidy: dead `SOFT_FALLBACK`, duplicated deterministic zip writer, per-process fmodel-mcp configs never deleted, sheet images left open, broken line continuation | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 01768c3 tree exit=0 (variant/package zip determinism tests unchanged); code @ 6a010e4 |
| V09 | `mrforge clean`: report (default) / `--apply` caches of superseded game builds (keep current + previous), dead per-process files, tool folders not in the lock | complete | V08 | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick @ 01768c3 exit=0 (Clean tests); live report 50 items 121.6 MB, not applied; code @ 6aaaf1f |
| V10 | `mrforge selftest sound` (extract banks, replace one event, build, validate, package) in `verify --live` | complete | V05 | cmd:python tools/verify.py --quick --live | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (selftest sound 4.1 s; first live run 45.3 s pass); code @ 588099b |
| V11 | Python: 3.10 is end-of-life, 3.15 is out: `requires-python >=3.11`, CI on 3.11 + 3.15 | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py @ 01768c3 tree exit=0 on 3.14; 3.11/3.15 by CI on the release commit (V13) |
| V12 | Docs, version 1.8.0, CHANGELOG, STATE, SKILL, AGENTS, VALIDATION | complete | V01-V11 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 01768c3 tree exit=0 (version mirrors test, wheel 69 files, release reproducible) |
| V13 | Release v1.8.0: gate, push, CI green on the exact commit, tag, assets verified, alerts, install, doctor | pending | V12 | cmd:gh release view v1.8.0 | - |

## Architecture

```
MarvelRivals-Forge/
  src/mrforge/        cli, home, game, tools, sync, doctor, catalog, index, mods, project, extract,
                      tex, mat, build, validate, package, deploy, plan, (v0.2: fmcp, mesh, ue)
  src/mrforge/knowledge/   facts.json routes.json errors.json skins.json SOURCES.json *.md
  src/mrforge/blender/     headless Blender scripts (v0.2)
  skills/marvelrivals-forge/SKILL.md
  tests/              offline unit tests, synthetic fixtures, tool shims; live tests behind --live
  tools/build_release.py
  src/mrforge/tools.lock.json  pinned upstream tools with hashes
  .mrforge/           (ignored) tools, caches, keys, receipts, logs
  projects/           (ignored) mod projects
```

Data flow for the default route (no Unreal Editor):
vanilla containers -> `UAssetTool extract_iostore_legacy` -> legacy `.uasset/.uexp/.ubulk/.uptnl` -> PNG / JSON
-> edit (recorded ops) -> `inject_texture` / `from_json` -> staging tree -> `retoc-rivals-cli pack`
-> `<Name>_9999999_P.{pak,utoc,ucas}` -> validate (round-trip) -> zip -> deploy folder in `~mods`.

Evidence tiers reported separately on every build: `static`, `build`, `package`, `load`, `gameplay`.
The forge can prove the first three; the last two need the game running and are recorded only from the
owner's confirmation.

## Verified ground truth (observed 2026-11-15 on the build machine)

Game and layout
- Install has `MarvelGame/version.json` with `version` and integer `changelist`; changelist equals the build
  number in the mapping file name. Engine 5.3.2; CUE4Parse profile `GAME_MarvelRivals`.
- Containers: `MarvelGame/Marvel/Content/Paks/*.{pak,utoc,ucas,sig}` (39 IoStore containers incl. `global`,
  589,956 packages). Mods: `Paks/~mods/**`, subfolders allowed (the mod manager deploys one folder per mod,
  ordered by an `AAA-`.. prefix).
- Skin assets: `Marvel/Content/Marvel/Characters/<hero 4 digits>/<skin 7 digits>/` with
  `Meshes/SK_<hero>_<skin>.uasset`, `Meshes/SK_<hero>_<skin>_Lobby.uasset`, `Materials/MI_<skin>_<Part>.uasset`,
  `Materials/Lobby/...`, `Textures/T_<skin>_<Part>_{D,N,ORM,S,M}.uasset`, `Post_<skin>_Physics.uasset`,
  `Post_<skin>_Lobby_Physics.uasset`. A skin's materials can reference textures of another skin id of the same
  hero (seen: skin 1061303 pulling `1061001` textures), so editing a shared texture changes every skin using it.
- Mod file name: `<Name>_9999999_P.{pak,utoc,ucas}`; mount point `../../../`; community mods on disk show
  `container_flags: Compressed | Indexed`, Oodle.
- Loading needs the ASI loader + UTOC signature bypass in `Binaries/Win64` (present on the build machine).

retoc-rivals-cli 3.11.1
- `info <utoc>`, `manifest <utoc> [--filters]`, `unpack <utoc> --output <dir> --game-paks-dir <paks>`,
  `pack <rawdir> --output <dir>` (default Oodle, appends `_9999999_P`, output name = input folder name),
  `pack-dir`, `fix-kawaii-physics`. Options seen in `--help`: `--no-mod-suffix --compression --kawaii-physics
  --kawaii-physics-usmap --keep-existing-chains --kawaii-options-json --patch-default-hidden-mats
  --default-hidden-material-bitmaps --game-paks-dir --full-iostore-check --obfuscate --strip`.
- Upstream changelog 3.11.1: since Season 11 the game's anti-cheat reports encrypted, obfuscated and stripped
  mods. The forge therefore emits plain containers only and flags such mods in `doctor`.
- Release asset hash (upstream `.sha256`): `4d4f06db77b12f53000f082f324ac6e40f47b4f08e126029d70c56e8eaeb12a4`.

UAssetTool 1.5.9
- `extract_iostore_legacy <paks> <out> --filter <substr...> [--with-deps] [--mod <utoc|dir>]`: without `--mod`
  it loads only the top-level game containers (vanilla, ignores `~mods`); 1 texture in about 6 s.
- First extraction downloads `oo2core_9_win64.dll` next to the exe (it did so on the build machine).
- `extract_texture <uasset> <png> --usmap`, `inject_texture <base> <image> <out> --usmap` (pixel format kept,
  full mip chain: `.uasset .uexp .ubulk .uptnl`), `batch_extract_texture`, `batch_inject_texture`,
  `to_json` / `from_json`, `batch_detect`, `skeletal_mesh_info <uasset> <usmap>` (material slots, slot names,
  gameplay tags such as `MaterialTag.*`), `list_iostore`, `is_iostore_encrypted`, `create_mod_iostore`.
- Proven end to end: vanilla `T_1061303_Body_01_D` (2048x2048, `PF_DXT1`, 12 mips) -> PNG -> edited -> injected
  -> `retoc pack` -> 1 package, 4 chunks, not encrypted -> extracted back from the mod -> PNG differs from the
  edited input by RMSE 0.27% (block-compression loss only).

fmodel-mcp 1.2.0 (CUE4Parse 1.2.2)
- Stdio MCP server: newline-delimited JSON-RPC 2.0. `initialize` (protocolVersion `2025-11-25`), then
  `notifications/initialized`, then `tools/call`; results arrive in `result.structuredContent`.
- Config JSON (`--config`): `inputRoots[]`, `outputRoot`, `oodleLibrary`; unknown fields are rejected; paths
  given to tools must be absolute and inside an input root; symlinks and junctions are refused.
- `fmodel_open_game {options:{directory, game:"GAME_MarvelRivals", mappingsPath, aesKeys:{<32 zeros>: key}}}`
  mounted 570 archives (it also mounts `~mods`). `fmodel_search_assets` returns one hit per archive with an
  `archive` field. `fmodel_start_export {sessionId, request:{paths[], mode:"converted", meshFormat:"UEFormat",
  textureFormat:"Png"}}`; poll `fmodel_job_status` field `state` until it leaves
  `queued/running/finalizing/cancelling`; `fmodel_close_game` before closing stdin (closing early cancels).
- `SK_1061_1061303` exported in 17 s: `.uemodel`, 17 material JSON files, 83 PNG textures. With an
  override mod deployed the export came from the mod, not vanilla.
- Opening a folder of loose legacy packages (UAssetTool output) mounts, but mesh conversion fails with a null
  reference. Do not use loose folders as a vanilla source.

Blender 5.3.0 + ueformat-blender 0.10.0
- Headless import works without installing the add-on: put its parent folder on `sys.path`, import
  `io_scene_ueformat`, call `register()`, then `bpy.ops.uf.import_uemodel`. Result for the mesh above: one mesh
  (81,410 vertices, 18 materials, 336 vertex groups) and one armature (488 bones); FBX export works.

Data sources
- Mappings and key: `SpaceDepot/rivals-depot` (`Mappings.json`, `usmap/`, `AES.json` field `mainKey`); the same
  source retoc downloads from. A file for build 4042190 (S11.0) exists.
- Hero/skin table: `natimerry/repak-rivals` `repak-gui/src/data/character_data.json` (fields `name, id, skinid,
  skin_name`; about 94 KB; Apache-2.0).
- Mesh tooling for UE 5.3.x: `X-zant/KawaiiPhysicsRivals` v2.1.0 (MIT, prebuilt for 5.3.2),
  `X-zant/RivalsMeshMaterialManager` v1.2.0 (Apache-2.0, `-Win64.zip`); retoc and UAssetTool read its
  per-slot tag and hidden-material carrier during packing.

## Decisions

| # | Chosen | Rejected | Why |
|---|---|---|---|
| D1 | Python CLI `mrforge` (stdlib + Pillow), same shape as the newest sibling forge | Rust/C# CLI; MCP-first forge | Matches the owner's forge standard and existing forges; the heavy lifting is already in upstream binaries; CLI + JSON works in a cold session |
| D2 | Tools pinned in `tools.lock.json` with hashes and fetched by `mrforge setup` into `.mrforge/tools/` | Committing tool binaries to the repository; relying on PATH | Upstream tools change with every game season (three releases in three weeks); a lock gives reproducibility without a 100+ MB history and makes updates one reviewed diff. `--from` adopts copies already on disk, so nothing is downloaded twice |
| D3 | Default route is editor-free: texture and material edits via UAssetTool + retoc | Making every skin mod go through Unreal Editor | Proven end to end today in seconds, fully scriptable, no 40+ GB dependency. It covers recolours, retextures, decals, skin-tone and material-parameter mods |
| D4 | retoc-rivals-cli is the packer; UAssetTool is the extractor/editor | UAssetTool `create_mod_iostore` as packer; repak-gui | retoc is the community's reference packer, has the KawaiiPhysics and hidden-material fixes and a `.sha256` per release. UAssetTool stays as the fallback packer if a retoc release breaks |
| D5 | Vanilla assets always come from `UAssetTool extract_iostore_legacy` without `--mod` | Reading through fmodel-mcp for textures; unpacking installed mods as a base | It ignores `~mods` by design, so a deployed mod can never leak into a new mod's base |
| D6 | Mesh export uses fmodel-mcp driven over stdio by a small built-in client, with a temporary hardlink vanilla view only when a mod overrides the target | Own CUE4Parse exporter; loose-folder conversion; asking the owner to disable mods | fmodel-mcp already works on this game and build; a custom exporter is a second compiled component to maintain (kept as the escalation path); loose folders fail (tested) |
| D7 | Mesh build goes through Unreal Engine 5.3.2 headless (Python import + cook) and ships in v0.2 behind a spike | Shipping mesh support unverified in v0.1; binary patching of cooked skeletal meshes | UE 5.3.2 is not installed, so nothing about that leg can be verified today; no existing tool injects geometry into cooked meshes |
| D8 | Plain output only: no obfuscation, encryption or stripping, and `validate` fails on an encrypted container | Exposing retoc's `--obfuscate` / `--strip` | Since Season 11 the game reports such mods (upstream changelog) |
| D9 | The forge never installs or updates the loader/bypass; `doctor` detects and reports it | Bundling the ASI loader | It is distributed through the mod site and managed by the owner's mod manager; it is already installed |
| D10 | `deploy` copies into its own `ZZZ-mrforge-<id>` folder in `~mods` with a receipt; `package` makes a zip the mod manager can import | Writing into the mod manager's staging; editing its load-order file | Keeps the mod manager's state untouched and makes undeploy exact |
| D11 | Hero/skin table is a vendored snapshot with provenance plus an installed-truth index built from the game | Hand-written table; scraping a wiki | The snapshot gives names; the index gives what really exists in this build, and wins on conflict |
| D12 | Usmap must match the installed changelist exactly by default | Always taking the newest mapping | A wrong mapping reads unversioned properties wrongly without an error |
| D13 | Machine paths live in ignored `LOCAL.md`; tracked files stay publishable | Paths in PLAN/STATE | The repository is public |
| D14 | Releases: v0.1.0 = texture + material routes; v0.2.0 = mesh; physics after that | One big release | Value ships as soon as the verified route is productized; the unverified leg cannot delay it |

### Audit findings 2026-12-03 (v1.4.0 @ 128c33a, game build 1.1.4159728)

Baseline: 116 tests pass in 37 s; `mrforge version` 153 ms direct, 241 ms through the PATH launcher; `doctor` 0.8 s
warm, 19 s after the mod folder changed; CI green on 128c33a; 0 open Dependabot/code-scanning/secret alerts; all six
tool pins equal their upstream latest release; skin table equals upstream (447 names, 833 skin folders in the build).

Main-session findings (file:line at 128c33a):

- U01 `mrforge doctor`: `game_build 1.1.4159728`, `usmap: fail "no mapping cached for build 4159728"`, routes
  texture/material/physics `unavailable`; STATE.md still said 4117081. After `sync` + `index` (345612 packages, 42
  containers, 6.5 s): `selftest texture` 20.7 s and `selftest physics` 21.9 s pass static/build/package.
- U02 `doctor.py:188` counted only payload/toolchain/game as hard failures and `cli.py:133-137` copied only those
  sections into `errors[]`: the run above printed `"ok": true`, exit 0.
- U03 `pip wheel .` at 128c33a: 57 files, no `tools.lock.json` (it sat at the repository root, `tools.py:23` read
  `forge_root()/tools.lock.json`), no `unreal/MrforgeAnimTools/**` (`pyproject.toml` package-data: `knowledge/*`,
  `blender/*`). After the fix: 64 files; a wheel installed into a clean venv answers `doctor` with `tools_lock: ok`
  and keeps state in `~/MarvelRivalsForge`.
- U05 `cli.py:916-921` logged argv, exit and seconds only; `util.py:151` logged a tool's rc without its output.
- U06 `sync.py:110-113` accepted any download of 1024+ bytes and wrote it in place.
- U08 `mods.py:81-120` ran `retoc info` + `manifest` one container at a time: 261 containers 19.7 s uncached,
  4.6 s with eight workers (same 16 flagged, 1018 packages).
- U09 `home.py:23-29` ran six `mkdir` calls per `home()` call; suite 37 s -> 25 s once cached per process.
- U10 `cli.py:35` built the fix as `mrforge  --help` (double space at top level), with no usage or suggestion.
- U11 `mods.py:81` `exclude_prefix` and `project.py:88` `env_project` had no caller.
- U12 `pyproject.toml`: `license = {text = "MIT"}` (deprecated table form), `wheel` in build requires; CI matrix
  ended at Python 3.13 while the build machine runs 3.14.
- U16 `artifacts/`: `v0.1.0`..`v1.3.1` snapshot zips and `v1.3.2`, `v1.4.0` folders (8.7 MB, untracked);
  `prune_backups.py` reports 0 items because it does not know this layout.

Reviewer findings (independent line-by-line pass over mesh, uebuild, uepost, fmcp, tex, mat, phys, snd and the
Blender/Unreal scripts; "reproduced" = the failing input was run):

1. `tex.py:218-219` a bad op is saved to `work/ops.json` before it runs: `tex levels --black 200 --white 100`
   then breaks every later `tex` op and `build` until `tex reset` (reproduced).
2. `snd.py:518` `retarget` treats an unnamed event's numeric label as a media id and drops its replacement on a
   rebase (reproduced).
3. `snd.py:237-238` container parents are collected from container bodies, so an event playing one random
   container can list a sibling's media (reproduced on a synthetic bank; to be confirmed on real banks).
4. `mesh.py:249-265` `inflate` saves the first .blend before checking the next; explicit `--bone` names are not
   validated; `edits.json` is then not written.
5. `mesh.py:206-222` `mesh blend --force` keeps `edits.json`, so `rebase` replays edits the user discarded.
6. `uebuild.py:87-88` ignores rc/stderr of `skeletal_mesh_info` and `dump`: a tool failure surfaces as
   MESH_REFS_UNRESOLVED "report this mesh".
7. `uebuild.py:207-221` `verify_against_vanilla` can pass when the tool crashes on both meshes (plausible).
8. `mesh.py:189-196` BLENDER_FAILED has no rc/command and a useless fix; `util.py:142-144` drops the output of a
   timed-out tool (the likely shape of the inbox's inflate report; an unknown bone does reach the message).
9. `mesh.py:259-265` `inflate` reports success and logs the edit when no vertex moved.
10. `import_mesh.py:66-76` a failed skeleton rename is only a warning (fatal in `build_postprocess.py:61-63`).
11. `mesh_tool.py:216-218` the UEFormat import result is not checked: an empty import saves an empty .blend.
12. `mesh_tool.py:64-78` per-vertex RNA loops over every shape key: 63k vertices x 61 keys = 21 s (measured).
13. `uebuild.py:178-185`, `uepost.py:202-209` a missing cooked `.uexp` is skipped silently.
14. `import_mesh.py`, `build_postprocess.py` a Python exception inside Unreal prints no MRFORGE_JSON.
15. `mesh.py:155-168` `export` can succeed with no .uemodel; temp output not removed on two raises.
16. `snd.py:590,591,628` media dict rebuilt per item; `verify_pak` computes replacements twice.
17. `phys.py:412` `--param Damping=abc` is INTERNAL_ERROR; NaN and negatives accepted (reproduced).
18. `tex.py:310` `tex sheet <typo>` is a bare KeyError.
19. `tex.py:137-138` a mask of another size is silently ignored.
20. `mesh_tool.py:297` `.angle()` raises on a zero-length normal.
21. `fmcp.py:133-139` fixed config file names shared by concurrent runs (plausible).
22. `snd.py:458` audio over 30 s is cut without a warning; 16-bit WAV keeps its own sample rate.
23-29 (low): unguarded `struct.unpack_from` in bank parsing; an unreadable mod pak hides a bank conflict;
   label-derived .wav names can collide; unknown `--focus` renders the whole body and the vanilla preview blend is
   cached across exports; UTF-16 `

` in the UE project file; fix texts hard-code `.mrforge/ue/...`; Build.bat
   failure message uses stdout only.
- Errors without a fix: `fmcp.py:79,95,130`, `mesh.py:364,366,373`, `uepost.py:157,162`, `snd.py:72,76,108`,
  `phys.py:227,439`, `tex.py:160`, `mat.py:31`.
- Dead code: unused imports in `uebuild.py` (os, time, P, find_game, version, require_usmap) and `uepost.py`
  (load_json); unused parameters `verify_against_vanilla(root)`, `snd.event_names(skin_id)`; dead
  `allow_skipped` branch in `build_postprocess.py:88`.
- Checked and fine: Blender 5.3 API use (summary, inflate, fbx, render all rc 0), Wwise section/HIRC/rebuild
  offsets and padding, hardlink view cleanup in `finally`.
- Left as is (suspected better, not proven): `mesh.export` / `export_from_mod` and the two Unreal scripts repeat
  their session setup; a shared helper would touch the live mesh route for no behaviour change.

### Audit findings 2026-12-08 (v1.7.4 @ 8c3d4e8, game build 1.1.4159728)

Baseline: `verify.py` 153 tests 9.5 s, CLI contract 56 commands, wheel 68 files, release reproducible; `--quick
--live` doctor + selftest texture 16.3 s + physics 17.3 s; CI + CodeQL green on 8c3d4e8; 0 issues, PRs and alerts.
Pins all equal upstream latest (retoc v3.11.1, UAssetTool v1.5.9, fmodel-mcp v1.2.0, UEFormat v10, RMMM v1.2.0,
KawaiiPhysics v2.1.0); CI actions on current majors (checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2);
Pillow 13.0.0 in use; Python 3.15.2 released, 3.10 end-of-life (October 2026).

- V01 `cli.py:302-312` package list from lock textures/materials/physics only; `"-mrforge-" not in folder` drops
  every forge deploy, same at `validate.py:98` (V-CONFLICT) and `validate.py:128` (sound banks).
- V02 `selftest.py:82` `build.run(root)` without `game_arg` (physics at :130 passes it).
- V03 `mesh.py:236` `shutil.which("blender") or MRFORGE_BLENDER`; `doctor.py:146` `shutil.which("blender")` only.
- V04 `cli.py:725`, `cli.py:748` V-MESH errors with no `fix`; `cli.py:826` `fix: ""` fallback; `fmcp.py:71`
  MCP_TIMEOUT fix = stderr tail (may be empty); `cli.py:1148` KeyboardInterrupt -> exit 130, `errors: []`.
- V05 `validate.py:122-136` `snd.mod_banks` raising on one pak turns V-CONFLICT into skip; one UAssetTool list per
  pak on every validate.
- V06 `cli.py:232` passes `{"usmap": True}` to `route_checks`; `plan` 0.7-4.2 s (median of runs ~1.2 s) vs 0.19 s
  `--offline`; profile: tool probes + blender/vswhere/UE scan are the whole difference.
- V07 `util.py:62` fixed `<name>.tmp`; `tools.py:135-141` streams the download to its final name.
- V08 `mesh.py:335` empty `SOFT_FALLBACK` + branch; `package.py:12-34` and `variant.py:19-116` duplicate the zip
  writer; `mesh.py:142` per-process configs never removed (46 in cache/fmcp); `tex.py:399` images not closed;
  `cli.py:576` line continuation lost (code works, reads as a bug).
- V09 `.mrforge/cache`: index 4 builds x 36-40 MB, vanilla 4 builds, 4 mappings; `tools/repak-gui-*` not in the
  lock (20 MB); nothing removes them.
- V10 sound route has unit tests but no live smoke in `verify --live`.
- Checked and fine: tool download hash + size checks, job-object child cleanup, release determinism, wheel
  contents, version mirrors, error-signature table, machine-path guard test.

## Assumptions (each with its fastest check)

| # | Assumption | Fastest check |
|---|---|---|
| A1 | A plain texture mod built this way loads and shows in game on Season 11 with the installed loader | T20 deploy the T21 mod (a strong hue shift on one body texture), owner opens the hero in the lobby |
| A2 | `UAssetTool to_json`/`from_json` round-trips `MaterialInstanceConstant` assets of this build | T16 spike: one material, two commands, compare parameters |
| A3 | Among mods providing the same package, the one in the later-sorted folder wins, so the `ZZZ-` prefix overrides mod-manager folders | Deploy the A1 mod while a mod touching the same texture is deployed; if it does not win, `V-CONFLICT` becomes an error telling the owner to disable the other mod |
| A4 | `UAssetTool list_iostore` (or an equivalent listing) can enumerate vanilla package paths fast enough to index `Characters/` | Run it once with `--filter Characters/1061/` and time it (T11) |
| A5 | Textures injected at a different resolution than vanilla are accepted by the game | Build one mod at half resolution, owner checks in game; until then `tex replace` resizes to vanilla dims by default |
| A6 | A cooked mesh can keep vanilla materials by pointing at placeholder assets created at the vanilla paths and left out of the pack | T32 spike step 2; the KawaiiPhysics plugin documents the same placeholder pattern for physics references |
| A7 | UE 5.3.2 can import FBX and cook headless through the Python commandlet for this project layout | T32 spike step 1 on an empty `Marvel` project |
| A8 | The hardlink vanilla view is accepted by fmodel-mcp and leaves no residue | T30 live test; fallback is the named error |
| A9 | The game log or `Galacta.log` carries a usable signal for a mod that failed to mount | Compare logs of a run with a deliberately corrupt mod deployed (owner run); if nothing shows, `check-load` stays a checklist |
| A10 | CI runners can download the pinned release assets | T26 `toolchain` job |

## Risks

- Game patches (roughly every two weeks in season) change the changelist: mappings, tools and vanilla hashes go
  stale. Mitigation: exact-build usmap rule, `V-STALE`, `doctor` build check, a `tools.lock.json` bump as a
  named maintenance step, receipts that record the build a mod was made for.
- Upstream tools are small community projects; a release can disappear or change behaviour. Mitigation: hashes,
  adoption from local copies, UAssetTool as second packer, the release ZIP of each tool kept in `.mrforge/tools`.
- Anti-cheat policy can tighten again (it did in Season 11). Mitigation: plain containers only, `doctor`
  warning for flagged mod types, facts tiered `reported` until verified, no memory-injection components in the
  forge at all.
- The mesh route depends on a 40+ GB engine the owner must install and on steps that could not be tested;
  the T32 spike may end `blocked`. v0.1.0 does not depend on it.
- Shared textures: a retexture can change other skins of the same hero. Mitigation: `skin inspect` marks
  shared assets and `build` warns when a changed package lives under another skin id.
- The vanilla view uses hardlinks to multi-GB game files; a crash could leave links that keep old data alive
  after a game update. Mitigation: per-process folder, removal in `finally`, `doctor` check for leftovers.
- The first run of UAssetTool downloads the Oodle DLL itself; offline first runs fail. Mitigation: `setup`
  records its presence and `doctor` names the fix.
- Load and gameplay tiers cannot be automated; a mod can pass `validate` and still look wrong in game.
  Mitigation: `tex sheet` visual review before build, tiers reported honestly, `check-load --confirm`.

## Open questions for the owner

1. RESOLVED 2026-11-15: UE 5.3.2 installed by the owner; `mrforge doctor` detects it (mesh-build available).
2. Repository name and visibility: default is public `MarvelRivals-Forge` under the owner account, MIT.
3. Mod projects default to `<forge>/projects/` (ignored by Git). Use another root instead?
4. T29 edits the bundle repository (registry row and forge table). Do it in the build session, or leave it?
5. Who runs the first in-game check (A1, A3)? The forge stops at the package tier until someone launches the game.
6. Is the physics route (T34) wanted, or are textures, materials and meshes the whole scope?
