# Quality: what separates a mod the owner accepts from one that only validates

Field record: a body-shape + new top + jiggle mod on 1032304 (breast-joint rig), 2026-12-04. Versions 0.1.0 and
0.2.0 passed `mesh check`, `build` and `validate` and were rejected in game; 0.3.0 was accepted. `validate` proves
the files load. It does not prove the mod looks right in motion. The rules below are what changed between them.

## The three failures, and what fixed each

| Seen in game | Cause | Fix that held |
|---|---|---|
| Surface anatomy "looks painted on" | Anatomical detail was texture paint plus shallow relief on the vanilla skin | Real geometry: a modeled body (donor mesh on the same hero skeleton) replaces the skin slot, with its own skin textures |
| Chest mesh tears when it jiggles | Cut vanilla cloth and skin shared positions but carried different chest-bone weights; open edges in the skin | One closed skin; cloth over it takes its weights from the skin under it; seam test must report 0 (`mrforge mesh check`) |
| Thighs through the skirt | Body got thicker, skirt and its colliders did not | Mesh clearance that grows toward the hem, and larger thigh/pelvis collision capsules (`mrforge phys limits`) |

## Rules

1. **Model anatomy, never paint it.** Surface anatomy (navel, chest and pelvic detail) is geometry with its own
   normal map. Paint alone reads flat from any angle but straight on. If the vanilla body has nothing under the
   outfit, bring a body in (rule 2) instead of sculpting skin out of cloth faces.
2. **Donor body over stitching.** `mrforge mesh export --from-mod <folder>` turns an installed body mod of the same
   hero (any skin) into .blend files in `work/example/<container>/` with its textures (PNG), material parameters and
   physics (JSON). Join only its skin slot into the project mesh as the skin slot. Before a
   join, give every slot that shares one material its own temporary material copy: Blender merges slots by material
   and shifts every later slot. Scale parts about their joint (the chest about the breast joint), not about the origin.
3. **New necklines and tops are generated, not cut.** Bisecting a vanilla jacket leaves ragged slivers, open edges
   and piping remnants. Build a fresh tube instead: a radius field over the body's outer surface on a
   (height, angle) grid, pulled taut across the chest, a folded edge at the cut line, UVs tiled from a clean
   panel of the vanilla fabric, weights copied from the skin under it. Remove what the new top replaces.
4. **Tight cloth moves with the skin.** Corsets, stocking tops, chokers, fitted suits: interpolate each cloth
   vertex's weights from the closest body triangle (barycentric; Blender Data Transfer "Nearest Face Interpolated"),
   not from the nearest skin vertex, so cloth and skin share jiggle and stride. Nearest-vertex weights passed
   `mesh check` and still broke through in a stride (Luna 1031, 2026-12-13). Prune influences (the game's 4-per-
   vertex budget) only on the edited regions: truncating every vertex group of the whole mesh to 4 changed 4441
   lobby head vertices. Check posed in both stride directions (each leg forward in turn; `mesh preview --pose 35`
   swings one thigh forward and one back, so look at both sides) and diff the facial weights against vanilla (they
   must be unchanged). Then delete the skin nobody can see (inside
   stockings, gloves, tight cloth) so it cannot poke through.
5. **One spatial warp for body shape.** Thicker thighs, hips and butt are one smooth field applied to every slot
   (dress, fur, bows follow the body). `mesh inflate` moves only weighted skin and leaves loose cloth behind; use it
   for small changes. Push normals through the warp's Jacobian and add the same offsets to every shape key.
6. **Clearance grows toward the hem.** A skirt over a thicker body needs more room at the hem than at the waist,
   because that is where the legs swing. In matches also scale the cloth chains' capsule limits on `thigh_l/r` and
   `pelvis` (`mrforge phys limits --region thighs --scale 1.3`, `--region butt` for the pelvis; list first with
   `mrforge phys limits`). Hero select: see rule 8.
