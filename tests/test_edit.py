"""Texture ops (determinism, masks, normal-map refusal, sheet) and material JSON edits."""
import copy
import hashlib

from helpers import ForgeCase, material_json

from mrforge.util import ForgeError


def _img(path, color=(200, 100, 50, 255), size=(16, 16)):
    from PIL import Image
    im = Image.new("RGBA", size, color)
    im.putpixel((0, 0), (10, 20, 30, 128))
    im.save(path)
    return path


def _h(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class TexOps(ForgeCase):
    with_game = False

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "proj"
        (self.root / "work" / "textures").mkdir(parents=True)
        (self.root / "vanilla" / "png").mkdir(parents=True)
        self.lock = {"textures": {}}
        for n in ("T_1_Body_01_D", "T_1_Body_01_N", "T_1_Body_01_ORM"):
            v = _img(self.root / "vanilla" / "png" / f"{n}.png")
            w = self.root / "work" / "textures" / f"{n}.png"
            w.write_bytes(v.read_bytes())
            self.lock["textures"][n] = {"package": f"x/{n}.uasset", "vanilla_png": f"vanilla/png/{n}.png",
                                        "work_png": f"work/textures/{n}.png", "png_sha256": _h(v), "width": 16, "height": 16}

    def test_hue_deterministic_and_idempotent(self):
        from mrforge import tex as X
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "hue", "shift": 90.0})
        w = self.root / "work" / "textures" / "T_1_Body_01_D.png"
        h1 = _h(w)
        X.regenerate_all(self.root, self.lock)
        X.regenerate_all(self.root, self.lock)
        self.assertEqual(_h(w), h1)
        self.assertEqual(X.changed(self.root, self.lock), ["T_1_Body_01_D"])
        from PIL import Image
        self.assertEqual(Image.open(w).getpixel((0, 0))[3], 128)  # alpha kept

    def test_normal_map_refused(self):
        from mrforge import tex as X
        with self.assertRaises(ForgeError) as cm:
            X.add_op(self.root, self.lock, "T_1_Body_01_N", {"op": "tint", "color": [255, 0, 0], "strength": 1.0})
        self.assertEqual(cm.exception.code, "COLOUR_OP_ON_NORMAL_MAP")
        X.add_op(self.root, self.lock, "T_1_Body_01_N", {"op": "hue", "shift": 10.0}, force=True)

    def test_packed_warns(self):
        from mrforge import tex as X
        r = X.add_op(self.root, self.lock, "T_1_Body_01_ORM", {"op": "levels", "black": 10, "white": 240, "gamma": 1.2})
        self.assertTrue(r["warnings"])

    def test_mask_limits_edit(self):
        from PIL import Image
        from mrforge import tex as X
        mask = self.tmp / "mask.png"
        m = Image.new("L", (16, 16), 0)
        for x in range(8):
            for y in range(16):
                m.putpixel((x, y), 255)
        m.save(mask)
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "tint", "color": [0, 0, 255], "strength": 1.0}, mask=str(mask))
        im = Image.open(self.root / "work" / "textures" / "T_1_Body_01_D.png").convert("RGBA")
        self.assertNotEqual(im.getpixel((4, 4))[:3], (200, 100, 50))
        self.assertEqual(im.getpixel((12, 4))[:3], (200, 100, 50))

    def test_overlay_and_replace_resize(self):
        from PIL import Image
        from mrforge import tex as X
        logo = _img(self.tmp / "logo.png", (0, 255, 0, 255), (4, 4))
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "overlay", "opacity": 1.0, "at": [2, 2]}, src=str(logo))
        im = Image.open(self.root / "work" / "textures" / "T_1_Body_01_D.png")
        self.assertEqual(im.getpixel((3, 3))[:3], (0, 255, 0))
        big = _img(self.tmp / "big.png", (9, 9, 9, 255), (64, 64))
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "replace", "keep_size": False}, src=str(big))
        self.assertEqual(Image.open(self.root / "work" / "textures" / "T_1_Body_01_D.png").size, (16, 16))
        ops = X.load_ops(self.root)["textures"]["T_1_Body_01_D"]["ops"]
        self.assertEqual([o["op"] for o in ops], ["replace"])  # replace drops earlier ops
        # A paint recipe rewrites the source after tex replace: the build re-captures it instead of shipping the old copy.
        _img(self.tmp / "big.png", (200, 0, 0, 255), (64, 64))
        self.assertEqual(len(X.refresh_sources(self.root, self.lock)), 1)
        self.assertEqual(Image.open(self.root / "work" / "textures" / "T_1_Body_01_D.png").getpixel((3, 3))[:3], (200, 0, 0))
        self.assertEqual(X.refresh_sources(self.root, self.lock), [])

    def test_game_size_when_the_top_mip_is_not_stored(self):
        # T_1032304_Equip_03_N: the package declares 2048 but stores 1024..1, so the extracted PNG is half size.
        from PIL import Image
        from mrforge import tex as X
        self.assertEqual(X.game_size({"width": 32, "height": 32}, (16, 16)), (32, 32))
        self.assertEqual(X.game_size({"width": None, "height": 32}, (16, 16)), (16, 16))  # unknown: the PNG's size
        self.lock["textures"]["T_1_Body_01_N"].update(width=32, height=32)
        work = self.root / "work" / "textures" / "T_1_Body_01_N.png"
        big = _img(self.tmp / "big.png", (128, 128, 255, 255), (64, 64))
        X.add_op(self.root, self.lock, "T_1_Body_01_N", {"op": "replace", "keep_size": False}, src=str(big))
        self.assertEqual(Image.open(work).size, (32, 32), "default replace ships the declared game size")
        X.add_op(self.root, self.lock, "T_1_Body_01_N", {"op": "replace", "keep_size": True}, src=str(big))
        self.assertEqual(Image.open(work).size, (64, 64), "--keep-size keeps the image's own size")
        X.reset(self.root, self.lock, "T_1_Body_01_N")
        X.add_op(self.root, self.lock, "T_1_Body_01_N", {"op": "hue", "shift": 5.0}, force=True)
        self.assertEqual(Image.open(work).size, (32, 32), "other ops run on vanilla scaled to the game size")
        note = [r for r in X.listing(self.root, self.lock) if r["name"] == "T_1_Body_01_N"][0]["note"]
        self.assertIn("16x16", note)

    def test_failed_op_is_not_recorded(self):
        from mrforge import tex as X
        from mrforge.util import UsageError
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "hue", "shift": 90.0})
        ops_file = X.ops_path(self.root)
        works = sorted((self.root / "work" / "textures").glob("*.png"))
        before = (ops_file.read_bytes(), [_h(p) for p in works])
        with self.assertRaises(UsageError):
            X.add_op(self.root, self.lock, "T_1_Body_01_[DO]*", {"op": "levels", "black": 200, "white": 100, "gamma": 1.0})
        bad = self.tmp / "logo.png"
        bad.write_text("not an image", encoding="utf-8")
        with self.assertRaises(ForgeError) as cm:
            X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "overlay", "opacity": 1.0, "at": None}, src=str(bad))
        self.assertEqual(cm.exception.code, "IMAGE_UNREADABLE")
        self.assertTrue(cm.exception.fix)
        self.assertEqual((ops_file.read_bytes(), [_h(p) for p in works]), before, "ops.json and work PNGs untouched")
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "hue", "shift": 10.0})
        X.regenerate_all(self.root, self.lock)

    def test_hand_edit_conflict(self):
        from mrforge import tex as X
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "hue", "shift": 30.0})
        _img(self.root / "work" / "textures" / "T_1_Body_01_D.png", (1, 2, 3, 255))
        with self.assertRaises(ForgeError) as cm:
            X.regenerate_all(self.root, self.lock)
        self.assertEqual(cm.exception.code, "HAND_EDIT_CONFLICT")
        painted = self.tmp / "painted.png"
        painted.write_bytes((self.root / "work" / "textures" / "T_1_Body_01_D.png").read_bytes())
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "replace", "keep_size": False}, src=str(painted))
        X.regenerate_all(self.root, self.lock)

    def test_sheet_dimensions(self):
        from PIL import Image
        from mrforge import tex as X
        X.add_op(self.root, self.lock, "T_1_Body_01_D", {"op": "hue", "shift": 90.0})
        r = X.sheet(self.root, self.lock, thumb=64)
        self.assertEqual(Image.open(r["sheet"]).size, (2 * 64 + 3 * 8, 64 + 18 + 8 + 8))
        X.reset(self.root, self.lock, "T_1_*_D")
        with self.assertRaises(ForgeError):
            X.sheet(self.root, self.lock)

    def test_parse_color(self):
        from mrforge.tex import parse_color
        self.assertEqual(parse_color("#ff8000"), (255, 128, 0))
        self.assertEqual(parse_color("1,0.5,0"), (255, 128, 0))


