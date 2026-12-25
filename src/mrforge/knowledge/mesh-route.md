# Mesh route: body shape, outfit edits, new geometry

Verified end to end at the package tier on build 4042190 (skin 1061303, in-match + lobby meshes). In-game load is
still owner-observed: deploy, look in the lobby and in a match, then `mrforge check-load --confirm`.

```
mrforge doctor                         # mesh-export and mesh-build must be available
mrforge new "Body Edit" --skin 1061303 --kind mesh
cd projects/body-edit
mrforge mesh export --lobby            # vanilla .uemodel + materials + PNG of every body mesh (lobby too)
mrforge mesh export --mesh <SK_name>   # or just these skeletal meshes of the skin (name or glob; weapons, props)
mrforge mesh blend                     # work/mesh/SK_<hero>_<skin>.blend (+ _Lobby.blend, + other bodies)
# edit the .blend files in Blender: sculpt/move vertices, keep bones, weights and material slots
mrforge mesh inflate --region chest --factor 1.2   # optional scripted edit (chest|butt|thighs, or --bone <b>)
mrforge mesh export --from-mod <mod folder>        # optional donor: another mod's meshes/textures into work/example
mrforge mesh preview                   # build/preview/<mesh>.png: vanilla | edited from five sides, textured: look at it
mrforge mesh preview --pose 35 --jiggle 15 --focus chest --res 800  # posed, jiggled close-up
mrforge mesh check                     # bones, hierarchy, slot names/order, vertex groups vs vanilla; seam test
mrforge build                          # cooks edited meshes (Unreal 5.3.2) + any texture/material/physics edits
mrforge validate && mrforge package
```

Which meshes: `mesh export` takes every body mesh of the skin, `SK_<hero>[_Part]_<skin>[_Lobby]` in a `Meshes`
folder (a mech and its pilot: Peni Parker 1042001 has `SK_1042_1042001` and `1042_Girl/Meshes/SK_1042_Girl_1042001`,
each with its own skeleton; two-body heroes have `SK_10290_..`/`SK_10291_..`). Weapons, emote props and first-person
arms are skipped; `--mesh <name|glob>` (repeatable) exports exactly the named skeletal meshes instead. `mesh inflate`
skips a mesh that has none of the named bones (the mech beside the pilot) and reports it under `skipped_no_bones`.

How it works (each step verified)
1. Export: fmodel-mcp opens a temporary folder of hardlinks to the top-level game containers, so installed mods
   can never become the base (fmodel-mcp otherwise mounts `~mods` too and exports the modded mesh). A mesh must
   resolve to those containers only, the game's own `Patch_-Windows_<build>_P` included; anything else is
   VANILLA_VIEW_LEAK.
2. Blender: ueformat-blender imported headless with sockets and virtual bones off; the armature then equals the
   mesh's reference skeleton (481 bones for SK_1061_1061303; with sockets on it gained 7 bones and extra roots).
3. FBX for Unreal: the armature object is renamed `Armature` (otherwise Unreal adds a root bone) and every slot gets
   its own material named exactly like the game's slot. Blender names materials after the material asset, so two
   slots sharing one instance would merge into one FBX material and shift every later slot. A slot name the game
   repeats (SK_1042_1042001_Lobby has two `MI_1042001_Robot_Equip` slots) goes into the FBX as
   `<name>__mrfdup<n>`; the Unreal step restores the game name and binds each slot's material by index.
4. Unreal 5.3.2 (`.mrforge/ue/Marvel`, IoStore off): the FBX is imported at the vanilla package path. Placeholders
   are created at the vanilla paths the cooked mesh must reference: the hero's Skeleton and PhysicsAsset (usually
   under `<hero>001`), the post-process AnimBP (`Post_<skin>_Physics`) and one MaterialInstanceConstant per slot
   (including VFX material paths). The game's MaterialTag gameplay tags go into RivalsMeshMaterialManager user data.
5. Cook **versioned** (no `-unversioned`): an unversioned stock cook writes properties by stock UE's class schema,
   which differs from the game's; the game's mappings then misread the mesh.