7. **Jiggle on every soft part the rig can drive.** Breast-joint rig: chest on `L/R_Breast_01_Jnt`, butt on
   `L/R_Leg_Fix_05_Jnt` (field values: Stiffness 0.04, Damping 0.08, Radius 5, LimitAngle 30). Chains for matches,
   springs for hero select, on the same bones (`--region chest --region butt` resolves to them). A region the rig
   cannot drive needs soft weights on a helper bone. `phys add-chain`/`set` warn (never refuse) outside the preset
   envelope: Radius over 6, Stiffness under 0.02, GravityScale or DummyBoneLength 0 on an added chain; the field
   values above stay inside it.
8. **Know which cloth is simulated.** `mrforge phys list` shows per asset how many chains it has. A hero-select
   asset with 0 chains animates its skirt by keyframes: collider edits do nothing there, only mesh clearance helps.
9. **Never edit in place.** Keep the imported blends untouched (`work/mesh/pristine`) and rebuild the edited ones
   by script from them, parameters at the top of the script. Every owner correction is then a number changed and a
   rerun, not a repair of a damaged mesh.
10. **Texture size may exceed vanilla.** A 4096 body set over 2048/1024 vanilla textures cooks and loads
    (`tex replace --keep-size`; V-TEX warns, which is intended here). Without `--keep-size` a replacement is resized
    to the size the game package declares (some packages declare 2048 and store a 1024 top mip: give a 2048 source
    for real detail).
11. **Physics-only iteration.** Retuning chains or springs needs only `build` + `validate` + `deploy` (minutes, no
    sculpt, no variant zip; `package` for a test zip). Before tuning, run `mrforge conflicts --mine`: every rival
    `Post_<skin>_Physics` provider is a suspect, and `ours_wins: false` means the
    game loads the other mod's (`mrforge knowledge loading-and-anticheat`). Isolation test first: the owner moves the rival folders out of
    `~mods` and relaunches (two minutes), then tune.
12. **When the owner says nothing changed, stop sculpting.** Rest and posed renders are not the in-game shape: five
    versions of one field mod "fixed" a junction from clay renders while the complaint was the in-game form (1032304,
    under known limits). Get an in-game screenshot (side, 3/4, lobby) and isolate mesh vs physics vs conflict
    before the next build; measure the reported artifact (weight-sum histogram, motion-tear metric) instead of
    re-rendering it.
13. **Hash sweep before every owner test.** sha256 of the zip root vs `dist/` vs the deployed folder settles "is the
    old version deployed?" in seconds (three such detours in one field arc). `validate` V-RECEIPT covers `dist/`,
    V-BUILD a build that failed after an older one, V-INPUTS edits made since the build.
14. **Project build scripts and PowerShell 5.1.** Under Windows PowerShell 5.1, `$ErrorActionPreference = "Stop"`
    around a native command whose stderr is piped (`blender ... 2>&1 | Select-String`) dies on the first stderr line
    (NativeCommandError); Blender with add-ons prints debug chatter there. Prefer `pwsh`, leave `Stop` off around
    such calls, or capture with `*>` into a log. Set `MRFORGE_BLENDER` in shells where blender.exe is not on PATH.
15. **Hiding a part: keep one tiny face per slot, do not collapse it.** A hidden part scaled to a speck puts tens of
    thousands of vertices inside a fraction of a millimetre; `mesh check` handles it (1.10.0+), but the cook still
    carries the dead geometry. Delete the faces and keep one ~0.5 mm triangle per slot (the slot must keep a face or
    Unreal drops it), the way the forge itself keeps LOD-only slots. A whole mesh that must draw nothing (a prop) needs
    length instead: `mrforge knowledge mesh-route`, "Hiding a prop".

## Uncovered body from a clothed donor (second field round on 1032304, five rejected rounds before this order)

