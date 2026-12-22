"""Physics route: anim-graph order, chain listing, add-chain/set edits, header rule, verify, CLI loop with shims."""
import copy
import json
from pathlib import Path
from unittest import mock

from helpers import SKIN, ForgeCase, physics_json

from mrforge import phys as PH
from mrforge.util import ForgeError, UsageError


class PhysJson(ForgeCase):
    with_game = False

    def setUp(self):
        super().setUp()
        self.d = physics_json()

    def test_eval_order_and_default_host(self):
        names = [p["Name"] for p in PH.anim_nodes(self.d)]
        order = [names[i] for i in PH.eval_order(self.d)]
        self.assertEqual(order, ["AnimGraphNode_LinkedInputPose", "RivetConstraint", "AnimGraphNode_KawaiiPhysics",
                                 "AnimGraphNode_KawaiiPhysics_1", "AnimGraphNode_Root"])
        # The node evaluated last hosts new chains: it runs after the rivet that writes the same bones.
        self.assertEqual(PH.default_host(self.d), "AnimGraphNode_KawaiiPhysics_1")

    def test_listing(self):
        info = PH.listing(self.d)
        self.assertEqual((info["anim_nodes"], info["kawaii_nodes"], len(info["chains"])), (5, 2, 3))
        first = info["chains"][0]
        self.assertEqual(first["node"], "AnimGraphNode_KawaiiPhysics")  # evaluated first
        self.assertEqual(first["roots"], ["hair_A1", "hair_A1_B"])
        self.assertEqual(first["params"]["Damping"], 0.35)
        self.assertEqual(first["params"]["DummyBoneLength"], 0.0)

    def test_add_chain(self):
        node = PH.find_node(self.d, "AnimGraphNode_KawaiiPhysics_1")
        node_header = copy.deepcopy(node["OriginalStructHeader"])
        r = PH.add_chain(self.d, "R_Breast_01_Jnt", PH.parse_params(None, "jiggle"))
        self.assertEqual((r["host"], r["chain"]), ("AnimGraphNode_KawaiiPhysics_1", 1))
        el = PH.child(node, "Chains")["Value"][1]
        self.assertEqual(el["Name"], "1")
        self.assertEqual(PH.roots_of(el), ["R_Breast_01_Jnt"])  # template's extra roots dropped
        self.assertEqual(PH.get_param(el, "DummyBoneLength"), 6.0)
        self.assertIs(PH.get_param(el, "bUseCurve"), False)
        # zero -> non-zero: the holding struct's header goes; the node header never (D25)
        self.assertIsNone(PH.child(el, "BoneSettings")["OriginalStructHeader"])
        self.assertEqual(node["OriginalStructHeader"], node_header)
        self.assertIsNotNone(PH.child(PH.child(el, "PhysicsSettings"), "PhysicsSettings")["OriginalStructHeader"])
        self.assertIn("R_Breast_01_Jnt", self.d["NameMap"])
        tmpl = PH.child(node, "Chains")["Value"][0]
        self.assertEqual(PH.roots_of(tmpl), ["Collar_A1", "Collar_A1_B"])  # template untouched

    def test_add_chain_refuses_simulated_bone_and_missing_host(self):
        with self.assertRaises(ForgeError) as e:
            PH.add_chain(self.d, "hair_B1", {})
        self.assertEqual(e.exception.code, "PHYS_BONE_ALREADY_SIMULATED")
        with self.assertRaises(ForgeError) as e:
            PH.add_chain(physics_json(with_kawaii=False), "L_Breast_01_Jnt", {})
        self.assertEqual(e.exception.code, "PHYS_NO_KAWAII_NODE")
        with self.assertRaises(ForgeError) as e:
            PH.add_chain(self.d, "L_Breast_01_Jnt", {}, host="Nope")
        self.assertEqual(e.exception.code, "PHYS_NODE_NOT_FOUND")

    def test_set_and_verify(self):
        ops = [{"op": "add_chain", "root": "L_Breast_01_Jnt", "params": {"Damping": 0.1, "DummyBoneLength": 5.0}},
               {"op": "set", "bone": "hair_*", "param": "Stiffness", "value": 0.2}]
        self.assertTrue(PH.verify(self.d, ops))  # vanilla lacks the edits
        done = PH.apply_ops(self.d, ops)
        self.assertEqual(done[1]["chains"], ["AnimGraphNode_KawaiiPhysics[0]", "AnimGraphNode_KawaiiPhysics[1]"])
        self.assertEqual(PH.verify(self.d, ops), [])
        with self.assertRaises(ForgeError):
            PH.apply_ops(self.d, [{"op": "set", "bone": "nothing*", "param": "Damping", "value": 1}])

    def test_set_after_add_chain_verifies_the_composed_value(self):
        """Field report 2026-12-11: add-chain jiggle + set Radius 5 built correctly, then the readback demanded the
        preset's Radius 2.0 and stopped the build."""
        ops = [{"op": "set", "bone": "*", "param": "Damping", "value": 0.5},  # before the chain existed: not on it
               {"op": "add_chain", "root": "L_Breast_01_Jnt", "params": PH.parse_params(None, "jiggle")},
               {"op": "set", "bone": "*Breast*", "param": "Radius", "value": 5.0},
               {"op": "set", "bone": "L_Breast_01_Jnt", "param": "Stiffness", "value": 0.1}]
        PH.apply_ops(self.d, ops)
        built = copy.deepcopy(self.d)
        self.assertEqual(PH.verify(built, ops, self.d), [])
        self.assertEqual(PH.verify(built, ops), [])  # validate's path (no expected JSON) composes too
        ch = next(c for _, _, c in PH.select_chains(built, bone="L_Breast_01_Jnt"))
        self.assertEqual((PH.get_param(ch, "Radius"), PH.get_param(ch, "Damping")), (5.0, 0.15))
        PH.set_param(ch, "Radius", 2.0)  # a readback that lost the set: still caught
        probs = PH.verify(built, ops, self.d)
        self.assertEqual(probs, ["AnimGraphNode_KawaiiPhysics_1[1].Radius = 2.0, expected 5.0"])

    def test_outlier_warnings(self):
        self.assertEqual(PH.outlier_warnings(PH.parse_params(None, "bouncy"), added=True), [])
        self.assertEqual(PH.outlier_warnings({"Radius": 5.0, "Stiffness": 0.04}, added=True), [],
                         "knowledge quality rule 7 field values stay quiet")
        w = PH.outlier_warnings({"Radius": 8.0, "Stiffness": 0.03, "GravityScale": 0.0, "DummyBoneLength": 0.0},
                                added=True)
        self.assertEqual(len(w), 4)  # Radius, GravityScale, DummyBoneLength + the "warn only" line
        self.assertTrue(any("Radius 8" in x for x in w))
        self.assertFalse(any("Stiffness" in x for x in w), "0.03 is above half the softest preset")
        self.assertTrue(any("Stiffness 0.01" in x for x in PH.outlier_warnings({"Stiffness": 0.01}, added=False)))
        self.assertEqual(PH.outlier_warnings({"GravityScale": 0.0}, added=False), [], "a vanilla chain may have 0")

    def test_limits_scale_and_verify(self):
        lim = PH.limits_listing(self.d)
        self.assertEqual(lim["driving_bones"]["thigh_l"], {"capsule": 2, "sphere": 1, "radius_min": 0.0, "radius_max": 10.0})
        self.assertEqual(lim["driving_bones"]["pelvis"]["capsule"], 2)
        vanilla = copy.deepcopy(self.d)
        ops = [{"op": "limits", "bone": "thigh_l", "scale": 1.5}, {"op": "limits", "bone": "pelvis", "scale": 2.0,
                                                                     "chain": "Collar*"}]
        done = PH.apply_ops(self.d, ops)
        self.assertEqual([x["scaled"] for x in done], [2, 1])  # the zero-radius capsule stays zero
        radii = {(n["node"], x["type"], x["index"]): x["radius"] for n in PH.limits_listing(self.d)["nodes"] for x in n["limits"]}
        self.assertEqual(radii[("AnimGraphNode_KawaiiPhysics", "capsule", 0)], 15.0)
        self.assertEqual(radii[("AnimGraphNode_KawaiiPhysics", "sphere", 0)], 6.0)
        self.assertEqual(radii[("AnimGraphNode_KawaiiPhysics", "capsule", 2)], 0.0)
        self.assertEqual(radii[("AnimGraphNode_KawaiiPhysics", "capsule", 1)], 12.0, "pelvis on the hair node: filtered out")
        self.assertEqual(radii[("AnimGraphNode_KawaiiPhysics_1", "capsule", 0)], 28.0)
        self.assertEqual(PH.verify(self.d, ops, self.d), [])
        probs = PH.verify(vanilla, ops, self.d)  # a mod that lost the scale
        self.assertEqual(len(probs), 3)
        self.assertIn("radius 10.0, expected 15.0", probs[0])
        self.assertEqual(PH.verify(vanilla, ops), [], "without the expected JSON relative scales are not checked")
        with self.assertRaises(ForgeError) as e:
            PH.apply_ops(self.d, [{"op": "limits", "bone": "calf_r", "scale": 1.2}])
        self.assertEqual(e.exception.code, "PHYS_NO_LIMITS")
        self.assertIn("thigh_l", e.exception.fix)

    def test_unparsed_export_named(self):
        self.d["Exports"][1]["Data"] = "AAEC=="
        with self.assertRaises(ForgeError) as e:
            PH.listing(self.d)
        self.assertEqual(e.exception.code, "PHYS_UNPARSED")

    def test_parse_params(self):
        p = PH.parse_params(["Damping=0.4", "bUseCurve=yes"], "firm")
        self.assertEqual(p["Damping"], 0.4)
        self.assertIs(p["bUseCurve"], True)
        self.assertEqual(p["LimitAngle"], PH.PRESETS["firm"]["LimitAngle"])
        for bad in (["Wobble=1"], ["Damping"]):
            with self.assertRaises(UsageError):
                PH.parse_params(bad, None)
        for bad in (["Damping=abc"], ["Damping=nan"], ["Stiffness=inf"]):
            with self.assertRaises(UsageError) as cm:
                PH.parse_params(bad, None)
            self.assertIn("--param", cm.exception.fix)
        self.assertEqual(PH.parse_params(["Damping=-0.5"], None)["Damping"], -0.5, "sign is not range-checked here")
        with self.assertRaises(UsageError):
            PH.parse_params(None, "squishy")


