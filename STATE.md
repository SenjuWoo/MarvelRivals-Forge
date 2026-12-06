# STATE

Version: 1.7.4 (Project Galacta integrated: `knowledge project-galacta`, six `galacta.*` facts, `galacta` plan route, doctor `project_galacta` check; mrforge still builds normal replacers - no command authors GAL_ModSkinConfig/GAL_ModVFXConfig yet); 1.7.3 bind-pose normals comparison skipped below 25% corner-match coverage — replaced-topology donor swaps (Angela 1056) have almost no vanilla corners to match; 1.7.2 import_mesh: skip the skeleton/physics rename when UE's auto-created asset is already at its vanilla target path; 1.7.1 per-process fmcp configs + resolved view dir; knowledge: UJP-compatible omission builds, variant-build mesh-state warning, numpy-python texture steps; child-process lifetime: Windows job + tree kill so a child cannot outlive a hard-killed parent, variant entry hashes + stale-default warning, deterministic scope, deploy-vanish note; 1.7.0: mrforge variant: one deterministic zip, default triple at root + options/<name>/ swap-in; 1.6.2: mesh check catches joined parts with foreign vertex colours; 1.6.1: second field round: stale texture sources re-captured, bump keeps a hand-written entry, nude-body recipes; 1.6.0: field lessons from a body mod: quality knowledge, seam test, posed previews, donor export, phys limits, mat --add; 1.5.0 audit release: doctor truth, plain installs, one gate, 24 reviewed defects; 1.4.0: springs --new-lobby)
Updated: 2026-12-06
Last known-good release: v1.7.4 (tag on f620f05; CI + CodeQL green on the tagged commit; asset sha256 d9339405 verified); previous v1.7.3
Game build verified: 1.1.4159728 (mapping + index synced 2026-12-03)

## Goal

A GitHub repository an agent can be pointed at to make Marvel Rivals skin mods efficiently: CLI `mrforge`,
pinned tools, facts from the installed game, build -> validate -> package -> deploy with tiered evidence.

## Done

- v0.1.0 (T01-T28): texture and material routes. v0.2.0 (T30-T33): mesh route through Blender + UE 5.3.2.
- v1.0.0 (T35-T41, released): game build 4066382 refresh; physics route (`extract --physics`, `phys list/add-chain/set/
  reset/presets`, V-PHYS); `mesh inflate`, `mesh preview`; unified `build` (one container, edited meshes only);
  live test mod `projects/forge-v1-test` (skin 1061303: body texture hue 150, chest inflate x1.25 on both meshes,
  chest jiggle chains) passes every static/build/package rule and is deployed to `~mods/ZZZ-mrforge-forge-v1-test`.
  Evidence: PLAN.md v1.0.0 table, VALIDATION.md.

- v1.0.1 (T43): first in-game look of v1.0.0's test mod: texture showed (load tier for textures confirmed), mesh
  collapsed onto its bones. Root cause: cooked root bone scale 100 from FBX units; plus recomputed normals. Fixed
  (centimetre FBX, imported normals) and V-MESH now checks bind pose + normals read back from the built mod. Fixed
  test mod redeployed.

- In game (owner, 2026-11-25): v1.0.1 mesh + texture correct in the lobby (load tier confirmed for texture and
  mesh). No jiggle in the lobby, as expected: the chains were in-match only.
- v1.1.0 (T44): `phys springs` lobby route: vanilla lobby graph rebuilt in UE 5.3.2 (KawaiiPhysicsRivals importer),
  MrforgeAnimTools C++ plugin (VS 2022 MSVC 14.36) wires it and appends spring bones, cooked at the vanilla path.
  Test mod rebuilt with 6 lobby springs (breasts 01/02, butt) + in-match chains; validate all pass; redeployed.
  VS 2022 Build Tools installed (owner-approved); `setup --from` folder-adoption bug fixed.