- **Rebuilding the chest of a body modelled under clothes.** The donor's chest is pressed flat, joined by a forward
  web of skin, on a coarse mesh. Smoothing alone leaves a block in the middle; two overlapping balls give a seam on
  the midline. Order that worked: (1) subdivide the chest faces once, splitting UV-seam copies alike; (2) fit each
  side as a ball, mirror-symmetric about its own middle; (3) wrap the donor skin within ~6 cm of the midline round
  the ball so the inner side has skin, the web strip goes onto the sternum line; (4) relax the hidden valley as a
  membrane; (5) a settle pass over the chest ring; (6) per sagittal slice, lift the skin between chest wall and
  ball top onto the slice's convex outline (fill only, displacement diffused, faded toward the armpit) so the profile
  leaves the chest in one line; (7) teardrop sag last.
- **Shaping weights are not jiggle weights.** Painted donor chest weights taper inside the volume (40-80 % on the
  lower pole and the middle) and are lumpy: smooth them before scaling. After shaping, rebuild the motion weights (1
  at the core round the apex, harmonic falloff to the chest wall), or a swing shears a fold into the volume.
- **Hands and feet.** A body cut from a gloved/booted skin has none: cut the limb at a plane limited to a radius round
  the limb axis (a bare plane also cuts the hip), take hands/feet from a vanilla skin of the hero with bare limbs,
  bridge the two rings, pack the donor UV islands into free atlas space. Check 0 flipped faces and `mesh check`.
- **Vertex colours follow the slot, not the donor.** These toon shaders read the vertex colour COL0 per vertex (its G
  channel acts as outline width). Joined geometry keeps its own mesh's COL0: hands/feet from a vanilla skin carried
  G ~0.04 inside a donor body whose COL0 is 0, and drew a black outline the rest of the body did not. After any join,
  fill the joined part with the colour the rest of the slot has. `mrforge mesh check` fails when a channel vanilla
  keeps uniform over a slot is no longer uniform, and warns when a uniform slot moved away from vanilla's value.
- **Write COL0 through the colour attribute, not a bmesh byte layer.** A value read from
  `mesh.color_attributes["COL0"].data[i].color` (linear float) and written into `bm.loops.layers.color` (a byte
  colour layer, stored sRGB-encoded) comes back gamma-shifted: G 0.098 became 0.010 and `mesh check` warned
  "vertex colour COL0 differs from vanilla". Write it after `bm.to_mesh` with
  `mesh.color_attributes["COL0"].data.foreach_set("color", values)` (or keep the whole edit in one domain).
- **Head/body seam on a bare neck.** Weld: snap the body's open neck border onto the nearest head ring vertices and
  copy their normals (else a gap). Colour: per ring vertex gain = head albedo / body albedo sampled at each side's
  UV, smoothed along the ring (~1.5 cm), clamped 0.75-1.35, painted into the body albedo fading out over ~5 cm.
  Apply it once per recipe run: a second pass on a levelled map over-corrects.
- **Donor textures carry baked clothing.** A body painted under clothes has underwear rings, tights bands, patches
  and ink strokes in D, N and ORM. Clean per region picked by face centre on the built mesh: normalized blur that
  keeps the fine grain, black top-hat for thin strokes, seam levelling across UV copies.
- **A smoothing region must cover the front of the knee, not only the back.** A calves region written
  `smooth((y+0.01)/0.03)` covers only the back hemisphere (y>0); painted kneecap patches sit on the front (y<0), so
  the front-knee bright-pixel share stays high (field: 16.6% before, 0.3% after adding a front term
  `smooth((y+0.03)/0.04)`, or `max(front, back)`). Verify per face on the built mesh (rasterize face-centre regions
  into UV, sample D), never a UV bbox: a UV box overlaps another island (a pelvic island shares the hem-line UV corner).
- **A LIGHT painted line needs a bright fill, not a black top-hat.** `line_clean` (grey_closing - lum) removes only
  DARK thin lines; a light donor-tights hem (under the seat to the outer thigh) is refilled with a gaussian bright
  fill from the surrounding skin (skin_smooth-style), keeping broad shading and grain, with the gluteal fold, the
  pelvic detail and the toes excluded (field: hem ridge contrast +3.8 -> +2.1, gluteal fold +12.9 kept).