class PhysPipeline(ForgeCase):
    def setUp(self):
        super().setUp()
        self.ready()
        code, d = self.cli("new", "Jiggle Test", "--skin", SKIN, "--kind", "physics", "--out", str(self.tmp / "p"))
        self.assertEqual(code, 0, d)
        self.assertIn("extract --physics", d["data"]["next"])
        self.root = Path(d["data"]["project"])

    def run_cli(self, *a):
        return self.cli(*a, cwd=self.root)

    def test_loop(self):
        code, d = self.run_cli("extract", "--physics")
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["physics"], 2)
        self.assertTrue(any("no KawaiiPhysics node" in w for w in d["warnings"]))  # the lobby asset
        code, d = self.run_cli("phys", "list")
        assets = {a["asset"]: a for a in d["data"]["assets"]}
        self.assertEqual(assets[f"Post_{SKIN}_Physics"]["kawaii_nodes"], 2)
        self.assertEqual(assets[f"Post_{SKIN}_Lobby_Physics"]["kawaii_nodes"], 0)
        code, d = self.run_cli("phys", "add-chain", "--root", "L_Breast_01_Jnt", "--root", "R_Breast_01_Jnt",
                               "--param", "Damping=0.12")
        self.assertEqual(code, 0, d)
        self.assertEqual([x["asset"] for x in d["data"]["added"]], [f"Post_{SKIN}_Physics"] * 2)  # lobby skipped
        self.assertTrue(any("R_Breast_01_Jnt" in w for w in d["warnings"]))  # not in the vanilla name map
        code, d = self.run_cli("phys", "set", "Stiffness", "0.3", "--bone", "hair_*")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("phys", "add-chain", "--root", "L_Breast_01_Jnt")
        self.assertEqual(d["errors"][0]["code"], "PHYS_BONE_ALREADY_SIMULATED")
        ops = json.loads((self.root / "work" / "phys_ops.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ops["assets"][f"Post_{SKIN}_Physics"]), 3)  # the refused op is not stored
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)
        self.assertEqual((d["data"]["routes"], d["data"]["packer"], d["data"]["packages"]),
                         (["physics"], "retoc-rivals-cli", 1))
        code, d = self.run_cli("validate")
        self.assertEqual(code, 0, d)
        st = {r["rule"]: r["status"] for r in d["data"]["rules"]}
        self.assertEqual((st["V-PHYS"], st["V-LEAK"], st["V-PATHS"]), ("pass", "pass", "pass"))
        code, d = self.run_cli("phys", "reset")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("build")
        self.assertEqual(d["errors"][0]["code"], "NOTHING_TO_BUILD")

    def test_set_after_add_chain_builds(self):
        self.run_cli("extract", "--physics")
        code, d = self.run_cli("phys", "add-chain", "--root", "L_Breast_01_Jnt", "--preset", "jiggle")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("phys", "set", "Radius", "5", "--bone", "*Breast*")
        self.assertEqual(code, 0, d)
        self.assertFalse(any("Radius" in w for w in d["warnings"]), d["warnings"])
        code, d = self.run_cli("phys", "set", "Radius", "8", "--bone", "*Breast*")
        self.assertEqual(code, 0, d)  # warn only: recorded
        self.assertTrue(any("Radius 8" in w for w in d["warnings"]), d["warnings"])
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("validate")
        self.assertEqual({r["rule"]: r["status"] for r in d["data"]["rules"]}["V-PHYS"], "pass", d)

    def test_presets_need_no_project(self):
        code, d = self.cli("phys", "presets", cwd=self.tmp)
        self.assertEqual(code, 0, d)
        self.assertIn("jiggle", d["data"]["chain_presets"])

    def test_rebase_after_game_patch(self):
        self.run_cli("extract", "--physics")
        self.run_cli("phys", "add-chain", "--region", "chest")
        code, d = self.run_cli("phys", "limits", "--bone", "thigh_l", "--scale", "1.5")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("rebase")
        self.assertEqual((code, d["data"]["up_to_date"]), (0, True))
        new = self.patch_game()
        code, d = self.run_cli("build")
        self.assertEqual(d["errors"][0]["code"], "PROJECT_BUILD_STALE", d)
        self.assertIn("mrforge rebase", d["errors"][0]["fix"])
        code, d = self.run_cli("extract", "--physics")
        self.assertIn("mrforge rebase", d["errors"][0]["fix"])
        code, d = self.run_cli("rebase")
        self.assertEqual(code, 0, d)
        self.assertEqual((d["data"]["to"], d["data"]["packages"]["packages"]), (new, 2))
        self.assertIsNone(d["data"]["meshes"])
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("validate")
        self.assertEqual(code, 0, d)
        st = {r["rule"]: r["status"] for r in d["data"]["rules"]}
        self.assertEqual((st["V-STALE"], st["V-PHYS"]), ("pass", "pass"))
        ops = json.loads((self.root / "work" / "phys_ops.json").read_text(encoding="utf-8"))["assets"][f"Post_{SKIN}_Physics"]
        self.assertIn({"op": "limits", "bone": "thigh_l", "scale": 1.5}, ops)  # the limits op survives the rebase
        m = json.loads((self.root / "mrforge.json").read_text(encoding="utf-8"))
        self.assertEqual((m["game_changelist"], m["rebased"][-1]["to"]), (new, new))

    def test_limits_op_replay_replace_reset(self):
        self.run_cli("extract", "--physics")
        code, d = self.run_cli("phys", "list")
        lobby = {a["asset"]: a for a in d["data"]["assets"]}[f"Post_{SKIN}_Lobby_Physics"]
        self.assertEqual(lobby["summary"]["chains"], 0)
        self.assertIn("no KawaiiPhysics chains", lobby["simulation"])
        for bad in (["--bone", "thigh_l", "--scale", "0"], ["--bone", "thigh_l", "--scale", "nan"], ["--scale", "1.2"]):
            code, d = self.run_cli("phys", "limits", *bad)
            self.assertEqual(code, 2, d)
            self.assertIn("mrforge phys limits --bone thigh_l --scale", d["errors"][0]["fix"])
        code, d = self.run_cli("phys", "limits", "--bone", "thigh_l", "--scale", "1.5", "--asset", f"Post_{SKIN}_Lobby_Physics")
        self.assertEqual((code, d["data"]["scaled"]), (0, []))
        self.assertTrue(any("no KawaiiPhysics chains" in w for w in d["warnings"]))
        code, d = self.run_cli("phys", "limits", "--bone", "thigh_l", "--scale", "1.5")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("phys", "limits", "--region", "thighs", "--scale", "1.25")  # same bone: replaces
        self.assertEqual(code, 0, d)
        ops_file = self.root / "work" / "phys_ops.json"
        ops = json.loads(ops_file.read_text(encoding="utf-8"))["assets"][f"Post_{SKIN}_Physics"]
        self.assertEqual(ops, [{"op": "limits", "bone": "thigh_l", "scale": 1.25}])
        for _ in range(2):  # every build replays the op on vanilla: never scaled twice
            code, d = self.run_cli("build")
            self.assertEqual(code, 0, d)
            code, d = self.run_cli("validate")
            self.assertEqual({r["rule"]: r["status"] for r in d["data"]["rules"]}["V-PHYS"], "pass", d)
        code, d = self.run_cli("phys", "limits", "--bone", "thigh_l")
        main = {a["asset"]: a for a in d["data"]["assets"]}[f"Post_{SKIN}_Physics"]
        self.assertEqual(main["driving_bones"]["thigh_l"]["radius_max"], 12.5)
        all_ops = json.loads(ops_file.read_text(encoding="utf-8"))
        all_ops["assets"][f"Post_{SKIN}_Physics"][0]["scale"] = 2.0  # what the mod should have
        ops_file.write_text(json.dumps(all_ops), encoding="utf-8")
        code, d = self.run_cli("validate")
        v = {r["rule"]: r for r in d["data"]["rules"]}["V-PHYS"]
        self.assertEqual(v["status"], "fail")
        self.assertIn("radius 12.5, expected 20.0", v["detail"])
        self.run_cli("phys", "reset")
        code, d = self.run_cli("phys", "limits", "--region", "thighs")
        main = {a["asset"]: a for a in d["data"]["assets"]}[f"Post_{SKIN}_Physics"]
        self.assertEqual((main["driving_bones"]["thigh_l"]["radius_max"], main["edits"]), (10.0, []))

    def test_v_phys_fails_when_edit_missing_from_mod(self):
        self.run_cli("extract", "--physics")
        self.run_cli("phys", "add-chain", "--root", "L_Breast_01_Jnt")
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)
        ops_file = self.root / "work" / "phys_ops.json"
        ops = json.loads(ops_file.read_text(encoding="utf-8"))
        ops["assets"][f"Post_{SKIN}_Physics"][0]["params"]["Damping"] = 0.99  # what the mod should have
        ops_file.write_text(json.dumps(ops), encoding="utf-8")
        code, d = self.run_cli("validate")
        st = {r["rule"]: r for r in d["data"]["rules"]}
        self.assertEqual(st["V-PHYS"]["status"], "fail")
        self.assertIn("Damping", st["V-PHYS"]["detail"])


