# STATE

Version: 1.8.0 (audit release: conflict scans see mesh packages and other forge projects, `mrforge clean`,
`mrforge selftest sound`, cached tool probes, Python 3.11+). History: CHANGELOG.md and git tags.
Updated: 2026-12-08
Last known-good release: v1.7.4 (tag on f620f05; CI + CodeQL green on the tagged commit; asset sha256 d9339405
verified); previous v1.7.3. v1.8.0 is in release (PLAN.md V13).
Game build verified: 1.1.4159728 (mapping + index synced 2026-12-03)

## Goal

A GitHub repository an agent can be pointed at to make Marvel Rivals skin mods efficiently: CLI `mrforge`,
pinned tools, facts from the installed game, build -> validate -> package -> deploy with tiered evidence.

## What works (current truth)

- Routes: texture, material, physics (in-match KawaiiPhysics chains, limits), physics-lobby (springs rebuilt in
  UE 5.3.2 with the MrforgeAnimTools plugin, `--new-lobby`), mesh (fmodel-mcp export, Blender, UE 5.3.2 import +
  cook, seam/vertex-colour/bind-pose checks), sound (in-place PCM media in the skin's Wwise banks, pak-only mods),
  variant zips, rebase after a game patch, Project Galacta detection + knowledge (no Galacta authoring).
- Seen in game by the owner: texture + mesh (v1.0.1), lobby chest springs (v1.1.0), sound beep (v1.2.0).
- Live on build 4159728 this session (1.8.0 tree): doctor exit 0, selftest texture, physics and sound pass;
  `mrforge clean` report (121.6 MB reclaimable: builds 4042190 + 4066382, 44 files of exited processes, an
  unpinned repak-gui folder) - not applied, owner decides.
- Gate: `tools/verify.py` (159 tests in 9 modules, CLI contract 57 commands, wheel contents, reproducible release
  archive, `--live`). CI: Windows + Ubuntu x Python 3.11 + 3.15, toolchain probes, Install/Uninstall, release
  archive; CodeQL.

## Not done / not verified

- In game: nothing built on 4159728 has been looked at (test mod rebuilt, not redeployed); butt/thigh springs and
  the in-match chains were never looked at.
- The Unreal-side failure paths of 1.5.0 (fatal skeleton rename, MRFORGE_JSON on exceptions) are exercised by
  `mrforge selftest mesh --lobby` only on the success path.
- Wwise metadata-FX stride (6 bytes) in the bank parent parser is unverified: no sample bank had metadata FX.
- Skin names: the upstream table stops at 447 of the 833 skin folders in the build; newer skins show their id only.
- Cooked meshes have LOD0 only (vanilla 4); LOD import/generation not built.
- Galacta authoring (`GAL_ModSkinConfig`/`GAL_ModVFXConfig` from `build`) not built.
- Animation route (per-skin lobby/MVP animations) not built.
- `Install.ps1` refuses shells started by a packaged desktop app (decision D33).
- Python 3.11 and 3.15 are covered by CI only (this PC runs 3.14).
- `artifacts/` keeps the current release zip plus the previous one as rollback, and the receipt files.

## NEXT ACTION

v1.8.0 release (PLAN.md V12-V13): full gate, push, CI green on the exact commit, tag, release assets verified,
alerts, Install.ps1, doctor. After the next game patch: `mrforge doctor` (DOCTOR_USMAP), `mrforge sync`,
`mrforge index`, `mrforge rebase` in each project, `python tools/verify.py --live`.

## Build / run

- Gate: `python tools/verify.py --quick` (iterating), `python tools/verify.py` (release), `--live` (installed game)
- Tests alone: `python tests/run_tests.py`
- From the checkout: `mrforge.cmd <command>`; installed: `mrforge <command>` (Install.ps1)
- Release archive: `python tools/build_release.py` -> `artifacts/`
- Live smoke: `mrforge selftest texture|physics|sound`, `mrforge selftest mesh --lobby` (~6 min)
- Disk: `mrforge clean` (report), `mrforge clean --apply`
- Remove the test mod from the game: `mrforge undeploy forge-v1-test`
- Log: `.mrforge/logs/mrforge.log` (one JSON line per CLI call with its errors, and per tool run)

## Dead ends

- Loose-folder conversion for mesh export instead of fmodel-mcp: fails (tested, decision D6).
- FBX in metres (cooked root bone scale 100) plus recomputed normals: mesh collapsed onto its bones in game
  (v1.0.1 root cause; centimetre FBX + imported normals fixed it).
- A shared fmodel-mcp `config.json` across concurrent sessions: one server opened another session's inputRoots.
- Single-alternation keyword regex for `plan` scoring: changes scores when keywords overlap ("chest" vs
  "chest size"); per-keyword matching kept (1.8.0 audit).

## How to resume

1. Read `WORKSPACE_OWNERSHIP.md`, this file, `PLAN.md`, `LOCAL.md` (private).
2. Take the first task whose Status is not `complete`; run its Verify; record Evidence; update NEXT ACTION here.

## Log (latest)

- 2026-12-06 v1.7.4 released (tag on f620f05, CI + CodeQL green, asset sha256 d9339405 verified, Install.ps1 -Skills
  ok, doctor exit 0, 0 alerts).
- 2026-12-08 whole-project audit (PLAN.md v1.8.0, findings under Decisions): V01-V11 fixed in 0a98ab4, 6a010e4,
  6aaaf1f, 588099b; local backroom model second opinion agreed with the ranking.
