"""Mesh route: MCP client against a fake server, vanilla view cleanup, export copying, vanilla comparison."""
import json
import os
from pathlib import Path
import unittest

from helpers import CL, SHIMS, SKIN, ForgeCase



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

    def _names(self):
        rec = json.loads((self.root / "work" / "mesh" / "export.json").read_text(encoding="utf-8"))
        return [Path(x["package"]).stem for x in rec["meshes"]], rec["changelist"]

    def test_exporting_one_mesh_keeps_the_others(self):
        self.cli("mesh", "export", "--lobby", "--project", str(self.root))
        code, d = self.cli("mesh", "export", "--mesh", f"SK_1061_{SKIN}_Lobby", "--project", str(self.root))
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["kept_from_before"], [f"SK_1061_{SKIN}"])
        self.assertEqual(self._names()[0], [f"SK_1061_{SKIN}", f"SK_1061_{SKIN}_Lobby"])
        self.patch_game()  # the kept mesh would pass as one of the new build
        code, d = self.cli("mesh", "export", "--mesh", f"SK_1061_{SKIN}_Lobby", "--project", str(self.root))
        self.assertEqual(d["errors"][0]["code"], "PROJECT_BUILD_STALE")

    def _with_own_mesh(self):
        """Two game meshes with edited .blends plus one that only the mod has."""
        self.cli("mesh", "export", "--lobby", "--project", str(self.root))
        mdir = self.root / "work" / "mesh"
        rec = json.loads((mdir / "export.json").read_text(encoding="utf-8"))
        own = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Own/SK_1061_{SKIN}.uasset"
        rec["meshes"].append({"package": own, "uemodel": own[:-7] + ".uemodel"})
        (mdir / "export.json").write_text(json.dumps(rec), encoding="utf-8")
        for x in rec["meshes"][:2]:
            stem = Path(x["package"]).stem
            (mdir / f"{stem}.blend").write_bytes(b"edited " + stem.encode())
            (mdir / f"{stem}.vanilla.json").write_text(json.dumps({"blend_sha256": "import"}), encoding="utf-8")
        return mdir, own

    def test_rebase_keeps_a_mesh_only_the_mod_has(self):
        mdir, own = self._with_own_mesh()
        cl = self.patch_game()
        code, d = self.cli("rebase", "--project", str(self.root))
        self.assertEqual(code, 0, d)
        self.assertEqual((d["data"]["meshes"]["own_kept"], d["data"]["meshes"]["meshes"]), ([own], 2))
        self.assertEqual((len(self._names()[0]), self._names()[1]), (3, cl))
        self.assertTrue(any("only in this mod" in w for w in d["warnings"]), d["warnings"])

    def test_a_mesh_rebase_that_stopped_goes_on_with_the_backup_kept(self):
        from unittest import mock

        from mrforge import tools as T
        mdir, _ = self._with_own_mesh()
        for f in (mdir / "vanilla").rglob("*.uemodel"):
            f.write_bytes(b"old build")  # the patch changes both game meshes
        self.patch_game()
        calls = []

        def blender(args, timeout=900):
            stem = Path(args[2]).stem
            calls.append(stem)
            if len(calls) == 2:
                Path(args[3]).write_bytes(b"half")
                raise RuntimeError("Blender died")
            Path(args[3]).write_bytes(b"new import " + stem.encode())
            return {"meshes": [], "armatures": []}
        with mock.patch("mrforge.mesh.run_blender", blender), mock.patch.object(T, "require", lambda n: T.entry(n)):
            self.assertEqual(self.cli("rebase", "--project", str(self.root))[0], 1)
            from mrforge.rebase import stale_parts
            self.assertIn("unfinished rebase", stale_parts(self.root, self._names()[1]))  # mrforge build refuses it
            code, d = self.cli("rebase", "--project", str(self.root))
        self.assertEqual(code, 0, d)
        stems = sorted([f"SK_1061_{SKIN}", f"SK_1061_{SKIN}_Lobby"])
        self.assertEqual((len(calls), sorted(set(calls))), (3, stems))  # the finished mesh is not imported twice
        # the second run reports what the first one did
        self.assertEqual(len(d["data"]["meshes"]["reimported"]), 2)
        self.assertEqual(sum("must be redone" in w for w in d["warnings"]), 2)
        self.assertEqual(len(d["data"]["meshes"]["backups"]), 2)
        self.assertFalse(list(mdir.glob("*.importing.blend")))
        baks = {p.name.split(".pre-")[0]: p.read_bytes() for p in mdir.glob("*.pre-*.blend")}
        self.assertEqual(baks, {s: b"edited " + s.encode() for s in stems})
        self.assertEqual(stale_parts(self.root, self._names()[1]), {})

    def _rebase(self, fail=()):
        """rebase with a Blender double; `fail`: stems whose import breaks."""
        from unittest import mock

        from mrforge import tools as T

        def blender(args, timeout=900):
            stem = Path(args[2]).stem
            if args[0] == "import":
                if stem in fail:
                    Path(args[3]).write_bytes(b"half")
                    raise RuntimeError("Blender died")
                Path(args[3]).write_bytes(b"import " + stem.encode() + Path(args[2]).read_bytes()[:40])
            return {"meshes": [], "armatures": []}
        with mock.patch("mrforge.mesh.run_blender", blender), mock.patch.object(T, "require", lambda n: T.entry(n)):
            return self.cli("rebase", "--project", str(self.root))

    def test_no_edit_is_lost_between_two_tries_or_two_patches(self):
        mdir, _ = self._with_own_mesh()
        game, lobby = f"SK_1061_{SKIN}", f"SK_1061_{SKIN}_Lobby"

        def survive(data):
            return [p.name for p in mdir.glob("*.blend") if p.read_bytes() == data]

        def change():
            for f in (mdir / "vanilla").rglob("*.uemodel"):
                f.write_bytes(b"another build")
            pend = self.root / "work" / "rebase-pending.json"
            if pend.is_file():  # as if the next export brought other bytes than the last import
                d = json.loads(pend.read_text(encoding="utf-8"))
                d["meshes"]["imported"] = {k: "x" for k in d["meshes"]["imported"]}
                pend.write_text(json.dumps(d), encoding="utf-8")
        change()
        self.patch_game()
        self.assertEqual(self._rebase(fail=(game, lobby))[0], 1)
        self.assertTrue(survive(b"edited " + game.encode()))
        (mdir / f"{game}.blend").write_bytes(b"edited between two tries")
        self.assertEqual(self._rebase(fail=(lobby,))[0], 1)
        self.assertEqual(survive(b"edited between two tries"), [f"{game}.pre-{CL}-2.blend"])
        self.assertTrue(survive(b"edited " + game.encode()))
        (mdir / f"{game}.blend").write_bytes(b"redone on the second build")
        change()
        self.patch_game(CL + 2000)  # the next patch comes before the rebase finished
        code, d = self._rebase()
        self.assertEqual(code, 0, d)
        for data in (b"edited " + game.encode(), b"edited between two tries", b"redone on the second build",
                     b"edited " + lobby.encode()):
            self.assertEqual(len(survive(data)), 1, data)
        self.assertEqual(self.cli("rebase", "--project", str(self.root))[1]["data"]["up_to_date"], True)

    def test_a_missing_old_export_is_not_taken_for_an_unchanged_mesh(self):
        import shutil
        game, lobby = f"SK_1061_{SKIN}", f"SK_1061_{SKIN}_Lobby"
        mdir, _ = self._with_own_mesh()
        shutil.rmtree(mdir / "vanilla")
        self.patch_game()
        self.assertEqual(self._rebase(fail=(game, lobby))[0], 1)
        self.assertFalse(list(mdir.glob("*.importing.blend")))
        self.assertEqual(self.cli("build", "--project", str(self.root))[1]["errors"][0]["code"], "PROJECT_BUILD_STALE")
        code, d = self._rebase()
        self.assertEqual(code, 0, d)
        self.assertEqual(len(d["data"]["meshes"]["reimported"]), 2)

    def test_a_blend_without_a_record_counts_as_edited(self):
        mdir, _ = self._with_own_mesh()
        (mdir / f"SK_1061_{SKIN}.vanilla.json").unlink()
        for f in (mdir / "vanilla").rglob("*.uemodel"):
            f.write_bytes(b"old build")
        self.patch_game()
        self.assertEqual(self._rebase()[0], 0)
        self.assertTrue((mdir / f"SK_1061_{SKIN}.pre-{CL}.blend").is_file())

    def test_exporting_every_mesh_of_an_old_project_asks_for_the_rebase(self):
        self.cli("mesh", "export", "--lobby", "--project", str(self.root))
        self.patch_game()
        code, d = self.cli("mesh", "export", "--lobby", "--project", str(self.root))
        self.assertEqual(d["errors"][0]["code"], "PROJECT_BUILD_STALE")

    def test_an_edited_mesh_the_patch_removed_stops_before_any_write(self):
        self._with_own_mesh()
        fv = json.loads((self.paks / "fake_vanilla.json").read_text(encoding="utf-8"))
        gone = next(p for p in fv["packages"] if p.endswith(f"SK_1061_{SKIN}_Lobby.uasset"))
        del fv["packages"][gone]
        (self.paks / "fake_vanilla.json").write_text(json.dumps(fv), encoding="utf-8")
        self.patch_game()
        state = {p: p.read_bytes() for p in self.root.rglob("*.json")}
        code, d = self.cli("rebase", "--project", str(self.root))
        self.assertEqual(d["errors"][0]["code"], "REBASE_PACKAGE_GONE")
        self.assertEqual(state, {p: p.read_bytes() for p in self.root.rglob("*.json")})

    def test_non_vanilla_archive_refused(self):
        os.environ["FAKE_MCP_ARCHIVE"] = "SomeMod_9999999_P.utoc"
        try:
            code, d = self.cli("mesh", "export", "--project", str(self.root))
        finally:
            os.environ.pop("FAKE_MCP_ARCHIVE")
        self.assertEqual(d["errors"][0]["code"], "VANILLA_VIEW_LEAK")
        from mrforge.mesh import leftover_views
        self.assertEqual(leftover_views(self.game), [])

    def test_game_patch_container_is_vanilla(self):
        # The game's own Patch_-Windows_<build>_P container sits in Paks, not ~mods: it is vanilla (field 1062001).
        patch = "Patch_-Windows_1.1.4042190_P.utoc"
        (self.paks / patch).write_bytes(b"u")
        os.environ["FAKE_MCP_ARCHIVE"] = patch
        try:
            code, d = self.cli("mesh", "export", "--project", str(self.root))
        finally:
            os.environ.pop("FAKE_MCP_ARCHIVE")
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["meshes"][0]["archive"], patch)

    def test_mesh_option_picks_one_mesh(self):
        code, d = self.cli("mesh", "export", "--mesh", f"SK_1061_{SKIN}_Lobby", "--project", str(self.root))
        self.assertEqual(code, 0, d)
        self.assertEqual([Path(x["package"]).stem for x in d["data"]["meshes"]], [f"SK_1061_{SKIN}_Lobby"])
        code, d = self.cli("mesh", "export", "--mesh", "SK_Nope", "--project", str(self.root))
        self.assertEqual(code, 2, d)
        self.assertIn("skin inspect", d["fix"])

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