class MeshChanges(ForgeCase):
    with_game = False

    def test_only_edited_blends_build(self):
        from mrforge.build import mesh_packages
        from mrforge.util import save_json, sha256_file
        root = self.tmp / "proj"
        mesh = root / "work" / "mesh"
        mesh.mkdir(parents=True)
        pk = [f"Marvel/Content/x/SK_A{s}.uasset" for s in ("", "_Lobby")]
        save_json(mesh / "export.json", {"meshes": [{"package": p} for p in pk]})
        for p in pk:
            b = mesh / (Path(p).stem + ".blend")
            b.write_bytes(b"vanilla")
            save_json(mesh / (Path(p).stem + ".vanilla.json"), {"blend_sha256": sha256_file(b)})
        self.assertEqual(mesh_packages(root), [])
        self.assertEqual(mesh_packages(root, force=True), pk)
        (mesh / "SK_A_Lobby.blend").write_bytes(b"edited")
        self.assertEqual(mesh_packages(root), [pk[1]])

    def test_inflate_arguments_checked(self):
        from mrforge.mesh import inflate
        with self.assertRaises(UsageError):
            inflate(self.tmp, [], 1.2)
        with self.assertRaises(UsageError):
            inflate(self.tmp, ["spine_04"], 5.0)

    def test_chain_regions(self):
        self.assertEqual(PH.region_bones(["chest"], [], PH.CHAIN_REGIONS), ["L_Breast_01_Jnt", "R_Breast_01_Jnt"])
        self.assertEqual(len(PH.region_bones(["chest", "butt", "thighs"], [], PH.CHAIN_REGIONS)), 10)
        self.assertEqual(set(PH.CHAIN_REGIONS), set(PH.SPRING_REGIONS))



