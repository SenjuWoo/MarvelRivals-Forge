"""Mesh route: MCP client against a fake server, vanilla view cleanup, export copying, vanilla comparison."""
import json
import os
from pathlib import Path

from helpers import SHIMS, SKIN, ForgeCase

from mrforge.util import ForgeError


def _summary(slots, bones, groups=None):
    bl = [{"name": b, "parent": p} for b, p in bones]
    import hashlib
    return {"meshes": [{"name": "m", "vertices": 10, "triangles": 5, "material_slots": slots,
                        "vertex_groups": groups if groups is not None else [b for b, _ in bones]}],
            "armatures": [{"name": "a", "bone_count": len(bl), "bones": bl,
                           "hierarchy_sha256": hashlib.sha256(json.dumps(bl).encode()).hexdigest()}]}


class MeshExport(ForgeCase):
    def setUp(self):
        super().setUp()
        self.ready()
        os.environ["MRFORGE_SHIM_FMODEL_MCP"] = str(SHIMS / "fake_mcp.py")
        (self.paks / "pakchunkCharacter-Windows.utoc").write_bytes(b"u")
        (self.paks / "pakchunkCharacter-Windows.ucas").write_bytes(b"c")
        from mrforge.home import home
        from mrforge.util import save_json
        save_json(home() / "keys.json", {"mainKey": "0xKEY"})
        code, d = self.cli("new", "Mesh", "--skin", SKIN, "--kind", "mesh", "--out", str(self.tmp / "m"))
        self.root = Path(d["data"]["project"])

    def test_export_copies_and_cleans_view(self):
        code, d = self.cli("mesh", "export", "--lobby", "--project", str(self.root))
        self.assertEqual(code, 0, d)
        self.assertEqual(len(d["data"]["meshes"]), 2)
        um = self.root / "work" / "mesh" / "vanilla" / d["data"]["meshes"][0]["uemodel"]
        self.assertEqual(um.read_bytes(), b"UEMODEL")
        from mrforge.mesh import leftover_views
        self.assertEqual(leftover_views(self.game), [])

    def test_non_vanilla_archive_refused(self):
        os.environ["FAKE_MCP_ARCHIVE"] = "SomeMod_9999999_P.utoc"
        try:
            code, d = self.cli("mesh", "export", "--project", str(self.root))
        finally:
            os.environ.pop("FAKE_MCP_ARCHIVE")
        self.assertEqual(d["errors"][0]["code"], "VANILLA_VIEW_LEAK")
        from mrforge.mesh import leftover_views
        self.assertEqual(leftover_views(self.game), [])

    def test_from_mod_usage(self):
        code, d = self.cli("mesh", "export", "--from-mod", str(self.tmp), "--lobby", "--project", str(self.root))
        self.assertEqual(code, 2, d)
        code, d = self.cli("mesh", "export", "--from-mod", str(self.tmp / "missing"), "--project", str(self.root))
        self.assertEqual(code, 2, d)
        self.assertFalse((self.root / "work" / "example").exists())

    def test_missing_key(self):
        from mrforge.home import home
        (home() / "keys.json").unlink()
        code, d = self.cli("mesh", "export", "--project", str(self.root))
        self.assertEqual(d["errors"][0]["code"], "AES_KEY_MISSING")


class MeshCompare(ForgeCase):
    with_game = False

    def test_compare(self):
        from mrforge.mesh import compare
        bones = [("root", None), ("pelvis", "root"), ("spine", "pelvis")]
        v = _summary(["MI_A", "MI_B"], bones)
        self.assertEqual(compare(v, _summary(["MI_A", "MI_B"], bones)), [])
        self.assertTrue(compare(v, _summary(["MI_B", "MI_A"], bones)))  # order matters
        self.assertTrue(compare(v, _summary(["MI_A", "MI_B"], [("root", None), ("pelvis", "root"), ("spine", "root")])))
        self.assertTrue(compare(v, _summary(["MI_A", "MI_B"], bones, groups=["root", "Cube"])))


