# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.14.2
Commit: e22d792e3314
Date: 2026-12-29
Assessor: maintainer agent session, checked by a second agent. 1.14.1 reads from the skin blueprints which mesh a skin draws (all 298 skins without a mesh, VALIDATION.md v1.14.1), not reviewed by a second agent; 1.14.0 adds own copies of shared textures, recolour materials and V-SHARED, assessed from the VALIDATION.md v1.14.0 table (real game files) and `python tools/verify.py`; 1.13.0 works off eleven field notes; what it touches was re-assessed from the VALIDATION.md v1.13.0 table, with `mrforge selftest mesh --lobby` (exit 0, two meshes cooked in Unreal) and `python tools/verify.py` (exit 0); the rest stands from 1.11.0 (`python tools/verify.py --live`, exit 0 at 027bb11). Nothing was looked at in game by this release; the in-game evidence is that of earlier releases.
Verdict: usable-with-gaps
Bar: the community Marvel Rivals modding toolchain it wraps and competes with as a workflow: repak-rivals/retoc (packing), UAssetGUI/UAssetToolRivals (asset edits), FModel (export), the Project Galacta companion app, and hand-run Unreal 5.3 cooking - none of which offers a scripted extract -> edit -> build -> validate -> package loop with evidence tiers

| Dimension | Score | Evidence |
|---|---|---|
| Hex colours in `mat set` (1.14.2) | 4 | compare: `#387458` gives 0.039546, 0.174647, 0.097587, the numbers the game's own table pairs with that hex; a colour without alpha keeps the material's. Not checked: the colour in a match. |
| Works as asked (every requested feature, end to end) | 3 | run: `verify.py --live` (doctor + selftest texture/physics/sound on 1.1.4228930); run: `selftest mesh --lobby` (cook + validate, 2 meshes match vanilla bones, bind pose, slots); cmd: export sets of 324 catalogued skins against the 4228930 index: only the 7 two-body skins gain their pilot meshes, no Environment/IPAsset copy (an independent verifier caught that leak before release); run: a two-body skin exports all four body meshes (game + lobby) in 25 s, a skin whose mesh lives in the game-patch container exports, `--mesh` cooks one lobby mesh with 12 slots whose material refs equal vanilla. Gaps: nothing built on 4228930 looked at in game, `--new-match` not cooked in Unreal (offline test only), LOD0 only, no animation route, no Galacta authoring |
| Output quality (look, feel, sound, craft against the bar) | 3 | user: texture, mesh, lobby chest jiggle and sound confirmed in game on older builds; user: the last field body mod accepted with a chest bump left unsolved (VALIDATION.md field reports); compare: cooked meshes ship LOD0 vs vanilla's 4 |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: the predicted order of 263 installed mods equals the loader's own mount list; `doctor` names mods built for an older game; V-NAMES lists the names behind a body that was missing in a match and passes its fixed build; run: a rebase stopped in any step can be repeated (test); run: a failed build leaves a marker that `validate` (V-BUILD), `package` and `deploy` refuse; V-INPUTS fails after an edit without a rebuild; a second Unreal cook waits on the project lock and stops with UE_PROJECT_BUSY naming the holder, and a waiter that loses the race for a dead holder's lock puts the winner's lock back (test); ambiguous texture names refused with the full keys; collapsed-mesh seam check 6.9 s instead of timing out, equal to brute force (test); cmd: live `conflicts --mine` against 263 installed mods (1.9.x) |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify gate; lock and build marker each have one home (`util.file_lock`, `build` marker helpers). Weak: cli.py and mesh.py stay the largest modules |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: wheel 69 files with every package file, release archive reproducible; cmd: `Install.ps1 -Skills` + `mrforge doctor` `skill_copies` ok on this PC; cmd: published assets equal SHA256SUMS and the local build; knowledge pages and the skill cover `--mesh`, `--new-match`, texture keys, V-BUILD/V-INPUTS; public docs neutral (no project names, owner quotes or machine paths). Weak: `Install.ps1` refuses agent (MSIX) shells by design |
| Evidence (what was really run or seen, not assumed) | 4 | run: full + live gate and mesh selftest on the release tree; cmd: VALIDATION.md v1.11.0 table; CI and CodeQL green on e64a6f4. `--live` and the mesh selftest last ran on 1.11.0. Python 3.11/3.15 and Linux only through CI |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No mod built on the current game build (1.1.4228930) has been looked at in game: load and gameplay tiers are unproven for this build.
- The last field body mod still shows a chest bump in game; the isolation test (rival jiggle-physics mods moved out of `~mods`) has not been run.
- The load-order rule was measured with Project Galacta mounting the mods; without it the order is not measured.
- Which skins draw a mesh is read from the game's blueprints and has not been compared with the game on screen.
- Meshes cook with LOD0 only; requests for animation edits or Galacta-native skins have no build route.

## Not checked
- `phys springs --new-match` cooked through Unreal (offline test only).
- `verify.py --live` since 1.11.0 (its texture, physics and sound selftests).
- Linux and Python 3.11/3.15 locally (CI covers them).
- `mrforge clean --apply` itself (its reproducible items were removed by hand on 2026-12-22; old-build caches wait for the owner, PLAN O1).
- A rendered `mesh preview` with the 1.11.0 numbers and the five 1.12.0 views, and a `phys springs` cook on an edited mesh.
- The folded-pose donor recipe in game (its source project passed `mesh check` and a ray test only).
- Unreal-side failure paths beyond the project lock, and Wwise banks with metadata FX.

## Next to raise the score
- Owner: an in-game look at a mod built on the current build (`mrforge check-load --confirm`): moves Works-as-asked and Output quality, the two 3s.
