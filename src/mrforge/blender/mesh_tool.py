"""Headless Blender helper for mrforge (run: blender -b --factory-startup --python mesh_tool.py -- <cmd> ...).

Commands
  import <addon_parent> <file.uemodel> <out.blend> [threshold]   import with ueformat-blender (never installed),
                                                     save (+ seam data of the fresh import)
  fbx <in.blend> <out.fbx>                           export FBX without leaf bones
  summary <in.blend> [threshold]                     print bones, material slots, vertex groups, counts (+ seam data)
  inflate <in.blend> <spec.json> [out.blend]         scale the skin around bones by their weights, save (in place)
  render <spec.json>                                 textured/posed/close-up workbench renders per spec (never saves)
  render <in.blend> <out_prefix> [focus_bone]        legacy: front + side renders (<prefix>_front.png, _side.png)
  bones <addon_parent> <file.uemodel>                raw reference-skeleton transforms, vertices moved by every morph
  normals <addon_parent> <a.uemodel> <b.uemodel>     per-corner normal deviation of b from a (degrees)
Every command prints one line `MRFORGE_JSON:{...}`.
"""
import hashlib
import json
import sys
from pathlib import Path

import bpy


def summary() -> dict:
    meshes, arms = [], []
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            me = ob.data
            me.calc_loop_triangles()
            used = {e.group for v in me.vertices for e in v.groups if e.weight > 0.0}
            meshes.append({"name": ob.name, "vertices": len(me.vertices), "triangles": len(me.loop_triangles),
                           "material_slots": [s.material.name if s.material else s.name for s in ob.material_slots],
                           "vertex_groups": [g.name for g in ob.vertex_groups],
                           "weighted_groups": [g.name for g in ob.vertex_groups if g.index in used]})
        elif ob.type == "ARMATURE":
            bones = [{"name": b.name, "parent": b.parent.name if b.parent else None} for b in ob.data.bones]
            h = hashlib.sha256(json.dumps(bones).encode()).hexdigest()
            arms.append({"name": ob.name, "bone_count": len(bones), "bones": bones, "hierarchy_sha256": h})
    return {"meshes": meshes, "armatures": arms, "vertex_colors": vertex_colors(), "morphs": moved_in_every_morph()}


MORPH_EPS = 1e-5  # metres (0.001 cm)


def moved_in_every_morph() -> dict:
    """{"targets", "moved_in_every", "min_cm", "max_cm", "slots": {slot: vertices}}: vertices with an offset in every
    shape key (mesh.py compare_morphs)."""
    import numpy as np
    out = {"targets": 0, "moved_in_every": 0, "slots": {}}
    low, high = [], []
    for ob in [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys]:
        keys = ob.data.shape_keys.key_blocks
        n = len(ob.data.vertices)
        if len(keys) < 2 or not n:
            continue
        base, co = np.empty(n * 3), np.empty(n * 3)
        least = np.full(n, np.inf)
        for kb in keys[1:]:
            kb.relative_key.data.foreach_get("co", base)
            kb.data.foreach_get("co", co)
            least = np.minimum(least, np.linalg.norm((co - base).reshape(-1, 3), axis=1))
        hit = np.nonzero(least > MORPH_EPS)[0]
        out["targets"] = max(out["targets"], len(keys) - 1)
        if not len(hit):
            continue
        out["moved_in_every"] += int(len(hit))
        low.append(float(least[hit].min()))
        high.append(float(least[hit].max()))
        names = [s.material.name if s.material else s.name for s in ob.material_slots]
        bad, per = set(hit.tolist()), {}
        for p in ob.data.polygons:
            for v in p.vertices:
                if v in bad:
                    per.setdefault(names[p.material_index] if p.material_index < len(names) else "?", set()).add(v)
        for slot, vs in sorted(per.items(), key=lambda x: -len(x[1])):
            out["slots"][slot] = out["slots"].get(slot, 0) + len(vs)
    if low:
        out["min_cm"], out["max_cm"] = round(min(low) * 100, 4), round(max(high) * 100, 4)
    return out