def spring_json(bones=("L_Breast_01_Jnt",), stiffness=80.0, wired=True):
    """Post-process CDO: input(1) -> L2C(2) -> springs -> C2L -> Root(0), shaped like a cooked spring blueprint."""
    from helpers import _node, _struct, _f
    nodes = [None, _node("AnimGraphNode_LinkedInputPose", "AnimNode_LinkedInputPose", "InputPose", -1),
             _node("AnimGraphNode_LocalToComponentSpace", "AnimNode_ConvertLocalToComponentSpace", "LocalPose", 1)]
    prev = 2
    for i, b in enumerate(bones):
        nodes.append(_node(f"AnimGraphNode_SpringBone_{i}", "AnimNode_SpringBone", "ComponentPose", prev,
                           [_struct("SpringBone", "BoneReference", [{"Name": "BoneName", "Value": b}]),
                            _f("SpringStiffness", stiffness), _f("SpringDamping", 6.0), _f("MaxDisplacement", 3.0)]))
        prev = len(nodes) - 1
    nodes.append(_node("AnimGraphNode_ComponentToLocalSpace", "AnimNode_ConvertComponentToLocalSpace", "ComponentPose", prev))
    nodes[0] = _node("AnimGraphNode_Root", "AnimNode_Root", "Result", len(nodes) - 1 if wired else 1)
    return {"NameMap": list(bones), "Exports": [{"ObjectName": "Post_X_C", "Data": []},
                                                {"ObjectName": "Default__Post_X_C", "Data": nodes}]}


