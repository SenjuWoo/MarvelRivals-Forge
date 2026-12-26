"""Assets several skins draw with, and giving one skin its own.

- users(): which skins' materials import a package. A mod that replaces a shared texture changes all of them.
- recolours(): which skins draw this skin's mesh. A mod that replaces the mesh shows on all of them.
- own_texture() (`tex own`): an edited texture under a path only this mod has; the skin's material instances import it.
- copy_materials() (`mat copy-to`): a recolour skin without a mesh of its own draws the mesh this mod replaces with its
  own instances, whose textures are laid out for the game's mesh; its instances become copies of this skin's.

Both are recorded (vanilla.lock.json `own_copy_of`, work/mat_ops.json `textures` and `copies`) and replayed by `build`,
so a rebase after a game patch keeps them.
"""
from __future__ import annotations

import copy
import re
import shutil
import struct
import tempfile
from pathlib import Path

from . import index as I
from . import mat as M
from . import project as P
from . import tex as X
from .extract import load_lock, lock_path
from .game import find_game, layout
from .sync import require_usmap
from .tools import run_tool
from .uat import extract_vanilla, parse_extract_texture, pattern_for
from .util import ForgeError, UsageError, fname_split, fwd, load_json, save_json, sha256_file

SKIN_RE = re.compile(r"/characters/\d{4}/(\d{7})/", re.I)
FILES = (".uasset", ".uexp", ".ubulk", ".uptnl")


def read_header(ua: Path) -> tuple[list[str], set[str]] | None:
    """(name map, package paths in the import table) of an extracted .uasset, read directly: a conversion to JSON takes half
    a second a file and a hero has hundreds. None when the header is not laid out as expected (the caller converts it then)."""
    b = ua.read_bytes()

    def ints(at: int, n: int) -> tuple:
        return struct.unpack_from(f"<{n}i", b, at)

    try:
        tag, version, _ue3, _ue4, _ue5, _licensee, customs = struct.unpack_from("<I6i", b, 0)
        if tag != 0x9E2A83C1 or version != -8:
            return None
        at = 28 + 20 * customs + 4
        at += 4 + ints(at, 1)[0] + 4  # folder name, package flags
        n_names, names_at, _n_soft, _soft_at, _n_text, _text_at, _n_exports, exports_at, n_imports, imports_at = ints(at, 10)
        if exports_at - imports_at != 32 * n_imports or n_imports < 1:
            return None
        names, at = [], names_at
        for _ in range(n_names):
            n = ints(at, 1)[0]
            size = n if n >= 0 else -2 * n
            names.append(b[at + 4:at + 4 + size].decode("utf-8" if n >= 0 else "utf-16-le").rstrip("\0"))
            at += 4 + size + 4  # the text and its hash
        out = set()
        for i in range(n_imports):  # class package, class name, outer, object name, optional
            _p, _pn, cls, _cn, _outer, obj, number, _opt = ints(imports_at + 32 * i, 8)
            if names[cls] == "Package":
                out.add(names[obj] + (f"_{number - 1}" if number else ""))
        return names, out
    except (struct.error, IndexError, UnicodeDecodeError):
        return None


def _hero_materials(idx: dict, hero: str) -> list[str]:
    return [p for low, p in idx["_lower"].items() if f"/characters/{hero}/" in low and I.classify(p) == "material"]


def _is_body_mesh(stem: str, hero: str) -> bool:
    """SK_1062_1062001, SK_1062_1062001_Lobby, SK_10290_1029001 (one body of a hero with several)."""
    return bool(re.fullmatch(rf"SK_{hero}\d?_\d{{7}}(_Lobby)?", stem, re.I))


def meshless_skins(idx: dict, hero: str) -> list[str]:
    """The hero's skins that have materials but no body mesh of their own: they draw another skin's mesh."""
    has: dict[str, set] = {}
    for low, p in idx["_lower"].items():
        m = SKIN_RE.search(low)
        if m and m[1].startswith(hero):
            cls = I.classify(p)
            if cls == "material" or (cls == "mesh" and _is_body_mesh(Path(p).stem, hero)):
                has.setdefault(m[1], set()).add(cls)
    return sorted(s for s, kinds in has.items() if kinds == {"material"})


