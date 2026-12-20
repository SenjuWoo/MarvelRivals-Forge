"""mrforge rebase: move a project to the installed game build after a patch, keeping every edit.

Edits are stored as ops replayed on vanilla (textures, materials, physics, sounds) or as .blend files, so a rebase
re-extracts the same vanilla data for the new build and checks what the patch changed:
- packages (textures, materials, physics): extracted again; ops replay at build on the new vanilla. A hand-edited
  work JSON/PNG is kept and named when its vanilla changed in the patch.
- meshes: exported again; an unchanged .uemodel (the export is byte-deterministic) keeps the .blend. A changed one
  is re-imported, the old .blend is backed up and the logged scripted edits (mesh inflate) are replayed.
- sounds: banks extracted again; when a bank changed, every replacement is re-targeted by its event name.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from . import project as P
from . import snd as SN
from .extract import load_lock
from .util import ForgeError, load_json, save_json, sha256_file


def _stale(root: Path, cl: int) -> dict:
    m = P.manifest(root)
    lk = load_lock(root, required=False)
    exp = load_json(root / "work" / "mesh" / "export.json", {})
    st = SN.load_state(root, required=False)
    have = {"project": m.get("game_changelist"), "packages": lk.get("changelist") if lk.get("packages") else None,
            "meshes": exp.get("changelist") if exp.get("meshes") else None,
            "sounds": st.get("changelist") if st.get("banks") else None}
    return {k: v for k, v in have.items() if v and v != cl}


def stale_parts(root: Path, cl: int) -> dict:
    """Parts of the project extracted for another game build ({} when current)."""
    return _stale(Path(root), cl)


def _edited_packages(root: Path, lk: dict) -> tuple[dict[str, str], set[str]]:
    """(hand-edited package -> its work file, every package an edit touches): recorded ops (textures, materials,
    physics) plus work files that differ from vanilla."""
    hand: dict[str, str] = {}
    edited: set[str] = set()
    for kind in ("materials", "physics"):
        for key, rec in lk.get(kind, {}).items():
            if rec.get("new"):
                continue  # a new blueprint (phys springs --new-lobby) has no vanilla data to re-extract
            w = root / rec["work_json"]
            if w.is_file() and sha256_file(w) != rec["json_sha256"]:
                hand[rec["package"]] = rec["work_json"]
    tex_ops = load_json(root / "work" / "ops.json", {"textures": {}}).get("textures", {})
    for name, rec in lk.get("textures", {}).items():
        w = root / rec["work_png"]
        ops = tex_ops.get(name, {})
        if w.is_file() and sha256_file(w) != rec["png_sha256"] and sha256_file(w) != ops.get("generated_sha256"):
            hand[rec["package"]] = rec["work_png"]
        if ops.get("ops") or (w.is_file() and sha256_file(w) != rec["png_sha256"]):
            edited.add(rec["package"])
    mat_ops = load_json(root / "work" / "mat_ops.json", {})
    for key in set(mat_ops.get("materials", {})) | set(mat_ops.get("added", {})):
        if (mat_ops.get("materials", {}).get(key) or mat_ops.get("added", {}).get(key)) and key in lk.get("materials", {}):
            edited.add(lk["materials"][key]["package"])
    phys_ops = load_json(root / "work" / "phys_ops.json", {"assets": {}}).get("assets", {})
    for key, ops in phys_ops.items():
        if ops and key in lk.get("physics", {}):
            edited.add(lk["physics"][key]["package"])
    edited |= set(hand)
    return hand, edited


def _drop_from_lock(lk: dict, gone: set[str]) -> None:
    """Remove packages and every record that points at them, so a later extract merge cannot bring them back."""
    for p in gone:
        lk.get("packages", {}).pop(p, None)
    for kind in ("textures", "materials", "physics"):
        for key in [k for k, rec in lk.get(kind, {}).items() if rec.get("package") in gone]:
            del lk[kind][key]


def _packages(root: Path, cl: int, game_arg, warnings: list[str]) -> dict | None:
    from . import extract as E
    from . import index as I
    lk = load_lock(root, required=False)
    before = {p: v["files"] for p, v in lk.get("packages", {}).items()}
    if not before:
        return None
    idx = I.load(cl)
    hand, edited = _edited_packages(root, lk)
    gone = [p for p in before if not I.exists(idx, p)]
    gone_edited = sorted(p for p in gone if p in edited)
    if gone_edited:
        raise ForgeError("REBASE_PACKAGE_GONE", f"edited assets not in build {cl} any more: {gone_edited[:10]}",
                         "the patch removed or renamed assets this mod edits; start a new project for the new names "
                         "(mrforge skin inspect <id> lists them) and redo those edits there")
    dropped = sorted(gone)
    if dropped:
        # Never edited (field report 2026-12-11, S11.5 removed T_1032304_Head_N): the mod does not need them.
        _drop_from_lock(lk, set(dropped))
        from .extract import lock_path
        save_json(lock_path(root), lk)
        for p in dropped:
            before.pop(p)
        warnings.append(f"{len(dropped)} unedited package(s) are not in build {cl} any more and were dropped from "
                        f"vanilla.lock.json: {dropped[:10]}")
        if not before:
            return {"packages": 0, "changed_in_patch": [], "hand_edits_kept": [], "dropped_unedited": dropped}
    r = E.run(root, extra=list(before), game_arg=game_arg)
    after = load_lock(root)["packages"]
    changed = sorted(p for p in before if after.get(p, {}).get("files") != before[p])
    warnings += [w for w in r["warnings"] if "kept your edited" not in w]
    for p in changed:
        if p in hand:
            warnings.append(f"{hand[p]}: hand edit kept, but its vanilla changed in the patch; re-check it "
                            "(or reset it and redo the edit as ops)")
    return {"packages": len(before), "changed_in_patch": changed, "hand_edits_kept": sorted(hand.values()),
            "dropped_unedited": dropped}


def _replay_inflate(root: Path, stem: str, warnings: list[str]) -> list[dict]:
    from . import mesh as X
    log = load_json(root / "work" / "mesh" / "edits.json", {"edits": []})
    lobby = stem.endswith("_Lobby")
    spec = root / "build" / "inflate.json"
    blend = root / "work" / "mesh" / f"{stem}.blend"
    done = []
    for e in log["edits"]:
        if e.get("op") != "inflate" or (e["mesh"] == "game" and lobby) or (e["mesh"] == "lobby" and not lobby):
            continue
        save_json(spec, {"bones": [{"bone": b, "factor": e["factor"]} for b in e["bones"]],
                         "children": e.get("children", True)})
        X.run_blender(["inflate", str(blend), str(spec)])
        done.append({"bones": e["bones"], "factor": e["factor"]})
    return done


def _meshes(root: Path, game_arg, warnings: list[str]) -> dict | None:
    from . import mesh as X
    mdir = root / "work" / "mesh"
    exp = load_json(mdir / "export.json", {})
    if not exp.get("meshes"):
        return None
    old_cl = exp.get("changelist")
    um = {x["package"]: mdir / "vanilla" / x["uemodel"] for x in exp["meshes"] if x.get("uemodel")}
    before = {p: sha256_file(f) for p, f in um.items() if f.is_file()}
    lobby = any(Path(p).stem.endswith("_Lobby") for p in um)
    X.export(root, lobby=lobby, game_arg=game_arg, names=sorted(um))  # the same meshes as before
    out = {"meshes": len(um), "changed_in_patch": [], "reimported": [], "replayed": {}, "backups": []}
    from . import tools as T
    addon = None
    for pkg, f in um.items():
        if f.is_file() and before.get(pkg) == sha256_file(f):
            continue
        stem = Path(pkg).stem
        out["changed_in_patch"].append(pkg)
        blend = mdir / f"{stem}.blend"
        van = load_json(mdir / f"{stem}.vanilla.json", {})
        edited = blend.is_file() and van.get("blend_sha256") and sha256_file(blend) != van["blend_sha256"]
        if edited:
            bak = mdir / f"{stem}.pre-{old_cl}.blend"
            shutil.copyfile(blend, bak)
            out["backups"].append(bak.name)
        addon = addon or T.tool_dir(T.require("ueformat-blender"))
        res = X.run_blender(["import", str(addon), str(f), str(blend)])
        save_json(mdir / f"{stem}.vanilla.json",
                  {**{k: res[k] for k in ("meshes", "armatures")}, "blend_sha256": sha256_file(blend)})
        out["reimported"].append(blend.name)
        if edited:
            out["replayed"][stem] = _replay_inflate(root, stem, warnings)
            warnings.append(f"{stem}: the patch changed this mesh; scripted edits were replayed on the new mesh, "
                            f"hand edits made in Blender must be redone (old file: work/mesh/{stem}.pre-{old_cl}.blend)")
    return out


def _sounds(root: Path, groot: Path, cl: int, warnings: list[str]) -> dict | None:
    st = SN.load_state(root, required=False)
    if not st.get("banks"):
        return None
    m = P.manifest(root)
    before = {rel: b["sha256"] for rel, b in st["banks"].items()}
    r = SN.extract_banks(root, groot, cl, m["skin_id"], list(before))
    warnings += r["warnings"]
    st = SN.load_state(root)
    changed = sorted(rel for rel in before if st["banks"].get(rel, {}).get("sha256") != before[rel])
    retargeted = {rel: SN.retarget(root, rel) for rel in changed if SN.load_ops(root)["replace"].get(rel)}
    for rel, res in retargeted.items():
        for g in res["lost"]:
            warnings.append(f"{rel}: {g} is not in the patched bank; its replacement was dropped (mrforge sound list)")
    return {"banks": len(before), "changed_in_patch": changed, "retargeted": retargeted}


def rebase(root: Path, game_arg=None) -> dict:
    from .game import find_game, version
    from .index import load as load_index
    from .sync import require_usmap
    root = Path(root).resolve()
    groot, _ = find_game(game_arg)
    cl = version(groot)["changelist"]
    stale = _stale(root, cl)
    if not stale:
        return {"changelist": cl, "up_to_date": True, "next": "mrforge build"}
    require_usmap(cl)
    load_index(cl)
    t0 = time.time()
    warnings: list[str] = []
    m = P.manifest(root)
    old = m.get("game_changelist")
    m["game_changelist"] = cl
    m.setdefault("rebased", []).append({"from": old, "to": cl, "date": time.strftime("%Y-%m-%d")})
    P.save_manifest(root, m)
    out = {"from": sorted(set(stale.values())), "to": cl,
           "packages": _packages(root, cl, game_arg, warnings),
           "meshes": _meshes(root, game_arg, warnings),
           "sounds": _sounds(root, groot, cl, warnings),
           "seconds": round(time.time() - t0, 1), "warnings": warnings,
           "next": "mrforge build, then mrforge validate (and look in game again: a patch can change how a mod shows)"}
    return out
