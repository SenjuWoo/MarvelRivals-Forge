"""mrforge build: every changed asset of the project -> one mod container.

- textures: inject_texture into the vanilla package
- materials, physics: UAssetTool from_json on the edited JSON (physics read back at once, decision D25)
- meshes (changed .blend, or all with force_meshes): Unreal 5.3.2 import + cook (uebuild)
- sounds: the skin's Wwise banks with media replaced in place (snd.py, decision D31)
Packer: retoc when the stage holds legacy assets only; UAssetTool create_mod_iostore when it holds cooked meshes
(retoc refuses tagged cooks; UAssetTool packs both kinds, decision D26) or sound files (--hybrid: banks as loose
entries of the companion pak). A sound-only mod is a single .pak (UAssetTool create_pak), the shape community sound
mods ship (decision D32).

Only changed packages are staged. Output: dist/<PakName>_9999999_P.{pak,utoc,ucas} + dist/receipt.json.
Never obfuscated, stripped or encrypted (decision D8).
"""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from . import mat as M
from . import phys as PH
from . import project as P
from . import share as SH
from . import snd as SN
from . import tex as X
from . import tools as T
from .extract import load_lock
from .sync import require_usmap
from .tools import run_tool
from .util import ForgeError, full_numbered_names, fwd, iter_files, load_json, save_json, sha256_file

SUFFIX = "_9999999_P"
TRIPLE = (".pak", ".utoc", ".ucas")


def triple(root: Path, m: dict) -> dict[str, Path]:
    return {ext: Path(root) / "dist" / f"{m['pak_name']}{SUFFIX}{ext}" for ext in TRIPLE}


def built_files(root: Path, m: dict) -> dict[str, Path]:
    """The files the last build made: the IoStore triple, or the .pak alone for a sound-only mod (receipt container)."""
    tr = triple(root, m)
    rc = load_json(Path(root) / "dist" / "receipt.json", {})
    return {".pak": tr[".pak"]} if rc.get("container") == "pak" else tr


def _changed_materials(root: Path, lk: dict) -> list[str]:
    out = {k for k in M.edited_keys(M.load_ops(root)) if k in lk["materials"]}
    for k, rec in lk["materials"].items():
        w = Path(root) / rec["work_json"]
        if w.is_file() and sha256_file(w) != rec["json_sha256"]:
            out.add(k)
    return sorted(out)


def _changed_physics(root: Path, lk: dict) -> list[str]:
    ops = PH.load_ops(root)["assets"]
    out = set(k for k, v in ops.items() if v and k in lk["physics"])
    for k, rec in lk["physics"].items():
        if rec.get("new"):
            continue  # no work JSON: a new lobby blueprint is built from its springs only
        w = Path(root) / rec["work_json"]
        if w.is_file() and sha256_file(w) != rec["json_sha256"]:
            out.add(k)
    return sorted(out)


def mesh_packages(root: Path, force: bool = False) -> list[str]:
    """Exported meshes whose .blend changed since import (all of them with force)."""
    exp = load_json(Path(root) / "work" / "mesh" / "export.json", {})
    out = []
    for x in exp.get("meshes", []):
        stem = Path(x["package"]).stem
        blend = Path(root) / "work" / "mesh" / f"{stem}.blend"
        if not blend.is_file():
            continue
        van = load_json(Path(root) / "work" / "mesh" / f"{stem}.vanilla.json", {})
        if force or not van.get("blend_sha256") or sha256_file(blend) != van["blend_sha256"]:
            out.append(x["package"])
    return out


def _readback(staged: Path, usmap: Path, check) -> list[str]:
    """The staged asset converted back to JSON, checked at once: an edit that does not survive serialization stops
    the build instead of shipping (physics: decision D25; materials: an unparsed export, lesson 2026-12-04)."""
    tmp = Path(tempfile.mkdtemp(prefix="mrf-readback-"))
    try:
        r = run_tool("uassettool", ["to_json", fwd(staged), fwd(usmap), fwd(tmp)], timeout=600)
        j = tmp / (staged.stem + ".json")
        if r["rc"] != 0 or not j.is_file():
            return ["the built asset does not convert back to JSON"]
        return check(load_json(j))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _readback_from_mod(root: Path, groot, utoc: Path, pkg: str, usmap: Path, check) -> list[str]:
    from .game import layout
    from .uat import extract_vanilla, pattern_for
    tmp = Path(tempfile.mkdtemp(prefix="mrf-post-"))
    try:
        extract_vanilla(layout(groot)["paks_dir"], tmp / "raw", [pattern_for(pkg)], mod=str(utoc))
        r = run_tool("uassettool", ["to_json", fwd(tmp / "raw" / pkg), fwd(usmap), fwd(tmp / "json")], timeout=600)
        j = tmp / "json" / (Path(pkg).stem + ".json")
        if r["rc"] != 0 or not j.is_file():
            return ["not readable from the built mod"]
        return check(load_json(j))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