- Owner 2026-11-25: lobby chest jiggle visible in game (check-load recorded, gameplay tier). Then `--region
  chest|butt|thighs` and the SPRING_BONE_UNWEIGHTED guard; test mod rebuilt with 12 lobby springs (chest, butt,
  thighs; the rig has no belly bone) and in-match chains on chest + butt; validate all pass; redeployed. Released
  as v1.1.0.
- v1.2.0 (T46-T47): sound route (`extract --sounds`, `sound list/replace/reset`, in-place PCM media in the skin's
  Wwise banks, HIRC untouched, V-SND, bank V-CONFLICT, pak-only sound mods). Test mod gets a three-tone beep on
  primary fire (left_release1..3) and the hero-select hover sound. Owner heard the beep in game (check-load
  recorded, gameplay tier). Released as v1.2.0.
- Animation research (2026-11-25): per-skin animation assets exist for hero select, hero details, MVP and camera
  (1061303: Animations/HeroDetails, Mvp, Camera); combat animations are the hero's (1061001) and shared by every
  skin, except a few rig-changing skins (e.g. 1016502, 1018300) that ship whole sets. Not a route yet.
- v1.2.1 (presentation pass, released): `extract` now selects `Texture/` and `Material/` folders (240 of 751 skin
  folders in build 4066382 use `Texture/`, 24 use `Material/`; live: Storm 1015001 extract + tint + build +
  validate + package pass, 1031502 `extract --materials` selects 33); `mrforge.cmd` passes exit codes through
  with a `.venv`; README rewritten with `docs/presentation/` cover and terminal shots from real runs; icon
  `docs/icon.svg`. Tests 103.
- v1.2.2: asset-layout doc and fact `layout.singular_folders`; `skin list` hint names Storm; README catalog/CI
  wording.

- v1.3.0 (T49): game build 4117081 verified (selftests texture/physics/mesh --lobby); `mrforge rebase`; `build`
  refuses stale projects; `--region` for `mesh inflate` and `phys add-chain`; plan keywords. Test mod rebased,
  rebuilt, validate all pass, redeployed. Tests 108.
- v1.3.1 (T50): field report (LOCAL.md tool table named recycled Tools\Github copies) cleared; LOCAL.md points at
  `.mrforge\tools`; setup self-copy data-loss bug fixed; missing `--from` named. Tests 110.
- v1.3.2 (T51): MSIX redirect repair. The launcher + install.json lived only in the Claude package's LocalCache
  (agent shells are redirected even with no package identity); reinstalled from an unpackaged terminal into real
  AppData, doctor passes by name with the redirected copy renamed, redirected copy retired. Install/Uninstall now
  refuse redirected AppData (exit 3). Run installs from the Terminal panel or a Start-menu terminal. Tests 111.
- v1.4.0 (T52): five field reports from the Mantis 1020800 mod (second rig) fixed in the forge: `phys springs
  --new-lobby`, per-skeleton `--region` (breast_l rig), LOD-only slots at FBX time, null-in-vanilla slots, plan
  body-shape words; knowledge gains the field sculpt/jiggle techniques. Live: a copy of that project builds with plain
  `mrforge build` (no wrapper; 4 packages, lobby mesh -> new lobby blueprint) and validate passes. Tests 116.

- v1.5.0 (U01-U17, PLAN.md): whole-project audit on game build 4159728. doctor fails on any failed check; plain
  `pip`/`uv` installs carry the tool pins (`src/mrforge/tools.lock.json`) and the Unreal plugin; gate
  `tools/verify.py` (failures list, `--quick`, `--live`); log carries error causes; 24 reviewed defects fixed in tex,
  sound, mesh, physics and the Blender/Unreal scripts; mods scan and inflate faster. Test mod rebased to 4159728,
  rebuilt, validate all pass. Evidence: PLAN.md v1.5.0 table, VALIDATION.md.