class BodyMeshes(__import__("unittest").TestCase):
    """Skins with more than one body mesh (lesson: Peni Parker 1042001 = mech + pilot, own skeleton)."""
    M = {"hero_id": "1042", "skin_id": "1042001"}
    B = "Marvel/Content/Marvel/Characters/1042/1042001"
    PATHS = [f"{B}/Meshes/SK_1042_1042001.uasset", f"{B}/Meshes/SK_1042_1042001_Lobby.uasset",
             f"{B}/Meshes/SK_1042_1042001_Skeleton.uasset", f"{B}/Meshes/SK_1042_1042001_PhysicsAsset.uasset",
             f"{B}/Meshes/SK_1042_1042001_Lobby_Physics.uasset", f"{B}/Meshes/SK_Shell_Lobby.uasset",
             f"{B}/Meshes/SK_Physics_Death.uasset",
             f"{B}/1042_Girl/Meshes/SK_1042_Girl_1042001.uasset", f"{B}/1042_Girl/Meshes/SK_1042_Girl_1042001_Lobby.uasset",
             f"{B}/1042_Girl/Meshes/SK_1042_Girl_1042001_Lobby_Skeleton.uasset",
             f"{B}/1042_Girl/Weapons/Spider/Meshes/SK_WP_1042_Spider_1042001.uasset",
             f"{B}/Weapons/Launcher_L/Meshes/SK_WP_1042001_Launcher_L.uasset",
             "Marvel/Content/Marvel/Characters/1042/1042305/Meshes/SK_1042_1042305.uasset"]

    def test_body_meshes_include_the_pilot(self):
        from mrforge.mesh import body_meshes
        stems = [Path(p).stem for p in body_meshes(self.PATHS, self.M, True)]
        self.assertEqual(stems, ["SK_1042_1042001", "SK_1042_1042001_Lobby", "SK_1042_Girl_1042001",
                                 "SK_1042_Girl_1042001_Lobby"])
        self.assertEqual([Path(p).stem for p in body_meshes(self.PATHS, self.M, False)],
                         ["SK_1042_1042001", "SK_1042_Girl_1042001"])

    def test_two_body_skin_and_mesh_pick(self):
        from mrforge.mesh import body_meshes, pick_meshes
        from mrforge.util import UsageError
        b = "Marvel/Content/Marvel/Characters/1029/1029305/Meshes"
        two = [f"{b}/10290/SK_10290_1029305.uasset", f"{b}/10291/SK_10291_1029305.uasset",
               f"{b}/10291/SK_10291_1029305_Lobby.uasset"]
        self.assertEqual(len(body_meshes(two, {"hero_id": "1029", "skin_id": "1029305"}, True)), 3)
        got = pick_meshes(self.PATHS, self.M, ["SK_WP_*_Launcher_L", self.PATHS[7]])
        self.assertEqual([Path(p).stem for p in got], ["SK_WP_1042001_Launcher_L", "SK_1042_Girl_1042001"])
        with self.assertRaises(UsageError):
            pick_meshes(self.PATHS, self.M, ["SK_1042_1042001_Skeleton"])

    def test_environment_copies_are_not_body_meshes(self):
        # Verifier: Environment/IPAsset/Characters/<hero>/<skin>/ holds copies with the body mesh's stem (1028500)
        from mrforge.mesh import body_meshes, pick_meshes
        m = {"hero_id": "1028", "skin_id": "1028500"}
        b = "Marvel/Content/Marvel/Characters/1028/1028500/Meshes"
        env = "Marvel/Content/Marvel/Environment/IPAsset/Characters/1028/1028500/Meshes"
        paths = [f"{b}/SK_1028_1028500.uasset", f"{b}/SK_1028_1028500_Lobby.uasset", f"{env}/SK_1028_1028500.uasset",
                 f"{env}/SK_1028_1028500_Lobby.uasset", f"{env}/SK_50080010_Component009Ah.uasset"]
        self.assertEqual(body_meshes(paths, m, True), paths[:2])
        self.assertEqual(pick_meshes(paths, m, ["SK_1028_1028500"]), paths[:1])
        self.assertEqual(pick_meshes(paths, m, [paths[2]]), paths[2:3])  # an exact path still picks the copy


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


