# PLAN history - MarvelRivals-Forge

Completed task tables T01-T52 (v0.1.0 - v1.4.0), moved out of PLAN.md on 2026-12-03 so a resuming session reads
only open work. Evidence per release: VALIDATION.md and the CHANGELOG.

## Tasks T01-T52

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T01 | Repo init: `git init -b main`; `.gitignore` (`LOCAL.md`, `.venv/`, `.mrforge/`, `projects/`, `artifacts/`, `build/`, `dist/`, `__pycache__/`, `*.egg-info/`, `*.log`, `.pytest_cache/`); `.gitattributes` (LF default; CRLF for `*.bat *.cmd *.ps1`; `*.png` binary); `LICENSE` (MIT) | done | - | `git status --short --ignored` lists `LOCAL.md` as ignored; `git check-attr eol -- x.cmd` = crlf | `LOCAL.md` listed `!!` (ignored); `x.cmd: eol: crlf` |
| T02 | Package skeleton: `pyproject.toml` (setuptools, name `marvelrivals-forge`, version attr `mrforge.__version__` = `0.1.0`, `requires-python >=3.10`, dep `Pillow>=10`, script `mrforge = mrforge.cli:main`); `src/mrforge/{__init__,__main__,cli,util}.py`; `mrforge.cmd` (DisableDelayedExpansion; `.venv` python, else `PYTHONPATH=src`); `tests/run_tests.py` (unittest discovery). CLI contract: every command prints one JSON object `{ok, command, version, data, errors[], warnings[], gaps[]}`; exit 0 ok, 1 failure, 2 usage, 3 environment; `--pretty`; subprocesses always argv lists | done | T01 | `python tests/run_tests.py` green; `mrforge.cmd version` prints valid JSON with `0.1.0`; a test runs the CLI from a temp dir whose path contains a space, `!` and `(` | suite green; `mrforge.cmd version` JSON 0.1.0; tests run CLI and `mrforge.cmd` from a path with space, `!`, `(` |
| T03 | `home.py`: forge home = `MRFORGE_HOME` or `<forge root>/.mrforge`; subdirs `tools/ cache/usmap cache/index logs/ receipts/`; `config.json` (game path, projects root, deploy prefix); quiet invocation log | done | T02 | unit tests with a temp `MRFORGE_HOME` | unit tests with temp MRFORGE_HOME (layout, config, log) |
| T04 | `game.py` + `mrforge game`: resolve game by `--game` > `MRFORGE_GAME` > config > Steam `libraryfolders.vdf` + `appmanifest_2767030.acf`; derive `paks_dir`, `mods_dir` (`Paks/~mods`), `win64_dir`; parse `MarvelGame/version.json` (`version`, `changelist`); detect loader (`win64/dsound.dll` + `win64/plugins/*.asi`), mod-manager markers (`vortex.deployment.*.json`, `__folder_managed_by_vortex`, `*_loadOrder.json`), game running (`Marvel-Win64-Shipping.exe`) | done | T03 | unit tests on a synthetic game tree; live: `mrforge game` reports changelist `4042190`, loader present | unit tests on synthetic Steam/game trees; live: changelist 4042190, loader + bypass present, Vortex markers |
| T05 | `tools.lock.json` + `tools.py` + `mrforge setup [--from <dir>...] [--offline]`. Lock entry: `name, repo, tag, asset, asset_sha256, exe, exe_sha256, license, probe argv, probe expect`. Pins: retoc-rivals-cli `v3.11.1` (natimerry/repak-rivals, `retoc-rivals-cli-x86_64-pc-windows-msvc.zip`), UAssetTool `v1.5.9` (X-zant/UAssetToolRivals, `UAssetTool-win-x64.zip`), fmodel-mcp `v1.2.0` (MayankS-Code/fmodel-mcp, `fmodel-mcp-1.2.0-win-x64.zip`), ueformat-blender `v10` (h4lfheart/UEFormat, `ueformat-blender.zip`). Resolution order per tool: installed copy with matching `exe_sha256` -> copy found under `--from` with matching `exe_sha256` -> download the release asset, check `asset_sha256`, unpack to `.mrforge/tools/<name>/<tag>/`. Never run an installer. Fill hashes from the upstream `.sha256` assets and by hashing the downloaded files; cross-check the exe hashes in `LOCAL.md` | done | T03 | unit tests with file-URL fake releases (good hash, bad hash, offline); live: `mrforge setup --from <third-party collection>` then probes return `retoc-rivals-cli 3.11.1` and `UAssetTool v1.5.9` | file-URL fake releases (good/bad asset hash, bad exe hash, offline, --from, unsafe zip); live `setup --from`: 4 tools, probes 3.11.1 / v1.5.9; release zips re-downloaded, exe hashes equal lock |
| T06 | `sync.py` + `mrforge sync`: list `SpaceDepot/rivals-depot` `usmap/` (GitHub contents API, generic User-Agent `mrforge`); pick the file whose build number equals the installed changelist (name pattern `5.3.2-<build>+++depot_marvel+S<season>_release-Marvel.usmap`); cache in `.mrforge/cache/usmap/` with SHA-256; no exact build -> failure `USMAP_BUILD_MISMATCH` naming the nearest lower build and `--allow-nearest`. Fetch `AES.json` `mainKey` into `.mrforge/keys.json`; the key never appears in output or logs. Offline reuses the cache | done | T04 | unit tests with an injected fetcher (match, mismatch, offline, key redaction); live: cached usmap SHA-256 equals the value in `LOCAL.md` | injected-fetcher tests (match, mismatch+nearest, offline, key redaction in output and log); live usmap SHA-256 726e3d5b...83ad = LOCAL.md |
| T07 | `doctor.py` + `mrforge doctor`: sections `payload`, `toolchain`, `game`, `data`, `routes`; each check `{id, status ok/warn/fail/skip, detail, fix}`. Exit 0 only when payload, toolchain and game have no `fail`. Routes: `texture`/`material` need retoc + UAssetTool + matching usmap; `mesh-export` needs fmodel-mcp + Blender >= 4.2 + ueformat-blender + Oodle DLL; `mesh-build` needs UE 5.3.2 (Epic `LauncherInstalled.dat` / registry) and is `unavailable`, not `fail`, when missing. Warn: loader absent; encrypted, obfuscated or stripped mods present in `~mods` (list them) | done | T05, T06 | unit tests on synthetic trees for each failure name; live: exit 0, `mesh-build: unavailable` | synthetic failure tests; live exit 0; mesh-build now `available` (UE 5.3.2 installed and detected) |
| T08 | `mrforge capabilities` / `guide`: generated from the argparse registry plus route availability | done | T07 | test: every registered subcommand appears; no hand-kept list in the module | test: capabilities == parser leaves; no hand-kept list |
| T09 | Knowledge data in `src/mrforge/knowledge/`: `facts.json` (`id, statement, tier verified-local/upstream-doc/reported, source, date`) seeded from "Verified ground truth"; `routes.json`; `errors.json`; `asset-layout.md`, `texture-route.md`, `material-route.md`, `packaging.md`, `loading-and-anticheat.md`, `tools.md`; `mrforge knowledge [topic]`, `mrforge facts [--grep]` | done | T02 | test: every fact has tier + source; every route names existing commands | tests: every fact has tier+source, routes name real commands, docs exist, signatures compile |
| T10 | Catalog: `knowledge/skins.json` converted from `natimerry/repak-rivals` `repak-gui/src/data/character_data.json` (Apache-2.0; record commit SHA and date in `knowledge/SOURCES.json`, notice in `THIRD-PARTY.md`). `mrforge hero list/find`, `skin list <hero>`, `skin find <text>`; `catalog sync` writes an override layer in `.mrforge/cache/` | done | T09 | tests: lookups by name and id; hero id = first 4 digits of a 7-digit skin id for every row | 447 rows from commit 01fdcfd (2026-04-03); hero id = first 4 digits for every row; SOURCES.json + THIRD-PARTY.md |
| T11 | Installed-truth index + `mrforge index`, `mrforge skin inspect <skinId>`: enumerate packages under `Marvel/Content/Marvel/Characters/` from the vanilla containers into `.mrforge/cache/index/<changelist>.json` (first capture real output of `UAssetTool list_iostore <paks> --filter ...`; if it cannot list vanilla-only with paths, use `extract_iostore_legacy --list`-style output or fmodel-mcp search with its `archive` field). `skin inspect`: meshes, materials, textures (dims, pixel format, mips), physics assets, material slots and tags from `skeletal_mesh_info`, assets shared from another skin id, and which deployed mods override each package | done | T05, T06, T10 | unit tests on synthetic tool output; live: `skin inspect 1061303` shows `SK_1061_1061303` + `_Lobby`, 18 material slots, `T_1061303_Body_01_{D,N,ORM,S}` | A4 verified: list_iostore 4.9 s for 314,521 pkgs; live `skin inspect 1061303`: SK_1061_1061303 + _Lobby, 18 slots, T_1061303_Body_01_{D,N,ORM,S} |
| T12 | `mods.py`: `mrforge mods list` (recursive scan of `~mods`; per triple the package list from `retoc-rivals-cli manifest --filters`, flags from `info`; cached by size + mtime) and `mrforge conflicts [--project]` | done | T05, T04 | unit tests with a retoc shim; live: the body-reshape mod named in `LOCAL.md` lists 7 packages under `1061/1061303` | retoc-shim tests; live: body-reshape mod lists 7 packages under 1061/1061303 |
| T13 | `project.py`: `mrforge new "<Name>" --skin <id or name> --kind texture[,material] [--out]` (default `<forge>/projects/<slug>/`), manifest `mrforge.json` (`id, name, version, hero, skin, kinds, game_changelist, adds[]`), layout `vanilla/ work/textures work/materials build/ dist/`, `CHANGELOG.md`; `mrforge bump` | done | T10 | unit tests: scaffold, bump, slug rules for names with spaces and punctuation | scaffold/bump/slug tests |
| T14 | `extract.py` + `mrforge extract [--textures <glob>] [--materials] [--all]`: `UAssetTool extract_iostore_legacy <paks> <project>/vanilla --filter <paths>` (vanilla containers only); textures to `work/textures/*.png` via `batch_extract_texture --usmap`; materials to `work/materials/*.json` via `to_json`; `vanilla.lock.json` records per package file hashes, changelist, dims, pixel format, mip count | done | T11, T13 | unit tests with a UAssetTool shim; live: `T_1061303_Body_01_D` extracts as 2048x2048, `PF_DXT1`, 12 mips | shim tests; live: T_1061303_Body_01_D 2048x2048 PF_DXT1 12 mips |
| T15 | `tex.py` (Pillow): `tex list`, `tex hue --shift`, `tex tint --color --strength`, `tex levels`, `tex overlay <png>`, `tex replace <name> <png>`, all with optional `--mask`; ops stored in `work/ops.json` and re-applied from the vanilla PNG on every build (idempotent). Suffix rules as data: `_D` colour, `_N` normal (colour ops refused unless `--force`), `_ORM`/`_S`/`_M` channel-packed (warn). `tex sheet` writes `build/preview/sheet.png` (vanilla beside edited) for visual review | done | T14 | unit tests on synthetic images: op determinism, mask, `_N` refusal, sheet dimensions | tests: determinism, alpha kept, mask, _N refusal, packed warn, hand-edit conflict, sheet dims; live sheet looked at |
| T16 | `mat.py`: spike first, then `mat list` / `mat set <MI> <param> <value>` on UAssetTool full JSON. Spike: `to_json` -> `from_json` of one vanilla `MaterialInstanceConstant`, pack, extract again, compare parameter values; then change one vector parameter and confirm it survives the round trip. Study the installed material-only recolor named in `LOCAL.md` for which parameters real mods change | done | T14 | live: round trip keeps all parameters, edited value reads back; unit tests on a synthetic JSON shaped like the captured structure. If `from_json` cannot round-trip, mark `blocked` with the tool error and ship v0.1.0 texture-only | A2 verified: 26/26 params survive to_json->from_json, .uexp byte-identical, edit reads back; zero-colour set needs header drop (D15); live V-MAT reads values back from the packed mod |
| T17 | `build.py` + `mrforge build`: re-apply ops; `inject_texture <vanilla uasset> <png> <staging uasset> --usmap` (default mip-chain mode) for each changed texture; `from_json` for changed materials; staging `build/<ModName>/Marvel/Content/...` holds changed packages only; `retoc-rivals-cli pack build/<ModName> --output dist` (output name comes from the input folder: `<ModName>_9999999_P.{pak,utoc,ucas}`); never `--obfuscate`, `--strip` or encryption; `dist/receipt.json` (input hashes, tool versions and hashes, changelist, usmap hash, argv) | done | T15, T16 | unit tests with shims (only changed packages staged, receipt complete); live: one-texture mod builds to 1 package with flags `Compressed, Indexed` | shim tests (only changed packages staged, receipt complete); live: 1-texture mod -> 1 package, flags Compressed, Indexed |
| T18 | `validate.py` + `mrforge validate` on the built triple: `V-NAME` (three files, `_9999999_P`), `V-FLAGS` (not encrypted), `V-PATHS` (every package exists in the vanilla index for this changelist unless listed in manifest `adds`), `V-LEAK` (no Skeleton, PhysicsAsset or placeholder package unless declared), `V-TEX` (round-trip via `extract_iostore_legacy --mod`: pixel format equals vanilla, mips present, dims differ = warning), `V-STALE` (receipt changelist equals installed), `V-CONFLICT` (deployed mods touching the same packages = warning with names). Result tiers: `static`, `build`, `package` pass/fail; `load`, `gameplay` = `not_run` | done | T17, T12 | unit tests: one failing case per rule; live: spike mod passes, a deliberately misspelled path fails `V-PATHS` | one failing test per rule; live: selftest + material mod pass all rules |
| T19 | `package.py` + `mrforge package`: `dist/<Name>-<version>.zip` holding only the triple (plus `README.txt` when the manifest has a description), deterministic (sorted entries, fixed timestamps); print SHA-256 | done | T18 | test: two builds give identical bytes; zip listing has exactly the expected names | test: two packages byte-identical; listing exact |
| T20 | `deploy.py` + `mrforge deploy [--prefix ZZZ]` / `undeploy` / `deploy --status`: copy the triple to `<mods_dir>/<prefix>-mrforge-<id>/`; refuse while the game runs; receipt in `.mrforge/receipts/<id>.json`; undeploy removes only receipt-listed files whose hash still matches; never touches any other folder | done | T18, T04 | unit tests on a synthetic tree (foreign files untouched, refusal when running); live: recursive listing of `~mods` is identical before deploy and after undeploy | synthetic tests (foreign files untouched, running refusal, changed file kept); live: ~mods listing (986 entries) identical before deploy / after undeploy |
| T21 | `mrforge selftest texture`: temp project -> extract one texture -> hue op -> build -> validate -> package, no deploy; the real-toolchain smoke run. Start `VALIDATION.md` with the tier table for this run | done | T19 | live: exit 0, `static/build/package` pass, `load/gameplay` listed `not_run` | live: exit 0, static/build/package pass, load/gameplay not_run, 16 s; VALIDATION.md started |
| T22 | `mrforge check-load <id>`: verifies deployed files + loader, scans the newest game log and `Galacta.log` for signatures in `errors.json`, prints what to look at in game; `--confirm "<note>"` records owner-observed load/gameplay results in the project | done | T20 | unit tests on synthetic logs; live after the owner's first in-game check | synthetic-log tests incl. --confirm; live scan of newest game log + Galacta.log. Owner in-game check still pending |
| T23 | `mrforge plan "<request>"`: router over `routes.json` -> route, exact command sequence, documents, things to avoid, availability from doctor. Routes: recolor/retexture/logo/skin tone -> `texture`; glow/tint/roughness parameter -> `material`; new model/body shape/outfit swap -> `mesh` (v0.2); jiggle/physics -> `physics` (not in v0.1, says so) | done | T09, T07 | test table: at least 12 sample requests map to the expected route | 15-request table maps to expected routes |
| T24 | Agent and repo docs: `AGENTS.md` (runbook: sources of truth, module map, loop, boundaries), `CLAUDE.md` (pointer), `skills/marvelrivals-forge/SKILL.md` (cold start: doctor -> plan -> skin inspect -> new -> extract -> edit -> `tex sheet` and look at it -> build -> validate -> package -> deploy -> check-load), `README.md`, `SECURITY.md`, `THIRD-PARTY.md`, `CHANGELOG.md`, `DECISIONS.md` (from the section below), `VALIDATION.md` | done | T23 | test: version mirrors agree (`__init__`, CHANGELOG top entry, STATE, SKILL.md); grep finds no drive letters or user names in tracked files | tests: version mirrors agree; no drive letters/user names in tracked files |
| T25 | `Install.ps1`, `Uninstall.ps1`, `START-HERE.bat`: `.venv`, `pip install -e .`, one user-PATH shim for `mrforge`, optional `-Skills` copy into detected agent skill folders; second run converges; uninstall removes only what install added; `.mrforge/` and `projects/` survive both | done | T24 | live: run install twice -> one PATH entry, `mrforge version` works from another folder; uninstall then reinstall keeps a dummy project | live: two installs -> 1 PATH entry, `mrforge version` from another folder; uninstall removes entry; reinstall keeps dummy project and .mrforge |
| T26 | `.github/workflows/ci.yml`: tests on ubuntu + windows, Python 3.10 and 3.13; CLI smoke (`capabilities`, `plan`); windows `toolchain` job runs `mrforge setup` for real and the version probes; `install` job runs the installer twice and the uninstaller | done | T25 | local suite green; after T28, CI green on the pushed SHA | workflow written (tests matrix, toolchain, install, release-archive); local suite green; CI result recorded at T28 |
| T27 | `tools/build_release.py`: `artifacts/MarvelRivals-Forge-<ver>.zip` from `git ls-files` only, deterministic; `SHA256SUMS`, `manifest.json`, build receipt | done | T26 | built twice -> identical bytes; archive has no `LOCAL.md`, `.mrforge/`, `projects/` | built twice -> identical SHA256SUMS; 72 tracked files; no LOCAL.md/.mrforge/projects |
| T28 | Publish v0.1.0: create public GitHub repository `MarvelRivals-Forge` under the owner account (MIT); push `main`; wait for every check on that exact SHA; query Dependabot, code-scanning and secret-scanning alerts; tag `v0.1.0`; release from the validated tag with the T27 assets; download and re-hash the published asset | done | T21, T27 | `gh run list` green on the tagged SHA; alert queries return zero open (or are named unknown); published asset hash equals local | pushed 5e60e6c; CI 8/8 jobs green incl. real tool downloads on the runner (A10); CodeQL green; Dependabot/code-scanning/secret-scanning open alerts 0; tag v0.1.0; release published; downloaded asset SHA-256 f5c77aa3... equals local. Cross-OS: same file contents, deflate bytes differed (zlib vs zlib-ng) -> zips now stored |
| T29 | Register: one row in the bundle's companion registry and in the `ai-tooling-stack` forge table (bundle repo, its own commit and procedure); `app_paths.py --fix`; row in the private `PROJECTS.md`; verdict lines in the private `SAFE-TOOLS.md` for retoc-rivals-cli, UAssetTool, fmodel-mcp, ueformat-blender and the rivals-depot mapping source | partial | T28 | `mrforge doctor` runs by name from any folder; `companion_registry.py --verify` lists the forge | private parts done (PROJECTS.md row, SAFE-TOOLS.md verdicts, launcher on PATH via Install.ps1). Bundle registry row + ai-tooling-stack table: proposed as a separate bundle-repo session (own release procedure) |
| T30 | v0.2 mesh export: `fmcp.py` minimal MCP stdio client for `FModel.Mcp.exe --config <generated json>` (see ground truth for the protocol); `mrforge mesh export [--lobby]` -> `work/mesh/vanilla/*.uemodel` + material JSON + PNG. Override handling: when `fmodel_search_assets` shows the package also in a non-`pakchunk*` archive, export from a temporary vanilla view (hardlinks of the top-level game containers in a forge-owned folder on the game's volume, deleted in `finally`); hardlink failure -> `VANILLA_VIEW_UNAVAILABLE` naming the overriding mod | done | T28 | unit tests with a fake MCP server script; live: `SK_1061_1061303` exports in under 60 s and comes from `pakchunkCharacter-Windows` even while the override mod is deployed; no view folder left behind | A8 verified: hardlink view (154 links, 0.03 s) mounts 76 vanilla archives; SK_1061_1061303 + _Lobby export from pakchunkCharacter while the override mod is deployed (29.5 s both); no view left; fake-MCP unit tests (copy, leak refusal, cleanup, missing key) |
| T31 | v0.2 Blender leg: `mrforge mesh blend` (headless: add the ueformat-blender folder to `sys.path`, `register()`, `bpy.ops.uf.import_uemodel(files=[{"name": ...}], directory=...)`, save `.blend`), `mesh fbx` (`add_leaf_bones=False`), `mesh check` (bone names and hierarchy equal vanilla, material slot names and order equal vanilla, vertex groups are bones, triangle count) | done | T30 | live: LOD0 of `SK_1061_1061303` imports as 81410 vertices, 488 bones, 18 material slots; `mesh check` passes on the unmodified round trip and fails after a slot is renamed | live: 95,767 vertices, 488 bones, 18 slots (vanilla; the planning figure 81,410 was the override mod's mesh); check passes on the round trip, fails after renaming a slot; FBX 10.8 MB |
| T32 | v0.2 UE spike (needs UE 5.3.2, see Open questions): detect 5.3.2; `mrforge ue init` creates a project named exactly `Marvel` with IoStore off and plugins KawaiiPhysicsRivals `v2.1.0` and RivalsMeshMaterialManager `v1.2.0`; headless Python import of the FBX to the vanilla package path bound to placeholder Skeleton and material assets at the vanilla paths; headless cook; collect `Saved/Cooked/Windows/Marvel/Content/...` minus placeholders; `retoc-rivals-cli pack` (with hidden-material patching if the vanilla mesh has hidden slots); `mrforge validate`; owner checks in game. Write every verified step and failure into `knowledge/mesh-route.md` and `facts.json` | done | T31, owner installs UE 5.3.2 | live: the cooked, packed mesh passes `validate` and the owner confirms it renders in lobby and match; otherwise `blocked` at the exact failing step with its output | done with route changes: versioned cook (unversioned stock cook is misread with the game's mappings), UAssetTool create_mod_iostore as mesh packer (retoc refuses tagged cooks), RivalsMeshMaterialManager user data for slot tags, sockets off in Blender, unique per-slot FBX materials, armature named Armature. Package tier verified; in-game check pending (owner) |
| T33 | v0.2 productize: `mrforge mesh build`, rules `V-MESH` (no skeleton/physics leak, material tags equal vanilla `skeletal_mesh_info`, lobby mesh paired), `selftest mesh`, route docs, release `v0.2.0` by the T27/T28 procedure | done | T32 | selftest mesh passes live; CI green; release verified | `mesh build`, V-MESH, `selftest mesh [--lobby]` pass live; docs; v0.2.0 release by the T27/T28 procedure |
| T34 | Optional v0.2.x physics route: wrappers over `retoc-rivals-cli fix-kawaii-physics` and `--kawaii-options-json` with a tuning JSON per skin | superseded by T36 | T33 | - | retoc's Kawaii porter converts stock-plugin cooks; vanilla Post_*_Physics is already in the game schema, so the route edits it directly (D23) |

### v1.0.0 (planned 2026-11-25 against game build 1.1.4066382)

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| T35 | Refresh for game build 4066382: `sync`, `index`, upstream tool releases checked | complete | - | `cmd:mrforge doctor` exit 0, usmap+index ok | cmd:mrforge doctor @ 8c65ef7 exit=0 (usmap 4066382 ok after sync; index 318,153 pkgs); upstream releases unchanged (retoc 3.11.1, UAssetTool 1.5.9, fmodel-mcp 1.2.0, KawaiiPhysicsRivals 2.1.0, RMMM 1.2.0, UEFormat v10) |
| T36 | Physics route (editor-free): `extract --physics`, `phys list/set/add-chain/reset/presets`, ops in `work/phys_ops.json`, build via `from_json` with an immediate read-back, `V-PHYS`, V-LEAK allows edited `Post_*_Physics` | complete | T35 | `cmd:python tests/run_tests.py` green incl. phys tests | cmd:python tests/run_tests.py @ 8c65ef7 exit=0 (79 tests); cmd:mrforge selftest physics exit=0 (V-PHYS pass) |
| T37 | Body-shape op: `mrforge mesh inflate --bone <b> --factor <f>` (headless Blender, weight-driven, shape keys kept) | complete | T35 | `cmd:mrforge mesh inflate` live on the test project, then `mesh check` passes | cmd:mrforge mesh inflate --bone L_Breast_01_Jnt --bone R_Breast_01_Jnt --factor 1.25 exit=0 (2,358/2,443 verts); cmd:mrforge mesh check exit=0; mesh preview looked at |
| T38 | One build for every route: `mrforge build` stages textures, materials, physics and changed meshes into one container (UAssetTool packer when meshes are present, retoc otherwise); `mesh build` = build with all meshes | complete | T36, T37 | `cmd:python tests/run_tests.py`; live combined build | cmd:mrforge build (forge-v1-test) exit=0: 4 packages, routes texture+physics+mesh, UAssetTool packer; cmd:mrforge selftest mesh --lobby exit=0 (164 s) |
| T39 | Live end-to-end test mod on skin 1061303: body texture hue + chest inflate (game + lobby) + chest jiggle chains; build, validate (all package rules), package, deploy; `selftest physics` | complete | T38 | `cmd:mrforge validate` (project forge-v1-test) static/build/package pass; `cmd:mrforge selftest physics` exit 0 | cmd:mrforge validate (forge-v1-test) exit=0 static/build/package pass (V-TEX, V-PHYS, V-MESH; V-CONFLICT warn); package e689fa46...; deployed ZZZ-mrforge-forge-v1-test |
| T40 | Docs + version 1.0.0: routes/plan/doctor physics available, physics-route.md, facts, README, AGENTS, SKILL, CHANGELOG, DECISIONS, VALIDATION, STATE | complete | T39 | `cmd:python tests/run_tests.py` (version mirrors, no machine paths) | cmd:python tests/run_tests.py @ 8c65ef7 exit=0 (version mirrors 1.0.0, no machine paths) |
| T41 | Release v1.0.0: push main, CI green on the SHA, alerts 0, tag, release with build_release assets, re-hash the download; reinstall launcher + skill; doctor | complete | T40 | `cmd:gh run list` green on the tagged SHA; downloaded asset SHA-256 equals local | cmd:gh run view 45648917066 @ 132516c conclusion=success (8/8 jobs; push event did not fire, run dispatched); alerts open: dependabot 0, code-scanning 0, secret-scanning 0; tag v1.0.0 -> 132516c; release published (4 assets, a GitHub 500 left a draft that was completed); downloaded zip sha256 33fc5f7f... = local (sha256sum -c OK); Install.ps1 -Skills: 1 PATH entry, mrforge version 1.0.0 from another folder; mrforge doctor exit=0 |
| T42 | In-game check (load tier): owner opens the test mod in practice range (jiggle is in-match only) and lobby | partial: texture shown; v1.0.0 mesh deformed (-> T43); fixed mod awaiting look | T39 | `cmd:mrforge check-load --confirm "<note>"` | - |
| T43 | v1.0.1 mesh fix after the in-game look: centimetre FBX (no root-bone scale), imported normals, V-MESH bind pose + normals from a read-back of the built mod | complete | T42 | `cmd:mrforge validate` (forge-v1-test) | V-MESH pass with bind pose "equal to vanilla" for both meshes; normals p95 0.6 deg; 83 tests green |
| T44 | v1.1.0 lobby springs: `phys springs`, uepost (UE 5.3.2 rebuild of the vanilla lobby graph + MrforgeAnimTools springs), KawaiiPhysicsRivals pinned, doctor physics-lobby, setup --from fix | complete | T43 | `cmd:mrforge validate` (forge-v1-test) | V-PHYS pass for Post_1061303_Lobby_Physics (6 springs read back) and Post_1061303_Physics; 89 tests green |
| T45 | Owner looks at lobby springs; `--region chest|butt|thighs` + unweighted-bone guard; 12-spring test mod; tag/release v1.1.0 by the T41 procedure | complete | T44 | `cmd:mrforge check-load forge-v1-test --confirm "<note>"` | owner saw lobby chest jiggle; 12 springs read back, validate pass; 92 tests; release assets re-hashed |
| T46 | Sound route (v1.2): snd.py bank reader/writer (in-place PCM media, HIRC untouched), `extract --sounds`, `sound list/replace/reset`, build (hybrid companion pak, pak-only sound mods), V-SND read-back, bank V-CONFLICT, doctor route sound | complete | T45 | `cmd:python tests/run_tests.py` | unedited rebuild byte-identical on bnk_sfx_1061303, bnk_display_1061303, bnk_ui_battle; 101 tests |
| T47 | Live: forge-v1-test gets a 3-tone beep on primary fire (left_release1..3) and the hero-select hover sound; build, validate (V-SND), redeploy | complete | T46 | `cmd:mrforge validate` (forge-v1-test) | build 287 s, one IoStore container (5 packages + 2 banks + 1 streamed .wem in the companion pak); validate all pass incl. V-SND, V-MESH, V-PHYS; redeployed |
| T48 | Owner hears the beep (hero select hover, practice range primary fire); then tag/release v1.2.0 by the T41 procedure | complete | T47 | `cmd:mrforge check-load forge-v1-test --confirm "<note>"` | owner heard the beep; check-load gameplay tier recorded; release assets re-hashed |
| T49 | Game patch 4117081 + effortless body edits (v1.3): `mrforge rebase` (packages, meshes, banks re-extracted; edits kept; patch diff reported), build refuses stale projects, `--region` on `mesh inflate` and `phys add-chain`, plan keywords | complete | T48 | `cmd:python tests/run_tests.py`; live rebase + build + validate on forge-v1-test and a fresh region project | 108 tests; selftests texture/physics/mesh --lobby pass on 4117081; forge-v1-test rebased (68 s, nothing changed by the patch), built 320 s, validate all pass, redeployed; region project (inflate butt+thighs 12.6k/13.4k verts, 4 chains, 12 springs) built 315 s, validate all pass |
| T50 | Field report: LOCAL.md tool table points at recycled Tools\Github copies; point at .mrforge\tools; setup guidance; fix `setup --force --from <own tools>` deleting the copy; name missing `--from` folders; release v1.3.1 | complete | T49 | `cmd:python tests/run_tests.py`; live `mrforge setup` | 110 tests (2 new, the self-copy one failed first with the folder gone); live: setup reuses 6 installed copies, a recycled `--from` path is named, `--force --from .mrforge/tools --only retoc-rivals-cli` keeps the copy, probe ok |
| T51 | MSIX redirect repair: reinstall into real %LOCALAPPDATA% from an unpackaged terminal, prove the redirected copy is not needed, retire it; Install/Uninstall guard (exit 3) with a test that fails first; release v1.3.2 | complete | T50 | `cmd:python tests/run_tests.py`; unpackaged `mrforge doctor` | guard test failed first (exit 0), passes after; agent shell refused live (probe: writes redirected, no package identity); unpackaged install: 111 tests, real bin + install.json; doctor ok by name and via launcher, also with the redirected copy renamed; redirected copy (16 files) moved out and deleted |
| T52 | Mantis 1020800 field reports: springs --new-lobby (new lobby blueprint + lobby mesh ref), per-skeleton regions (breast_l rig), LOD-only slots at FBX, null-in-vanilla slots, plan body words; knowledge from the field; release v1.4.0 | complete | T51 | `cmd:python tests/run_tests.py`; live plain `mrforge build` + `validate` on a copy of the 1020800 project | 116 tests (new: rig regions, new-lobby flow, lobby mesh cooked with the new path, null slot, plan table); Blender FBX on the pristine 1020800 blend adds MI_1020800_LOD2_MAT (12 slots); project copy: build 214 s, 4 packages, validate all pass (V-PHYS x2, V-MESH x2) without the wrapper |

Decisions (v1.0.0)
- D23 Physics edits go into the vanilla `Post_<skin>_Physics` AnimBlueprint by JSON (UAssetTool to_json/from_json), appending `Chains[]` entries to an existing KawaiiPhysics node; the anim graph is not touched. Rejected: authoring a new AnimBP in Unreal (drops the vanilla pose drivers/rivets unless re-imported; graph wiring is not scriptable headless), adding graph nodes by JSON (class layout and node data tables would have to be rebuilt).
- D24 The new chain's host is the KawaiiPhysics node evaluated last (pose-link order), so it runs after the constraint/rivet nodes that write the same bones.
- D25 Only inner struct headers are dropped when a zero field becomes non-zero; dropping the node-level header corrupts the export (verified).
- D26 One container per mod: when a build includes cooked meshes, UAssetTool `create_mod_iostore` packs everything (verified with texture + physics legacy assets); otherwise retoc as before.

Assumptions (v1.0.0)
- A11 The game runs KawaiiPhysics `Chains[1..]` added to a vanilla node (the game's own data already uses up to 11 chains per node). Check: T42.
- A12 The lobby `Post_<skin>_Lobby_Physics` has no KawaiiPhysics node for 1061303, so lobby jiggle needs an authored AnimBP (out of v1.0 scope; reported as a gap).

Risks (v1.0.0)
- A chain that runs after a rivet leaves rivet-driven accessories (e.g. a chest bow) following the un-jiggled pose; visible only in motion.

## Tasks v1.5.0 - v1.8.0 (moved from PLAN.md on 2026-12-15)

### v1.5.0 (upgrade audit 2026-12-03, game build 1.1.4159728)

Ranked by cost to the owner: broken or untrue, fragile, slow or wasteful, untidy. Findings with file:line and
command output: "Audit findings 2026-12-03" under Decisions.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| U01 | Game patched to 4159728: sync mapping, build index, selftests texture/physics/mesh --lobby, rebase + rebuild + validate the live test mod | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 9fd7c93 exit=0 (doctor 4159728, selftest texture 19.9 s, physics 18.5 s); selftest mesh --lobby 414 s pass and test mod rebase/build/validate all pass on the pre-commit tree (VALIDATION.md) |
| U02 | `doctor` reported ok/exit 0 with no mapping for the installed build (3 routes unavailable): any failed check now fails doctor with its fix | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U03 | A plain install (`pip install .`, `uv tool install`) shipped without the tool pins and the Unreal plugin: lock moved into the package, package-data covers `unreal/**`, state falls back to `~/MarvelRivalsForge` outside a checkout; CI installs plain | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U04 | Reviewer defects in mesh/uebuild/uepost/tex/mat/phys/snd/blender scripts (list under Decisions) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U05 | Log could not explain a failure (exit code only): CLI errors and failed tool output tails are logged | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U06 | Mapping download accepted truncated files and wrote in place: size checked against the depot listing, atomic write | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U07 | One gate with a `failures` list and a quick mode: `tools/verify.py` (tests in parallel, CLI contract, wheel contents, reproducible release, `--live`); CI runs it | complete | U03 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U08 | Fresh mods scan ran one tool process at a time (19.7 s for 261 containers): parallel | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U09 | `home()` created six folders on every call (each log line, each tool run) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U10 | Usage errors pointed at `--help` only: usage line and closest command in `fix` | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U11 | Dead code: `mods.scan(exclude_prefix)`, `project.env_project` | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U12 | pyproject: deprecated license table, unused `wheel` requirement; CI on Python 3.10 + 3.14 (3.13 was the newest tested, the machine runs 3.14) | complete | U03 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U13 | `uabs-companion.json` (bundle registration, forge standard) | complete | - | file:uabs-companion.json | file:uabs-companion.json @ 9fd7c93; accepted by the bundle companion_registry --verify (verifier) |
| U14 | Lessons inbox (2 files): radial warp already in knowledge; inflate failure report | complete | U04 | file:lesson-inbox/ | inbox (then named lessons/) held README.md only; both closed with lesson.py done |
| U15 | Docs in step: AGENTS, README, SKILL, STATE, VALIDATION, CHANGELOG 1.5.0; PLAN history moved to `docs/PLAN-HISTORY.md` (PLAN.md was 48 KB) | complete | U01-U14 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 9fd7c93 exit=0 (121 tests, cli-contract, wheel 64 files, release reproducible) |
| U16 | Workspace: 10 `artifacts/v*.snapshot.zip` + 2 version folders (prune report, apply after the owner agrees) | complete | - | file:artifacts/ | The bundle `prune_backups.py` report lists 0 items here (it does not match `v*.snapshot.zip`; lesson filed with the bundle). By hand: keep `MarvelRivals-Forge-1.5.1.zip` + `MarvelRivals-Forge-1.5.0.zip` (rollback) and the three receipt files; delete `MarvelRivals-Forge-1.4.0.zip`, the `v0.1.0`..`v1.3.1` snapshot zips and the `v1.3.2`, `v1.4.0` folders (about 9 MB). Done 2026-12-03 with the owner's yes: `artifacts/` holds the 1.5.1 and 1.5.0 zips and the three receipt files (file:artifacts/ @ a09f600) |
| U17 | Release v1.5.0: gate, push, CI green on the exact commit, tag, release assets, hashes verified, skill copies updated, doctor | complete | U01-U15 | cmd:gh release view v1.5.0 | cmd:gh release view v1.5.0 @ ca2e693 exit=0 (tag v1.5.0 = ca2e693; CI run 47230436283 and CodeQL green on that commit; 0 open Dependabot/code-scanning/secret-scanning alerts; downloaded zip sha256 deb60e53...42d47b4f = SHA256SUMS = local build; skill copies replaced; `mrforge doctor` exit 0 on build 4159728) |
| U18 | Verifier on v1.5.0: 19 errors without a `fix` (cli handlers, catalog, checkload, project, tools, uat); guard test over every raise site | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py --live @ aae2089 exit=0 (123 tests, cli-contract, wheel 64 files, release reproducible, doctor build 4159728, selftest texture 17.2 s, physics 18.5 s); mrforge selftest mesh --lobby @ aae2089 exit=0 (320 s) |
| U19 | Verifier on v1.5.0: tool output reached error messages unredacted and was cut first; redacted once in `util.run` (and fmodel-mcp stderr lines) | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py --live @ aae2089 exit=0 (123 tests, cli-contract, wheel 64 files, release reproducible, doctor build 4159728, selftest texture 17.2 s, physics 18.5 s); mrforge selftest mesh --lobby @ aae2089 exit=0 (320 s) |
| U20 | Release v1.5.1 (same path as U17), live rerun on the released source | complete | U18, U19 | cmd:gh release view v1.5.1 | cmd:gh release view v1.5.1 @ ff2c1b1 exit=0 (tag v1.5.1 = ff2c1b1; CI run 47232925226 and CodeQL green on that commit; 0 open alerts; downloaded zip sha256 638e6bfc...7cab8e66 = SHA256SUMS; skill copies updated; `mrforge doctor` exit 0) |

### v1.6.0 (field lessons, 2026-12-04)

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| W01 | `tex replace` shipped the extracted top-mip size (1024) instead of the declared 2048 | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W02 | Zero-valued scalar edit wrote an unreadable material; validate crashed; build reads materials back | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W03 | `mat set --add` for parameters the instance does not override; `mat list` shows addable ones | complete | W02 | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W04 | `phys limits` (list / scale cloth collision capsules; replayed, rebased, reset, V-PHYS) | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W05 | `phys list` counts chains/springs/nodes per asset; warns on edits to an asset without chains; butt region on Leg_Fix_05 rigs | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W06 | `mesh export --from-mod` (donor/reference meshes, textures, materials, physics) | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W07 | `mesh check` seam test (jiggle-bone weight seams fail, others warn); `build` runs it before the cook | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W08 | `mesh preview` textured, posed, jiggled, close-ups, contact sheet | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W09 | Knowledge `quality` + SKILL quality bar; docs in step; lessons closed | complete | W01-W08 | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 925efcd exit=0 (143 tests, cli-contract 55 commands, wheel 66 files, release reproducible, doctor build 4159728, selftest texture 19.3 s, physics 20.1 s); mrforge selftest mesh --lobby exit=0 (402 s); verifier PASS on 925efcd (all nine lessons resolved, run in scratch projects) |
| W10 | Release v1.6.0: gate, live, push, CI green on the commit, tag, assets verified, install, doctor | complete | W01-W09 | cmd:gh release view v1.6.0 | cmd:gh release view v1.6.0 @ 15e4c02 exit=0 (tag v1.6.0 = 15e4c02; CI run 47319863113 and CodeQL green on that commit; 0 open alerts; downloaded zip sha256 34b02e9e...62903f5c = SHA256SUMS; skill copies updated; `mrforge doctor` exit 0; live runs were on 925efcd, later commits change one error hint and docs) |

### v1.7.1 completion (lessons inbox 2026-12-05, Tinsel Tail Acorn 0.5.0 audit round)

v1.7.1 was committed and tagged locally (d5360dd) but never pushed/released when four lessons landed (01:44).
Validated against current code before folding: every lesson holds (detail in each lesson file; retoc pack of an
unchanged stage reproduced identical containers in testing, so the varying layer is the UE cook, and the docs say
so). The unpublished local tag moves to the completed commit; remote latest stays v1.7.0 until X05.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| X01 | Orphaned child processes: Windows job (KILL_ON_JOB_CLOSE) for `run` children and the fmodel-mcp client; timeout/interrupt kills the whole tree; regression tests (hard-killed parent, timeout grandchild). Live orphan UnrealEditor-Cmd PID 20444 (parent dead, CPU 5477 s and climbing) terminated and verified gone | complete | - | cmd:python tests/run_tests.py | cmd:python tools/verify.py --live @ 32e9527 exit=0 (152 tests incl. ProcessLifetime hard-kill + timeout-tree; doctor 4159728, selftest texture/physics pass); mrforge selftest mesh --lobby @ 32e9527 exit=0 (382.7 s, no UnrealEditor-Cmd left); orphan PID 20444 killed and verified absent |
| X02 | Deterministic claims scoped to zip assembly (packaging knowledge, package/variant docstrings and help, SKILL) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --live @ 32e9527 exit=0; retoc pack x2 over an unchanged stage byte-identical (live, this session) |
| X03 | `mrforge variant`: report per-entry sha256 (`files`); warn when explicit `--default` differs from the `dist/` triple | complete | X02 | cmd:python tests/run_tests.py | cmd:python tools/verify.py --live @ 32e9527 exit=0 (VariantZip hash + warning tests) |
| X04 | Deployed-folder-vanished doc line in packaging knowledge (low confidence, cause unconfirmed) | complete | - | file:src/mrforge/knowledge/packaging.md | file:src/mrforge/knowledge/packaging.md @ 32e9527 (forge deletion paths audited in deploy.py: undeploy only) |
| X05 | Release v1.7.1: full gate, push, CI green on the exact commit, move unpublished tag, release assets hash-verified, lessons closed, doctor | complete | X01-X04 | cmd:gh release view v1.7.1 | cmd:gh release view v1.7.1 @ e379ef2 exit=0 (tag v1.7.1 moved from unpublished local d5360dd to e379ef2 before first push; CI run 47487715008 + tag run 47487717061 + CodeQL 47487714478 green on e379ef2; downloaded asset sha256 89501e01...c0df = SHA256SUMS = local build; 0 alerts; Install.ps1 -Skills ok (152 tests, skill copies updated); mrforge doctor exit 0; lessons folder holds README only) |

### v1.7.2 + v1.7.3 (external edits validated 2026-12-05)

An agent in a mod-making session edited `unreal/import_mesh.py` directly instead of dropping a lesson: skip the
skeleton rename when UE's auto-created skeleton already sits at the vanilla target path (UE names it
`<Mesh>_Skeleton` beside the imported mesh; renaming an asset onto itself fails), same guard for the physics
asset. Validated before adopting: live UE probe confirmed the auto-names (`SK_ProbeMesh_Skeleton`,
`SK_ProbeMesh_PhysicsAsset` beside the mesh); `build_postprocess.py` needs no guard (its tmp skeleton source
can never collide with the vanilla path). Owner resolves the edit-vs-lesson process side separately.
The same session then committed 1.7.3 (bind-pose normals coverage skip) and pushed 1.7.2+1.7.3 to main
unreleased; reviewed here: coverage denominator is the `a[::7]` sample, backward-compatible when the key is
absent, with one rough edge fixed (`sampled: 0` must not skip). Five Angela-round lessons folded in the same pass.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| X06 | Validate the external edits (import_mesh guard, normals coverage) and fold the five new lessons | complete | - | cmd:python tools/verify.py --live | cmd:python tools/verify.py --live @ 9b4b115 exit=0 (152 tests); mrforge selftest mesh --lobby @ 9b4b115 exit=0 (323.6 s); live UE naming probe (SK_ProbeMesh_Skeleton/_PhysicsAsset); mrforge conflicts --project exit=0 live; lessons closed into AGENTS/packaging/quality/mesh-route @ 9b4b115 |
| X07 | Release v1.7.3 (includes 1.7.2): gate, push, CI green on the exact commit, tag, assets verified, alerts, install, doctor | complete | X06 | cmd:gh release view v1.7.3 | cmd:gh release view v1.7.3 @ 171c8f9 exit=0 (CI main run 47582179661 + tag run 47582181788 + CodeQL 47582179157 green on 171c8f9; downloaded asset sha256 e77a01cc...11a2 = SHA256SUMS = local build; 0 alerts; Install.ps1 -Skills ok; doctor exit 0; lessons folder holds README only) |

### v1.7.4 (Project Galacta integration, 2026-12-06)

Owner request: integrate Project Galacta into the forge so an agent knows how to work with it. Evidence base:
the installed container inspected live (`!ProjectGalacta_9999999_P`, v1.5.0, 103 packages - 100 own under
`Marvel/Content/Marvel/ProjectGalacta/` plus 3 vanilla login/settings overrides; structs read back with
UAssetTool) and the upstream modder docs (projectgalacta.dev Skin Swapping / Skin VFX / Companion App,
NexusMods 12806). Scope decision: detection + routing + knowledge (the forge's existing AI-facing surface),
explicitly not a new build kind - no mrforge command authors `GAL_ModSkinConfig`/`GAL_ModVFXConfig` yet, and
the doc/route/skill say so instead of implying one.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| G01 | Galacta knowledge doc + six facts + `galacta` plan route + doctor `project_galacta` check + skill/AGENTS sections, plan-table entries, doctor test | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --live @ e323581 exit=0 (153 tests, CLI contract, wheel 67 files, release archive, doctor + texture/physics selftests); live: doctor `project_galacta` ok naming `!ProjectGalacta_9999999_P`, plan Galacta request -> `galacta`, `facts --grep galacta` = 6, `knowledge project-galacta` full text; container structs read back with UAssetTool (see VALIDATION v1.7.4) |
| G02 | Release v1.7.4: full gate, push, CI green on the exact commit, tag, assets verified, alerts, install, doctor | complete | G01 | cmd:gh release view v1.7.4 | cmd:gh release view v1.7.4 @ f620f05 exit=0 (CI main run 47620981227 + tag run 47621123477 + CodeQL 47620980715 green on f620f05; downloaded asset sha256 d9339405...4e9b = SHA256SUMS = local build; 0 alerts; Install.ps1 -Skills ok, installed 1.7.4 doctor exit 0 with `project_galacta` ok and plan -> `galacta`; lessons folder holds README only) |

### v1.8.0 (upgrade audit 2026-12-08, v1.7.4 @ 8c3d4e8, game build 1.1.4159728)

Ranked by cost to the owner: broken or untrue, fragile, slow or wasteful, untidy, then features. Findings with
file:line and numbers: "Audit findings 2026-12-08" under Decisions. Second opinion: local backroom model agreed
with the ranking (moved V05 up), found nothing new.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| V01 | `conflicts --mine` and V-CONFLICT miss mesh/lobby packages and hide every other forge project's deploy folder: packages from the build receipt (else lock + mesh export), exclude only this project's own `*-mrforge-<id>` folder | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (tests test_conflict_with_another_forge_project_and_not_with_itself + test_conflicts_project_counts_mesh_and_built_packages; live selftest sound V-CONFLICT names ZZZ-mrforge-forge-v1-test, hidden in 1.7.4); code @ 0a98ab4 |
| V02 | `selftest texture` ignores `--game` at its build step | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (selftest texture live pass); code @ 0a98ab4 |
| V03 | Blender lookup: PATH beat `MRFORGE_BLENDER`; doctor ignored `MRFORGE_BLENDER` | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (doctor mesh-export reports blender 5.3.1 via find_blender); code @ 0a98ab4 |
| V04 | Error contract: V-MESH errors without `fix`, empty selftest/MCP_TIMEOUT fixes, Ctrl+C leaves `errors[]` empty | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick @ 01768c3 exit=0 (test_interrupt_is_reported_with_a_fix, test_every_error_has_a_fix); code @ 0a98ab4 |
| V05 | Sound bank conflict scan: one unreadable pak skipped the whole check; bank lists uncached | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (test_tampered_pak_and_bank_conflict with an unreadable pak; live selftest sound 45.3 s -> 4.1 s cached); code @ 0a98ab4 |
| V06 | `plan` claimed the texture route available with no mapping for the installed build; tool probes re-run on every `plan`/`capabilities` (cache keyed on exe size+mtime) | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0; median of 9: plan 644->367 ms, capabilities 685->346 ms, doctor 1533->588 ms; code @ 6a010e4 |
| V07 | Atomic writes: `save_json` fixed `.tmp` name collides across processes; tool download written in place | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick @ 01768c3 exit=0 (Tools download tests through .part); code @ 6a010e4 |
| V08 | Untidy: dead `SOFT_FALLBACK`, duplicated deterministic zip writer, per-process fmodel-mcp configs never deleted, sheet images left open, broken line continuation | complete | - | cmd:python tools/verify.py --quick | cmd:python tools/verify.py @ 01768c3 tree exit=0 (variant/package zip determinism tests unchanged); code @ 6a010e4 |
| V09 | `mrforge clean`: report (default) / `--apply` caches of superseded game builds (keep current + previous), dead per-process files, tool folders not in the lock | complete | V08 | cmd:python tools/verify.py --quick | cmd:python tools/verify.py --quick @ 01768c3 exit=0 (Clean tests); live report 50 items 121.6 MB, not applied; code @ 6aaaf1f |
| V10 | `mrforge selftest sound` (extract banks, replace one event, build, validate, package) in `verify --live` | complete | V05 | cmd:python tools/verify.py --quick --live | cmd:python tools/verify.py --quick --live @ 01768c3 exit=0 (selftest sound 4.1 s; first live run 45.3 s pass); code @ 588099b |
| V11 | Python: 3.10 is end-of-life, 3.15 is out: `requires-python >=3.11`, CI on 3.11 + 3.15 | complete | - | cmd:python tools/verify.py | cmd:python tools/verify.py @ 01768c3 tree exit=0 on 3.14; 3.11/3.15 by CI on the release commit (V13) |
| V12 | Docs, version 1.8.0, CHANGELOG, STATE, SKILL, AGENTS, VALIDATION | complete | V01-V11 | cmd:python tools/verify.py | cmd:python tools/verify.py @ 01768c3 tree exit=0 (version mirrors test, wheel 69 files, release reproducible) |
| V13 | Release v1.8.0: gate, push, CI green on the exact commit, tag, assets verified, alerts, install, doctor | complete | V12 | cmd:gh release view v1.8.0 | cmd:gh release view v1.8.0 (2026-12-15): published 2026-12-08T20:34Z with MarvelRivals-Forge-1.8.0.zip, SHA256SUMS, manifest.json, build-receipt.json; 1.8.1 and 1.8.2 released since |

## Tasks v1.9.0 (audit 2026-12-15; moved from PLAN.md at the v1.9.0 release)

| ID | Task | Status | Verify | Evidence |
|---|---|---|---|---|
| R1 | Phys readback composes `set` ops over `add_chain` params (build stopped PHYS_READBACK_FAILED on a legitimate edit; fix text no longer sends users to `phys reset`) | complete | cmd:python tools/verify.py --quick | tests test_set_after_add_chain_verifies_the_composed_value, test_set_after_add_chain_builds; released @ f468bfc |
| R2 | `rebase` drops gone unedited packages (lock packages + texture/material/physics records, warning, `dropped_unedited`); gone edited ones keep REBASE_PACKAGE_GONE | complete | cmd:python tools/verify.py --quick | tests test_rebase_drops_gone_unedited_package, test_rebase_refuses_gone_edited_package; released @ f468bfc |
| R3 | Records to current truth: PLAN live rows, STATE, QUALITY | complete | file: PLAN.md, STATE.md, QUALITY.md | quality_record.py check |
| R4 | Agent contract: brief `capabilities` + `--full`, bounded listings, usage envelope `error`/`fix`/`next`, `phys presets` without a project, doctor skill drift by content hash + vanished config paths, one contract home | complete | cmd:python tools/verify.py | tests test_default_listings_stay_under_the_ceiling, test_usage_error_envelope_names_the_next_command (and its Python 3.15 wording, test_usage_error_reads_argparse_suggestion_wording), test_installed_skill_drift_by_content_hash, test_agent_contract_has_one_home |
| R6 | Field lessons into knowledge/skill; owner verdict on Tinsel Tail Acorn verbatim (VALIDATION, QUALITY) | complete | file: knowledge/quality.md, SKILL.md, VALIDATION.md | lesson.py done for both inbox files |
| R7 | `conflicts` and V-CONFLICT name a `predicted_winner` per package (labelled assumption A3) | complete | cmd:python tools/verify.py --quick | tests test_conflicts_name_the_predicted_winner, test_scan_flags_and_conflicts; live `conflicts --mine` on forge-v1-test |
| R8 | Public test carried a private account literal; extra private tokens now come from `MRFORGE_PRIVATE_TOKENS` | complete | cmd:git grep -i for the old literal (none) | test_no_machine_paths_in_tracked_files |
| R9 | Warn-only outlier check on `phys add-chain`/`set` | complete | cmd:python tools/verify.py --quick | test_outlier_warnings |
| R10 | `clean` lists Unreal cook output, reports the plugin cache size only; `build_release.py` keeps the current zip plus one rollback | complete | cmd:python tools/verify.py --quick | test_unreal_cook_output_listed_plugin_cache_kept, test_release_keeps_current_and_one_rollback_zip |
| R5 | Release v1.9.0 by the documented path | complete | cmd:gh release view v1.9.0 | cmd:python tools/verify.py @ f468bfc exit=0; cmd:python tools/verify.py --quick --live @ f468bfc exit=0; CI 49637555962 + tag CI 49637949666 + CodeQL 49637555488 green on f468bfc; alerts 0/0/0; v1.9.0 published with MarvelRivals-Forge-1.9.0.zip (sha256 ddf70bc1...9c4d28), SHA256SUMS, manifest.json, build-receipt.json, downloads equal SHA256SUMS and the local build; Install.ps1 -Skills (Windows PowerShell 5.1) exit 0; mrforge doctor exit 0, skill_copies ok |

## Archived planning notes (moved from PLAN.md on 2026-12-15)

Kept as history. Current module map: AGENTS.md; decisions: DECISIONS.md; open work: PLAN.md.

### Architecture

```
MarvelRivals-Forge/
  src/mrforge/        cli, home, game, tools, sync, doctor, catalog, index, mods, project, extract,
                      tex, mat, build, validate, package, deploy, plan, (v0.2: fmcp, mesh, ue)
  src/mrforge/knowledge/   facts.json routes.json errors.json skins.json SOURCES.json *.md
  src/mrforge/blender/     headless Blender scripts (v0.2)
  skills/marvelrivals-forge/SKILL.md
  tests/              offline unit tests, synthetic fixtures, tool shims; live tests behind --live
  tools/build_release.py
  src/mrforge/tools.lock.json  pinned upstream tools with hashes
  .mrforge/           (ignored) tools, caches, keys, receipts, logs
  projects/           (ignored) mod projects
```

Data flow for the default route (no Unreal Editor):
vanilla containers -> `UAssetTool extract_iostore_legacy` -> legacy `.uasset/.uexp/.ubulk/.uptnl` -> PNG / JSON
-> edit (recorded ops) -> `inject_texture` / `from_json` -> staging tree -> `retoc-rivals-cli pack`
-> `<Name>_9999999_P.{pak,utoc,ucas}` -> validate (round-trip) -> zip -> deploy folder in `~mods`.

Evidence tiers reported separately on every build: `static`, `build`, `package`, `load`, `gameplay`.
The forge can prove the first three; the last two need the game running and are recorded only from the
owner's confirmation.

### Verified ground truth (observed 2026-11-15 on the build machine)

Game and layout
- Install has `MarvelGame/version.json` with `version` and integer `changelist`; changelist equals the build
  number in the mapping file name. Engine 5.3.2; CUE4Parse profile `GAME_MarvelRivals`.
- Containers: `MarvelGame/Marvel/Content/Paks/*.{pak,utoc,ucas,sig}` (39 IoStore containers incl. `global`,
  589,956 packages). Mods: `Paks/~mods/**`, subfolders allowed (the mod manager deploys one folder per mod,
  ordered by an `AAA-`.. prefix).
- Skin assets: `Marvel/Content/Marvel/Characters/<hero 4 digits>/<skin 7 digits>/` with
  `Meshes/SK_<hero>_<skin>.uasset`, `Meshes/SK_<hero>_<skin>_Lobby.uasset`, `Materials/MI_<skin>_<Part>.uasset`,
  `Materials/Lobby/...`, `Textures/T_<skin>_<Part>_{D,N,ORM,S,M}.uasset`, `Post_<skin>_Physics.uasset`,
  `Post_<skin>_Lobby_Physics.uasset`. A skin's materials can reference textures of another skin id of the same
  hero (seen: skin 1061303 pulling `1061001` textures), so editing a shared texture changes every skin using it.
- Mod file name: `<Name>_9999999_P.{pak,utoc,ucas}`; mount point `../../../`; community mods on disk show
  `container_flags: Compressed | Indexed`, Oodle.
- Loading needs the ASI loader + UTOC signature bypass in `Binaries/Win64` (present on the build machine).

retoc-rivals-cli 3.11.1
- `info <utoc>`, `manifest <utoc> [--filters]`, `unpack <utoc> --output <dir> --game-paks-dir <paks>`,
  `pack <rawdir> --output <dir>` (default Oodle, appends `_9999999_P`, output name = input folder name),
  `pack-dir`, `fix-kawaii-physics`. Options seen in `--help`: `--no-mod-suffix --compression --kawaii-physics
  --kawaii-physics-usmap --keep-existing-chains --kawaii-options-json --patch-default-hidden-mats
  --default-hidden-material-bitmaps --game-paks-dir --full-iostore-check --obfuscate --strip`.
- Upstream changelog 3.11.1: since Season 11 the game's anti-cheat reports encrypted, obfuscated and stripped
  mods. The forge therefore emits plain containers only and flags such mods in `doctor`.
- Release asset hash (upstream `.sha256`): `4d4f06db77b12f53000f082f324ac6e40f47b4f08e126029d70c56e8eaeb12a4`.

UAssetTool 1.5.9
- `extract_iostore_legacy <paks> <out> --filter <substr...> [--with-deps] [--mod <utoc|dir>]`: without `--mod`
  it loads only the top-level game containers (vanilla, ignores `~mods`); 1 texture in about 6 s.
- First extraction downloads `oo2core_9_win64.dll` next to the exe (it did so on the build machine).
- `extract_texture <uasset> <png> --usmap`, `inject_texture <base> <image> <out> --usmap` (pixel format kept,
  full mip chain: `.uasset .uexp .ubulk .uptnl`), `batch_extract_texture`, `batch_inject_texture`,
  `to_json` / `from_json`, `batch_detect`, `skeletal_mesh_info <uasset> <usmap>` (material slots, slot names,
  gameplay tags such as `MaterialTag.*`), `list_iostore`, `is_iostore_encrypted`, `create_mod_iostore`.
- Proven end to end: vanilla `T_1061303_Body_01_D` (2048x2048, `PF_DXT1`, 12 mips) -> PNG -> edited -> injected
  -> `retoc pack` -> 1 package, 4 chunks, not encrypted -> extracted back from the mod -> PNG differs from the
  edited input by RMSE 0.27% (block-compression loss only).

fmodel-mcp 1.2.0 (CUE4Parse 1.2.2)
- Stdio MCP server: newline-delimited JSON-RPC 2.0. `initialize` (protocolVersion `2025-11-25`), then
  `notifications/initialized`, then `tools/call`; results arrive in `result.structuredContent`.
- Config JSON (`--config`): `inputRoots[]`, `outputRoot`, `oodleLibrary`; unknown fields are rejected; paths
  given to tools must be absolute and inside an input root; symlinks and junctions are refused.
- `fmodel_open_game {options:{directory, game:"GAME_MarvelRivals", mappingsPath, aesKeys:{<32 zeros>: key}}}`
  mounted 570 archives (it also mounts `~mods`). `fmodel_search_assets` returns one hit per archive with an
  `archive` field. `fmodel_start_export {sessionId, request:{paths[], mode:"converted", meshFormat:"UEFormat",
  textureFormat:"Png"}}`; poll `fmodel_job_status` field `state` until it leaves
  `queued/running/finalizing/cancelling`; `fmodel_close_game` before closing stdin (closing early cancels).
- `SK_1061_1061303` exported in 17 s: `.uemodel`, 17 material JSON files, 83 PNG textures. With an
  override mod deployed the export came from the mod, not vanilla.
- Opening a folder of loose legacy packages (UAssetTool output) mounts, but mesh conversion fails with a null
  reference. Do not use loose folders as a vanilla source.

Blender 5.3.0 + ueformat-blender 0.10.0
- Headless import works without installing the add-on: put its parent folder on `sys.path`, import
  `io_scene_ueformat`, call `register()`, then `bpy.ops.uf.import_uemodel`. Result for the mesh above: one mesh
  (81,410 vertices, 18 materials, 336 vertex groups) and one armature (488 bones); FBX export works.

Data sources
- Mappings and key: `SpaceDepot/rivals-depot` (`Mappings.json`, `usmap/`, `AES.json` field `mainKey`); the same
  source retoc downloads from. A file for build 4042190 (S11.0) exists.
- Hero/skin table: `natimerry/repak-rivals` `repak-gui/src/data/character_data.json` (fields `name, id, skinid,
  skin_name`; about 94 KB; Apache-2.0).
- Mesh tooling for UE 5.3.x: `X-zant/KawaiiPhysicsRivals` v2.1.0 (MIT, prebuilt for 5.3.2),
  `X-zant/RivalsMeshMaterialManager` v1.2.0 (Apache-2.0, `-Win64.zip`); retoc and UAssetTool read its
  per-slot tag and hidden-material carrier during packing.

### Audit findings 2026-12-03 (v1.4.0 @ 128c33a, game build 1.1.4159728)

Baseline: 116 tests pass in 37 s; `mrforge version` 153 ms direct, 241 ms through the PATH launcher; `doctor` 0.8 s
warm, 19 s after the mod folder changed; CI green on 128c33a; 0 open Dependabot/code-scanning/secret alerts; all six
tool pins equal their upstream latest release; skin table equals upstream (447 names, 833 skin folders in the build).

Main-session findings (file:line at 128c33a):

- U01 `mrforge doctor`: `game_build 1.1.4159728`, `usmap: fail "no mapping cached for build 4159728"`, routes
  texture/material/physics `unavailable`; STATE.md still said 4117081. After `sync` + `index` (345612 packages, 42
  containers, 6.5 s): `selftest texture` 20.7 s and `selftest physics` 21.9 s pass static/build/package.
- U02 `doctor.py:188` counted only payload/toolchain/game as hard failures and `cli.py:133-137` copied only those
  sections into `errors[]`: the run above printed `"ok": true`, exit 0.
- U03 `pip wheel .` at 128c33a: 57 files, no `tools.lock.json` (it sat at the repository root, `tools.py:23` read
  `forge_root()/tools.lock.json`), no `unreal/MrforgeAnimTools/**` (`pyproject.toml` package-data: `knowledge/*`,
  `blender/*`). After the fix: 64 files; a wheel installed into a clean venv answers `doctor` with `tools_lock: ok`
  and keeps state in `~/MarvelRivalsForge`.
- U05 `cli.py:916-921` logged argv, exit and seconds only; `util.py:151` logged a tool's rc without its output.
- U06 `sync.py:110-113` accepted any download of 1024+ bytes and wrote it in place.
- U08 `mods.py:81-120` ran `retoc info` + `manifest` one container at a time: 261 containers 19.7 s uncached,
  4.6 s with eight workers (same 16 flagged, 1018 packages).
- U09 `home.py:23-29` ran six `mkdir` calls per `home()` call; suite 37 s -> 25 s once cached per process.
- U10 `cli.py:35` built the fix as `mrforge  --help` (double space at top level), with no usage or suggestion.
- U11 `mods.py:81` `exclude_prefix` and `project.py:88` `env_project` had no caller.
- U12 `pyproject.toml`: `license = {text = "MIT"}` (deprecated table form), `wheel` in build requires; CI matrix
  ended at Python 3.13 while the build machine runs 3.14.
- U16 `artifacts/`: `v0.1.0`..`v1.3.1` snapshot zips and `v1.3.2`, `v1.4.0` folders (8.7 MB, untracked);
  `prune_backups.py` reports 0 items because it does not know this layout.

Reviewer findings (independent line-by-line pass over mesh, uebuild, uepost, fmcp, tex, mat, phys, snd and the
Blender/Unreal scripts; "reproduced" = the failing input was run):

1. `tex.py:218-219` a bad op is saved to `work/ops.json` before it runs: `tex levels --black 200 --white 100`
   then breaks every later `tex` op and `build` until `tex reset` (reproduced).
2. `snd.py:518` `retarget` treats an unnamed event's numeric label as a media id and drops its replacement on a
   rebase (reproduced).
3. `snd.py:237-238` container parents are collected from container bodies, so an event playing one random
   container can list a sibling's media (reproduced on a synthetic bank; to be confirmed on real banks).
4. `mesh.py:249-265` `inflate` saves the first .blend before checking the next; explicit `--bone` names are not
   validated; `edits.json` is then not written.
5. `mesh.py:206-222` `mesh blend --force` keeps `edits.json`, so `rebase` replays edits the user discarded.
6. `uebuild.py:87-88` ignores rc/stderr of `skeletal_mesh_info` and `dump`: a tool failure surfaces as
   MESH_REFS_UNRESOLVED "report this mesh".
7. `uebuild.py:207-221` `verify_against_vanilla` can pass when the tool crashes on both meshes (plausible).
8. `mesh.py:189-196` BLENDER_FAILED has no rc/command and a useless fix; `util.py:142-144` drops the output of a
   timed-out tool (the likely shape of the inbox's inflate report; an unknown bone does reach the message).
9. `mesh.py:259-265` `inflate` reports success and logs the edit when no vertex moved.
10. `import_mesh.py:66-76` a failed skeleton rename is only a warning (fatal in `build_postprocess.py:61-63`).
11. `mesh_tool.py:216-218` the UEFormat import result is not checked: an empty import saves an empty .blend.
12. `mesh_tool.py:64-78` per-vertex RNA loops over every shape key: 63k vertices x 61 keys = 21 s (measured).
13. `uebuild.py:178-185`, `uepost.py:202-209` a missing cooked `.uexp` is skipped silently.
14. `import_mesh.py`, `build_postprocess.py` a Python exception inside Unreal prints no MRFORGE_JSON.
15. `mesh.py:155-168` `export` can succeed with no .uemodel; temp output not removed on two raises.
16. `snd.py:590,591,628` media dict rebuilt per item; `verify_pak` computes replacements twice.
17. `phys.py:412` `--param Damping=abc` is INTERNAL_ERROR; NaN and negatives accepted (reproduced).
18. `tex.py:310` `tex sheet <typo>` is a bare KeyError.
19. `tex.py:137-138` a mask of another size is silently ignored.
20. `mesh_tool.py:297` `.angle()` raises on a zero-length normal.
21. `fmcp.py:133-139` fixed config file names shared by concurrent runs (plausible).
22. `snd.py:458` audio over 30 s is cut without a warning; 16-bit WAV keeps its own sample rate.
23-29 (low): unguarded `struct.unpack_from` in bank parsing; an unreadable mod pak hides a bank conflict;
   label-derived .wav names can collide; unknown `--focus` renders the whole body and the vanilla preview blend is
   cached across exports; UTF-16 `

` in the UE project file; fix texts hard-code `.mrforge/ue/...`; Build.bat
   failure message uses stdout only.
- Errors without a fix: `fmcp.py:79,95,130`, `mesh.py:364,366,373`, `uepost.py:157,162`, `snd.py:72,76,108`,
  `phys.py:227,439`, `tex.py:160`, `mat.py:31`.
- Dead code: unused imports in `uebuild.py` (os, time, P, find_game, version, require_usmap) and `uepost.py`
  (load_json); unused parameters `verify_against_vanilla(root)`, `snd.event_names(skin_id)`; dead
  `allow_skipped` branch in `build_postprocess.py:88`.
- Checked and fine: Blender 5.3 API use (summary, inflate, fbx, render all rc 0), Wwise section/HIRC/rebuild
  offsets and padding, hardlink view cleanup in `finally`.
- Left as is (suspected better, not proven): `mesh.export` / `export_from_mod` and the two Unreal scripts repeat
  their session setup; a shared helper would touch the live mesh route for no behaviour change.

### Audit findings 2026-12-08 (v1.7.4 @ 8c3d4e8, game build 1.1.4159728)

Baseline: `verify.py` 153 tests 9.5 s, CLI contract 56 commands, wheel 68 files, release reproducible; `--quick
--live` doctor + selftest texture 16.3 s + physics 17.3 s; CI + CodeQL green on 8c3d4e8; 0 issues, PRs and alerts.
Pins all equal upstream latest (retoc v3.11.1, UAssetTool v1.5.9, fmodel-mcp v1.2.0, UEFormat v10, RMMM v1.2.0,
KawaiiPhysics v2.1.0); CI actions on current majors (checkout v7.0.1, setup-python v7.1.0, upload-artifact v7.0.2);
Pillow 13.0.0 in use; Python 3.15.2 released, 3.10 end-of-life (October 2026).

- V01 `cli.py:302-312` package list from lock textures/materials/physics only; `"-mrforge-" not in folder` drops
  every forge deploy, same at `validate.py:98` (V-CONFLICT) and `validate.py:128` (sound banks).
- V02 `selftest.py:82` `build.run(root)` without `game_arg` (physics at :130 passes it).
- V03 `mesh.py:236` `shutil.which("blender") or MRFORGE_BLENDER`; `doctor.py:146` `shutil.which("blender")` only.
- V04 `cli.py:725`, `cli.py:748` V-MESH errors with no `fix`; `cli.py:826` `fix: ""` fallback; `fmcp.py:71`
  MCP_TIMEOUT fix = stderr tail (may be empty); `cli.py:1148` KeyboardInterrupt -> exit 130, `errors: []`.
- V05 `validate.py:122-136` `snd.mod_banks` raising on one pak turns V-CONFLICT into skip; one UAssetTool list per
  pak on every validate.
- V06 `cli.py:232` passes `{"usmap": True}` to `route_checks`; `plan` 0.7-4.2 s (median of runs ~1.2 s) vs 0.19 s
  `--offline`; profile: tool probes + blender/vswhere/UE scan are the whole difference.
- V07 `util.py:62` fixed `<name>.tmp`; `tools.py:135-141` streams the download to its final name.
- V08 `mesh.py:335` empty `SOFT_FALLBACK` + branch; `package.py:12-34` and `variant.py:19-116` duplicate the zip
  writer; `mesh.py:142` per-process configs never removed (46 in cache/fmcp); `tex.py:399` images not closed;
  `cli.py:576` line continuation lost (code works, reads as a bug).
- V09 `.mrforge/cache`: index 4 builds x 36-40 MB, vanilla 4 builds, 4 mappings; `tools/repak-gui-*` not in the
  lock (20 MB); nothing removes them.
- V10 sound route has unit tests but no live smoke in `verify --live`.
- Checked and fine: tool download hash + size checks, job-object child cleanup, release determinism, wheel
  contents, version mirrors, error-signature table, machine-path guard test.

### Assumptions (each with its fastest check)

| # | Assumption | Fastest check |
|---|---|---|
| A1 | A plain texture mod built this way loads and shows in game on Season 11 with the installed loader | T20 deploy the T21 mod (a strong hue shift on one body texture), owner opens the hero in the lobby |
| A2 | `UAssetTool to_json`/`from_json` round-trips `MaterialInstanceConstant` assets of this build | T16 spike: one material, two commands, compare parameters |
| A3 | Among mods providing the same package, the one in the later-sorted folder wins, so the `ZZZ-` prefix overrides mod-manager folders | Deploy the A1 mod while a mod touching the same texture is deployed; if it does not win, `V-CONFLICT` becomes an error telling the owner to disable the other mod |
| A4 | `UAssetTool list_iostore` (or an equivalent listing) can enumerate vanilla package paths fast enough to index `Characters/` | Run it once with `--filter Characters/1061/` and time it (T11) |
| A5 | Textures injected at a different resolution than vanilla are accepted by the game | Build one mod at half resolution, owner checks in game; until then `tex replace` resizes to vanilla dims by default |
| A6 | A cooked mesh can keep vanilla materials by pointing at placeholder assets created at the vanilla paths and left out of the pack | T32 spike step 2; the KawaiiPhysics plugin documents the same placeholder pattern for physics references |
| A7 | UE 5.3.2 can import FBX and cook headless through the Python commandlet for this project layout | T32 spike step 1 on an empty `Marvel` project |
| A8 | The hardlink vanilla view is accepted by fmodel-mcp and leaves no residue | T30 live test; fallback is the named error |
| A9 | The game log or `Galacta.log` carries a usable signal for a mod that failed to mount | Compare logs of a run with a deliberately corrupt mod deployed (owner run); if nothing shows, `check-load` stays a checklist |
| A10 | CI runners can download the pinned release assets | T26 `toolchain` job |

### Risks

- Game patches (roughly every two weeks in season) change the changelist: mappings, tools and vanilla hashes go
  stale. Mitigation: exact-build usmap rule, `V-STALE`, `doctor` build check, a `tools.lock.json` bump as a
  named maintenance step, receipts that record the build a mod was made for.
- Upstream tools are small community projects; a release can disappear or change behaviour. Mitigation: hashes,
  adoption from local copies, UAssetTool as second packer, the release ZIP of each tool kept in `.mrforge/tools`.
- Anti-cheat policy can tighten again (it did in Season 11). Mitigation: plain containers only, `doctor`
  warning for flagged mod types, facts tiered `reported` until verified, no memory-injection components in the
  forge at all.
- The mesh route depends on a 40+ GB engine the owner must install and on steps that could not be tested;
  the T32 spike may end `blocked`. v0.1.0 does not depend on it.
- Shared textures: a retexture can change other skins of the same hero. Mitigation: `skin inspect` marks
  shared assets and `build` warns when a changed package lives under another skin id.
- The vanilla view uses hardlinks to multi-GB game files; a crash could leave links that keep old data alive
  after a game update. Mitigation: per-process folder, removal in `finally`, `doctor` check for leftovers.
- The first run of UAssetTool downloads the Oodle DLL itself; offline first runs fail. Mitigation: `setup`
  records its presence and `doctor` names the fix.
- Load and gameplay tiers cannot be automated; a mod can pass `validate` and still look wrong in game.
  Mitigation: `tex sheet` visual review before build, tiers reported honestly, `check-load --confirm`.

### Open questions for the owner

1. RESOLVED 2026-11-15: UE 5.3.2 installed by the owner; `mrforge doctor` detects it (mesh-build available).
2. Repository name and visibility: default is public `MarvelRivals-Forge` under the owner account, MIT.
3. Mod projects default to `<forge>/projects/` (ignored by Git). Use another root instead?
4. T29 edits the bundle repository (registry row and forge table). Do it in the build session, or leave it?
5. Who runs the first in-game check (A1, A3)? The forge stops at the package tier until someone launches the game.
6. Is the physics route (T34) wanted, or are textures, materials and meshes the whole scope?