def _blueprints(idx: dict, hero: str) -> dict[tuple[str, str], str]:
    """{(skin, "childbp"|"showbp"): package}: the actors of a skin in a match and in the lobby."""
    pat = re.compile(rf"/characters/{hero}/({hero}\d{{3}})/\1_(childbp|showbp)\.uasset$")
    return {(m[1], m[2]): p for low, p in idx["_lower"].items() if (m := pat.search(low))}


def drawn_meshes(idx: dict, hero: str, heads: dict[tuple[str, str], tuple]) -> dict[str, str | None]:
    """{skin: the skin whose body mesh it draws}, None when its blueprints do not say. A skin's blueprint names the mesh; one
    that names none has its own or the one of the blueprint it is derived from (the import that is not an ancestor of
    another import). heads: {(skin, kind): (names, imported packages)}. Read on 4265000: 296 of 298 skins without a mesh
    lead to one, and the blueprints of the skins with a mesh name their own."""
    meshless = set(meshless_skins(idx, hero))
    mesh = re.compile(rf"/({hero}\d{{3}})/(?:[^/]+/)*SK_{hero}\d?(?:_\d{{7}}(?:_Lobby)?)?$", re.I)

    def parents(skin: str, kind: str) -> set[str]:
        refs = heads.get((skin, kind), ((), ()))[1]
        return {m[1] for r in refs if (m := re.search(rf"/(\d{{7}})/\1_{kind}$", r, re.I)) and m[1] != skin}

    def ancestors(skin: str, kind: str) -> set[str]:
        out, todo = set(), [skin]
        while todo:
            new = parents(todo.pop(), kind) - out
            out |= new
            todo += new
        return out

    def drawn(skin: str, seen: tuple = ()) -> str | None:
        if skin in seen:
            return None
        for kind in ("childbp", "showbp"):
            named = {m[1] for n in heads.get((skin, kind), ((), ()))[0] if (m := mesh.search(n))}
            if skin in named or (not named and skin not in meshless):
                return skin
            if not named:
                up = parents(skin, kind)
                named = {u for u in up if not any(u in ancestors(o, kind) for o in up - {u})}
                if len(named) == 1:
                    return drawn(named.pop(), (*seen, skin))
            elif len(named) == 1:
                return named.pop()
        return None
    return {s: drawn(s) for s in sorted({s for s, _ in heads} | meshless)}


def read_hero(groot: Path, changelist: int, hero: str) -> tuple[dict[str, list[set[str]]], dict[str, str | None]]:
    """({skin: [the packages each of its material instances imports, in lower case]}, {skin: the skin whose mesh it draws})
    for every skin of the hero (effect materials are not read). About eight seconds."""
    idx = I.load(changelist)
    mats, bps = _hero_materials(idx, hero), _blueprints(idx, hero)
    if not mats:
        return {}, {}
    imports: dict[str, list] = {}
    heads = {}
    tmp = Path(tempfile.mkdtemp(prefix="mrf-users-"))

    def head(pkg: str) -> tuple | None:
        ua = tmp / "raw" / pkg
        if not ua.is_file():
            return None
        got = read_header(ua)
        if got is None:
            run_tool("uassettool", ["to_json", fwd(ua), fwd(require_usmap(changelist)), fwd(tmp / "json")], timeout=600)
            j = tmp / "json" / (Path(pkg).stem + ".json")
            doc = load_json(j) if j.is_file() else {}
            got = [str(n) for n in doc.get("NameMap", [])], set(M.package_refs(doc)) if doc else set()
            j.unlink(missing_ok=True)
        return got
    try:
        extract_vanilla(layout(groot)["paks_dir"], tmp / "raw", [pattern_for(p) for p in (*mats, *bps.values())])
        for mp in mats:
            skin, got = SKIN_RE.search(mp), head(mp)
            if got and skin:
                imports.setdefault(skin[1], []).append({r.lower() for r in got[1]})
        for key, bp in bps.items():
            if got := head(bp):
                heads[key] = got
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return imports, drawn_meshes(idx, hero, heads)


