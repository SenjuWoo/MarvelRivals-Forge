"""Textures several skins use: naming the others, own copies, recolour skins on the base skin's materials."""
import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import CL, ForgeCase, material_json, vanilla_packages

from mrforge import index, share

HERO = "Marvel/Content/Marvel/Characters/1061"
COMMON = "Marvel/Content/Marvel/Characters/Common/Textures/T_Common_Body_D_1061.uasset"
BASE, RECOLOUR, OTHER = "1061001", "1061100", "1061300"


def gp(pkg):
    return "/Game/" + pkg.removeprefix("Marvel/Content/").removesuffix(".uasset")


def instance(skin, *textures):
    """A material instance that imports these texture packages; the first one is its BaseColor."""
    d = copy.deepcopy(material_json(skin))
    d["Imports"] = [i for i in d["Imports"] if "/Textures/" not in i["ObjectName"] and not i["ObjectName"].startswith("T_")]
    d["FolderName"] = f"{gp(HERO)}/{skin}/Materials/MI_{skin}_Body"
    d["Exports"][0]["ObjectName"] = f"MI_{skin}_Body"
    for t in textures:
        d["Imports"].append({"ObjectName": gp(t), "OuterIndex": 0, "ClassName": "Package"})
        d["Imports"].append({"ObjectName": gp(t).rsplit("/", 1)[1], "OuterIndex": -len(d["Imports"]), "ClassName": "Texture2D"})
    d["NameMap"] = ["T_Common_Body_D", gp(COMMON).removesuffix("_1061")]
    return d


class ShareCase(ForgeCase):
    def setUp(self):
        super().setUp()
        self.tex = tex = {k: v for k, v in vanilla_packages().items() if k.endswith("T_1061303_Body_01_D.uasset")}.popitem()[1]
        self.normal = f"{HERO}/{BASE}/Textures/T_{BASE}_Body_N.uasset"
        self.red = f"{HERO}/{RECOLOUR}/Textures/T_{RECOLOUR}_Body_D.uasset"
        self.packages = {
            COMMON: tex, self.normal: {**tex, "fmt": "PF_BC5"}, self.red: {**tex, "color": [250, 20, 20]},
            f"{HERO}/{BASE}/Meshes/SK_1061_{BASE}.uasset": {"kind": "mesh"},
            f"{HERO}/{OTHER}/Meshes/SK_1061_{OTHER}.uasset": {"kind": "mesh"},
            f"{HERO}/{RECOLOUR}/Meshes/SK_WP_Gun.uasset": {"kind": "mesh"},
            f"{HERO}/{OTHER}/Material/MI_{OTHER}_Body.uasset": {"kind": "material", "json": instance(OTHER, COMMON)},
        }
        for sub in ("", "Lobby/"):
            self.packages[f"{HERO}/{BASE}/Materials/{sub}MI_{BASE}_Body.uasset"] = {
                "kind": "material", "json": instance(BASE, COMMON, self.normal)}
            self.packages[f"{HERO}/{RECOLOUR}/Materials/{sub}MI_{RECOLOUR}_Body.uasset"] = {
                "kind": "material", "json": instance(RECOLOUR, self.red, self.normal)}
        for sub in ("Lobby/",):  # a lobby instance names its own folder
            for skin in (BASE, RECOLOUR):
                self.packages[f"{HERO}/{skin}/Materials/{sub}MI_{skin}_Body.uasset"]["json"]["FolderName"] = \
                    f"{gp(HERO)}/{skin}/Materials/{sub}MI_{skin}_Body"
        self.packages |= {p: self.blueprint(s, kind, parent, named) for s, parent, named in (
            (BASE, None, BASE), (RECOLOUR, BASE, None), (OTHER, BASE, OTHER)) for kind in ("ChildBP", "ShowBP")
            for p in [f"{HERO}/{s}/{s}_{kind}.uasset"]}
        self.write_game()
        self.ready()
        self.root = self.tmp / "p"
        self.ok("new", "Red Suit", "--skin", BASE, "--kind", "texture", "--out", str(self.root))
        self.ok("extract", "--materials", "--textures", "T_*", "--package", COMMON)

    def blueprint(self, skin, kind, parent=None, named=None):
        """A skin's actor: derived from the parent's, naming a mesh by its base name (the number is stored apart)."""
        refs = [f"{gp(HERO)}/{parent}/{parent}_{kind}"] if parent else []
        names = [f"{gp(HERO)}/{skin}/{skin}_{kind}", *refs, *([f"{gp(HERO)}/{named}/Meshes/SK_1061"] if named else [])]
        return {"kind": "json", "json": {"NameMap": names, "Exports": [], "Imports": [
            {"ObjectName": r, "OuterIndex": 0, "ClassName": "Package"} for r in refs]}}

    def write_game(self):
        (self.paks / "fake_vanilla.json").write_text(json.dumps({"packages": self.packages}), encoding="utf-8")

    def run_cli(self, *argv):
        return self.cli(*argv, cwd=self.root if self.root.is_dir() else None)

    def ok(self, *argv):
        code, out = self.run_cli(*argv)
        self.assertEqual(code, 0, out)
        return out

    def built(self):
        return json.loads(next((self.root / "dist").glob("*.utoc")).read_text(encoding="utf-8"))["packages"]

    def rule(self, out, name="V-SHARED"):
        return next(r for r in out["data"]["rules"] if r["rule"] == name)

    def load(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))


