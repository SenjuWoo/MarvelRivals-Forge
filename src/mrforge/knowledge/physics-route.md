# Physics route (v1.0): jiggle, hair and cloth via KawaiiPhysics chains

No Unreal Editor needed. Verified at the package tier on build 4066382 (skin 1061303). Physics only shows in
motion in game: deploy, move the hero in the practice range, then `mrforge check-load --confirm`.

```
mrforge new "Jiggle" --skin 1061303 --kind physics
cd projects/jiggle
mrforge extract --physics                  # Post_<skin>_Physics (+ _Lobby_Physics) -> JSON
mrforge phys list                          # per asset: chains/springs/other nodes, then chains, roots, parameters
mrforge phys add-chain --region chest --region butt --preset jiggle   # or --root <bone>
mrforge phys set Damping 0.25 --bone "*hair*"          # tune existing chains
mrforge phys limits --region thighs --scale 1.38       # bigger collision capsules for a thicker body
mrforge build && mrforge validate && mrforge package
```

Collision limits (`phys limits`)
- Capsule/sphere/box/planar limits sit on the KawaiiPhysics node (shared by its chains), each on a driving bone.
  1032304 in-match: 8 skirt chains with capsules on thigh_l, thigh_r and pelvis (130 capsules over 70 nodes).
- `phys limits` lists them per node (type, driving bone, radius, length) and per driving bone. `--bone <b>` /
  `--region thighs|butt|chest` (thigh_l+thigh_r / pelvis / spine_04+spine_05, the bones the asset uses) with
  `--scale f` multiplies the capsule and sphere radii (box and planar are not scaled); `--chain <glob>` limits it to
  nodes with such a chain. The op replays on vanilla at every build (never scaled twice), the same selector again
  replaces its factor (different selectors on one limit, e.g. `thigh_l` and `thigh_*`, multiply), `rebase` keeps
  it, `phys reset` drops it; build and V-PHYS read the radii back. A hand-edited work JSON is scaled on top (warned).
- An asset without chains (`phys list`: `simulation`) ignores chain and collider edits: 1032304's lobby asset has 7
  anim nodes (3 Constraint, the rest plumbing) and no KawaiiPhysics, so hero-select skirts follow the animation.
  Fix clipping there in the mesh. Named with `--asset`, `phys limits` warns and records nothing; `phys set` and
  `add-chain` warn and stop.

What the asset is
- Each skin has a post-process AnimBlueprint `Post_<skin>_Physics` (in-match) and usually
  `Post_<skin>_Lobby_Physics` (hero select). The game runs it after the animation; its KawaiiPhysics nodes
  simulate hair, cloth, tails and accessories.
- In the class default object every anim node is one struct property; a node's input pose is a pose link whose
  `LinkID` indexes the AnimNode properties. Following the links from `AnimNode_Root` gives the evaluation order.
- Each `AnimNode_KawaiiPhysics` holds `Chains[]`. A chain has a root bone (its children swing), optional extra
  roots, a dummy tip length and its own physics settings. The game's own data uses up to 11 chains per node.

How add-chain works
1. A copy of the host node's first chain is appended with the new root bone and the chosen parameters. The anim
   graph, class layout and every other node stay byte-for-byte vanilla (verified: the CDO re-parses after
   `from_json`; the unchanged round trip keeps `.uexp` identical).
2. Default host: the KawaiiPhysics node evaluated last, so the new chain runs after the constraint/rivet nodes
   (on 1061303 two RivetConstraint nodes read the breast bones before any KawaiiPhysics node runs).
3. Unversioned headers: when a zero field becomes non-zero (e.g. `DummyBoneLength`), only the holding struct's
   header is dropped so UAssetTool rebuilds it. Dropping the node-level header corrupts the export (verified).
4. `mrforge build` converts the JSON back with `from_json` and reads the built asset straight back; `validate`
   reads it again out of the packed mod (rule V-PHYS: every chain, root and parameter present).

Parameters (per chain): Damping, Stiffness, WorldDampingLocation, WorldDampingRotation, Radius, LimitAngle,
LimitLinear, GravityScale, bUseCurve, TeleportDistanceThreshold, TeleportRotationThreshold, DummyBoneLength.
Presets: `mrforge phys presets` (jiggle, bouncy, firm). Lower Damping/Stiffness = more motion; lower
WorldDamping* = more follow-through when the hero moves; LimitAngle caps the swing; DummyBoneLength (cm) adds a
virtual tip so the last real bone rotates too.

Finding bones
- `mrforge mesh export` + `mrforge mesh blend`, then look at the armature in Blender; common soft-tissue bones on
  female skins: `L_Breast_01_Jnt` -> `L_Breast_02_Jnt` (and `R_`), `L_ButtScale`/`R_ButtScale`, `thigh_muscle_*`.
- `add-chain` warns when the bone name is not in the asset's name map; a wrong name simulates nothing.

Lobby / hero select: springs (v1.1, Unreal 5.3.2 headless)
- Lobby assets can have no KawaiiPhysics node at all (1061303's lobby asset has 34 nodes, none KawaiiPhysics), so
  `add-chain` cannot extend them. `mrforge phys springs --bone <bone> ...` records spring-bone jiggle instead
  (presets reference = stiffness 80, damping 6, 3 cm, the values of a working community lobby mod; soft; firm).
- `--region chest|butt|thighs` (repeatable) resolves against the skin's own skeleton (bone names read from the vanilla
  mesh, cached in `work/rig/`). Known rig families:
  - breast-joint rig (1061303 and others): chest = `L/R_Breast_01_Jnt`, `_02_Jnt`; butt = `L/R_ButtScale`;
    thighs = `thigh_muscle_01..03_l/_r`. No belly bone (springing spine bones sways the whole upper body).
  - breast_l rig (Mantis 1020800): chest = `breast_l/_r` (weighted; `breast_*_end` is not); thighs = springs on the
    weighted `thigh_vol_{ft,bk,up}_end_l/_r`, chains/inflate on their unweighted parents `thigh_vol_*_l/_r`. No butt
    or groin bone: the mound and cheeks follow the pelvis (~50-67 %).
  A region the rig lacks fails with REGION_UNSUPPORTED_RIG and lists the rig's soft-tissue bones; use `--bone`/`--root`.
