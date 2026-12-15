"""Knowledge, router, catalog, index, mods, project, doctor."""
import json
import os
import re

from helpers import CL, SKIN, ForgeCase, fake_mod

from mrforge.util import ForgeError, KNOWLEDGE_DIR


class Knowledge(ForgeCase):
    with_game = False

    def test_all_knowledge_json_parses(self):
        for p in KNOWLEDGE_DIR.glob("*.json"):
            json.loads(p.read_text(encoding="utf-8"))

    def test_facts_have_tier_and_source(self):
        from mrforge.knowledge import facts
        fs = facts()
        self.assertGreaterEqual(len(fs), 20)
        for f in fs:
            self.assertIn(f["tier"], ("verified-local", "upstream-doc", "reported"))
            self.assertTrue(f["source"] and f["id"] and f["statement"])
        self.assertEqual(len({f["id"] for f in fs}), len(fs))

    def test_routes_name_existing_commands(self):
        from mrforge.cli import _walk, parser
        from mrforge.knowledge import routes
        top = {c["command"].split()[0] for c in _walk(parser(), "")}
        v01 = [r for r in routes() if r.get("release") == "v0.1"]
        self.assertTrue(v01)
        for r in v01:
            for c in r["commands"]:
                for m in re.finditer(r"mrforge ([a-z-]+)", c):
                    self.assertIn(m.group(1), top, f"{r['id']}: {c}")

    def test_error_signatures_compile(self):
        from mrforge.knowledge import errors
        for s in errors():
            re.compile(s["pattern"])

    def test_docs_exist_for_routes(self):
        from mrforge.knowledge import docs, routes
        have = set(docs())
        for r in routes():
            for d in r.get("docs", []):
                self.assertIn(d, have, f"route {r['id']} names missing doc {d}")

    def test_plan_table(self):
        from mrforge.knowledge import plan
        table = {
            "make Black Cat's suit red": "texture",
            "recolor the gloves to gold": "texture",
            "add a logo on the chest": "texture",
            "change her skin tone darker": "texture",
            "retexture the cape with a camo pattern": "texture",
            "make the eyes glow stronger": "material",
            "less shiny, more matte roughness": "material",
            "change the emissive intensity": "material",
            "new body shape, bigger proportions": "mesh",
            "swap outfit to another model": "mesh",
            "remove the jacket mesh": "mesh",
            "add jiggle physics": "physics",
            "more cloth sway on the skirt physics": "physics",
            "make her boobs bounce": "physics",
            "softer hair physics": "physics",
            "replace voice lines": "sound",
            "custom gunshot sound for the primary fire": "sound",
            "glowing eyes": "material",
            "perky breasts with nipple pokes and puffy cameltoe on tight suit": "mesh",
            "wider hips and a bigger butt": "mesh",
            "jiggle on her butt and thighs": "physics",
            "add a logo on the chest": "texture",
            "red buttons on the suit": "texture",
            "curvier hips and thicker thighs": "mesh",
            "new hud icon": "unsupported",
            "change ability cooldown": "unsupported",
            "make this skin work with Project Galacta": "galacta",
            "add it to the skin swapper": "galacta",
            "give her a Skin VFX aura from the VFX Lab": "galacta",
            "author a GAL_ModSkinConfig for this mesh": "galacta",
        }
        bad = {req: plan(req)["route"] for req, want in table.items() if plan(req)["route"] != want}
        self.assertEqual(bad, {})
        both = plan("make her chest bigger and add jiggle")
        self.assertEqual(both["combine"]["routes"], ["mesh", "physics"])
        self.assertNotIn("combine", plan("make the eyes glow stronger"))
        self.assertEqual(set(plan("thicker thighs with jiggle in lobby")["combine"]["routes"]), {"mesh", "physics"})
        self.assertGreaterEqual(len(table), 12)