6. Pack with UAssetTool `create_mod_iostore` (not retoc, which refuses tagged cooks): it converts to the game's
   unversioned layout, pads `FSkeletalMaterial` and injects the slot tags, and strips the user data.
7. Verify: the mesh is extracted back out of the built mod and read with the game's mappings; bone count, slot
   names/order and every slot's tags must equal vanilla. Then it is exported from vanilla + the mod (as the game
   loads it) and every bone's local position, rotation and scale must equal vanilla, and 95% of the normals must
   be within 5 degrees (rule V-MESH). The skeleton, physics asset and post-process blueprint it references must exist
   in the game or in the mod: with a renamed path the data still equals vanilla and the game loads no skeleton. Placeholders are never packed (V-LEAK).

Units (fixed in 1.0.1): the FBX is written natively in centimetres with no object scale. Exporting metres put
scale 100 on the cooked root bone and the game collapsed the mesh onto its bones; putting the conversion in the
FBX unit factor instead left the bones 100x too small. Normals are imported, not recomputed.

Rules
- Keep bone names, hierarchy and material slots (names and order). Add geometry to existing slots.
- Scripting Blender edits: `MeshVertex.co` reads return a copy -- assign it back (`v.co = modified`) and call
  `me.update()`, or the edit silently no-ops while your moved-count prints look like success. Verify by re-reading
  positions before trusting a visual diff. (bmesh verts need the same assignment; `mesh_tool.py` does this.)
- Edit both meshes when the change should show in hero select too; otherwise the lobby shows vanilla (V-MESH warns).
- A skin's body mesh may already be replaced by an installed mod; V-CONFLICT names it. Disable it to see yours.
- Lobby meshes can carry a rim-light shell: slot `MI_<skin>_Rim_HeroDetails`, parent material
  `/Game/Marvel/Characters/Common/Materials/M_RimOnly`, a coarse copy of the costume a few millimetres outside it
  (measured: about 6 mm on 1062001, 1-5 mm on 1061303), drawn as additive light. The in-match mesh has none. A script
  that picks faces by region (duplicated linings, shells, hole cuts) must leave out materials with `_Rim_` in the
  name, or the lobby mesh gets stray faces the in-match mesh does not have; a see-through ray test must not count the
  shell as an opaque surface (1062001: 23 false see-through rays, 1 after the exclusion). A shape change or a cut
  still applies to the shell, or the body comes out through it. `mesh preview` leaves the shell out
  (`rim_shell_hidden`): drawn opaque it hid 29-43 % of the 1061303 lobby costume. `--only Rim` shows it alone.

Body-shape op: `mesh inflate` moves each vertex away from (factor > 1) or toward (< 1) the bone's head by
`(factor - 1) x weight`, where weight is the vertex's weight on the bone and its children. Bones, weights, slots
and shape-key deltas stay as they are, so `mesh check` passes. Every edit is logged in `work/mesh/edits.json`;
`mesh blend --force` re-imports vanilla for every mesh of the project, edited ones included.

Hiding a prop (a mesh that must draw nothing): put every vertex on the root bone and shape the mesh into a needle
about 30 cm long and 0.05 mm wide, hanging down from the root. Scaled to a speck of a few mm it gets no physics body
in Unreal; the build then binds an empty placeholder at the vanilla path, or stops with UE_PHYSICS_REFERENCE_LOST
before the cook, where the needle needs neither.

One container: `mrforge build` puts edited meshes and any texture, material and physics edits into one mod (packed
with UAssetTool when meshes are present). It cooks only meshes whose `.blend` differs from the import;
`mrforge mesh build` cooks every exported mesh (unchanged round trip, used by `selftest mesh`).

One Unreal step at a time: every project shares the generated UE project, so a build holds
`.mrforge/ue/Marvel.lock` for each mesh import/cook and each post-process build. A second build waits (up to
`MRFORGE_UE_LOCK_WAIT` seconds, default 3600) and then stops with UE_PROJECT_BUSY naming the holder; a lock whose
process has exited is taken over.

