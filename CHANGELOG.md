# Changelog

## 1.14.2 - 2026-12-29

- Fixed: a hex colour in `mat set` came out too bright in the game. `#387458` is the colour a picture shows, the material stores linear light, and the number was written without the conversion. It now matches the values in the game's own table. Numbers (`r,g,b`) are linear, as before.
- Fixed: a colour without an alpha set the alpha to 1. The parameter keeps the alpha it has.

## 1.14.1 - 2026-12-26

- Which mesh a skin draws is read from its blueprints now, not concluded from the textures it borrows. V-SHARED and
  `skin inspect` name exactly the recolours a mesh mod shows on, also recolours of another skin than the base one, and skins
  whose only mesh is a companion's. `skin inspect` says whose mesh a skin draws (`draws_mesh_of`).
- `mat copy-to` warns when the recolour draws another skin's mesh than this project's.
- V-SHARED says so when a skin's blueprints cannot be read, instead of passing.
- `phys list` says that it shows the recorded edits, not a built mod.

## 1.14.0 - 2026-12-26

A mod for one skin no longer changes the hero's other skins without a word, and there are commands to keep them apart.

- New: `mrforge tex own <texture>` gives a skin its own copy of a texture other skins use too. Only this skin's materials
  import the copy, the edits made so far move to it, and the shared original stays as the game has it. A rebase after a
  game patch makes the copy again from the new original.
- New: `mrforge mat copy-to <skin>` fits a recolour to a replaced mesh. Recolours without a mesh of their own draw the mesh
  of the skin they recolour with their own textures, which do not fit a new one. Their materials become copies of this
  skin's; `mrforge tex own <texture> --skin <skin>` then gives the recolour its own colours.
- New rule V-SHARED: warns when a mod replaces a texture other skins of the hero use, or a mesh recolours draw, and names
  those skins. A package listed under `allow` in `mrforge.json` is not reported.
- `skin inspect` names the textures other skins use, the recolours that draw this skin's mesh and the skins without a mesh.
- V-MAT also reads back which textures a copied or repointed material imports, and that it is the asset its path says.
- `mat reset` drops own textures and copies of a material too. The build names an edited own texture no material uses any
  more, and `mrforge tex own <that copy>` puts it back with its edits.
- Fixed: a shared texture with the hero's number behind its ending (`T_Common_Body_N_1062`) was not recognised as a normal
  map, so colour edits on it were not refused.
- Fixed: two extracted textures whose names differ only in case shared one work picture on Windows. The second one gets
  its folder in the name now, as same-named textures do.
  A project extracted earlier is told so, and `extract --package` on both separates them.
- Changed: `tex replace` with a picture from `work/textures` keeps that picture. The build used to take the file again, which
  ran later edits twice, or shipped the game's picture after a reset of the texture it came from.
- Fixed: a texture scaled to the size the game declares lost its colour wherever its alpha is 0, which is often a mask.
- The build names materials whose work JSON is missing, and messages that suggest `mat reset` say which values it drops.
- Fixed: one material that cannot be read no longer stops `mat list`; it is named in a warning.
- Fixed: the help hint after an error in `tex`, `mat`, `phys` and other commands with an action named the action twice.

## 1.13.0 - 2026-12-25

Which mod wins is measured now, a game patch no longer leaves old mods unnoticed, and a mod with broken morphs, names or
references is stopped before it reaches the game.

- **Changed: `deploy` writes to `~mods/000-mrforge-<id>`** (was `ZZZ-`). Among mods that replace the same package the
  higher `_<n>_P` number wins, then the folder that sorts *earlier*; measured from the mount list Project Galacta prints
  for 263 mods. `conflicts` and `validate` predict the winner by that rule. An existing deploy keeps its folder until it
  is deployed again; `--prefix` and the `deploy_prefix` setting still override it. A saved setting of `ZZZ` counts as the
  default, because `setup` used to write it unasked. `deploy` and `conflicts --mine` warn when an older copy of the mod
  is still in `~mods`.
- **Changed: a build whose own mesh read-back fails is marked rejected.** `package`, `variant`
  and `deploy` stop with BUILD_REJECTED instead of shipping it; `--accept-failed "<why>"` takes it anyway, and `deploy`
  keeps the reason in its receipt.
- `doctor`, `deploy` and `check-load` warn when a deployed forge mod was built for another game build.
- New rule V-SCHEMA: blueprints and data assets a mod replaces must have been edited from the bytes the installed game
  has. A patch can shift the positions their properties are stored by, and a mod built from the old bytes crashes the game.
- New rule V-NAMES, and `mat` / `phys` edits follow it: names ending in `_<number>` are stored as base and number, as the
  game does. Written as one whole name the game does not find the asset or parameter.
- `mesh check`, the build and V-MESH fail when vertices move in every morph target (what new vertices with copied
  shape-key positions leave behind): they are pulled out of place whenever a morph plays.
- Fixed: `rebase` writes the project's new game build only after every step went through, so a rebase that stopped can be
  run again. It goes on where it was, repeats its warnings, and copies an edited .blend that no backup holds yet before
  it imports the mesh again, also when the file was edited between two tries or another patch came. A backup is never
  written over, and an import that fails leaves the old file alone.
- Fixed: `rebase` failed on a mesh only the mod has (under its own path). It is kept as it is and named in a warning. An
  edited mesh the patch removed stops the rebase before anything is written (REBASE_PACKAGE_GONE).
- Fixed: `mesh export --mesh` replaced the list of exported meshes; it adds to it now. On a project of an older game build
  `mesh export` asks for `mrforge rebase` first instead of mixing two builds.
- Fixed: a very small mesh lost its physics asset reference in the Unreal import. An empty placeholder keeps it, and the
  build stops before the cook when the reference is lost anyway.