def users(imports: dict[str, list[set[str]]], packages: list[str]) -> dict[str, list[str]]:
    """{package: skin ids whose material instances import it}"""
    return {p: sorted(s for s, mats in imports.items() if any(M.game_path(p).lower() in refs for refs in mats)) for p in packages}


def recolours(draws: dict[str, str | None], skin: str) -> list[str]:
    """The other skins that draw this skin's mesh."""
    return sorted(s for s, d in draws.items() if d == skin and s != skin)


def _skin_materials(root: Path, lk: dict, idx: dict, skin: str) -> dict[str, str]:
    """{lock key: package} of a skin's extracted instances; refused while some are not extracted, because the ones
    left out would keep the shared texture without a word."""
    have = {r["package"].lower(): k for k, r in lk["materials"].items()}
    game = [x["path"] for x in I.skin_packages(idx, skin) if I.classify(x["path"]) == "material"
            and re.search(r"/materials?/", x["path"], re.I)]
    missing = [Path(p).stem for p in game if p.lower() not in have]
    if missing:
        mine = skin == P.manifest(root)["skin_id"]
        raise ForgeError("MATERIALS_NOT_EXTRACTED", f"{len(missing)} material instance(s) of {skin} are not in this project: "
                         f"{missing[:6]}", "mrforge extract --materials" if mine else f"mrforge mat copy-to {skin}")
    return {have[p.lower()]: p for p in game}


def body_materials(idx: dict, skin: str) -> list[str]:
    """The material packages in a skin's own Material(s) folder: not those of weapons and accessories."""
    return [x["path"] for x in I.skin_packages(idx, skin) if I.classify(x["path"]) == "material"
            and re.search(rf"/{skin}/materials?/", x["path"], re.I)]


def counterparts(idx: dict, base: str, skin: str) -> dict[str, str]:
    """{a skin's body material: the base skin's material of the same slot}, told by the names. The same name can stand in
    several folders (Materials/, Materials/Lobby/, Materials/Mirror/): the same folder counts first, then the same place
    in a folder spelled differently (Material/), then the same name in a match or lobby folder when only one has it."""
    def slots(p: str, s: str) -> list[tuple]:
        word, tail = re.search(rf"/{s}/(materials?)/(.+)$", p, re.I).groups()
        tail = tail.lower().replace(s, "#")
        return [(word.lower(), tail), (tail,), ("/lobby/" in p.lower(), tail.rsplit("/", 1)[-1])]
    ours: list[dict] = [{}, {}, {}]
    for p in body_materials(idx, base):
        for known, slot in zip(ours, slots(p, base)):
            known.setdefault(slot, []).append(p)
    out = {}
    for p in body_materials(idx, skin):
        hit = next((known[slot][0] for known, slot in zip(ours, slots(p, skin)) if len(known.get(slot, [])) == 1), None)
        if hit:
            out[p] = hit
    return out


def _own_name(m: dict, key: str, skin: str | None, taken) -> str:
    """T_<mod>_[<skin>_]<rest>; the ending (_D, _N, ...) stays last because it says what kind of map this is. A second
    texture of the same name (another folder) gets a letter."""
    mine = f"T_{m['pak_name']}_"
    rest = re.sub(r"(_\d+)+$", "", key.rsplit("/", 1)[-1]).removeprefix(mine).removeprefix("T_")
    names = [mine + (f"{skin}_" if skin else "") + tag + rest for tag in ("", *(f"{c}_" for c in "BCDEFGH"))]
    return next((n for n in names if not taken(n)), names[0])