class Springs(ForgeCase):
    with_game = False

    def _op(self, bones=("L_Breast_01_Jnt",), **kw):
        return {"op": "springs", "bones": list(bones), "params": PH.spring_params("reference", **kw)}

    def test_verify_springs(self):
        op = self._op(("L_Breast_01_Jnt", "R_Breast_01_Jnt"))
        self.assertEqual(PH.verify_springs(spring_json(("L_Breast_01_Jnt", "R_Breast_01_Jnt")), [op]), [])
        self.assertIn("R_Breast_01_Jnt missing", PH.verify_springs(spring_json(), [op])[0])
        self.assertIn("SpringStiffness", PH.verify_springs(spring_json(stiffness=50.0), [self._op()])[0])
        self.assertIn("does not feed", PH.verify_springs(spring_json(wired=False), [self._op()])[0])
        self.assertEqual(PH.verify(spring_json(), [op]), [])  # chain verifier ignores editor ops

    def test_spring_params(self):
        p = PH.spring_params("soft", damping=7)
        self.assertEqual((p["stiffness"], p["damping"], p["max_displacement"]), (50.0, 7.0, 4.0))
        self.assertEqual(p["rotate"], [False] * 3)
        with self.assertRaises(UsageError):
            PH.spring_params("wobbly")
        with self.assertRaises(UsageError):
            PH.spring_params(None, stiffness=0)
        for bad in (float("nan"), float("inf")):
            with self.assertRaises(UsageError):
                PH.spring_params(None, damping=bad)

    def test_compiler_pick_prefers_ue53_tested_toolsets(self):
        from mrforge.uepost import pick_compiler
        self.assertEqual(pick_compiler(["14.44.35207", "14.38.33130", "14.36.32532"]), "14.36.32532")
        self.assertEqual(pick_compiler(["14.44.35207", "14.38.33130"]), "14.38.33130")
        self.assertIsNone(pick_compiler(["14.44.35207", "14.52.37025"]))

    def test_regions(self):
        self.assertEqual(PH.region_bones(["butt"], ["L_ButtScale"]), ["L_ButtScale", "R_ButtScale"])
        thighs = PH.region_bones(["thighs"], [])
        self.assertIn("thigh_muscle_01_l", thighs)
        self.assertEqual(len(PH.region_bones(["chest", "butt", "thighs"], [])), 12)
        with self.assertRaises(UsageError):
            PH.region_bones(["belly"], [])
        with self.assertRaises(UsageError):
            PH.region_bones([], [])

    def test_unweighted_springs(self):
        from mrforge.uepost import unweighted
        arm = [{"name": "pelvis", "parent": None}, {"name": "thigh_l", "parent": "pelvis"},
               {"name": "calf_l", "parent": "thigh_l"}, {"name": "ik_spine", "parent": "pelvis"},
               {"name": "L_ButtScale", "parent": "thigh_l"}]
        weighted = {"pelvis", "calf_l", "L_ButtScale"}
        # thigh_l carries no weight itself but its children do: it moves skin, so it is allowed
        self.assertEqual(unweighted(["L_ButtScale", "thigh_l", "ik_spine"], arm, weighted), ["ik_spine"])

    def test_mesh_for(self):
        from mrforge.uepost import mesh_for
        m = {"hero_id": "1061", "skin_id": SKIN}
        self.assertTrue(mesh_for(f"Post_{SKIN}_Lobby_Physics", m).endswith(f"SK_1061_{SKIN}_Lobby.uasset"))
        self.assertTrue(mesh_for(f"Post_{SKIN}_Physics", m).endswith(f"SK_1061_{SKIN}.uasset"))