- Fixed: `extract` and `rebase` crashed when `work/textures` or `work/materials` was missing.
- `sync` uses GITHUB_TOKEN or GH_TOKEN when set (sent to GitHub's API only), and says so when the request limit is used up.
- Changing a base skin's own textures warns that other skins borrow them.
- `knowledge`: the load-order rule, why an old build can crash the game, numbered names, hiding a prop, shape keys of new
  vertices, keeping a shared texture's change on one skin.

## 1.12.0 - 2026-12-23

A mesh preview shows every side, and the lobby costume is no longer hidden behind its rim-light shell.

- Changed: `mesh preview` renders front, back, side, below and three-quarter by default instead of front and side, so an
  edit that only works from the front is caught. `--views front,side` gives the old pair (in a labelled file).
- Fixed: on lobby meshes that carry a rim-light shell (slot `MI_<skin>_Rim_HeroDetails`, additive light in the game) the
  preview drew it as an opaque skin over the costume (29-43 % of what each camera saw on 1061303) and counted it in the
  clipping numbers. It is left out and named in `settings.rim_shell_hidden`; `--only Rim` shows it.
- `knowledge mesh-route`: what the rim-light shell is and when scripts must skip it; checking an exported GLB from twelve
  sides with `eyeproof model`.
- `knowledge quality`: donor body baked into a deeply folded pose (closing donor seams first, corrective-smoothed hip
  skin, the pelvic mound carried from the rest pose, harmonic sheet between them), merging vertices without chaining,
  matching the donor's pelvic skin tone to the torso.

## 1.11.0 - 2026-12-22

Body edits are measured as well as rendered, and two mesh checks that passed or refused the wrong thing are fixed.

- `mesh preview` returns `measure` for every mesh, vanilla against edited in the pose asked for: size of each soft
  region in centimetres with the change in percent, left/right difference, and the slot pairs that cut through each
  other more often than in vanilla. Whether an edit did what was asked, came out lopsided or pokes through cloth is a
  number, not only something to spot in a picture.
- Fixed: V-MESH and the build check passed a mesh whose Skeleton, PhysicsAsset or post-process reference named a
  package that exists nowhere (a renamed path). The game loads such a mesh without a skeleton. Every one of these
  references must now exist in the game index or in the mod.
- Fixed: `phys springs` builds refused a bone the edited mesh gives skin to when vanilla leaves it empty
  (SPRING_BONE_UNWEIGHTED), and accepted the reverse. Weights now come from the project's edited .blend.
- `knowledge mesh-route`: putting another model on the vanilla rig (evaluated donor, one part per multi-material mesh,
  lobby bones, chest weights on a costume-heavy body), and why a skeletal mesh never goes through UAssetTool JSON.
- CI runs the oldest and newest Python on Linux and the newest on Windows, without the duplicate archive job and tag run.

## 1.10.0 - 2026-12-20

Field lessons from multi-body and patched skins on game build 1.1.4228930 (Season 11.5).

- Mesh export takes every body mesh of the skin: `SK_<hero>[_Part]_<skin>[_Lobby]` in a `Meshes` folder under the
  skin's own `Characters/<hero>/<skin>` folder (same-named `Environment/IPAsset` copies are left out), so a pilot
  beside its mech (Peni Parker 1042001: `1042_Girl/Meshes/SK_1042_Girl_1042001`) or a second body is exported, blended,
  checked and cooked like the main one. New `mesh export --mesh <name|glob>` (repeatable) exports exactly the named
  skeletal meshes of the skin, weapons and props included. `mesh inflate` skips a mesh that has none of the named
  bones and reports it under `skipped_no_bones`; `rebase` re-exports exactly the meshes the project had.
- Fixed: `mesh export` refused a mesh that the game ships in its own `Patch_-Windows_<build>_P` container
  (VANILLA_VIEW_LEAK on 1062001). An archive counts as vanilla when it is one of the game's own Paks containers.
- Fixed: `mesh check` never finished on a mesh with a part collapsed to a speck (91k vertices within 0.5 mm: over
  11 min of Blender CPU). Coincident grouping skips cells already joined and the weight comparison is per bone
  (range) instead of per vertex pair; the same speck now takes 7 s. Results are unchanged (seam data version 3:
  cached vanilla baselines are recomputed once).
- Fixed: a mesh whose game slots repeat a name (SK_1042_1042001_Lobby: two `MI_1042001_Robot_Equip`) failed in
  Blender ("slot names did not apply") and would have bound the first slot's material twice. The FBX gets unique
  names, the Unreal step restores the game names and binds materials by slot index.
- Fixed: textures with one name in different folders (1042001 ships `T_1042001_Weapon_D` three times) collapsed
  into one `vanilla.lock.json` entry. Such textures are keyed by their path under the skin folder
  (`Weapons/SpiderMine/Texture/T_1042001_Weapon_D`); `tex` commands take the key, its tail or a glob, and a bare
  name shared by several stops with TEXTURE_AMBIGUOUS. Existing keys are kept.
- New `phys springs --new-match`: registers a missing in-match post-process blueprint (`Post_<skin>_Physics`) the
  way `--new-lobby` does for hero select; the build cooks the in-match mesh with it (NEW_POST_NEEDS_MESH until that
  mesh is exported).
- Fixed: two projects building at once shared the generated Unreal project and broke each other's cook. Each mesh
  cook and post-process build now holds `.mrforge/ue/Marvel.lock`; another build waits (`MRFORGE_UE_LOCK_WAIT`,
  default 3600 s) and then stops with UE_PROJECT_BUSY naming the holder. A lock left by an exited process is taken
  over; a waiter that loses that race puts the winner's lock back instead of deleting it.
- Fixed: after a failed build, `validate` and `package` passed on the older container still in `dist/`. A build
  that fails after it starts staging leaves `dist/build-state.json` (`failed`); `validate` fails the new V-BUILD
  rule and `package`, `deploy` and `variant` stop with BUILD_INCOMPLETE until a build succeeds. New V-INPUTS fails
  when an edited PNG, .blend or replacement audio changed since the build.
- Fixed: the package README repeated the hero name ("Skin: 1042001 Peni Parker Peni Parker (Default)").
- Knowledge: COL0 written through a bmesh byte colour layer comes back gamma-shifted (write it with
  `color_attributes[...].data.foreach_set`); hide a part by deleting it down to one tiny face per slot, not by
  collapsing it. Public docs reworded: no personal project names, no verbatim session quotes, anatomy prose kept
  technical.

## 1.9.3 - 2026-12-18

Agent docs only; no command, option or route changed.

- `AGENTS.md`: the learning loop. Before working on the forge, read `lesson-inbox/` and take each lesson on its
  merits; anything learned about a tool, forge or skill an agent is not here to change (this forge too, during mod
  work) goes to its owner through the bundle's lesson tool instead of an edit to its tree.

## 1.9.2 - 2026-12-17

Skill fix on game build 1.1.4228930 (Season 11.5).

- Fixed: the agent skill's heading said `mrforge 1.9.0` while its `version:` line said 1.9.1. The heading now
  follows the release, and the version-mirror test checks every `mrforge X.Y.Z` in the skill, not only the
  `version:` line.

## 1.9.1 - 2026-12-17

Pin update on game build 1.1.4228930 (Season 11.5, patch of 2026-12-17).

- Changed: retoc-rivals-cli pinned to v4.3.0 (was v3.11.1). Upstream 4.0-4.3 is mostly repak-gui work (mod
  library, conflict view, repair scanner, memory use); for the CLI it adds `pack --vanilla-reference-dir` and
  companion-file reporting. `info` and `manifest` help is unchanged and `pack` only gains that option, so the
  forge's calls (`pack <stage> --output`, `info`, `manifest --filters`) are the same. `mrforge setup` fetches the
  new asset (hash-checked); the old copy stays until `mrforge clean`.
- Changed: `tools.lock.json` records the game build the pins were last verified on (1.1.4228930, Season 11.5)
  instead of 1.1.4042190 (Season 11.0).
- Fixed (CI): the toolchain job's version probes read the expected output from `tools.lock.json` instead of
  hard-coded versions, so a pin update cannot leave CI checking the old one; a test keeps pinned versions out of
  the workflow.
- Docs: `upstreams.json` declares the skin table source as manual (only `character_data.json` matters; its own
  commit history shows when it changes) and the new retoc and game build values.

## 1.9.0 - 2026-12-15

Audit release on game build 1.1.4190311 (a 1032304 field report and the Luna cloth-weights lesson
folded in). The CLI contract changed: `capabilities` is brief by default.

- Fixed: `phys add-chain` followed by `phys set` on the same chain (e.g. `--preset jiggle`, then `Radius 5`) built
  correctly and then stopped with PHYS_READBACK_FAILED, because the readback expected the preset value. Build and
  V-PHYS now compare each chain with the composed result of its recorded ops in order (a `set` recorded before a
  chain was added does not count for it). The error's fix no longer sends you to the destructive `phys reset`.
- Fixed: `rebase` refused when a patch deleted a package the mod never edits (S11.5 removed T_1032304_Head_N).
  Gone unedited packages are dropped from the lock (and their texture/material/physics records) with a warning and
  `data.packages.dropped_unedited`; a gone package the mod edits still stops with REBASE_PACKAGE_GONE.
- New: `conflicts` (global and `--mine`) and `validate` V-CONFLICT name a `predicted_winner` per overlapping package
  (the later-sorted `~mods` path; labelled as assumption A3, unproven in game), `ours_wins` for the project, a note
  on physics assets, and a warning naming the folders to move out of `~mods` when ours is predicted to lose.
- New: warn-only outlier check on `phys add-chain`/`phys set` (Radius over 6, Stiffness under 0.02, GravityScale or
  DummyBoneLength 0 on an added chain); `phys presets` works outside a project and shows the envelope.
- Changed (agent contract): `capabilities` lists one line per command by default (about 4.7 KB instead of 20 KB);
  `--full` returns every option. `facts` lists ids and tiers by default (statements with `--grep` or `--full`).
  `mods list`, `conflicts` and `clean` stay under 8 KB by default (fields first, then rows, with `truncated`,
  `shown`, `total` and the `--full` call); `mods list --grep <text>` filters. A usage error (exit 2) also carries
  top-level `error`, `fix` and `next` (the exact command to run next, e.g. `mrforge capabilities --help`), and an
  unknown option names its subcommand's usage instead of the whole command list.
- New: `doctor` reports installed agent-skill copies that differ from the source by content hash (`skill_copies`)
  and configured paths that no longer exist (`config_paths`), as warnings with a fix.
- New: `clean` reports Unreal cook output every cook regenerates (`ue/Marvel/Saved`: Cooked, MaterialStats*, older
  logs) and the plugin build cache size as information only (never removed); a `by_kind` summary.
- Fixed: a mod container that failed to read during a scan (a file still held by a scanner or the mod manager)
  was cached as unreadable until it changed; the scan now retries such a container once before recording it.
- Fixed: on Windows a JSON or zip write failed with PermissionError when a scanner held the target for a moment
  during the rename; the rename now retries briefly (a lock that stays is still an error).
- Fixed: on Python 3.15 (argparse suggests by default) a mistyped command such as `mrforge doctr` lost its
  suggestion and `next` fell back to `mrforge --help`; the usage error reads both argparse wordings. CI also runs
  Python 3.14 and the first `Install.ps1` under Windows PowerShell 5.1.
- Changed: `tools/build_release.py` keeps the current release zip and one older one in `artifacts/`.
- Changed: `Install.ps1` builds the venv from the base interpreter (`sys._base_executable`), never from another
  tool's venv first on PATH.
- Docs: AGENTS.md is the one home of the agent contract (CLAUDE.md is `@AGENTS.md`; the stamped duplicate with
  a false `capabilities` claim is gone from CLAUDE.md and the skill). Knowledge quality: fitted cloth takes weights
  interpolated from the closest body triangle, influence pruning only on edited regions, physics-only iteration,
  isolate the load-order winner before tuning, hash sweep before owner tests, PowerShell 5.1 and native stderr;
  the unsolved in-game chest shape of a 1032304 field mod and the owner's verdict are recorded.
- Tests: a public test no longer carries a private account literal (extra tokens via `MRFORGE_PRIVATE_TOKENS`);
  new tests for every change above, the listing byte ceiling, the usage envelope, files the docs name being in the
  release archive, and the single contract home.

## 1.8.2 - 2026-12-11

AI-first contract: --json accepted on every command, capabilities and plan on every forge, an opt-in stdio MCP bridge (python forge_mcp.py: plan, capabilities, doctor, run), and an agent-contract test in the suite. `--version` now exits 0 like every other forge.

## 1.8.1 - 2026-12-09

- Tidy: the two `--refresh` help texts (`skin inspect`, `mods list`) now say what happens instead of naming
  the cache to skip. No behaviour change.

## 1.8.0 - 2026-12-08

Audit release (findings with file:line in PLAN.md; each change is covered by a test, a live run or both).

- Fixed: `mrforge conflicts --mine` read only the lock's texture/material/physics packages, so mesh and lobby
  packages were never compared, and it (plus `validate` V-CONFLICT and the sound-bank scan) skipped every
  `*-mrforge-*` folder, hiding another forge project's deployed mod that overrides the same packages. Now the
  project's packages are its last build's staged list plus what its lock and mesh export name, and only the
  project's own deploy folder is skipped. Legacy `.pak` mods (no package list) are named in a warning.
- Fixed: one unreadable `.pak` in `~mods` turned the whole sound-bank conflict check into `skip`; it is now named
  as not checked and every other pak is still compared. Bank listings are cached per pak (size + mtime).
- Fixed: `selftest texture` ignored `--game` at its build step.
- Fixed: `MRFORGE_BLENDER` now wins over `blender` on PATH, and `doctor` honours it (it looked at PATH only). A
  set but wrong `MRFORGE_BLENDER` fails with BLENDER_MISSING naming it instead of silently using PATH.
- Fixed: `mrforge plan` reported the texture/material routes available even without a mapping for the installed
  build; it now reads the real mapping state.
- Fixed: errors without a `fix` (build/mesh V-MESH, selftest steps, MCP_TIMEOUT); Ctrl+C now reports an
  `INTERRUPTED` error instead of an empty `errors[]` (exit 130).
- Faster: tool version probes and the Blender version are cached per executable (path + size + mtime; failures are
  not cached), pin hashes are remembered per process, and `urllib` is imported only to download. Median of 9 runs:
  `plan` 644 -> 367 ms, `capabilities` 685 -> 346 ms, `doctor` 1533 -> 588 ms.
- Sturdier: `save_json` writes through a unique temp file (two processes saving one cache collided on `<name>.tmp`);
  tool downloads go to `<asset>.part` and are renamed when complete; fmodel-mcp per-process config files are
  removed when the session ends.
- New: `mrforge clean` reports caches of superseded game builds (the installed build and the newest two stay),
  files and hardlink views of exited processes, and tool folders/downloads the lock no longer pins; `--apply`
  removes them. Never touches projects, receipts, logs, keys or config.
- New: `mrforge selftest sound` (extract the skin's banks, replace one event with a generated tone, build,
  validate, package; never deploys), part of `python tools/verify.py --live`.
- Gate: a failing test's exception line is now in `failures[].cause`.
- Python 3.11+ (3.10 reached end of life); CI runs 3.11 and 3.15.
- Tidy: one deterministic zip writer for `package` and `variant`; dead soft-bone fallback removed (`mesh check`
  seam output loses its always-empty `notes`); preview sheet closes its images.

## 1.7.4 - 2026-12-06

- Knowledge: Project Galacta (NexusMods 12806 - runtime mod loader, in-game Skin Swapper and Skin VFX) is now
  documented for agents (`mrforge knowledge project-galacta`): what is installed, its runtime keys/mounting,
  its three vanilla package overrides, the config structures read from the inspected v1.5.0 container
  (`S_MeshEntry`, `S_VFXEntry`, `GAL_ModVFXConfig`, `GAL_SaveGame`), and the authoring rules for
  swapper-compatible skins (`GAL_ModSkinConfig` in the ProjectGalacta mesh folder, no vanilla override in the
  same container, per-form configs) and Skin VFX mods (VFX Lab export built by the Companion App). Six `galacta.*`
  facts carry the same claims with tiers and sources.
- Routing: `mrforge plan` gains a `galacta` route (project galacta / skin swapper / skin vfx / vfx lab /
  skinconfig...). Before this, "make this skin work with Project Galacta" fell through to the texture route.
  The boundary is stated in the route, the doc and the skill: mrforge builds normal replacers and detects
  Galacta, but no command authors a `GAL_ModSkinConfig` or `GAL_ModVFXConfig` yet (UE template or Companion
  App Convert/Build).
- Doctor: new `project_galacta` game check (installed container found in the mods folder = ok with its name,
  absent = warn pointing at the knowledge doc; optional either way). Covered by a test with a fake container.

## 1.7.3 - 2026-12-05

- Fixed: the bind-pose normals comparison in mesh check is skipped below 25% corner-match coverage.
  Replaced-topology donor swaps (Angela 1056) have almost no vanilla corners left to match, so the
  comparison measured normals against the wrong surface; below the coverage threshold it no longer runs.
  Nothing sampled at all (`sampled: 0`) is not a replaced topology and still fails the check.
- Workflow/knowledge from the Angela 1056 donor-swap round: run `mrforge conflicts` before packaging and at
  done (installed-set overlaps, `packaging`); preview after each model change and bake only the approved
  version (`quality`, AGENTS loop); garment surface-pin along normals instead of axis-radius pinning
  (`quality`); Blender `MeshVertex.co` write-back pitfall (`mesh-route`); donor-swap cleft spike recorded
  as a known unresolved defect with its untried next step (`quality`).

## 1.7.2 - 2026-12-05

- Fixed: `mrforge build` failed at the mesh cook ("skeleton rename failed") for skins whose vanilla skeleton
  sits at the path UE auto-creates for the imported FBX's skeleton (`<Mesh>_Skeleton` beside the mesh):
  renaming an asset onto itself fails, so `import_mesh.py` now skips the rename when the imported skeleton is
  already at its target path. Same guard for the auto-created physics asset (`<Mesh>_PhysicsAsset`), which
  previously only warned. Field case: an Angela (1056) body build.

## 1.7.1 - 2026-12-05

- Fixed: concurrent fmodel sessions raced on the shared `cache/fmcp/config.json` (one session's server could
  start on another's inputRoots: "outside inputRoots" at `fmodel_open_game`). Config files are now per-process
  (`config-<pid>.json` etc.) and the open-game directory is passed resolved, matching the written inputRoots.
- Knowledge: UJP-compatible builds (omit in-match `Post_<skin>_Physics`, keep lobby springs; no skip flag, so
  strip the lock/ops key for one build) in `physics-route`; variant-build warning in `packaging` (`mrforge build`
  cooks whatever blends are in `work/mesh/` -- rebuild the intended variant's meshes first and prove it from the
  receipt input hashes; rebuild the default triple last so `dist/` never holds an option triple); texture scripts
  need a numpy-capable python in the context they run in (`texture-route`).
- Fixed: a child process could outlive a hard-killed `mrforge` parent (an orphaned `UnrealEditor-Cmd` from a
  failed build kept burning CPU with its parent dead). `run` and the fmodel-mcp client now hold their child in a
  Windows job killed on job close, and timeouts/interrupts kill the whole process tree (`taskkill /T`) instead
  of only the direct child; a grandchild holding the output pipe no longer blocks past the timeout either.
- `mrforge variant` reports `files` (sha256 per triple entry) so a shipped zip can be hash-compared against its
  source folders, and warns when an explicit `--default` differs from the triple in `dist/` (a stale capture
  otherwise ships the previous version as the new default while `validate` passes).
- Knowledge `packaging`: deterministic claims scoped to zip assembly over given triples (a rebuild's UE cook can
  differ at the same size; verify shipped zips against `dist/`/deployed files), and a deployed-folder-vanished
  note (suspect an external mod-manager purge, redeploy + hash-compare; cause unconfirmed).

## 1.7.0 - 2026-12-04

- New `mrforge variant`: one deterministic zip with the default triple at the root `<PakName>/` (drop-in) and each
  `--option <name>=<folder>` triple in `<PakName>/options/<name>/` (swap-in). One mod folder, two looks, default
  unchanged; `--default` defaults to the project's built triple. Byte-identical on rerun. For a mod that ships a
  default and an alternate (e.g. a no-peek neckline) without a second mod project.
- Knowledge `quality`: a calves smoothing region must cover the FRONT of the knee (a back-only hemisphere leaves the
  kneecap patches bright), verified per face on the built mesh, never a UV bbox; and a LIGHT painted line (donor
  tights hem) is refilled with a bright fill, not a black top-hat (which removes only dark lines).

## 1.6.2 - 2026-12-04

- `mrforge mesh check` reads each slot's vertex colours: a channel vanilla keeps uniform over a slot that now varies
  fails (a part joined from another mesh kept its colours; field case: transplanted hands and feet with COL0 G 0.04
  in a body slot at 0 drew a black toon outline), and a uniform slot at another value than vanilla warns.
  `mrforge build` runs the check before the cook.
- Knowledge `quality`: the hand/foot transplant recipe now includes matching the slot's vertex colour.

## 1.6.1 - 2026-12-04

Second field round on 1032304 (eight lessons).

- Fixed: `mrforge build` shipped the copy of a `tex replace` image taken when it was recorded, even after a paint
  recipe rewrote the file. The build now re-captures every replace source whose file changed and warns per texture.
- Fixed: `mrforge bump --note` added a second entry next to a hand-written one for the same version; it now keeps
  the existing entry.
- Knowledge `quality`: rebuilding bare breasts from a body modelled under clothes, separate shaping and jiggle
  weights, hand/foot transplant, head/body seam weld and colour match, cleaning baked clothing out of donor
  textures, judging shape in the game's pose and in profile.

## 1.6.0 - 2026-12-04

Nine field lessons from a body + outfit + jiggle mod on 1032304 whose first two versions validated and were rejected
in game, and whose third was accepted. New knowledge doc: `mrforge knowledge quality`.

- `mrforge mesh check` has a seam test: coincident vertices whose weights on a jiggle bone differ (and vanilla does
  not have the same pair) fail with MESH_SEAM, because they tear when the bone swings. Other weight seams and new
  open skin edges warn. `mrforge build` runs the check before the Unreal cook (`--no-mesh-check` overrides).
- `mrforge mesh preview` is textured and takes `--pose`, `--jiggle`, `--focus chest|crotch|hem|face`,
  `--center/--size`, `--views`, `--res`, `--only/--hide`, `--tex Slot=png`, `--flat`; it writes one contact sheet
  plus single views. An unknown `--focus` is a usage error.
- `mrforge mesh export --from-mod <folder|.utoc|.pak>`: another mod's meshes (.blend), textures, material
  parameters and physics for this hero (any skin) into `work/example/<container>/` as a donor or reference.
- New `mrforge phys limits`: lists the collision limits that keep cloth chains off the body, and with
  `--bone`/`--region thighs|butt|chest --scale` resizes them for a thicker body. Replayed on every build, kept by
  `rebase`, undone by `phys reset`, checked by V-PHYS.
- `mrforge phys list` shows chains, springs and node types per asset and says when an asset has no chains (a
  hero-select skirt that is animated, not simulated); chain and collider edits warn there.
- `--region butt` resolves on breast-joint rigs without ButtScale bones (`L/R_Leg_Fix_05_Jnt`).
- `mrforge mat set --add` adds a scalar or colour parameter the instance does not override yet; `mat list` shows
  what can be added; PARAM_NOT_FOUND names `--add`.
- Fixed: setting a scalar whose current value is zero (RoughnessPower on a skin material) wrote a material the
  game tools could not read back, and `validate` crashed on it. The write is correct now, the build reads every
  changed material back (MAT_READBACK_FAILED), and V-MAT names an unreadable material.
- Fixed: `tex replace` resized to the extracted PNG, which is smaller than the declared size for packages that
  store a reduced top mip (2048 declared, 1024 stored). Texture edits ship the declared size; `tex list` marks
  those textures; `--keep-size` keeps the image's own size.

## 1.5.1 - 2026-12-03

Two defects an independent check found in 1.5.0.

- Fixed: nineteen errors still had no `fix` (`hero find` without text, `tex overlay --at a,b`, `phys set` with a
  non-number, `--new-lobby` on a vanilla lobby asset, a wrong `--ue` folder, and others in the catalog, check-load,
  project, tools and extract code). Every error the forge raises now carries one, and a test fails on a new error
  without it.
- Fixed: tool output was redacted when logged but reached error messages unredacted, and messages cut it first, so
  a key split by the cut would not have matched. Tool output is redacted once, where the process returns.

## 1.5.0 - 2026-12-03

Whole-project audit: untrue results, install paths, speed, and one gate. Checked live on game build 1.1.4159728.

- Fixed: `mrforge doctor` answered `ok: true`, exit 0 while the installed game build had no mapping and the texture,
  material and physics routes were unavailable. Every failed check, in any section, now fails doctor and is listed
  in `errors[]` with its section and fix (`DOCTOR_USMAP` -> `mrforge sync`).
- Fixed: a plain install (`pip install .`, `uv tool install`) had no tool pins and no Unreal plugin, so `setup`, the
  mesh route and lobby springs could not work. The pins moved to `src/mrforge/tools.lock.json`, the package carries
  everything under `unreal/`, and outside a checkout the forge keeps its tools, caches and projects in
  `~/MarvelRivalsForge` (a checkout still uses its own `.mrforge/` and `projects/`; `MRFORGE_ROOT` overrides).
- Fixed: `mrforge sync` kept a truncated mapping download. The size is checked against the depot listing and the
  file is written atomically.
- Fixed (textures): a texture op that fails (`tex levels --black 200 --white 100`, an unreadable `--image`) is no
  longer saved first, which broke every later `tex` call and `build` until `tex reset`. `tex sheet <unknown name>`
  and an unreadable image are named errors; a mask applies when a `replace --keep-size` edit changes the size.
- Fixed (sounds): `rebase` dropped the replacement of an event that has no name in the bank; an event that plays
  one container of a group no longer lists its siblings' media (8 of 2542 events in ten sampled game banks, none in
  the forge's test mod); audio cut at 30 s says so; a malformed bank is BANK_UNREADABLE; a mod pak that cannot be
  listed makes the bank conflict check `skip` and names the pak instead of passing.
- Fixed (meshes): `mesh inflate` checks every bone and file first and replaces the .blend files only when all of them
  succeeded; an inflate that moves no vertex fails with INFLATE_NO_WEIGHTS instead of being logged for replay;
  `mesh blend --force` forgets that mesh's logged edits; `mesh export` fails when no model came out and always
  removes its temporary folder; a failed Blender run reports the Python error line, the exit code and stderr; a
  tool that times out reports its last output.
- Fixed (cook): tool failures while reading the vanilla mesh surface as MESH_REFS_TOOL_FAILED with the tool's output;
  a crash on both meshes no longer passes the vanilla comparison; a cook without its `.uexp` fails
  (UE_COOK_INCOMPLETE); a failed skeleton rename is fatal; a Python error inside Unreal is reported as itself.
- Fixed (physics): `--param Damping=abc`, NaN and infinity are usage errors with an example.
- Every error in the mesh, physics, sound, texture and material modules carries a `fix`.
- Fixed: the game's AES key reached the forge log in tool command lines (tools take it without the `0x` prefix, only
  the prefixed spelling was redacted). Both spellings are redacted, before any output is cut for a message.
- The log explains failures: each CLI line carries its error codes and messages (and the trace of an internal
  error), and a tool run that failed keeps the tool's last output.
- Usage errors show the call's usage line, and a mistyped command, action or option value names the closest one
  (`mrforge phyz` -> `did you mean: mrforge phys`; `--mesh gam` -> `did you mean: --mesh game`).
- New gate `python tools/verify.py`: test modules in parallel, the CLI contract (one JSON object, empty stderr, exit
  codes, every error with a fix), wheel contents, the release archive built twice with identical bytes; `--quick`
  for iterating, `--live` for doctor and the selftests against the installed game. One JSON report ending in
  `failures[]` (check, file, cause). CI runs it on Python 3.10 and 3.14 and installs the package plainly.
- Faster: a fresh `mods list` / doctor scan inspects containers in parallel (261 containers: 19.7 s -> 4.6 s);
  `mesh inflate` on a 96k-vertex mesh with 39 shape keys 19.6 s -> 1.9 s (same result within 1e-6); the forge home
  is created once per process (offline suite 37 s -> 25 s, about 12 s through the gate).
- Removed dead code (`mods.scan(exclude_prefix)`, `project.env_project`); `pyproject.toml` uses the SPDX license
  field; `uabs-companion.json` registers the forge with the starter bundle.

## 1.4.0 - 2026-12-02

Field results from a mesh + physics mod on a second rig (Mantis 1020800), folded into the forge.

- `mrforge phys springs --new-lobby`: lobby jiggle for skins whose lobby mesh has no post-process blueprint (it
  failed with PHYS_NO_LOBBY_ASSET). The new `Post_<skin>_Lobby_Physics` is registered in the lock and in the
  project's `adds`/`allow`, built from springs only, and the lobby mesh is cooked pointing at it (also when its
  shape is unedited). V-PHYS reads it back.