class Morphs(__import__("unittest").TestCase):
    def test_vertices_moved_by_every_morph(self):
        from mrforge.mesh import compare_morphs, readback_problem
        bad = {"targets": 45, "moved_in_every": 2844, "min_cm": 1.2, "max_cm": 2.8, "slots": {"MI_Body": 2844}}
        probs = compare_morphs({"targets": 45, "moved_in_every": 0}, bad)
        self.assertEqual(len(probs), 1)
        self.assertIn("2844 vertices move in every one of the 45 morphs", probs[0])
        self.assertTrue(readback_problem(probs[0]).startswith("morph targets:"))
        self.assertEqual(readback_problem("root: scale"), "bind pose: root: scale")
        self.assertEqual(compare_morphs(bad, bad), [])  # vanilla does it too
        self.assertEqual(compare_morphs({}, {**bad, "targets": 2}), [])  # two morphs can share a vertex honestly
        self.assertEqual(compare_morphs({}, {}), [])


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

    def test_collapsed_mesh_is_fast_and_matches_brute_force(self):
        # Lesson: a hidden part collapsed to a speck (91k vertices within 0.5 mm) ran >11 min in mesh check.
        import random
        import time
        from mrforge.blender.seam import TOL, coincident_groups, mismatches, weight_diff
        rnd = random.Random(7)
        n = 30000
        pts = [(rnd.uniform(0, 5e-4), rnd.uniform(0, 5e-4), rnd.uniform(0, 5e-4)) for _ in range(n)]
        w = [{"a": rnd.random(), "b": rnd.random()} for _ in range(n)]
        t0 = time.time()
        g = coincident_groups(pts)
        recs = mismatches(g, w, [{"MI_Body"}] * n, pts)
        self.assertLess(time.time() - t0, 20)
        self.assertEqual(len(g), 1)
        self.assertEqual(len(recs), 1)
        for _ in range(40):  # small random sets: same groups and records as the all-pairs definition
            m = rnd.randint(2, 40)
            p = [(rnd.choice([0, 1, 2]) * TOL * 0.7 + rnd.uniform(0, TOL * 0.5), rnd.uniform(0, TOL), 0) for _ in range(m)]
            ws = [{k: round(rnd.random(), 2) for k in rnd.sample("abcd", rnd.randint(1, 3))} for _ in range(m)]
            parent = list(range(m))

            def f(i):
                while parent[i] != i:
                    i = parent[i]
                return i
            for i in range(m):
                for j in range(i):
                    if sum((a - b) ** 2 for a, b in zip(p[i], p[j])) <= TOL * TOL:
                        parent[f(i)] = f(j)
            ref = {}
            for i in range(m):
                ref.setdefault(f(i), []).append(i)
            ref_groups = sorted(sorted(x) for x in ref.values() if len(x) > 1)
            got = coincident_groups(p)
            self.assertEqual(sorted(sorted(x) for x in got), ref_groups)
            for grp, rec in zip(got, mismatches(got, ws, [{"MI_Body"}] * m, p, 0.0)):
                pairs = [weight_diff(ws[a], ws[b]) for a in grp for b in grp if a < b]
                self.assertAlmostEqual(rec["d"], round(max(d for d, _ in pairs), 3))
                self.assertAlmostEqual(weight_diff(*rec["weights"])[0], rec["d"], delta=0.002)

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
        roots = soft_roots(self.tmp, rig)
        self.assertEqual(roots["chest"], ["L_Breast_01_Jnt"])
        self.assertEqual(roots["butt"], ["L_Leg_Fix_05_Jnt"])  # rig without ButtScale: the region table's second family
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

    def test_default_shows_every_side_under_the_plain_sheet_name(self):
        from mrforge.mesh import preview_label
        st = self._st()
        self.assertEqual((st["views"], st["res"], preview_label(st)), (["front", "back", "side", "below", "q34"], 512, ""))
        self.assertEqual(preview_label(self._st(views="front,side")), "front-side")

    def test_rim_light_shell_is_left_out_unless_asked_for(self):
        """The lobby's additive rim shell renders as an opaque skin over the costume and counts as clipping."""
        from mrforge.mesh import preview_label, preview_settings
        slots = [*self.SLOTS, "MI_1_Rim_HeroDetails", "MI_1_Rim_Leather"]
        st = preview_settings(self.RIG, slots, self.ROOTS)
        self.assertEqual((st["rim_shell_hidden"], st["hide"], preview_label(st)), (["MI_1_Rim_HeroDetails"], [], ""))
        self.assertEqual(preview_settings(self.RIG, slots, self.ROOTS, only=["Rim"])["rim_shell_hidden"], [])
        self.assertEqual(self._st()["rim_shell_hidden"], [])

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


