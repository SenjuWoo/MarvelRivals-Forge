---
name: marvelrivals-forge
description: Make, check, package and deploy Marvel Rivals skin mods (recolors, retextures, logos, skin tone, material tints and glow, body-shape and outfit mesh edits, jiggle/hair/cloth physics, custom weapon/ability/hero-select sounds) with the mrforge CLI. Use for any Marvel Rivals mod, .pak/.utoc/.ucas, ~mods, skin id, texture, material, mesh, physics or sound edit request, and for Project Galacta, the Skin Swapper, Skin VFX or a GAL_ModSkinConfig request.
version: 1.14.0
---

# MarvelRivals-Forge (mrforge 1.14.0)

Every command prints JSON `{ok, data, errors[{code,message,fix}], warnings, gaps}`; exit 0/1/2 (usage)/3
(environment). Follow `errors[].fix` (a usage error also names the `next` command). Commands: `mrforge capabilities`
(brief; `--full` for every option). If `mrforge` is not on PATH, run `mrforge.cmd` from the forge folder.

## Cold start (and after every game patch)
1. `mrforge doctor` - exits 1 until every `fail` is fixed; each one is in `errors[]` with its `fix` (a game patch
   shows as `DOCTOR_USMAP` -> `mrforge sync`, then `mrforge index`).
2. `mrforge setup` (reuses the hash-matching copies in the forge's `.mrforge/tools`, else downloads the pinned
   releases; `--from <folder>` only for copies kept elsewhere), `mrforge sync`, `mrforge index`.
3. Existing projects after a patch: `mrforge rebase` in each (re-extracts vanilla for the new build, keeps every
   edit, names what the patch changed), then `mrforge build` + `validate`. `build` refuses a stale project.
4. Disk: `mrforge clean` reports caches of old game builds and leftovers of exited runs; `--apply` removes them
   (the installed build and the newest two stay). Ask the user before `--apply`.

## Make a mod
1. `mrforge plan "<request>"` - route + exact commands. Routes: `texture`, `material`, `physics` (no editor),
   `mesh` (Blender + UE 5.3.2). One project can combine them: `--kind texture,mesh,physics`.
2. `mrforge skin find "<name>"` then `mrforge skin inspect <skinId>` (materials, textures, physics assets,
   shared assets, mods already overriding it).
3. `mrforge new "<Mod Name>" --skin <skinId> --kind <kinds>` and `cd` into the printed project.
4. Extract what you edit: `mrforge extract --textures "T_<skinId>_Body_*"` / `--materials` / `--physics`;
   meshes: `mrforge mesh export --lobby` then `mrforge mesh blend` (every body mesh of the skin, e.g. a pilot beside
   its mech; `--mesh <SK_name|glob>` for exactly the named ones, weapons and props included).
5. Edit:
   - textures: `mrforge tex hue|tint|levels|overlay|replace <texture> ... [--mask m.png]` (never colour-edit `_N`)
   - other skins share assets (`skin inspect` names them; V-SHARED after the build): `mrforge tex own <texture>` gives
     this skin its own copy of a shared texture (`mrforge extract --package <path>` first); when you replace the mesh, `mrforge mat copy-to <skin>` for each recolour
     that draws it, then `mrforge tex own <texture> --skin <skin>` for that recolour's own colours
   - materials: `mrforge mat set <MI> <Param> <value>` (`--add` for a parameter the instance does not override yet;
     `mrforge mat list` shows what can be added)
   - physics: `mrforge phys list`, `mrforge phys add-chain --region chest|butt|thighs` (or `--root <bone>`, repeatable) `--preset jiggle|bouncy|firm`,
     `mrforge phys set <Param> <value> --bone "<glob>"`
   - meshes: edit `work/mesh/*.blend` in Blender, or `mrforge mesh inflate --region chest|butt|thighs --factor 1.2` (or `--bone <bone>`; 0.9 = smaller)
6. Look before building: `mrforge tex sheet` -> `build/preview/sheet.png`; `mrforge mesh preview` ->
   `build/preview/<mesh>.png` (front, back, side, below, three-quarter: judge every side);
   `mrforge mesh check` must pass (bones, slots, and seams that tear under jiggle; `mrforge build` runs it before the
   cook).