class BindPose(ForgeCase):
    """V-MESH bind pose: a cooked mesh whose bone transforms differ from vanilla deforms in game even when bone
    names, order, slots and weights match (found 2026-11-25: root bone scale 100 from FBX unit conversion)."""
    with_game = False

    def _bones(self, root_scale=1.0):
        return [{"name": "root", "parent": -1, "position": [0, 0, 0], "rotation": [0, 0, 0, 1], "scale": [root_scale] * 3},
                {"name": "pelvis", "parent": 0, "position": [0, -0.67, 107.5], "rotation": [0.0013, 0.7071, -0.0013, -0.7071],
                 "scale": [1, 1, 1]}]

    def test_root_scale_detected(self):
        from mrforge.mesh import compare_bind
        self.assertEqual(compare_bind(self._bones(), self._bones()), [])
        probs = compare_bind(self._bones(), self._bones(100.0))
        self.assertTrue(probs and "root" in probs[0] and "scale" in probs[0], probs)

    def test_sign_flipped_quaternion_is_equal(self):
        from mrforge.mesh import compare_bind
        b = self._bones()
        b[1]["rotation"] = [-x for x in b[1]["rotation"]]
        self.assertEqual(compare_bind(self._bones(), b), [])

    def test_moved_bone_detected(self):
        from mrforge.mesh import compare_bind
        b = self._bones()
        b[1]["position"] = [0, -0.67, 110.0]
        self.assertIn("pelvis", compare_bind(self._bones(), b)[0])


class Normals(ForgeCase):
    with_game = False

    def test_threshold(self):
        from mrforge.mesh import normals_problem
        self.assertEqual(normals_problem({"p95": 0.61}), [])
        self.assertTrue(normals_problem({"p95": 13.47}))
        self.assertTrue(normals_problem({"p95": None}))
        # replaced topology: almost no vanilla corners match, comparison is meaningless and skipped
        self.assertEqual(normals_problem({"p95": 121.9, "coverage": 0.03}), [])
        self.assertTrue(normals_problem({"p95": 121.9, "coverage": 0.9}))
        # nothing sampled at all is not a replaced topology: it stays a problem, and 25% itself still runs
        self.assertTrue(normals_problem({"p95": None, "coverage": 0.0, "sampled": 0}))
        self.assertTrue(normals_problem({"p95": 121.9, "coverage": 0.25, "sampled": 100}))