LOD-only slots: a game mesh can list a slot only lower LODs use (SK_1020_1020800: `MI_1020800_LOD2_MAT`); the LOD0
import lacks it. The FBX step adds each such slot back with one ~0.5 mm triangle (copied from the face nearest the
torso, so it has valid weights) 1 cm inside the body, because Unreal drops a slot with no faces. `mesh check` still
compares with the LOD0 import. The cooked mesh has LOD0 only (vanilla has 4): it draws full detail at every distance.
Slots whose vanilla material is null (`MaterialInterface: 0`, e.g. 1020800 lobby `MI_Facial_BS`) stay unbound.

Sculpting beyond `mesh inflate` (field-proven on 1020800 "Perky Mantis", 2026-12-02)
- Layered suits (raised panels and straps in the same shell, 3-4 mm apart): use a radial space warp, not a
  projection. From a centre inside the body, cast along each direction to the first suit surface (radius rs), add a
  dome height H*(1-t^a)^b (t = angular distance across a per-azimuth footprint, exponents >= 2 for a round apex),
  and move every vertex within ~12 mm of rs on that ray by the same amount, so layer spacing is kept exactly.
  Projecting onto a target shape collapsed the layers (z-fighting); nearest-point layer transfer and inward-normal
  casting shredded bevels. Zero slope at the footprint edge (C1) is what avoids the "implant" look.
- Overlay straps over the new shape: neighbour-smoothed offsets (~25 passes), at most ~30 % squash. Small loose
  parts (badges, buckles; coincident-vertex islands) move rigidly by their mean offset.
- Fine creases: subdivide a tight masked zone (bmesh subdivide_edges cuts=1, grid fill, 3 passes: 17 mm -> ~2 mm);
  weights, UVs and shape keys interpolate, and a changed vertex count is fine (V-MESH matches normals by position).
- Normals: keep vanilla custom normals where nothing moved; for moved/new vertices use area-weighted face normals
  within ~1.6 local edge lengths, skipping faces > 60 deg off; set with normals_split_custom_set.
- Shape keys: give the basis and every key layer the same offset (morph deltas unchanged). `bm.verts.new(co, example)`
  copies the example's key positions, so the new vertex gets the same step in every morph and is pulled away in game
  whenever one plays: set `v[layer] = v.co` in every shape layer. `mesh check`, the build and V-MESH fail when more
  vertices than in vanilla move in every morph.