7. `mrforge build` (one container for every edit; cooks only edited meshes), `mrforge validate` (all
   static/build/package rules pass: V-TEX, V-MAT, V-PHYS, V-MESH as applicable; V-SHARED names other skins that change; V-CONFLICT names deployed mods,
   including other mrforge projects, that ship the same packages or sound banks, and the predicted winner),
   `mrforge conflicts --mine` (not the global `conflicts`: it lists every hero in `~mods`), `mrforge package`.
   Before the owner tests: sha256 of the zip root vs `dist/` vs the deployed folder (settles "is the old version
   deployed?" in seconds; V-RECEIPT covers `dist/`).
   Two looks in one mod (e.g. a default and a no-peek neckline): `mrforge variant --option <name>=<folder>` puts the
   default triple at the root and each option under `options/<name>/` (swap-in), one zip byte-identical over the
   same triples (a rebuild's cook can differ; hash-compare zip entries against `dist/`/deployed, per knowledge
   packaging).
8. Only if the user wants it in game: `mrforge deploy`; after they look: `mrforge check-load --confirm "<note>"`.
9. Toolchain doubt: `mrforge selftest texture|physics|sound` (temp project, real tools, never deploys).

## Body shape + jiggle (chest/butt/thighs)
- Shape: `mrforge mesh export --lobby`, `mrforge mesh blend`, `mrforge mesh inflate --region butt --region thighs
  --factor 1.25`, `mrforge mesh preview` (read its `measure` numbers, then look), `mrforge mesh check`. Regions resolve to the skin's own rig
  (breast-joint rig: chest/butt/thighs; breast_l rig such as Mantis: chest/thighs, no butt bone); an unsupported
  region fails with REGION_UNSUPPORTED_RIG and lists the rig's soft-tissue bones for `--bone`/`--root`. Detailed
  sculpts (layered suits, creases, normals): `mrforge knowledge mesh-route`.
- In matches: `mrforge extract --physics`, then
  `mrforge phys add-chain --region chest --region butt --preset jiggle` (no editor; leaf bones
  such as `L_ButtScale` work through the preset's dummy tip).
- In the lobby / hero select (what people look at first, confirmed in game for the chest):
  `mrforge phys springs --region chest --region butt --region thighs` (or `--bone <name>`, repeatable).
  The build rebuilds the vanilla lobby blueprint in Unreal 5.3.2 plus spring-bone nodes (needs the
  `physics-lobby` doctor route: VS 2022 MSVC v143). One asset takes either chains or springs, not both.
- Skin without a lobby blueprint (PHYS_NO_LOBBY_ASSET, e.g. Mantis 1020800): `mrforge phys springs --new-lobby
  --region chest ...` creates `Post_<skin>_Lobby_Physics` and the build assigns it to the lobby mesh (needs
  `mesh export --lobby` + `mesh blend`; adds/allow are written for you). In-match mesh without one: `--new-match`
  (`Post_<skin>_Physics`, needs `mesh export --mesh SK_<hero>_<skin>` + `mesh blend`).
- A build that fails after staging marks `dist/` incomplete (V-BUILD fails; `package`/`deploy` stop with
  BUILD_INCOMPLETE) and V-INPUTS fails when a work file changed since the build: rebuild, never ship the old triple.
- Same-named textures in different folders get folder keys (`Weapons/SpiderMine/Texture/T_x_D`); a bare name that
  is ambiguous stops with TEXTURE_AMBIGUOUS listing them.
- No belly bone on these rigs; butt/groin jiggle on a rig without such bones needs added soft weights on a helper
  bone (`mrforge knowledge physics-route`). The build refuses spring bones the skeleton lacks or that move no skin.
- Physics-only loop: retuning chains or springs needs only `build` + `validate` + `deploy` (no sculpt, no variant).
  `phys add-chain`/`set` warn on values far outside every preset (`mrforge phys presets`); warn only.
- Verify the winner before tuning the loser: when `conflicts --mine` shows rival providers of `Post_<skin>_Physics`
  (`ours_wins: false`, or any rival at all while tuning), have the owner move
  those folders out of `~mods` and relaunch before any param change.
- A rest or posed preview that passes is not the in-game shape. When the owner says nothing changed in game, stop
  sculpting: get an in-game screenshot (side, 3/4, lobby) and isolate mesh vs physics vs conflict first.

## Quality bar for body / outfit mods (read `mrforge knowledge quality` before the first sculpt)
A mod that passes `validate` can still be rejected in game. What the accepted ones do:
- Surface anatomy is geometry, never paint: transplant a modeled body with
  `mrforge mesh export --from-mod <installed mod folder>` (-> `work/example/<container>/*.blend` + textures) and join
  its skin slot; do not sculpt skin out of cloth faces.
- New tops and necklines are generated tubes over the body, not cut-up vanilla cloth; tight cloth takes its weights
  interpolated from the closest body triangle (not the nearest vertex), influence pruning only on edited regions
  (never the whole mesh: the head's stock weights must stay), checked posed in both stride directions, facial
  weights diffed against vanilla. `mrforge mesh check` fails on coincident vertices with different jiggle-bone weights.
- Thicker body: one warp over every slot, clearance growing toward the hem, and in matches
  `mrforge phys limits --region thighs --scale 1.3` (cloth colliders). `mrforge phys list` shows which asset has
  chains: a hero-select asset with 0 chains animates its skirt, only the mesh helps there.
- Jiggle on chest and butt, chains (match) and springs (hero select); `--region butt` resolves on both rig types.
- Look posed, not at rest: `mrforge mesh preview --pose 35 --jiggle 15 --focus chest --res 800` (also `crotch`,
  `hem`, `face`), read the contact sheet, compare with the reference per item of the brief.
- Uncovered body from a clothed donor or folded into a deep pose (chest rebuild order, folded-hip order, shaping vs jiggle weights, hand/foot transplant (give the joined part the slot's vertex colour COL0, written through `color_attributes`, else it draws a black outline), neck weld
  and colour match, cleaning baked clothing out of textures): `mrforge knowledge quality`. Judge shape with
  recomputed normals, arms down ~35 deg, in profile.
- Keep pristine blends and rebuild by script, so an owner correction is a number changed and a rerun. Project
  build scripts: prefer `pwsh`; under Windows PowerShell 5.1 never wrap a native command whose stderr is piped in
  `$ErrorActionPreference = "Stop"` (Blender's stderr chatter kills the script); set `MRFORGE_BLENDER` where
  blender.exe is not on PATH.

## Sounds (no Wwise)
`mrforge extract --sounds`, `mrforge sound list "*left*"` (left/right = primary/secondary fire, e/q/shift/f =
abilities, display_* = hero select), `mrforge sound replace <event> <file.wav|mp3|ogg> [--gain -3]`, then build.
Every variation gets the sound, stacked layers get 10 ms of silence. Voice lines are hero-wide (`--bank
bnk_vo_<hero>001`): every skin of the hero changes. Heard only in game: deploy, then check-load --confirm.

## Project Galacta (loader, Skin Swapper, Skin VFX)

Read `mrforge knowledge project-galacta` before touching anything Galacta-shaped; `mrforge plan "<request>"`
routes Galacta requests to the `galacta` route. Galacta (NexusMods 12806) is a runtime loader plus in-game
Skin Swapper/Skin VFX framework other mods plug into - not a skin, and not shipped or patched by this forge.

- Detect it: `mrforge doctor` (`project_galacta` check) and `mrforge mods list --grep galacta --packages` (container
  `!ProjectGalacta_9999999_P`). Absent is fine; every route still works. `mrforge conflicts` covers its
  3 vanilla overrides (settings-layout table + 2 login UI blueprints).
- mrforge builds normal replacers. No mrforge command authors a `GAL_ModSkinConfig`/`GAL_ModVFXConfig` yet:
  swapper-compatible skins need the upstream UE SkinConfig template (own mesh + direct config instance in the
  same `/Content/Marvel/ProjectGalacta/Meshes/{HeroID}/{SkinID}/{ModFolder}/`, no vanilla override in the same
  container), Skin VFX mods are built by the Companion App from a VFX Lab export, and existing replacers can
  be repackaged by the Companion App's Convert tab (in-match mesh only - no lobby). State which route a
  request needs instead of implying a build emitted a config.
- Never edit Galacta's packages in `~mods`, never ship its assets, and keep containers plain (its loader and
  the game reject encrypted/obfuscated/stripped mods). `check-load` already scans `Galacta.log`.

## Do not
- edit files under the game folder or `~mods` yourself; `deploy`/`undeploy` do it with receipts.
- use obfuscate/strip/encrypt options; report load/gameplay as passed without the user's confirmation.
- rename bones or material slots in Blender; skip `mrforge mesh check` before building meshes.
- assume your mod wins over an installed mod for the same skin: V-CONFLICT names them and the predicted winner
  (higher `_<n>_P` number, then the earlier folder name); disable them to test.
- take a BUILD_REJECTED build with `--accept-failed` without having found out why its read-back failed.
