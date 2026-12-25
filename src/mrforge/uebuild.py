"""Mesh build through Unreal Engine 5.3.2: vanilla refs -> UE import with placeholders -> cook -> collect the cooked
mesh only (packing happens in build.py, decision D26).

Project: .mrforge/ue/Marvel (named exactly Marvel so cooked paths are Marvel/Content/...), pak/IoStore off.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from . import tools as T
from .game import layout
from .home import home
from .ue import detect
from .uat import extract_vanilla, parse_mesh_info, pattern_for
from .util import EnvError, ForgeError, PKG_DIR, file_lock, fwd, run, save_json

UPROJECT = {
    "FileVersion": 3, "EngineAssociation": "5.3", "Category": "",
    "Description": "MarvelRivals-Forge cook project (generated)",
    "Plugins": [{"Name": "PythonScriptPlugin", "Enabled": True}, {"Name": "EditorScriptingUtilities", "Enabled": True}],
}
ENGINE_INI = "[/Script/EngineSettings.GameMapsSettings]\nGameDefaultMap=/Engine/Maps/Entry\nEditorStartupMap=/Engine/Maps/Entry\n"
GAME_INI = ("[/Script/UnrealEd.ProjectPackagingSettings]\nbUseIoStore=False\nbShareMaterialShaderCode=False\n"
            "bUsePakFile=False\n+DirectoriesToAlwaysCook=(Path=\"/Game/Marvel\")\n")


def project_dir() -> Path:
    return home() / "ue" / "Marvel"


UE_LOCK_WAIT = 3600.0  # seconds a build waits for another project's Unreal step (MRFORGE_UE_LOCK_WAIT overrides)


def ue_project_lock(root: Path | None = None):
    """One Unreal import/cook at a time: every project shares the generated UE project (its Content and cook output
    are cleared per mesh), so two builds at once break each other's cook (field: UE_COOK_FAILED 'Error loading
    SK_<hero>_Skeleton.uasset' while another project imported a mesh). Waits, then UE_PROJECT_BUSY."""
    import os
    try:
        wait = float(os.environ.get("MRFORGE_UE_LOCK_WAIT", UE_LOCK_WAIT))
    except ValueError:
        wait = UE_LOCK_WAIT
    owner = f"mrforge build {Path(root).name}" if root else "mrforge"
    return file_lock(home() / "ue" / "Marvel.lock", owner, wait, "UE_PROJECT_BUSY",
                     "another mrforge build is using Unreal (one cook at a time); retry when it finishes, or set "
                     "MRFORGE_UE_LOCK_WAIT=<seconds> to wait longer")


def init_project(tags: list[str] | None = None, anim: bool = False) -> Path:
    """Generated cook project. anim=True also enables KawaiiPhysicsRivals and MrforgeAnimTools (built by uepost)."""
    d = project_dir()
    (d / "Config").mkdir(parents=True, exist_ok=True)
    (d / "Content").mkdir(exist_ok=True)
    up = json.loads(json.dumps(UPROJECT))
    plug = T.entry("rivals-mesh-material-manager")
    src = T.tool_dir(T.require("rivals-mesh-material-manager")) / "RivalsMeshMaterialManager"
    dst = d / "Plugins" / "RivalsMeshMaterialManager"
    if not (dst / plug["exe"].split("/", 1)[1]).is_file():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    up["Plugins"].append({"Name": "RivalsMeshMaterialManager", "Enabled": True})
    for name in ("KawaiiPhysics", "MrforgeAnimTools"):
        # Project plugins load by default when present; list them explicitly either way so a mesh-only cook never
        # depends on plugins that may not be built on this machine.
        if (d / "Plugins" / name).is_dir():
            up["Plugins"].append({"Name": name, "Enabled": bool(anim)})
    (d / "Marvel.uproject").write_text(json.dumps(up, indent=2), encoding="utf-8")
    (d / "Config" / "DefaultEngine.ini").write_text(ENGINE_INI, encoding="utf-8")
    (d / "Config" / "DefaultGame.ini").write_text(GAME_INI, encoding="utf-8")
    # The game's material tags (often Chinese) must exist as gameplay tags or FGameplayTag values are invalid.
    # UTF-16 with BOM: Unreal reads ini files without a BOM as ANSI.
    lines = ["[/Script/GameplayTags.GameplayTagsSettings]", "ImportTagsFromConfig=True"]
    lines += [f'+GameplayTagList=(Tag="{t}",DevComment="")' for t in sorted(set(tags or []))]
    crlf = "\r\n"
    (d / "Config" / "DefaultGameplayTags.ini").write_text(crlf.join(lines) + crlf, encoding="utf-16")
    return d


def editor() -> Path:
    u = detect()
    if not u["found"]:
        raise EnvError("UE_532_MISSING", "Unreal Engine 5.3.2 not found", "install it, or mrforge setup --ue <folder>")
    return Path(u["editor_cmd"])


