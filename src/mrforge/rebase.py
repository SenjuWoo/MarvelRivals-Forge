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

import os
import shutil
import time
from pathlib import Path

from . import project as P
from . import snd as SN
from .extract import load_lock
from .util import ForgeError, load_json, save_json, sha256_file


def pending_path(root: Path) -> Path:
    """What an unfinished rebase did so far, from its first write until everything is through: the build it left, which
    export each .blend and which bank each sound replacement comes from, the backups, and the warnings to repeat."""
    return Path(root) / "work" / "rebase-pending.json"


def _pending(root: Path) -> dict:
    return load_json(pending_path(root), {})


def _save(root: Path, pend: dict) -> None:
    save_json(pending_path(root), pend)


def _warn(root: Path, pend: dict, text: str) -> None:
    if text not in pend["warnings"]:
        pend["warnings"].append(text)
        _save(root, pend)


def _stale(root: Path, cl: int) -> dict:
    m = P.manifest(root)
    lk = load_lock(root, required=False)
    exp = load_json(root / "work" / "mesh" / "export.json", {})
    st = SN.load_state(root, required=False)
    have = {"project": m.get("game_changelist"), "packages": lk.get("changelist") if lk.get("packages") else None,
            "meshes": exp.get("changelist") if exp.get("meshes") else None,
            "sounds": st.get("changelist") if st.get("banks") else None}
    stale = {k: v for k, v in have.items() if v and v != cl}
    pend = _pending(root)
    if pend:  # also when the game went back to the old build meanwhile
        stale["unfinished rebase"] = pend["from"] or pend["to"]
    return stale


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
    from . import mat as M
    mat_ops = M.load_ops(root)
    for key in M.edited_keys(mat_ops) | set(mat_ops["copies"].values()):
        if key in lk.get("materials", {}):
            edited.add(lk["materials"][key]["package"])
    for rec in lk.get("textures", {}).values():
        if rec.get("own_copy_of") in lk["textures"]:  # the copy is made from this one
            edited.add(lk["textures"][rec["own_copy_of"]]["package"])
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


def _package_plan(root: Path, cl: int) -> tuple[dict[str, str], set[str]]:
    """_edited_packages, refused when the patch removed a package this mod edits."""
    from . import index as I
    lk = load_lock(root, required=False)
    hand, edited = _edited_packages(root, lk)
    idx = I.load(cl)
    gone_edited = sorted(p for p in lk.get("packages", {}) if p in edited and not I.exists(idx, p))
    if gone_edited:
        raise ForgeError("REBASE_PACKAGE_GONE", f"edited assets not in build {cl} any more: {gone_edited[:10]}",
                         "the patch removed or renamed assets this mod edits; start a new project for the new names "
                         "(mrforge skin inspect <id> lists them) and redo those edits there")
    return hand, edited


def _packages(root: Path, cl: int, game_arg, pend: dict, hand: dict[str, str], edited: set[str]) -> dict | None:
    from . import extract as E
    from . import index as I
    lk = load_lock(root, required=False)
    before = {p: v["files"] for p, v in lk.get("packages", {}).items()}
    if not before:
        return None
    idx = I.load(cl)
    dropped = sorted(p for p in before if not I.exists(idx, p))
    if dropped:
        # Never edited (field report 2026-12-11, S11.5 removed T_1032304_Head_N): the mod does not need them.
        _drop_from_lock(lk, set(dropped))
        from .extract import lock_path
        save_json(lock_path(root), lk)
        for p in dropped:
            before.pop(p)
            pend.get("package_files", {}).pop(p, None)
        _warn(root, pend, f"{len(dropped)} unedited package(s) are not in build {cl} any more and were dropped from "
              f"vanilla.lock.json: {dropped[:10]}")
        if not before:
            return {"packages": 0, "changed_in_patch": [], "hand_edits_kept": [], "dropped_unedited": dropped}
    seen = pend.setdefault("package_files", {})  # what each package was when its warnings were last written down
    for p, files in before.items():
        seen.setdefault(p, files)
    _save(root, pend)
    r = E.run(root, extra=list(before), game_arg=game_arg, rebasing=True)
    after = load_lock(root)["packages"]
    changed = sorted(p for p in before if after.get(p, {}).get("files") != seen[p])
    pend["packages_changed"] = sorted({*pend.get("packages_changed", []), *changed})
    from . import share as SH
    renewed = {load_lock(root)["textures"][n]["package"] for n in SH.refresh(root, pend["packages_changed"])}
    for w in r["warnings"]:
        if "kept your edited" not in w:
            _warn(root, pend, w)
    for p in sorted({*changed, *renewed}):
        if p in hand:
            _warn(root, pend, f"{hand[p]}: hand edit kept, but its vanilla changed in the patch; re-check it "
                  "(or reset it and redo the edit as ops)")
    seen.update({p: after.get(p, {}).get("files") for p in before})
    _save(root, pend)
    return {"packages": len(before), "changed_in_patch": pend["packages_changed"], "hand_edits_kept": sorted(hand.values()),
            "dropped_unedited": dropped}