- `--region chest|butt|thighs` on `phys springs`, `phys add-chain` and `mesh inflate` resolves against the skin's own
  skeleton (bone names from the vanilla mesh, cached per game build). Added the breast_l rig family (`breast_l/_r`,
  `thigh_vol_*`); a region a rig lacks fails with REGION_UNSUPPORTED_RIG and lists the rig's soft-tissue bones.
- Fixed: a mesh whose game slot list has a slot only lower LODs use failed at the FBX step (11 slots vs 12). The slot
  is added back with one hidden 0.5 mm triangle, and `build` names it.
- Fixed: a slot whose vanilla material is null (`MaterialInterface: 0`) aborted the cook with MESH_REFS_UNRESOLVED.
- `plan` routes body-shape requests (perky, cameltoe, bulge, breasts, hips, thighs ...) to the mesh route; one
  strong keyword now outranks any number of weak ones, and weak keywords match whole words.
- Knowledge: radial-warp sculpting of layered suits, local subdivision, normals and shape keys after a reshape,
  soft weights for jiggle without a soft-tissue bone, field spring values (`mesh-route`, `physics-route`).

## 1.3.2 - 2026-12-01

Installer guard for redirected AppData.

- `Install.ps1` and `Uninstall.ps1` stop before writing anything (one line on stderr, exit 3) when
  `%LOCALAPPDATA%` writes from the current shell would not land in the real folder: the path is inside
  `Packages\<app>\LocalCache`, the process has an app package identity, or a probe file written to
  `%LOCALAPPDATA%` shows up in a package's `LocalCache\Local`. Shells started by an MSIX app (the Claude
  desktop app's agent shells) get that redirection; the launcher then existed only inside that app and
  `mrforge` was missing in every other terminal. The probe catches shells that report no package identity
  but are still redirected. Run the installer from a Start-menu terminal or the app's Terminal panel.