def run_ue(args: list[str], timeout: float = 3600, env: dict | None = None) -> dict:
    uproj = project_dir() / "Marvel.uproject"
    return run([str(editor()), str(uproj), *args, "-unattended", "-nosplash", "-NoSound", "-stdout",
                "-FullStdOutLogOutput", "-nullrhi"], timeout=timeout, env=env)


def logs_dir() -> Path:
    return project_dir() / "Saved" / "Logs"


def ue_report(stdout: str) -> dict | None:
    """The MRFORGE_JSON line an Unreal script printed (the scripts print exactly one, also when they fail)."""
    return next((json.loads(ln.split("MRFORGE_JSON:", 1)[1]) for ln in stdout.splitlines() if "MRFORGE_JSON:" in ln), None)


def ue_failure(rep: dict | None, stdout: str) -> str:
    """The script's own error (with its innermost frames) when it reported one, else the end of Unreal's output."""
    if rep and rep.get("error"):
        trace = rep.get("trace") or []
        return rep["error"] + (f" (at {' <- '.join(reversed(trace[-3:]))})" if trace else "")
    return stdout[-800:]


def require_cooked(uasset: Path, uexp: Path, stdout: str) -> None:
    """A cooked asset is the .uasset and its .uexp; either missing means the cook failed for it."""
    if not uasset.is_file():
        errs = [ln for ln in stdout.splitlines() if "Error" in ln][-15:]
        raise ForgeError("UE_COOK_FAILED", " | ".join(errs) or stdout[-800:], f"see {logs_dir()}")
    if not uexp.is_file():
        raise ForgeError("UE_COOK_INCOMPLETE", f"the cook wrote {uasset.name} but not {uexp.name}",
                         f"see {logs_dir()}; then run mrforge build again")


def vanilla_refs(raw_mesh: Path, usmap: Path) -> dict:
    """Slot -> material package, skeleton, physics asset, post-process AnimBP, from the vanilla cooked mesh.

    skeletal_mesh_info prints `[i] MaterialInterface: -18` per slot; -18 is the 0-based import 17 in `dump`.
    """
    out = []
    for cmd in ("skeletal_mesh_info", "dump"):
        r = T.run_tool("uassettool", [cmd, fwd(raw_mesh), fwd(usmap)], timeout=600)
        if r["rc"] != 0:
            raise ForgeError("MESH_REFS_TOOL_FAILED", f"uassettool {cmd} {raw_mesh.name} exited {r['rc']}: "
                             f"{(r['stdout'] + r['stderr']).strip()[-400:]}",
                             "mrforge sync (the mapping must match the game build), then mrforge doctor; if it repeats, "
                             "report this mesh")
        out.append(r["stdout"])
    return parse_refs(*out)


def parse_refs(text: str, dump: str) -> dict:
    """Pure part of vanilla_refs: skeletal_mesh_info text + dump text -> refs."""
    info = parse_mesh_info(text)
    by_index = {int(i): int(r) for i, r in re.findall(r"\[(\d+)\] MaterialInterface: (-?\d+)", text)}
    imports, sect = [], False
    for line in dump.splitlines():
        if line.startswith("=== Imports"):
            sect = True
            continue
        if sect:
            mt = re.match(r"^\s+\[(\d+)\] (.+?)\s*$", line)
            if mt:
                imports.append(mt.group(2))
            elif line.startswith("==="):
                break
    pkgs = [i for i in imports if i.startswith("/Game/")]

    def pkg_of(obj: str | None) -> str | None:
        return next((p for p in pkgs if p.rsplit("/", 1)[-1] == obj), None) if obj else None

    mats = []
    for s in info["materials"]:
        r = by_index.get(s["index"])
        obj = imports[-r - 1] if r is not None and r < 0 and -r - 1 < len(imports) else None
        # MaterialInterface 0 = null in the vanilla cooked mesh; import_mesh.py keeps such a slot unbound.
        mats.append({"slot": s["slot"], "tags": s["tags"], "path": pkg_of(obj), "null_in_vanilla": r == 0})
    return {"materials": mats,
            "skeleton": next((p for p in pkgs if p.endswith("_Skeleton")), None),
            "physics": next((p for p in pkgs if p.endswith("_PhysicsAsset")), None),
            "postprocess": next((p for p in pkgs if p.rsplit("/", 1)[-1].startswith("Post_") and p.endswith("_Physics")), None)}


DUP_MARK = "__mrfdup"


