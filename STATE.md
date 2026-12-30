# STATE

Latest change, 1.14.2 (2026-12-29): see the top of `CHANGELOG.md`; evidence in `QUALITY.md`. The open rows of the audit of that day are in the bundle's `PLAN.md` (T01).

Version: 1.14.2, released. History: CHANGELOG.md and git tags; evidence: VALIDATION.md.
Updated: 2026-12-29
Last known good: v1.14.2 (e22d792), published 2026-12-29: CI run 52643731838 and CodeQL 52643730663 green, 0 open alerts, zip sha256 `41b7105a802ca6cb2a92108e1432de2fe1e777203640f32bf68c89fb33106cdb` equal after download. `Install.ps1 -Skills` is open (needs a normal terminal). Rollback: v1.14.1 (02cfe66).
Game build verified: 1.1.4265000 (packages read back from it; 1.1.4228930 for the selftests and cooks).

## Goal

A GitHub repository an agent can be pointed at to make Marvel Rivals skin mods efficiently: CLI `mrforge`,
pinned tools, facts from the installed game, build -> validate -> package -> deploy with tiered evidence.

## What works (current truth)

- Routes: texture, material, physics (in-match KawaiiPhysics chains, limits), physics-lobby (springs rebuilt in
  UE 5.3.2 with the MrforgeAnimTools plugin, `--new-lobby`; `--new-match` for an in-match mesh without one, built,
  not seen in game), mesh (fmodel-mcp export of every body mesh or `--mesh` picks, Blender, UE 5.3.2 import + cook
  one at a time across projects, seam/vertex-colour/bind-pose checks), sound (in-place PCM media in the skin's Wwise banks, pak-only mods),
  variant zips, own copies of shared textures and recolour materials (`tex own`, `mat copy-to`, V-SHARED), rebase after a game patch, Project Galacta detection + knowledge (no Galacta authoring).
- Agent surface: AGENTS.md is the contract; listings brief under 8 KB with `--full`; usage errors carry `next`;
  doctor reports installed-skill drift by content hash.
- Seen in game by the owner: texture + mesh (v1.0.1), lobby chest springs (v1.1.0), sound beep (v1.2.0).
- Gate: `python tools/verify.py` (counts: see its output). CI: Ubuntu x Python 3.11 + 3.15, Windows x 3.15,
  toolchain probes, Install (first run under Windows PowerShell 5.1)/Uninstall; CodeQL default
  setup; Dependabot (actions + pip).

## Not done / open limits

- In game: nothing built on 4190311, 4228930 or 4265000 has been looked at; butt/thigh springs and in-match chains never looked at.
- Load-order rule measured with Project Galacta mounting the mods only (PLAN A3).
- In-game chest "bump" on a 1032304 field mod unsolved; owner accepted the mod as-is (VALIDATION.md field reports).
- LOD0-only cooked meshes, no animation route, no Galacta authoring, Wwise metadata-FX stride unverified, Unreal
  failure paths only success-tested (PLAN ideas F1-F5).
- `Install.ps1` refuses shells started by a packaged desktop app (decision D33).
- Python 3.11 and 3.15 are covered by CI only (this PC runs 3.14).

## NEXT ACTION

Before the next change, with the game closed: `python tools/verify.py --live`, `mrforge selftest mesh --lobby` and one rendered `mesh preview` of a lobby mesh. The open
PLAN rows need the owner (load order without Galacta, in-game look on the current
build, clean, old projects; the projects under `projects/` are still on build 4159728 and are rebased only if kept).
After the next game patch: `mrforge doctor` (DOCTOR_USMAP), `mrforge sync`, `mrforge index`, `mrforge rebase` in each project, `python tools/verify.py --live`. Tool pin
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
