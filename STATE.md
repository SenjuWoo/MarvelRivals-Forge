# STATE

Version: 1.9.3 (AGENTS.md learning loop; retoc-rivals-cli v4.3.0 pin since 1.9.1). Last release: v1.9.3
(41492d6). History: CHANGELOG.md and git tags.
Updated: 2026-12-18
Last known good: v1.9.3 (41492d6), an AGENTS.md-only change over 1.9.2, 2026-12-18: `tests/test_docs.py` and
`tests/test_agent_contract.py` pass locally (12), CI (13 jobs) + CodeQL green on 41492d6, 0 open alerts, published
zip hash-checked and byte-equal to `artifacts/`, `Install.ps1 -Skills -SkipTests` (from the app's Terminal panel)
and `mrforge doctor` through the installed launcher exit 0 (1.9.3, skill copies match the source). The last full
and live gate ran on v1.9.2 (df63e65, build 4228930). `selftest mesh --lobby` last passed on 1.8.0 (01768c3,
build 4159728).
Game build verified: 1.1.4228930 (Season 11.5, patch of 2026-12-17; mapping + index synced, live gate passes
with retoc-rivals-cli 4.3.0).

## Goal

A GitHub repository an agent can be pointed at to make Marvel Rivals skin mods efficiently: CLI `mrforge`,
pinned tools, facts from the installed game, build -> validate -> package -> deploy with tiered evidence.

## What works (current truth)

- Routes: texture, material, physics (in-match KawaiiPhysics chains, limits), physics-lobby (springs rebuilt in
  UE 5.3.2 with the MrforgeAnimTools plugin, `--new-lobby`), mesh (fmodel-mcp export, Blender, UE 5.3.2 import +
  cook, seam/vertex-colour/bind-pose checks), sound (in-place PCM media in the skin's Wwise banks, pak-only mods),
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
- Tinsel Tail Acorn in-game breast "bump" unsolved; owner accepted the mod as-is (VALIDATION.md field reports).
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
- Retuning in-match chains to `firm` against an unproven load-order winner: no in-game change (Tinsel Tail Acorn
  0.6.4); isolate the winner first.

## How to resume

1. Read `WORKSPACE_OWNERSHIP.md`, this file, `PLAN.md`, `LOCAL.md` (private).
2. Take the first PLAN row whose Status is `pending`; run its Verify; record Evidence; update NEXT ACTION here.