- v1.6.2 (mesh check catches joined parts with foreign vertex colours; the black-outline hands/feet report).
- v1.7.0 (four field lessons validated): `mrforge variant` assembles one deterministic zip with the default triple at
  the root and each `--option <name>=<folder>` triple under `options/<name>/` (swap-in) — one mod folder, two looks;
  knowledge `quality` gains the front-of-knee smoothing region (verify per face, not a UV bbox) and the light-line
  bright-fill rule (a black top-hat removes only dark lines). Tests 147 (3 new for variant).
- v1.7.1 (two 2026-12-05 lesson rounds; 32e9527): per-process fmcp configs + resolved view dir, UJP-compatible
  omission-build and numpy-python knowledge. Then: child-process lifetime — `run` children and the fmodel-mcp server
  sit in a Windows job (KILL_ON_JOB_CLOSE) and timeouts/interrupts kill the whole tree (`taskkill /T`), after a live
  orphaned `UnrealEditor-Cmd` (parent dead, 5,477 s CPU) was found still spinning and terminated; `mrforge variant`
  reports per-entry sha256 and warns when `--default` differs from `dist/`; deterministic claims scoped to zip
  assembly (retoc pack of an unchanged stage verified byte-identical; the UE cook is the varying layer); deploy-vanish
  note (low confidence). Tests 152.
- v1.7.4 (Project Galacta integration, 2026-12-06): the installed Galacta container (`!ProjectGalacta_9999999_P`,
  v1.5.0, 103 packages: loader + Skin Swapper + Skin VFX, 3 vanilla login/settings overrides) was listed with
  `mods list --packages`, extracted to scratch with the pinned retoc, and its structs read back with UAssetTool;
  upstream docs (projectgalacta.dev, NexusMods 12806) supplied the modder rules. Landed as: knowledge doc
  `project-galacta`, six tiered `galacta.*` facts, a `galacta` route in `routes.json` (before this, plan sent
  Galacta requests to texture), a doctor `project_galacta` check, skill/AGENTS sections, plan-table entries and a
  doctor test. Boundary stated everywhere: mrforge detects Galacta and builds normal replacers; authoring
  `GAL_ModSkinConfig`/`GAL_ModVFXConfig` is still the upstream UE template / Companion App route, not a build kind.

- v1.7.2 + v1.7.3 (external edits from the Angela 1056 donor-swap session, validated and released together):
  import_mesh skips the skeleton/physics rename when UE's auto-created asset is already at the vanilla target path
  (live UE probe: auto-names are `<Mesh>_Skeleton` / `<Mesh>_PhysicsAsset` beside the mesh; build_postprocess needs
  no guard, its tmp path cannot collide); bind-pose normals comparison skipped below 25% corner-match coverage for
  replaced topologies, with `sampled: 0` still failing (review fix). Five lessons folded: conflicts before packaging
  and at done, preview-after-each-change iteration rule, garment surface-pin, Blender `.co` write-back, donor-swap
  cleft spike recorded unresolved. Tests 152.

## Not done / not verified

- In game: nothing built on 4159728 has been looked at (test mod rebuilt, not redeployed); butt/thigh springs and
  the in-match chains were never looked at.
- The Unreal-side script changes of 1.5.0 (fatal skeleton rename, MRFORGE_JSON on exceptions) are exercised by
  `mrforge selftest mesh --lobby` only on the success path; their failure paths were not provoked.
- Wwise metadata-FX stride (6 bytes) in the bank parent parser is unverified: no sample bank had metadata FX.
- Skin names: the upstream table stops at 447 of the 833 skin folders in the build; newer skins show their id only.
- Cooked meshes have LOD0 only (vanilla 4); LOD import/generation not built.
- Galacta authoring in mrforge (emitting `GAL_ModSkinConfig`/`GAL_ModVFXConfig` instances from `build`, so a
  project ships swapper-compatible without the UE template or the Companion App) not built; 1.7.4 integrates
  detection, routing and knowledge only. No Companion App was found on this machine during the 1.7.4 pass.