## 1.3.1 - 2026-12-01

Tool setup follow-up.

- Fixed: `mrforge setup --force --from <forge>/.mrforge/tools` deleted a tool's installed folder before copying it
  from itself, leaving no copy. A `--from` match that is the installed copy is now kept as installed.
- `setup` names a `--from` folder that does not exist (it was skipped silently) and carries on with the installed
  copies and verified downloads.
- `guide`, `setup --help` and the skill say that plain `mrforge setup` reuses the hash-matching copies in
  `.mrforge/tools` (else downloads the pinned releases); `--from` is only for copies kept elsewhere.

## 1.3.0 - 2026-12-01

Game patch 1.1.4117081 and less typing for body edits.

- `mrforge rebase`: after a game patch, moves a mod project to the installed build and keeps every edit. It
  re-extracts the project's packages (texture/material/physics ops replay on the new vanilla at build), exports the
  meshes again (an unchanged mesh keeps its .blend; a changed one is re-imported, the old .blend is backed up and
  the logged `mesh inflate` edits are replayed) and the sound banks (replacements are re-targeted by event name
  when the patch changed a bank). It reports what the patch changed.
- `build` now refuses a project extracted for another game build (`PROJECT_BUILD_STALE`, fix: `mrforge rebase`)
  instead of building it and failing V-STALE afterwards; `validate`'s V-STALE error carries the same fix.
