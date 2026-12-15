# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.9.0
Commit: f468bfc
Date: 2026-12-15
Assessor: maintainer agent session (release stage), from runs on the release commit: `python tools/verify.py` and `--quick --live` (tests, CLI contract, wheel, reproducible release archive, doctor, selftest texture/physics/sound on build 4190311), CI + CodeQL on f468bfc, the published assets downloaded and hash-checked, `Install.ps1 -Skills` and `mrforge doctor` on this PC; the audit build pass before it measured listing sizes and ran live read-only `conflicts --mine`; not from memory of building it
Verdict: usable-with-gaps
Bar: the community Marvel Rivals modding toolchain it wraps and competes with as a workflow: repak-rivals/retoc (packing), UAssetGUI/UAssetToolRivals (asset edits), FModel (export), the Project Galacta companion app, and hand-run Unreal 5.3 cooking - none of which offers a scripted extract -> edit -> build -> validate -> package loop with evidence tiers

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 3 | run: `verify.py --live` (doctor + selftest texture/physics/sound pass on 1.1.4190311); run: add-chain + set builds and validates (was PHYS_READBACK_FAILED in the field); seen: owner in-game looks on older builds (texture/mesh, lobby springs, sound). Gaps: nothing built on 4190311 looked at in game, `selftest mesh --lobby` not re-run since 1.8.0, LOD0 only, no animation route, no Galacta authoring |
| Output quality (look, feel, sound, craft against the bar) | 3 | user: Tinsel Tail Acorn 0.6.4 accepted as-is with the in-game breast bump unsolved ("its ok quality that I deemed so", VALIDATION.md field reports); user: texture, mesh, lobby chest jiggle and sound beep confirmed in game (2026-11-25); compare: cooked meshes ship LOD0 vs vanilla's 4 |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | run: verify test suite incl. composed physics readback with a corrupted readback still caught, rebase with gone edited/unedited packages, conflicts with rival providers, PermissionError rename retry, scan retry; cmd: live `conflicts --mine` against 263 installed mods |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify gate; the stamped contract block removed from two files (one home); finished PLAN rows archived. Weak: cli.py 1331 and mesh.py 1060 lines |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: wheel 69 files with every package file, release archive reproducible and holding every file the docs name (test); cmd: `Install.ps1 -DryRun` and `Install.ps1 -Skills` under Windows PowerShell 5.1 exit 0 (CI runs the first install there too), doctor `skill_copies` ok; cmd: published v1.9.0 assets equal SHA256SUMS and the local build; file: AGENTS.md contract claims each covered by a test. Weak: `Install.ps1` refuses agent (MSIX) shells by design |
| Evidence (what was really run or seen, not assumed) | 4 | run: full + live gate on f468bfc; cmd: CI (Windows + Ubuntu x 3.11/3.14/3.15) and CodeQL green on f468bfc, alerts 0; cmd: listing sizes measured on this PC; file: VALIDATION.md v1.9.0 table. Python 3.11/3.15 and Linux only through CI |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Tinsel Tail Acorn (1032304): the in-game breast bump is unsolved; the owner accepted the mod as-is ("still has the exact same bump model bug ingame. Anyways its good enough for now"). Next step on that project: in-game screenshot + rival-physics isolation test, not another sculpt.
- Which of several mods shipping one package loads in game is unproven (assumption A3); `conflicts` reports a predicted winner labelled as such.
- No mod built on the current game build (1.1.4190311) has been looked at in game: load and gameplay tiers are unproven for this build.
- Meshes cook with LOD0 only; requests for animation edits or Galacta-native skins have no build route.

## Not checked
- `mrforge selftest mesh --lobby` on this version (UE headless cook, ~6 min; out of this pass's limits).
- Linux and Python 3.11/3.15 locally (CI covers them).
- `mrforge clean --apply` against the real state folder (report only; the owner decides).
- Unreal-side failure paths and Wwise banks with metadata FX.

## Next to raise the score
- Owner: the A3 isolation test on Tinsel Tail Acorn (move the rival jiggle packs out of `~mods`, relaunch, screenshot) and an in-game look at a mod built on 4190311 (`mrforge check-load --confirm`): moves Works-as-asked and Output quality, the two 3s.
