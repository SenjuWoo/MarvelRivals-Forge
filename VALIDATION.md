# VALIDATION

Evidence per tier. `static`, `build`, `package` are proven by the forge; `load` and `gameplay` only by an in-game
look (`mrforge check-load --confirm`). "live" = run on the build machine against the installed game and tools.

## v1.10.0 - 2026-12-20 (lessons round: body meshes, cook safety, build state; game build 1.1.4228930; released at 3a5ec3b)

| Check | Result | How |
|---|---|---|
| Defects reproduced first | the game-patch container refused as a vanilla-view leak (old code, stashed), IPAsset copies matched as body meshes, a waiter deleting a lock another waiter had just taken, a hero-name prefix dropped without a word boundary: each new test failed before its fix and passes after; the other lesson fixes came with new tests | unittest |
| Body meshes | mech + pilot skin: 4 body meshes (game + lobby) exported in 25 s, blended (132,907 / 183,624 / 91,376 / 96,330 vertices), `mesh check` all clean in 4.7 s; export sets of 324 catalogued skins diffed against the 4228930 index: only the 7 two-body skins gain their pilot meshes, skins without a lobby mesh no longer ask for one, no Environment/IPAsset copy | live, this PC |
| Patch container | a skin whose body mesh ships in `Patch_-Windows_1.1.4228930_P.utoc` exports through the vanilla view | live |
| `--mesh` + repeated slots | `mesh export --mesh SK_..._Lobby`, blend, `mesh build` ok in 73.6 s: V-MESH ok, bind pose equal, 12 slots, every material ref of the cooked mesh equal to vanilla (repeated game slot names bound by index) | live |
| Unreal project lock | a second `mesh build` from another project while a cook ran, `MRFORGE_UE_LOCK_WAIT=5`: stopped after 6.2 s with UE_PROJECT_BUSY naming the holder and marked its dist incomplete | live |
| Seam check speed | a collapsed 91,376-vertex mesh (all within 0.5 mm): Blender summary 6.9 s, 1 group; results equal to the all-pairs version (test) | live + unittest |
| Texture keys | three same-named weapon textures extract to three keys with distinct PNGs; `tex hue` with the bare name stops with TEXTURE_AMBIGUOUS listing the keys | live |
| Mesh selftest | `mrforge selftest mesh --lobby` exit 0 in 286.6 s: static, build, package pass; V-BUILD, V-INPUTS, V-MESH (2 meshes match vanilla bones, bind pose, normals, slots, tags) | live |
| Release gate | `python tools/verify.py --live` exit 0 on the release tree (tests, CLI contract, wheel, reproducible archive, doctor, selftest texture/physics/sound) | this PC |
| Independent review | a verifier pass over the diff found the IPAsset match, the lock takeover race and a hero-prefix match without a word boundary; all three fixed with tests first | review |
| CI catch (9894937) | Windows CI failed the lock re-entrance test: the lock key was the path as given before its folder existed and the resolved path after, so a nested acquire on a runner with 8.3 temp names waited on its own process. Reproduced here with a relative path, test added, key now always the resolved path; Ubuntu jobs, CodeQL and the other checks were green | CI 50670354454, unittest |
| Release gate (3a5ec3b) | `python tools/verify.py --live` exit 0: 204 tests in 10 modules, CLI contract 14 calls, wheel 69 files, archive reproducible (sha256 b8883889...70e1), live: doctor build 4228930, selftest texture, physics, sound | this PC |
| CI + CodeQL (3a5ec3b) | CI 50670815087 green (Windows + Ubuntu x 3.11/3.14/3.15, toolchain, install, release archive); CodeQL 50670814045 green; open Dependabot / code-scanning / secret-scanning alerts: 0 / 0 / 0 | gh run list --commit, gh api alerts |
| Release assets | v1.10.0: `MarvelRivals-Forge-1.10.0.zip` (sha256 b8883889...70e1), `SHA256SUMS`, `manifest.json`, `build-receipt.json` (commit 3a5ec3b, dirty false); downloaded copies equal SHA256SUMS and the local build; zip matches manifest (114 files, hashes equal); the skill in the zip reads `version: 1.10.0`; no personal names or machine paths in the zip | gh release download + sha256 |
| Install on this PC | `Install.ps1 -Skills` from a normal terminal exit 0 (its tests 204 ok, both skill copies written); installed launcher `mrforge doctor` ok, version 1.10.0, `skill_copies` ok (2 copies match the source by content hash); the one warn is `flagged_mods` (15 installed third-party mods) | installed launcher |
| Not run | `phys springs --new-match` cooked in Unreal (offline test only); load / gameplay tiers | owner |

## v1.9.2 - 2026-12-17 (skill fix; game build 1.1.4228930; released at df63e65)

