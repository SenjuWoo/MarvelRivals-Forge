"""Headless Blender helper for mrforge (run: blender -b --factory-startup --python mesh_tool.py -- <cmd> ...).

Commands
  import <addon_parent> <file.uemodel> <out.blend>   import with ueformat-blender (never installed), save
  fbx <in.blend> <out.fbx>                           export FBX without leaf bones
  summary <in.blend>                                 print bones, material slots, vertex groups, counts
  inflate <in.blend> <spec.json> [out.blend]         scale the skin around bones by their weights, save (in place)
  render <in.blend> <out_prefix> [focus_bone]        front + side workbench renders (<prefix>_front.png, _side.png)
  bones <addon_parent> <file.uemodel>                raw reference-skeleton transforms (position, rotation, scale)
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
    return {"meshes": meshes, "armatures": arms}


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


def render(prefix: str, focus: str | None) -> dict:
    import math
    from mathutils import Vector
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if focus and focus in arm.data.bones:
        center = arm.matrix_world @ arm.data.bones[focus].head_local
        scale = 0.6
    else:
        pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        center, scale = (lo + hi) / 2, max(hi - lo) * 1.05
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.type not in ("MESH", "ARMATURE"):
            bpy.data.objects.remove(o)
    cam = bpy.data.cameras.new("mrf_cam")
    cam.type, cam.ortho_scale = "ORTHO", scale
    co = bpy.data.objects.new("mrf_cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "SINGLE"
    sc.render.resolution_x = sc.render.resolution_y = 512
    out = {}
    # The character faces -Y (Unreal forward imported by UEFormat): front camera on -Y, side camera on +X.
    for view, off, rot in (("front", Vector((0, -3, 0)), (math.radians(90), 0, 0)),
                           ("side", Vector((3, 0, 0)), (math.radians(90), 0, math.radians(90)))):
        co.location = center + off
        co.rotation_euler = rot
        sc.render.filepath = f"{prefix}_{view}.png"
        bpy.ops.render.render(write_still=True)
        out[view] = sc.render.filepath
    return {"renders": out}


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
        bpy.ops.wm.open_mainfile(filepath=argv[1])
        res = render(argv[2], argv[3] if len(argv) > 3 else None)
    elif cmd == "bones":
        sys.path.insert(0, argv[1])
        from io_scene_ueformat.importer.archive.reader import FArchiveReader
        from io_scene_ueformat.importer.import_context import parse_header, parse_body
        with open(argv[2], "rb") as f:
            header, body = parse_header(FArchiveReader(f.read()))
        model = parse_body(header, body)
        res = {"bones": [{"name": b.name, "parent": int(b.parent_index), "position": [float(x) for x in b.position],
                          "rotation": [float(x) for x in b.rotation], "scale": [float(x) for x in b.scale]}
                         for b in model.skeleton.bones]}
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
        res = {"samples": len(angles), "median": round(angles[len(angles) // 2], 3) if angles else None,
               "p95": round(angles[int(len(angles) * 0.95)], 3) if angles else None,
               "over_20": sum(1 for x in angles if x > 20)}
    elif cmd == "summary":
        bpy.ops.wm.open_mainfile(filepath=argv[1])
        res = summary()
    else:
        raise SystemExit(f"unknown command {cmd}")
    print("MRFORGE_JSON:" + json.dumps(res))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
