"""Texture edits as recorded, re-playable ops (Pillow). Every build regenerates work PNGs from vanilla PNGs.

work/ops.json: {"textures": {name: {"ops": [...], "generated_sha256": ...}}}
A texture without ops counts as changed when its work PNG differs from vanilla (hand-painted).
A texture with ops whose work PNG no longer matches the last generated output was hand-edited after the
ops ran; regenerating would lose that paint, so the forge stops with HAND_EDIT_CONFLICT.
"""
from __future__ import annotations

import fnmatch
import re
import shutil
from pathlib import Path

from .util import ForgeError, KNOWLEDGE_DIR, UsageError, load_json, save_json, sha256_file

COLOUR_OPS = ("hue", "tint", "levels")


def _img():
    try:
        from PIL import Image
        return Image
    except ImportError as e:
        raise ForgeError("PILLOW_MISSING", "Pillow is not installed", "pip install Pillow (or run Install.ps1)") from e


def _open(path: Path):
    """Image.open with a named error: a file Pillow cannot read stops with IMAGE_UNREADABLE, not a crash."""
    Image = _img()
    try:
        im = Image.open(path)
        im.load()
        return im
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise ForgeError("IMAGE_UNREADABLE", f"{Path(path).name} cannot be read as an image: {e}",
                         "give a PNG, JPG, TGA or BMP Pillow can open (re-save it in an image editor); for a recorded op "
                         "whose file broke, mrforge tex reset <texture> and add the op again") from e


def kind_of(name: str) -> dict:
    # A folder-qualified key; shared textures carry the hero's number behind the ending (T_Common_Body_N_1062).
    name = re.sub(r"(_\d+)+$", "", name.rsplit("/", 1)[-1])
    data = load_json(KNOWLEDGE_DIR / "texture_kinds.json")
    for k in sorted(data["kinds"], key=lambda k: -len(k["suffix"])):
        if name.upper().endswith(k["suffix"].upper()):
            return k
    return {"suffix": "", **data["default"]}


def ops_path(root: Path) -> Path:
    return Path(root) / "work" / "ops.json"


def load_ops(root: Path) -> dict:
    return load_json(ops_path(root), {"textures": {}})


def save_ops(root: Path, ops: dict) -> None:
    save_json(ops_path(root), ops)


def parse_color(text: str) -> tuple[int, int, int]:
    t = text.strip().lstrip("#")
    if len(t) == 6:
        try:
            return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            pass
    parts = [p for p in t.replace(" ", ",").split(",") if p]
    if len(parts) == 3:
        try:
            vals = [float(p) for p in parts]
            if all(v <= 1.0 for v in vals):
                vals = [v * 255 for v in vals]
            return tuple(int(round(max(0, min(255, v)))) for v in vals)  # type: ignore[return-value]
        except ValueError:
            pass
    raise UsageError(f"{text!r} is not a colour", "use #rrggbb or r,g,b")


# --- pure image ops (deterministic) ------------------------------------------

def op_hue(img, shift: float):
    Image = _img()
    rgba = img.convert("RGBA")
    a = rgba.getchannel("A")
    h, s, v = rgba.convert("RGB").convert("HSV").split()
    off = int(round((shift % 360) / 360.0 * 256)) % 256
    h = h.point(lambda x: (x + off) % 256)
    out = Image.merge("HSV", (h, s, v)).convert("RGB").convert("RGBA")
    out.putalpha(a)
    return out


def op_tint(img, color: tuple[int, int, int], strength: float):
    Image = _img()
    rgba = img.convert("RGBA")
    a = rgba.getchannel("A")
    gray = rgba.convert("L")
    chans = [gray.point(lambda x, c=c: x * c // 255) for c in color]
    tinted = Image.merge("RGB", chans)
    out = Image.blend(rgba.convert("RGB"), tinted, max(0.0, min(1.0, strength))).convert("RGBA")
    out.putalpha(a)
    return out


def op_levels(img, black: int, white: int, gamma: float):
    if not (0 <= black < white <= 255) or gamma <= 0:
        raise UsageError("levels need 0 <= black < white <= 255 and gamma > 0",
                         "e.g. mrforge tex levels <texture> --black 10 --white 240 --gamma 1.0")
    rgba = img.convert("RGBA")
    lut = []
    for x in range(256):
        t = min(1.0, max(0.0, (x - black) / float(white - black)))
        lut.append(int(round((t ** (1.0 / gamma)) * 255)))
    r, g, b, a = rgba.split()
    Image = _img()
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), a))