def fbx_slot_names(slots: list[str]) -> list[str]:
    """Slot names for the FBX: unique, since Blender cannot hold two materials of one name and the FBX importer
    would merge them. A repeated game slot name (two slots named alike, e.g. SK_1042_1042001_Lobby) gets
    <name>__mrfdup<n>; import_mesh.py restores the game name on the imported slot and binds materials by index."""
    seen: dict[str, int] = {}
    out = []
    for s in slots:
        n = seen.get(s, 0)
        seen[s] = n + 1
        out.append(s if n == 0 else f"{s}{DUP_MARK}{n}")
    return out


def unresolved_slots(refs: dict) -> list[str]:
    """Slots with a vanilla material the import could not resolve (null-in-vanilla slots are fine)."""
    return [x["slot"] for x in refs["materials"] if not x["path"] and not x.get("null_in_vanilla")]


def require_physics(refs: dict, rep: dict, pkg: str) -> None:
    """Stops before the cook (minutes) when the imported mesh lost the physics asset vanilla names."""
    if refs.get("physics") and not rep.get("physics_bound"):
        raise ForgeError("UE_PHYSICS_REFERENCE_LOST", f"{Path(pkg).stem}: Unreal did not bind {refs['physics']} to the "
                         f"imported mesh ({'; '.join(rep.get('warnings', [])) or 'no reason given'})",
                         f"see {logs_dir()}; a hidden prop needs about 30 cm of length to get a physics body "
                         "(mrforge knowledge mesh-route)")


def _cook_one(root: Path, groot: Path, pkg: str, usmap: Path, stage: Path, postprocess: str | None = None) -> dict:
    with ue_project_lock(root):
        return _cook_one_locked(root, groot, pkg, usmap, stage, postprocess)


def _cook_one_locked(root: Path, groot: Path, pkg: str, usmap: Path, stage: Path, postprocess: str | None = None) -> dict:
    """Import one edited mesh at its vanilla path with placeholders, cook, copy the cooked mesh into stage.

    postprocess: path of a new post-process blueprint for a mesh whose vanilla slot is empty (phys springs
    --new-lobby); import_mesh.py creates its placeholder and assigns it, only the mesh is packed from this cook."""
    from .mesh import run_blender
    blend = root / "work" / "mesh" / (Path(pkg).stem + ".blend")
    if not blend.is_file():
        raise ForgeError("NO_BLEND", f"{blend.name} missing", "mrforge mesh blend")
    raw = root / "vanilla" / "raw"
    extract_vanilla(layout(groot)["paks_dir"], raw, [pattern_for(pkg)])
    refs = vanilla_refs(raw / pkg, usmap)
    missing = unresolved_slots(refs)
    if postprocess:
        if refs.get("postprocess") and refs["postprocess"] != postprocess:
            raise ForgeError("POSTPROCESS_TAKEN", f"{Path(pkg).stem} already uses {refs['postprocess']}",
                             "springs go into that blueprint: mrforge extract --physics, phys reset, phys springs")
        refs["postprocess"] = postprocess
    if missing or not refs["skeleton"]:
        raise ForgeError("MESH_REFS_UNRESOLVED", f"skeleton={refs['skeleton']} unresolved slots={missing}", "report this mesh")
    stem = Path(pkg).stem
    names = root / "build" / f"{stem}.slot_names.json"
    fbx_names = fbx_slot_names([x["slot"] for x in refs["materials"]])
    save_json(names, fbx_names)
    for x, n in zip(refs["materials"], fbx_names):
        x["fbx_slot"] = n
    fbx = root / "build" / "fbx" / f"{stem}.game-slots.fbx"
    fbx.parent.mkdir(parents=True, exist_ok=True)
    fx = run_blender(["fbx", str(blend), str(fbx), str(names)])
    d = init_project([t for x in refs["materials"] for t in x["tags"]])
    # Fresh content per mesh: placeholders of a previous mesh (shared skeleton paths) must not leak into this cook.
    for sub in ("Content/Marvel", "Saved/Cooked"):
        shutil.rmtree(d / sub, ignore_errors=True)
    job = {"fbx": str(fbx.resolve()), "mesh_path": "/Game/" + pkg[len("Marvel/Content/"):-len(".uasset")],
           "skeleton_path": refs["skeleton"], "physics_path": refs["physics"], "postprocess_path": refs["postprocess"],
           "materials": refs["materials"]}
    jp = root / "build" / f"{stem}.ue_job.json"
    save_json(jp, job)
    r = run_ue(["-run=pythonscript", f"-script={PKG_DIR / 'unreal' / 'import_mesh.py'}"], env={"MRFORGE_UE_JOB": str(jp)})
    rep = ue_report(r["stdout"])
    if not rep or rep.get("error"):
        raise ForgeError("UE_IMPORT_FAILED", ue_failure(rep, r["stdout"]), f"see {logs_dir()} and {jp}")
    if not rep.get("slot_order_matches"):
        raise ForgeError("UE_SLOT_ORDER", f"imported slots {rep.get('slots')} != vanilla {rep.get('vanilla_slots')}",
                         "keep material slots in vanilla order in Blender (mrforge mesh check)")
    require_physics(refs, rep, pkg)
    # Versioned (tagged) cook on purpose: an -unversioned cook writes properties by stock UE's class schema, which
    # differs from the game's, so the game's mappings misread it (verified). UAssetTool converts the tagged cook to
    # the game's unversioned layout and injects FSkeletalMaterial gameplay tags while packing.
    c = run_ue(["-run=cook", "-targetplatform=Windows", "-iterate=false"], timeout=7200)
    cooked_root = d / "Saved" / "Cooked" / "Windows" / "Marvel" / "Content"
    rel = pkg[len("Marvel/Content/"):-len(".uasset")]
    cooked = [cooked_root / (rel + ext) for ext in (".uasset", ".uexp", ".ubulk")]
    require_cooked(cooked[0], cooked[1], c["stdout"])
    for f in cooked:
        if f.is_file():
            dst = stage / "Marvel" / "Content" / Path(rel + f.suffix)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dst)
    return {"package": pkg, "ue_steps": rep["steps"], "ue_warnings": rep["warnings"], "slots": len(refs["materials"]),
            "lod_only_slots": fx.get("added_slots", []),
            "refs": {k: v for k, v in refs.items() if k != "materials"},
            "staged": stage / "Marvel" / "Content" / Path(rel + ".uasset"), "vanilla_raw": raw / pkg}