class Catalog(ForgeCase):
    with_game = False

    def test_hero_id_rule_every_row(self):
        from mrforge.catalog import rows
        rs = rows()
        self.assertGreater(len(rs), 300)
        for r in rs:
            self.assertRegex(r["skin_id"], r"^\d{7}$")
            self.assertEqual(r["hero_id"], r["skin_id"][:4])

    def test_lookups(self):
        from mrforge.catalog import find_hero, find_skin, resolve_skin, rows, skins_of
        r0 = rows()[0]
        self.assertEqual(resolve_skin(r0["skin_id"])["skin_id"], r0["skin_id"])
        self.assertTrue(find_hero(r0["hero"]))
        self.assertTrue(find_hero(r0["hero_id"]))
        self.assertTrue(skins_of(r0["hero"]))
        self.assertTrue(find_skin(r0["skin"]))
        self.assertEqual(resolve_skin("9999001")["note"], "not in the name table")
        with self.assertRaises(ForgeError):
            resolve_skin("zzzz no such skin zzzz")

    def test_convert(self):
        from mrforge.catalog import convert
        out = convert([{"name": "A", "id": "1001001", "skinid": "1001300", "skin_name": "S"},
                       {"name": "A", "id": "1001001", "skinid": "1001300", "skin_name": "dup"},
                       {"name": "B", "skinid": "bad"}])
        self.assertEqual(out, [{"skin_id": "1001300", "hero_id": "1001", "hero": "A", "skin": "S"}])


class Index(ForgeCase):
    def test_parse_listing_real_format(self):
        from mrforge.index import parse_listing
        text = ("[ListIoStore] Detected obfuscated container\n=== pakchunkCharacter-Windows.utoc ===\n"
                "  ../../../Marvel/Content/Marvel/Characters/1061/1061303/Textures/T_1061303_Body_01_D.uasset [.ubulk]  (export=3,792b bulk=696,320b)\n"
                "  ../../../Marvel/Content/Marvel/Characters/1061/1061303/Materials/MI_1061303_Body_01.uasset [no bulk]  (export=50,538b)\n")
        d = parse_listing(text)
        self.assertEqual(d["containers"], ["pakchunkCharacter-Windows.utoc"])
        p = d["packages"]["Marvel/Content/Marvel/Characters/1061/1061303/Textures/T_1061303_Body_01_D.uasset"]
        self.assertEqual(p, [0, 1, 3792, 696320])

    def test_build_and_skin_packages(self):
        from mrforge.index import build, classify, exists, load, skin_packages
        build(self.paks, CL)
        idx = load(CL)
        pk = skin_packages(idx, SKIN)
        self.assertEqual(len(pk), 9)  # incl. the lobby post-process asset
        self.assertTrue(exists(idx, f"/Game/Marvel/Characters/1061/{SKIN}/Textures/T_{SKIN}_Body_01_D"))
        self.assertEqual(classify(f"x/{SKIN}/Post_{SKIN}_Physics.uasset"), "physics")
        self.assertEqual(classify("x/Meshes/SK_1061_1061303_Skeleton.uasset"), "skeleton")
        self.assertEqual(classify("x/Meshes/SK_1061_1061303.uasset"), "mesh")

    def test_index_missing_named(self):
        from mrforge.index import load
        with self.assertRaises(ForgeError) as cm:
            load(123)
        self.assertEqual(cm.exception.code, "INDEX_MISSING")