def moved_in_every_target(morphs) -> dict:
    """moved_in_every_morph for the MORPHTARGETS of a .uemodel (deltas in centimetres, only moved vertices listed)."""
    least = None
    for m in morphs:
        cur = {}
        for d in m.deltas:
            size = sum(float(x) ** 2 for x in d.position) ** 0.5
            if size > MORPH_EPS * 100:
                cur[int(d.vertex_index)] = size
        least = cur if least is None else {v: min(s, cur[v]) for v, s in least.items() if v in cur}
    out = {"targets": len(morphs), "moved_in_every": len(least or {})}
    if least:
        out["min_cm"], out["max_cm"] = round(min(least.values()), 4), round(max(least.values()), 4)
    return out


def vertex_colors() -> dict:
    """slot -> colour attribute -> per-channel min/max over the slot's face corners (RGBA, 0..1).

    The game's toon shaders read COL0 per vertex (outline width/colour among others): geometry joined from another mesh
    keeps that mesh's values, and a hand or foot then draws a black outline the rest of the slot does not have."""
    import numpy as np
    out = {}
    for ob in [o for o in bpy.data.objects if o.type == "MESH"]:
        me = ob.data
        names = [s.material.name if s.material else s.name for s in ob.material_slots]
        npoly, nloop = len(me.polygons), len(me.loops)
        if not nloop:
            continue
        mat = np.empty(npoly, dtype=np.int64)
        me.polygons.foreach_get("material_index", mat)
        total = np.empty(npoly, dtype=np.int64)
        me.polygons.foreach_get("loop_total", total)
        loop_slot = np.repeat(mat, total)
        lv = np.empty(nloop, dtype=np.int64)
        me.loops.foreach_get("vertex_index", lv)
        for attr in me.color_attributes:
            raw = np.empty(len(attr.data) * 4, dtype=np.float64)
            attr.data.foreach_get("color", raw)
            raw = raw.reshape(-1, 4)
            per_loop = raw if attr.domain == "CORNER" else raw[lv]
            for s in np.unique(loop_slot).tolist():
                v = per_loop[loop_slot == s]
                name = names[s] if 0 <= s < len(names) else str(s)
                out.setdefault(name, {})[attr.name] = {"min": [round(x, 4) for x in v.min(0).tolist()],
                                                       "max": [round(x, 4) for x in v.max(0).tolist()]}
    return out