BODY = """
import bpy, sys
out, chest, lift = sys.argv[-3], float(sys.argv[-2]), float(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
arm = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
for name, x, z in (("pelvis", 0, 1.0), ("L_Breast_01_Jnt", .1, 1.4), ("R_Breast_01_Jnt", -.1, 1.4), ("thigh_l", .1, .9)):
    b = arm.data.edit_bones.new(name)
    b.head, b.tail = (x, 0, z), (x, 0, z - .1)
bpy.ops.object.mode_set(mode="OBJECT")
def box(lo, hi):
    v = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
parts = [("pelvis", "Body", (-.2, -.1, .9), (.2, .1, 1.2)),
         ("L_Breast_01_Jnt", "Body", (.02, -.1 - chest, 1.3), (.18, 0, 1.45 + lift)),
         ("R_Breast_01_Jnt", "Body", (-.18, -.1 - chest, 1.3), (-.02, 0, 1.45)),
         ("thigh_l", "Body", (.05, -.05, .5), (.15, .05, .9)),
         ("pelvis", "Top", (-.25, -.16, 1.25), (.25, -.15, 1.5)),       # cloth 6 cm in front of the chest root
         ("pelvis", "Skirt", (-.25, -.16, .4), (.25, -.15, .85))]
verts, faces, mats, groups = [], [], [], []
for bone, slot, lo, hi in parts:
    v, f = box(lo, hi)
    groups.append((bone, range(len(verts), len(verts) + 8)))
    faces += [tuple(i + len(verts) for i in x) for x in f]
    mats += [slot] * 6
    verts += v
me = bpy.data.meshes.new("body")
me.from_pydata(verts, [], faces)
names = ["Body", "Top", "Skirt"]
for n in names:
    me.materials.append(bpy.data.materials.new(n))
for p, m in zip(me.polygons, mats):
    p.material_index = names.index(m)
ob = bpy.data.objects.new("body", me)
bpy.context.scene.collection.objects.link(ob)
ob.parent = arm
for bone, idx in groups:
    (ob.vertex_groups.get(bone) or ob.vertex_groups.new(name=bone)).add(list(idx), 1.0, "REPLACE")
bpy.ops.wm.save_as_mainfile(filepath=out)
"""