- `mrforge mesh inflate --region chest|butt|thighs` and `mrforge phys add-chain --region chest|butt|thighs`, like
  `phys springs --region`. Region bones no longer raise the "not referenced by the vanilla asset" warning.
- `plan` knows more body-shape words (thicker, curvier, wider, slimmer, inflate, ...) and "glowing", so a request
  such as "thicker thighs with jiggle in the lobby" is one mesh + physics project; the plan commands use regions.
- Verified on build 4117081: offline suite (108 tests), selftests texture, physics and mesh --lobby, the test mod
  rebased and rebuilt, and a fresh region project (inflate butt + thighs, chains, 12 springs) built and validated.

## 1.2.2 - 2026-11-25

Knowledge and hint follow-up to 1.2.1.

- `knowledge/asset-layout.md` and a new fact `layout.singular_folders` record that 240 of 751 skin folders use
  `Texture/` and 24 use `Material/` (build 4066382); live check: `extract --materials` on 1031502 selects 33.
- The `skin list` usage hint names a hero that is in the skin table (`Storm`).
- README: `mrforge catalog sync`, and the CI line describes the install job as it runs (install twice, uninstall).

## 1.2.1 - 2026-11-25

Fixes found while checking the README against real runs.

- Fixed: `mrforge extract --textures` matched nothing for skins whose textures live in a `Texture/` folder (about
  a third of all skins, Storm's default 1015001 among them); `--materials` had the same gap for `Material/`.
  Both folder spellings are now selected, and `skin inspect`'s deep material view lists textures from either.
- Fixed: the checkout launcher `mrforge.cmd` exited 0 on every failure when a `.venv` was present
  (`%ERRORLEVEL%` was read inside a parenthesised block). It now passes the forge's exit code through.
- README rewritten: cover image, real terminal shots, a tour that works with names in the skin table, the full
  command table and the install options. Icon in `docs/icon.svg`.

## 1.2.0 - 2026-11-25

Sound route: replace a skin's sounds with your own audio. No Wwise and no Unreal Editor.

- `mrforge extract --sounds` pulls the skin's Wwise banks (`bnk_sfx_<skin>`, `bnk_display_<skin>`; `--bank <name>`
  for others) from the game's sound paks, newest patch first, and maps every event name to its media.