- **Judge shape in the game's pose, in profile.** Recompute normals before judging (imported custom normals hide and
  invent creases), lower the upper arms ~35 degrees as the idle does, and render side, 3/4 and front close-ups of
  every edited region next to the previous version. A bump-dip-bump at a form's root shows only in profile with the
  arms down; a front A-pose sheet passes it.
- **Garments over a retargeted or warped body: surface-pin, do not axis-pin.** After the warp, snap each garment
  vertex to the body surface along its normal: nearest body-surface vertex, then set the normal distance to the
  target (+1.5 to 2.5 mm of wear ease; -2 to -4 mm pressed-in at crease/seat points). Axis-profile pinning (radial
  offset from a joint axis) left 2-11 mm errors on a sock junction -- inset at the rim, flare where thigh-projected
  radii met the shin, poke-through at the calf bulge; the normal-distance pin is axis-independent and read flush in
  preview (Angela 1056 donor swap, socks and a swimsuit panel seated the same way). `mesh check` seams must stay 0.
- **Donor body baked into a deeply folded pose** (hips flexed past ~120 degrees, field record 1062001). Skinned between
  pelvis and thighs, the skin of the fold collapses into a crumpled strip. Giving only the pelvic detail the pelvis
  bone's transform and sliding the skin beside it is not enough: it reads as a hanging sac with overlapping layers
  (rejected). The order that passed `mesh check` and a ray test for holes (not seen in game yet):
  (1) Before posing, close the donor's skin round the hips: merge the UV-seam twins (`bmesh.ops.remove_doubles`,
  0.03 mm; UVs sit on the face corners and survive) and fill the small holes (`holes_fill`, up to 16 sides, slot and
  UVs from the neighbour face). Unmerged twins carry slightly different weights, gape once folded, and a smoothing
  pass treats them as two surfaces (open edges in that box 146 -> 0).
  (2) Take the hip skin from a Corrective Smooth pass over the posed donor (60 iterations, factor 0.5, length-weighted,
  rest source ORCO), blended in with a soft-edged box.
  (3) Carry the pelvic mound as one rigid piece from the REST pose. Pick it by distance along the skin from the midline
  strip (shortest path over the merged edges), not by a box: at rest the closed thighs lie flat against it and a box
  takes thigh skin. Hang it from the perineum where the smoothed skin has that point, shorten it to ~0.7, bend it
  along the pelvic floor (15 degrees of lean, 60 more over its length), taper it toward the rear end, and set the
  thigh skin beside it on a wall behind its edge.
  (4) Lay the skin between the mound and the untouched skin out as a harmonic sheet: each vertex the mean of its
  neighbours on the merged graph (Jacobi, ~3000 passes), the mound and the outer skin held. Recompute its normals and
  keep it out of hidden-skin culling.
- **Never merge by a distance that chains.** Grouping vertices within 0.3 mm transitively pulled a dense centre of 69
  vertices into one point; `mesh check` reported it as coincident vertices with different jiggle weights. Merge true
  twins only (0.03 mm).
- **Match the donor's pelvic skin tone to the torso.** Its UV island can be painted darker and pinker than the body it
  joins (1032304 donor: 208,163,149 against 225,183,164) and shows as a line once uncovered. Multiply the island's
  albedo by torso median / its own blurred base tone (clamped 0.95-1.35), feathered at the island's edge, so the fine
  detail stays.
- **Regenerated maps.** `mrforge build` re-captures a `tex replace` source whose file changed on disk since it was
  recorded (warning per texture); before 1.6.1 it shipped the old copy and two releases went out with stale maps.

## Look before the owner does

During iteration the look is the response: after each model change, re-run the preview below, show the PNG, and
bake only the approved version. Baking an unreviewed change ships the mistake and forces remake churn (field
report, Angela 1056: change requests answered with baked builds).

Judge by numbers first, then by eye: a small or low-detail render hides what `measure` in the preview's JSON states
(did the region grow by what was asked, is one side larger, which slots cut through each other). When a picture and a
number disagree, render that spot closer (`--center`, `--res` up to 4096) before deciding.