class SpringsCli(ForgeCase):
    def setUp(self):
        super().setUp()
        self.ready()
        code, d = self.cli("new", "Lobby Bounce", "--skin", SKIN, "--kind", "physics", "--out", str(self.tmp / "s"))
        self.root = Path(d["data"]["project"])
        self.cli("extract", "--physics", cwd=self.root)

    def test_springs_default_to_lobby_and_refuse_mixing(self):
        code, d = self.cli("phys", "springs", "--bone", "L_Breast_01_Jnt", "--bone", "R_Breast_01_Jnt", cwd=self.root)
        self.assertEqual(code, 0, d)
        self.assertEqual([x["asset"] for x in d["data"]["added"]], [f"Post_{SKIN}_Lobby_Physics"])
        code, d = self.cli("phys", "springs", "--bone", "L_Breast_01_Jnt", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "PHYS_BONE_ALREADY_SIMULATED")
        code, d = self.cli("phys", "add-chain", "--root", "X_Jnt", "--asset", f"Post_{SKIN}_Lobby_Physics", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "PHYS_ROUTE_MIX")
        code, d = self.cli("phys", "add-chain", "--root", "L_Breast_01_Jnt", cwd=self.root)  # in-match asset: fine
        self.assertEqual(code, 0, d)
        code, d = self.cli("phys", "springs", "--bone", "Y", "--asset", f"Post_{SKIN}_Physics", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "PHYS_ROUTE_MIX")

    def test_springs_by_region(self):
        code, d = self.cli("phys", "springs", "--region", "butt", "--region", "thighs", cwd=self.root)
        self.assertEqual(code, 0, d)
        bones = d["data"]["added"][0]["result"][0]["springs"]
        self.assertEqual(len(bones), 8)
        self.assertIn("R_ButtScale", bones)
        code, d = self.cli("phys", "springs", cwd=self.root)
        self.assertEqual(code, 2, d)

    def test_add_chain_by_region(self):
        code, d = self.cli("phys", "add-chain", "--region", "chest", "--region", "butt", cwd=self.root)
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["roots"], ["L_Breast_01_Jnt", "R_Breast_01_Jnt", "L_ButtScale", "R_ButtScale"])
        code, d = self.cli("phys", "add-chain", cwd=self.root)
        self.assertEqual(code, 2, d)


class RigRegions(ForgeCase):
    with_game = False
    # bone names read from the Mantis 1020800 skeleton (field report 2026-12-02)
    MANTIS = {"root", "pelvis", "SK_1020000_Leg_L_thigh_Bk_80_bs", "thigh_l", "thigh_r", "breast_l", "breast_r", "breast_l_end", "breast_r_end",
              "thigh_vol_ft_l", "thigh_vol_ft_r", "thigh_vol_bk_l", "thigh_vol_bk_r",
              "thigh_vol_ft_end_l", "thigh_vol_ft_end_r", "thigh_vol_bk_end_l", "thigh_vol_bk_end_r"}

    def test_regions_follow_the_skeleton(self):
        self.assertEqual(PH.region_bones(["chest"], [], None, self.MANTIS), ["breast_l", "breast_r"])
        self.assertEqual(PH.region_bones(["thighs"], [], None, self.MANTIS),
                         ["thigh_vol_ft_end_l", "thigh_vol_ft_end_r", "thigh_vol_bk_end_l", "thigh_vol_bk_end_r"])
        self.assertEqual(PH.region_bones(["thighs"], [], PH.CHAIN_REGIONS, self.MANTIS),
                         ["thigh_vol_ft_l", "thigh_vol_ft_r", "thigh_vol_bk_l", "thigh_vol_bk_r"])
        with self.assertRaises(ForgeError) as e:
            PH.region_bones(["butt"], [], PH.CHAIN_REGIONS, self.MANTIS)
        self.assertEqual(e.exception.code, "REGION_UNSUPPORTED_RIG")
        self.assertIn("--root", e.exception.fix)
        self.assertIn("thigh_vol_bk_end_l", e.exception.fix)  # candidates named
        self.assertNotIn("_bs", e.exception.fix)  # morph targets are not bones
        rig61 = set(PH.SPRING_REGIONS["chest"] + PH.SPRING_REGIONS["butt"])
        self.assertEqual(PH.region_bones(["chest"], [], PH.CHAIN_REGIONS, rig61), PH.CHAIN_REGIONS["chest"])
        self.assertEqual(PH.region_bones(["butt"], [], None, None), PH.SPRING_REGIONS["butt"])  # unknown rig: default