class PreviewSheet(ForgeCase):
    with_game = False

    def test_default_sheet_has_ten_tiles_and_no_rim_shell(self):
        from unittest import mock
        from PIL import Image
        from mrforge import mesh as M
        from mrforge.util import save_json
        work = self.tmp / "work" / "mesh"
        name = "SK_1_1_Lobby"
        save_json(work / "export.json", {"meshes": [{"uemodel": f"{name}.uemodel"}]})
        save_json(work / f"{name}.vanilla.json", _summary(["MI_1_Body", "MI_1_Rim_HeroDetails"], [("root", None)]))
        (work / f"{name}.blend").write_bytes(b"b")
        specs = []

        def blender(argv, timeout=0):
            spec = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
            specs.append(spec)
            for job in spec["jobs"]:
                for v in spec["views"]:
                    Image.new("RGB", (8, 8)).save(f"{job['prefix']}_{v}.png")
            shape = {"size_cm": [1, 1, 1], "regions": {}, "clipping": {}}
            return {"looks": [{"center": [0, 0, 0], "size": 1, "posed_bones": [], "hidden_faces": 0, "textures": {}, "shape": shape}] * 2}
        with mock.patch.object(M, "run_blender", blender), mock.patch.object(M, "vanilla_blend", lambda root, um: work / "v.blend"):
            r = M.preview(self.tmp)
        self.assertEqual(specs[0]["hide"], ["MI_1_Rim_HeroDetails"])
        self.assertEqual(r["settings"]["rim_shell_hidden"], ["MI_1_Rim_HeroDetails"])
        self.assertEqual(Path(r["previews"][0]).name, f"{name}.png")
        with Image.open(r["previews"][0]) as sheet:
            self.assertEqual(sheet.size, (8 * 4, (8 + 24) * 3))  # five views, vanilla | edited, four tiles a row