class Seams(ForgeCase):
    """Seam test (lesson 2026-12-04): coincident vertices whose weights differ tear when the bones move apart."""
    with_game = False
    SOFT = {"L_Breast_01_Jnt": "chest", "L_Breast_02_Jnt": "chest"}

    def test_groups_chain_within_tolerance_across_cells(self):
        from mrforge.blender.seam import TOL, coincident_groups
        e = TOL * 0.4
        # 0.0 and e straddle a grid cell boundary only if the grid is naive; 2e chains through e; 1.0 is far away
        pts = [(-e / 2, 0, 0), (e / 2, 0, 0), (e * 1.4, 0, 0), (1.0, 0, 0), (0, 0, TOL * 3)]
        self.assertEqual(sorted(sorted(g) for g in coincident_groups(pts)), [[0, 1, 2]])

    def _rec(self, wa, wb, slots=("MI_Body",), pos=(0, 0, 1.3)):
        from mrforge.blender.seam import mismatches
        return mismatches([[0, 1]], [wa, wb], [set(slots), set(slots)], [pos, pos])

    def test_soft_bone_threshold_is_stricter(self):
        from mrforge.blender.seam import evaluate
        soft_small = self._rec({"L_Breast_01_Jnt": 0.50, "spine_05": 0.50}, {"L_Breast_01_Jnt": 0.46, "spine_05": 0.54})
        other_small = self._rec({"spine_05": 0.50, "neck_01": 0.50}, {"spine_05": 0.46, "neck_01": 0.54})
        other_big = self._rec({"spine_05": 0.70, "neck_01": 0.30}, {"spine_05": 0.50, "neck_01": 0.50})
        ev = evaluate({"mismatches": soft_small + other_small + other_big}, {"mismatches": []}, self.SOFT)
        self.assertEqual(len(ev["problems"]), 1, ev)
        self.assertIn("chest", ev["problems"][0])
        self.assertEqual(ev["report"]["mismatches"]["new"], 2)  # the 0.04 non-soft difference does not count
        self.assertEqual(ev["report"]["worst"][0]["region"], "chest")  # soft-tissue mismatches rank first

    def test_three_vertex_group_keeps_every_pairs_soft_difference(self):
        from mrforge.blender.seam import evaluate, mismatches
        skin_a = {"L_Breast_01_Jnt": 0.30, "clavicle_l": 0.70}
        skin_b = {"L_Breast_01_Jnt": 0.30, "clavicle_l": 0.40, "spine_05": 0.30}  # biggest pair difference: clavicle
        cloth = {"L_Breast_01_Jnt": 0.36, "clavicle_l": 0.64}  # breast differs only against the skin
        recs = mismatches([[0, 1, 2]], [skin_a, skin_b, cloth], [{"MI_Body"}, {"MI_Body"}, {"MI_Equip_01"}], [(0, 0, 1.3)] * 3)
        ev = evaluate({"mismatches": recs}, {"mismatches": []}, self.SOFT)
        self.assertEqual(len(ev["problems"]), 1, ev)
        self.assertIn("MI_Body / MI_Equip_01", ev["problems"][0])

    def test_vanilla_mismatch_moved_by_an_edit_is_inherited(self):
        from mrforge.blender.seam import evaluate
        wa, wb = {"L_Breast_01_Jnt": 0.3, "spine_05": 0.7}, {"L_Breast_01_Jnt": 0.6, "spine_05": 0.4}
        van = self._rec(wa, wb, pos=(0.1, -0.1, 1.3))
        cur = self._rec(wa, wb, pos=(0.12, -0.14, 1.33)) + self._rec(wa, wb, slots=("MI_Body", "MI_Equip_01"))
        ev = evaluate({"mismatches": cur}, {"mismatches": van}, self.SOFT)
        self.assertEqual(ev["report"]["mismatches"]["same_as_vanilla"], 1)
        self.assertEqual(len(ev["problems"]), 1)
        self.assertIn("MI_Body / MI_Equip_01", ev["problems"][0])

    def test_lone_skin_edges_counted_against_vanilla(self):
        from mrforge.blender.seam import evaluate, lone_edges
        w = [{"L_Breast_01_Jnt": 1.0}] * 4
        pts = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)]
        names = ["MI_Body", "MI_Equip_01"]
        edges = [(0, 1, 0), (1, 2, 0), (2, 3, 1)]  # (1,2) has partners on both ends; (2,3) is cloth
        lone = lone_edges(edges, {1, 2}, w, pts, names)
        self.assertEqual([e["slot"] for e in lone], ["MI_Body"])
        ev = evaluate({"lone_skin_edges": lone * 3}, {"lone_skin_edges": lone}, self.SOFT)
        self.assertEqual(ev["problems"], [])
        self.assertEqual(ev["report"]["lone_skin_edges"]["new"], 2)
        self.assertTrue(ev["warnings"])

    def test_soft_roots_fallback_ops_and_children(self):
        from mrforge.mesh import soft_bones, soft_roots
        from mrforge.util import save_json
        rig = {"root": None, "pelvis": "root", "L_Breast_01_Jnt": "pelvis", "L_Breast_02_Jnt": "L_Breast_01_Jnt",
               "L_Leg_Fix_05_Jnt": "pelvis", "Tail_01": "pelvis", "Tail_02": "Tail_01"}
        save_json(self.tmp / "work" / "phys_ops.json", {"assets": {"Post_X_Physics": [
            {"op": "add_chain", "root": "Tail_01"}, {"op": "limits", "bone": "pelvis", "scale": 1.2}]}})
        roots, notes = soft_roots(self.tmp, rig)
        self.assertEqual(roots["chest"], ["L_Breast_01_Jnt"])
        self.assertEqual(roots["butt"], ["L_Leg_Fix_05_Jnt"])  # rig without ButtScale: the region table's second family
        self.assertEqual(notes, [])
        self.assertEqual(roots["physics"], ["Tail_01"])  # a chain the project adds; collider limits are not soft
        soft = soft_bones(roots, rig)
        self.assertEqual(soft["L_Breast_02_Jnt"], "chest")
        self.assertEqual(soft["Tail_02"], "physics")
        self.assertNotIn("pelvis", soft)