class NewLobby(ForgeCase):
    """A skin whose lobby mesh uses no post-process blueprint (Mantis 1020800): phys springs --new-lobby."""

    def setUp(self):
        super().setUp()
        fv = json.loads((self.paks / "fake_vanilla.json").read_text(encoding="utf-8"))
        fv["packages"] = {k: v for k, v in fv["packages"].items() if not k.endswith("_Lobby_Physics.uasset")}
        (self.paks / "fake_vanilla.json").write_text(json.dumps(fv), encoding="utf-8")
        self.ready()
        code, d = self.cli("new", "Lobby New", "--skin", SKIN, "--kind", "physics", "--out", str(self.tmp / "n"))
        self.root = Path(d["data"]["project"])
        self.cli("extract", "--physics", cwd=self.root)

    def test_new_lobby_flow(self):
        code, d = self.cli("phys", "springs", "--bone", "L_Breast_01_Jnt", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "PHYS_NO_LOBBY_ASSET")
        self.assertIn("--new-lobby", d["errors"][0]["fix"])
        code, d = self.cli("phys", "springs", "--new-lobby", "--bone", "L_Breast_01_Jnt", cwd=self.root)
        self.assertEqual(code, 0, d)
        key = f"Post_{SKIN}_Lobby_Physics"
        self.assertEqual(d["data"]["added"][0]["asset"], key)
        self.assertTrue(any("mesh export --lobby" in w for w in d["warnings"]))
        lk = json.loads((self.root / "vanilla.lock.json").read_text(encoding="utf-8"))
        self.assertTrue(lk["physics"][key]["new"])
        m = json.loads((self.root / "mrforge.json").read_text(encoding="utf-8"))
        pkg = lk["physics"][key]["package"]
        self.assertEqual((m["adds"], m["allow"]), ([pkg], [pkg]))
        self.assertIn("mesh", m["kinds"])
        code, d = self.cli("phys", "list", cwd=self.root)
        self.assertEqual(code, 0, d)
        self.assertTrue(next(a for a in d["data"]["assets"] if a["asset"] == key)["new"])
        code, d = self.cli("phys", "add-chain", "--root", "X_Jnt", "--asset", key, cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "PHYS_ROUTE_MIX")
        code, d = self.cli("build", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "NEW_LOBBY_NEEDS_MESH", d)
        code, d = self.cli("phys", "springs", "--new-lobby", cwd=self.root)  # again: idempotent registration
        self.assertEqual(code, 0, d)
        m = json.loads((self.root / "mrforge.json").read_text(encoding="utf-8"))
        self.assertEqual(m["adds"], [pkg])
        code, d = self.cli("rebase", cwd=self.root)
        self.assertEqual(code, 0, d)

    def test_build_cooks_the_lobby_mesh_with_the_new_blueprint(self):
        from mrforge import uebuild
        from mrforge.util import save_json, sha256_file
        self.cli("phys", "springs", "--new-lobby", "--bone", "L_Breast_01_Jnt", cwd=self.root)
        mesh = self.root / "work" / "mesh"
        mesh.mkdir(parents=True, exist_ok=True)
        lobby = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Meshes/SK_1061_{SKIN}_Lobby.uasset"
        save_json(mesh / "export.json", {"changelist": 4042190, "meshes": [{"package": lobby}]})
        b = mesh / f"SK_1061_{SKIN}_Lobby.blend"
        b.write_bytes(b"vanilla, unedited")
        save_json(mesh / f"SK_1061_{SKIN}_Lobby.vanilla.json", {"blend_sha256": sha256_file(b)})
        calls = []

        def fake_cook(root, groot, pkg, usmap, stage, postprocess=None):
            calls.append((pkg, postprocess))
            raise uebuild.ForgeError("STOP_TEST", "cook intercepted")

        old = uebuild._cook_one
        uebuild._cook_one = fake_cook
        try:
            code, d = self.cli("build", cwd=self.root)
        finally:
            uebuild._cook_one = old
        self.assertEqual(d["errors"][0]["code"], "STOP_TEST", d)
        self.assertEqual(calls, [(lobby, f"/Game/Marvel/Characters/1061/{SKIN}/Post_{SKIN}_Lobby_Physics")])

    def test_spring_weights_come_from_the_edited_mesh(self):
        """Lesson 2026-12-21: a rebuilt lobby body weighted Collar_001_A3, vanilla does not, and the build refused the
        spring because it read the vanilla mesh."""
        from mrforge import mesh as MESH, uepost
        from mrforge.util import save_json, sha256_file
        work = self.root / "work" / "mesh"
        work.mkdir(parents=True, exist_ok=True)
        blend = work / "SK_X_Lobby.blend"
        self.assertIsNone(uepost.edited_weights(self.root, "SK_X_Lobby"))
        blend.write_bytes(b"import")
        save_json(work / "SK_X_Lobby.vanilla.json", {"blend_sha256": sha256_file(blend)})
        self.assertIsNone(uepost.edited_weights(self.root, "SK_X_Lobby"))
        blend.write_bytes(b"rebuilt")
        old, MESH.run_blender = MESH.run_blender, lambda args: {"meshes": [{"weighted_groups": ["Collar_001_A3"]}, {"weighted_groups": ["head"]}]}
        try:
            self.assertEqual(uepost.edited_weights(self.root, "SK_X_Lobby"), {"Collar_001_A3", "head"})
        finally:
            MESH.run_blender = old

    def test_the_spring_build_judges_bones_by_the_mesh_the_mod_ships(self):
        """The build step itself up to Unreal: a bone only the edited body weights goes through, one only vanilla
        weights is refused, and without an edit vanilla decides."""
        from mrforge import tools as T, uebuild, uepost
        from mrforge.game import find_game
        key, stem = f"Post_{SKIN}_Lobby_Physics", f"SK_1061_{SKIN}_Lobby"
        work = self.root / "work" / "mesh"
        work.mkdir(parents=True, exist_ok=True)
        skin_dir = f"Marvel/Content/Marvel/Characters/1061/{SKIN}"
        mesh_pkg, rec = f"{skin_dir}/Meshes/{stem}.uasset", {"new": True, "package": f"{skin_dir}/{key}.uasset"}
        bones = [{"name": n, "parent": None} for n in ("only_edited", "only_vanilla")]

        def blender(args, **_):
            # "summary" reads the project's .blend, "fbx" the vanilla import of this build
            group = "only_edited" if args[0] == "summary" else "only_vanilla"
            return {"armatures": [{"bones": bones}], "meshes": [{"weighted_groups": [group]}]}

        def unreal(*a, **k):
            raise ForgeError("REACHED_UNREAL", "", "")

        def outcome(bone):
            with self.assertRaises(ForgeError) as e:
                uepost.build_postprocess(self.root, find_game(None)[0], key, rec, [{"op": "springs", "bones": [bone]}],
                                         self.tmp / "x.usmap", self.tmp / "stage")
            return e.exception.code

        with mock.patch("mrforge.mesh.run_blender", blender), mock.patch.object(uebuild, "run_ue", unreal), \
                mock.patch("mrforge.mesh.export_from_mod", lambda *a, **k: {mesh_pkg: self.tmp / "m.uemodel"}), \
                mock.patch.object(uepost, "ensure_anim_tools", dict), mock.patch.object(uebuild, "init_project"), \
                mock.patch.object(uebuild, "vanilla_refs", lambda *a: {"skeleton": "/Game/S_Skeleton", "postprocess": None}), \
                mock.patch.object(T, "require"), mock.patch.object(T, "tool_dir", lambda e: self.tmp):
            self.assertEqual((outcome("only_vanilla"), outcome("only_edited")), ("REACHED_UNREAL", "SPRING_BONE_UNWEIGHTED"))
            (work / f"{stem}.blend").write_bytes(b"rebuilt")
            self.assertEqual((outcome("only_edited"), outcome("only_vanilla")), ("REACHED_UNREAL", "SPRING_BONE_UNWEIGHTED"))

    def test_new_lobby_refused_when_the_game_has_one(self):
        fv = json.loads((self.paks / "fake_vanilla.json").read_text(encoding="utf-8"))
        fv["packages"][f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Post_{SKIN}_Lobby_Physics.uasset"] = {
            "kind": "json", "json": physics_json(with_kawaii=False)}
        (self.paks / "fake_vanilla.json").write_text(json.dumps(fv), encoding="utf-8")
        from mrforge import index
        index._LOADED.clear()
        index.build(self.paks, 4042190)
        code, d = self.cli("phys", "springs", "--new-lobby", "--bone", "L_Breast_01_Jnt", cwd=self.root)
        self.assertEqual(code, 2, d)
        self.assertIn("extract --physics", d["errors"][0]["fix"])