- `mrforge sound list` shows events with their variations and layers; `mrforge sound replace <event> <file>` takes
  any audio ffmpeg reads (a 16-bit WAV needs no ffmpeg), cuts it at 30 s, applies `--gain`, puts it in every
  variation and silences stacked layers (`--keep-layers` keeps them); `--media <id>` replaces one media;
  `mrforge sound reset`.
- `build` writes the audio as Wwise PCM media in place in the bank (HIRC byte-identical, DIDX order and alignment
  kept; an unedited rebuild is byte-identical to the game's bank) plus the loose copy of a streamed sound. The
  banks go into the mod's companion pak; a sound-only mod is a single `.pak`.
- `build` and the new V-SND rule read the banks back out of the built pak. V-CONFLICT names installed mods that
  carry the same bank (the game loads one copy of a bank). Doctor route `sound`.
- `deploy` and `package` handle a pak-only mod and clear a stale file when a mod's container shape changes.

## 1.1.0 - 2026-11-25

Lobby (hero select) jiggle, built headless in Unreal Engine 5.3.2.

- `mrforge phys springs --bone <bone> ... [--preset reference|soft|firm]`: spring-bone jiggle in a post-process
  AnimBlueprint, by default `Post_<skin>_Lobby_Physics`, which has no KawaiiPhysics node for the chain route.
  At build time the vanilla graph is rebuilt from its FModel JSON (KawaiiPhysicsRivals importer), the forge's own
  editor plugin MrforgeAnimTools wires the graph ends and appends the springs before the output, and the blueprint
  is compiled, cooked and packed at its vanilla path (no mesh relink; the skeleton and importer stubs stay out of
  the mod). `build` reads it back from the mod (springs present, wired to the output); V-PHYS checks it again.
- `--region chest|butt|thighs` expands to the body rig's soft-tissue bones (breast joints, ButtScale, thigh
  muscle joints). The build refuses spring bones the skeleton lacks or that move no skin (zero weights on the bone
  and its children).