class NamingTheOthers(ShareCase):
    def test_inspect_names_skins_without_a_mesh_and_shared_textures(self):
        d = self.ok("skin", "inspect", BASE)["data"]
        self.assertEqual(d["hero_skins_without_a_mesh"], [RECOLOUR])  # a weapon mesh is not a body
        self.assertEqual((d["deep"]["draws_mesh_of"], d["deep"]["recolours_drawing_this_mesh"]), (BASE, [RECOLOUR]))
        self.assertEqual(d["deep"]["textures_other_skins_use"],
                         {gp(COMMON): [OTHER], gp(self.normal): [RECOLOUR]})

    def test_validate_names_the_skins_that_change(self):
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "90")
        self.ok("build")
        rule = self.rule(self.run_cli("validate")[1])
        self.assertEqual((rule["status"], rule["skins"]), ("warn", {"T_Common_Body_D_1061": [OTHER]}))
        self.assertIn("tex own T_Common_Body_D_1061", rule["fix"])
        m = self.load("mrforge.json")
        m["allow"] = [COMMON]
        (self.root / "mrforge.json").write_text(json.dumps(m), encoding="utf-8")
        self.assertNotIn("V-SHARED", [r["rule"] for r in self.run_cli("validate")[1]["data"]["rules"]])


class Imports(unittest.TestCase):
    def package(self, names, imports, version=-8):
        """The layout UAssetTool writes, for as far as the reader looks."""
        table = b"".join(struct.pack("<i", len(n) + 1) + n.encode() + b"\0" + b"hash" for n in names)
        head = struct.pack("<I6i", 0x9E2A83C1, version, 0, 0, 0, 0, 0) + struct.pack("<i", 0) + struct.pack("<i", 5) + b"None\0" + b"\0" * 4
        at = len(head) + 40
        rows = b"".join(struct.pack("<8i", 0, 0, names.index(cls), 0, 0, names.index(n), number, 0) for cls, n, number in imports)
        end = at + len(table) + len(rows)
        return head + struct.pack("<10i", len(names), at, 0, 0, 0, 0, 1, end, len(imports), at + len(table)) + table + rows

    def test_read_from_the_header(self):
        names = ["Package", "Texture2D", "/Game/A/T_Body_D", "T_Body_D", "/Game/A/T_Body_D_7"]
        rows = [("Package", "/Game/A/T_Body_D", 1063), ("Texture2D", "T_Body_D", 1063), ("Package", "/Game/A/T_Body_D", 0),
                ("Package", "/Game/A/T_Body_D_7", 0)]
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.uasset"
            f.write_bytes(self.package(names, rows))
            self.assertEqual(share.read_header(f), (names, {"/Game/A/T_Body_D_1062", "/Game/A/T_Body_D", "/Game/A/T_Body_D_7"}))
            for bad in (self.package(names, rows, version=-9), self.package(names, rows)[:-40], b"{}", b""):
                f.write_bytes(bad)
                self.assertIsNone(share.read_header(f))

    def test_the_blueprints_say_which_mesh_a_skin_draws(self):
        bp = lambda s, k="ChildBP": f"/Game/Marvel/Characters/1061/{s}/{s}_{k}"  # noqa: E731
        sk = lambda s, stem="SK_1061": f"/Game/Marvel/Characters/1061/{s}/Meshes/{stem}"  # noqa: E731
        paths = [f"{HERO}/{s}/Materials/MI_{s}_A.uasset" for s in (BASE, OTHER, "1061003", "1061301", "1061302", "1061303", "1061304", "1061900")]
        paths += [f"{HERO}/{s}/Meshes/SK_1061_{s}.uasset" for s in (BASE, OTHER)] + [f"{HERO}/1061304/Meshes/SK_1061_Girl_1061304.uasset"]
        idx = {"_lower": {p.lower(): p for p in paths}}
        heads = {(BASE, "childbp"): ([sk(BASE), sk(BASE, "SK_Physics_Death")], set()),
                 (OTHER, "childbp"): ([sk(OTHER)], {bp(BASE)}),
                 ("1061003", "childbp"): ([sk(BASE, "SK_1061_Accessory_2")], {bp(BASE)}),
                 ("1061301", "childbp"): ([], {bp(BASE), bp(OTHER)}),  # derived from OTHER, which is derived from BASE
                 ("1061302", "childbp"): ([sk(OTHER)], {bp(BASE)}),  # names another skin's mesh than its parent has
                 ("1061303", "showbp"): ([], {bp(OTHER, "ShowBP")}),  # no match blueprint
                 ("1061304", "childbp"): ([sk(OTHER)], {bp(BASE)}),  # its own mesh is a companion's
                 ("1061900", "childbp"): ([], set())}
        got = share.drawn_meshes(idx, "1061", heads)
        self.assertEqual(got, {BASE: BASE, OTHER: OTHER, "1061003": BASE, "1061301": OTHER, "1061302": OTHER, "1061303": OTHER,
                               "1061304": OTHER, "1061900": None})
        self.assertEqual(share.recolours(got, OTHER), ["1061301", "1061302", "1061303", "1061304"])
        loop = {("1061301", "childbp"): ([], {bp("1061302")}), ("1061302", "childbp"): ([], {bp("1061301")})}
        self.assertIsNone(share.drawn_meshes(idx, "1061", loop)["1061301"])


