"""Whole loop through the CLI with tool shims: new -> extract -> edit -> build -> validate -> package -> deploy."""
import json
import unittest
import zipfile
from pathlib import Path

from helpers import CL, SKIN, ForgeCase, fake_mod


class Pipeline(ForgeCase):
    def setUp(self):
        super().setUp()
        self.ready()
        code, d = self.cli("new", "Red Cat", "--skin", SKIN, "--kind", "texture,material", "--out", str(self.tmp / "proj (1)"),
                           "--description", "test mod")
        self.assertEqual(code, 0, d)
        self.root = Path(d["data"]["project"])

    def run_cli(self, *a):
        return self.cli(*a, cwd=self.root)

    def test_texture_and_material_loop(self):
        code, d = self.run_cli("extract", "--textures", "T_*_Body_01_*", "--materials")
        self.assertEqual(code, 0, d)
        self.assertEqual((d["data"]["textures"], d["data"]["materials"]), (3, 2))
        code, d = self.run_cli("tex", "list")
        self.assertEqual(len(d["data"]["textures"]), 3)
        code, d = self.run_cli("build")
        self.assertEqual(d["errors"][0]["code"], "NOTHING_TO_BUILD")
        code, d = self.run_cli("tex", "hue", f"T_{SKIN}_Body_01_D", "--shift", "120")
        self.assertEqual(code, 0, d)
        code, d = self.run_cli("mat", "set", f"MI_{SKIN}_Body_01", "BaseTint", "#ff0000")
        self.assertEqual(code, 0, d)
        self.assertEqual(len(d["data"]["set"]), 2)  # game + Lobby copy
        code, d = self.run_cli("mat", "set", f"MI_{SKIN}_Body_01", "NormalIntensity", "0.25")
        self.assertEqual(d["errors"][0]["code"], "PARAM_NOT_FOUND")
        self.assertIn("--add", d["errors"][0]["fix"])
        code, d = self.run_cli("mat", "set", f"MI_{SKIN}_Body_01", "NormalIntensity", "0.25", "--add")
        self.assertEqual(code, 0, d)
        self.assertTrue(all(x["added"] for x in d["data"]["set"]))
        code, d = self.run_cli("tex", "sheet")
        self.assertTrue(Path(d["data"]["sheet"]).is_file())
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["packages"], 3)  # 1 texture + 2 materials, nothing else staged
        rc = json.loads((self.root / "dist" / "receipt.json").read_text(encoding="utf-8"))
        for k in ("changelist", "usmap_sha256", "tools", "staged_packages", "inputs", "outputs", "pack_argv"):
            self.assertTrue(rc.get(k), k)
        self.assertEqual(rc["options"], {"obfuscate": False, "strip": False, "encrypt": False})
        code, d = self.run_cli("validate")
        self.assertEqual(code, 0, d)
        st = {r["rule"]: r["status"] for r in d["data"]["rules"]}
        for rule in ("V-NAME", "V-FLAGS", "V-PATHS", "V-LEAK", "V-STALE", "V-RECEIPT", "V-TEX", "V-MAT", "V-CONFLICT"):
            self.assertEqual(st[rule], "pass", (rule, d["data"]["rules"]))
        self.assertEqual(d["data"]["tiers"]["load"], "not_run")
        code, d = self.run_cli("package")
        self.assertEqual(code, 0, d)
        z1 = Path(d["data"]["zip"]).read_bytes()
        code, d2 = self.run_cli("package")
        self.assertEqual(Path(d2["data"]["zip"]).read_bytes(), z1)
        names = zipfile.ZipFile(d["data"]["zip"]).namelist()
        self.assertEqual(names, ["RedCat/README.txt", "RedCat/RedCat_9999999_P.pak", "RedCat/RedCat_9999999_P.ucas",
                                 "RedCat/RedCat_9999999_P.utoc"])

    def _built(self):
        self.run_cli("extract", "--textures", "T_*_Body_01_D")
        self.run_cli("tex", "tint", f"T_{SKIN}_Body_01_D", "--color", "#00ff00")
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)

    def _rules(self):
        code, d = self.run_cli("validate")
        return code, {r["rule"]: r for r in d["data"]["rules"]}

    def test_failed_build_marks_dist_incomplete(self):
        # Lesson: a build failed in the cook, yet validate and package passed on the older container in dist/.
        self._built()
        from mrforge import build as B
        self.run_cli("tex", "tint", f"T_{SKIN}_Body_01_D", "--color", "#0000ff")
        old = B.run_tool

        def failing(name, argv, **kw):
            if name == "uassettool" and argv and argv[0] == "inject_texture":  # fails before dist/ is touched
                return {"rc": 1, "stdout": "", "stderr": "inject broke", "argv": [name] + argv}
            return old(name, argv, **kw)
        B.run_tool = failing
        try:
            code, d = self.run_cli("build")
        finally:
            B.run_tool = old
        self.assertEqual(d["errors"][0]["code"], "INJECT_FAILED", d)
        self.assertTrue((self.root / "dist" / "RedCat_9999999_P.utoc").is_file())  # the older build is still there
        st = json.loads((self.root / "dist" / "build-state.json").read_text(encoding="utf-8"))
        self.assertEqual(st["state"], "failed")
        self.assertIn("INJECT_FAILED", st["error"])
        code, r = self._rules()
        self.assertEqual(code, 1)
        self.assertEqual(r["V-BUILD"]["status"], "fail")
        code, d = self.run_cli("package")
        self.assertEqual(d["errors"][0]["code"], "BUILD_INCOMPLETE", d)
        code, d = self.run_cli("deploy")
        self.assertEqual(d["errors"][0]["code"], "BUILD_INCOMPLETE", d)
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)
        self.assertFalse((self.root / "dist" / "build-state.json").exists())
        code, r = self._rules()
        self.assertEqual((r["V-BUILD"]["status"], r["V-INPUTS"]["status"]), ("pass", "pass"))

    def test_v_inputs_fails_after_an_edit(self):
        self._built()
        self.run_cli("tex", "tint", f"T_{SKIN}_Body_01_D", "--color", "#0000ff")
        code, r = self._rules()
        self.assertEqual(r["V-INPUTS"]["status"], "fail")
        self.assertIn("work/textures", r["V-INPUTS"]["detail"])

    def test_v_paths_misspelled_fails(self):
        self._built()
        utoc = self.root / "dist" / "RedCat_9999999_P.utoc"
        c = json.loads(utoc.read_text(encoding="utf-8"))
        bad = c["packages"][0].replace("T_", "T_Typo_")
        c["files"][bad] = c["files"].pop(c["packages"][0])
        c["packages"] = [bad]
        utoc.write_text(json.dumps(c), encoding="utf-8")
        code, r = self._rules()
        self.assertEqual(code, 1)
        self.assertEqual(r["V-PATHS"]["status"], "fail")
        self.assertEqual(r["V-RECEIPT"]["status"], "fail")

    def test_v_leak_and_flags(self):
        self._built()
        utoc = self.root / "dist" / "RedCat_9999999_P.utoc"
        c = json.loads(utoc.read_text(encoding="utf-8"))
        c["packages"].append(f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Post_{SKIN}_Physics.uasset")
        c["flags"].append("Encrypted")
        utoc.write_text(json.dumps(c), encoding="utf-8")
        code, r = self._rules()
        self.assertEqual(r["V-LEAK"]["status"], "fail")
        self.assertEqual(r["V-FLAGS"]["status"], "fail")

    def test_v_name_and_stale(self):
        self._built()
        rc = self.root / "dist" / "receipt.json"
        d = json.loads(rc.read_text(encoding="utf-8"))
        d["changelist"] = CL - 1
        rc.write_text(json.dumps(d), encoding="utf-8")
        code, r = self._rules()
        self.assertEqual(r["V-STALE"]["status"], "fail")
        (self.root / "dist" / "RedCat_9999999_P.ucas").unlink()
        code, r = self._rules()
        self.assertEqual(r["V-NAME"]["status"], "fail")

    def test_conflict_warning(self):
        self._built()
        fake_mod(self.mods_dir, "AAA-other", "Other_9999999_P",
                 [f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Textures/T_{SKIN}_Body_01_D.uasset"])
        code, r = self._rules()
        self.assertEqual(code, 0)
        self.assertEqual(r["V-CONFLICT"]["status"], "warn")

    def test_conflict_with_another_forge_project_and_not_with_itself(self):
        self._built()
        from mrforge import deploy as D
        D.deploy(self.root, running=False)
        code, r = self._rules()
        self.assertEqual(r["V-CONFLICT"]["status"], "pass", r["V-CONFLICT"])  # own deploy folder is not a conflict
        fake_mod(self.mods_dir, "ZZZ-mrforge-other-project", "Other_9999999_P",
                 [f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Textures/T_{SKIN}_Body_01_D.uasset"])
        code, r = self._rules()
        self.assertEqual(r["V-CONFLICT"]["status"], "warn")
        self.assertIn("ZZZ-mrforge-other-project", r["V-CONFLICT"]["detail"])
        code, d = self.run_cli("conflicts", "--mine")
        self.assertEqual(code, 0, d)
        self.assertEqual([c["mods"] for c in d["data"]["conflicts"]], [["ZZZ-mrforge-other-project/Other_9999999_P"]])

    def test_conflicts_project_counts_mesh_and_built_packages(self):
        mesh_pkg = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Meshes/SK_1061_{SKIN}.uasset"
        from mrforge.util import save_json
        save_json(self.root / "work" / "mesh" / "export.json", {"meshes": [{"package": mesh_pkg}]})
        fake_mod(self.mods_dir, "AAA-body", "Body_9999999_P", [mesh_pkg])
        code, d = self.run_cli("conflicts", "--mine")
        self.assertEqual(code, 0, d)
        self.assertEqual([c["package"] for c in d["data"]["conflicts"]], [mesh_pkg])

    def _patch_without(self, *stems):
        """A game patch that deletes vanilla packages (S11.5 removed T_1032304_Head_N)."""
        fv_path = self.paks / "fake_vanilla.json"
        fv = json.loads(fv_path.read_text(encoding="utf-8"))
        fv["packages"] = {k: v for k, v in fv["packages"].items() if Path(k).stem not in stems}
        fv_path.write_text(json.dumps(fv), encoding="utf-8")
        return self.patch_game()

    def test_rebase_drops_gone_unedited_package(self):
        self._built()  # Body_01_D tinted
        self.run_cli("extract", "--textures", "T_*_Body_01_N")
        gone = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Textures/T_{SKIN}_Body_01_N.uasset"
        new = self._patch_without(f"T_{SKIN}_Body_01_N")
        code, d = self.run_cli("rebase")
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["packages"]["dropped_unedited"], [gone])
        self.assertTrue(any(f"T_{SKIN}_Body_01_N" in w for w in d["warnings"] + d["data"].get("warnings", [])), d)
        lk = json.loads((self.root / "vanilla.lock.json").read_text(encoding="utf-8"))
        self.assertNotIn(gone, lk["packages"])
        self.assertNotIn(f"T_{SKIN}_Body_01_N", lk["textures"])
        self.assertEqual(lk["changelist"], new)
        code, d = self.run_cli("build")
        self.assertEqual(code, 0, d)

    def test_rebase_refuses_gone_edited_package(self):
        self._built()  # Body_01_D tinted
        self._patch_without(f"T_{SKIN}_Body_01_D")
        code, d = self.run_cli("rebase")
        self.assertEqual(d["errors"][0]["code"], "REBASE_PACKAGE_GONE", d)
        self.assertIn(f"T_{SKIN}_Body_01_D", d["errors"][0]["message"])

    def test_conflicts_name_the_predicted_winner(self):
        self._built()
        pkg = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Textures/T_{SKIN}_Body_01_D.uasset"
        fake_mod(self.mods_dir, "AAA-other", "Other_9999999_P", [pkg])
        code, d = self.run_cli("conflicts", "--mine")
        row = d["data"]["conflicts"][0]
        self.assertEqual((row["predicted_winner"], row["ours_wins"]), ("000-mrforge-red-cat/RedCat_9999999_P", True))
        self.assertIn("earlier-sorted", row["basis"])
        fake_mod(self.mods_dir, "zzz-last", "Eight_99999999_P", [pkg])  # one nine more beats any folder name
        code, d = self.run_cli("conflicts", "--mine")
        row = d["data"]["conflicts"][0]
        self.assertEqual((row["predicted_winner"], row["ours_wins"]), ("zzz-last/Eight_99999999_P", False))
        self.assertEqual(row["mods"], ["AAA-other/Other_9999999_P", "zzz-last/Eight_99999999_P"])
        self.assertTrue(any("zzz-last" in w and "out of ~mods" in w for w in d["warnings"]), d["warnings"])
        code, r = self._rules()
        self.assertIn("predicted winner zzz-last/Eight_99999999_P", r["V-CONFLICT"]["detail"])

    def test_predicted_order_is_the_measured_mount_list(self):
        # Order of a real Galacta.log (highest priority first): eight nines, nine nines, seven nines, then 9999998;
        # within one number the earlier path, whatever its case.
        from mrforge.mods import predicted_order
        log = ["AAL/A_99999999_P", "zz/B_99999999_P", "AAA/C_999999999_P", "AA0-mrforge-x/X_9999999_P",
               "AEM/BlackWidow_9999999_P", "AEM/BW_Suit_9999999_P", "ZZZ-mrforge-y/Y_9999999_P", "AAE/D_9999998_P", "AAA/plain"]
        self.assertEqual(predicted_order(sorted(log)), list(reversed(log)))

    def test_deploy_undeploy_exact(self):
        self._built()
        foreign = fake_mod(self.mods_dir, "AAA-keep", "Keep_9999999_P", ["Marvel/Content/a.uasset"])
        before = sorted(str(p) for p in self.mods_dir.rglob("*"))
        from mrforge import deploy as D
        with self.assertRaises(Exception) as cm:
            D.deploy(self.root, running=True)
        self.assertEqual(cm.exception.code, "GAME_RUNNING")
        r = D.deploy(self.root, running=False)
        self.assertTrue(Path(r["folder"]).name.startswith("000-mrforge-red-cat"))
        self.assertEqual(r["warnings"], [])
        self.assertEqual(len(r["files"]), 3)
        self.assertTrue(D.status()["deployed"][0]["intact"])
        D.undeploy("red-cat", running=False)
        self.assertEqual(sorted(str(p) for p in self.mods_dir.rglob("*")), before)
        self.assertTrue((foreign / "Keep_9999999_P.utoc").is_file())

    def test_undeploy_keeps_changed_file(self):
        self._built()
        from mrforge import deploy as D
        r = D.deploy(self.root, running=False)
        Path(r["files"][0]).write_bytes(b"user changed this")
        u = D.undeploy("red-cat", running=False)
        self.assertEqual(len(u["kept"]), 1)
        self.assertFalse(u["folder_removed"])

    def test_a_deploy_built_for_another_game_build_is_named(self):
        from mrforge import deploy as D
        from mrforge.doctor import game_checks
        self._built()
        D.deploy(self.root, running=False)
        row = lambda: next(c for c in game_checks(None, False)[0] if c["id"] == "deployed_builds")  # noqa: E731
        self.assertEqual(row()["status"], "ok")
        rec = json.loads(D.receipt_path("red-cat").read_text(encoding="utf-8"))
        rec.pop("changelist")  # a receipt from before 1.13.0: the project's build receipt tells
        D.receipt_path("red-cat").write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(D.status()["deployed"][0]["built_for"], CL)
        self.patch_game()
        self.assertEqual(row()["status"], "warn")
        self.assertIn(f"red-cat ({CL})", row()["detail"])
        code, d = self.run_cli("check-load")
        self.assertTrue(any(str(CL) in w and "crash" in w for w in d["warnings"]), d["warnings"])
        self.assertIn(f"built for game build {CL}", D.deploy(self.root, running=False)["warnings"][0])

    def test_a_rejected_build_is_not_deployed_or_packaged(self):
        from mrforge import build as B
        from mrforge import deploy as D
        self._built()
        B._mark(self.root, "rejected", "SK_X: physics reference lost")
        for call in (lambda **k: D.deploy(self.root, running=False, **k),
                     lambda **k: __import__("mrforge.package", fromlist=["run"]).run(self.root, **k)):
            with self.assertRaises(Exception) as cm:
                call()
            self.assertEqual(cm.exception.code, "BUILD_REJECTED")
            self.assertIn("physics reference lost", cm.exception.message)
            self.assertTrue(call(accept_failed="looked at in game"))
        self.assertEqual(json.loads(D.receipt_path("red-cat").read_text(encoding="utf-8"))["accepted_failed_check"],
                         "looked at in game")
        B._mark(self.root, "failed", "PACK_FAILED")  # an older dist/ is never accepted
        with self.assertRaises(Exception) as cm:
            D.deploy(self.root, running=False, accept_failed="x")
        self.assertEqual(cm.exception.code, "BUILD_INCOMPLETE")

    def test_extract_and_rebase_recreate_missing_work_folders(self):
        import shutil
        self.run_cli("extract", "--textures", "T_*_Body_01_D", "--materials")
        shutil.rmtree(self.root / "work" / "textures")
        shutil.rmtree(self.root / "work" / "materials")
        self.patch_game()
        code, d = self.run_cli("rebase")
        self.assertEqual(code, 0, d)
        self.assertTrue((self.root / "work" / "textures" / f"T_{SKIN}_Body_01_D.png").is_file())

    def test_a_failed_rebase_leaves_the_project_on_its_old_build(self):
        from unittest import mock
        self._built()
        self.patch_game()
        before = (self.root / "mrforge.json").read_bytes()
        with mock.patch("mrforge.rebase._sounds", side_effect=RuntimeError("stop")):
            for _ in range(2):
                self.assertEqual(self.run_cli("rebase")[0], 1)
        self.assertEqual((self.root / "mrforge.json").read_bytes(), before)
        code, d = self.run_cli("rebase")
        self.assertEqual(code, 0, d)
        m = json.loads((self.root / "mrforge.json").read_text(encoding="utf-8"))
        self.assertEqual([(x["from"], x["to"]) for x in m["rebased"]], [(CL, CL + 1000)])

    def test_the_old_prefix_and_leftover_copies(self):
        import shutil

        from mrforge import deploy as D
        from mrforge.home import config, home, save_config
        self._built()
        (home() / "config.json").write_text(json.dumps({"game": None, "deploy_prefix": "ZZZ"}), encoding="utf-8")
        self.assertEqual(config()["deploy_prefix"], "000")  # setup of 1.12.0 saved its default
        self.assertNotIn("projects_root", json.loads((home() / "config.json").read_text(encoding="utf-8")))
        save_config({"ue_root": "x"})
        self.assertNotIn("projects_root", json.loads((home() / "config.json").read_text(encoding="utf-8")))
        first = D.deploy(self.root, prefix="ZZZ", running=False)
        copy = self.tmp / "copy"
        shutil.copytree(first["folder"], copy)
        second = D.deploy(self.root, running=False)
        self.assertFalse(Path(first["folder"]).exists())
        self.assertEqual(second["warnings"], [])
        shutil.copytree(copy, first["folder"])  # a copy no receipt knows
        self.assertIn("ZZZ-mrforge-red-cat", D.deploy(self.root, running=False)["warnings"][0])
        code, d = self.run_cli("conflicts", "--mine")
        self.assertTrue(any("2 times" in w for w in d["warnings"]), d["warnings"])

    def test_schema_rule_sees_a_blueprint_edited_from_old_bytes(self):
        from mrforge import index as I
        from mrforge.game import find_game
        from mrforge.uat import extract_vanilla, pattern_for
        from mrforge.validate import _schema_rule
        base = f"Marvel/Content/Marvel/Characters/1061/{SKIN}"
        bp, tex = f"{base}/Post_{SKIN}_Physics.uasset", f"{base}/Textures/T_{SKIN}_Body_01_D.uasset"
        raw = self.root / "vanilla" / "raw"
        extract_vanilla(self.paks, raw, [pattern_for(bp), pattern_for(tex)])

        def rules(doc, pkgs=(bp, tex)):
            stage = self.tmp / "stage"
            f = stage / bp
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"".join(n.encode() + b"\0" for n in doc["NameMap"]))  # the name table
            f.with_suffix(".uexp").write_text(json.dumps(doc), encoding="utf-8")
            from mrforge.tools import run_tool
            run_tool("uassettool", ["create_mod_iostore", str(self.tmp / "m"), str(stage)])
            r = _schema_rule(self.root, self.tmp / "m.utoc", I.load(CL), list(pkgs), find_game(None)[0], CL)
            return {x["rule"]: x for x in r}
        doc = json.loads((raw / bp).with_suffix(".uexp").read_text(encoding="utf-8"))
        self.assertEqual({k: v["status"] for k, v in rules(doc).items()}, {"V-SCHEMA": "pass", "V-NAMES": "pass"})
        self.assertEqual(rules(doc, [tex]), {})  # textures stay byte-identical over a patch: nothing to compare
        path = "/Game/Mod/SK_1042_1042001"
        named = {**doc, "Soft": path, "NameMap": doc["NameMap"] + [path]}
        self.assertEqual(rules(named)["V-NAMES"]["status"], "fail")
        named["NameMap"][-1] = "/Game/Mod/SK_1042"  # the base alone is right, though it ends in digits itself
        self.assertEqual(rules(named)["V-NAMES"]["status"], "pass")
        named["NameMap"][-1] = path  # the game's own packages hold imported names whole as well
        self.assertEqual(rules({**named, "Imports": [{"ObjectName": path}]})["V-NAMES"]["status"], "pass")
        with open((raw / bp).with_suffix(".uexp"), "ab") as f:
            f.write(b" ")
        r = rules(doc)["V-SCHEMA"]
        self.assertEqual(r["status"], "fail")
        self.assertIn(f"Post_{SKIN}_Physics.uexp", r["detail"])
        (raw / bp).unlink()
        self.assertEqual(rules(doc)["V-SCHEMA"]["status"], "warn")

    def test_extract_rejects_unknown_package(self):
        code, d = self.run_cli("extract", "--package", "Marvel/Content/Marvel/Characters/1061/9999999/Nope.uasset")
        self.assertEqual(d["errors"][0]["code"], "PACKAGE_NOT_IN_BUILD")


class CheckLoad(ForgeCase):
    def test_signatures_and_confirm(self):
        logs = self.tmp / "logs" / "Logs"
        logs.mkdir(parents=True)
        (logs / "2026.11.15-1.log").write_text("LogInit: ok\nLogPakFile: Error: Failed to mount ../~mods/X/RedCat_9999999_P.utoc\n"
                                               "LogX: RedCat_9999999_P mounted\nFatal error: boom\n", encoding="utf-8")
        self.ready()
        code, d = self.cli("new", "Red Cat", "--skin", SKIN, "--out", str(self.tmp / "p"))
        root = d["data"]["project"]
        code, d = self.cli("check-load", "--project", root)
        self.assertEqual(code, 0, d)
        sigs = {s["signature"] for s in d["data"]["logs"][0]["signatures"]}
        self.assertEqual(sigs, {"PAK_MOUNT_FAILED", "FATAL"})
        self.assertEqual(len(d["data"]["logs"][0]["mentions_of_mod"]), 2)
        code, d = self.cli("check-load", "--project", root, "--confirm", "red suit visible in lobby")
        m = json.loads((Path(root) / "mrforge.json").read_text(encoding="utf-8"))
        self.assertEqual(m["evidence"][0]["tier"], "load")


class TextureFolderNames(unittest.TestCase):
    def test_extract_selects_singular_texture_folder(self):
        # About a third of the skins (Storm's default 1015001 among them) keep textures in "Texture/" (and some
        # materials in "Material/"), not the plural; extract once matched nothing for them.
        from mrforge.extract import select
        paths = ["Marvel/Content/Marvel/Characters/1015/1015001/Texture/T_1015001_Body_D.uasset",
                 "Marvel/Content/Marvel/Characters/1015/1015001/Texture/T_1015001_Head_D.uasset",
                 "Marvel/Content/Marvel/Characters/1061/1061303/Textures/T_1061303_Body_01_D.uasset",
                 "Marvel/Content/Marvel/Characters/1015/1015001/Material/MI_1015001_Body.uasset"]
        idx = {"containers": ["c"], "packages": {p: [0, 1, 10, 20] for p in paths}}
        idx["_lower"] = {p.lower(): p for p in paths}
        chosen = [c["path"] for c in select(idx, "1015001", ["T_1015001_Body_*"], False, False, None, False)]
        self.assertEqual(chosen, [paths[0]])
        chosen = [c["path"] for c in select(idx, "1061303", ["T_*_Body_*"], False, False, None, False)]
        self.assertEqual(chosen, [paths[2]])
        chosen = [c["path"] for c in select(idx, "1015001", None, True, False, None, False)]
        self.assertEqual(chosen, [paths[3]])


class VariantZip(ForgeCase):
    """mrforge variant: one deterministic zip, default triple at the root + options/<name>/ swap-in."""

    def setUp(self):
        super().setUp()
        self.ready()
        code, d = self.cli("new", "Two Looks", "--skin", SKIN, "--out", str(self.tmp / "vp"), "--description", "two looks")
        self.assertEqual(code, 0, d)
        self.root = Path(d["data"]["project"])

    def _triple(self, folder: str, stem: str, tag: bytes):
        d = self.tmp / folder
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{stem}.utoc").write_bytes(b"U" + tag)
        (d / f"{stem}.ucas").write_bytes(b"C" + tag)
        (d / f"{stem}.pak").write_bytes(b"P" + tag)
        return d

    def run_cli(self, *a):
        return self.cli(*a, cwd=self.root)

    def test_default_and_option_zip_is_deterministic(self):
        a = self._triple("A", "ModA", b"A")
        b = self._triple("B", "ModB", b"B")
        code, d = self.run_cli("variant", "--default", str(a), "--option", f"peek={b}")
        self.assertEqual(code, 0, d)
        pak = d["data"]["default"]
        names = zipfile.ZipFile(d["data"]["zip"]).namelist()
        self.assertIn(f"{pak}/ModA.utoc", names)
        self.assertIn(f"{pak}/ModA.ucas", names)
        self.assertIn(f"{pak}/options/peek/ModB.utoc", names)
        self.assertIn(f"{pak}/options/peek/README.txt", names)
        self.assertIn(f"{pak}/README.txt", names)
        code2, d2 = self.run_cli("variant", "--default", str(a), "--option", f"peek={b}")
        self.assertEqual(d["data"]["sha256"], d2["data"]["sha256"])  # byte-identical on rerun

    def test_variant_needs_an_option(self):
        a = self._triple("A", "ModA", b"A")
        code, d = self.run_cli("variant", "--default", str(a))
        self.assertEqual(code, 1)
        self.assertEqual(d["errors"][0]["code"], "VARIANT_NO_OPTIONS")

    def test_variant_rejects_malformed_option(self):
        a = self._triple("A", "ModA", b"A")
        code, d = self.run_cli("variant", "--default", str(a), "--option", "peek")  # no =DIR
        self.assertEqual(code, 1)
        self.assertEqual(d["errors"][0]["code"], "VARIANT_BAD_OPTION")

    def test_variant_creates_dist_when_absent(self):
        # variant can assemble external triples before any build: dist/ may not exist yet.
        import shutil
        shutil.rmtree(self.root / "dist", ignore_errors=True)
        a = self._triple("A", "ModA", b"A")
        b = self._triple("B", "ModB", b"B")
        code, d = self.run_cli("variant", "--default", str(a), "--option", f"peek={b}")
        self.assertEqual(code, 0, d)
        self.assertTrue(Path(d["data"]["zip"]).is_file())

    def _dist_triple(self, tag: bytes):
        from mrforge import project as P
        name = P.manifest(self.root)["pak_name"]
        dist = self.root / "dist"
        dist.mkdir(parents=True, exist_ok=True)
        for ext, pre in ((".utoc", b"U"), (".ucas", b"C"), (".pak", b"P")):
            (dist / f"{name}_9999999_P{ext}").write_bytes(pre + tag)
        return name

    def test_variant_reports_entry_hashes(self):
        # Callers hash-compare the shipped zip against dist/deployed files; the command reports each triple file's hash.
        import hashlib
        a = self._triple("A", "ModA", b"A")
        b = self._triple("B", "ModB", b"B")
        code, d = self.run_cli("variant", "--default", str(a), "--option", f"peek={b}")
        self.assertEqual(code, 0, d)
        files = d["data"]["files"]
        with zipfile.ZipFile(d["data"]["zip"]) as zf:
            for entry, want in files.items():
                self.assertEqual(hashlib.sha256(zf.read(entry)).hexdigest(), want, entry)
        self.assertTrue(any(e.endswith("options/peek/ModB.ucas") for e in files), files)

    def test_variant_warns_when_default_differs_from_dist(self):
        # A stale --default capture ships the previous version as the new default while validate (dist-only) passes.
        self._dist_triple(b"D")
        a = self._triple("A", "ModA", b"A")
        b = self._triple("B", "ModB", b"B")
        code, d = self.run_cli("variant", "--default", str(a), "--option", f"peek={b}")
        self.assertEqual(code, 0, d)
        self.assertTrue(any("dist" in w for w in d["warnings"]), d["warnings"])
        # the same bytes as dist: no warning
        a2 = self._triple("A2", "ModA", b"D")
        code, d = self.run_cli("variant", "--default", str(a2), "--option", f"peek={b}")
        self.assertEqual(code, 0, d)
        self.assertFalse(any("dist" in w for w in d["warnings"]), d["warnings"])
        self.assertTrue(any(e.endswith("/ModA.utoc") for e in d["data"]["files"]), d["data"]["files"])


class SameNamedTextures(ForgeCase):
    """Lesson: textures with one name in different folders (1042001 T_1042001_Weapon_D x3) collapsed into one lock
    entry, so edits went to whichever folder was extracted last."""

    def setUp(self):
        super().setUp()
        from helpers import BASE, vanilla_packages
        pk = vanilla_packages()
        tex = dict(pk[f"{BASE}/Textures/T_{SKIN}_Body_01_D.uasset"])
        for folder in ("SpiderMine", "SpiderNest"):
            pk[f"{BASE}/Weapons/{folder}/Texture/T_{SKIN}_Weapon_D.uasset"] = tex
        (self.paks / "fake_vanilla.json").write_text(json.dumps({"packages": pk}), encoding="utf-8")
        self.ready()
        code, d = self.cli("new", "Same", "--skin", SKIN, "--kind", "texture", "--out", str(self.tmp / "same"))
        self.root = Path(d["data"]["project"])

    def test_keys_stay_apart_and_bare_name_is_ambiguous(self):
        code, d = self.cli("extract", "--textures", f"T_{SKIN}_Weapon_D", cwd=self.root)
        self.assertEqual((code, d["data"]["textures"]), (0, 2), d)
        lk = json.loads((self.root / "vanilla.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(lk["textures"]), [f"Weapons/SpiderMine/Texture/T_{SKIN}_Weapon_D",
                                                  f"Weapons/SpiderNest/Texture/T_{SKIN}_Weapon_D"])
        self.assertEqual(len({r["work_png"] for r in lk["textures"].values()}), 2)
        code, d = self.cli("tex", "hue", f"T_{SKIN}_Weapon_D", "--shift", "90", cwd=self.root)
        self.assertEqual(d["errors"][0]["code"], "TEXTURE_AMBIGUOUS", d)
        code, d = self.cli("tex", "hue", f"SpiderMine/Texture/T_{SKIN}_Weapon_D", "--shift", "90", cwd=self.root)
        self.assertEqual(code, 0, d)
        code, d = self.cli("tex", "list", cwd=self.root)
        self.assertEqual([t["changed"] for t in d["data"]["textures"]], [True, False])
        code, d = self.cli("build", cwd=self.root)
        self.assertEqual(code, 0, d)
        self.assertEqual(d["data"]["textures"], [f"Weapons/SpiderMine/Texture/T_{SKIN}_Weapon_D"])
        # a later extract keeps the existing keys and adds the body texture under its bare name
        code, d = self.cli("extract", "--textures", f"T_{SKIN}_*_D", cwd=self.root)
        lk = json.loads((self.root / "vanilla.lock.json").read_text(encoding="utf-8"))
        self.assertIn(f"T_{SKIN}_Body_01_D", lk["textures"])
        self.assertEqual(len(lk["textures"]), 3)

    def test_existing_bare_key_is_kept(self):
        from mrforge.extract import texture_keys
        a = f"{BASE_}/Weapons/SpiderNest/Texture/T_x_D.uasset"
        b = f"{BASE_}/Weapons/SpiderMine/Texture/T_x_D.uasset"
        keys = texture_keys([a, b], {"T_x_D": {"package": a}}, SKIN)
        self.assertEqual(keys, {a: "T_x_D", b: "Weapons/SpiderMine/Texture/T_x_D"})


BASE_ = f"Marvel/Content/Marvel/Characters/1061/{SKIN}"