The rest-pose preview hides exactly the faults that get a mod rejected. Before `package`:

- `mrforge mesh check`: seam test. Coincident vertices whose weights on a jiggle bone differ by more than 0.02 (and
  vanilla does not have the same pair) fail the check: they tear when the bone swings. Other weight seams over 0.1
  and lone open skin edges beyond vanilla's count are warnings (deleting hidden skin under tight cloth adds some).
- `mrforge mesh preview` (textured with the project's `work/textures` by default) with `--pose 35` (thighs swung
  opposite ways), `--jiggle 15` (soft-tissue bones rotated as physics would), close-ups (`--focus chest|crotch|hem|face`,
  or `--center x,y,z --size m`) of every new cut line, `--hide`/`--only` slots, and `--tex Slot=png` for a texture not
  yet registered. Every call shows front, back, side, below and three-quarter (`--views` changes that): judge all
  five. Read the contact sheet at full size (`--res 800`): ragged cloth showed at 800 px close-ups and not in the
  full-body view.
- Compare with the reference picture per item of the brief (shape, each garment, each uncovered part).
- Then `build` (runs `mesh check` before the cook; `--no-mesh-check` overrides), `validate`, `deploy`, and ask for
  the in-game look; record it with `check-load --confirm`.

## Not possible / known limits

- A material parameter the instance does not override needs `mat set --add`; some parents may not accept it.
- Vanilla leg-raise shape keys are deltas for the vanilla thigh: extreme poses can pinch on a much thicker one.
- Another installed mod that ships the same physics asset conflicts (V-CONFLICT and `conflicts --mine` name it and the
  predicted winner): higher `_<n>_P` number first, then the earlier folder name.
- In-game chest "bump", unsolved (field mod on Squirrel Girl 1032304, 0.6.0-0.6.4, 2026-12-11; accepted as-is). In
  game the chest reads as two cones/bumps attached to the body instead of round volumes. Rest-pose renders of the
  shipped blend read round from every angle and the measured profile is globe-like (radius peaks at 40-50% of the
  centroid-to-tip axis, still ~41% of max in the last bin, not a linear cone taper). Pitching the breast bone 22
  degrees down renders an elongated cone/teardrop: the Kawaii chain is two bones (`Breast_01` at the chest wall,
  `Breast_02` mid-volume), so chain bend folds the outer volume at a mid-volume joint. The authored chain was an
  outlier (Radius 8.0 vs 2.0 everywhere, Stiffness 0.03, GravityScale 0, dummy 0); retuning to the `firm` preset
  (0.2 / 2.0 / 15 deg / 0.1 / dummy 4) and the lobby springs to firm (120 / 10 / 2.0) changed nothing in game. Open
  causes, in order: (1) the load-order winner is unknown: two other installed jiggle-physics mods also ship
  `Post_1032304_Physics` and the isolation test was never run; (2) the rest form is taller than wide from the front,
  which may be the "cone" read, with physics a bystander. Next step on such a case: in-game screenshot (side, 3/4,
  lobby) plus the provider isolation test, not another sculpt or junction pass.
- Donor-swap cleft spike, unresolved (Angela 1056, donor root->thigh spacing 17 cm scaled vs Angela pelvis->thigh
  4 cm): pelvis-regime verts sink ~9-12 cm below the fold curve and a center-back strip shows in bind/live views.
  Measured: warped center-back verts sit at z 0.97-1.08 against a donor-scaled valley floor; posterior y_max at fold
  bins runs ~9 cm under the donor-scaled profile. Six-plus lift variants (panel drops, body lifts, armature hide)
  left the strip pixel-identical -- the strip is the valley-floor surface itself, seen through the splayed bind gap,
  not a subset a lift can retract. Untried next step: project the whole cleft-floor band (rest |x| < 0.5, y > -0.2,
  z 6.4-7.8 in the field session's units) onto the pure-thigh surface with centerline feathering, measuring the
  y_max profile at fold bins first. Deployed builds hid the strip in most game poses.