def op_overlay(img, overlay_path: Path, opacity: float, at: tuple[int, int] | None):
    Image = _img()
    base = img.convert("RGBA")
    ov = _open(overlay_path).convert("RGBA")
    if at is None:
        ov = ov.resize(base.size, Image.LANCZOS)
        pos = (0, 0)
    else:
        pos = at
    if opacity < 1.0:
        alpha = ov.getchannel("A").point(lambda x: int(x * max(0.0, opacity)))
        ov.putalpha(alpha)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    layer.paste(ov, pos)
    out = Image.alpha_composite(base, layer)
    out.putalpha(base.getchannel("A"))  # keep the vanilla alpha (it is often a mask channel)
    return out


def op_replace(img, src: Path, keep_size: bool, size: tuple[int, int] | None = None):
    """The new image at `size` (the game's texture size; default: the current image's size), or at its own size with
    keep_size."""
    new = _open(src).convert("RGBA")
    target = tuple(size) if size else img.size
    if not keep_size and new.size != target:
        new = _resize(new, target)
    return new


def game_size(rec: dict | None, fallback: tuple[int, int]) -> tuple[int, int]:
    """The texture's size in the game package header (lock width/height), else `fallback` (the extracted PNG's size).

    The two differ when the cook dropped the top mip: T_1032304_Equip_03_N says 2048x2048 with 11 mips and stores
    1024..1 only (mip 0 = 1024, no .uptnl extracted), so the extracted PNG is 1024 while the game slot is 2048."""
    w, h = (rec or {}).get("width"), (rec or {}).get("height")
    if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
        return (w, h)
    return tuple(fallback)  # type: ignore[return-value]


def apply_mask(original, edited, mask_path: Path):
    """Edited where the mask is white, original where black. The mask and the original are resized to the edited
    image (a replace --keep-size can change the size), so the mask always applies."""
    Image = _img()
    m = _open(mask_path).convert("L")
    if m.size != edited.size:
        m = m.resize(edited.size, Image.LANCZOS)
    if original.size != edited.size:
        original = _resize(original, edited.size)
    return Image.composite(edited.convert("RGBA"), original.convert("RGBA"), m)


def run_ops(vanilla_png: Path, ops: list[dict], sources: Path, size: tuple[int, int] | None = None):
    """Ops on vanilla. `size` = the game's texture size: a vanilla PNG smaller than that (top mip not stored) is scaled
    up first, so every op, and a replace without --keep-size, ships the size the game package declares."""
    img = _open(vanilla_png).convert("RGBA")
    if size and tuple(size) != img.size:
        img = _resize(img, size)
    for op in ops:
        before = img
        k = op["op"]
        if k == "hue":
            img = op_hue(img, op["shift"])
        elif k == "tint":
            img = op_tint(img, tuple(op["color"]), op["strength"])
        elif k == "levels":
            img = op_levels(img, op["black"], op["white"], op["gamma"])
        elif k == "overlay":
            img = op_overlay(img, sources / op["file"], op.get("opacity", 1.0), tuple(op["at"]) if op.get("at") else None)
        elif k == "replace":
            img = op_replace(img, sources / op["file"], op.get("keep_size", False), size)
        else:
            raise ForgeError("UNKNOWN_OP", f"unknown texture op {k!r} in ops.json",
                             "work/ops.json was edited by hand or by a newer forge: mrforge tex reset <texture> and redo "
                             "the edit (ops: hue, tint, levels, overlay, replace)")
        if op.get("mask"):
            img = apply_mask(before, img, sources / op["mask"])
    return img


# --- project integration ----------------------------------------------------