class MatJson(ForgeCase):
    with_game = False

    def test_params_and_parent(self):
        from mrforge import mat as M
        d = material_json()
        ps = {p["name"]: p for p in M.params(d)}
        self.assertEqual(ps["AOIntensity"]["value"], 0.0)  # "+0" string float
        self.assertEqual(ps["BaseTint"]["value"], [1.0, 1.0, 1.0, 0.0])
        self.assertEqual(ps["BackRimColor"]["value"], [0.0, 0.0, 0.0, 0.0])  # IsZero, no value
        self.assertTrue(ps["BaseColor"]["value"].endswith("T_1061303_Body_01_D"))
        self.assertTrue(M.parent(d).endswith("M_1061001_Skin.M_1061001_Skin"))
        self.assertEqual(len(M.package_refs(d)), 2)

    def test_set_vector_scalar_and_zero(self):
        from mrforge import mat as M
        d = copy.deepcopy(material_json())
        M.set_param(d, "BaseTint", M.parse_value("vector", "#ff0000"))
        M.set_param(d, "Roughness", M.parse_value("scalar", "0.25"))
        # The game's own UIHeroTable pairs hex 387458 with these numbers.
        self.assertEqual(M.parse_value("vector", "#387458", [1, 1, 1, 0]), [0.039546, 0.174647, 0.097587, 0.0])
        self.assertEqual(M.parse_value("vector", "0.1,0.2,0.3", [1, 1, 1, 0.5]), [0.1, 0.2, 0.3, 0.5])
        M.set_param(d, "BackRimColor", [0.2, 0.4, 0.6, 1.0])
        ps = {p["name"]: p["value"] for p in M.params(d)}
        self.assertEqual(ps["BaseTint"], [1.0, 0.0, 0.0, 1.0])
        self.assertEqual(ps["Roughness"], 0.25)
        self.assertEqual(ps["BackRimColor"], [0.2, 0.4, 0.6, 1.0])
        ent = [e for p in d["Exports"][0]["Data"] if p["Name"] == "VectorParameterValues" for e in p["Value"]][1]
        self.assertIsNone(ent["OriginalStructHeader"])  # stale zero mask dropped (verified necessary on the real tool)
        with self.assertRaises(ForgeError):
            M.set_param(d, "NoSuchParam", 1.0)
        with self.assertRaises(ForgeError):
            M.parse_value("texture", "x")
        with self.assertRaises(ForgeError):
            M.parse_value("vector", "1,2")

    def test_zero_scalar_set_drops_its_header(self):
        # MI_1032304_Body RoughnessPower: a zero scalar written under its zero-mask header made the export unparsable.
        from mrforge import mat as M
        d = copy.deepcopy(material_json())
        M.set_param(d, "AOIntensity", 0.3)
        ent = [e for p in d["Exports"][0]["Data"] if p["Name"] == "ScalarParameterValues" for e in p["Value"]][0]
        self.assertIsNone(ent["OriginalStructHeader"])
        self.assertFalse(ent["Value"][1]["IsZero"])
        self.assertEqual({p["name"]: p["value"] for p in M.params(d)}["AOIntensity"], 0.3)

    def test_verify_names_an_unparsed_export(self):
        from mrforge import mat as M
        d = copy.deepcopy(material_json())
        self.assertEqual(M.verify(d, "Materials/MI_x", {"Roughness": 0.5}), [])
        self.assertEqual(M.verify(d, "Materials/MI_x", {"Roughness": 0.7}), ["Materials/MI_x.Roughness: 0.5 != 0.7"])
        d["Exports"][0]["Data"] = "AAECAw=="  # RawExport: UAssetTool keeps the bytes as a string
        probs = M.verify(d, "Materials/MI_x", {"Roughness": 0.5})
        self.assertEqual(len(probs), 1)
        self.assertIn("Materials/MI_x: export unparsed after edit", probs[0])
        with self.assertRaises(ForgeError) as cm:
            M.params(d)
        self.assertEqual(cm.exception.code, "MAT_UNPARSED")

    def test_add_override_entry(self):
        from mrforge import mat as M
        d = copy.deepcopy(material_json())
        guid = "{16C4F316-4E30-F325-87E0-67A9C2CDDFD8}"
        self.assertTrue(M.add_param(d, "NormalIntensity", "scalar", guid))
        self.assertFalse(M.add_param(d, "NormalIntensity", "scalar", guid), "an existing override is not added twice")
        M.set_param(d, "NormalIntensity", 0.25)
        arr = [p for p in d["Exports"][0]["Data"] if p["Name"] == "ScalarParameterValues"][0]["Value"]
        ent = arr[-1]
        self.assertEqual((ent["Name"], ent["OriginalStructHeader"]), ("2", None))
        self.assertEqual(M._entry_guid(ent), guid)
        self.assertEqual([x["Value"] for x in ent["Value"][0]["Value"]], ["NormalIntensity", "GlobalParameter", -1])
        self.assertEqual({p["name"]: p["value"] for p in M.params(d)}["NormalIntensity"], 0.25)
        self.assertEqual(M._entry_guid(arr[0]), M.ZERO_GUID, "template untouched")
        self.assertIn("NormalIntensity", d["NameMap"])
        M.add_param(d, "RimLightColor", "vector")  # no sibling: zero GUID
        M.set_param(d, "RimLightColor", [0.1, 0.2, 0.3, 1.0])
        vec = [p for p in d["Exports"][0]["Data"] if p["Name"] == "VectorParameterValues"][0]["Value"][-1]
        self.assertEqual((M._entry_guid(vec), vec["Value"][2]["IsZero"]), (M.ZERO_GUID, True))
        self.assertEqual({p["name"]: p["value"] for p in M.params(d)}["RimLightColor"], [0.1, 0.2, 0.3, 1.0])
        for p in d["Exports"][0]["Data"]:
            if p["Name"] == "VectorParameterValues":
                p["Value"] = []
        with self.assertRaises(ForgeError) as cm:
            M.add_param(d, "Other", "vector")
        self.assertEqual(cm.exception.code, "MAT_NO_TEMPLATE")
        self.assertTrue(cm.exception.fix)

    def test_addable_from_siblings(self):
        from mrforge import mat as M
        d = material_json()
        sib = copy.deepcopy(material_json())
        M.add_param(sib, "NormalIntensity", "scalar", "{16C4F316-4E30-F325-87E0-67A9C2CDDFD8}")
        can = M.addable(d, [{"material": "Materials/MI_head", "doc": sib}])
        self.assertEqual(list(can), ["NormalIntensity"])  # overrides it shares are not addable
        self.assertEqual((can["NormalIntensity"]["type"], can["NormalIntensity"]["from"]), ("scalar", "Materials/MI_head"))
        self.assertEqual(M.infer_kind("0.25"), "scalar")
        self.assertEqual(M.infer_kind("1,0,0"), "vector")
        self.assertEqual(M.parent_package(d), "Marvel/Content/Marvel/Characters/1061/1061001/Materials/M_1061001_Skin.uasset")
