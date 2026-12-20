# STATE

Version: 1.10.0 (field lessons: multi-body meshes, `mesh export --mesh`, Patch container, seam speed, duplicate
slot names, folder-keyed textures, `--new-match`, UE project lock, failed-build marker). Last release: v1.10.0
(3a5ec3b). History: CHANGELOG.md and git tags.
Updated: 2026-12-20
Last known good: v1.10.0 (3a5ec3b): `python tools/verify.py --live` exit 0 (204 tests), `selftest mesh --lobby`
exit 0 (286.6 s), CI + CodeQL green, alerts 0, published assets equal SHA256SUMS and the local build,
`Install.ps1 -Skills` + `mrforge doctor` ok (skill copies match). Live on build 4228930: Peni 1042001 exports 4
body meshes (mech + pilot, game + lobby); a 91,376-vertex 0.5 mm speck summarises in 6.9 s; same-named weapon
textures extract under 3 keys; 1062001 exports from the Patch container; the duplicate-slot lobby mesh cooks with
all 12 slot material refs equal to vanilla; a second build stops with UE_PROJECT_BUSY. Details: VALIDATION.md.
Game build verified: 1.1.4228930 (Season 11.5, patch of 2026-12-17; mapping + index synced, live gate passes
with retoc-rivals-cli 4.3.0).

## Goal

A GitHub repository an agent can be pointed at to make Marvel Rivals skin mods efficiently: CLI `mrforge`,
pinned tools, facts from the installed game, build -> validate -> package -> deploy with tiered evidence.

## What works (current truth)

- Routes: texture, material, physics (in-match KawaiiPhysics chains, limits), physics-lobby (springs rebuilt in
  UE 5.3.2 with the MrforgeAnimTools plugin, `--new-lobby`; `--new-match` for an in-match mesh without one, built,
  not seen in game), mesh (fmodel-mcp export of every body mesh or `--mesh` picks, Blender, UE 5.3.2 import + cook
  one at a time across projects, seam/vertex-colour/bind-pose checks), sound (in-place PCM media in the skin's Wwise banks, pak-only mods),
  variant zips, rebase after a game patch, Project Galacta detection + knowledge (no Galacta authoring).
- Agent surface: AGENTS.md is the contract; listings brief under 8 KB with `--full`; usage errors carry `next`;
  doctor reports installed-skill drift by content hash.
- Seen in game by the owner: texture + mesh (v1.0.1), lobby chest springs (v1.1.0), sound beep (v1.2.0).
- Gate: `python tools/verify.py` (counts: see its output). CI: Windows + Ubuntu x Python 3.11 + 3.14 + 3.15,
  toolchain probes, Install (first run under Windows PowerShell 5.1)/Uninstall, release archive; CodeQL default
  setup; Dependabot (actions + pip).

## Not done / open limits

- In game: nothing built on 4190311 or 4228930 has been looked at; butt/thigh springs and in-match chains never looked at.
- Load-order winner rule (assumption A3) unproven; `conflicts` labels its `predicted_winner` as such.
- In-game chest "bump" on a 1032304 field mod unsolved; owner accepted the mod as-is (VALIDATION.md field reports).
- LOD0-only cooked meshes, no animation route, no Galacta authoring, Wwise metadata-FX stride unverified, Unreal
  failure paths only success-tested (PLAN ideas F1-F5).
- `Install.ps1` refuses shells started by a packaged desktop app (decision D33).
- Python 3.11 and 3.15 are covered by CI only (this PC runs 3.14).

## NEXT ACTION

No `pending` PLAN row: the open rows need the owner (A3 isolation test, in-game look on the current build,
clean, old projects; the projects under `projects/` are still on build 4159728 and are rebased only if kept). Take the first `pending` row once one exists. After the next game patch: `mrforge doctor` (DOCTOR_USMAP),
`mrforge sync`, `mrforge index`, `mrforge rebase` in each project, `python tools/verify.py --live`. Tool pin
updates: `upstreams.json` (checked by the bundle's update watch), then `tools.lock.json` (tag + both hashes),
`mrforge setup`, `python tools/verify.py --live`.

## Build / run

- Gate: `python tools/verify.py --quick` (iterating), `python tools/verify.py` (release), `--live` (installed game)
- Tests alone: `python tests/run_tests.py`
- From the checkout: `mrforge.cmd <command>`; installed: `mrforge <command>` (Install.ps1)
- Release: AGENTS.md, "Developing the forge" (the one documented path)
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
- Retuning in-match chains to `firm` against an unproven load-order winner: no in-game change (1032304 field mod
  0.6.4); isolate the winner first.

## How to resume

1. Read `WORKSPACE_OWNERSHIP.md`, this file, `PLAN.md`, `LOCAL.md` (private).
2. Take the first PLAN row whose Status is `pending`; run its Verify; record Evidence; update NEXT ACTION here.