class NewMatch(ForgeCase):
    """A skin whose in-match mesh uses no post-process blueprint (lesson: a mech mesh with postprocess=null)."""

    def setUp(self):
        super().setUp()
        fv = json.loads((self.paks / "fake_vanilla.json").read_text(encoding="utf-8"))
        fv["packages"] = {k: v for k, v in fv["packages"].items() if not k.endswith(f"Post_{SKIN}_Physics.uasset")}
        (self.paks / "fake_vanilla.json").write_text(json.dumps(fv), encoding="utf-8")
        self.ready()
        code, d = self.cli("new", "Match New", "--skin", SKIN, "--kind", "physics", "--out", str(self.tmp / "n"))
        self.root = Path(d["data"]["project"])

    def test_new_match_flow(self):
        from mrforge import uebuild
        from mrforge.util import save_json, sha256_file
        code, d = self.cli("phys", "springs", "--new-match", "--new-lobby", "--bone", "B", cwd=self.root)
        self.assertEqual(code, 2, d)
        code, d = self.cli("phys", "springs", "--new-match", "--bone", "L_Breast_01_Jnt", cwd=self.root)
        self.assertEqual(code, 0, d)
        key = f"Post_{SKIN}_Physics"
        self.assertEqual(d["data"]["added"][0]["asset"], key)
        self.assertTrue(any(f"--mesh SK_1061_{SKIN}" in w for w in d["warnings"]), d["warnings"])
        lk = json.loads((self.root / "vanilla.lock.json").read_text(encoding="utf-8"))
        self.assertTrue(lk["physics"][key]["new"])
        code, d = self.cli("build", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "NEW_POST_NEEDS_MESH", d)
        mesh = self.root / "work" / "mesh"
        mesh.mkdir(parents=True, exist_ok=True)
        game = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Meshes/SK_1061_{SKIN}.uasset"
        save_json(mesh / "export.json", {"changelist": 4042190, "meshes": [{"package": game}]})
        b = mesh / f"SK_1061_{SKIN}.blend"
        b.write_bytes(b"vanilla, unedited")
        save_json(mesh / f"SK_1061_{SKIN}.vanilla.json", {"blend_sha256": sha256_file(b)})
        calls = []

        def fake_cook(root, groot, pkg, usmap, stage, postprocess=None):
            calls.append((pkg, postprocess))
            raise uebuild.ForgeError("STOP_TEST", "cook intercepted")

        old = uebuild._cook_one
        uebuild._cook_one = fake_cook
        try:
            code, d = self.cli("build", cwd=self.root)
        finally:
            uebuild._cook_one = old
        self.assertEqual(d["errors"][0]["code"], "STOP_TEST", d)
        self.assertEqual(calls, [(game, f"/Game/Marvel/Characters/1061/{SKIN}/Post_{SKIN}_Physics")])