def _replay_inflate(root: Path, stem: str) -> list[dict]:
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


def _edited_blend(mdir: Path, stem: str) -> bool:
    """The .blend is not the import mrforge recorded (without a record nobody knows, so it counts as edited)."""
    blend, van = mdir / f"{stem}.blend", load_json(mdir / f"{stem}.vanilla.json", {})
    return blend.is_file() and sha256_file(blend) != van.get("blend_sha256")


def _keep_blend(mdir: Path, stem: str, old_cl) -> str:
    """Copy an edited .blend before a new import takes its place; returns the copy's name. A copy that is already there
    is never written over: other bytes get a name of their own."""
    blend = mdir / f"{stem}.blend"
    sha = sha256_file(blend)
    for f in sorted(mdir.glob("*.blend")):
        if f.name.startswith(f"{stem}.pre-") and sha256_file(f) == sha:
            return f.name
    n, bak = 1, mdir / f"{stem}.pre-{old_cl}.blend"
    while bak.exists():
        n += 1
        bak = mdir / f"{stem}.pre-{old_cl}-{n}.blend"
    tmp = bak.with_suffix(".copying")
    shutil.copyfile(blend, tmp)
    os.replace(tmp, bak)
    return bak.name


def _mesh_plan(root: Path, cl: int) -> dict:
    """Which exported meshes the new build still has. {"game": [...], "own": [...], "gone": [...]}

    own: packages only the mod has (a copy under its own path, listed in the manifest's `adds` or absent in the old
    build's index too): nothing to export again, they stay as they are. gone: the patch removed them; an edited one
    stops the rebase here, before anything is written."""
    from . import index as I
    mdir = root / "work" / "mesh"
    exp = load_json(mdir / "export.json", {})
    rows = [x["package"] for x in exp.get("meshes", []) if x.get("uemodel")]
    plan = {"game": [], "own": [], "gone": []}
    if not rows:
        return plan
    idx = I.load(cl)
    before = I.load(_pending(root).get("meshes", {}).get("from") or exp.get("changelist") or cl, required=False)
    adds = {I.norm_pkg(a).lower() for a in P.manifest(root).get("adds", [])}
    for p in rows:
        if I.exists(idx, p):
            plan["game"].append(p)
        elif p.lower() in adds or (before and not I.exists(before, p)):
            plan["own"].append(p)
        else:
            plan["gone"].append(p)
    lost = [Path(p).stem for p in plan["gone"] if _edited_blend(mdir, Path(p).stem)]
    if lost:
        raise ForgeError("REBASE_PACKAGE_GONE", f"edited meshes not in build {cl}: {lost[:10]}",
                         "if this mod adds them under its own path, list their packages under \"adds\" in mrforge.json "
                         "and rebase again; if the patch renamed them, start a new project for the new names "
                         "(mrforge skin inspect <id>)")
    return plan