- Animation route (per-skin lobby/MVP animations through UE 5.3.2 import + cook) not built.
- `Install.ps1` refuses to run from a shell started by a packaged desktop app (decision D33); it does not yet
  create the real AppData folder through an outside process as the forge standard describes.
- `artifacts/` holds the current release zip (1.7.4) plus the previous (1.7.3) as rollback, and receipt files; older
  release zips are pruned at release time (1.7.1 pruned with 1.7.4).

## NEXT ACTION

None required. After the next game patch: `mrforge doctor` (fails with DOCTOR_USMAP), `mrforge sync`, `mrforge index`,
`mrforge rebase` in each project, `python tools/verify.py --live`. Optional: owner look at the rebuilt test mod.

## Build / run

- Gate: `python tools/verify.py --quick` (iterating), `python tools/verify.py` (release), `--live` (installed game)
- Tests alone: `python tests/run_tests.py`
- From the checkout: `mrforge.cmd <command>`; installed: `mrforge <command>` (Install.ps1)
- Release archive: `python tools/build_release.py` -> `artifacts/`
- Live smoke: `mrforge selftest texture`, `mrforge selftest physics`, `mrforge selftest mesh --lobby`
- Remove the test mod from the game: `mrforge undeploy forge-v1-test`
- Log: `.mrforge/logs/mrforge.log` (one JSON line per CLI call with its errors, and per tool run)

## How to resume

1. Read `WORKSPACE_OWNERSHIP.md`, this file, `PLAN.md`, `LOCAL.md` (private).
2. Take the first task whose Status is not `complete`; run its Verify; record Evidence; update NEXT ACTION here.

## Log

- 2026-11-15 planning session; build session T01-T28 (v0.1.0 released), T30-T33 (v0.2.0).
- 2026-11-25 v1.0.0 session: game patched to 4066382; physics route, inflate/preview, unified build, live test mod.
- 2026-11-25 owner in-game look: mesh deformed -> v1.0.1 (root-bone scale + normals fixed, V-MESH bind pose).
- 2026-11-25 owner: mesh/texture OK in game, no lobby jiggle -> v1.1.0 lobby springs (UE headless, own plugin).
- 2026-11-25 owner: lobby chest jiggle works -> regions (butt, thighs), weight guard, v1.1.0 released.
- 2026-11-25 owner: sounds the RoR2 way (no Wwise download) -> v1.2.0 sound route (in-place PCM bank media).
- 2026-11-25 owner heard the test beep -> v1.2.0 released; animation-per-skin researched (lobby/MVP only).
- 2026-11-25 presentation pass: two defects found by running the README for real -> v1.2.1.
- 2026-11-30 game patched to 1.1.4117081 (changelist 4117081, S11.0): `mrforge sync` pulled the exact
  usmap (`5.3.2-4117081+++depot_marvel+S11.0_release-Marvel.usmap`, sha256 a8939319…a937) + AES key;
  `mrforge index` built 325025 packages / 41 containers in 7.2 s. doctor: usmap/index ok, texture/material/
  physics routes available again.