def _resize(img, size):
    """Scale each channel by itself. Pillow scales RGBA weighted by alpha, which blackens the colour wherever alpha is 0,
    and in the game's textures alpha is often a mask, not transparency."""
    Image = _img()
    if img.mode != "RGBA":
        return img.resize(tuple(size), Image.LANCZOS)
    return Image.merge("RGBA", [c.resize(tuple(size), Image.LANCZOS) for c in img.split()])


def sharing(lock: dict, name: str) -> list[str]:
    """Other textures with the same work PNG: names that differ only in case, extracted before 1.14."""
    recs = lock.get("textures", {})
    mine = recs[name]["work_png"].lower() if name in recs else None
    return sorted(n for n, r in recs.items() if n != name and r["work_png"].lower() == mine)


def shared_png(lock: dict, name: str) -> ForgeError:
    other = sharing(lock, name)
    return ForgeError("WORK_PNG_SHARED", f"{name} and {other[0]} share {lock['textures'][name]['work_png']}: their names differ only "
                      "in case", "give each its own file: mrforge extract " + " ".join(f"--package {lock['textures'][n]['package']}"
                                                                                       for n in (name, *other)))


def _is_work_picture(p: Path) -> bool:
    """A project's own work PNG: a result the forge rewrites (reset, own, an op), not a source to follow."""
    return p.parent.name == "textures" and p.parent.parent.name == "work" and (p.parents[2] / "mrforge.json").is_file()


def textures(lock: dict) -> dict:
    return lock.get("textures", {})


def match(lock: dict, pattern: str) -> list[str]:
    """Lock keys a texture argument names: the key itself, a glob over keys or bare names, or the tail of a
    folder-qualified key (SpiderMine/Texture/T_x). A bare name shared by textures in different folders is
    ambiguous and stops: give the folder."""
    keys = list(textures(lock))
    pat = pattern.replace("\\", "/").strip("/")
    if pat in keys:
        return [pat]
    names = [n for n in keys if fnmatch.fnmatchcase(n, pat) or n.endswith("/" + pat)
             or ("/" not in pat and fnmatch.fnmatchcase(n.rsplit("/", 1)[-1], pat))]
    if not names:
        raise ForgeError("TEXTURE_NOT_EXTRACTED", f"no extracted texture matches {pattern!r}",
                         "mrforge tex list; mrforge extract --textures <glob>; a shared one or another skin's: "
                         "mrforge extract --package <path from mrforge skin inspect>")
    if not any(c in pat for c in "*?[") and len(names) > 1:
        raise ForgeError("TEXTURE_AMBIGUOUS", f"{pattern!r} names {len(names)} textures in different folders: "
                         f"{', '.join(sorted(names))}", "give the folder too, e.g. " + sorted(names)[0])
    return sorted(names)


def _copy_source(root: Path, src: str | None, prefix: str) -> str | None:
    if not src:
        return None
    p = Path(src)
    if not p.is_file():
        raise UsageError(f"file not found: {src}", "give the path of an existing image file")
    _open(p)  # unreadable images stop here, before anything is copied or recorded
    dest_dir = Path(root) / "work" / "sources"
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = f"{prefix}_{sha256_file(p)[:12]}{p.suffix.lower()}"
    if not (dest_dir / name).exists():
        shutil.copyfile(p, dest_dir / name)
    return name