| Check | Result | How |
|---|---|---|
| Defect | the shipped 1.9.1 skill heading read `mrforge 1.9.0` while its `version:` line read 1.9.1; the extended `test_version_mirrors` failed on it (`'1.9.0'` not the package version) before the fix and passes after | unittest test_docs |
| Release gate (df63e65) | `python tools/verify.py --live` exit 0: 187 tests in 10 modules, CLI contract 14 calls, wheel 69 files, archive reproducible (sha256 ba82624d...7d56), live: doctor build 4228930, selftest texture, physics, sound | this PC, 2026-12-17 |
| CI + CodeQL (df63e65) | CI 50217116400 green (Windows + Ubuntu x 3.11/3.14/3.15, toolchain, install, release archive); CodeQL 50217115402 green; open Dependabot / code-scanning / secret-scanning alerts: 0 / 0 / 0 | gh run list --commit, gh api alerts |
| Release assets | v1.9.2: `MarvelRivals-Forge-1.9.2.zip` (sha256 ba82624d...7d56), `SHA256SUMS`, `manifest.json`, `build-receipt.json` (commit df63e65, dirty false); downloaded copies equal SHA256SUMS and the local build; zip matches manifest (114 files, none missing or extra, hashes equal); the skill in the zip reads `version: 1.9.2` and `(mrforge 1.9.2)` | gh release download + sha256 |
| Install on this PC | `Install.ps1 -Skills` exit 0 (its tests 187 ok, both skill copies written); installed launcher `mrforge version` 1.9.2, `mrforge doctor` exit 0 with `skill_copies` ok (2 copies match the source by content hash); the one warn is `flagged_mods` (15 installed third-party mods the game reports) | installed launcher |
| Upstream watch | `upstream_watch.py scan --no-discover --no-catalog`: every marvelrivals-forge row current or manual (retoc-rivals-cli v4.3.0 current), none pending or unknown | this PC |
| Not run | `selftest mesh --lobby` (UE headless cook); load / gameplay tiers; rebase of the old projects (still on 4159728, PLAN O2) | owner |

## v1.9.1 - 2026-12-17 (pin update; game build 1.1.4228930; released at 1357f8e)

| Check | Result | How |
|---|---|---|
| Upstream read | retoc-rivals-cli v3.11.1 -> v4.3.0: release notes 4.0.0, 4.1.1, 4.2.0, 4.3.0 and the 31-commit compare read; CLI changes are `pack --vanilla-reference-dir` and companion-file reporting, the rest is repak-gui | gh release view, gh api compare |
| New asset | `retoc-rivals-cli-x86_64-pc-windows-msvc.zip` sha256 5a476647...dbc36 equals the release `.sha256` and the GitHub digest; exe sha256 ddb344d3...b5f88; `--version` prints `retoc-rivals-cli 4.3.0`; `info --help` and `manifest --help` identical to 3.11.1, `pack --help` adds one option | download + probe on this PC |
| Setup | `mrforge setup` exit 0: retoc v4.3.0 downloaded and hash-checked, the other five pins unchanged | this PC |
| Game patch | doctor found build 4228930 (no mapping); `mrforge sync` exit 0 (exact usmap S11.5 4228930), `mrforge index` exit 0 (333469 packages, 40 containers, 6 s) | this PC |
| Live tools | `mods list --refresh` exit 0: 263 installed mods read with retoc 4.3.0 `info` + `manifest --filters`, 15 flagged as before | this PC |
| Skin table | upstream head dd869ddd: `character_data.json` is the same blob (ba46f784) as at the vendored commit 01fdcfd; its 447 skin ids equal `skins.json` | gh api contents, re-read |
| CI probes | toolchain job reads expected probe output from `tools.lock.json`; new test fails on the old workflow and passes now; CI log: `probes ok: retoc-rivals-cli, uassettool, fmodel-mcp` | test_workflow_probes_follow_the_lock, CI run 50214281688 |
| Release gate (1357f8e) | `python tools/verify.py --live` exit 0: 187 tests in 10 modules, CLI contract 14 calls, wheel 69 files, archive reproducible (sha256 4516ce8f...0a21), live: doctor build 4228930, selftest texture, physics, sound (packs with retoc 4.3.0) | this PC, 2026-12-17 |
| CI + CodeQL (1357f8e) | CI 50214281688 green (Windows + Ubuntu x 3.11/3.14/3.15, toolchain, install, release archive); tag run 50214591648 green; CodeQL 50214282005 green (python, actions, c-cpp, csharp); open Dependabot / code-scanning / secret-scanning alerts: 0 / 0 / 0 | gh run list --commit, gh api alerts |
| Release assets | v1.9.1: `MarvelRivals-Forge-1.9.1.zip` (sha256 4516ce8f...0a21), `SHA256SUMS`, `manifest.json`, `build-receipt.json` (commit 1357f8e, dirty false); downloaded copies equal SHA256SUMS and the local build; zip matches manifest (114 files, none missing or extra, hashes equal) | gh release download + sha256 |
| Install on this PC | not re-run: `Install.ps1 -Skills` stopped with exit 3 in an agent shell (redirected LOCALAPPDATA, decision D33; nothing changed). The existing launcher runs this checkout's venv: `mrforge version` 1.9.1, `mrforge doctor` exit 0 (toolchain 7 ok, data 3 ok); `skill_copies` warns until the installer re-copies the skill (only the `version:` line differs) | installed launcher |
| Not run | `selftest mesh --lobby` (UE headless cook); load / gameplay tiers; rebase of the old projects (still on 4159728, owner decides keep or delete, PLAN O2) | owner |

## v1.9.0 - 2026-12-15 (audit release; game build 1.1.4190311; released at f468bfc)