class PreviewOptions(ForgeCase):
    with_game = False
    RIG = {"root": None, "pelvis": "root", "thigh_l": "pelvis", "thigh_r": "pelvis", "calf_l": "thigh_l",
           "calf_r": "thigh_r", "head": "pelvis", "L_Breast_01_Jnt": "pelvis", "R_Breast_01_Jnt": "pelvis"}
    SLOTS = ["MI_1_Body", "MI_1_Equip_01", "MI_1_Hair_01"]
    ROOTS = {"chest": ["L_Breast_01_Jnt", "R_Breast_01_Jnt"]}

    def _st(self, **kw):
        from mrforge.mesh import preview_settings
        return preview_settings(self.RIG, self.SLOTS, self.ROOTS, base=self.tmp, **kw)

    def _bad(self, **kw):
        from mrforge.util import UsageError
        with self.assertRaises(UsageError) as cm:
            self._st(**kw)
        self.assertTrue(cm.exception.fix)

    def test_default_keeps_the_old_sheet_name(self):
        from mrforge.mesh import preview_label
        st = self._st()
        self.assertEqual((st["views"], st["res"], preview_label(st)), (["front", "side"], 512, ""))

    def test_named_close_ups_and_bones(self):
        st = self._st(focus="chest", pose=35, jiggle=15, res=800)
        self.assertEqual(st["focus"]["from"], ["L_Breast_01_Jnt", "R_Breast_01_Jnt"])
        self.assertEqual(st["pose"]["bones"], ["thigh_l", "thigh_r"])
        self.assertEqual(st["jiggle"]["bones"], ["L_Breast_01_Jnt", "R_Breast_01_Jnt"])
        self.assertEqual(self._st(focus="hem")["focus"]["to"], ["calf_l", "calf_r"])
        self.assertEqual(self._st(focus="pelvis")["focus"]["from"], ["pelvis"])
        self.assertEqual(self._st(center="0,-0.1,1.3", size=0.4)["center"], [0.0, -0.1, 1.3])

    def test_rejected_before_blender_runs(self):
        self._bad(views="front,sideways")
        self._bad(res=20)
        self._bad(focus="elbow")
        self._bad(center="1,2")
        self._bad(only=["Weapon"])
        self._bad(tex=["Body"])
        self._bad(tex=["Body=missing.png"])
        self._bad(pose=120)
        from mrforge.mesh import preview_settings
        from mrforge.util import UsageError
        with self.assertRaises(UsageError):
            preview_settings({"root": None}, self.SLOTS, {}, jiggle=10)

    def test_tex_resolves_relative_to_project(self):
        (self.tmp / "work").mkdir(exist_ok=True)
        (self.tmp / "work" / "skin.png").write_bytes(b"png")
        st = self._st(tex=["Body=work/skin.png"])
        self.assertEqual(st["tex"][0][0], "Body")
        self.assertTrue(Path(st["tex"][0][1]).is_file())


class DonorExport(ForgeCase):
    with_game = False

    def test_containers_of_a_folder_or_file(self):
        from mrforge.mesh import mod_containers
        from mrforge.util import UsageError
        d = self.tmp / "Some Mod [v2]"
        (d / "sub").mkdir(parents=True)
        for n in ("A_P.utoc", "A_P.ucas", "A_P.pak", "sub/Legacy_P.pak"):
            (d / n).write_bytes(b"x")
        self.assertEqual([p.name for p in mod_containers(d)], ["A_P.utoc", "Legacy_P.pak"])
        self.assertEqual(mod_containers(d / "A_P.ucas"), [d / "A_P.utoc"])
        self.assertEqual(mod_containers(d / "A_P.pak"), [d / "A_P.utoc"])  # an IoStore mod's stub .pak
        with self.assertRaises(UsageError):
            mod_containers(self.tmp / "nope")

    def test_other_heroes_skipped_and_names_unique(self):
        from mrforge.mesh import donor_names, donor_packages
        pk = ["Marvel/Content/Marvel/Characters/1032/1032001/Meshes/SK_1032_1032001.uasset",
              "Marvel/Content/Marvel/Characters/1061/1061001/Post_1061001_Physics.uasset",
              "Marvel/Content/Mods/Acc/TailAcc.uasset", "Marvel/Content/Mods/Lobby/TailAcc.uasset"]
        keep, skip = donor_packages(pk, "1032")
        self.assertEqual(skip, [pk[1]])
        names = donor_names(keep)
        self.assertEqual(names[pk[0]], "SK_1032_1032001")
        self.assertEqual(sorted(names[p] for p in pk[2:]), ["Acc_TailAcc", "Lobby_TailAcc"])


class VertexColours(__import__("unittest").TestCase):
    def test_joined_part_with_foreign_outline_colour_fails(self):
        # Field case: donor body slot COL0 G = 0 (no outline), transplanted hands/feet G = 0.04 -> black outline there.
        from mrforge.mesh import compare_colors
        van = {"MI_Body": {"COL0": {"min": [0.09, 0.10, 0.5, 0.5], "max": [0.09, 0.10, 0.5, 0.5]}},
               "MI_Lobby": {"COL0": {"min": [0, 0.04, 0, 0], "max": [0, 0.14, 0, 0]}}}
        donor = {"MI_Body": {"COL0": {"min": [0, 0, 0, 0], "max": [0, 0, 0, 0]}}}
        hands = {"MI_Body": {"COL0": {"min": [0, 0, 0, 0], "max": [0, 0.04, 0, 0]}},
                 "MI_Lobby": {"COL0": {"min": [0, 0, 0, 0], "max": [0, 0.3, 0, 0]}}}
        p, w = compare_colors(van, donor)
        self.assertEqual(p, [])  # a whole uniform donor body is accepted, with a warning
        self.assertEqual(len(w), 1)
        p, w = compare_colors(van, hands)
        self.assertEqual(len(p), 1)  # MI_Lobby varies in vanilla: no rule there
        self.assertIn("G 0.000-0.040", p[0])
