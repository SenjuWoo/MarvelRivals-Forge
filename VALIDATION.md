# VALIDATION

Evidence per tier. `static`, `build`, `package` are proven by the forge; `load` and `gameplay` only by an in-game
look (`mrforge check-load --confirm`). "live" = run on the build machine against the installed game and tools.
Earlier releases: this file at their tags.

## v1.14.1 - 2026-12-26 (which mesh a skin draws; game build 1.1.4265000)

| Check | Result | How |
|---|---|---|
| Blueprints of every skin | 1710 match and lobby blueprints of the build read; 296 of 298 skins without a mesh lead to one skin; the two others are entries without any mesh in the game. No skin with a body mesh is told to draw another's | live |
| Against 1.14.0 | hero 1062: 1062003, 1062100 and 1062101 draw the mesh of 1062001, as before; 1062300 and 1062301 are recolours of 1062501, which 1.14.0 could not say | live |
| Commands | `skin inspect` on 1062001; V-SHARED, `mat copy-to` and an unreadable blueprint | live + unittest |
| Not run | V-SHARED on a cooked mesh mod, `--live`, a mesh cook, anything in game | - |

## v1.14.0 - 2026-12-25 (textures and meshes other skins share; game build 1.1.4265000)

| Check | Result | How |
|---|---|---|
| Reading imports straight from the package | 222 material instances of one hero in 0.9 s; 45 random ones equal UAssetTool's JSON (322 imports) | live |
| Recolours of a base skin | for hero 1062 the forge names 1062003, 1062100 and 1062101, the three a finished mesh mod had found by hand; 1062300 and 1062301 have no mesh either and are left out. Borrowed textures per material on five heroes: 1.9 to 6 for recolours of the base skin, under 0.5 for the others | live |
| `tex own` | a colour edit on `T_Common_Body_D_1062` moves to the copy; two materials import it; the mod holds three packages and not the shared texture; V-TEX and V-MAT pass on the read-back | live |
| `mat copy-to` | 14 instances of 1062100 become copies in 19 s; with an own colour texture for that recolour 18 packages build and 16 materials read back with the right identity and imports | live |
| V-SHARED | editing the shared texture itself warns and names 1062300 | live |
| Unedited own copy | ships with the materials that import it; a texture that declares 4096 and stores 1024 is built at 4096 (V-TEX pass) | live |
| Second agent | five rounds with own inputs: 55 defects found and fixed, the last 11 confirmed by the test suite only, among them an own copy that was imported but not packed; 25 random sequences of the new commands with two recolours kept every value; a plain colour and material edit builds byte-identical to 1.13.0 | live + offline |
| Rebase | a changed original makes the copy again and the mod builds and validates | unittest |
| Not run | `--live`, a mesh cook, anything in game | - |

## v1.13.0 - 2026-12-25 (which mod wins, old builds, names, morphs, safe rebase; game build 1.1.4265000)

| Check | Result | How |
|---|---|---|
| Load order | the predicted order of 263 installed mods equals the mount list in `Galacta.log` of Project Galacta 1.7.1, 0 differences | live |
| Deployed for another build | `doctor` names four deployed mods without a build of the installed game and passes the ones built for it | live |
| V-NAMES | a mod whose body was missing in the match: the six whole names in three blueprints are listed; its fixed version and three other mods (99 blueprints and effects) pass. The first version of the rule flagged imported names, which the game writes whole too | live |
| V-SCHEMA | two mods built by the forge on 4265000 pass, two mods edited with their own tools warn (no vanilla copy to compare); 84 packages in 71 s; a changed byte fails | live + unittest |
| Morph rule | 25 vertices given the same step in 38 morphs are found (1.2 cm, slot named); the untouched mesh gives 0 from the .blend and from the .uemodel | live |
| Rebase | stopped in a later step: the project file is byte-identical and the second run finishes; stopped in the second mesh: the first is not imported twice, both backups hold the edited files, and the second run repeats the warnings; a file edited between two tries, or redone before the next patch, gets a backup of its own; a stopped sound step points the replacements at the new bank on the next run; a mesh the patch removed stops it with no file changed | unittest |
| Physics placeholder | a real skin prop (335 bones, 11 slots, 2.5 mm tall) imported and cooked in Unreal 5.3.2 in 242 s: V-MESH passes and the packed mesh still names its own physics asset, V-LEAK passes | live |
| Tests that failed when the game was open | `test_sound` deployed through the real process check; the shared fixture decides it now | unittest |
| Full mesh route | `mrforge selftest mesh --lobby`, exit 0 in 5 min 34 s: export, Blender, Unreal 5.3.2 cook of the match and the lobby mesh, build, validate; V-MESH passes for both (481 and 646 bones) | live |
| Not run | `--live`, a five-view sheet, anything in game | - |

