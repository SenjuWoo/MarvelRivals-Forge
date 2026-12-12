# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.8.2
Commit: e1dbe51
Date: 2026-12-08
Assessor: maintainer agent session, from runs in this session (full gate, live gate, four live selftests, timing script, live clean report) plus an independent Sonnet verifier pass; not from memory of building it
Verdict: usable-with-gaps
Bar: the community Marvel Rivals modding toolchain it wraps and competes with as a workflow: repak-rivals/retoc (packing), UAssetGUI/UAssetToolRivals (asset edits), FModel (export), the Project Galacta companion app, and hand-run Unreal 5.3 cooking - none of which offers a scripted extract -> edit -> build -> validate -> package loop with evidence tiers

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 3 | run: `verify.py --quick --live` @ 01768c3 (doctor + selftest texture/physics/sound pass), `selftest mesh --lobby` pass @ 01768c3; seen: owner in-game looks on older builds (texture/mesh, lobby springs, sound). Gaps: nothing built on 1.1.4159728 looked at in game, LOD0 only, no animation route, no Galacta authoring |
| Output quality (look, feel, sound, craft against the bar) | 3 | user: owner confirmed texture, mesh, lobby chest jiggle and the sound beep in game (2026-11-25); compare: cooked meshes ship LOD0 vs vanilla's 4; butt/thigh springs and in-match chains never looked at |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | run: 164 tests incl. error-fix guard, interrupt, unreadable pak, another forge project's deploy folder; run: live V-CONFLICT now names the overlapping deployed test mod; cmd: job-object tree kill (ProcessLifetime tests), no orphan UE after the mesh selftest |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: verify gate; diff 8c3d4e8..95af8a2 removed the duplicated zip writer and dead fallback; verifier read the diff. Weak: cli.py ~1200 and mesh.py ~1050 lines |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: wheel 69 files with every package file, release archive reproducible (`verify.py`); file: README/AGENTS/SKILL list every command; weak: `Install.ps1` refuses agent (MSIX) shells by design |
| Evidence (what was really run or seen, not assumed) | 4 | run: full gate, live gate and four live selftests this session; cmd: timing script median of 9 before/after; file: PLAN.md rows carry `cmd: @ sha exit=` evidence; VALIDATION.md 1.8.0 table; before/after timings measured; Python 3.11/3.15 and Linux only through CI |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No mod built on the current game build (1.1.4159728) has been looked at in game: load and gameplay tiers are unproven for this build.
- Meshes cook with LOD0 only; at distance the game has no lower LODs for an edited mesh.
- Requests for animation edits or Galacta-native skins have no build route (knowledge and detection only).

## Not checked
- Linux and Python 3.11/3.15 locally (no WSL/other interpreter on the build machine; CI covers them).
- `mrforge clean --apply` against the real state folder (report only; the owner decides).
- Unreal-side failure paths (fatal skeleton rename) - only the success path runs in `selftest mesh --lobby`.
- Wwise banks with metadata FX (stride unverified; no sample bank had them).

## Next to raise the score
- Deploy the rebuilt test mod and have the owner look at it in game on 1.1.4159728 (`mrforge check-load --confirm`): moves Works-as-asked and Output quality, the two 3s.