- 2026-12-01 owner: make the forge effortless for mesh/texture/jiggle edits -> v1.3.0 (rebase, regions, plan words).
- 2026-12-01 field report: tool copies moved to .mrforge\tools only -> v1.3.1 (setup self-copy fix, guidance).
- 2026-12-01 MSIX redirect repair: real AppData install, redirected copy retired, installer guard -> v1.3.2.
- 2026-12-02 Mantis mod handoff (5 field reports) -> v1.4.0 (new lobby blueprint, rig regions, slot fixes).
- 2026-12-03 game patched to 1.1.4159728; whole-project audit and upgrade -> v1.5.0.
- 2026-12-03 v1.5.0 released (tag on ca2e693, CI + CodeQL green, asset hashes verified).
- 2026-12-03 independent check of v1.5.0 failed on two points (errors without a fix, late redaction) -> v1.5.1 released (tag on ff2c1b1, CI + CodeQL green, asset hashes verified, live rerun pass).
- 2026-12-03 U16: old release snapshots pruned (kept 1.5.1 + 1.5.0).
- 2026-12-04 nine field lessons from a body/outfit/jiggle mod on 1032304 (two rejected versions, third accepted) folded in -> v1.6.0; knowledge doc `quality`.
- 2026-12-04 v1.6.0 released (tag on 15e4c02, CI + CodeQL green, asset hashes verified, verifier PASS, lessons folder empty).
- 2026-12-04 v1.6.1 released (tag on 56db6e4, CI + CodeQL green, asset hash a3d6ce09 verified, doctor exit 0; eight lessons closed).
- 2026-12-04 v1.6.2 released (tag on 1e02345, CI + CodeQL green, asset hash verified, doctor exit 0): vertex-colour rule in mesh check after the black-outline hands/feet report.
- 2026-12-04 four field lessons validated: lesson 1 (vertex-colour COL0) already shipped in 1.6.2; lessons 2+3 (knee-front region, light-line bright fill) folded into knowledge quality; lesson 4 (variant zip) built as `mrforge variant` -> v1.7.0.
- 2026-12-04 v1.7.0 released (tag on 5953cf3, CI + CodeQL green, asset sha256 cf56e318 verified, gate 148 tests, lessons folder empty).
- 2026-12-05 v1.7.1 committed locally (d5360dd: per-process fmcp configs, UJP/numpy knowledge) but not pushed; quick gate pass (148 tests).
- 2026-12-05 four lessons from the Tinsel Tail Acorn 0.5.0 audit validated against current code and folded in -> v1.7.1 completion (32e9527): Windows-job child lifetime + tree kill (live orphan UnrealEditor-Cmd PID 20444 terminated), variant entry hashes + stale-default warning, deterministic scope (retoc pack verified deterministic; UE cook varies), deploy-vanish doc note. Gate --live + mesh --lobby selftest pass @ 32e9527 (152 tests).
- 2026-12-05 v1.7.1 released (tag on e379ef2, CI + CodeQL green, asset sha256 89501e01 verified, doctor exit 0, lessons folder holds README only).
- 2026-12-05 external edits from the Angela mod session landed on main unreleased: 13a2998 import_mesh self-rename guard (validated: live UE naming probe, gate --live pass; mesh selftest interrupted by an owner-requested pause while that agent was still editing), 58ae280 + ba5dcaa v1.7.3 normals coverage skip + version mirrors.
- 2026-12-05 reviewed both edits, fixed the sampled=0 edge, folded five Angela-round lessons (conflicts, preview iteration, surface-pin, .co write-back, cleft spike known defect) -> 9b4b115; gate --live + mesh --lobby selftest (323.6 s) + live conflicts pass @ 9b4b115.
- 2026-12-05 v1.7.3 released (includes 1.7.2; tag on 171c8f9, CI + CodeQL green, asset sha256 e77a01cc verified, doctor exit 0, lessons folder holds README only).
- 2026-12-06 Project Galacta integration -> v1.7.4: installed container inspected (v1.5.0, 103 packages, 3 vanilla overrides), structs read back with UAssetTool, upstream modder docs folded into knowledge `project-galacta` + six facts + `galacta` plan route + doctor `project_galacta` check. Pre-change defect: `mrforge plan "make this skin work with Project Galacta skin swapper"` routed to texture.
- 2026-12-06 v1.7.4 released (tag on f620f05, CI + CodeQL green, asset sha256 d9339405 verified, Install.ps1 -Skills ok, installed mrforge 1.7.4 doctor exit 0 with `project_galacta` ok, 0 alerts, lessons folder holds README only).