- MrforgeAnimTools (C++ editor plugin, source in `src/mrforge/unreal/MrforgeAnimTools`) is built once per source
  change with UBT pinned to a Visual Studio 2022 MSVC toolset UE 5.3 accepts (14.36 preferred, 14.34-14.38).
- Pinned KawaiiPhysicsRivals v2.1.0 in `tools.lock.json`; doctor route `physics-lobby`.
- Fixed: `mrforge setup --from` adopted the whole parent folder for tools whose executable sits under a package
  folder (it copied a 1.6 GB tool collection); it now adopts that folder only.
- Behaviour note: a rebuilt lobby graph keeps every vanilla node, but the vanilla BlendListByInt's curve binding is
  not rebuilt, so its PoseDriver correctives stay on.

## 1.0.1 - 2026-11-25

Mesh route fix: cooked meshes deformed in game (found by the first in-game look).

- Fixed: every cooked mesh had scale 100 on its root bone. Blender exported metres and Unreal kept the FBX unit
  factor as a root-bone scale, so the game shrank every vertex onto its bone (stick-figure model in the lobby).
  The FBX is now written natively in centimetres with no object scale (`to_centimetres` in the Blender helper).
- Fixed: Unreal recomputed normals on import (faceted seams at waist, hands and head); the import now keeps the
  FBX normals, which equal vanilla.