| Check | Result | How |
|---|---|---|
| Baseline (v1.8.2 @ e4b7bd7) | gate exit 0 (168 tests in 10 modules, 57 commands, wheel 69 files, release reproducible); live gate exit 0 on build 4190311 (doctor, selftest texture, physics, sound) | audit run, 2026-12-15 |
| Phys readback (R1) | add-chain `jiggle` + `set Radius 5` builds and V-PHYS passes; a readback that lost the set still fails naming `Radius = 2.0, expected 5.0`; a `set` recorded before a chain was added does not count for it | tests, synthetic Post_X_Physics |
| Rebase gone package (R2) | patch without an unedited `_N` texture: rebase exit 0, package and texture record dropped, warning, `dropped_unedited`; patch without the tinted `_D`: REBASE_PACKAGE_GONE | tests |
| Predicted winner (R7) | `conflicts --mine` on forge-v1-test (this PC): 5 packages, rival AFC-BodyReshape folder, predicted winner `ZZZ-mrforge-forge-v1-test/...`, physics note on `Post_1061303_Lobby_Physics`; tests: rival `zzz-zz-later` sorts after ours -> `ours_wins: false` + warning, V-CONFLICT names it | live read-only scan + tests |
| Listings (R4) | default bytes on this PC: capabilities 4709 (`--full` 21157), facts 4158, guide 6258, doctor 4987, mods list 6791 (263 mods), conflicts 7448 (286 overlaps, 12 shown), clean 6712 | live, measured stdout |
| Usage envelope | `capabilities --brief` -> exit 2, stderr empty, `next: mrforge capabilities --help`; unknown command with a near match names it | tests + gate CLI contract |
| Doctor skill drift | `skill_copies` warn on this PC: both installed copies (1.8.1) differ from source by content hash; CRLF-only copies count as equal | live doctor + tests |
| Installer | `Install.ps1 -DryRun` under Windows PowerShell 5.1 (PSModulePath cleared) exit 0; refuses a redirected LOCALAPPDATA with exit 3 | test_installers_refuse_redirected_appdata |
| Gate | pass: tests, CLI contract (14 calls incl. `facts`, `phys presets`, a usage error with `next`), wheel 69 files, release archive reproducible | `python tools/verify.py --live` on the final source tree, exit 0 |
| Live gate | pass: doctor build 4190311, selftest texture, physics and sound | same run (`--live`) |
| Python 3.15 argparse | CI on a3f8bdd: `test_usage_error_envelope_names_the_next_command` failed on 3.15 (Linux + Windows): argparse now inserts ", maybe you meant 'x'?" so `mrforge doctr` lost its `next`. Fixed in f468bfc; reproduced and passing locally with `suggest_on_error` forced on | CI run 49636586977 (red), test_usage_error_reads_argparse_suggestion_wording |
| Release gate (f468bfc) | `python tools/verify.py` exit 0 (wheel 69 files, archive reproducible); `--quick --live` exit 0: doctor build 4190311, selftest texture, physics, sound | this PC, 2026-12-15 |
| CI + CodeQL (f468bfc) | CI 49637555962 green (Windows + Ubuntu x 3.11/3.14/3.15, toolchain, install with the first run under Windows PowerShell 5.1, release archive); tag run 49637949666 green; CodeQL 49637555488 green (python, actions, c-cpp, csharp); open Dependabot / code-scanning / secret-scanning alerts: 0 / 0 / 0 | gh run list --commit, gh api alerts |
| Release assets | v1.9.0: `MarvelRivals-Forge-1.9.0.zip` (sha256 ddf70bc1...9c4d28), `SHA256SUMS`, `manifest.json`, `build-receipt.json` (commit f468bfc, dirty false); downloaded copies equal SHA256SUMS and the local build; zip matches manifest (113 files, none missing or extra) | gh release download + Get-FileHash |
| Install on this PC | `Install.ps1 -Skills` under Windows PowerShell 5.1 exit 0 (186 tests); `mrforge doctor` exit 0: payload 6 ok incl. `skill_copies` (2 copies match source by content hash), toolchain 7 ok, game 5 ok + 1 warn (owner's encrypted mods), data 3 ok | this PC |
| Not run | `selftest mesh --lobby` (UE headless cook ~6 min, GPU/editor process); load / gameplay tiers; Python 3.11 / 3.15 locally (CI only); `mrforge clean --apply` (owner decides) | owner / CI |

## Field reports

### Body mod 0.6.2 -> 0.6.4 (Squirrel Girl 1032304, 2026-12-11)

Owner verdict: the in-game chest bump is still there; the quality is accepted as-is for now.

The in-game chest bump is unsolved, not fixed and not wontfix-by-forge: the owner stopped iterating on it. Do not
re-derive "maybe it's fixed" from rest-pose renders or the 0.6.3/0.6.4 changelog lines. Next step on that project:
an in-game screenshot (side, 3/4, lobby) plus the rival-physics isolation test (move the two other installed
jiggle-physics mods out of `~mods`, relaunch), not another sculpt pass. Details and candidate causes: `mrforge knowledge quality` (known limits). Forge defects from the report were
fixed in 1.9.0 (readback compose, rebase of gone unedited packages, predicted winner, outlier warning).

## v1.8.0 - 2026-12-08 (audit release; game build 1.1.4159728)

| Check | Result | How |
|---|---|---|
| Baseline (v1.7.4 @ 8c3d4e8) | 153 tests, CLI contract 56 commands, wheel 68 files, release reproducible; live doctor + texture 16.3 s + physics 17.3 s; 0 issues/PRs/alerts | `python tools/verify.py` + `--quick --live`, this session |
| Conflict scans (V01) | another forge project's deploy folder overlapping the project's texture is now V-CONFLICT warn and listed by `conflicts --mine`; the project's own deploy folder is not; a mesh package named only by `work/mesh/export.json` is compared. Live: `selftest sound` V-CONFLICT names `ZZZ-mrforge-forge-v1-test` (same sfx bank), which 1.7.4 hid | tests + live |
| Sound bank scan (V05) | an unreadable pak is named "not checked" and the other paks are still compared (was: whole check `skip`); second `selftest sound` 4.1 s vs 45.3 s first (bank lists cached) | tests + live |
| Interrupt / fixes (V04) | Ctrl+C -> `INTERRUPTED` with a fix, exit 130 | tests |
| Speed (V06) | median of 9 runs, before -> after: `plan` 644 -> 367 ms, `capabilities` 685 -> 346 ms, `doctor` 1533 -> 588 ms (bare `python -c pass` on this machine: 209 ms) | live timing script, same machine and session |
| `mrforge clean` (V09) | report on this machine: 50 items, 121.6 MB (index/vanilla/mapping of builds 4042190 + 4066382, 44 fmodel-mcp files of exited processes, unpinned `repak-gui` folder); not applied. Test: keeps installed + newest 2 builds and live-process files, `--apply` removes exactly the report | live report + tests |
| `selftest sound` (V10) | pass 45.3 s: 2 banks, event `sfx_1061303_left_release2_play` 3 media replaced + 2 layers silenced, pak-only build, validate static/build/package pass, package | live |
| Gate | pass: 159 tests in 9 modules, CLI contract 57 commands, wheel 69 files, release archive reproducible | `python tools/verify.py` on the tree committed as 01768c3 (run before the commit, no change after), exit 0 |
| Live gate | pass: doctor build 4159728, selftest texture 67.4 s, physics 34.8 s, sound 4.1 s (texture time from machine load by other sessions) | `python tools/verify.py --quick --live` @ 01768c3 exit=0 |
| `mrforge selftest mesh --lobby` | pass 1353.8 s (export 148.5 s, cook 908.4 s - slow from other sessions' load on the machine; 323-414 s before), V-MESH and validate static/build/package pass; afterwards no `UnrealEditor-Cmd` running and no new per-process fmodel-mcp file in `cache/fmcp` (the 1.8.0 cleanup) | live @ 01768c3 |
| Independent verifier | FAIL on 01768c3: the Windows-only skip had moved from `ProcessLifetime` to `Clean` (Ubuntu CI would have failed), view size counted hardlinked game bytes, no tests for the V06-V08 helpers, mkstemp 0600 mode on POSIX. All fixed with 5 new helper tests (164 tests) | verifier + `python tools/verify.py --quick` exit 0 |
| Correction | the v1.7.3 row "`mrforge conflicts --project` exit 0" cannot be the bare form: `--project` is the global option and needs a folder; the project form is `mrforge conflicts --mine` | live usage error reproduced in tests |
| Second opinion | independent review of the ranked findings: agreed, nothing new | review, this session |
| Not run | load / gameplay tiers; Python 3.11 and 3.15 locally (CI only); `mrforge clean --apply` on this machine (owner decides) | owner / CI |

## v1.7.4 - 2026-12-06 (Project Galacta integration; game build 1.1.4159728)

| Check | Result | How |
|---|---|---|
| Installed Galacta inspected | container `!ProjectGalacta_9999999_P` v1.5.0, 103 packages (100 own + 3 vanilla login/settings overrides), flags Compressed + Indexed; extracted 103/103 to scratch with the pinned retoc (needs `--game-paks-dir`) | `mrforge mods list --packages` + retoc unpack, live |
| Structs read back | `S_MeshEntry`, `S_VFXEntry`, `S_MorphSet`/`S_MorphValue`, `GAL_ModVFXConfig`, `GAL_SaveGame`, `GAL_Other_Additions`/`Composite` fields via UAssetTool `to_json` with the build 4159728 mapping; `GAL_ModSkinConfig` is not in the container (separate template download) | live |
| Upstream modder rules | Skin Swapper config fields/folder/hard rules, multi-form `TargetSculptID`, validation errors; Skin VFX Lab export -> Companion Build -> `PG_VFX_...` in `GalactaConverted`; Convert-tab limits (no lobby) | projectgalacta.dev docs + NexusMods 12806, retrieved 2026-12-06 |
| Pre-change defect | `mrforge plan "make this skin work with Project Galacta skin swapper"` routed to **texture** | live @ 1.7.3 |
| Routing after | same request routes to `galacta` (matched) with docs `[project-galacta, packaging, loading-and-anticheat]`; plan-table entries pass incl. the `GAL_ModSkinConfig` tie fix (`modskinconfig`/`modvfxconfig` keywords) | tests + live @ e323581 |
| Doctor | `project_galacta` ok live, naming `!ProjectGalacta_9999999_P`; absent = warn (fake-container test both ways) | live + tests @ e323581 |
| Gate | pass: 153 tests in 9 modules, CLI contract (56 commands), wheel (67 files), release archive, doctor + texture/physics selftests | `python tools/verify.py --live` @ e323581 exit=0 |
| Release v1.7.4 | tag on `f620f05`; CI (main + tag) and CodeQL green on that commit; downloaded zip sha256 `d9339405...4e9b` = SHA256SUMS = local build; 0 alerts after; `Install.ps1 -Skills` ok (153 tests); installed 1.7.4 doctor exit 0 with `project_galacta` ok, installed plan routes to `galacta`; lessons folder holds README only | `gh release view v1.7.4` |
| Not run | load / gameplay tiers; any Galacta authoring flow (mrforge emits no SkinConfig/VFXConfig by design this release); Companion App Convert/Build (no Companion App on this machine - documented from upstream docs, not exercised); installed Galacta v1.5.0 vs newer upstream (Nexus page showed 1.6.0 on 2026-12-06) | owner / future route |

## v1.7.2 / v1.7.3 - 2026-12-05 (external edits validated; released together as 1.7.3)

| Check | Result | How |
|---|---|---|
| Gate | pass: 152 tests, CLI contract (56 commands), wheel (67 files), release archive, doctor + texture/physics selftests | `python tools/verify.py --live` @ 9b4b115 exit=0 |
| `mrforge selftest mesh --lobby` | exit 0, 323.6 s: import_mesh rename path, cook, V-MESH pass (also covers the interrupted 1.7.2 validation) | live @ 9b4b115 |
| UE auto-naming premise (1.7.2) | import at a probe destination created `/Game/MrforgeProbe/SK_ProbeMesh_Skeleton` and `..._PhysicsAsset` beside the mesh -- the self-rename case is real; `build_postprocess.py` tmp path cannot collide | live UE probe |
| Normals coverage (1.7.3) | denominator is the `a[::7]` sample in mesh_tool; absent key keeps old behaviour; review fix: `sampled: 0` no longer skips, 25% boundary still runs | code read + `Normals` tests |
| `mrforge conflicts --project` | exit 0 live against the installed set (overlaps listed, read-only) | live |
| Lessons | five Angela-round lessons folded (conflicts/preview workflow, surface-pin, .co write-back, cleft spike as known unresolved defect) | @ 9b4b115 |
| Release v1.7.3 | tag on `171c8f9`; CI (main + tag) and CodeQL green on that commit; downloaded zip sha256 `e77a01cc...11a2` = SHA256SUMS = local build; 0 alerts after; `Install.ps1 -Skills` ok; doctor exit 0 | `gh release view v1.7.3` |
| Not run | load / gameplay tiers; the Angela donor-swap build itself (mod project, owner session) | owner |

## v1.7.1 - 2026-12-05 (lessons round 2 folded in; game build 1.1.4159728)

| Check | Result | How |
|---|---|---|
| Gate | pass: 152 tests in 9 modules, CLI contract (11 calls, 56 commands), wheel (67 files), release archive | `python tools/verify.py --live` @ 32e9527 exit=0 |
| `mrforge selftest mesh --lobby` | exit 0, 382.7 s: both meshes cooked (481/646 bones, V-MESH bind pose equal), validate static/build/package pass; no `UnrealEditor-Cmd` process left afterwards | live, with the new job-object child lifetime |
| Orphan (lesson 1) | live `UnrealEditor-Cmd` PID 20444 from a failed build: parent dead, 5,477 s CPU and still climbing at session start; `Stop-Process -Force` alone did not reap it promptly, taskkill/Kill did; verified gone. Regression tests: child of `run` dies with a hard-killed parent (`taskkill /F`), timeout kills the grandchild too | live + `ProcessLifetime` tests |
| Determinism (lesson 2) | `retoc-rivals-cli pack` twice over an unchanged stage: identical pak/utoc/ucas hashes; zip assembly byte-identical over the same triples (existing variant test). Varying layer is the UE cook, not retoc or the zip | live (pinned retoc 3.11.1, synthetic stage) + tests |
| Variant default (lesson 3) | `variant` now reports `files` (sha256 per entry, test compares against zip bytes) and warns when explicit `--default` differs from `dist/` | tests |
| Deployed folder (lesson 4) | doc only, low confidence: forge code deletes under `~mods` only in `undeploy` (receipt-listed, hash-matching files); `deploy --status` reports `intact: false` for a missing folder | code read + knowledge note |
| Repo inbox at start | 0 issues, 0 PRs, 0 Dependabot/code-scanning/secret-scanning alerts; CI green on origin `b776f36` | `repo_inbox.py --json` exit=0 |
| Release v1.7.1 | tag on `e379ef2` (local unpublished tag moved before first push); CI (main + tag) and CodeQL green on that commit; downloaded zip sha256 `89501e01...c0df` = SHA256SUMS = local build; 0 alerts after; `Install.ps1 -Skills` ok; doctor exit 0 | `gh release view v1.7.1` |
| Not run | load / gameplay tiers; Unreal script failure paths (unchanged in this round) | owner in-game look |

## v1.6.0 - 2026-12-04 (game build 1.1.4159728)

See the PLAN.md v1.6.0 table (W01-W10) for the evidence per task: gate, live selftests, and the lesson scratch
projects (seam test on vanilla / accepted / torn meshes, posed preview, donor export, material read-back, limits).

## v1.5.0 / v1.5.1 - 2026-12-03 (audit release, game build 1.1.4159728)

| Check | Result | How |
|---|---|---|
| Gate | pass: 123 tests in 9 modules, CLI contract (11 calls, 54 commands), wheel (64 files, every tracked package file), release archive built twice with identical bytes | `python tools/verify.py` |
| doctor without a mapping | before: `ok: true`, exit 0 with `usmap: fail`; after: exit 1, `DOCTOR_USMAP` with `run: mrforge sync` | live on 4159728 before `sync`; test |
| Game build 4159728 | `sync` exact mapping, `index` 345612 packages / 42 containers in 6.5 s; doctor ok, all routes available | live |
| Selftests | texture 17.3 s, physics 22.7 s, mesh --lobby 414 s: static/build/package pass (V-MESH pass) | `python tools/verify.py --live`, `mrforge selftest mesh --lobby` |
| Test mod (1061303: texture, chains + lobby springs, 2 meshes, sounds) | `rebase` 4117081 -> 4159728 (nothing changed in the patch), `build` 313 s, validate: V-TEX, V-PHYS, V-MESH, V-SND pass | live |
| Plain install | wheel installed into a clean venv: `doctor` reports `tools_lock: ok`, state under the home folder | live |
| Sound parent parsing | test mod banks: 0 of 76 events changed; ten more game banks: 8 of 2542 events lose sibling media | builder, real banks |
| Inflate rewrite | 95,767 vertices x 39 shape keys: 19.62 s -> 1.9 s, max difference 1.19e-7 | Blender 5.3.0 headless |
| Mods scan | 261 containers uncached: 19.7 s -> 4.6 s, same 16 flagged and 1018 packages | live |
| Not run | Unreal script failure paths (fatal rename, error JSON); installer from a packaged-app shell; load and gameplay tiers on 4159728 | - |

## v1.4.0 - 2026-12-02 (second rig: Mantis 1020800)

| Check | Result | How |
|---|---|---|
| Offline suite | pass (116 tests) incl. rig-family regions and REGION_UNSUPPORTED_RIG, `--new-lobby` registration/list/rebase/route-mix, lobby mesh cooked with the new blueprint path, null-in-vanilla slot, plan body-shape table | `python tests/run_tests.py` |
| Mesh NameMap as bone list | SK_1061_1061303 to_json in 0.9 s: 586 names incl. every breast/ButtScale/thigh_muscle bone | live |
| LOD-only slot | FBX step on the pristine SK_1020_1020800 blend: `MI_1020800_LOD2_MAT` added, 12 slots | live Blender |
| Field project without the wrapper | copy of the 1020800 project: `phys springs --new-lobby` (registration), plain `mrforge build` 214 s (2 meshes, in-match chains, new lobby blueprint; lobby mesh -> Post_1020800_Lobby_Physics; null slot MI_Facial_BS passed), `validate` all pass | live |
| load / gameplay | owner confirmed the same design in game with the field wrapper (hero select); forge-built package not looked at | owner (field) |

## v1.3.2 - 2026-12-01 (redirected AppData)

| Check | Result | How |
|---|---|---|
| Agent shell (Bash tool) | no package identity, yet a probe write to %LOCALAPPDATA% appeared in Packages\Claude_...\LocalCache\Local | probe |
| Terminal panel | no package identity, writes real; real MarvelRivalsForge was MISSING before the repair | probe |
| Redirected copy | bin\mrforge.cmd, install.json, 14 skill backups (each byte-equal to a tagged SKILL.md) | sha256 vs tags |
| Guard test | failed first (Install -DryRun exit 0), passes after (Install and Uninstall exit 3, nothing written) | `python tests/run_tests.py` (111) |
| Unpackaged reinstall | tests pass, real bin + install.json, skills 1.3.1 | Terminal panel |
| Unpackaged doctor | ok by name and via the real launcher, also with the redirected copy renamed; all 7 routes available | Terminal panel |

## v1.3.1 - 2026-12-01 (setup follow-up)

| Check | Result | How |
|---|---|---|
| Self-copy guard | test failed first (tool folder deleted, FileNotFoundError), passes after the fix | `python tests/run_tests.py` (110) |
| `mrforge setup` live | 6 tools `installed` from `.mrforge/tools`, no download | live |
| `setup --from <recycled path>` | warning names the missing folder; uassettool stays installed | live |
| `setup --force --from .mrforge/tools --only retoc-rivals-cli` | kept as installed, probe ok | live |

## v1.3.0 - 2026-12-01 (game build 4117081, rebase, regions)

| Check | Result | How |
|---|---|---|
| doctor on 1.1.4117081 | all 7 routes available (usmap/index refreshed by sync/index) | live |
| Offline suite | pass (108 tests) incl. rebase after a simulated patch (physics, sounds), retarget of moved media, add-chain/inflate regions, plan keywords | `python tests/run_tests.py` |
| selftest texture / physics / mesh --lobby | static/build/package pass on 4117081 (mesh 338 s) | live |
| Mesh export determinism | `.uemodel` of SK_1061_1061303 (+ _Lobby) byte-identical between builds 4066382 and 4117081 exports | sha256 |
| `mrforge rebase` (forge-v1-test) | 3 packages, 2 meshes, 2 banks re-extracted, none changed by the patch, 68 s; then build 320 s and validate all pass (V-TEX, V-PHYS x2, V-MESH, V-SND); redeployed | live |
| Region project (fresh, 1061303) | `mesh inflate --region butt --region thighs` moved 12,598 / 13,362 verts, `mesh check` clean; `phys add-chain --region chest --region butt` 4 roots; `phys springs` 3 regions = 12 bones; build 315 s, validate all pass | live |
| load / gameplay on 4117081 | not run | needs an in-game look |

## v1.2.0 - 2026-11-25 (sound route)

| Check | Result | How |
|---|---|---|
| Game audio layout | banks + streamed media in `pakchunkWwise-Windows.pak` (mount `Marvel/Content/WwiseAudio/`), newer banks in the Patch pak; per-skin `bnk_sfx_1061303` (155 media, Vorbis) and `bnk_display_1061303` (4 streamed) | UAssetTool list_pak/extract_pak |
| Event names | FNV-1 of WwiseEvents package names matches the bank's event ids; 29 of 72 sfx events named, all 228 Sound objects reached from events | live |
| Bank rebuild | unedited rebuild byte-identical on bnk_sfx_1061303, bnk_display_1061303, bnk_ui_battle; one swap reads back clean | live |
| Offline suite | pass (101 tests) incl. bank format, event map, PCM .wem, extract/replace/build/validate/deploy loop, tampered pak, bank conflict, mixed container | `python tests/run_tests.py` |
| Live test mod | 3-tone beep on left_release1..3 (9 variations, 6 layers silenced) and display hover (streamed); build 287 s; validate all pass incl. V-SND; redeployed | live |
| load / gameplay (sound heard) | **pass**: the three-tone beep plays in game | owner, `check-load --tier gameplay` |

## v1.1.0 - 2026-11-25 (lobby springs)

| Check | Result | How |
|---|---|---|
| In-game look at v1.0.1 test mod | lobby: texture and fixed mesh **correct**; no jiggle (chains are in-match only) | owner screenshots |
| Reference mod analysis | community lobby jiggle = new AnimBlueprint with 12 SpringBone nodes on the lobby skeleton, mesh post-process relinked | retoc manifest + to_json |
| VS 2022 Build Tools | installed (Microsoft-signed bootstrapper, hash = URL hash); MSVC 14.36/14.38/14.44, SDK 22621/26100; a first copy installed at a wrong path was uninstalled | vswhere |
| MrforgeAnimTools build | UBT `-CompilerVersion=14.36.32532`: 20 actions, 0 errors, 45 s | live |
| Lobby blueprint in UE | 32 vanilla nodes, 30 links, 0 skipped types, 4 stubs (not packed), 6 springs, compiled 0 errors | live |
| Read-back from the mod | CDO NormalExport, 45 anim nodes; Root <- C2L <- 6 springs <- L2C <- vanilla chain; springs' stiffness/damping/displacement equal | live (V-PHYS) |
| Offline suite | pass (89 tests) incl. springs verify/params/compiler pick/route-mix, setup adoption bug | `python tests/run_tests.py` |
| `mrforge build` (test mod) | 5 packages (texture, in-match physics, lobby physics, 2 meshes), UAssetTool packer, bind pose equal, 520 s | live |
| `mrforge validate` (test mod) | static/build/package pass (V-TEX, V-PHYS x2, V-MESH, V-CONFLICT) | live |
| Redeploy | `~mods/ZZZ-mrforge-forge-v1-test` (zip SHA-256 `3e0178d1...420b`) | live |
| load / gameplay (lobby chest springs) | **pass**: chest jiggle visible in the lobby | owner, `check-load --tier gameplay` |
| `--region` + weight guard | rig weights read in Blender: ButtScale ~3.6k, thigh_muscle_01..03 0.9-2.6k weighted vertices; thigh_l/r none; no belly bone | live |
| Rebuild with 12 springs (chest, butt, thighs) + in-match chains on chest and butt | build ok (271 s, meshes reused), read-back 12 springs wired; validate all pass; redeployed | live |
| Offline suite | pass (92 tests) incl. regions, unweighted guard | `python tests/run_tests.py` |
| load / gameplay (butt/thigh springs, in-match chains) | **not_run**: owner look optional | owner |

## v1.0.1 - 2026-11-25 (mesh fix after the first in-game look)

| Check | Result | How |
|---|---|---|
| In-game look at the v1.0.0 test mod | texture **shown** (teal body, lobby); mesh **broken** (collapsed onto bones) | owner screenshot |
| Root cause | read back from the mod: `root` bone scale 100 (vanilla 1); every other bone, weight, order and shape key equal | UEFormat raw bone read |
| Fix attempt 1 (FBX_SCALE_ALL) | rejected: root scale 1 but all bone translations 100x too small (V-MESH bind pose fail) | live rebuild |
| Fix attempt 2 (centimetre data, scene unit 0.01) | bind pose of both meshes equal to vanilla (all bones: position, rotation, scale) | live rebuild + read-back |
| Normals | recomputed on import: p95 13.5 deg off vanilla; with imported normals p95 0.6 deg | live read-back |
| Offline suite | pass (83 tests) incl. bind-pose and normals rules | `python tests/run_tests.py` |
| `mrforge selftest mesh --lobby` | exit 0, both meshes bind pose equal to vanilla, 317 s (read-back adds about 2 min) | live |
| `mrforge validate` (fixed test mod) | static/build/package pass, V-MESH incl. bind pose + normals, V-PHYS, V-TEX; V-CONFLICT pass (BodyReshape mods disabled) | live |
| Redeploy | fixed mod in `~mods/ZZZ-mrforge-forge-v1-test` (zip SHA-256 `73480858...a716`) | live |
| load / gameplay (mesh, jiggle) | **not_run**: owner look pending | owner |

## v1.0.0 - 2026-11-25, game build 1.1.4066382 (Season 11.0), Unreal Engine 5.3.2, Blender 5.3.0

| Check | Result | How |
|---|---|---|
| Offline suite | pass (79 tests) incl. physics JSON edits, header rule, V-PHYS pass/fail, unified build, plan combine | `python tests/run_tests.py` |
| `mrforge sync` / `index` for the patched game | exact mapping for 4066382 (SHA-256 `a92c8164...3aad`); 318,153 packages, 40 containers, 5.9 s | live |
| Physics JSON round trip | `Post_1061303_Physics` to_json -> from_json: `.uexp` byte-identical; after appending chains the CDO re-parses and every value reads back | live spike |
| Header rule (D25) | dropping the node-level header -> RawExport (unparseable); dropping only BoneSettings' header -> values read back | live bisect |
| Mixed packing (D26) | UAssetTool `create_mod_iostore` with an injected texture + edited physics asset: both extract back (texture PF_DXT1 2048x2048 12 mips; chains intact) | live |
| `mrforge selftest physics` | exit 0: 2 chest chains added + 1 chain tuned, retoc packer, build read-back ok, V-PHYS pass, 16 s | live |
| `mrforge selftest texture` | exit 0, static/build/package pass, 13 s | live |
| `mrforge selftest mesh --lobby` | exit 0 through the unified build (both meshes cooked, V-MESH pass), 164 s | live |
| Test mod `forge-v1-test` (skin 1061303) | `mesh inflate` x1.25 on L/R_Breast_01_Jnt (2,358 / 2,443 vertices moved, max 2.2 cm), `mesh check` pass, `mesh preview` looked at; body texture hue 150 (sheet looked at); 2 chest jiggle chains (preset jiggle) on AnimGraphNode_KawaiiPhysics_5 | live |
| `mrforge build` (test mod) | 4 packages (texture, physics, 2 meshes) in one container, UAssetTool packer, mesh checks 481 bones/18 slots and 646/19 equal vanilla, physics read-back ok, 137 s | live |
| `mrforge validate` (test mod) | static/build/package pass: V-NAME, V-FLAGS (Compressed, Indexed), V-PATHS, V-LEAK, V-STALE, V-RECEIPT, V-TEX, V-PHYS, V-MESH; V-CONFLICT warns (installed BodyReshape mods replace the same mesh/texture) | live |
| `mrforge package` / `deploy` (test mod) | zip 6.2 MB (SHA-256 `e689fa46...2ba8`); deployed to `~mods/ZZZ-mrforge-forge-v1-test` with receipt | live |
| load / gameplay | **not_run**: waiting for the owner's in-game look (practice range for jiggle; disable the conflicting BodyReshape mods) | owner |

## v0.2.0 - 2026-11-15, game build 1.1.4042190 (Season 11.0), Unreal Engine 5.3.2, Blender 5.3.0

| Check | Result | How |
|---|---|---|
| Offline suite | pass (all tests) | `python tests/run_tests.py` incl. fake MCP server and reference parsing |
| `mrforge mesh export --lobby` | pass: both meshes from `pakchunkCharacter` while an installed mod overrides them; no view folder left; 29-46 s | live |
| `mrforge mesh blend` / `mesh check` | pass: 95,767 vertices, 481 bones, 18 slots; check fails after renaming a slot | live |
| `mrforge mesh build` | pass: in-match 481 bones / 18 slots, lobby 646 bones / 19 slots; read back from the mod with the game's mappings; slot names, order and all gameplay tags equal vanilla; container holds the 2 meshes only; 116 s | live |
| `mrforge validate` (mesh project) | static/build/package pass incl. V-MESH; V-CONFLICT warns about the installed body-reshape mod | live |
| `mrforge selftest mesh --lobby` | exit 0, 208 s | live |
| Unversioned cook (rejected route) | fail by design: unreadable with the game's mappings; retoc refuses the versioned cook | live spike |
| load / gameplay | **not_run**: no forge-built mod has been looked at in game yet | owner |

## v0.1.0 - 2026-11-15, game build 1.1.4042190 (Season 11.0)

| Check | Result | How |
|---|---|---|
| Offline suite | pass (all tests) | `python tests/run_tests.py` (synthetic game, tool shims) |
| `mrforge setup --from <tool collection>` | pass: 4 tools adopted, probes `retoc-rivals-cli 3.11.1`, `UAssetTool v1.5.9+404737c3...`, `FModel.Mcp`, Oodle present | live |
| Release asset + exe hashes | pass: all four exe hashes inside the downloaded release zips equal `tools.lock.json` | live download |
| `mrforge sync` | pass: exact mapping for 4042190, SHA-256 `726e3d5b...83ad` | live |
| `mrforge index` | pass: 314,521 packages, 39 containers, 4.9 s | live |
| `mrforge doctor` | exit 0; texture, material, mesh-export, mesh-build available; 16 installed mods flagged (encrypted pak index) | live |
| `mrforge skin inspect 1061303` | `SK_1061_1061303` 18 material slots, `_Lobby` 19; `T_1061303_Body_01_D` 2048x2048 PF_DXT1 12 mips; shared 1061001 assets listed; 7 packages overridden by an installed mod | live |
| `mrforge selftest texture` | static/build/package pass; 1 package; flags `Compressed, Indexed`; V-TEX round trip PF_DXT1, 12 mips, RMSE 0.328% vs edit; 16 s | live |
| Material route | 2 materials (game + Lobby) built; V-MAT reads `BaseTint` and a formerly zero `BackRimColor` back from the packed mod | live |
| Deploy / undeploy | pass: recursive listing of `~mods` (986 entries) identical before deploy and after undeploy, except the `~mods` folder's own mtime | live |
| `check-load` | pass: scans newest game log + Galacta.log, reports deploy state and loader | live |
| load / gameplay | **not_run**: no forge-built mod has been looked at in game yet (assumptions A1, A3, A5) | owner |