class OwnTexture(ShareCase):
    def test_edits_move_to_the_copy_and_the_shared_texture_stays_out(self):
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "90")
        edited = (self.root / "work/textures/T_Common_Body_D_1061.png").read_bytes()
        d = self.ok("tex", "own", "T_Common_Body_D_1061")["data"]
        self.assertEqual(d["texture"], "T_RedSuit_Common_Body_D")
        self.assertEqual(len(d["materials"]), 2)
        self.assertEqual((self.root / "work/textures/T_RedSuit_Common_Body_D.png").read_bytes(), edited)
        self.ok("build")
        self.assertEqual(sorted(self.built()), sorted([d["package"], *(p for p in self.packages if f"/{BASE}/Materials/" in p)]))
        out = self.ok("validate")
        self.assertEqual(self.rule(out, "V-MAT")["status"], "pass")
        self.assertEqual(self.rule(out, "V-TEX")["status"], "pass")
        self.assertNotIn("V-SHARED", [r["rule"] for r in out["data"]["rules"] if r["status"] != "pass"])

    def test_refusals_change_nothing(self):
        before = {f: (self.root / f).read_bytes() for f in ("vanilla.lock.json", "mrforge.json")}
        for argv in (["T_*"], ["T_Common_Body_D_1061", "--name", "T_Mine_2"], ["T_Common_Body_D_1061", "--name", "T_Mine_N"],
                     ["T_Common_Body_D_1061", "--name", f"T_{BASE}_Body_N"], ["T_Common_Body_D_1061", "--skin", RECOLOUR]):
            with self.subTest(argv=argv):
                self.assertNotEqual(self.run_cli("tex", "own", *argv)[0], 0)
        self.assertEqual(before, {f: (self.root / f).read_bytes() for f in before})

    def test_a_reset_material_leaves_the_copy_unused(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.ok("tex", "hue", "T_Mine_D", "--shift", "90")
        self.ok("mat", "reset", f"MI_{BASE}_Body")
        self.assertIn("T_Mine_D", " ".join(self.ok("build")["warnings"]))

    def test_a_patch_makes_the_copy_again_from_the_new_texture(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.ok("tex", "hue", "T_Mine_D", "--shift", "90")
        old = self.load("vanilla.lock.json")["textures"]["T_Mine_D"]["png_sha256"]
        self.packages[COMMON] = {**self.tex, "color": [10, 200, 30]}
        self.write_game()
        self.patch_game(CL + 1000)
        self.ok("rebase")
        self.assertNotEqual(self.load("vanilla.lock.json")["textures"]["T_Mine_D"]["png_sha256"], old)
        self.ok("build")
        self.ok("validate")


    def test_an_unedited_copy_ships_with_its_materials(self):
        d = self.ok("tex", "own", "T_Common_Body_D_1061")["data"]
        self.ok("build")
        self.assertIn(d["package"], self.built())
        self.assertEqual(self.rule(self.ok("validate"), "V-MAT")["status"], "pass")
        utoc = next((self.root / "dist").glob("*.utoc"))
        packed = json.loads(utoc.read_text(encoding="utf-8"))
        packed["packages"].remove(d["package"])
        utoc.write_text(json.dumps(packed), encoding="utf-8")
        rule = self.rule(self.run_cli("validate")[1], "V-MAT")
        self.assertEqual(rule["status"], "fail")
        self.assertIn("only this mod has", rule["detail"])

    def color(self, pkg):
        """The first pixel a package of the built mod shows."""
        from PIL import Image
        out = self.ok("validate")
        self.assertEqual(self.rule(out, "V-TEX")["status"], "pass")
        name = Path(pkg).stem
        with Image.open(self.root / f"work/textures/{name}.png") as im:
            return im.convert("RGBA").getpixel((0, 0))

    def paint(self, name, rgb):
        from PIL import Image
        png = self.root / f"work/textures/{name}.png"
        with Image.open(png) as im:
            Image.new("RGBA", im.size, (*rgb, 255)).save(png)
        return png

    def test_paint_captured_from_the_work_picture_survives(self):
        png = self.paint("T_Common_Body_D_1061", (0, 0, 255))
        self.ok("tex", "replace", "T_Common_Body_D_1061", str(png))
        self.ok("mat", "copy-to", RECOLOUR)
        red = self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", RECOLOUR)["data"]["texture"]
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.ok("tex", "hue", "T_Mine_D", "--shift", "120")
        for _ in range(2):  # a build must not capture its own result again
            self.ok("build")
            self.assertEqual([self.color(red), self.color("T_Mine_D")], [(0, 0, 255, 255), (255, 0, 0, 255)])

    def test_a_locked_file_puts_everything_back(self):
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "90")
        files = [f for f in self.root.rglob("*") if f.is_file()]
        before = {f: f.read_bytes() for f in files}
        real = share.save_json

        def locked(path, data):
            if path.name == "mat_ops.json":
                raise PermissionError(13, "in use", str(path))
            real(path, data)
        with mock.patch.object(share, "save_json", locked):
            code, out = self.run_cli("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.assertEqual(out["errors"][0]["code"], "OWN_COPY_FAILED", out)
        self.assertEqual({f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}, before)
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")

    def test_paint_another_texture_captured_survives(self):
        self.ok("mat", "copy-to", RECOLOUR)
        red = self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", RECOLOUR)["data"]["texture"]
        png = self.paint("T_Common_Body_D_1061", (0, 0, 255))
        self.ok("tex", "replace", red, str(png))
        self.ok("tex", "own", "T_Common_Body_D_1061")
        self.assertEqual([w for w in self.ok("build")["warnings"] if "re-captured" in w], [])
        self.assertEqual(self.color(red), (0, 0, 255, 255))

    def test_a_reset_leaves_pictures_captured_from_it(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.ok("tex", "replace", "T_Mine_D", str(self.paint("T_Common_Body_D_1061", (0, 0, 255))))
        ops = self.load("work/ops.json")  # as 1.13 recorded it
        ops["textures"]["T_Mine_D"]["ops"][0]["origin"] = str((self.root / "work/textures/T_Common_Body_D_1061.png").resolve())
        (self.root / "work/ops.json").write_text(json.dumps(ops), encoding="utf-8")
        self.ok("tex", "reset", "T_Common_Body_D_1061")
        self.ok("build")
        self.assertEqual(self.color("T_Mine_D"), (0, 0, 255, 255))

    def test_a_second_texture_of_that_name_gets_a_free_name(self):
        (self.root / "work/textures/T_RedSuit_Common_Body_D.png").write_bytes(b"mine")
        self.assertEqual(self.ok("tex", "own", "T_Common_Body_D_1061")["data"]["texture"], "T_RedSuit_B_Common_Body_D")

    def test_a_file_at_the_copys_place_is_not_touched(self):
        mine = self.root / "work/textures/T_Mine_D.png"
        mine.write_bytes(b"mine")
        code, out = self.run_cli("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.assertEqual((out["errors"][0]["code"], mine.read_bytes()), ("TEXTURE_EXISTS", b"mine"))

    def test_a_texture_named_in_other_case_or_by_its_path(self):
        for i, name in enumerate(("t_common_body_d_1061", gp(COMMON), COMMON)):
            self.assertEqual(share._find(self.load("vanilla.lock.json"), index.load(CL), name), "T_Common_Body_D_1061", i)

    def test_an_unused_copy_goes_back_with_its_edits(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.assertNotEqual(self.run_cli("tex", "own", "T_Mine_D")[0], 0)  # in use: nothing to do
        self.ok("tex", "hue", "T_Mine_D", "--shift", "90")
        self.ok("mat", "reset", f"MI_{BASE}_Body")
        self.assertIn("mrforge tex own T_Mine_D", " ".join(self.ok("build")["warnings"]))
        code, out = self.run_cli("tex", "own", "T_Common_Body_D_1061", "--name", "T_Two_D")
        self.assertEqual(out["errors"][0]["code"], "OWN_COPY_EXISTS")
        self.assertEqual(len(self.ok("tex", "own", "T_Mine_D")["data"]["materials"]), 2)
        out = self.ok("build")
        self.assertNotIn("T_Mine_D", " ".join(out["warnings"]))
        self.assertEqual(self.rule(self.ok("validate"), "V-MAT")["status"], "pass")
        self.ok("mat", "reset", f"MI_{BASE}_Body")
        self.ok("tex", "reset", "T_Mine_D")
        self.ok("mat", "set", f"MI_{BASE}_Body", "Roughness", "0.9")
        self.assertEqual([w for w in self.ok("build")["warnings"] if "T_Mine_D" in w], [])

    def test_a_texture_not_extracted_yet_names_the_command(self):
        lk = self.load("vanilla.lock.json")
        del lk["textures"]["T_Common_Body_D_1061"]
        (self.root / "vanilla.lock.json").write_text(json.dumps(lk), encoding="utf-8")
        code, out = self.run_cli("tex", "own", "T_Common_Body_D_1061")
        fix = out["errors"][0]["fix"]
        self.assertEqual(fix, f"mrforge extract --package {COMMON}")
        self.ok(*fix.split()[1:])
        self.ok("tex", "own", "T_Common_Body_D_1061")

    def test_an_older_project_with_one_picture_for_two_textures(self):
        gun = f"{HERO}/{BASE}/Weapons/Gun/Textures/T_{BASE}_body_n.uasset"
        self.packages[gun] = {**self.tex, "color": [10, 10, 250]}
        self.write_game()
        self.patch_game()
        self.ok("rebase")
        lk = self.load("vanilla.lock.json")
        self.ok("extract", "--package", gun)
        new = self.load("vanilla.lock.json")
        key = next(k for k, r in new["textures"].items() if r["package"] == gun)
        # as 1.13 wrote it: the bare name as the key, and one file for both
        new["textures"][f"T_{BASE}_body_n"] = {**new["textures"].pop(key), "work_png": f"work/textures/T_{BASE}_body_n.png"}
        (self.root / "vanilla.lock.json").write_text(json.dumps(new), encoding="utf-8")
        (self.root / f"work/textures/T_{BASE}_Body_N.png").write_bytes((self.root / new["textures"][f"T_{BASE}_body_n"]["vanilla_png"]).read_bytes())
        code, out = self.run_cli("tex", "own", f"T_{BASE}_Body_N")
        self.assertEqual(out["errors"][0]["code"], "WORK_PNG_SHARED", out)
        self.ok(*out["errors"][0]["fix"].split("mrforge ")[1].split())
        recs = self.load("vanilla.lock.json")["textures"]
        for k in (f"T_{BASE}_Body_N", f"T_{BASE}_body_n"):
            self.assertEqual((self.root / recs[k]["work_png"]).read_bytes(), (self.root / recs[k]["vanilla_png"]).read_bytes(), k)
        self.assertNotEqual(*[recs[k]["work_png"].lower() for k in (f"T_{BASE}_Body_N", f"T_{BASE}_body_n")])
        self.ok("tex", "own", f"T_{BASE}_Body_N")
        self.assertEqual(set(lk["textures"]) - set(recs), set())

    def test_two_textures_in_one_picture_are_separated_by_what_it_holds(self):
        """The shared file holds either one's picture, paint, or one's edit."""
        from PIL import Image
        from mrforge import extract, tex
        a, b = "T_1_Body_D", "T_1_body_D"
        for case in ("a", "b", "paint", "edit"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root, recs = Path(tmp), {}
                (root / "work/textures").mkdir(parents=True)
                for k, folder, rgb in ((a, "Textures", (200, 0, 0)), (b, "Weapons/Gun/Textures", (0, 0, 200))):
                    png = root / f"vanilla/{folder}/{k}.png"
                    png.parent.mkdir(parents=True)
                    Image.new("RGBA", (4, 4), (*rgb, 255)).save(png)
                    recs[k] = {"package": f"Marvel/Content/Marvel/Characters/1061/{BASE}/{folder}/{k}.uasset", "width": 4, "height": 4,
                               "vanilla_png": f"vanilla/{folder}/{k}.png", "work_png": f"work/textures/{k}.png", "png_sha256": tex.sha256_file(png)}
                lk = {"textures": recs}
                work = root / f"work/textures/{a}.png"
                if case in recs or case in "ab":
                    work.write_bytes((root / recs[a if case == "a" else b]["vanilla_png"]).read_bytes())
                elif case == "paint":
                    Image.new("RGBA", (4, 4), (0, 250, 0, 255)).save(work)
                else:
                    ops = {"textures": {a: {"ops": [{"op": "hue", "shift": 120}]}, b: {"ops": [{"op": "hue", "shift": 240}]}}}
                    tex.regenerate(root, lk, a, ops)
                    tex.regenerate(root, lk, b, ops)  # the last one edited
                    tex.save_ops(root, ops)
                    with self.assertRaises(tex.ForgeError) as e:  # not "was painted"
                        tex.regenerate_all(root, lk)
                    self.assertEqual(e.exception.code, "WORK_PNG_SHARED")
                there = root / f"work/textures/Weapons__Gun__Textures__{b}.png"
                there.write_bytes(b"mine")
                extract.split_twins(root, lk, BASE)
                self.assertEqual(there.read_bytes(), b"mine")
                got = []
                for k in (a, b):
                    with Image.open(root / lk["textures"][k]["work_png"]) as im:
                        got.append(im.convert("RGB").getpixel((0, 0)))
                want = {"paint": [(0, 250, 0)] * 2, "edit": [(0, 200, 0), (0, 200, 0)]}.get(case, [(200, 0, 0), (0, 0, 200)])
                for g, w in zip(got, want):
                    self.assertTrue(all(abs(x - y) <= 8 for x, y in zip(g, w)), (case, got))
                self.assertNotEqual(*[r["work_png"].lower() for r in lk["textures"].values()])
                self.assertEqual(tex.regenerate_all(root, lk) != [], case == "edit")  # and the build goes on

    def test_scaling_keeps_the_colour_where_alpha_is_zero(self):
        from PIL import Image
        from mrforge.tex import _resize
        img = _resize(Image.new("RGBA", (8, 8), (200, 120, 100, 0)), (16, 16))
        self.assertEqual((img.size, img.getpixel((5, 5))), ((16, 16), (200, 120, 100, 0)))

    def test_the_projects_own_skin_as_skin_is_the_plain_command(self):
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "90")
        self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", BASE)
        self.ok("build")
        self.assertNotIn(COMMON, self.built())

    def test_a_missing_work_picture_and_a_name_in_other_case_change_nothing(self):
        lock = (self.root / "vanilla.lock.json").read_bytes()
        code, out = self.run_cli("tex", "own", f"T_{BASE}_Body_N", "--name", "t_common_body_n")
        self.assertNotEqual(code, 0, out)
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.ok("mat", "copy-to", RECOLOUR)
        code, out = self.run_cli("tex", "own", "T_Mine_D", "--name", "T_mine_D", "--skin", RECOLOUR)
        self.assertEqual(out["errors"][0]["code"], "TEXTURE_EXISTS")
        self.assertNotEqual(lock, (self.root / "vanilla.lock.json").read_bytes())
        lock = (self.root / "vanilla.lock.json").read_bytes()
        (self.root / f"work/textures/T_{BASE}_Body_N.png").unlink()
        self.assertEqual(self.run_cli("tex", "own", f"T_{BASE}_Body_N")[1]["errors"][0]["code"], "WORK_PNG_MISSING")
        self.assertEqual(lock, (self.root / "vanilla.lock.json").read_bytes())

    def test_names_that_differ_in_case_get_files_of_their_own(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", f"T_{RECOLOUR}_body_D")
        mine = self.root / f"work/textures/T_{RECOLOUR}_body_D.png"
        self.ok("tex", "hue", f"T_{RECOLOUR}_body_D", "--shift", "90")
        painted = mine.read_bytes()
        self.ok("extract", "--package", self.red)
        self.assertEqual(mine.read_bytes(), painted)
        works = [r["work_png"].lower() for r in self.load("vanilla.lock.json")["textures"].values()]
        self.assertEqual(len(works), len(set(works)))

    def test_a_deleted_work_picture_stops_the_build_with_the_way_back(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        (self.root / "work/textures/T_Mine_D.png").unlink()
        code, out = self.run_cli("build")
        self.assertEqual(out["errors"][0]["code"], "WORK_PNG_MISSING")
        self.assertIn("tex reset T_Mine_D", out["errors"][0]["fix"])
        self.ok("tex", "reset", "T_Mine_D")
        self.ok("build")

    def test_a_patch_names_a_painted_copy_whose_original_changed(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        png = self.root / "work/textures/T_Mine_D.png"
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "120")
        painted = (self.root / "work/textures/T_Common_Body_D_1061.png").read_bytes()
        png.write_bytes(painted)
        self.packages[COMMON] = {**self.tex, "color": [10, 200, 30]}
        self.write_game()
        self.patch_game(CL + 1000)
        warnings = " ".join(self.ok("rebase")["warnings"])
        self.assertIn("T_Mine_D.png: hand edit kept", warnings)
        self.assertEqual(png.read_bytes(), painted)


class CopyMaterials(ShareCase):
    def test_the_original_may_change_after_the_copy(self):
        self.ok("mat", "copy-to", RECOLOUR)
        red = self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", RECOLOUR)["data"]["texture"]
        for step in (["tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D"], ["mat", "reset", f"MI_{BASE}_Body"]):
            with self.subTest(step=step):
                self.ok(*step)
                self.ok("build")
                self.assertIn(red, " ".join(self.built()))
                self.assertEqual(self.rule(self.run_cli("validate")[1], "V-MAT")["status"], "pass")

    def test_an_edit_the_copy_cannot_take_is_refused_first(self):
        self.ok("extract", "--package", f"{HERO}/{RECOLOUR}/Materials/MI_{RECOLOUR}_Body.uasset")
        work = next(r["work_json"] for r in self.load("vanilla.lock.json")["materials"].values() if f"/{RECOLOUR}/" in r["package"])
        self.ok("tex", "list")
        doc = json.loads((self.root / work).read_text(encoding="utf-8"))
        (self.root / work).write_text(json.dumps({**doc, "Painted": True}), encoding="utf-8")
        before = (self.root / "vanilla.lock.json").read_bytes()
        code, out = self.run_cli("mat", "copy-to", RECOLOUR)
        self.assertEqual(out["errors"][0]["code"], "HAND_EDIT_CONFLICT")
        self.assertEqual(before, (self.root / "vanilla.lock.json").read_bytes())
        self.assertFalse((self.root / "work" / "mat_ops.json").is_file() and self.load("work/mat_ops.json").get("copies"))

    def test_the_original_cannot_change_under_a_copys_own_edit(self):
        self.ok("mat", "copy-to", RECOLOUR)
        self.ok("mat", "set", f"MI_{RECOLOUR}_Body", "Glow", "#ff0000", "--add")
        ops = (self.root / "work/mat_ops.json").read_bytes()
        code, out = self.run_cli("mat", "set", f"MI_{BASE}_Body", "Glow", "0.5", "--add")
        self.assertEqual(out["errors"][0]["code"], "COPY_LOSES_EDIT", out)
        self.assertEqual(ops, (self.root / "work/mat_ops.json").read_bytes())
        self.ok("build")

    def test_a_hand_edited_copy_is_named_and_the_rest_listed(self):
        self.ok("mat", "copy-to", RECOLOUR)
        rec = next(r for r in self.load("vanilla.lock.json")["materials"].values() if f"/{RECOLOUR}/" in r["package"])
        work = self.root / rec["work_json"]
        text = work.read_text(encoding="utf-8")
        for damage in (lambda: work.write_text(text + " ", encoding="utf-8"), work.unlink):
            damage()
            out = self.ok("mat", "list")
            rows = out["data"]["materials"]
            self.assertEqual([sum("error" in r for r in rows), len(rows)], [1, 4])
            self.assertIn(rec["vanilla_json"], " ".join(out["warnings"]))
            self.assertNotIn(self.run_cli("build")[1]["errors"][0]["code"], ("INTERNAL_ERROR",))

    def test_a_parameter_only_the_recolour_has(self):
        for sub in ("", "Lobby/"):
            data = self.packages[f"{HERO}/{RECOLOUR}/Materials/{sub}MI_{RECOLOUR}_Body.uasset"]["json"]
            row = next(p for p in data["Exports"][0]["Data"] if p["Name"] == "ScalarParameterValues")
            row["Value"][1] = json.loads(json.dumps(row["Value"][1]).replace("Roughness", "OnlyMine"))
        self.write_game()
        self.ok("extract", *(x for sub in ("", "Lobby/") for x in ("--package", f"{HERO}/{RECOLOUR}/Materials/{sub}MI_{RECOLOUR}_Body.uasset")))
        self.ok("mat", "set", f"MI_{RECOLOUR}_Body", "OnlyMine", "0.5")
        before = {f: (self.root / f).read_bytes() for f in ("vanilla.lock.json", "work/mat_ops.json")}
        self.assertEqual(self.run_cli("mat", "copy-to", RECOLOUR)[1]["errors"][0]["code"], "COPY_LOSES_EDIT")
        self.assertEqual(before, {f: (self.root / f).read_bytes() for f in before})
        self.ok("mat", "reset", f"MI_{RECOLOUR}_Body")
        self.ok("mat", "copy-to", RECOLOUR)
        self.ok("build")

    def with_mesh(self):
        """The rule's answer once the built mod also holds the base skin's mesh."""
        utoc = next((self.root / "dist").glob("*.utoc"))
        packed = json.loads(utoc.read_text(encoding="utf-8"))
        packed["packages"].append(f"{HERO}/{BASE}/Meshes/SK_1061_{BASE}.uasset")
        utoc.write_text(json.dumps(packed), encoding="utf-8")
        return next((r for r in self.run_cli("validate")[1]["data"]["rules"] if r["rule"] == "V-SHARED"), None)

    def test_a_recolour_counts_as_fitted_only_with_copies(self):
        packages = [x for sub in ("", "Lobby/") for x in ("--package", f"{HERO}/{RECOLOUR}/Materials/{sub}MI_{RECOLOUR}_Body.uasset")]
        self.ok("extract", *packages)
        self.ok("mat", "set", f"MI_{RECOLOUR}_Body", "Roughness", "0.9")
        self.ok("build")
        rule = self.with_mesh()  # packed, but with its own colour texture
        self.assertEqual((rule["status"], rule["recolours"]), ("warn", [RECOLOUR]))
        self.assertIn(f"mat copy-to {RECOLOUR}", rule["fix"])
        m = self.load("mrforge.json")
        (self.root / "mrforge.json").write_text(json.dumps({**m, "allow": [f"{HERO}/{BASE}/Meshes/SK_1061_{BASE}.uasset"]}), encoding="utf-8")
        self.ok("build")
        self.assertIn((self.with_mesh() or {"status": "pass"})["status"], ("pass",))
        (self.root / "mrforge.json").write_text(json.dumps(m), encoding="utf-8")
        self.ok("mat", "copy-to", RECOLOUR)
        self.ok("build")
        self.assertEqual(self.with_mesh()["recolours"] if "recolours" in self.with_mesh() else [], [])

    def test_a_blueprint_that_says_nothing_is_reported(self):
        for kind in ("ChildBP", "ShowBP"):
            del self.packages[f"{HERO}/{RECOLOUR}/{RECOLOUR}_{kind}.uasset"]
        self.write_game()
        self.patch_game()
        self.ok("rebase")
        self.ok("mat", "set", f"MI_{BASE}_Body", "Roughness", "0.9")
        self.ok("build")
        rule = self.with_mesh()
        self.assertEqual(rule["status"], "warn")
        self.assertIn(f"could not be read: {RECOLOUR}", rule["detail"])

    def test_a_recolour_no_material_fits_is_still_named(self):
        for sub in ("", "Lobby/"):
            rec = self.packages.pop(f"{HERO}/{RECOLOUR}/Materials/{sub}MI_{RECOLOUR}_Body.uasset")
            self.packages[f"{HERO}/{RECOLOUR}/Materials/{sub}MI_{RECOLOUR}_Cloth.uasset"] = \
                json.loads(json.dumps(rec).replace(f"MI_{RECOLOUR}_Body", f"MI_{RECOLOUR}_Cloth"))
        self.write_game()
        self.patch_game()
        self.root = self.tmp / "q"
        self.ok("new", "Blue Suit", "--skin", BASE, "--kind", "texture", "--out", str(self.root))
        self.ok("extract", "--materials")
        self.ok("mat", "set", f"MI_{BASE}_Body", "Roughness", "0.9")
        self.ok("build")
        rule = self.with_mesh()
        self.assertEqual((rule["status"], rule["recolours"]), ("warn", [RECOLOUR]))
        self.assertIn("cannot fit it", rule["fix"])

    def test_a_recolour_uses_the_copy_the_base_skin_has(self):
        self.ok("mat", "copy-to", RECOLOUR)
        self.ok("tex", "own", "T_Common_Body_D_1061")
        d = self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", RECOLOUR)["data"]
        self.assertEqual((d["copy_of"], len(d["materials"])), ("T_RedSuit_Common_Body_D", 2))
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "30")
        self.ok("build")
        rule = self.rule(self.run_cli("validate")[1])
        self.assertIn("mrforge tex reset T_Common_Body_D_1061", rule["fix"])
        self.assertIn("T_RedSuit_Common_Body_D", rule["fix"])

    def test_a_material_that_cannot_be_read_stops_the_copy_by_name(self):
        from mrforge import extract
        real = extract.run

        def half(root, *a, **k):
            res = real(root, *a, **k)
            lk = extract.load_lock(root)
            gone = next(x for x in lk["materials"] if "Lobby" in x and RECOLOUR in x)
            del lk["materials"][gone]
            extract.save_json(extract.lock_path(root), lk)
            return {**res, "warnings": [f"{gone}: to_json failed"]}
        with mock.patch.object(extract, "run", half):
            code, out = self.run_cli("mat", "copy-to", RECOLOUR)
        self.assertEqual(out["errors"][0]["code"], "MATERIALS_NOT_EXTRACTED")
        self.assertIn("to_json failed", out["errors"][0]["message"])
        self.ok("mat", "copy-to", RECOLOUR)

    def test_a_broken_file_is_not_answered_with_a_reset(self):
        self.ok("mat", "copy-to", RECOLOUR)
        self.ok("mat", "set", f"MI_{RECOLOUR}_Body", "Glow", "#ff0000", "--add")
        for skin, code in ((BASE, "WORK_JSON_BROKEN"), (RECOLOUR, "WORK_JSON_MISSING")):
            rec = self.load("vanilla.lock.json")["materials"][f"Materials/MI_{BASE}_Body" if skin == BASE else
                                                              f"Marvel/Characters/1061/{RECOLOUR}/Materials/MI_{RECOLOUR}_Body"]
            work = self.root / rec["work_json"]
            work.write_text("{", encoding="utf-8") if skin == BASE else work.unlink()
            for argv in (["mat", "reset", f"MI_{BASE}_Body"], ["mat", "copy-to", RECOLOUR]):
                out = self.run_cli(*argv)[1]
                self.assertEqual(out["errors"][0]["code"], code, out)
                self.assertNotIn("mat reset", out["errors"][0]["fix"])
            work.write_bytes((self.root / rec["vanilla_json"]).read_bytes())
        self.ok("build")

    def test_a_suggested_reset_says_what_it_drops(self):
        self.ok("mat", "copy-to", RECOLOUR)
        self.ok("mat", "set", f"MI_{RECOLOUR}_Body", "Roughness", "0.123")
        self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", RECOLOUR)
        rec = next(r for r in self.load("vanilla.lock.json")["materials"].values() if f"/{RECOLOUR}/" in r["package"])
        work = self.root / rec["work_json"]
        work.write_text(work.read_text(encoding="utf-8") + " ", encoding="utf-8")
        fix = self.run_cli("build")[1]["errors"][0]["fix"]
        self.assertIn("Roughness 0.123, T_RedSuit_1061100_Common_Body_D", fix)

    def test_a_broken_original_stops_the_first_copy(self):
        rec = self.load("vanilla.lock.json")["materials"][f"Materials/MI_{BASE}_Body"]
        (self.root / rec["work_json"]).write_text("[]", encoding="utf-8")
        self.assertEqual(self.run_cli("mat", "copy-to", RECOLOUR)[1]["errors"][0]["code"], "WORK_JSON_BROKEN")
        (self.root / rec["work_json"]).unlink()
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "90")
        self.assertIn(f"MI_{BASE}_Body", " ".join(self.ok("build")["warnings"]))

    def test_materials_of_one_name_in_several_folders(self):
        paths = [f"{HERO}/{s}/{f}/MI_{s}_{n}.uasset" for s, f, n in (
            (BASE, "Materials", "Body"), (BASE, "Materials/Mirror", "Body"), (BASE, "Materials/Lobby", "Body"), (BASE, "Materials", "Hair"),
            (BASE, "Materials/A", "Eyes"), (BASE, "Materials/B", "Eyes"),
            (RECOLOUR, "Materials", "Body"), (RECOLOUR, "Materials/Mirror", "Body"), (RECOLOUR, "Material/Lobby", "Body"),
            (RECOLOUR, "Materials/Extra", "Hair"), (RECOLOUR, "Materials", "Eyes"), (RECOLOUR, "Materials", "Body_B"))]
        idx = {**index.load(CL), "_lower": {p.lower(): p for p in paths}}
        idx["packages"] = [{"path": p} for p in paths]
        with mock.patch.object(share.I, "skin_packages", lambda i, s: [{"path": p} for p in paths if f"/{s}/" in p]):
            got = {k.split(f"/{RECOLOUR}/")[1]: v.split(f"/{BASE}/")[1] for k, v in share.counterparts(idx, BASE, RECOLOUR).items()}
        name = lambda f, s, n: f"{f}/MI_{s}_{n}.uasset"  # noqa: E731
        self.assertEqual(got, {name(f, RECOLOUR, n): name(g, BASE, n) for f, g, n in (
            ("Materials", "Materials", "Body"), ("Materials/Mirror", "Materials/Mirror", "Body"),
            ("Material/Lobby", "Materials/Lobby", "Body"), ("Materials/Extra", "Materials", "Hair"))})

    def test_materials_without_a_counterpart_stay_named(self):
        extra = json.loads(json.dumps(self.packages[f"{HERO}/{RECOLOUR}/Materials/MI_{RECOLOUR}_Body.uasset"])
                           .replace(f"MI_{RECOLOUR}_Body", f"MI_{RECOLOUR}_Cloth"))
        self.packages[f"{HERO}/{RECOLOUR}/Materials/MI_{RECOLOUR}_Cloth.uasset"] = extra
        self.write_game()
        self.patch_game()
        self.ok("rebase")
        self.ok("mat", "set", f"MI_{BASE}_Body", "Roughness", "0.9")
        self.assertIn(f"MI_{RECOLOUR}_Cloth", " ".join(self.ok("mat", "copy-to", RECOLOUR)["warnings"]))
        self.ok("build")
        rule = self.with_mesh()
        self.assertEqual((rule["status"], rule["recolours"]), ("warn", []))
        self.assertIn(f"{RECOLOUR} (1)", rule["detail"])
        self.assertIn("allow", rule["fix"])

    def test_the_advice_fits_the_state_of_the_copy(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_D")
        self.ok("mat", "reset", f"MI_{BASE}_Body")
        self.ok("tex", "hue", "T_Common_Body_D_1061", "--shift", "90")
        self.ok("build")
        self.assertIn("mrforge tex own T_Mine_D puts", self.rule(self.run_cli("validate")[1])["fix"])
        self.ok("tex", "own", "T_Mine_D")
        self.ok("mat", "reset", f"Materials/Lobby/MI_{BASE}_Body")  # on one of two
        self.ok("build")
        self.assertIn("mrforge tex own T_Mine_D puts", self.rule(self.run_cli("validate")[1])["fix"])
        self.ok("tex", "reset", "T_Common_Body_D_1061")
        self.ok("extract", "--package", self.red)
        self.ok("tex", "hue", f"T_{RECOLOUR}_Body_D", "--shift", "90")
        self.ok("build")
        self.assertIn("no material of this skin uses", self.rule(self.run_cli("validate")[1])["fix"])

    def test_an_unused_copy_of_a_recolour_names_both_steps(self):
        self.ok("mat", "copy-to", RECOLOUR)
        red = self.ok("tex", "own", "T_Common_Body_D_1061", "--skin", RECOLOUR)["data"]["texture"]
        self.ok("tex", "hue", red, "--shift", "90")
        self.ok("mat", "reset", f"MI_{RECOLOUR}_Body")
        warning = next(w for w in self.ok("build")["warnings"] if red in w)
        self.assertIn(f"mrforge mat copy-to {RECOLOUR}, then mrforge tex own {red}", warning)
        self.assertEqual(self.run_cli("tex", "own", red)[1]["errors"][0]["code"], "TEXTURE_NOT_USED")
        self.ok("mat", "copy-to", RECOLOUR)
        self.assertEqual(len(self.ok("tex", "own", red)["data"]["materials"]), 2)

    def test_list_names_any_broken_material(self):
        rec = self.load("vanilla.lock.json")["materials"][f"Materials/MI_{BASE}_Body"]
        work = self.root / rec["work_json"]
        broken = [lambda text=text: work.write_text(text, encoding="utf-8") for text in ("{ broken", "[]", "null", "{}", '{"Exports": [{}]}')]
        for damage in (*broken, work.unlink):
            damage()
            out = self.ok("mat", "list")
            self.assertEqual(sum("error" in r for r in out["data"]["materials"]), 1)
            self.assertIn(rec["vanilla_json"], " ".join(out["warnings"]))

    def test_slots_are_matched_by_name(self):
        pairs = share.counterparts(index.load(CL), BASE, RECOLOUR)
        self.assertEqual(sorted(pairs.values()), sorted(p for p in self.packages if f"/{BASE}/Materials/" in p))

    def test_a_recolour_gets_the_base_materials_and_its_own_colour(self):
        self.ok("tex", "own", "T_Common_Body_D_1061", "--name", "T_Mine_Body_D")
        self.ok("tex", "hue", "T_Mine_Body_D", "--shift", "40")
        d = self.ok("mat", "copy-to", RECOLOUR)["data"]
        self.assertEqual((len(d["copies"]), list(d["its_colour_textures"])), (2, [f"T_{RECOLOUR}_Body_D"]))
        red = self.ok("tex", "own", "T_Mine_Body_D", "--skin", RECOLOUR)["data"]
        self.assertEqual(red["texture"], f"T_RedSuit_{RECOLOUR}_Mine_Body_D")
        self.ok("tex", "hue", red["texture"], "--shift", "180")
        self.ok("build")
        self.assertEqual(sum("/Materials/" in p for p in self.built()), 4)
        out = self.ok("validate")
        self.assertEqual(self.rule(out, "V-MAT")["status"], "pass")
        mats = {m["material"]: m for m in self.ok("mat", "list")["data"]["materials"]}
        copied = next(m for k, m in mats.items() if RECOLOUR in k)
        self.assertEqual(copied["own_textures"], [red["texture"]])
        self.assertIn(BASE, copied["copy_of"])

    def test_refusals(self):
        for skin in (BASE, "1099100", "abc", "1061999"):
            with self.subTest(skin=skin):
                self.assertNotEqual(self.run_cli("mat", "copy-to", skin)[0], 0)

    def test_a_skin_with_its_own_mesh_is_named(self):
        self.packages[f"{HERO}/{OTHER}/Material/MI_{OTHER}_Body.uasset"]["json"]["FolderName"] = f"{gp(HERO)}/{OTHER}/Material/MI_{OTHER}_Body"
        self.assertIn("mesh of its own", " ".join(self.ok("mat", "copy-to", OTHER)["warnings"]))

    def test_a_recolour_of_another_skin_is_named_as_that(self):
        self.packages |= {f"{HERO}/{RECOLOUR}/{RECOLOUR}_{kind}.uasset": self.blueprint(RECOLOUR, kind, OTHER) for kind in ("ChildBP", "ShowBP")}
        self.write_game()
        self.patch_game()
        self.ok("rebase")
        self.assertIn(f"draws the mesh of {OTHER}", " ".join(self.ok("mat", "copy-to", RECOLOUR)["warnings"]))
        d = self.ok("skin", "inspect", RECOLOUR)
        self.assertEqual(d["data"]["deep"]["draws_mesh_of"], OTHER)
        self.assertIn(f"it draws the one of {OTHER}", " ".join(d["warnings"]))


if __name__ == "__main__":
    unittest.main()