## v1.12.0 - 2026-12-23 (preview from every side, rim-light shell; game build 1.1.4228930; released at e64a6f4)

| Check | Result | How |
|---|---|---|
| Rim-light shell measured | the lobby mesh of 1061303: 2,950 triangles 1-5 mm (median 2.7) outside the costume, first hit of 29 / 29 / 43 % of the rays from front / back / side; the in-match mesh has no such slot. The game index holds 657 `MI_*_Rim_HeroDetails` materials | live (Blender, no render) |
| Preview without the shell | the preview's own Blender code on that mesh: 2,950 faces dropped, 997 of 15,339 crossing triangle pairs were the shell's and are gone | live (no views rendered) |
| Tests bite | default views, shell choice and its hand-over to Blender fail without the change; docs tests pass | unittest |
| GLB check in `mesh-route` | the documented export command and `eyeproof model` on the vanilla 1061303 mesh: 148,376 triangles, 6 % of the surface with open edges, 3 suspects, 18 s | live |
| Folded-pose recipe | read against the build script and parameters that produced it (steps, distances, passes); `mesh check` 4 errors -> 0 there | source |
| CI + CodeQL (e64a6f4) | CI 51475420025 and CodeQL 51475419304 green, 9 checks (Windows + Ubuntu, full offline gate, toolchain, install); open Dependabot / code-scanning / secret-scanning alerts 0 / 0 / 0 | uabs wait, uabs alerts |
| Release assets | `MarvelRivals-Forge-1.12.0.zip` sha256 f8739130...fdb2 (113 files) and the three side files: GitHub digest, download and local build are equal | gh + sha256 |
| Install on this PC | `Install.ps1 -Skills -SkipTests` exit 0; `mrforge doctor` ok, version 1.12.0, `skill_copies` ok, one warning (installed third-party mods) | installed launcher |
| Not run | the full gate and `--live` on this PC (CI ran the offline gate), a rendered five-view sheet, a mesh cook, anything in game | - |

## v1.11.0 - 2026-12-22 (measured previews, mesh reference check; game build 1.1.4228930; released at 4000a25)

| Check | Result | How |
|---|---|---|
| Dangling skeleton reproduced | a vanilla mesh with its Skeleton path renamed was packed and read back: bones, slots and tags equal vanilla (passed before), now fails naming the missing package; the untouched control passes | live |
| Skeletal mesh through UAssetTool JSON | `from_json` stops with an error on the vanilla mesh of 1061303 | live |
| Spring weights | the weights of an edited lobby .blend are read in 2.6 s (635 weighted bones); the spring build itself was not cooked | live + unittest |
| Preview numbers | an edited body of 1032304 against its pristine import: chest depth +42 %, butt width +29 %, body through cloth from 0 to 1,905 crossing triangle pairs at rest and 2,993 with the thighs swung, 6.4 s for both | live |
| Tests bite | each new test failed with its fix removed (missing reference, edited weights, posed measure, left/right, clipping) | unittest |
| Fixes wired in | an offline `build` + `validate` of a mesh whose skeleton exists nowhere, and the spring build up to its Unreal step on an edited and an unedited mesh; both fail when the call, its report in `build` or V-MESH, or the edited weights are taken out (5 mutations, 5 caught) | unittest |
| Full gate | `python tools/verify.py --live` exit 0 at 027bb11 (207 tests; the two wiring tests came after it and passed the offline gate): CLI contract, wheel, reproducible archive, doctor, selftest texture/physics/sound | live |
| Mesh selftest | `mrforge selftest mesh --lobby` exit 0: both meshes cooked in 226.9 s, V-MESH pass with every reference found | live |
| Not run | CI on this commit, a rendered `mesh preview` with the new numbers (its Blender code ran with no views), `phys springs` cook on an edited mesh, load / gameplay tiers | - |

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

## Field reports

### Body mod 0.6.2 -> 0.6.4 (Squirrel Girl 1032304, 2026-12-11)

Owner verdict: the in-game chest bump is still there; the quality is accepted as-is for now.

The in-game chest bump is unsolved, not fixed and not wontfix-by-forge: the owner stopped iterating on it. Do not
re-derive "maybe it's fixed" from rest-pose renders or the 0.6.3/0.6.4 changelog lines. Next step on that project:
an in-game screenshot (side, 3/4, lobby) plus the rival-physics isolation test (move the two other installed
jiggle-physics mods out of `~mods`, relaunch), not another sculpt pass. Details and candidate causes: `mrforge knowledge quality` (known limits). Forge defects from the report were
fixed in 1.9.0 (readback compose, rebase of gone unedited packages, predicted winner, outlier warning).
