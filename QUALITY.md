# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.10.0
Commit: 17b2163 (v1.10.0 assessed on the release tree; stamped with the release commit after push)
Date: 2026-12-20
Assessor: maintainer agent session (release stage), from runs on the release tree: `python tools/verify.py --live` (201 tests, CLI contract, wheel, reproducible release archive, doctor, selftest texture/physics/sound on build 4228930), `mrforge selftest mesh --lobby` (286.6 s, V-MESH and V-BUILD pass), the export set of every catalogued skin diffed against the build index, live mesh export/blend/check/build on two skins (mech + pilot body meshes, a Patch-container skin, a lobby cook with repeated slot names), a second cook held off by the Unreal project lock, same-named weapon textures extracted apart, an independent verifier pass over the diff; CI + CodeQL on the release commit, the published assets downloaded and hash-checked, `Install.ps1 -Skills` and `mrforge doctor` through the installed launcher; not from memory of building it
Verdict: usable-with-gaps
Bar: the community Marvel Rivals modding toolchain it wraps and competes with as a workflow: repak-rivals/retoc (packing), UAssetGUI/UAssetToolRivals (asset edits), FModel (export), the Project Galacta companion app, and hand-run Unreal 5.3 cooking - none of which offers a scripted extract -> edit -> build -> validate -> package loop with evidence tiers

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 3 | run: `verify.py --live` (doctor + selftest texture/physics/sound on 1.1.4228930); run: `selftest mesh --lobby` (cook + validate, 2 meshes match vanilla bones, bind pose, slots); cmd: export sets of 324 catalogued skins against the 4228930 index: only the 7 two-body skins gain their pilot meshes, no Environment/IPAsset copy (an independent verifier caught that leak before release); run: a two-body skin exports all four body meshes (game + lobby) in 25 s, a skin whose mesh lives in the game-patch container exports, `--mesh` cooks one lobby mesh with 12 slots whose material refs equal vanilla. Gaps: nothing built on 4228930 looked at in game, `--new-match` not cooked in Unreal (offline test only), LOD0 only, no animation route, no Galacta authoring |
| Output quality (look, feel, sound, craft against the bar) | 3 | user: texture, mesh, lobby chest jiggle and sound confirmed in game on older builds; user: the last field body mod accepted with a chest bump left unsolved (VALIDATION.md field reports); compare: cooked meshes ship LOD0 vs vanilla's 4 |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | run: a failed build leaves a marker that `validate` (V-BUILD), `package` and `deploy` refuse; V-INPUTS fails after an edit without a rebuild; a second Unreal cook waits on the project lock and stops with UE_PROJECT_BUSY naming the holder, and a waiter that loses the race for a dead holder's lock puts the winner's lock back (test); ambiguous texture names refused with the full keys; collapsed-mesh seam check 6.9 s instead of timing out, equal to brute force (test); cmd: live `conflicts --mine` against 263 installed mods (1.9.x) |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify gate; lock and build marker each have one home (`util.file_lock`, `build` marker helpers). Weak: cli.py and mesh.py stay the largest modules |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: wheel 69 files with every package file, release archive reproducible; cmd: `Install.ps1 -Skills` + `mrforge doctor` `skill_copies` ok on this PC; cmd: published assets equal SHA256SUMS and the local build; knowledge pages and the skill cover `--mesh`, `--new-match`, texture keys, V-BUILD/V-INPUTS; public docs neutral (no project names, owner quotes or machine paths). Weak: `Install.ps1` refuses agent (MSIX) shells by design |
| Evidence (what was really run or seen, not assumed) | 4 | run: full + live gate and mesh selftest on the release tree; cmd: CI (Windows + Ubuntu x 3.11/3.14/3.15) and CodeQL on the release commit, alerts checked; file: VALIDATION.md v1.10.0 table. Python 3.11/3.15 and Linux only through CI |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No mod built on the current game build (1.1.4228930) has been looked at in game: load and gameplay tiers are unproven for this build.
- The last field body mod still shows a chest bump in game; the isolation test (rival jiggle-physics mods moved out of `~mods`) has not been run.
- Which of several mods shipping one package loads in game is unproven (assumption A3); `conflicts` reports a predicted winner labelled as such.
- Meshes cook with LOD0 only; requests for animation edits or Galacta-native skins have no build route.

## Not checked
- `phys springs --new-match` cooked through Unreal (offline test only).
- Linux and Python 3.11/3.15 locally (CI covers them).
- `mrforge clean --apply` against the real state folder (report only; the owner decides).
- Unreal-side failure paths beyond the project lock, and Wwise banks with metadata FX.

## Next to raise the score
- Owner: the A3 isolation test on the field body mod and an in-game look at a mod built on the current build (`mrforge check-load --confirm`): moves Works-as-asked and Output quality, the two 3s.