- Skins without a lobby blueprint (the lobby mesh's post-process slot is empty, e.g. Mantis 1020800, whose lobby
  AnimBP only links the shared ShowActor graph): `mrforge phys springs --new-lobby --region chest ...` registers
  `Post_<skin>_Lobby_Physics` as a new asset (lock record flagged `new`, package added to `adds` and `allow`).
  `build` creates it from springs only (input pose -> local-to-component -> springs -> component-to-local -> output)
  and cooks the lobby mesh with that post-process reference, even if its shape is unedited, so `mesh export --lobby`
  + `mesh blend` are needed. V-PHYS reads it back like a rebuilt vanilla one. Proven in game on 1020800 (2026-12-02).
- Same for an in-match mesh without a post-process blueprint (a mech mesh whose `postprocess` is null):
  `mrforge phys springs --new-match --region ...` registers `Post_<skin>_Physics` the same way and the build cooks
  the in-match mesh `SK_<hero>_<skin>` with it (`mesh export --mesh SK_<hero>_<skin>` + `mesh blend` first; a build
  without it stops with NEW_POST_NEEDS_MESH). Built like the lobby case; not yet looked at in game.
- Jiggle where the rig has no soft-tissue bone (butt/groin on the breast_l rig): give the area smooth extra weights
  on a helper bone nothing drives (`thigh_vol_bk_end_*` per cheek; `thigh_vol_ft_end_*` 50/50 for the groin so the
  sides cannot separate), taken from the pelvis first and renormalised, with a smoothstep taper (a hard cutoff left
  a 0.1 weight step). Masks by position only, so seam duplicates stay identical. Then chains rooted on the unweighted
  parent (`thigh_vol_*_l`: the weighted `_end` swings) and lobby springs on the weighted `_end`. Field values: groin
  firm (LimitAngle 8; springs 100/8/1.5 cm), butt softer (springs 70/5/2.5 cm), breasts jiggle preset (70/5/3.5 cm).
  A chain rooted on `breast_l` works with only the root weighted: the swinging `_end` tip re-aims the root.
- The build refuses a spring bone the skeleton lacks (SPRING_BONE_UNKNOWN) or whose skin weights, with its
  children's, are all zero (SPRING_BONE_UNWEIGHTED): both would compile and move nothing. Weights are read from the
  project's edited .blend when that mesh is edited, else from vanilla.
- At `mrforge build`: the vanilla blueprint is exported as FModel JSON and its mesh's skeleton as FBX (game
  containers only); UE 5.3.2 imports the skeleton, creates the blueprint at the vanilla path, rebuilds every vanilla
  node with the KawaiiPhysicsRivals importer (the build fails if it skips a node type), and the forge's
  MrforgeAnimTools plugin links Input Pose to the open inputs, appends the springs (space conversions inserted by
  the anim schema) and connects the last one to Output Pose, then compiles. Only the cooked blueprint is packed.
- `build` and V-PHYS read the blueprint back out of the mod with the game's mappings: every spring present, with its
  stiffness/damping/displacement, and on the path to the output pose.
- Requires doctor route `physics-lobby`: Unreal 5.3.2, Visual Studio 2022 Build Tools with an MSVC v143 toolset
  UE 5.3 accepts (14.36 preferred; 14.34-14.38), kawaii-physics-rivals (`mrforge setup`).
- Behaviour change: the vanilla BlendListByInt is driven by a curve the importer does not rebuild, so the PoseDriver
  correctives stay on. One asset is edited either with chains (JSON) or rebuilt with springs, not both.

Limits
- A chain that runs after a rivet leaves rivet-driven accessories following the un-jiggled pose.
- Installed mods that replace the same `Post_*` asset win or lose by load order; V-CONFLICT and `conflicts --mine`
  name them with a `predicted_winner` (later-sorted `~mods` path, assumption A3, unproven in game). Run the isolation
  test (rival folders out of `~mods`, relaunch) before tuning chain params: retuning a loser changes nothing.
- Readback: build and V-PHYS compare each chain with the composed result of its recorded ops (an `add_chain`
  preset value followed by a `set` on the same chain expects the `set` value).
- Making a mod UJP-compatible (Universal Jiggle Physics or another global jiggle pack that also ships
  `Post_<skin>_Physics`): ship mesh + textures + `Post_<skin>_Lobby_Physics` only, omitting the in-match
  `Post_<skin>_Physics`, so the pack (or vanilla) drives in-match jiggle with no load-order fight; the
  lobby springs stay, so hero-select jiggle is unchanged. No per-asset skip flag exists: `build` enumerates
  physics from `vanilla.lock.json[physics]` (and `work/phys_ops.json`), so delete that one key from both
  for a single build, copy the triple aside, restore both files (`mrforge validate` then passes V-PHYS and
  V-CONFLICT). Tradeoff: the pack's colliders are sized for the vanilla body, so a thicker body can clip
  the skirt where the mod's own colliders did not (proven on a 1032304 field mod, 0.4.2).