- Weights of fitted cloth and new parts: interpolate from the closest body triangle, never copy the nearest vertex;
  prune influences only on edited regions and leave the head's stock weights untouched (`mrforge knowledge
  quality`, rule 4).
- Rebuild from pristine blends by script every run (no compounding across reruns and rebases), and look at textured
  renders of close-ups and a posed test (thighs +/-30-40 deg): the A-pose `mesh preview` misses such defects.

Another model on the vanilla rig (rebuild of 1068001 onto its own skeleton, game + lobby, 2026-12-21)
- Take the donor from its evaluated objects (`bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True)`);
  weights stay in `me.vertices[].groups`, indexed by the order of `ev.vertex_groups`. After `from_pydata` set
  `use_smooth` on every polygon, or the cook keeps flat facets.
- Keep a multi-material donor as one part with per-face slots. Split by material, its border vertices are duplicated
  with different weights: 51 seam mismatches and 111 open edges, 0 after merging back.
- Only bones of the mesh being built count: lobby rigs can lack face and eye bones (`l_eye_ball`): fall back to `head`.
- Weight transfer from a costume-heavy vanilla body follows the costume. On 1068001 the vanilla chest front hangs on
  accessory and collar bones, so with those filtered out the nearest weights are the clavicles' and the chest swims
  when an arm rises (5,460 chest vertices over 0.15 on the clavicles). Give the chest core to `spine_05` with a smooth
  falloff to the shoulder first, then transfer the rest; check: chest vertices do not move in an arm-raise pose.
- A slot whose vanilla material has no `T_<skin>_<Slot>_D` (eyes) previews with a shared fallback texture: pass
  `--tex Slot=png`, or bake that part into another slot's atlas.
- Never send a skeletal mesh through UAssetTool `to_json`/`from_json`: a cooked mesh comes back without its slots'
  gameplay tags, and a vanilla one does not convert at all. The build route here does not use it; V-MESH fails on lost tags.

Donor meshes (`mesh export --from-mod <folder or .utoc/.pak>`): each container of the mod is mounted alone over
the vanilla view, its packages for the project's hero (any skin; other heroes are skipped) are exported into
`work/example/<container>/`: meshes as `.uemodel` + `.blend`, textures as PNG, material instances as parameter JSON,
`Post_*_Physics` as FModel JSON. Encrypted containers, legacy `.pak` files (no package list) and packages that export
nothing are listed under `unreadable`. Nothing there is vanilla: `work/mesh` and `export.json` are not touched.

Seam test (`mesh check`, edited blends only): vertices within 0.05 mm are one point; a point whose vertices differ in
weight by more than 0.02 on a soft-tissue/jiggle bone fails (MESH_SEAM), more than 0.1 on another bone warns. Soft
bones: the physics region table resolved on the rig (chest, butt, thighs), `L/R_Leg_Fix_05_Jnt` for butt on the
breast-joint rig, every bone the project's `add-chain`/`springs` ops drive, and their children. Lone open edges of
skin slots (`Body`/`Skin` in the name) beyond vanilla's count warn. Each finding is compared with the vanilla import
(recorded by `mesh blend` in `<mesh>.vanilla-seams.json`) by slot pair and weight sets, so vanilla's own seams and
moved vertices do not count. Measured on 1032304: vanilla 0 jiggle-bone seams, a torn chest edit 12, its accepted
rebuild 0.

Numbers of the preview (`measure`, vanilla against edited, in the pose asked for): size of each soft region in cm with
`change_percent` (width, depth, height), how far it reaches forward and back, `left_right_cm` (largest left/right
difference; vanilla's own is listed beside it), and `clipping.worse`: slot pairs whose triangles cut through each
other more often than in vanilla. Run it at rest and with `--pose 35`: a pair that grows only when posed is cloth the
leg goes through. Geometry sunk under cloth on purpose counts too, so compare versions rather than aiming for 0.

Preview options: `--pose <deg>` swings `thigh_l`/`thigh_r` opposite ways about their local Z, `--jiggle <deg>` rotates
the soft-tissue roots (as above), both through the armature (corrective shape keys are not driven). `--focus
chest|crotch|hem|face|<bone>` or `--center x,y,z --size m`, `--views` (default front,back,side,below,q34 = three-quarter;
also backlow, backq, frontlow, top), `--res`, `--only`/`--hide <slot>`, `--tex Slot=png`. Diffuse textures come from
the slot material's diffuse parameter: the project's `work/textures` copy on the edited side, the exported vanilla PNG
otherwise (`--flat` for flat colours). Non-default calls write `build/preview/<mesh>.<label>.png`; single views stay in
`build/preview/views/`. No .blend is saved.

Second check on an exported mesh: `eyeproof model FILE.glb` (a separate tool, from the `visual-verification` skill;
skip it where it is not installed) draws a model from twelve sides and measures holes, inside-out pieces, parts that
cut through each other and joints that tear when bent. Export the edited .blend, and the vanilla import the preview
made (`build/preview/<mesh>.vanilla.blend`) the same way, then compare:

```
blender -b work/mesh/<mesh>.blend --python-expr "import bpy; bpy.ops.export_scene.gltf(filepath='build/preview/<mesh>.glb')"
eyeproof model build/preview/<mesh>.glb --compare build/preview/<mesh>.vanilla.glb
```

Layered costumes have open edges and crossing parts by design (vanilla 1061303: 6 % of its surface has open edges, 3
suspects), so read what changed against vanilla, not the totals. The .blend holds no textures, so the tool says
nothing about them: that is the preview's job. On a lobby mesh delete the rim-shell faces in a copy first.

Physics (jiggle/cloth): see `mrforge knowledge physics-route`.