STATE_FILE = "build-state.json"


def state_path(root: Path) -> Path:
    return Path(root) / "dist" / STATE_FILE


def _state(root: Path) -> dict:
    try:
        st = load_json(state_path(root), {})
    except (OSError, ValueError):
        return {"state": "failed", "error": "unreadable build-state.json"}
    return st if isinstance(st, dict) else {}


def unfinished(root: Path) -> dict | None:
    """The marker of a build that started staging and did not finish (failed or still running), else None: dist/
    then holds an older build than the project's edits."""
    st = _state(root)
    return st if isinstance(st, dict) and st.get("state") in ("running", "failed", "rejected") else None


def require_finished(root: Path, accept_failed: str | None = None) -> bool:
    """Refuse a dist/ that is not a good build. accept_failed: the caller's reason to take a build whose own mesh
    read-back failed (`rejected`: the files are complete and match the edits); nothing accepts an older dist/. True when it was needed."""
    st = unfinished(root)
    if st and st["state"] == "rejected":
        if accept_failed:
            return True
        raise ForgeError("BUILD_REJECTED", f"the last mrforge build failed its own check of the packed mod: {st.get('error')}",
                         "fix the mesh, then mrforge build again; if you looked into it and the difference is meant: "
                         "--accept-failed \"<why>\" on deploy, package or variant")
    if st:
        raise ForgeError("BUILD_INCOMPLETE", f"the last mrforge build did not finish ({st['state']}"
                         + (f": {st['error']}" if st.get("error") else "") + f", {st.get('started')}): dist/ holds an "
                         "older build than this project's edits", "fix the build error, then mrforge build again")
    return False