def _render_copy(root: Path, lk: dict, new: str) -> None:
    """Write the raw package and PNG of an own copy from the game's texture it is a copy of, checked by reading back."""
    rec = lk["textures"][new]
    src = lk["textures"][rec["own_copy_of"]]
    usmap = require_usmap(lk["changelist"])
    raw = root / "vanilla" / "raw"
    old, out = raw / src["package"], raw / rec["package"]
    tmp = Path(tempfile.mkdtemp(prefix="mrf-own-"))
    try:
        r = run_tool("uassettool", ["to_json", fwd(old), fwd(usmap), fwd(tmp)], timeout=600)
        j = tmp / (old.stem + ".json")
        if r["rc"] != 0 or not j.is_file():
            raise ForgeError("OWN_COPY_FAILED", f"{rec['own_copy_of']}: {(r['stdout'] + r['stderr']).strip()[-300:]}",
                             "mrforge extract --textures <name>, then try again")
        doc = load_json(j)
        M.rename_package(doc, src["package"], rec["package"])
        renamed = tmp / (new + ".json")
        save_json(renamed, doc)
        out.parent.mkdir(parents=True, exist_ok=True)
        for e in FILES:
            out.with_suffix(e).unlink(missing_ok=True)
        r = run_tool("uassettool", ["from_json", fwd(renamed), fwd(out), fwd(usmap)], timeout=600)
        for e in FILES[2:]:  # the mip data the header points at; inject_texture replaces it on build
            if old.with_suffix(e).is_file() and not out.with_suffix(e).is_file():
                shutil.copyfile(old.with_suffix(e), out.with_suffix(e))
        back = tmp / "back"
        run_tool("uassettool", ["to_json", fwd(out), fwd(usmap), fwd(back)], timeout=600)
        got = load_json(back / (new + ".json"), {})
        looks = []
        for i, f in enumerate((old, out)):
            png = tmp / f"{i}.png"
            t = run_tool("uassettool", ["extract_texture", fwd(f), fwd(png), "--usmap", fwd(usmap)], timeout=600)
            looks.append((parse_extract_texture(t["stdout"] + t["stderr"]), sha256_file(png) if png.is_file() else None))
        if r["rc"] != 0 or M.identity_problems(got, rec["package"]) or looks[0] != looks[1] or not looks[1][1]:
            raise ForgeError("OWN_COPY_FAILED", f"the copy of {rec['own_copy_of']} does not read back as {new} with the same "
                             "picture", "report the texture name; the project is unchanged")
        png = root / rec["vanilla_png"]
        work = root / rec["work_png"]
        untouched = not work.is_file() or sha256_file(work) == rec.get("png_sha256")
        png.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / src["vanilla_png"], png)
        rec["png_sha256"] = sha256_file(png)
        rec.update({k: src.get(k) for k in ("width", "height", "format", "mips")})
        if untouched:
            work.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(png, work)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def refresh(root: Path, changed: list[str]) -> list[str]:
    """After a rebase: own copies whose game texture is in `changed` are made again from it."""
    root = Path(root)
    lk = load_lock(root, required=False)
    done = [n for n, r in lk["textures"].items() if r.get("own_copy_of")
            and lk["textures"][r["own_copy_of"]]["package"] in changed]
    for n in done:
        _render_copy(root, lk, n)
    if done:
        save_json(lock_path(root), lk)
    return sorted(done)


def _find(lk: dict, idx: dict, texture: str) -> str:
    """The one lock key `texture` names; when it is not extracted, the refusal gives the command that extracts it."""
    try:
        keys = X.match(lk, texture)
    except ForgeError as e:
        want = texture.replace("\\", "/").strip("/").removesuffix(".uasset").lower()
        names = lambda p: {p.removesuffix(".uasset").lower(), M.game_path(p).strip("/").lower()}  # noqa: E731
        known = [k for k, r in lk["textures"].items() if k.lower() == want or want in names(r["package"])]
        if len(known) == 1:  # typed in other case, or as the path skin inspect shows
            return known[0]
        tail = "/" + want.rsplit("/", 1)[-1] + ".uasset"
        paths = sorted(p for low, p in idx["_lower"].items() if low.endswith(tail) and I.classify(p) == "texture")
        paths = [p for p in paths if want in names(p)] or paths
        if e.code != "TEXTURE_NOT_EXTRACTED" or not paths:
            raise
        raise ForgeError(e.code, f"{texture} is not in this project",
                         " or ".join(f"mrforge extract --package {p}" for p in paths[:3])) from e
    if len(keys) != 1:
        raise UsageError(f"{texture!r} matches {len(keys)} textures", "tex own takes one texture at a time: " + ", ".join(keys[:8]))
    return keys[0]