def _meshes(root: Path, plan: dict, game_arg, pend: dict, cl: int) -> dict | None:
    """Export the game's meshes again and re-import the ones that changed since their .blend was imported."""
    from . import mesh as X
    from . import tools as T
    mdir = root / "work" / "mesh"
    exp = load_json(mdir / "export.json", {})
    if not exp.get("meshes"):
        return None
    st = pend.setdefault("meshes", {"from": exp.get("changelist"), "imported": {}, "edited": [], "changed_in_patch": [],
                                    "reimported": [], "replayed": {}, "backups": []})
    um = {x["package"]: mdir / "vanilla" / x["uemodel"] for x in exp["meshes"]
          if x.get("uemodel") and x["package"] in plan["game"]}
    for pkg, f in um.items():  # which export each .blend comes from (None: gone, unknown); stays until a new import
        st["imported"].setdefault(pkg, sha256_file(f) if f.is_file() else None)
    _save(root, pend)
    if um:
        X.export(root, game_arg=game_arg, names=sorted(um), rebasing=True)  # the same meshes as before
    exp = load_json(mdir / "export.json", {})
    exp["changelist"] = cl
    exp["meshes"] = [x for x in exp["meshes"] if x["package"] not in plan["gone"]]
    save_json(mdir / "export.json", exp)
    if plan["own"]:
        _warn(root, pend, f"{[Path(p).stem for p in plan['own']][:10]}: not in the game, only in this mod: kept as they "
              "are; if a mesh they were copied from changed in the patch, copy them again")
    if plan["gone"]:
        _warn(root, pend, f"unedited meshes not in build {cl} any more, dropped from work/mesh/export.json: {plan['gone'][:10]}")
    addon = None
    for pkg, f in um.items():
        stem, now = Path(pkg).stem, sha256_file(f)
        if st["imported"].get(pkg) == now:
            continue
        blend = mdir / f"{stem}.blend"
        bak = None
        if _edited_blend(mdir, stem):
            bak = _keep_blend(mdir, stem, st["from"])
            st["backups"] = sorted({*st["backups"], bak})
            st["edited"] = sorted({*st["edited"], stem})  # a stop after the import must not skip the replay
        _save(root, pend)
        addon = addon or T.tool_dir(T.require("ueformat-blender"))
        new = mdir / f"{stem}.importing.blend"  # an import that fails leaves the old file alone
        try:
            res = X.run_blender(["import", str(addon), str(f), str(new)])
            os.replace(new, blend)
        finally:
            new.unlink(missing_ok=True)
        save_json(mdir / f"{stem}.vanilla.json",
                  {**{k: res[k] for k in ("meshes", "armatures")}, "blend_sha256": sha256_file(blend)})
        if stem in st["edited"]:
            st["replayed"][stem] = _replay_inflate(root, stem)
        st["imported"][pkg] = now
        st["changed_in_patch"] = sorted({*st["changed_in_patch"], pkg})
        st["reimported"] = sorted({*st["reimported"], blend.name})
        if stem in st["edited"]:
            old = [n for n in st["backups"] if n.startswith(f"{stem}.pre-")]
            _warn(root, pend, f"{stem}: the patch changed this mesh; scripted edits were replayed on the new mesh, "
                  f"hand edits made in Blender must be redone (old file: work/mesh/{bak or old[-1]})")
        _save(root, pend)
    return {"meshes": len(um), **{k: st[k] for k in ("changed_in_patch", "reimported", "replayed", "backups")},
            "own_kept": plan["own"], "dropped_unedited": plan["gone"]}


def _sounds(root: Path, groot: Path, cl: int, pend: dict) -> dict | None:
    st = SN.load_state(root, required=False)
    if not st.get("banks"):
        return None
    m = P.manifest(root)
    # bank -> the bytes its replacements point into; moves only when they were pointed at the new ones
    aimed = pend.setdefault("banks", {})
    for rel, b in st["banks"].items():
        aimed.setdefault(rel, b["sha256"])
    _save(root, pend)
    r = SN.extract_banks(root, groot, cl, m["skin_id"], list(aimed))
    for w in r["warnings"]:
        _warn(root, pend, w)
    st = SN.load_state(root)
    done = pend.setdefault("banks_changed", {})
    for rel in sorted(aimed):
        now = st["banks"].get(rel, {}).get("sha256")
        if now == aimed[rel]:
            continue
        res = SN.retarget(root, rel) if SN.load_ops(root)["replace"].get(rel) else None
        for g in (res or {}).get("lost", []):
            _warn(root, pend, f"{rel}: {g} is not in the patched bank; its replacement was dropped (mrforge sound list)")
        done[rel] = res or done.get(rel)
        aimed[rel] = now
        _save(root, pend)
    return {"banks": len(aimed), "changed_in_patch": sorted(done), "retargeted": {k: v for k, v in done.items() if v}}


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
    plan = _mesh_plan(root, cl)  # everything that can be refused is refused before the first write
    hand, edited = _package_plan(root, cl)
    pend = _pending(root) or {"from": P.manifest(root).get("game_changelist"), "warnings": []}
    pend["to"] = cl
    _save(root, pend)
    out = {"from": sorted(set(stale.values())), "to": cl,
           "packages": _packages(root, cl, game_arg, pend, hand, edited),
           "meshes": _meshes(root, plan, game_arg, pend, cl),
           "sounds": _sounds(root, groot, cl, pend),
           "seconds": round(time.time() - t0, 1), "warnings": pend["warnings"],
           "next": "mrforge build, then mrforge validate (and look in game again: a patch can change how a mod shows)"}
    # Last: a rebase that stopped leaves the project on its old build. Each part's own record (vanilla.lock.json,
    # export.json, the sound state) moves when that part is through, because it says what is on disk.
    m = P.manifest(root)
    old = m.get("game_changelist")
    m["game_changelist"] = cl
    if old != cl:
        m.setdefault("rebased", []).append({"from": old, "to": cl, "date": time.strftime("%Y-%m-%d")})
    P.save_manifest(root, m)
    pending_path(root).unlink(missing_ok=True)
    return out