def add_op(root: Path, lock: dict, pattern: str, op: dict, force: bool = False, mask: str | None = None,
           src: str | None = None) -> dict:
    names = match(lock, pattern)
    warnings = []
    if op["op"] in COLOUR_OPS:
        for n in names:
            k = kind_of(n)
            if k["colour_ops"] == "refused" and not force:
                raise ForgeError("COLOUR_OP_ON_NORMAL_MAP", f"{n} is a {k['kind']} map: {k['note']}",
                                 "edit the _D colour texture instead, or pass --force if you really mean it")
            if k["colour_ops"] == "warn":
                warnings.append(f"{n}: {k['note']}")
    if src:
        op["file"] = _copy_source(root, src, op["op"])
        if not _is_work_picture(Path(src).resolve()):
            op["origin"] = str(Path(src).resolve())  # build re-captures the image when a recipe rewrites it here
    if mask:
        op["mask"] = _copy_source(root, mask, "mask")
    ops = load_ops(root)
    for n in names:
        if op["op"] != "replace":  # replace is the documented way to capture hand paint
            _check_hand_edit(root, lock, ops, n)
        rec = ops["textures"].setdefault(n, {"ops": []})
        if op["op"] == "replace":
            rec["ops"] = []  # a replace makes earlier ops on this texture meaningless
        rec["ops"].append(dict(op))
    # Render every texture before writing anything: a bad op (levels out of range, unreadable image) then leaves
    # ops.json and the work PNGs as they were, even when a glob matched several textures.
    rendered = {n: _render(root, lock, n, ops) for n in names}
    regenerated = [_write(root, lock, n, ops, rendered[n]) for n in names]
    save_ops(root, ops)
    return {"textures": names, "op": op, "warnings": warnings, "outputs": regenerated}


def refresh_sources(root: Path, lock: dict) -> list[str]:
    """Re-capture replace sources whose original file changed since it was recorded (a paint recipe rewrote it).
    Without this the build ships the copy taken at `tex replace` time. Returns one warning per refreshed texture."""
    ops = load_ops(root)
    names = []
    for n, rec in ops["textures"].items():
        for op in rec.get("ops", []):
            org = Path(op["origin"]) if op.get("origin") else None
            if org and _is_work_picture(org):
                continue  # recorded before 1.14: the captured picture stays what it was
            if op.get("file") and org and org.is_file():
                now = _copy_source(root, str(org), op["op"])
                if now != op["file"]:
                    op["file"] = now
                    names.append(n)
    if not names:
        return []
    names = sorted(set(names))
    for n in names:
        _write(root, lock, n, ops, _render(root, lock, n, ops))
    save_ops(root, ops)
    return [f"{n}: source image changed on disk since tex replace; re-captured" for n in names]


def _check_hand_edit(root: Path, lock: dict, ops: dict, name: str) -> None:
    rec = ops["textures"].get(name)
    work = Path(root) / lock["textures"][name]["work_png"]
    if sharing(lock, name):
        raise shared_png(lock, name)
    if rec and rec.get("ops") and rec.get("generated_sha256") and work.is_file():
        if sha256_file(work) != rec["generated_sha256"]:
            raise ForgeError("HAND_EDIT_CONFLICT", f"{work.name} was painted after its ops ran; regenerating would lose that paint",
                             f"capture it first: mrforge tex replace {name} <copy of the painted PNG>")
    if (not rec or not rec.get("ops")) and work.is_file():
        if sha256_file(work) != lock["textures"][name]["png_sha256"]:
            raise ForgeError("HAND_EDIT_CONFLICT", f"{work.name} has hand paint and no ops; an op would overwrite it",
                             f"capture it first: mrforge tex replace {name} <copy of the painted PNG>")


def _render(root: Path, lock: dict, name: str, ops: dict):
    """The texture's ops run on vanilla, in memory; None when it has no ops (the work PNG becomes vanilla)."""
    rec = ops["textures"].get(name)
    if not rec or not rec.get("ops"):
        return None
    t = lock["textures"][name]
    van = Path(root) / t["vanilla_png"]
    with _open(van) as im:
        size = game_size(t, im.size)
    return run_ops(van, rec["ops"], Path(root) / "work" / "sources", size)


def _write(root: Path, lock: dict, name: str, ops: dict, img) -> str:
    t = lock["textures"][name]
    work = Path(root) / t["work_png"]
    rec = ops["textures"].get(name)
    if img is None:
        shutil.copyfile(Path(root) / t["vanilla_png"], work)
        if rec is not None:
            rec.pop("generated_sha256", None)
        return t["work_png"]
    work.parent.mkdir(parents=True, exist_ok=True)
    img.save(work, format="PNG", optimize=False)
    rec["generated_sha256"] = sha256_file(work)
    return t["work_png"]


def regenerate(root: Path, lock: dict, name: str, ops: dict) -> str:
    return _write(root, lock, name, ops, _render(root, lock, name, ops))