def _attach(root: Path, lk: dict, key: str, refs: dict[str, set], lent: set[str]) -> dict:
    """Point the materials that import one of `lent` (a mat reset takes the import back) at the existing own copy."""
    rec = lk["textures"][key]
    hit = {k: sorted(lent & r)[0] for k, r in refs.items() if lent & r}
    if not hit and any(M.game_path(rec["package"]).lower() in r for r in refs.values()):
        raise UsageError(f"{key} is already the own copy of {rec['own_for']}, and its materials use it",
                         f"edit it: mrforge tex replace {key} <png>")
    if not hit:
        raise ForgeError("TEXTURE_NOT_USED", f"no material instance of {rec['own_for']} uses {rec['own_copy_of']} any more",
                         f"mrforge mat copy-to {rec['own_for']}, then mrforge tex own {key}")
    mops = M.load_ops(root)
    for k, old in hit.items():
        mops["textures"].setdefault(k, []).append([old, M.game_path(rec["package"])])
    save_json(M.ops_path(root), mops)
    return {"texture": key, "copy_of": rec["own_copy_of"], "package": rec["package"], "skin": rec["own_for"],
            "materials": sorted(hit), "original": "unchanged", "next": "back in use with its edits: mrforge build"}


def own_texture(root: Path, texture: str, name: str | None = None, skin: str | None = None) -> dict:
    """Give a skin its own copy of a texture. Without `skin` the edits made so far move to the copy and the shared
    original goes back to vanilla; with it (a recolour prepared by copy_materials) the copy starts from the same look.
    Naming an own copy puts it back on the materials that import the original again."""
    root = Path(root)
    lk = load_lock(root)
    m = P.manifest(root)
    idx = I.load(lk["changelist"])
    base = str(m["skin_id"])
    key = _find(lk, idx, texture)
    target = str(skin or lk["textures"][key].get("own_for") or base)
    skin = None if target == base else target
    refs = {k: {r.lower() for r in M.package_refs(M.apply(root, lk, k))} for k in _skin_materials(root, lk, idx, target)}
    path = lambda n: M.game_path(lk["textures"][n]["package"]).lower()  # noqa: E731
    root_key = lk["textures"][key].get("own_copy_of") or key
    kin = [n for n, r in lk["textures"].items() if n == root_key or r.get("own_copy_of") == root_key]
    mine = [n for n in kin if lk["textures"][n].get("own_for") == target]
    if key in mine:
        return _attach(root, lk, key, refs, {path(n) for n in kin if n not in mine})
    if mine:
        raise ForgeError("OWN_COPY_EXISTS", f"{target} has its own copy of {root_key} already: {mine[0]}",
                         f"edit {mine[0]}; mrforge tex own {mine[0]} puts it back on materials that import the original again; "
                         f"mrforge tex reset {root_key} takes edits off the shared original")
    used = [n for n in kin if any(path(n) in r for r in refs.values())]
    if not used:
        raise ForgeError("TEXTURE_NOT_USED", f"no material instance of {target} uses {key}",
                         "mrforge mat list shows the mod's own textures each material uses (own_textures), mrforge skin inspect "
                         f"{target} the game's" + (f"; for {skin}'s own colours: mrforge mat copy-to {skin} first" if skin else ""))
    key = key if key in used else used[0]  # a copied material imports the base skin's own copy, not the original
    rec = lk["textures"][key]
    pkg_of = lambda n: f"Marvel/Content/Marvel/Characters/{m['hero_id']}/{m['skin_id']}/Textures/{m['pak_name']}/{n}.uasset"  # noqa: E731
    have = {k.rsplit("/", 1)[-1].lower() for k in lk["textures"]}
    png_of = lambda n: root / "work" / "textures" / f"{n}.png"  # noqa: E731
    new = name or _own_name(m, key, skin, lambda n: n.lower() in have or I.exists(idx, pkg_of(n)) or png_of(n).exists())
    if not re.fullmatch(r"T_[A-Za-z0-9_]*[A-Za-z][A-Za-z0-9_]*", new) or fname_split(new)[1]:
        raise UsageError(f"{new!r} cannot be a texture name", "T_ and letters, digits, underscores, not ending in _<number>, "
                         "for example --name T_MyMod_Body_D")
    if X.kind_of(new)["kind"] != X.kind_of(key)["kind"]:
        raise UsageError(f"{new} reads as another kind of map than {key}", "keep the ending (_D, _N, _ORM, ...) of the original")
    pkg = pkg_of(new)
    if new.lower() in have or I.exists(idx, pkg):
        raise ForgeError("TEXTURE_EXISTS", f"{new} exists already", "pick another --name")
    if png_of(new).exists():
        raise ForgeError("TEXTURE_EXISTS", f"work/textures/{new}.png is there already and would be overwritten",
                         "pick another --name, or move that file away (mrforge tex replace takes it afterwards)")
    work = root / rec["work_png"]
    if not work.is_file():
        raise ForgeError("WORK_PNG_MISSING", f"{rec['work_png']} is gone", f"mrforge tex reset {key} puts the game's picture back")
    if X.sharing(lk, key):
        raise X.shared_png(lk, key)
    tops, mops = X.load_ops(root), M.load_ops(root)
    own = {**{k: rec.get(k) for k in ("width", "height", "format", "mips")}, "package": pkg,
           "vanilla_png": f"vanilla/png/{pkg[:-len('.uasset')]}.png", "work_png": f"work/textures/{new}.png",
           "other_skin": False, "own_copy_of": root_key, "own_for": target}
    hit = [k for k in refs if path(key) in refs[k]]
    # everything that can be refused is refused above; a file that cannot be written puts all of it back
    files = [lock_path(root), X.ops_path(root), M.ops_path(root), root / P.MANIFEST, work]
    before = {f: f.read_bytes() if f.is_file() else None for f in files}
    made = [root / own["work_png"], root / own["vanilla_png"], *((root / "vanilla" / "raw" / pkg).with_suffix(e) for e in FILES)]
    try:
        lk["textures"][new] = own
        _render_copy(root, lk, new)
        shutil.copyfile(work, root / own["work_png"])
        edited = tops["textures"].get(key)
        if edited:
            tops["textures"][new] = copy.deepcopy(edited)
        if not skin and (edited or key in X.changed(root, lk)):
            shutil.copyfile(root / rec["vanilla_png"], work)
            tops["textures"].pop(key, None)
        for k in hit:
            mops["textures"].setdefault(k, []).append([M.game_path(rec["package"]), M.game_path(pkg)])
        save_json(lock_path(root), lk)
        if edited:
            X.save_ops(root, tops)
        save_json(M.ops_path(root), mops)
        if pkg not in m.setdefault("adds", []):
            m["adds"] = sorted([*m["adds"], pkg])
            P.save_manifest(root, m)
    except BaseException as e:
        for f, data in before.items():
            if data is None:
                f.unlink(missing_ok=True)
            elif not f.is_file() or f.read_bytes() != data:
                f.write_bytes(data)
        for f in made:
            f.unlink(missing_ok=True)
        if isinstance(e, OSError):
            raise ForgeError("OWN_COPY_FAILED", f"a project file could not be written: {e}", "close the program that has it open "
                             "and try again; the project is unchanged") from e
        raise
    return {"texture": new, "copy_of": key, "package": pkg, "skin": target, "materials": sorted(hit),
            "original": "unchanged" if skin else "back to vanilla (its edits are on the copy now)",
            "next": f"mrforge tex replace {new} <png> (or tint, hue, ...), then mrforge build"}