- V-MESH now reads each mesh back out of the built mod as the game loads it and compares every bone's position,
  rotation and scale with vanilla (bind pose) and the normals (95th percentile within 5 degrees). Both bugs above
  passed the old rule, which compared only bone count, slot names and tags.
- Texture and physics routes are unchanged; the texture edit of the test mod showed correctly in game.

## 1.0.0 - 2026-11-25

Physics route, scripted body-shape edits and one build for every route.

- Physics route (no Unreal Editor): `mrforge extract --physics` converts the skin's post-process AnimBlueprints
  (`Post_<skin>_Physics`, `_Lobby_Physics`) to JSON; `mrforge phys list` shows every KawaiiPhysics chain in
  evaluation order; `phys add-chain --root <bone> --preset jiggle|bouncy|firm` adds a chain (e.g. chest jiggle) to
  the KawaiiPhysics node that runs last; `phys set <Param> <value> --bone <glob>` tunes existing hair, cloth and
  tail chains; `phys presets`, `phys reset`. The anim graph stays untouched; `build` reads every physics edit back
  at once and `validate` rule V-PHYS reads it back out of the packed mod. `selftest physics`.
- `mrforge mesh inflate --bone <b> --factor <f>`: weight-driven body-shape edit (grow/shrink around bones) on the
  in-match and lobby `.blend` files; bones, weights, slots and shape-key deltas kept; logged in `work/mesh/edits.json`.
- `mrforge mesh preview`: vanilla | edited renders (front, side) in `build/preview/<mesh>.png`.
- `mrforge build` builds every route into one container: textures, materials, physics and edited meshes (only
  meshes whose `.blend` changed are cooked). With meshes the packer is UAssetTool, otherwise retoc.
  `mrforge mesh build` is the same build with every exported mesh cooked.
- `doctor` reports the physics route; `plan` routes jiggle/cloth/hair requests to it; `new --kind physics`.
- Verified against game build 1.1.4066382: live end-to-end test mod on skin 1061303 (body texture hue, chest
  inflate on both meshes, chest jiggle chains) passes every static/build/package rule.
- Fixes: `extract` no longer lists earlier extractions as unrequested; stale "v0.2 preview" messages removed.

## 0.2.0 - 2026-11-15

Mesh route: body shape and outfit geometry edits through Blender and Unreal Engine 5.3.2, verified against vanilla.

- `mrforge mesh build`: imports the edited mesh in a generated UE 5.3.2 project at the vanilla path, binds it to
  placeholder skeleton, physics asset, post-process AnimBP and material instances at the vanilla paths, writes the
  game's per-slot MaterialTag gameplay tags (RivalsMeshMaterialManager), cooks versioned, packs with UAssetTool
  and reads the mesh back with the game's mappings (bones, slot names/order and tags must equal vanilla).
- In-match and lobby meshes in one mod; `validate` rule V-MESH; `selftest mesh [--lobby]`.
- Blender import without sockets/virtual bones (the armature equals the reference skeleton); FBX export renames
  the armature to `Armature` and gives every slot a unique material named like the game's slot.
- Pinned RivalsMeshMaterialManager v1.2.0 in `tools.lock.json`; doctor's mesh-build route needs it.

- Mesh route preview: `mrforge mesh export [--lobby]` exports the skin's vanilla mesh through fmodel-mcp from a
  temporary hardlink view of the game containers (installed mods can never leak in), `mesh blend` imports it into
  Blender headless, `mesh fbx` writes FBX, `mesh check` compares bones, hierarchy, material slots and vertex groups
  with vanilla. `doctor` reports leftover views.
- Release and mod zips store entries uncompressed so they are byte-identical on every OS.

## 0.1.0 - 2026-11-15

First release: texture and material routes, editor-free.

- `mrforge` CLI with a JSON contract (`ok, command, version, data, errors, warnings, gaps`; exit 0/1/2/3).
- Setup of pinned tools (retoc-rivals-cli 3.11.1, UAssetTool 1.5.9, fmodel-mcp 1.2.0, UEFormat Blender v10) from
  GitHub releases or existing copies, verified by SHA-256.
- Game discovery through Steam, build/changelist, ASI loader and signature-bypass detection, installed-mod scan
  with encrypted/obfuscated/stripped flags and conflicts.
- Exact-build mapping download (`sync`), vanilla package index (`index`), hero/skin name table, `skin inspect`
  (meshes, material slots and tags, textures with format and mips, assets shared with other skins, overriding mods).
- Projects: `new`, `extract`, texture ops (`hue`, `tint`, `levels`, `overlay`, `replace`, masks, `sheet`),
  material parameters (`mat list/set/reset`), `build`, `validate` (9 rules, evidence tiers), deterministic
  `package`, receipt-based `deploy`/`undeploy`, `check-load` with log signatures and owner confirmation.
- `doctor`, `plan` (request router), `capabilities`, `guide`, `knowledge`, `facts`, `selftest texture`.
- Installer (`Install.ps1`, `Uninstall.ps1`, `START-HERE.bat`), agent skill, offline test suite with tool shims, CI.