class ShapeNumbers(unittest.TestCase):
    """`mesh preview` measure on a real Blender: an edit's size, a lopsided side and cloth it pokes through are numbers."""

    def test_measure_sees_growth_asymmetry_and_clipping(self):
        import subprocess
        import tempfile
        from mrforge import mesh as M
        exe = M.find_blender()
        if not exe:
            self.skipTest("Blender not installed")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "body.py").write_text(BODY, encoding="utf-8")

            def blend(name, chest, lift):
                r = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "3", "--python",
                                    str(tmp / "body.py"), "--", str(tmp / name), str(chest), str(lift)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
                return {"blend": str(tmp / name)}

            def change(edited, **pose):
                spec = tmp / "spec.json"
                spec.write_text(json.dumps({"jobs": [vanilla, edited], **pose,
                                            "regions": {"chest": ["L_Breast_01_Jnt", "R_Breast_01_Jnt"], "leg": ["thigh_l"]}}), encoding="utf-8")
                return M.shape_change(*M.run_blender(["measure", str(spec)])["shapes"])
            vanilla = blend("vanilla.blend", 0.02, 0.0)
            same = change(vanilla)
            self.assertEqual(same["regions"]["chest"]["change_percent"], [0.0, 0.0, 0.0])
            self.assertEqual((same["regions"]["chest"]["edited"]["size_cm"], same["clipping"]["worse"]), ([36.0, 12.0, 15.0], []))
            bigger = change(blend("bigger.blend", 0.08, 0.03))
            chest = bigger["regions"]["chest"]
            self.assertEqual(chest["change_percent"], [0.0, 50.0, 20.0])
            self.assertEqual((chest["vanilla"]["left_right_cm"], chest["edited"]["left_right_cm"]), (0.0, 3.0))
            self.assertEqual([w["slots"] for w in bigger["clipping"]["worse"]], ["Body | Top"])
            # --pose turns the armature before anything is measured
            posed = change(vanilla, pose={"deg": 35, "bones": ["thigh_l"]})
            self.assertEqual(same["regions"]["leg"]["vanilla"]["size_cm"], [10.0, 10.0, 40.0])
            self.assertGreater(max(posed["regions"]["leg"]["vanilla"]["size_cm"][:2]), 25.0)