def copy_materials(root: Path, skin: str, game_arg=None) -> dict:
    """Make a recolour skin's material instances copies of this skin's, slot by slot."""
    from . import extract as E
    root = Path(root)
    m = P.manifest(root)
    lk = load_lock(root)
    base, skin = str(m["skin_id"]), str(skin)
    if not re.fullmatch(r"\d{7}", skin) or skin == base or skin[:4] != str(m["hero_id"]):
        raise UsageError(f"{skin!r} is not another skin of hero {m['hero_id']}", f"mrforge skin list {m['hero_id']}")
    idx = I.load(lk["changelist"])
    own = _skin_materials(root, lk, idx, base)
    theirs = [x["path"] for x in I.skin_packages(idx, skin) if I.classify(x["path"]) == "material"
              and re.search(r"/materials?/", x["path"], re.I)]
    ours = {p: k for k, p in own.items()}
    pairs = {p: ours[q] for p, q in counterparts(idx, base, skin).items()}
    if not pairs:
        raise ForgeError("NO_MATCHING_MATERIALS", f"skin {skin} has no material instance named like one of {base}",
                         f"mrforge skin inspect {skin}")
    ops = M.load_ops(root)
    for k in sorted(set(pairs.values())):
        M.apply(root, lk, k, ops)  # an original that cannot be read stops here
    known = {k: pairs[r["package"]] for k, r in lk["materials"].items() if r["package"] in pairs}
    trial = {**ops, "copies": {**ops["copies"], **known}}
    for k in sorted(known):  # refused before anything is extracted or written
        try:
            M.apply(root, lk, k, trial)
        except ForgeError as e:
            if e.code in M.FILE_PROBLEMS:
                raise
            raise ForgeError("COPY_LOSES_EDIT", f"{k} has an edit {base}'s material cannot take: {e.message}",
                             f"mrforge mat reset {k}{M.dropped(ops, k)}, then mrforge mat copy-to {skin}") from e
    res = E.run(root, extra=sorted(theirs), game_arg=game_arg)
    lk = load_lock(root)
    by_pkg = {r["package"]: k for k, r in lk["materials"].items()}
    missing = [p for p in pairs if p not in by_pkg]
    if missing:
        raise ForgeError("MATERIALS_NOT_EXTRACTED", f"{[Path(p).stem for p in missing[:6]]} of {skin} could not be read: "
                         + "; ".join(res["warnings"][:3]), f"mrforge mat copy-to {skin} again; if it repeats, mrforge doctor")
    copies, colours = {}, {}
    for p, k in pairs.items():
        ops["copies"][by_pkg[p]] = k
        copies[by_pkg[p]] = k
        for r in M.package_refs(load_json(root / lk["materials"][by_pkg[p]]["vanilla_json"])):
            if f"/{skin}/" in r and r.endswith("_D"):
                colours.setdefault(r.rsplit("/", 1)[-1], []).append(by_pkg[p].rsplit("/", 1)[-1])
    save_json(M.ops_path(root), ops)
    odd = sorted(p.split(f"/{skin}/", 1)[-1].removesuffix(".uasset") for p in body_materials(idx, skin) if p not in pairs)
    warnings = [f"{len(odd)} material(s) of {skin} have no counterpart in {base} and stay as the game has them: "
                f"{', '.join(odd[:8])}; look in game whether they draw on the mesh"] if odd else []
    mesh_of = read_hero(find_game(game_arg)[0], lk["changelist"], str(m["hero_id"]))[1].get(skin)
    if mesh_of != base:
        whose = {None: "draws a mesh its blueprints do not name", skin: "has a mesh of its own"}.get(mesh_of, f"draws the mesh of {mesh_of}")
        warnings.append(f"skin {skin} {whose}: these materials are laid out for {base}'s mesh")
    return {"skin": skin, "copies": dict(sorted(copies.items())),
            "without_a_counterpart": sorted(k for k, p in own.items() if k not in pairs.values()
                                            and re.search(rf"/{base}/materials?/", p, re.I)),  # not weapons and accessories
            "its_colour_textures": {t: sorted(set(v)) for t, v in sorted(colours.items())},
            "warnings": warnings,
            "next": f"it looks like {base} now; for its own colours: mrforge tex own <texture> --skin {skin}, then tex hue/replace"}


def own_copies(lk: dict, refs) -> set[str]:
    """Names of the mod's own textures among these imported packages."""
    own = {M.game_path(r["package"]).lower(): n for n, r in lk.get("textures", {}).items() if r.get("own_copy_of")}
    return {own[r.lower()] for r in refs if r.lower() in own}


def own_in_use(root: Path, lk: dict, keys: list[str]) -> tuple[set[str], set[str]]:
    """(own copies the materials of this build import, the ones none does: a mat reset takes the import back)."""
    own = {n for n, r in lk.get("textures", {}).items() if r.get("own_copy_of")}
    used = own_copies(lk, [r for k in keys for r in M.package_refs(M.apply(root, lk, k))]) if own else set()
    return used, own - used