def regenerate_all(root: Path, lock: dict) -> list[str]:
    ops = load_ops(root)
    out = []
    for name, rec in ops["textures"].items():
        if rec.get("ops") and name in lock.get("textures", {}):
            _check_hand_edit(root, lock, ops, name)
            out.append(regenerate(root, lock, name, ops))
    if out:
        save_ops(root, ops)
    return out


def at_game_size(root: Path, rec: dict, tmp: Path) -> Path:
    """The work PNG, or a scaled copy in tmp when the game declares a larger size than it stores (see game_size)."""
    work = Path(root) / rec["work_png"]
    with _open(work) as im:
        size = game_size(rec, im.size)
        if size == im.size:
            return work
    out = Path(tmp) / work.name
    out.parent.mkdir(parents=True, exist_ok=True)
    run_ops(work, [], Path(root) / "work" / "sources", size).save(out, format="PNG")
    return out


def reset(root: Path, lock: dict, pattern: str) -> list[str]:
    names = match(lock, pattern)
    ops = load_ops(root)
    for n in names:
        ops["textures"].pop(n, None)
        t = lock["textures"][n]
        shutil.copyfile(Path(root) / t["vanilla_png"], Path(root) / t["work_png"])
    save_ops(root, ops)
    return names


def changed(root: Path, lock: dict) -> list[str]:
    out = []
    for n, t in lock.get("textures", {}).items():
        w = Path(root) / t["work_png"]
        if w.is_file() and sha256_file(w) != t["png_sha256"]:
            out.append(n)
    return sorted(out)


def listing(root: Path, lock: dict) -> list[dict]:
    ops = load_ops(root)
    ch = set(changed(root, lock))
    out = []
    Image = _img()
    for n, t in sorted(lock.get("textures", {}).items()):
        k = kind_of(n)
        row = {"name": n, "kind": k["kind"], "size": f"{t.get('width')}x{t.get('height')}", "format": t.get("format"),
               "mips": t.get("mips"), "changed": n in ch, "ops": len(ops["textures"].get(n, {}).get("ops", [])),
               "work_png": t["work_png"], "shared_from_other_skin": t.get("other_skin", False)}
        try:
            with Image.open(Path(root) / t["vanilla_png"]) as im:  # header only
                stored = im.size
        except (OSError, ValueError):
            stored = None
        if stored and stored != game_size(t, stored):
            row["note"] = (f"the game package declares {row['size']} but stores {stored[0]}x{stored[1]} at most (top mip "
                           "not shipped); edits are scaled to the declared size")
        out.append(row)
    return out


def sheet(root: Path, lock: dict, names: list[str] | None = None, thumb: int = 512) -> dict:
    Image = _img()
    from PIL import ImageDraw
    if names:  # same matcher as the other tex actions: unknown names stop with TEXTURE_NOT_EXTRACTED
        names = list(dict.fromkeys(n for pat in names for n in match(lock, pat)))
    names = names or changed(root, lock)
    if not names:
        raise ForgeError("NOTHING_CHANGED", "no texture differs from vanilla", "edit one first (mrforge tex hue ...)")
    pad, label = 8, 18
    w = 2 * thumb + 3 * pad
    h = len(names) * (thumb + label + pad) + pad
    canvas = Image.new("RGB", (w, h), (32, 32, 32))
    draw = ImageDraw.Draw(canvas)
    y = pad
    for n in names:
        t = lock["textures"][n]
        for col, rel_ in enumerate((t["vanilla_png"], t["work_png"])):
            with Image.open(Path(root) / rel_) as src:
                im = src.convert("RGBA")
            im.thumbnail((thumb, thumb))
            bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
            bg.alpha_composite(im)
            canvas.paste(bg.convert("RGB"), (pad + col * (thumb + pad), y + label))
        draw.text((pad, y + 2), f"{n}   vanilla | edited", fill=(230, 230, 230))
        y += thumb + label + pad
    out = Path(root) / "build" / "preview" / "sheet.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return {"sheet": str(out), "textures": names, "size": [w, h]}