def seam_data(threshold: float) -> dict:
    """Coincident vertices with different bone weights and lone open skin edges, for seam.evaluate (mesh check).

    Every mesh object is read on its own (vertex indices are per object); positions are world space, metres."""
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import seam
    out = {"version": seam.VERSION, "tolerance": seam.TOL, "threshold": threshold, "vertices": 0,
           "coincident_groups": 0, "mismatches": [], "lone_skin_edges": []}
    for ob in [o for o in bpy.data.objects if o.type == "MESH"]:
        me = ob.data
        n = len(me.vertices)
        co = np.empty(n * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        m = np.array(ob.matrix_world)
        pts = (co.reshape(n, 3) @ m[:3, :3].T + m[:3, 3]).tolist()
        gn = {g.index: g.name for g in ob.vertex_groups}
        weights = [{gn[e.group]: e.weight for e in v.groups if e.weight > seam.WEIGHT_MIN and e.group in gn}
                   for v in me.vertices]
        names = [s.material.name if s.material else s.name for s in ob.material_slots]
        npoly, nloop = len(me.polygons), len(me.loops)
        mat = np.empty(npoly, dtype=np.int64)
        me.polygons.foreach_get("material_index", mat)
        total = np.empty(npoly, dtype=np.int64)
        me.polygons.foreach_get("loop_total", total)
        lv = np.empty(nloop, dtype=np.int64)
        me.loops.foreach_get("vertex_index", lv)
        le = np.empty(nloop, dtype=np.int64)
        me.loops.foreach_get("edge_index", le)
        loop_poly = np.repeat(np.arange(npoly), total)
        slot_sets = [set() for _ in range(n)]
        for v, s in set(zip(lv.tolist(), mat[loop_poly].tolist())):
            slot_sets[v].add(names[s] if 0 <= s < len(names) else str(s))
        groups = seam.coincident_groups(pts)
        out["vertices"] += n
        out["coincident_groups"] += len(groups)
        out["mismatches"] += seam.mismatches(groups, weights, slot_sets, pts, threshold)
        # open edges: used by exactly one face corner
        uses = np.bincount(le, minlength=len(me.edges))
        open_e = np.nonzero(uses == 1)[0]
        face_of = np.zeros(len(me.edges), dtype=np.int64)
        face_of[le] = loop_poly
        ev = np.empty(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", ev)
        ev = ev.reshape(-1, 2)
        partnered = {i for g in groups for i in g}
        edges = [(int(ev[e, 0]), int(ev[e, 1]), int(mat[face_of[e]])) for e in open_e]
        out["lone_skin_edges"] += seam.lone_edges(edges, partnered, weights, pts, names)
    return out


def inflate(spec: dict) -> dict:
    """Push vertices away from (factor > 1) or toward (< 1) each listed bone's head, scaled by how much the vertex
    follows that bone or its children. Bones, weights and material slots stay as they are; shape keys get the same
    offset so their deltas are kept."""
    import numpy as np
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if len(arms) != 1:
        raise SystemExit(f"expected one armature, found {len(arms)}")
    arm = arms[0]
    missing = [item["bone"] for item in spec["bones"] if arm.data.bones.get(item["bone"]) is None]
    if missing:
        raise SystemExit(f"bones not in the armature: {missing}")
    report = []
    for ob in [o for o in bpy.data.objects if o.type == "MESH"]:
        me = ob.data
        n = len(me.vertices)
        to_obj = ob.matrix_world.inverted() @ arm.matrix_world
        sets = []
        for item in spec["bones"]:
            bone = arm.data.bones[item["bone"]]
            names = {bone.name} | ({c.name for c in bone.children_recursive} if spec.get("children", True) else set())
            groups = {g.index for g in ob.vertex_groups if g.name in names}
            if groups:
                c = to_obj @ bone.head_local
                sets.append((groups, np.array((c.x, c.y, c.z)), float(item.get("factor", spec.get("factor", 1.2))) - 1.0))
        co = np.empty(n * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(n, 3).astype(np.float64)
        offsets = np.zeros((n, 3))
        if sets:
            # Vertex group weights have no bulk accessor: one pass collects the (vertex, group, weight) entries of
            # the groups that matter, the per-bone sums are then vectorised.
            wanted = set().union(*(g for g, _, _ in sets))
            vi, gi, wi = [], [], []
            for v in me.vertices:
                for e in v.groups:
                    if e.group in wanted:
                        vi.append(v.index)
                        gi.append(e.group)
                        wi.append(e.weight)
            vi, gi, wi = np.array(vi, dtype=np.int64), np.array(gi, dtype=np.int64), np.array(wi, dtype=np.float64)
            for groups, center, f in sets:
                sel = np.isin(gi, list(groups))
                w = np.zeros(n)
                np.add.at(w, vi[sel], wi[sel])
                w = np.minimum(w, 1.0)
                w[w <= 0.0] = 0.0
                offsets += (co - center) * (f * w)[:, None]
        length = np.sqrt((offsets * offsets).sum(axis=1))
        moved = int(np.count_nonzero(length))
        if moved:
            new = (co + offsets).astype(np.float32).ravel()
            me.vertices.foreach_set("co", new)
            off32 = offsets.astype(np.float32).ravel()
            for kb in (me.shape_keys.key_blocks if me.shape_keys else []):
                kco = np.empty(n * 3, dtype=np.float32)
                kb.data.foreach_get("co", kco)
                kb.data.foreach_set("co", kco + off32)
        me.update()
        report.append({"mesh": ob.name, "moved_vertices": moved, "max_offset": round(float(length.max()) if n else 0.0, 4)})
    return {"inflate": report}


# Camera directions (from the target toward the camera). The character faces -Y (Unreal forward imported by UEFormat),
# her left is +X: front looks from -Y, side from +X.
VIEW_DIRS = {"front": (0, -1, 0), "back": (0, 1, 0), "side": (1, 0, 0), "below": (0, 0.001, -1),
             "q34": (0.7, -0.7, 0.1), "backlow": (0, 0.75, -0.65), "backq": (0.6, 0.75, -0.1),
             "frontlow": (0, -0.75, -0.65), "top": (0, -0.001, 1)}


def _side_sign(name: str) -> int:
    n = name.lower()
    return -1 if n.startswith("r_") or n.endswith("_r") or "_r_" in n else 1


def _look_materials(ob, tex: dict) -> dict:
    """Preview-only materials (in memory, never saved): the slot's texture when one is given, else a distinct flat
    colour per slot. Slot names are kept."""
    import colorsys
    used = {}
    for si, slot in enumerate(ob.material_slots):
        m = slot.material
        if m is None:
            continue
        name = m.name
        img = tex.get(name) or tex.get(name.split(".")[0])
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
        nt.links.new(bsdf.outputs[0], out.inputs[0])
        m.diffuse_color = (*colorsys.hsv_to_rgb((si * 0.137) % 1.0, 0.35, 0.8), 1.0)
        if img:
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(img, check_existing=True)
            node.image.alpha_mode = "NONE"  # game diffuse alpha holds masks, not opacity: it would see-through the slot
            nt.links.new(node.outputs[0], bsdf.inputs[0])
            nt.nodes.active = node
            used[name] = img
    return used


def _drop_slots(ob, only: list, hide: list) -> int:
    """Delete the faces of hidden slots (substring match; --only keeps just the matching slots). In memory only."""
    import bmesh
    names = [s.material.name if s.material else s.name for s in ob.material_slots]
    idx = {i for i, n in enumerate(names) if any(h in n for h in hide)}
    if only:
        idx |= {i for i, n in enumerate(names) if not any(o in n for o in only)}
    if not idx:
        return 0
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    faces = [f for f in bm.faces if f.material_index in idx]
    bmesh.ops.delete(bm, geom=faces, context="FACES")
    bm.to_mesh(ob.data)
    bm.free()
    return len(faces)


def _pose(spec: dict, arm, meshes) -> list[str]:
    """Pose and jiggle of a look spec through the armature, in memory; returns the bones it turned."""
    import math
    from mathutils import Euler
    posed = []
    if not arm:
        return posed
    for ob in meshes:
        if not any(md.type == "ARMATURE" for md in ob.modifiers):
            ob.modifiers.new("mrf_arm", "ARMATURE").object = arm
    # Thigh swing: one leg forward, the other back, about the bone's local Z (UE mannequin flexion axis).
    for name in spec.get("pose", {}).get("bones", []):
        pb = arm.pose.bones.get(name)
        if pb:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((0, 0, math.radians(spec["pose"]["deg"]) * _side_sign(name)), "XYZ")
            posed.append(name)
    # Soft tissue swung as a physics chain would at its limit angle (children follow their root).
    for name in spec.get("jiggle", {}).get("bones", []):
        pb = arm.pose.bones.get(name)
        if pb:
            d = math.radians(spec["jiggle"]["deg"])
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((d, 0, d * 0.6 * _side_sign(name)), "XYZ")
            posed.append(name)
    return posed


REGION_WEIGHT = 0.25    # a vertex belongs to a soft region from this summed weight on its bones


def shape(meshes, regions: dict) -> dict:
    """The posed model in numbers (centimetres): bounds, size of every soft region with the larger left/right
    difference, and how many triangle pairs of two different slots cut through each other (clipping)."""
    import numpy as np
    from mathutils.bvhtree import BVHTree

    def size(p):
        return [round(float(x), 2) for x in p.max(0) - p.min(0)]
    dg = bpy.context.evaluated_depsgraph_get()
    points, soft, slots = [], {r: [] for r in regions}, {}
    for ob in meshes:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        co = np.array([tuple(ob.matrix_world @ v.co) for v in me.vertices]).reshape(-1, 3) * 100.0
        if len(co):
            points.append(co)
            group_region = {g.index: r for g in ob.vertex_groups for r, bones in regions.items() if g.name in bones}
            weight = {r: np.zeros(len(co)) for r in regions}
            for v in ob.data.vertices:
                for e in v.groups:
                    if e.group in group_region:
                        weight[group_region[e.group]][v.index] += e.weight
            for r, w in weight.items():
                soft[r].append(co[w >= REGION_WEIGHT])
            for t in me.loop_triangles:
                slot = ob.material_slots[t.material_index] if t.material_index < len(ob.material_slots) else None
                name = (slot.material.name if slot.material else slot.name) if slot else ob.name
                verts, tris = slots.setdefault(name, ([], []))
                base = len(verts)
                verts.extend(tuple(co[i]) for i in t.vertices)
                tris.append((base, base + 1, base + 2))
        ev.to_mesh_clear()
    out = {"size_cm": size(np.concatenate(points)) if points else None, "regions": {}, "clipping": {}}
    for r, parts in soft.items():
        p = np.concatenate(parts) if parts else np.empty((0, 3))
        if not len(p):
            continue
        row = {"size_cm": size(p), "front_cm": round(float(-p[:, 1].min()), 2), "back_cm": round(float(p[:, 1].max()), 2)}
        left, right = p[p[:, 0] > 0], p[p[:, 0] < 0] * (-1, 1, 1)
        if len(left) and len(right):
            a, b = (np.concatenate([s.max(0), s.min(0)]) for s in (left, right))
            row["left_right_cm"] = round(float(np.abs(a - b).max()), 2)
        out["regions"][r] = row
    trees = {n: BVHTree.FromPolygons(v, t, all_triangles=True) for n, (v, t) in slots.items()}
    names = sorted(trees)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            hits = len(trees[a].overlap(trees[b]))
            if hits:
                out["clipping"][f"{a} | {b}"] = hits
    return out


def measure(spec: dict) -> dict:
    """shape() of each job's .blend in the spec's pose, without rendering; nothing is saved."""
    out = []
    for job in spec["jobs"]:
        bpy.ops.wm.open_mainfile(filepath=job["blend"])
        arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        _pose(spec, arm, meshes)
        bpy.context.view_layer.update()
        out.append(shape(meshes, spec.get("regions", {})))
    return {"shapes": out}


def render_look(spec: dict) -> dict:
    """Renders per spec job: open the .blend, textures, hidden slots, pose and jiggle through the armature, camera on
    a centre (bone-derived focus, explicit centre, or the posed body's bounds); never saves the .blend."""
    from mathutils import Vector
    out = []
    for job in spec["jobs"]:
        bpy.ops.wm.open_mainfile(filepath=job["blend"])
        arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        textures, dropped = {}, 0
        for ob in meshes:
            textures.update(_look_materials(ob, job.get("tex", {})))
            dropped += _drop_slots(ob, spec.get("only", []), spec.get("hide", []))
        posed = _pose(spec, arm, meshes)
        bpy.context.view_layer.update()
        numbers = shape(meshes, spec.get("regions", {}))
        dg = bpy.context.evaluated_depsgraph_get()
        f = spec.get("focus")
        size = spec.get("size")
        if spec.get("center"):
            center = Vector(spec["center"])
        elif f and arm:
            def mean_head(names):
                hs = [arm.matrix_world @ arm.pose.bones[n].head for n in names if n in arm.pose.bones]
                return sum(hs, Vector()) / len(hs) if hs else None
            center = mean_head(f["from"])
            to = mean_head(f.get("to") or [])
            if to is not None:
                center = center + (to - center) * f.get("t", 0.0)
            center = center + Vector((0, 0, f.get("dz", 0.0)))
            size = size or f.get("size", 0.6)
        else:
            pts = []
            for ob in meshes:
                ev = ob.evaluated_get(dg)
                pts += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
            lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            center = (lo + hi) / 2
            size = size or max(hi - lo) * 1.05
        sc = bpy.context.scene
        for o in list(bpy.data.objects):
            if o.type not in ("MESH", "ARMATURE"):
                bpy.data.objects.remove(o)
        cam = bpy.data.cameras.new("mrf_cam")
        cam.type, cam.ortho_scale = "ORTHO", size
        cam.clip_start, cam.clip_end = 0.01, 50
        co = bpy.data.objects.new("mrf_cam", cam)
        sc.collection.objects.link(co)
        sc.camera = co
        sc.render.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading
        sh.light = "STUDIO"
        sh.color_type = "TEXTURE" if spec.get("textured", True) else "SINGLE"
        sh.show_cavity = True
        sh.cavity_type = "BOTH"
        sh.show_backface_culling = False
        sc.render.resolution_x = sc.render.resolution_y = int(spec.get("res", 512))
        sc.render.film_transparent = False
        sc.world = sc.world or bpy.data.worlds.new("mrf_world")
        sc.world.color = (0.22, 0.22, 0.24)  # mid grey: dark hair and black stockings stay readable
        files = {}
        for view in spec["views"]:
            d = Vector(VIEW_DIRS[view]).normalized()
            co.location = center + d * 5
            co.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = f"{job['prefix']}_{view}.png"
            bpy.ops.render.render(write_still=True)
            files[view] = sc.render.filepath
        out.append({"blend": job["blend"], "renders": files, "center": [round(x, 4) for x in center],
                    "size": round(size, 4), "posed_bones": posed, "textures": textures, "hidden_faces": dropped, "shape": numbers})
    return {"looks": out}


def add_missing_slots(ob, arm, names: list) -> list:
    """Give the mesh every game slot: slots used only by lower LODs are missing from a LOD0 import.

    The FBX needs the game's full slot list in order, and Unreal drops a slot that has no faces, so each missing
    slot gets one ~0.5 mm triangle duplicated from the face nearest the torso (it keeps that face's weights and UVs)
    and moved 1 cm inside the body. Field-proven on SK_1020_1020800 (slot MI_1020800_LOD2_MAT, 2026-12-02)."""
    import bmesh
    me = ob.data
    have = [sl.material.name if sl.material else sl.name for sl in ob.material_slots]
    pos, j = [], 0
    for i, n in enumerate(names):
        if j < len(have) and have[j] == n:
            pos.append(i)
            j += 1
    if j != len(have):
        pos = list(range(len(have)))  # names differ (material names, not slot names): LOD-only slots come last
    missing = [i for i in range(len(names)) if i not in pos]
    mats = [None] * len(names)
    for k, i in enumerate(pos):
        mats[i] = ob.material_slots[k].material or bpy.data.materials.new(name=f"__mrf_slot_{i}")
    for i in missing:
        mats[i] = bpy.data.materials.new(name=f"__mrf_lod_slot_{i}")
    index = [pos[p.material_index] if p.material_index < len(pos) else pos[-1] for p in me.polygons]
    me.materials.clear()
    for m in mats:
        me.materials.append(m)
    for p, i in zip(me.polygons, index):
        p.material_index = i
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    verts = [v.co for v in bm.verts]
    centre = sum(verts, verts[0] * 0) / max(1, len(verts))
    if arm and "spine_03" in arm.data.bones:
        centre = ob.matrix_world.inverted() @ (arm.matrix_world @ arm.data.bones["spine_03"].head_local)
    src = min(bm.faces, key=lambda f: (f.calc_center_median() - centre).length)
    shapes = list(bm.verts.layers.shape.values())
    for i in missing:
        dup = bmesh.ops.duplicate(bm, geom=[src])
        face = next(g for g in dup["geom"] if isinstance(g, bmesh.types.BMFace))
        c, n = face.calc_center_median(), face.normal.copy()
        for v in face.verts:
            d = v.co - c
            v.co = c + (d.normalized() * 0.00025 if d.length > 0 else d) - n * 0.01
            for layer in shapes:
                v[layer] = v.co.copy()  # zero morph delta on the hidden triangle
        face.material_index = i
    bm.to_mesh(me)
    bm.free()
    me.update()
    return [names[i] for i in missing]


def to_centimetres() -> None:
    """Make the scene natively centimetres with no object scale, so the FBX needs no unit conversion at all.

    Unreal drops the FBX armature node and keeps its scale on the root bone: exporting metres with the default
    options gave the cooked mesh a root bone scale of 100, and the game shrank every vertex onto its bone (seen in
    game 2026-11-25). Putting the conversion into the file's unit factor instead (FBX_SCALE_ALL) left every bone
    translation 100x too small. Here the x100 lives in the data itself and the unit factor is 1."""
    from mathutils import Matrix
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    scale = Matrix.Scale(100.0, 4)
    for ob in meshes:
        world = ob.matrix_world.copy()
        ob.parent = None
        ob.matrix_world = world
    for ob in arms + meshes:
        ob.matrix_world = scale @ ob.matrix_world
    bpy.ops.object.select_all(action="DESELECT")
    for ob in arms + meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = (arms or meshes)[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for ob in meshes:
        if arms:
            ob.parent = arms[0]
            ob.matrix_parent_inverse = arms[0].matrix_world.inverted()
    bpy.context.scene.unit_settings.scale_length = 0.01


def main(argv):
    cmd = argv[0]
    if cmd == "import":
        addon_parent, src, out = argv[1], Path(argv[2]), argv[3]
        bpy.ops.wm.read_factory_settings(use_empty=True)  # empty scene: no default cube in the summary
        sys.path.insert(0, addon_parent)
        import io_scene_ueformat
        io_scene_ueformat.register()
        # Sockets would come in as extra bones (some without a parent), so the armature would no longer equal the
        # mesh's reference skeleton and Unreal refuses multiple roots. The game keeps its sockets on its side.
        bpy.context.scene.uf_settings.import_sockets = False
        bpy.context.scene.uf_settings.import_virtual_bones = False
        r = bpy.ops.uf.import_uemodel(files=[{"name": src.name}], directory=str(src.parent))
        if "FINISHED" not in r or not any(o.type == "MESH" for o in bpy.data.objects):
            raise SystemExit(f"UEFormat import of {src.name} returned {sorted(r)} and created no mesh object; "
                             "nothing was saved")
        bpy.ops.wm.save_as_mainfile(filepath=out)
        res = {"result": list(r), **summary()}
        if len(argv) > 4:  # seam baseline of the fresh import (mesh check compares edits with it)
            res["seams"] = seam_data(float(argv[4]))
    elif cmd == "fbx":
        bpy.ops.wm.open_mainfile(filepath=argv[1])
        added = []
        arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        if len(arms) == 1:
            # Unreal's FBX importer drops an armature object named "Armature"; any other name becomes an extra root
            # bone and the hierarchy no longer matches the game's skeleton.
            arms[0].name = "Armature"
        if len(argv) > 3:
            # One unique material per slot, named exactly like the game's slot. Blender names materials after the
            # material asset, so two slots sharing one material would merge into a single FBX material.
            names = json.load(open(argv[3], encoding="utf-8"))
            meshes = [o for o in bpy.data.objects if o.type == "MESH"]
            if len(meshes) != 1:
                raise SystemExit(f"expected one mesh object, found {len(meshes)}")
            ob = meshes[0]
            added = add_missing_slots(ob, arms[0] if arms else None, names) if len(ob.material_slots) < len(names) else []
            if len(ob.material_slots) != len(names):
                raise SystemExit(f"mesh has {len(ob.material_slots)} slots, game has {len(names)}")
            old = {sl.material for sl in ob.material_slots if sl.material}
            fresh = []
            for i, sl in enumerate(ob.material_slots):
                m = bpy.data.materials.new(name=f"__mrf_slot_{i}")
                sl.material = m
                fresh.append(m)
            for m in old:
                if m.users == 0:
                    bpy.data.materials.remove(m)
            for m, name in zip(fresh, names):
                m.name = name
            got = [sl.material.name for sl in ob.material_slots]
            if got != names:
                raise SystemExit(f"slot names did not apply: {got}")
        to_centimetres()
        bpy.ops.export_scene.fbx(filepath=argv[2], add_leaf_bones=False, use_selection=False,
                                 object_types={"ARMATURE", "MESH"}, mesh_smooth_type="FACE")
        res = {"fbx": argv[2], **summary(), "added_slots": added if len(argv) > 3 else []}
    elif cmd == "inflate":
        bpy.ops.wm.open_mainfile(filepath=argv[1])
        res = inflate(json.load(open(argv[2], encoding="utf-8")))
        bpy.ops.wm.save_as_mainfile(filepath=argv[3] if len(argv) > 3 else argv[1])
        res.update(summary())
    elif cmd == "render":
        if argv[1].lower().endswith(".json"):
            res = render_look(json.load(open(argv[1], encoding="utf-8")))
        else:  # legacy form: render <in.blend> <out_prefix> [focus_bone]
            spec = {"jobs": [{"blend": argv[1], "prefix": argv[2]}], "views": ["front", "side"], "textured": False}
            if len(argv) > 3:
                spec["focus"] = {"from": [argv[3]], "size": 0.6}
            res = render_look(spec)
    elif cmd == "measure":
        res = measure(json.load(open(argv[1], encoding="utf-8")))
    elif cmd == "bones":
        sys.path.insert(0, argv[1])
        from io_scene_ueformat.importer.archive.reader import FArchiveReader
        from io_scene_ueformat.importer.import_context import parse_header, parse_body
        with open(argv[2], "rb") as f:
            header, body = parse_header(FArchiveReader(f.read()))
        model = parse_body(header, body)
        res = {"bones": [{"name": b.name, "parent": int(b.parent_index), "position": [float(x) for x in b.position],
                          "rotation": [float(x) for x in b.rotation], "scale": [float(x) for x in b.scale]}
                         for b in model.skeleton.bones],
               "morphs": moved_in_every_target(model.lods[0].morphs) if model.lods else {}}
    elif cmd == "normals":
        import math
        from mathutils import kdtree
        sys.path.insert(0, argv[1])
        import io_scene_ueformat
        io_scene_ueformat.register()

        def corners(path):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            st = bpy.context.scene.uf_settings
            st.import_sockets = False
            st.import_virtual_bones = False
            src = Path(path)
            bpy.ops.uf.import_uemodel(files=[{"name": src.name}], directory=str(src.parent))
            me = next(o for o in bpy.data.objects if o.type == "MESH").data
            return [(me.vertices[lp.vertex_index].co.copy(), lp.normal.copy()) for lp in me.loops]
        a, b = corners(argv[2]), corners(argv[3])
        tree = kdtree.KDTree(len(b))
        for i, (co, _) in enumerate(b):
            tree.insert(co, i)
        tree.balance()
        angles = []
        for co, n in a[::7]:  # a sample is enough to see recomputed normals (they differ over whole regions)
            # angle() raises on a zero-length normal; such a corner (degenerate, zero-area face) shades nothing: 0 deg
            near = [b[j][1].angle(n, 0.0) for _, j, d in tree.find_n(co, 6) if d < 0.0005]
            if near:
                angles.append(math.degrees(min(near)))
        angles.sort()
        sampled = len(a[::7])
        res = {"samples": len(angles), "sampled": sampled,
               "coverage": round(len(angles) / sampled, 4) if sampled else 0.0,
               "median": round(angles[len(angles) // 2], 3) if angles else None,
               "p95": round(angles[int(len(angles) * 0.95)], 3) if angles else None,
               "over_20": sum(1 for x in angles if x > 20)}
    elif cmd == "summary":
        bpy.ops.wm.open_mainfile(filepath=argv[1])
        res = summary()
        if len(argv) > 2:
            res["seams"] = seam_data(float(argv[2]))
    else:
        raise SystemExit(f"unknown command {cmd}")
    print("MRFORGE_JSON:" + json.dumps(res))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