def _mark(root: Path, state: str, error: str | None = None) -> None:
    rec = {"state": state, "pid": __import__("os").getpid(), "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if error:
        old = _state(root)
        rec.update(started=old.get("started", rec["started"]), error=error[:300])
    state_path(root).parent.mkdir(parents=True, exist_ok=True)
    save_json(state_path(root), rec)


def run(root: Path, game_arg=None, force_meshes: bool = False, mesh_check: bool = True) -> dict:
    """mrforge build. Once staging starts, dist/build-state.json marks the build running; a failure leaves it
    `failed`, a mesh that reads back wrong out of the finished files `rejected` (validate, package and deploy then
    refuse dist/), success removes it."""
    root = Path(root).resolve()
    try:
        res = _run(root, game_arg, force_meshes, mesh_check)
    except BaseException as e:
        st = _state(root)
        if isinstance(st, dict) and st.get("state") == "running" and st.get("pid") == __import__("os").getpid():
            _mark(root, "failed", f"{e.code}: {e.message}" if isinstance(e, ForgeError) else f"{type(e).__name__}: {e}")
        raise
    bad = [f"{Path(p).stem}: {x}" for p, c in res["mesh_checks"].items() for x in c["problems"]]
    if bad:  # complete files, but the mesh read back out of them is wrong: validate, package and deploy must not pass it
        _mark(root, "rejected", "; ".join(bad[:4]))
    else:
        state_path(root).unlink(missing_ok=True)
    return res


def _run(root: Path, game_arg=None, force_meshes: bool = False, mesh_check: bool = True) -> dict:
    root = Path(root).resolve()  # UnrealEditor runs with its own working directory
    m = P.manifest(root)
    lk = load_lock(root, required=False)
    meshes = mesh_packages(root, force_meshes)
    snd_state = SN.load_state(root, required=False)
    snd_changed = SN.changed(root) if snd_state.get("banks") else []
    from .rebase import pending_path, stale_parts
    if not lk.get("changelist") and not meshes and not snd_state.get("banks") and not pending_path(root).is_file():
        raise ForgeError("NOT_EXTRACTED", "this project has no vanilla extraction yet",
                         "mrforge extract --textures <glob> | --materials | --physics | --sounds | --all, or mrforge mesh export")
    from .game import find_game, version
    groot, _ = find_game(game_arg)
    cl = version(groot)["changelist"]
    stale = stale_parts(root, cl)
    if stale:
        raise ForgeError("PROJECT_BUILD_STALE", f"extracted for game build {sorted(set(stale.values()))} "
                         f"({', '.join(stale)}), the game is {cl}", "mrforge rebase, then mrforge build")
    # A new post-process blueprint (lobby or in-match) only runs when its mesh names it: that mesh is cooked with the
    # new reference even when its shape is unedited.
    new_post = {}
    for key, pkg in PH.new_lobby_targets(lk, PH.load_ops(root)["assets"]).items():
        from .uepost import mesh_for
        mpkg = mesh_for(key, m)
        if not (root / "work" / "mesh" / (Path(mpkg).stem + ".blend")).is_file():
            lobby = key.endswith("_Lobby_Physics")
            raise ForgeError("NEW_LOBBY_NEEDS_MESH" if lobby else "NEW_POST_NEEDS_MESH",
                             f"{key} is new: the {'lobby' if lobby else 'in-match'} mesh {Path(mpkg).stem} must be "
                             "cooked to use it, and it is not exported",
                             ("mrforge mesh export --lobby" if lobby else f"mrforge mesh export --mesh {Path(mpkg).stem}")
                             + ", then mrforge mesh blend")
        new_post[mpkg] = "/Game/" + pkg[len("Marvel/Content/"):-len(".uasset")]
        if mpkg not in meshes:
            meshes.append(mpkg)
    t0 = time.time()
    regenerated = X.regenerate_all(root, lk) if lk.get("textures") else []
    refreshed = X.refresh_sources(root, lk) if lk.get("textures") else []
    tex_changed = X.changed(root, lk) if lk.get("textures") else []
    mat_changed = _changed_materials(root, lk)
    own_used, own_unused = SH.own_in_use(root, lk, mat_changed)
    unedited = own_used - set(tex_changed)
    tex_changed = sorted({*tex_changed, *own_used})  # the game has no such texture: edited or not, it ships with its materials
    for n in tex_changed:
        if not (root / lk["textures"][n]["work_png"]).is_file():
            raise ForgeError("WORK_PNG_MISSING", f"{lk['textures'][n]['work_png']} is gone",
                             f"mrforge tex reset {n} puts the game's picture back")
    phys_changed = _changed_physics(root, lk)
    if not (tex_changed or mat_changed or phys_changed or meshes or snd_changed):
        raise ForgeError("NOTHING_TO_BUILD", "no texture, material, physics asset, mesh or sound differs from vanilla",
                         "edit something first: mrforge tex ... / mat set ... / phys add-chain ... / sound replace ... / edit a .blend")
    _mark(root, "running")
    all_ops = PH.load_ops(root)["assets"]
    phys_ue = [k for k in phys_changed if PH.editor_ops(all_ops.get(k, []))]
    phys_json = [k for k in phys_changed if k not in phys_ue]
    changelist = lk.get("changelist") or snd_state.get("changelist") or cl
    usmap = require_usmap(changelist)
    stage_root = root / "build" / "stage"
    if stage_root.exists():
        shutil.rmtree(stage_root)
    stage = stage_root / m["pak_name"]
    stage.mkdir(parents=True)
    staged, warnings, inputs, routes = [], list(refreshed), {}, []

    def names_ok(key: str, vanilla_json: str, built: dict) -> None:
        full = full_numbered_names(built, load_json(root / vanilla_json, {}).get("NameMap", []))
        if full:
            raise ForgeError("NAME_NOT_SPLIT", f"{key}: {full[:4]} stored as whole text; the game looks for the base "
                             "and the number and finds nothing", "in the edited JSON put the name without its trailing "
                             "_<number> into NameMap instead of the full string (mrforge knowledge packaging)")

    for name in tex_changed:
        t = lk["textures"][name]
        van = root / "vanilla" / "raw" / t["package"]
        out = stage / t["package"]
        out.parent.mkdir(parents=True, exist_ok=True)
        png = root / t["work_png"]
        src = X.at_game_size(root, t, root / "build" / "scaled") if name in unedited else png
        r = run_tool("uassettool", ["inject_texture", fwd(van), fwd(src), fwd(out), "--usmap", fwd(usmap)], timeout=900)
        if r["rc"] != 0 or not out.is_file():
            raise ForgeError("INJECT_FAILED", f"{name}: {(r['stdout'] + r['stderr']).strip()[-400:]}",
                             "check the PNG opens and is RGBA/RGB; rerun mrforge extract if vanilla files are missing")
        staged.append(t["package"])
        inputs[t["work_png"]] = sha256_file(png)
        if t.get("other_skin"):
            warnings.append(f"{name} lives under another skin id: every skin that uses it changes")
    if tex_changed:
        routes.append("texture")
        if str(m["skin_id"]).endswith("001") and not all(lk["textures"][n].get("other_skin")
                                                         or lk["textures"][n].get("own_copy_of") for n in tex_changed):
            warnings.append(f"{m['skin_id']} is the hero's base skin: other skins can use the same textures and then change "
                            "too; validate names them (V-SHARED), mrforge tex own <texture> gives this skin its own")
    mjson = root / "build" / "materials"
    for key in mat_changed:
        rec = lk["materials"][key]
        d = M.apply(root, lk, key)
        jp = mjson / (key.replace("/", "__") + ".json")
        save_json(jp, d)
        out = stage / rec["package"]
        out.parent.mkdir(parents=True, exist_ok=True)
        r = run_tool("uassettool", ["from_json", fwd(jp), fwd(out), fwd(usmap)], timeout=600)
        if r["rc"] != 0 or not out.is_file():
            raise ForgeError("FROM_JSON_FAILED", f"{key}: {(r['stdout'] + r['stderr']).strip()[-400:]}",
                             "mrforge mat list to check values; reset with mrforge mat reset")
        want = M.load_ops(root)["materials"].get(key, {})
        probs = _readback(out, usmap,
                          lambda j, k=key, w=want, v=rec["vanilla_json"]: names_ok(k, v, j) or M.verify(j, k, w)
                          + M.check_imports(root, lk, k, j))
        if probs:
            raise ForgeError("MAT_READBACK_FAILED", "; ".join(probs[:6]),
                             f"the edit did not survive serialization: mrforge mat reset {key.split('/')[-1]} drops "
                             "the forge's edits; a hand-edited work/materials JSON needs its zero-to-non-zero entries' "
                             "OriginalStructHeader set to null (or copy the vanilla JSON back); report it if it repeats")
        staged.append(rec["package"])
        inputs[P.rel_project(root, jp)] = sha256_file(jp)
        if rec.get("other_skin") and key not in M.load_ops(root)["copies"]:
            warnings.append(f"{key} lives under another skin id: every skin that uses it changes")
    gone = [k for k, r in lk["materials"].items() if not (root / r["work_json"]).is_file()]
    if gone and len(gone) < len(lk["materials"]):  # all of them: a tidied project
        warnings.append(f"work JSON missing for {', '.join(gone[:6])}: hand edits made there are not in this build (mrforge mat list)")
    for n in sorted(own_unused & set(tex_changed)):
        skin = lk["textures"][n].get("own_for")
        first = f"mrforge mat copy-to {skin}, then " if skin != str(m["skin_id"]) else ""
        warnings.append(f"no material in this mod uses {n} (a mat reset takes the import back): {first}mrforge tex own {n} puts "
                        f"it back with its edits; mrforge tex reset {n} drops them")
    for n in tex_changed:
        if X.sharing(lk, n):
            e = X.shared_png(lk, n)
            warnings.append(f"{e.message}, so one of them has the wrong picture; {e.fix}")
    if mat_changed:
        routes.append("material")
    pjson = root / "build" / "physics"
    phys_checks = {}
    for key in phys_json:
        rec = lk["physics"][key]
        d = PH.apply(root, lk, key)
        jp = pjson / f"{key}.json"
        save_json(jp, d)
        out = stage / rec["package"]
        out.parent.mkdir(parents=True, exist_ok=True)
        r = run_tool("uassettool", ["from_json", fwd(jp), fwd(out), fwd(usmap)], timeout=600)
        if r["rc"] != 0 or not out.is_file():
            raise ForgeError("FROM_JSON_FAILED", f"{key}: {(r['stdout'] + r['stderr']).strip()[-400:]}",
                             "mrforge phys list to check the edits; reset with mrforge phys reset")
        probs = _readback(out, usmap, lambda j, k=key, o=all_ops.get(key, []), x=d, v=rec["vanilla_json"]:
                          names_ok(k, v, j) or PH.verify(j, o, x))
        if probs:
            raise ForgeError("PHYS_READBACK_FAILED", f"{key}: {'; '.join(probs[:6])}",
                             "the built asset differs from the recorded edits: compare mrforge phys list (composed "
                             f"values) with build/physics/{key}.json; if it repeats, report it with work/phys_ops.json "
                             "(your edits stay recorded)")
        phys_checks[key] = {"ok": True, "ops": len(all_ops.get(key, []))}
        staged.append(rec["package"])
        inputs[P.rel_project(root, jp)] = sha256_file(jp)
    if phys_changed:
        routes.append("physics")
    mesh_done = []
    if meshes:
        from . import index as IX
        from .uebuild import _cook_one
        IX.load(changelist)     # the reference check after the cook needs it: a missing index stops here, not then
        if mesh_check and not force_meshes:
            # Seconds in Blender against minutes in Unreal: a mesh that would tear under jiggle stops here.
            from .mesh import check as _mesh_check
            rep, good = _mesh_check(root)
            if not good:
                probs = [f"{c['mesh']}: {p}" for c in rep["checks"] for p in c["problems"] + c.get("seam_problems", [])]
                raise ForgeError("MESH_CHECK_FAILED", "; ".join(probs[:6]) + (f" (+{len(probs) - 6} more)" if len(probs) > 6 else ""),
                                 "mrforge mesh check lists every problem with its position and fix; "
                                 "to cook anyway: mrforge build --no-mesh-check")
        mesh_done = [_cook_one(root, groot, pkg, usmap, stage, new_post.get(pkg)) for pkg in meshes]
        for x in mesh_done:
            if x.get("lod_only_slots"):
                warnings.append(f"{Path(x['package']).stem}: LOD-only slots {x['lod_only_slots']} kept with one hidden "
                                "0.5 mm triangle each (the cooked mesh has LOD0 only)")
        staged += meshes
        routes.append("mesh")
        for pkg in meshes:
            b = root / "work" / "mesh" / (Path(pkg).stem + ".blend")
            inputs[P.rel_project(root, b)] = sha256_file(b)
    post_done = []
    if phys_ue:
        from .uepost import build_postprocess
        for key in phys_ue:
            rec = lk["physics"][key]
            post_done.append(build_postprocess(root, groot, key, rec, all_ops[key], usmap, stage, game_arg))
            staged.append(rec["package"])
        if "physics" not in routes:
            routes.append("physics")
    snd_done = {}
    if snd_changed:
        snd_done = SN.stage(root, stage)
        routes.append("sound")
        for rel in snd_done:
            for v in SN.load_ops(root)["replace"][rel].values():
                if v.get("file"):
                    inputs[v["file"]] = v["sha256"]
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    tr = triple(root, m)
    for f in tr.values():
        f.unlink(missing_ok=True)
    pak_only = bool(snd_done) and not staged
    if pak_only:
        packer = "uassettool"
        r = run_tool("uassettool", ["create_pak", fwd(tr[".pak"]), fwd(stage)], timeout=1800)
        ok = r["rc"] == 0 and tr[".pak"].is_file()
        tr = {".pak": tr[".pak"]}
    elif snd_done:
        packer = "uassettool"
        r = run_tool("uassettool", ["create_mod_iostore", fwd(dist / f"{m['pak_name']}{SUFFIX}"), fwd(stage), "--hybrid"],
                     timeout=1800)
        ok = r["rc"] == 0 and "SUCCESS" in r["stdout"]
    elif mesh_done or post_done:
        packer = "uassettool"
        uassets = sorted(f for f in iter_files(stage) if f.suffix == ".uasset")
        r = run_tool("uassettool", ["create_mod_iostore", fwd(dist / f"{m['pak_name']}{SUFFIX}"), *[fwd(f) for f in uassets]],
                     timeout=1800)
        ok = r["rc"] == 0 and "SUCCESS" in r["stdout"]
    else:
        packer = "retoc-rivals-cli"
        r = run_tool("retoc-rivals-cli", ["pack", fwd(stage), "--output", fwd(dist)], timeout=1800)
        ok = r["rc"] == 0
    missing = [str(p.name) for p in tr.values() if not p.is_file()]
    if not ok or missing:
        raise ForgeError("PACK_FAILED", f"{packer}: {(r['stdout'] + r['stderr']).strip()[-500:]} missing={missing}",
                         "run mrforge doctor; inspect build/stage")
    snd_checks = {}
    if snd_done:
        # The banks read back out of the built pak: HIRC and untouched media equal the game's, replaced media equal ours.
        probs = SN.verify_pak(root, tr[".pak"])
        if probs:
            raise ForgeError("SOUND_READBACK_FAILED", "; ".join(probs[:6]), "inspect build/stage/<mod>/Marvel/Content/WwiseAudio")
        snd_checks = {rel: {"ok": True, "replaced": len(v["replaced"]), "silenced": len(v["silenced"]),
                            "streamed": len(v["streamed"])} for rel, v in snd_done.items()}
    for x in post_done:
        # The cooked blueprint read back out of the built mod with the game's mappings: springs present and wired.
        probs = _readback_from_mod(root, groot, tr[".utoc"], lk["physics"][x["asset"]]["package"], usmap,
                                   lambda d, k=x["asset"]: PH.verify_springs(d, all_ops[k]))
        if probs:
            raise ForgeError("PHYS_READBACK_FAILED", f"{x['asset']}: {'; '.join(probs[:6])}",
                             "see build/postprocess/<asset>/ue_report.json")
        phys_checks[x["asset"]] = {"ok": True, "route": "editor", "springs": x["springs"],
                                   "vanilla_nodes": x["vanilla_nodes"], "note": x["behaviour_note"]}
    mesh_checks = {}
    if mesh_done:
        from .uebuild import provided, verify_against_vanilla
        exists = provided(changelist, staged)
        mesh_checks = {x["package"]: verify_against_vanilla(root, groot, tr[".utoc"], x["package"], x["vanilla_raw"], usmap, exists)
                       for x in mesh_done}
        # Bind pose read back from the built mod: names/slots/weights can match while a bone transform does not.
        from .mesh import bind_check, readback_problem
        for pkg, probs in bind_check(root, tr[".utoc"], meshes, game_arg).items():
            c = mesh_checks.setdefault(pkg, {"ok": True, "problems": []})
            c["bind_pose"] = "equal to vanilla" if not probs else f"{len(probs)} differences from vanilla"
            if probs:
                c["problems"] = c["problems"] + [readback_problem(x) for x in probs[:6]]
                c["ok"] = False
        if not any(p.endswith("_Lobby.uasset") for p in meshes):
            warnings.append("lobby mesh not in this build: hero select shows the vanilla (or another mod's) model")
    tool_names = ["uassettool", "retoc-rivals-cli"] + (["rivals-mesh-material-manager"] if mesh_done else [])
    tool_info = {n: {"tag": T.entry(n)["tag"], "exe_sha256": T.entry(n)["exe_sha256"]} for n in tool_names}
    receipt = {"mod": m["id"], "name": m["name"], "version": m["version"], "skin_id": m["skin_id"],
               "changelist": changelist, "usmap": usmap.name, "usmap_sha256": sha256_file(usmap),
               "built": time.strftime("%Y-%m-%dT%H:%M:%S"), "tools": tool_info, "routes": routes, "packer": packer,
               "staged_packages": sorted(staged), "inputs": inputs,
               "physics_edits": sorted(lk["physics"][k]["package"] for k in phys_changed),
               "outputs": {p.name: sha256_file(p) for p in tr.values()},
               "pack_argv": r["argv"][1:], "options": {"obfuscate": False, "strip": False, "encrypt": False},
               "container": "pak" if pak_only else "iostore"}
    if packer == "uassettool":
        # UAssetTool writes every legacy .pak index with the game's own public AES key, as the game's paks are
        # (readable by FModel and every extraction tool); the IoStore container itself stays unencrypted (D8, D32).
        receipt["pak_index"] = "game AES key (public)"
    if snd_done:
        receipt["sound_banks"] = snd_done
    if mesh_done:
        from .ue import detect
        receipt.update(route="mesh", ue=detect().get("version"), mesh_packages=meshes, mesh_checks=mesh_checks)
    save_json(dist / "receipt.json", receipt)
    meshes_out = [{k: (str(v) if isinstance(v, Path) else v) for k, v in x.items() if k not in ("staged", "vanilla_raw")}
                  for x in mesh_done]
    return {"packages": len(staged), "routes": routes, "packer": packer, "sounds": snd_checks,
            "container": "pak" if pak_only else "iostore", "textures": tex_changed,
            "materials": mat_changed, "physics": phys_changed, "physics_checks": phys_checks, "meshes": meshes_out,
            "mesh_checks": mesh_checks, "regenerated": len(regenerated),
            "outputs": [str(p) for p in tr.values()], "seconds": round(time.time() - t0, 1), "warnings": warnings,
            "stage_files": sum(1 for _ in iter_files(stage))}