class Mods(ForgeCase):
    def test_parse_info_and_filters(self):
        from mrforge.mods import parse_filters, parse_info
        self.assertEqual(parse_info("  container_flags: EIoContainerFlags(Compressed | Indexed)\n  packages: 7\n"),
                         {"flags": ["Compressed", "Indexed"], "package_count": 7})
        self.assertTrue(parse_info("type: legacy-pak\nencrypted index: true\n")["encrypted_index"])
        self.assertEqual(parse_filters("../../../Marvel/Content/a.uasset\n../../../Marvel/Content/b.uasset\n"),
                         ["Marvel/Content/a.uasset", "Marvel/Content/b.uasset"])

    def test_scan_flags_and_conflicts(self):
        from mrforge.mods import conflicts, scan
        pkg = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Meshes/SK_1061_{SKIN}.uasset"
        fake_mod(self.mods_dir, "AAA-one", "One_9999999_P", [pkg])
        fake_mod(self.mods_dir, "AAB-two", "Two_9999999_P", [pkg, "Marvel/Content/x.uasset"], flags=("Encrypted", "Indexed"))
        mods = scan(self.mods_dir)
        self.assertEqual(len(mods), 2)
        self.assertEqual([m["name"] for m in mods if m.get("flags_bad")], ["Two_9999999_P"])
        c = conflicts(mods)
        self.assertEqual(len(c), 1)
        self.assertEqual(len(c[0]["mods"]), 2)
        self.assertEqual(c[0]["predicted_winner"], "AAB-two/Two_9999999_P")
        self.assertNotIn("note", c[0])
        mods2 = scan(self.mods_dir)  # cached path
        self.assertEqual(mods2[0]["packages"], [pkg])
        phys = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Post_{SKIN}_Physics.uasset"
        c = conflicts([{"folder": "ZZZ-a", "name": "A", "packages": [phys]}, {"folder": "AAA-b", "name": "B", "packages": [phys]}])
        self.assertEqual((c[0]["predicted_winner"], c[0]["mods"][0]), ("ZZZ-a/A", "AAA-b/B"))
        self.assertIn("deforms the mesh", c[0]["note"])

    def test_listings_stay_under_the_ceiling(self):
        from mrforge.cli import LISTING_CEILING
        shared = f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Post_{SKIN}_Physics.uasset"
        for i in range(150):
            fake_mod(self.mods_dir, f"Mod folder number {i:03d} with a long name", f"Mod{i:03d}_9999999_P",
                     [f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Textures/T_x{i}.uasset", shared]
                     + [f"Marvel/Content/Marvel/Characters/1061/{SKIN}/Textures/T_pair{i // 2}.uasset"])
        code, full = self.cli("mods", "list", "--full")
        self.assertEqual([m["error"] for m in full["data"]["mods"] if m.get("error")], [])
        code, d = self.cli("mods", "list", "--packages")
        self.assertEqual(code, 0, d)
        self.assertLess(len(json.dumps(d).encode("utf-8")), LISTING_CEILING)
        self.assertTrue(d["data"]["truncated"])
        self.assertEqual((d["data"]["count"], d["data"]["total"]), (150, 150))
        self.assertIn("--full", d["data"]["next"])
        code, d = self.cli("mods", "list", "--full")
        self.assertEqual(len(d["data"]["mods"]), 150)
        self.assertIn("path", d["data"]["mods"][0])
        code, d = self.cli("mods", "list", "--grep", "number 007")
        self.assertEqual([m["name"] for m in d["data"]["mods"]], ["Mod007_9999999_P"])
        code, d = self.cli("conflicts")
        self.assertEqual(code, 0, d)
        self.assertLess(len(json.dumps(d).encode("utf-8")), LISTING_CEILING)
        self.assertEqual((d["data"]["count"], d["data"]["total"]), (76, 76))  # 75 pairs + the shared asset
        row = next(r for r in d["data"]["conflicts"] if r["package"].endswith("_physics.uasset"))
        self.assertEqual((row["providers"], len(row["mods"])), (150, 5))
        self.assertTrue(row["predicted_winner"].startswith("Mod folder number 149"))
        code, d = self.cli("conflicts", "--full")
        self.assertEqual(len(d["data"]["conflicts"]), 76)


class Project(ForgeCase):
    def test_scaffold_bump_slug(self):
        from mrforge import project as P
        from mrforge.util import pak_name, slugify
        self.assertEqual(slugify("  Red Cat: v2 (final)! "), "red-cat-v2-final")
        self.assertEqual(pak_name("red cat: v2"), "RedCatV2")
        skin = {"skin_id": SKIN, "hero_id": "1061", "hero": "H", "skin": "S"}
        root = P.new("Red Cat: v2", skin, ["texture", "material"], CL, out=str(self.tmp / "p (1)"))
        m = P.manifest(root)
        self.assertEqual((m["id"], m["pak_name"], m["version"]), ("red-cat-v2", "RedCatV2", "0.1.0"))
        for d in P.LAYOUT:
            self.assertTrue((root / d).is_dir())
        self.assertEqual(P.bump(root, "minor", "more red"), {"old": "0.1.0", "new": "0.2.0"})
        self.assertIn("## 0.2.0", (root / "CHANGELOG.md").read_text(encoding="utf-8"))
        cl = root / "CHANGELOG.md"  # an entry written by hand before bump is kept, not doubled
        cl.write_text(cl.read_text(encoding="utf-8").replace("## 0.2.0", "## 0.3.0 - hand\n\n- x\n\n## 0.2.0"), encoding="utf-8")
        P.bump(root, "minor", "stub")
        self.assertEqual(cl.read_text(encoding="utf-8").count("## 0.3.0"), 1)
        self.assertEqual(P.find(str(root)), root.resolve())
        with self.assertRaises(ForgeError):
            P.new("Red Cat: v2", skin, ["texture"], CL, out=str(root))
        with self.assertRaises(ForgeError):
            P.new("x", skin, ["animation"], CL, out=str(self.tmp / "q"))


class Doctor(ForgeCase):
    def test_failures_named(self):
        from mrforge.doctor import run_doctor
        d, ok = run_doctor()
        ids = {c["id"]: c["status"] for s in d["sections"].values() for c in s}
        self.assertEqual(ids["game_found"], "ok")
        self.assertEqual(ids["usmap"], "fail")  # nothing synced yet
        self.assertFalse(ok)  # a build without its mapping is a failure with a fix, never a clean bill
        code, res = self.cli("doctor")
        self.assertEqual(code, 1)
        self.assertIn("mrforge sync", [e["fix"] for e in res["errors"] if e["code"] == "DOCTOR_USMAP"][0])
        self.assertEqual(ids["index"], "warn")
        routes = {r["route"]: r["status"] for r in d["routes"]}
        self.assertEqual(routes["texture"], "unavailable")  # no usmap
        self.assertEqual(routes["physics"], "unavailable")

    def test_ok_with_data(self):
        from mrforge.doctor import run_doctor
        self.ready()
        d, ok = run_doctor()
        routes = {r["route"]: r["status"] for r in d["routes"]}
        self.assertEqual(routes["texture"], "available")
        tool_ids = {c["id"]: c["status"] for c in d["sections"]["toolchain"]}
        self.assertEqual(tool_ids["uassettool"], "ok")

    def test_project_galacta_check(self):
        from mrforge.doctor import run_doctor
        self.ready()
        d, _ = run_doctor()
        ids = {c["id"]: c["status"] for s in d["sections"].values() for c in s}
        self.assertEqual(ids["project_galacta"], "warn")  # absent from the fake mods folder
        fake_mod(self.mods_dir, "AAP-Project Galacta Mod 1 2026-01-01T00-00Z x", "!ProjectGalacta_9999999_P",
                 ["Marvel/Content/Marvel/ProjectGalacta/Blueprints/GAL_ModLoader.uasset"])
        d, _ = run_doctor()
        ids = {c["id"]: c["status"] for s in d["sections"].values() for c in s}
        self.assertEqual(ids["project_galacta"], "ok")
        detail = next(c["detail"] for s in d["sections"].values() for c in s if c["id"] == "project_galacta")
        self.assertIn("!ProjectGalacta_9999999_P", detail)

    def test_installed_skill_drift_by_content_hash(self):
        from mrforge.doctor import SKILL, skill_checks
        src = self.tmp / "src-skill"
        src.mkdir()
        (src / "SKILL.md").write_bytes(b"---\nversion: 9.9.9\n---\nbody\n")
        a, b = self.tmp / "agent-a", self.tmp / "agent-b"
        for t in (a, b):
            (t / SKILL).mkdir(parents=True)
            (t / SKILL / "SKILL.md").write_bytes(b"---\r\nversion: 9.9.9\r\n---\r\nbody\r\n")  # CRLF copy: same content
        self.assertEqual(skill_checks(src, [a, b])[0]["status"], "ok")
        (b / SKILL / "SKILL.md").write_bytes(b"---\nversion: 9.9.9\n---\nold body\n")  # same stamp, other text
        row = skill_checks(src, [a, b])[0]
        self.assertEqual(row["status"], "warn")
        self.assertIn(str(b / SKILL), row["detail"])
        self.assertIn("Install.ps1 -Skills", row["fix"])
        self.assertEqual(skill_checks(src, [self.tmp / "no-agent"])[0]["detail"], "no agent skill folder on this PC")
        self.assertEqual(skill_checks(self.tmp / "nothing", [a])[0]["status"], "skip")

    def test_configured_paths_that_vanished(self):
        from mrforge.doctor import config_checks
        from mrforge.home import save_config
        self.assertEqual(config_checks()[0]["status"], "ok")
        save_config({"ue_root": str(self.tmp / "gone-ue")})
        row = config_checks()[0]
        self.assertEqual(row["status"], "warn")
        self.assertIn("ue_root", row["detail"])

    def test_missing_game(self):
        from mrforge.doctor import run_doctor
        os.environ["MRFORGE_GAME"] = str(self.tmp / "nothing")
        d, ok = run_doctor()
        self.assertFalse(ok)
        self.assertEqual(d["sections"]["game"][0]["status"], "fail")