def build(root: Path, game_arg=None) -> dict:
    """`mrforge mesh build`: the project build with every exported mesh cooked, edited or not (selftest round trip)."""
    from .build import run
    d = run(root, game_arg, force_meshes=True)
    d["packed"] = d["outputs"][1] if len(d["outputs"]) > 1 else None
    d["packages"] = [x["package"] for x in d["meshes"]] or d["packages"]
    return d


def dangling_refs(refs: dict, vanilla: dict, exists) -> list[str]:
    """Skeleton, physics asset and post-process blueprint the built mesh points at and nothing provides.

    Mesh data can equal vanilla while its Skeleton import names a package that does not exist (a renamed or moved
    path): the game then loads the mesh without a skeleton. exists(path) -> bool covers the game index and this mod."""
    out = []
    for kind in ("skeleton", "physics", "postprocess"):
        path = refs.get(kind)
        if path and not exists(path):
            out.append(f"{kind} reference {path} exists neither in the game nor in this mod")
        elif not path and vanilla.get(kind):
            out.append(f"{kind} reference lost (vanilla: {vanilla[kind]})")
    return out


def provided(changelist: int, staged):
    """exists() over the package index of this game build plus the packages the mod itself ships."""
    from . import index as IX
    idx = IX.load(changelist)
    own = {IX.norm_pkg(p).lower() for p in staged}
    return lambda path: IX.exists(idx, path) or IX.norm_pkg(path).lower() in own


def verify_against_vanilla(root: Path, groot: Path, utoc: Path, pkg: str, vanilla_raw: Path, usmap: Path, exists) -> dict:
    """Read the mesh back out of the packed mod with the game's mappings: slots, tags and bones must equal vanilla, and
    the skeleton, physics asset and post-process blueprint it references must exist (dangling_refs)."""
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="mrf-mesh-"))
    try:
        extract_vanilla(layout(groot)["paks_dir"], tmp, [pattern_for(pkg)], mod=str(utoc))
        def info(p):
            t = T.run_tool("uassettool", ["skeletal_mesh_info", fwd(p), fwd(usmap)], timeout=600)
            text = t["stdout"] + t["stderr"]
            bones = re.search(r"Bone Count: (\d+)", text)
            return {"parsed": "Failed to parse" not in text, "bones": int(bones.group(1)) if bones else None,
                    "slots": [(x["slot"], x["tags"]) for x in parse_mesh_info(text)["materials"]]}
        v, b = info(vanilla_raw), info(tmp / pkg)
        problems = []
        if v["bones"] is None and b["bones"] is None:
            problems.append("skeletal_mesh_info read no bone count from either mesh (tool crash or new output format)")
        if not b["parsed"]:
            problems.append("built mesh does not parse with the game's mappings")
        if b["bones"] != v["bones"]:
            problems.append(f"bones {b['bones']} != vanilla {v['bones']}")
        if [s for s, _ in b["slots"]] != [s for s, _ in v["slots"]]:
            problems.append("material slot names/order differ from vanilla")
        if b["slots"] != v["slots"]:
            problems.append("material slot gameplay tags differ from vanilla")
        problems += dangling_refs(vanilla_refs(tmp / pkg, usmap), vanilla_refs(vanilla_raw, usmap), exists)
        return {"ok": not problems, "problems": problems, "bones": b["bones"], "slots": len(b["slots"])}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
