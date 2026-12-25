"""Mesh route (v0.2): export (fmodel-mcp, vanilla view) -> Blender (.blend, FBX) -> check against vanilla.

The vanilla view: fmodel-mcp mounts every archive below the folder it opens, including ~mods, and has no
exclusion option. The forge therefore opens a temporary folder of hardlinks to the top-level game containers
(same volume, outside the game folder) and deletes it in `finally` (verified 2026-11-15: 154 links in 0.03 s,
76 archives mounted, the overridden mesh resolved to pakchunkCharacter).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import time
from contextlib import contextmanager
from pathlib import Path

from . import fmcp
from . import index as I
from . import project as P
from . import tools as T
from .game import find_game, layout, version
from .home import home
from .sync import aes_key, require_usmap
from .blender import seam as SEAM
from .util import EnvError, ForgeError, PKG_DIR, UsageError, load_json, run, save_json, sha256_file

VIEW_PREFIX = "mrforge-vanilla-view-"
GAME_PROFILE = "GAME_MarvelRivals"


def view_parent(game_root: Path) -> Path:
    """Same volume as the game, outside the game folder: the Steam library root when the layout is Steam's."""
    g = Path(game_root)
    if g.parent.name.lower() == "common" and g.parent.parent.name.lower() == "steamapps":
        return g.parent.parent.parent
    return g.parent


def leftover_views(game_root: Path) -> list[str]:
    par = view_parent(game_root)
    return sorted(str(p) for p in par.glob(VIEW_PREFIX + "*")) if par.is_dir() else []


@contextmanager
def vanilla_view(game_root: Path):
    paks = layout(game_root)["paks_dir"]
    view = view_parent(game_root) / f"{VIEW_PREFIX}{os.getpid()}"
    if view.exists():
        shutil.rmtree(view, ignore_errors=True)
    try:
        view.mkdir()
        for f in paks.iterdir():
            if f.is_file() and f.suffix.lower() in (".utoc", ".ucas", ".pak", ".sig"):
                os.link(f, view / f.name)
    except OSError as e:
        shutil.rmtree(view, ignore_errors=True)
        raise EnvError("VANILLA_VIEW_UNAVAILABLE", f"cannot hardlink the game containers into {view}: {e}",
                       "the folder must be on the game's drive and writable; or disable mods that override this skin and retry") from e
    try:
        yield view
    finally:
        shutil.rmtree(view, ignore_errors=True)


def blend_bone_names(root: Path) -> set[str] | None:
    """Bone names of the project's imported meshes (from mesh blend's record), or None before mesh blend."""
    names = set()
    for f in (Path(root) / "work" / "mesh").glob("*.vanilla.json"):
        for a in load_json(f, {}).get("armatures", []):
            names |= {b["name"] for b in a.get("bones", [])}
    return names or None


def skeleton_names(root: Path, pkg: str, game_arg=None) -> set[str] | None:
    """Names in a vanilla mesh package (its NameMap holds every reference-skeleton bone), cached per game build.

    Lets --region resolve to the rig a skin actually uses without a Blender export. None when it cannot be read
    (no game, mapping or tool): callers then fall back to the default rig table."""
    import tempfile
    from .uat import extract_vanilla, pattern_for
    try:
        groot, _ = find_game(game_arg)
        cl = version(groot)["changelist"]
        cache = Path(root) / "work" / "rig" / f"{Path(pkg).stem}.{cl}.json"
        if cache.is_file():
            return set(load_json(cache, {}).get("names", [])) or None
        if not I.exists(I.load(cl), pkg):
            return None
        usmap = require_usmap(cl)
        raw = Path(root) / "vanilla" / "raw"
        extract_vanilla(layout(groot)["paks_dir"], raw, [pattern_for(pkg)])
        if not (raw / pkg).is_file():
            return None
        tmp = Path(tempfile.mkdtemp(prefix="mrf-rig-"))
        try:
            T.run_tool("uassettool", ["to_json", str(raw / pkg), str(usmap), str(tmp)], timeout=600)
            j = tmp / (Path(pkg).stem + ".json")
            names = load_json(j, {}).get("NameMap", []) if j.is_file() else []
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if names:
            save_json(cache, {"package": pkg, "changelist": cl, "names": names})
        return set(names) or None
    except (ForgeError, OSError, ValueError):
        return None


CHAR_ROOT = "Marvel/Content/Marvel/Characters/"


def main_mesh(m: dict, lobby: bool = False) -> str:
    """The skin's conventional body mesh, Meshes/SK_<hero>_<skin>[_Lobby]."""
    base = f"Marvel/Content/Marvel/Characters/{m['hero_id']}/{m['skin_id']}/Meshes/SK_{m['hero_id']}_{m['skin_id']}"
    return base + ("_Lobby.uasset" if lobby else ".uasset")


def body_meshes(paths, m: dict, lobby: bool) -> list[str]:
    """The skin's character body meshes among package paths: every SK_<hero>[digits][_Part]_<skin>[_Lobby] in a Meshes
    folder under the skin (a mech and its pilot, a hero with two bodies), the conventional one first. Weapons, emote
    props, first-person arms and Skeleton/PhysicsAsset packages are left out; mesh export --mesh picks those."""
    hero, sid = str(m["hero_id"]), str(m["skin_id"])
    rx = re.compile(rf"^SK_{re.escape(hero)}\d*(?:_[A-Za-z][A-Za-z0-9]*)?_{re.escape(sid)}(_Lobby)?$")
    prefix = f"{CHAR_ROOT}{hero}/{sid}/".lower()  # Environment/IPAsset/Characters/... copies are not the body
    out = []
    for p in paths:
        low = p.lower()
        if not low.startswith(prefix) or "/meshes/" not in low or "/weapons/" in low or not low.endswith(".uasset"):
            continue
        mt = rx.match(Path(p).stem)
        if mt and (lobby or not mt.group(1)):
            out.append(p)
    first = {main_mesh(m).lower(): 0, main_mesh(m, True).lower(): 1}
    return sorted(set(out), key=lambda p: (first.get(p.lower(), 2), p.lower()))


def pick_meshes(paths, m: dict, names: list[str]) -> list[str]:
    """mesh export --mesh: skeletal meshes of the skin by stem (or glob), any folder (weapons and props included)."""
    import fnmatch
    sid = str(m["skin_id"])
    prefix = f"{CHAR_ROOT}{m['hero_id']}/{sid}/".lower()  # an exact path below reaches any other copy
    cands = [p for p in paths if p.lower().startswith(prefix) and Path(p).stem.startswith("SK_")
             and p.lower().endswith(".uasset")
             and not Path(p).stem.endswith(("_Skeleton", "_PhysicsAsset", "_Physics"))]
    out, missing = [], []
    for n in names:
        if "/" in n:  # an exact package path (rebase re-exports what export.json lists)
            hit = [p for p in paths if p.lower() == I.norm_pkg(n).lower()]
        else:
            n = Path(n).stem if n.lower().endswith(".uasset") else n
            hit = [p for p in cands if Path(p).stem == n or fnmatch.fnmatchcase(Path(p).stem, n)]
        if not hit:
            missing.append(n)
        out += hit
    if missing:
        raise UsageError(f"no skeletal mesh of skin {sid} named {missing}",
                         f"mrforge skin inspect {sid} lists its meshes (SK_...); --mesh takes a name or a glob")
    return list(dict.fromkeys(out))


def mesh_paths(m: dict, lobby: bool, idx: dict | None = None, names: list[str] | None = None) -> list[str]:
    """Meshes mesh export takes: --mesh names, else the skin's body meshes in the index, else the conventional one."""
    if idx is None:
        return [main_mesh(m)] + ([main_mesh(m, True)] if lobby else [])
    paths = list(idx["_lower"].values())
    if names:
        return pick_meshes(paths, m, names)
    return body_meshes(paths, m, lobby) or [main_mesh(m)] + ([main_mesh(m, True)] if lobby else [])


def vanilla_containers(game_root: Path) -> set[str]:
    """Lower-case names of the containers the vanilla view links: the game's own Paks folder, ~mods excluded (the
    game's Patch_-Windows_<build>_P container is vanilla too)."""
    paks = layout(game_root)["paks_dir"]
    return {f.name.lower() for f in paks.iterdir()
            if f.is_file() and f.suffix.lower() in (".utoc", ".ucas", ".pak", ".sig")} if paks.is_dir() else set()


def is_vanilla_archive(archive: str, names: set[str]) -> bool:
    return bool(archive) and Path(archive.replace("\\", "/")).name.lower() in names


def _fmodel_prereqs(groot: Path) -> tuple[Path, str]:
    usmap = require_usmap(version(groot)["changelist"])
    key = aes_key()
    if not key:
        raise EnvError("AES_KEY_MISSING", "no AES key stored", "run: mrforge sync")
    T.require("fmodel-mcp")
    return usmap, key


@contextmanager
def fmodel_session(groot: Path, usmap: Path, key: str, mods: list[Path] | None = None, config: str = "config.json"):
    """(client, session id) of fmodel-mcp over the vanilla view; mods: containers (.utoc/.pak) mounted as ~mods on top
    of it, so their packages resolve the way the game loads them (each with its .ucas/.pak/.sig companions)."""
    oodle = T.tool_dir(T.entry("uassettool")) / "oo2core_9_win64.dll"
    out_root = home() / "cache" / "fmcp" / "out"
    with vanilla_view(groot) as view:
        if mods:
            md = view / "~mods"
            md.mkdir()
            for m in mods:
                m = Path(m)
                for f in m.parent.iterdir():
                    if f.is_file() and f.stem == m.stem and f.suffix.lower() in (".utoc", ".ucas", ".pak", ".sig"):
                        shutil.copyfile(f, md / f.name)
        # Per-process config name: concurrent sessions share cache/fmcp/, and a shared config.json lets one
        # session's server start on another session's inputRoots ("outside inputRoots" at fmodel_open_game).
        cfgp = Path(config)
        cfg = fmcp.write_config(home() / "cache" / "fmcp" / f"{cfgp.stem}-{os.getpid()}{cfgp.suffix}",
                                [view, usmap.parent], out_root,
                                oodle if oodle.is_file() else None)
        argv = T.argv_for("fmodel-mcp")
        try:
            with fmcp.McpClient(argv + ["--config", str(cfg)], cwd=str(Path(argv[-1]).parent)) as c:
                c.initialize()
                sid = c.call("fmodel_open_game", {"options": {"directory": str(view.resolve()), "game": GAME_PROFILE,
                                                              "mappingsPath": str(usmap), "aesKeys": {"0" * 32: key}}},
                             timeout=600)["sessionId"]
                try:
                    yield c, sid
                finally:
                    try:
                        c.call("fmodel_close_game", {"sessionId": sid}, timeout=60)
                    except ForgeError:
                        pass
        finally:
            cfg.unlink(missing_ok=True)  # per-process config: nothing else reads it once the server is gone


def archives_of(c, sid: str, pkg: str) -> list[str]:
    """The containers a package path resolves to in the open session."""
    hits = c.call("fmodel_search_assets", {"sessionId": sid, "query": Path(pkg).stem, "packagesOnly": True})
    return [h.get("archive", "") for h in hits.get("items", []) if h["path"].lower() == pkg.lower()]


def run_export(c, sid: str, paths: list[str], mode: str, code: str, fix: str, take) -> list[dict]:
    """One fmodel export job. take(item, file, output_dir) copies what the caller keeps; the job's output folder is
    deleted afterwards. mode "converted": meshes .uemodel, textures PNG, materials JSON; "properties": FModel JSON."""
    req = {"paths": list(paths), "mode": mode}
    if mode == "converted":
        req.update(meshFormat="UEFormat", textureFormat="Png")
    job = c.call("fmodel_start_export", {"sessionId": sid, "request": req})
    st = fmcp.wait_job(c, sid, job["jobId"])
    try:
        if st["state"] != "completed":
            raise ForgeError(code, f"{', '.join(Path(p).stem for p in paths)}: {st['state']} {st.get('error')}", fix)
        r = c.call("fmodel_job_results", {"sessionId": sid, "jobId": job["jobId"]})
        items = r.get("results", {}).get("items", [])
        outdir = Path(st["outputDirectory"])
        for item in items:
            for f in item.get("files", []):
                take(item, Path(f), outdir)
        return items
    finally:
        if st.get("outputDirectory"):
            shutil.rmtree(Path(st["outputDirectory"]), ignore_errors=True)


def export(root: Path, lobby: bool = False, game_arg=None, names: list[str] | None = None, rebasing: bool = False) -> dict:
    """Export the named (or body) meshes and record them in work/mesh/export.json next to the ones already there."""
    root = Path(root)
    m = P.manifest(root)
    groot, _ = find_game(game_arg)
    cl = version(groot)["changelist"]
    idx = I.load(cl)
    targets = mesh_paths(m, lobby, idx, names)
    missing = [t for t in targets if not I.exists(idx, t)]
    if missing:
        raise ForgeError("MESH_NOT_IN_BUILD", f"not in build {cl}: {missing}", "mrforge skin inspect <id> lists the meshes")
    old = load_json(root / "work" / "mesh" / "export.json", {})
    now = {t.lower() for t in targets}
    kept = [x for x in old.get("meshes", []) if x["package"].lower() not in now]
    if old.get("meshes") and not rebasing and old.get("changelist") not in (None, cl):
        raise ForgeError("PROJECT_BUILD_STALE", f"{[Path(x['package']).stem for x in old['meshes']][:6]} were exported for game "
                         f"build {old['changelist']}, the game is {cl}", "mrforge rebase, then mrforge mesh export again")
    usmap, key = _fmodel_prereqs(groot)
    dest = root / "work" / "mesh" / "vanilla"
    t0 = time.time()
    results = []
    vanilla = vanilla_containers(groot)
    with fmodel_session(groot, usmap, key) as (c, sid):
        for t in targets:
            arch = archives_of(c, sid, t)
            if not arch or not all(is_vanilla_archive(a, vanilla) for a in arch):
                raise ForgeError("VANILLA_VIEW_LEAK", f"{t} resolved to {arch}, not only to the game's own containers",
                                 "report this; the view should hold vanilla only")
            files = []

            def take(item, fp, outdir):
                try:
                    rel = fp.relative_to(outdir / "converted")
                except ValueError:
                    return
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(fp, target)
                files.append(rel.as_posix())
            run_export(c, sid, [t], "converted", "MESH_EXPORT_FAILED",
                       "mrforge doctor (fmodel-mcp, mapping, AES key); then mrforge mesh export again", take)
            uemodel = next((f for f in files if f.endswith(".uemodel")), None)
            if not uemodel:
                raise ForgeError("MESH_EXPORT_EMPTY", f"{t}: the export finished but wrote no .uemodel "
                                 f"({len(files)} other files)", "mrforge doctor (fmodel-mcp version, mapping); "
                                 "then mrforge mesh export again")
            results.append({"package": t, "archive": arch[0], "files": len(files), "uemodel": uemodel})
    fresh = {x["package"].lower(): x for x in results}
    rows = [fresh.pop(x["package"].lower(), x) for x in old.get("meshes", [])] + list(fresh.values())
    rec = {"changelist": cl, "exported": time.strftime("%Y-%m-%dT%H:%M:%S"), "meshes": rows,
           "seconds": round(time.time() - t0, 1)}
    save_json(root / "work" / "mesh" / "export.json", rec)
    return {**rec, **({"kept_from_before": [Path(x["package"]).stem for x in kept]} if kept else {})}


# --- Blender leg --------------------------------------------------------------

def find_blender() -> str | None:
    """MRFORGE_BLENDER (an explicit choice) wins over blender on PATH; None when neither names a file."""
    env = os.environ.get("MRFORGE_BLENDER", "").strip().strip('"')
    if env:
        return env if Path(env).is_file() else shutil.which(env)
    return shutil.which("blender")


def blender_exe() -> str:
    exe = find_blender()
    if not exe:
        env = os.environ.get("MRFORGE_BLENDER")
        raise EnvError("BLENDER_MISSING", f"MRFORGE_BLENDER={env} is not a file" if env else "blender is not on PATH",
                       "install Blender 4.2+ and put it on PATH, or set MRFORGE_BLENDER to blender.exe")
    return exe


_EXC_LINE = re.compile(r"^[A-Za-z_][\w.]*(Error|Exception|Exit|Interrupt)\b")
_BLENDER_NOISE = ("Blender quit", "Error: script failed")


def blender_error(stdout: str, stderr: str) -> str:
    """The line that says why mesh_tool.py failed: the last Python exception line, else the last stderr line (a
    SystemExit message is printed bare), else the last stdout line."""
    err = [ln.strip() for ln in stderr.splitlines() if ln.strip() and not ln.strip().startswith(_BLENDER_NOISE)]
    exc = [ln for ln in err if _EXC_LINE.match(ln)]
    if exc:
        return exc[-1]
    if err:
        return err[-1]
    out = [ln.strip() for ln in stdout.splitlines() if ln.strip() and not ln.strip().startswith(_BLENDER_NOISE)]
    return out[-1] if out else "no output"


def run_blender(args: list[str], timeout: float = 900) -> dict:
    script = PKG_DIR / "blender" / "mesh_tool.py"
    r = run([blender_exe(), "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script), "--", *args],
            timeout=timeout)
    for line in r["stdout"].splitlines():
        if line.startswith("MRFORGE_JSON:"):
            return json.loads(line[len("MRFORGE_JSON:"):])
    tail = f"stderr: {r['stderr'].strip()[-300:]} | stdout: {r['stdout'].strip()[-300:]}"
    raise ForgeError("BLENDER_FAILED", f"{blender_error(r['stdout'], r['stderr'])} (rc {r['rc']}); {tail}",
                     f"mesh_tool.py {' '.join(str(a) for a in args)} failed in Blender; the tool output is logged in "
                     f"{home() / 'logs' / 'mrforge.log'}. Re-run it by hand to see everything: blender -b --factory-startup "
                     f"--python {script} -- {' '.join(str(a) for a in args)}")


def _uemodels(root: Path) -> list[Path]:
    rec = load_json(Path(root) / "work" / "mesh" / "export.json", {})
    if not rec:
        raise ForgeError("MESH_NOT_EXPORTED", "no exported mesh in this project", "mrforge mesh export")
    return [Path(root) / "work" / "mesh" / "vanilla" / x["uemodel"] for x in rec["meshes"] if x.get("uemodel")]


def blend(root: Path, force: bool = False) -> dict:
    root = Path(root)
    addon = T.tool_dir(T.require("ueformat-blender"))
    out = []
    for um in _uemodels(root):
        b = root / "work" / "mesh" / (um.stem + ".blend")
        if b.exists() and not force:
            out.append({"blend": str(b), "skipped": "exists (use --force to re-import; your edits would be lost)"})
            continue
        res = run_blender(["import", str(addon), str(um), str(b), str(SEAM.COLLECT)])
        # blend_sha256 marks the unedited import: mrforge build cooks only meshes whose .blend differs from it.
        save_json(root / "work" / "mesh" / (um.stem + ".vanilla.json"),
                  {**{k: res[k] for k in ("meshes", "armatures")}, "blend_sha256": sha256_file(b)})
        if res.get("seams"):
            _save_seam_baseline(root, um, res["seams"])
        _forget_edits(root, um.stem.endswith("_Lobby"))
        out.append({"blend": str(b), "meshes": [{"name": x["name"], "vertices": x["vertices"],
                                                 "material_slots": len(x["material_slots"])} for x in res["meshes"]],
                    "bones": [a["bone_count"] for a in res["armatures"]]})
    return {"blends": out, "next": "edit the .blend in Blender (keep bone names and material slots), then mrforge mesh check"}


# --- seam test baseline and soft-tissue bones ---------------------------------------------------------------------

def _seam_cache(root: Path, um: Path) -> Path:
    return Path(root) / "work" / "mesh" / f"{um.stem}.vanilla-seams.json"


def _save_seam_baseline(root: Path, um: Path, data: dict) -> None:
    save_json(_seam_cache(root, um), {"uemodel_sha256": sha256_file(um), "version": SEAM.VERSION,
                                      "collect": SEAM.COLLECT, "seams": data})


def vanilla_blend(root: Path, um: Path) -> Path:
    """build/preview/<mesh>.vanilla.blend: a fresh import of the vanilla .uemodel (re-imported when the export is newer)."""
    vb = Path(root) / "build" / "preview" / f"{um.stem}.vanilla.blend"
    if not vb.is_file() or vb.stat().st_mtime < um.stat().st_mtime:
        vb.parent.mkdir(parents=True, exist_ok=True)
        run_blender(["import", str(T.tool_dir(T.require("ueformat-blender"))), str(um), str(vb)])
    return vb


def vanilla_seams(root: Path, um: Path) -> dict:
    """Seam data of the vanilla import (recorded by mesh blend; recomputed from the .uemodel when missing or stale)."""
    c = load_json(_seam_cache(root, um), {})
    if c.get("uemodel_sha256") == sha256_file(um) and c.get("version") == SEAM.VERSION and c.get("collect") == SEAM.COLLECT:
        return c["seams"]
    data = run_blender(["summary", str(vanilla_blend(root, um)), str(SEAM.COLLECT)])["seams"]
    _save_seam_baseline(root, um, data)
    return data


def rig_of(van: dict) -> dict[str, str | None]:
    """bone -> parent, from a mesh blend record (<mesh>.vanilla.json)."""
    return {b["name"]: b["parent"] for a in van.get("armatures", []) for b in a.get("bones", [])}


def soft_roots(root: Path, rig: dict) -> dict[str, list[str]]:
    """region -> top soft-tissue/jiggle bones on this rig: the physics region table (chain roots, field rig families
    included: phys.REGION_RIGS) and every bone the project's physics ops drive (add-chain roots, springs)."""
    from . import phys as PH
    names = set(rig)
    out: dict[str, list[str]] = {}
    for region in PH.REGION_RIGS:
        try:
            got = PH.region_bones([region], None, PH.CHAIN_REGIONS, names) if names else []
        except (ForgeError, UsageError):
            got = []  # this rig has no bones for the region
        if got:
            out[region] = got
    for ops in PH.load_ops(root)["assets"].values():
        for o in ops:
            bs = [o.get("root")] if o.get("op") == "add_chain" else o.get("bones", []) if o.get("op") == "springs" else []
            for b in bs:
                if b in names and not any(b in v for v in out.values()):
                    out.setdefault("physics", []).append(b)
    return out


def soft_bones(roots: dict[str, list[str]], rig: dict) -> dict[str, str]:
    """bone -> region for the soft-tissue roots and every bone below them (a chain swings the root's children)."""
    kids: dict = {}
    for n, p in rig.items():
        kids.setdefault(p, []).append(n)
    out: dict[str, str] = {}
    for region, bs in roots.items():
        stack = list(bs)
        while stack:
            b = stack.pop()
            if b in out:
                continue
            out[b] = region
            stack += kids.get(b, [])
    return out


def region_bones_of(roots: dict[str, list[str]], rig: dict) -> dict[str, list[str]]:
    """region -> every bone that shapes it (soft_bones turned round)."""
    out: dict[str, list[str]] = {}
    for bone, region in soft_bones(roots, rig).items():
        out.setdefault(region, []).append(bone)
    return out


def _forget_edits(root: Path, lobby: bool) -> None:
    """A fresh import discards that mesh's scripted edits: drop them from edits.json so a rebase does not replay
    them. An edit logged for both meshes keeps applying to the other one."""
    path = root / "work" / "mesh" / "edits.json"
    log = load_json(path, {"edits": []})
    mine, other = ("lobby", "game") if lobby else ("game", "lobby")
    kept = []
    for e in log["edits"]:
        if e.get("mesh") == mine:
            continue
        if e.get("mesh") == "all":
            e = dict(e, mesh=other)
        kept.append(e)
    if kept != log["edits"]:
        log["edits"] = kept
        save_json(path, log)


def fbx(root: Path) -> dict:
    root = Path(root)
    out = []
    for um in _uemodels(root):
        b = root / "work" / "mesh" / (um.stem + ".blend")
        if not b.is_file():
            raise ForgeError("NO_BLEND", f"{b.name} missing", "mrforge mesh blend")
        f = root / "build" / "fbx" / (um.stem + ".fbx")
        f.parent.mkdir(parents=True, exist_ok=True)
        res = run_blender(["fbx", str(b), str(f)])
        out.append({"fbx": str(f), "size": f.stat().st_size if f.is_file() else 0, "meshes": len(res["meshes"])})
    return {"fbx": out}


def inflate(root: Path, bones: list[str], factor: float, which: str = "all", children: bool = True) -> dict:
    """Weight-driven body-shape edit on the project's .blend files (e.g. chest or hips bigger/smaller).

    Every edit is appended to work/mesh/edits.json; re-import with mesh blend --force to start over."""
    root = Path(root)
    if not bones:
        raise UsageError("name at least one bone", "--bone L_Breast_01_Jnt --bone R_Breast_01_Jnt")
    if not 0.2 <= factor <= 3.0:
        raise UsageError(f"factor {factor} is outside 0.2..3.0", "1.2 = 20% bigger, 0.9 = 10% smaller")
    targets = []
    for um in _uemodels(root):
        lobby = um.stem.endswith("_Lobby")
        if which == "game" and lobby or which == "lobby" and not lobby:
            continue
        targets.append(root / "work" / "mesh" / (um.stem + ".blend"))
    if not targets:
        raise ForgeError("NO_BLEND", f"no .blend matches --mesh {which}", "mrforge mesh blend")
    # Everything is checked before any .blend changes: every file exists and has every bone (the armature recorded
    # by mesh blend; mesh check keeps it equal to the .blend's). A mesh with none of the bones (a mech beside its
    # pilot, a prop) is skipped when another mesh has them.
    skipped = []
    for b in list(targets):
        if not b.is_file():
            raise ForgeError("NO_BLEND", f"{b.name} missing", "mrforge mesh blend")
        van = load_json(b.with_name(b.stem + ".vanilla.json"), {})
        have = {x["name"] for a in van.get("armatures", []) for x in a.get("bones", [])}
        missing = [x for x in bones if have and x not in have]
        if have and len(missing) == len(bones) and len(targets) > 1:
            targets.remove(b)
            skipped.append(b.name)
        elif missing:
            raise ForgeError("INFLATE_BONE_UNKNOWN", f"{b.name} has no bone {missing}",
                             "check the names in Blender (mrforge mesh blend) or use --region chest|butt|thighs")
    if not targets:
        raise ForgeError("INFLATE_BONE_UNKNOWN", f"no .blend has the bones {bones} ({', '.join(skipped)})",
                         "check the names in Blender (mrforge mesh blend) or use --region chest|butt|thighs")
    spec = root / "build" / "inflate.json"
    save_json(spec, {"bones": [{"bone": x, "factor": factor} for x in bones], "children": children})
    # Blender saves each result as a temporary file beside its .blend (same folder, so relative paths stay valid);
    # the .blend files are replaced only when every one succeeded.
    out, staged = [], []
    try:
        for b in targets:
            tmp = b.with_name(f"{b.stem}.inflate-tmp.blend")
            staged.append((tmp, b))
            res = run_blender(["inflate", str(b), str(spec), str(tmp)])
            moved = sum(x["moved_vertices"] for x in res["inflate"])
            if factor != 1.0 and moved == 0:
                raise ForgeError("INFLATE_NO_WEIGHTS", f"no vertex of {b.name} follows {bones} (the bones and their "
                                 "children carry no skin weights in this mesh); no .blend was changed",
                                 "pick a bone that carries weights (mrforge mesh preview --focus <bone>, or the vertex groups in "
                                 "Blender), or --region chest|butt|thighs")
            out.append({"blend": b.name, "result": res["inflate"]})
        for tmp, b in staged:
            os.replace(tmp, b)
    finally:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
            Path(str(tmp) + "1").unlink(missing_ok=True)  # Blender's save backup (.blend1)
    log = load_json(root / "work" / "mesh" / "edits.json", {"edits": []})
    log["edits"].append({"op": "inflate", "bones": bones, "factor": factor, "mesh": which, "children": children,
                         "date": time.strftime("%Y-%m-%dT%H:%M:%S"), "result": out})
    save_json(root / "work" / "mesh" / "edits.json", log)
    res = {"edited": out, "next": "mrforge mesh check, then mrforge build"}
    if skipped:
        res["skipped_no_bones"] = skipped
    return res


PREVIEW_VIEWS = ("front", "back", "side", "below", "q34", "backlow", "backq", "frontlow", "top")
DEFAULT_VIEWS = ["front", "back", "side", "below", "q34"]  # an edit judged from the front alone hides the other sides
RIM_SHELL = "_Rim_Hero"  # MI_<skin>_Rim_HeroDetails (parent M_RimOnly): additive rim light, a shell round a lobby costume
FOCUS_REGIONS = ("chest", "crotch", "hem", "face")
POSE_BONES = ("thigh_l", "thigh_r")  # UE mannequin thighs: --pose swings them opposite ways
DIFFUSE_PARAMS = ("PM_Diffuse", "BaseColor", "Diffuse", "Albedo")


def parse_center(text: str) -> list[float]:
    try:
        v = [float(x) for x in str(text).split(",")]
    except ValueError:
        v = []
    if len(v) != 3 or not all(math.isfinite(x) for x in v):
        raise UsageError(f"--center {text!r} is not x,y,z", "metres in Blender space, e.g. --center 0,-0.1,1.3 "
                         "(the character faces -Y, +Z up; a preview result lists the centre it used)")
    return v


def _focus(name: str, rig: dict, roots: dict) -> dict:
    """Camera target for a named close-up (bone heads, posed) or a bone."""
    have = lambda bs: [b for b in bs if b in rig]  # noqa: E731
    thighs, calves = have(POSE_BONES), have(("calf_l", "calf_r"))
    spec = {"chest": {"from": have(roots.get("chest", [])) or have(("spine_05", "spine_04")), "size": 0.5},
            "crotch": {"from": thighs, "dz": -0.05, "size": 0.4},
            "hem": {"from": thighs, "to": calves, "t": 0.35, "size": 0.7},
            "face": {"from": have(("head",)), "dz": 0.08, "size": 0.35}}.get(name)
    if spec is None:
        if name not in rig:
            raise UsageError(f"--focus {name!r} is neither a close-up nor a bone of this mesh",
                             f"one of {', '.join(FOCUS_REGIONS)}, a bone name (e.g. spine_04), or --center x,y,z --size m")
        return {"name": name, "from": [name], "size": 0.6}
    if not spec["from"] or ("to" in spec and not spec["to"]):
        raise UsageError(f"--focus {name}: this rig lacks the bones it centres on", "use --center x,y,z --size m")
    return {"name": name, **spec}


def preview_settings(rig: dict, slots: list[str], roots: dict, focus=None, center=None, size=None, pose=0.0,
                     jiggle=0.0, only=None, hide=None, views=None, res=512, tex=None, base: Path | None = None) -> dict:
    """Validated preview options (before any Blender run). rig: bone -> parent; slots: the mesh's slot names; roots:
    soft-tissue roots per region (the bones --jiggle swings)."""
    views = [v for v in (views or ",".join(DEFAULT_VIEWS)).split(",") if v.strip()]
    views = list(dict.fromkeys(v.strip() for v in views))
    bad = [v for v in views if v not in PREVIEW_VIEWS]
    if bad or not views:
        raise UsageError(f"unknown view {bad or views}", f"--views takes a comma list of: {', '.join(PREVIEW_VIEWS)}")
    if not 64 <= int(res) <= 4096:
        raise UsageError(f"--res {res} is outside 64..4096", "pixels per view, e.g. --res 800 for close-ups")
    if size is not None and not (math.isfinite(size) and 0.01 <= size <= 10):
        raise UsageError(f"--size {size} is outside 0.01..10", "metres the view spans, e.g. --size 0.4 for a close-up")
    for opt, v, lim in (("--pose", pose, 90), ("--jiggle", jiggle, 60)):
        if not (math.isfinite(v) and abs(v) <= lim):
            raise UsageError(f"{opt} {v} is outside -{lim}..{lim}", f"degrees, e.g. {opt} {35 if opt == '--pose' else 15}")
    out = {"views": views, "res": int(res), "center": parse_center(center) if center is not None else None,
           "size": size, "focus": _focus(focus, rig, roots) if focus else None, "only": list(only or []),
           "hide": list(hide or []), "tex": []}
    # drawn opaque the shell covers the costume and cuts through whatever moved: --only is the way to see it
    out["rim_shell_hidden"] = [sl for sl in slots if RIM_SHELL in sl and not any(x in sl for x in out["only"])]
    for opt, subs in (("--only", out["only"]), ("--hide", out["hide"])):
        for x in subs:
            if not any(x in sl for sl in slots):
                raise UsageError(f"{opt} {x!r} matches no slot", f"slots: {', '.join(slots)} (substring match)")
    if pose:
        bones = [b for b in POSE_BONES if b in rig]
        if not bones:
            raise UsageError("--pose: this rig has no thigh_l/thigh_r", "leave --pose out for this mesh")
        out["pose"] = {"deg": float(pose), "bones": bones}
    if jiggle:
        bones = [b for bs in roots.values() for b in bs]
        if not bones:
            raise UsageError("--jiggle: no soft-tissue bones found on this rig",
                             "add a physics chain first (mrforge phys add-chain --root <bone>) or leave --jiggle out")
        out["jiggle"] = {"deg": float(jiggle), "bones": bones}
    for item in tex or []:
        sub, sep, path = str(item).partition("=")
        if not sep or not sub or not path:
            raise UsageError(f"--tex {item!r} is not Slot=file", "e.g. --tex Body=work/example/<container>/<texture>.png")
        if not any(sub in sl for sl in slots):
            raise UsageError(f"--tex {sub!r} matches no slot", f"slots: {', '.join(slots)} (substring match)")
        f = Path(path)
        if not f.is_absolute() and not f.is_file() and base is not None:
            f = Path(base) / path
        if not f.is_file():
            raise UsageError(f"--tex {path!r}: no such file", "give an image path (absolute, or relative to the "
                             "current folder or the project)")
        out["tex"].append((sub, str(f.resolve())))
    return out


def preview_label(st: dict) -> str:
    """File label of a non-default preview ('' for the default call, whose sheet keeps the name <mesh>.png)."""
    parts = []
    if st.get("focus"):
        parts.append(st["focus"]["name"])
    if st.get("center"):
        parts.append("center")
    for k in ("pose", "jiggle"):
        if st.get(k):
            parts.append(f"{k}{st[k]['deg']:g}")
    parts += [f"only-{x}" for x in st.get("only", [])] + [f"hide-{x}" for x in st.get("hide", [])]
    if st.get("views") != DEFAULT_VIEWS:
        parts.append("-".join(st["views"]))
    if st.get("res") != 512:
        parts.append(f"{st['res']}px")
    if st.get("size") and not st.get("focus"):
        parts.append(f"{st['size']:g}m")
    if st.get("tex"):
        parts.append("tex")
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", "_".join(parts))[:80]


def _work_png(root: Path, name: str, ref) -> Path | None:
    """The project's working PNG of a texture a material references: by package path when the lock has it (same-named
    textures in different folders have folder-qualified keys), else by name."""
    from .extract import load_lock
    recs = load_lock(root, required=False).get("textures", {})
    path = str(ref.get("ObjectPath", "")) if isinstance(ref, dict) else ""
    pkg = I.norm_pkg(path.split(".")[0]).lower() if path else ""
    hits = [r for r in recs.values() if pkg and pkg == r["package"].lower()]
    if not hits:
        hits = [r for k, r in recs.items() if k.rsplit("/", 1)[-1] == name]
    if len(hits) == 1:
        return Path(root) / hits[0]["work_png"]
    return Path(root) / "work" / "textures" / f"{name}.png" if not hits else None


def slot_textures(root: Path, um: Path, slots: list[str], edited: bool) -> dict[str, str]:
    """slot -> diffuse PNG: the slot material's diffuse parameter (material JSON from mesh export), the project's
    working copy in work/textures for the edited mesh (what the build ships), else the exported vanilla PNG."""
    exp = Path(root) / "work" / "mesh" / "vanilla"
    lobby = um.stem.endswith("_Lobby")
    jsons: dict[str, list[Path]] = {}
    pngs: dict[str, Path] = {}
    for f in exp.rglob("*"):
        if f.suffix.lower() == ".json":
            jsons.setdefault(f.stem, []).append(f)
        elif f.suffix.lower() == ".png":
            pngs.setdefault(f.stem, f)
    out = {}
    for slot in slots:
        cands = sorted(jsons.get(slot.split(".")[0], []), key=lambda f: ("/lobby/" in f.as_posix().lower()) != lobby)
        texs = load_json(cands[0], {}).get("Textures", {}) if cands else {}
        if not isinstance(texs, dict):
            continue
        key = next((k for k in DIFFUSE_PARAMS if k in texs), None) or next(
            (k for k in texs if any(t in k.lower() for t in ("diffuse", "basecolor", "albedo"))), None)
        if not key:
            continue
        ref = texs[key]
        mm = re.search(r"'([^']+)'", str(ref.get("ObjectName", ""))) if isinstance(ref, dict) else None
        name = mm.group(1) if mm else Path(str(ref.get("ObjectPath", "") if isinstance(ref, dict) else "")).stem.split(".")[0]
        work = _work_png(root, name, ref)
        png = work if edited and work and work.is_file() else pngs.get(name)
        if png:
            out[slot] = str(png.resolve())
    return out


def _rel(root: Path, path: str) -> str:
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return str(path)


def shape_change(vanilla: dict, edited: dict) -> dict:
    """Vanilla and edited shape() side by side: what the edit did in centimetres, and the slot pairs that clip more
    than vanilla's own (a pair vanilla already has is only news when it grew)."""
    regions = {}
    for r, e in edited["regions"].items():
        v = vanilla["regions"].get(r)
        regions[r] = {"vanilla": v, "edited": e}
        if v:
            regions[r]["change_percent"] = [round(100 * (a - b) / b, 1) if b else None
                                            for a, b in zip(e["size_cm"], v["size_cm"])]
    pairs = {k: (vanilla["clipping"].get(k, 0), n) for k, n in edited["clipping"].items()}
    worse = sorted(((n - v, k, v, n) for k, (v, n) in pairs.items() if n > v), reverse=True)
    return {"size_cm": {"vanilla": vanilla["size_cm"], "edited": edited["size_cm"]}, "regions": regions,
            "clipping": {"vanilla_total": sum(vanilla["clipping"].values()), "edited_total": sum(edited["clipping"].values()),
                         "worse": [{"slots": k, "vanilla": v, "edited": n} for _, k, v, n in worse[:8]]}}


def preview(root: Path, focus: str | None = None, center=None, size=None, pose: float = 0.0, jiggle: float = 0.0,
            only=None, hide=None, views=None, res: int = 512, tex=None, textured: bool = True) -> dict:
    """build/preview/<mesh>[.<label>].png: vanilla | edited per view, so an edit is looked at before the cook.

    Textured with the slots' diffuse textures (edited: the project's work/textures), optionally posed (thighs swung),
    jiggled (soft-tissue bones at the given angle), cropped to a close-up, with slots hidden. The individual views
    stay in build/preview/views/. Neither .blend is saved."""
    from PIL import Image, ImageDraw
    root = Path(root)
    prev = root / "build" / "preview"
    prev.mkdir(parents=True, exist_ok=True)
    sheets, views_out, renders, tex_used, shapes, settings = [], [], {}, {}, {}, None
    for um in _uemodels(root):
        b = root / "work" / "mesh" / (um.stem + ".blend")
        van = load_json(root / "work" / "mesh" / (um.stem + ".vanilla.json"), {})
        if not b.is_file() or not van:
            raise ForgeError("NO_BLEND", f"{b.name} or its vanilla summary missing", "mrforge mesh blend")
        rig = rig_of(van)
        slots = [sl for mm in van.get("meshes", []) for sl in mm.get("material_slots", [])]
        roots = soft_roots(root, rig)
        st = preview_settings(rig, slots, roots, focus, center, size, pose, jiggle, only, hide, views, res, tex, root)
        label = "_".join(x for x in (preview_label(st), "" if textured else "flat") if x)
        name = um.stem + (f".{label}" if label else "")
        vdir = prev / "views" / name
        shutil.rmtree(vdir, ignore_errors=True)
        vdir.mkdir(parents=True)
        vb = vanilla_blend(root, um)
        edited_tex = slot_textures(root, um, slots, True) if textured else {}
        for sub, path in st["tex"]:
            edited_tex.update({sl: path for sl in slots if sub in sl})
        jobs = [{"blend": str(vb.resolve()), "prefix": str((vdir / "vanilla").resolve()),
                 "tex": slot_textures(root, um, slots, False) if textured else {}},
                {"blend": str(b.resolve()), "prefix": str((vdir / "edited").resolve()), "tex": edited_tex}]
        spec = {k: v for k, v in st.items() if k != "tex"}
        spec.update(jobs=jobs, textured=textured, regions=region_bones_of(roots, rig),
                    hide=st["hide"] + st["rim_shell_hidden"])
        sp = prev / f"{name}.look.json"
        save_json(sp, spec)
        try:
            r = run_blender(["render", str(sp.resolve())], timeout=1800)
        finally:
            sp.unlink(missing_ok=True)
        tiles, labels = [], []
        extra = " ".join(x for x in (st["focus"]["name"] if st.get("focus") else "",
                                     f"pose {st['pose']['deg']:g}" if st.get("pose") else "",
                                     f"jiggle {st['jiggle']['deg']:g}" if st.get("jiggle") else "") if x)
        for v in st["views"]:
            for tag in ("vanilla", "edited"):
                f = vdir / f"{tag}_{v}.png"
                tiles.append(Image.open(f).convert("RGB"))
                labels.append(f"{um.stem}  {v} {tag}" + (f"  {extra}" if extra else ""))
                views_out.append(str(f))
        w, h = tiles[0].size
        cols = min(4, len(tiles))
        rows = -(-len(tiles) // cols)
        sheet = Image.new("RGB", (w * cols, (h + 24) * rows), (30, 30, 30))
        dr = ImageDraw.Draw(sheet)
        for i, (im, lab) in enumerate(zip(tiles, labels)):
            x, y = (i % cols) * w, (i // cols) * (h + 24)
            sheet.paste(im, (x, y + 24))
            dr.text((x + 6, y + 6), lab, fill=(230, 230, 230))
        png = prev / f"{name}.png"
        sheet.save(png)
        sheets.append(str(png))
        renders[um.stem] = [{k: x[k] for k in ("center", "size", "posed_bones", "hidden_faces")} for x in r["looks"]]
        shapes[um.stem] = shape_change(*(x["shape"] for x in r["looks"]))
        tex_used[um.stem] = {tag: {sl: _rel(root, p_) for sl, p_ in x["textures"].items()}
                             for tag, x in zip(("vanilla", "edited"), r["looks"])}
        settings = {k: v for k, v in st.items() if k != "tex"} | {"tex": [f"{s_}={Path(p_).name}" for s_, p_ in st["tex"]]}
    return {"previews": sheets, "measure": shapes, "views": views_out, "settings": settings, "renders": renders,
            "textures": tex_used,
            "next": "read measure (did each region change as asked, left_right_cm, clipping.worse), open the PNGs and look "
                    "at them (close-ups at full size), then mrforge mesh check and mrforge build"}


def compare_bind(vanilla: list[dict], built: list[dict], pos_tol: float = 0.05, rot_tol: float = 1e-3,
                 scale_tol: float = 1e-3) -> list[str]:
    """Reference-skeleton transforms of a built mesh vs vanilla (local position cm, rotation quaternion, scale).

    Names, order and weights can all match while a transform differs; the game then deforms the mesh (a root bone
    scale of 100 shrank every vertex onto its bone). q and -q are the same rotation."""
    probs = []
    if [b["name"] for b in vanilla] != [b["name"] for b in built]:
        return [f"bone names/order differ ({len(built)} built vs {len(vanilla)} vanilla)"]
    for v, b in zip(vanilla, built):
        if max(abs(x - y) for x, y in zip(v["scale"], b["scale"])) > scale_tol:
            probs.append(f"{b['name']}: scale {[round(x, 4) for x in b['scale']]} != vanilla {[round(x, 4) for x in v['scale']]}")
        if max(abs(x - y) for x, y in zip(v["position"], b["position"])) > pos_tol:
            probs.append(f"{b['name']}: position {[round(x, 3) for x in b['position']]} != vanilla "
                         f"{[round(x, 3) for x in v['position']]}")
        dot = abs(sum(x * y for x, y in zip(v["rotation"], b["rotation"])))
        if 1.0 - dot > rot_tol:
            probs.append(f"{b['name']}: rotation differs from vanilla (|dot| {dot:.4f})")
    return probs


def raw_mesh(uemodel: Path) -> dict:
    """{"bones": reference skeleton, "morphs": moved_in_every_morph counts} read from a .uemodel."""
    addon = T.tool_dir(T.require("ueformat-blender"))
    return run_blender(["bones", str(addon), str(uemodel)])


MORPHS_MIN = 3  # with one or two morph targets a vertex can honestly move in all of them
MORPH_FIX = ("give those vertices no offset in the shape keys (new vertices copied from others keep the source's key "
             "positions: in bmesh set v[layer] = v.co for every shape layer; moves outside edit mode must move every key)")


def compare_morphs(vanilla: dict, current: dict) -> list[str]:
    """Vertices that move in every morph target, more than vanilla has. No real morph set does that: it is what new
    vertices with copied shape-key positions leave, and the game pulls them away whenever any morph is active."""
    n, was = current.get("moved_in_every", 0), vanilla.get("moved_in_every", 0)
    if current.get("targets", 0) < MORPHS_MIN or n <= was:
        return []
    where = "".join(f"; {k} {v}" for k, v in list(current.get("slots", {}).items())[:4])
    return [f"morph targets: {n} vertices move in every one of the {current['targets']} morphs (vanilla {was}), by "
            f"{current.get('min_cm', 0):g} to {current.get('max_cm', 0):g} cm{where}: they are pulled out of place "
            f"whenever a morph plays; {MORPH_FIX}"]


def readback_problem(text: str) -> str:
    return text if text.startswith(("normals:", "morph targets:")) else f"bind pose: {text}"


def export_from_mod(utoc: Path | None, packages: list[str], dest: Path, game_arg=None, mode: str = "converted",
                    ext: str = ".uemodel") -> dict:
    """Export packages as the game loads them: vanilla containers + this one mod (fmodel-mcp, temporary view).

    utoc=None exports vanilla only. mode "converted" gives .uemodel meshes; "properties" gives FModel JSON."""
    groot, _ = find_game(game_arg)
    usmap, key = _fmodel_prereqs(groot)
    dest.mkdir(parents=True, exist_ok=True)
    found = {}
    utoc = Path(utoc) if utoc else None
    with fmodel_session(groot, usmap, key, [utoc] if utoc else None, "readback.json") as (c, sid):
        for pkg in packages:
            arch = archives_of(c, sid, pkg)
            if utoc and not any(a.lower() == utoc.name.lower() for a in arch):
                raise ForgeError("MESH_NOT_IN_MOD", f"{pkg} not found in {utoc.name} (archives {arch})",
                                 "rebuild the mod (mrforge build) and check dist/ holds this mesh; mrforge validate")
            if not utoc and not arch:
                raise ForgeError("PACKAGE_NOT_IN_BUILD", f"{pkg} not found in the game containers",
                                 "mrforge index (after a game patch: mrforge sync, index, rebase); "
                                 "mrforge skin inspect <id> lists the packages")

            def take(item, fp, outdir, pkg=pkg):
                if fp.name == Path(pkg).stem + ext and pkg not in found:
                    found[pkg] = dest / fp.name
                    shutil.copyfile(fp, found[pkg])
            run_export(c, sid, [pkg], mode, "MESH_READBACK_FAILED",
                       "mrforge doctor (fmodel-mcp, mapping, AES key); then run the step again", take)
    return found


# --- donor / reference export from another mod ------------------------------------------------------------------

def mod_containers(src) -> list[Path]:
    """The containers of a mod: a .utoc/.pak (a .ucas means its .utoc), or every container below a folder (IoStore by
    its .utoc; a .pak only without an IoStore companion, like mods list)."""
    src = Path(src)
    if src.is_file():
        if src.suffix.lower() == ".ucas" or (src.suffix.lower() == ".pak" and src.with_suffix(".utoc").is_file()):
            src = src.with_suffix(".utoc")  # an IoStore mod is its .utoc (its .pak is a stub)
        if src.suffix.lower() not in (".utoc", ".pak") or not src.is_file():
            raise UsageError(f"{src.name} is not a mod container", "give the mod's folder or its .utoc/.pak file")
        return [src]
    if not src.is_dir():
        raise UsageError(f"{src} does not exist", "give the mod's folder or its .utoc/.pak file "
                         "(mrforge mods list shows the installed mods and their folders)")
    out = []
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames.sort()
        names = set(filenames)
        for fn in sorted(filenames):
            low = fn.lower()
            if low.endswith(".utoc") or (low.endswith(".pak") and fn[:-4] + ".utoc" not in names):
                out.append(Path(dirpath) / fn)
    if not out:
        raise UsageError(f"no .utoc or .pak below {src}", "give the folder that holds the mod's .utoc/.ucas/.pak files")
    return out


def donor_packages(packages: list[str], hero_id: str) -> tuple[list[str], list[str]]:
    """(kept, skipped): a donor keeps this hero's packages and any outside Characters/ (a mod's own folders); other
    heroes' packages are skipped (a jiggle pack for every hero would otherwise export them all)."""
    keep, skip = [], []
    for p in packages:
        parts = p.split("/")
        low = [x.lower() for x in parts]
        if "characters" in low:
            i = low.index("characters")
            hero = parts[i + 1] if i + 1 < len(parts) else ""
            if hero.isdigit() and hero != str(hero_id):
                skip.append(p)
                continue
        keep.append(p)
    return keep, skip


def donor_names(packages: list[str]) -> dict[str, str]:
    """File stem per package; two packages with one name (different folders) get their folder as a prefix."""
    stems: dict[str, list[str]] = {}
    for p in packages:
        stems.setdefault(Path(p).stem.lower(), []).append(p)
    out = {}
    for p in packages:
        st = Path(p).stem
        out[p] = st if len(stems[st.lower()]) == 1 else f"{Path(p).parent.name}_{st}"
    return out


def _is_physics_pkg(pkg: str) -> bool:
    st = Path(pkg).stem
    return st.startswith("Post_") and st.endswith("Physics")


def export_donor(root: Path, src, game_arg=None) -> dict:
    """mesh export --from-mod: another mod's meshes (.blend each), textures (PNG), material parameters and physics
    (JSON) into work/example/<container>/, as the game loads that mod over vanilla. Reference/donor data only: nothing
    here becomes the project's vanilla, and work/mesh is not touched."""
    from . import mods as MO
    root = Path(root)
    m = P.manifest(root)
    conts = mod_containers(src)
    groot, _ = find_game(game_arg)
    usmap, key = _fmodel_prereqs(groot)
    addon = T.tool_dir(T.require("ueformat-blender"))
    dest = root / "work" / "example"
    t0 = time.time()
    res = {"source": Path(src).name, "dest": str(dest), "containers": [], "meshes": [], "textures": [], "materials": [],
           "physics": [], "other": [], "skipped_other_hero": 0, "unreadable": []}
    for cont in conts:
        info = MO._inspect(cont)
        bad = MO.bad_flags(info)
        pk = info.get("packages", [])
        if bad or not pk:
            why = ", ".join(bad) if bad else ("legacy .pak: its package list is not readable" if cont.suffix.lower() == ".pak"
                                              else "no packages listed")
            res["unreadable"].append({"container": cont.name, "reason": why + (f" ({info['error']})" if info.get("error") else "")})
            continue
        keep, skip = donor_packages(pk, m["hero_id"])
        res["skipped_other_hero"] += len(skip)
        names = donor_names(keep)
        outd = dest / cont.stem
        got: dict[str, list[Path]] = {}
        with fmodel_session(groot, usmap, key, [cont], "donor.json") as (c, sid):
            mine = []
            for p in keep:
                arch = archives_of(c, sid, p)
                if any(a.lower() == cont.name.lower() for a in arch):
                    mine.append(p)
                else:
                    res["unreadable"].append({"container": cont.name, "package": p,
                                              "reason": f"resolves to {arch or 'nothing'}, not to this container"})
            by_lower = {p.lower(): p for p in mine}

            def take(item, fp, outdir):
                pkg = by_lower.get(str(item.get("path", "")).lower())
                if not pkg or fp.stem.lower() != Path(pkg).stem.lower() or fp.suffix.lower() not in (".uemodel", ".png", ".json"):
                    return  # files a package drags along (vanilla materials of a mesh): not this mod's own data
                outd.mkdir(parents=True, exist_ok=True)
                target = outd / (names[pkg] + fp.suffix.lower())
                shutil.copyfile(fp, target)
                got.setdefault(pkg, []).append(target)
            fix = "mrforge doctor (fmodel-mcp, mapping, AES key); then mrforge mesh export --from-mod again"
            conv = [p for p in mine if not _is_physics_pkg(p)]
            if conv:
                run_export(c, sid, conv, "converted", "MOD_EXPORT_FAILED", fix, take)
            props = [p for p in mine if p not in got]
            if props:
                run_export(c, sid, props, "properties", "MOD_EXPORT_FAILED", fix, take)
        res["containers"].append({"container": cont.name, "packages": len(pk), "this_hero": len(keep),
                                  "exported": len(got), "folder": str(outd)})
        for p in mine:
            if p not in got:
                res["unreadable"].append({"container": cont.name, "package": p, "reason": "the export wrote nothing for it"})
        for p, files in got.items():
            for f in files:
                if f.suffix == ".uemodel":
                    b = f.with_suffix(".blend")
                    try:
                        r = run_blender(["import", str(addon), str(f), str(b)])
                    except ForgeError as e:
                        res["unreadable"].append({"container": cont.name, "package": p, "reason": f"Blender import: {e.message}"})
                        continue
                    res["meshes"].append({"package": p, "blend": str(b), "uemodel": str(f),
                                          "vertices": sum(x["vertices"] for x in r["meshes"]),
                                          "material_slots": [s for x in r["meshes"] for s in x["material_slots"]],
                                          "bones": sum(a["bone_count"] for a in r["armatures"])})
                elif f.suffix == ".png":
                    res["textures"].append(str(f))
                else:
                    j = load_json(f, None)
                    typ = j[0].get("Type") if isinstance(j, list) and j and isinstance(j[0], dict) else None
                    if _is_physics_pkg(p) or typ == "AnimBlueprintGeneratedClass":
                        res["physics"].append(str(f))
                    elif typ == "MaterialInstanceConstant" or (isinstance(j, dict) and "Textures" in j and "Scalars" in j):
                        res["materials"].append(str(f))
                    else:
                        res["other"].append(str(f))
    if not any(res[k] for k in ("meshes", "textures", "materials", "physics", "other")):
        raise ForgeError("MOD_NOTHING_EXPORTED", f"nothing exported from {Path(src).name}: "
                         + "; ".join(f"{u['container']}{' ' + Path(u['package']).stem if u.get('package') else ''}: {u['reason']}"
                                     for u in res["unreadable"][:6])
                         + (f"; {res['skipped_other_hero']} packages belong to other heroes" if res["skipped_other_hero"] else ""),
                         f"pick an unencrypted IoStore mod of hero {m['hero_id']} (mrforge mods list: flags_bad shows "
                         "encrypted containers)")
    res["seconds"] = round(time.time() - t0, 1)
    save_json(dest / "donors.json", {**load_json(dest / "donors.json", {}), Path(src).name: res})
    res["next"] = ("append or join from the .blend files in Blender (give slots that share one material their own copy "
                   "before a join), then mrforge mesh check; mrforge tex replace <texture> <png> --keep-size for its textures")
    return res


def bind_check(root: Path, utoc: Path, packages: list[str], game_arg=None) -> dict:
    """package -> bind-pose problems of the mesh read back from the built mod (empty list = equal to vanilla)."""
    root = Path(root)
    exp = load_json(root / "work" / "mesh" / "export.json", {})
    vanilla = {x["package"]: root / "work" / "mesh" / "vanilla" / x["uemodel"] for x in exp.get("meshes", []) if x.get("uemodel")}
    built = export_from_mod(utoc, packages, root / "build" / "readback", game_arg)
    out = {}
    for pkg in packages:
        if pkg not in vanilla or not vanilla[pkg].is_file():
            out[pkg] = ["vanilla .uemodel missing (mrforge mesh export)"]
        elif pkg not in built:
            out[pkg] = ["mesh did not export from the built mod"]
        else:
            van, got = raw_mesh(vanilla[pkg]), raw_mesh(built[pkg])
            out[pkg] = compare_bind(van["bones"], got["bones"]) + compare_morphs(van.get("morphs", {}), got.get("morphs", {}))
            out[pkg] += normals_problem(normal_stats(vanilla[pkg], built[pkg]))
    return out


NORMALS_P95_MAX = 5.0  # degrees; a faithful cook measured 0.6 (quantization), recomputed normals 13.5


def normal_stats(vanilla: Path, built: Path) -> dict:
    addon = T.tool_dir(T.require("ueformat-blender"))
    return run_blender(["normals", str(addon), str(vanilla), str(built)], timeout=1800)


def normals_problem(stats: dict) -> list[str]:
    """Edits change normals only where geometry moved; a high 95th percentile means the whole mesh was re-shaded.

    A replaced topology (e.g. a donor character retargeted onto this skeleton) has almost no vanilla corners
    to match: coverage is the fraction of sampled vanilla corners with a built corner within 0.5 mm, and below
    25% the comparison is meaningless, so it is skipped (authored normals still import via FBXNIM_IMPORT_NORMALS
    and the Blender-side mesh check covers the blend)."""
    coverage = stats.get("coverage")
    if coverage is not None and stats.get("sampled", 1) > 0 and coverage < 0.25:
        return []
    p95 = stats.get("p95")
    if p95 is None:
        return ["normals: no matching vertices between vanilla and the built mesh"]
    if p95 > NORMALS_P95_MAX:
        return [f"normals: 95% of corners within {p95} deg of vanilla (max {NORMALS_P95_MAX}): normals were recomputed "
                "on import, seams shade faceted"]
    return []


def compare(vanilla: dict, current: dict) -> list[str]:
    """Problems that break a cooked mesh's binding to the game's skeleton and materials."""
    problems = []
    va, ca = vanilla["armatures"], current["armatures"]
    if len(va) != len(ca):
        problems.append(f"armature count {len(ca)} != vanilla {len(va)}")
    for a, b in zip(va, ca):
        if a["hierarchy_sha256"] != b["hierarchy_sha256"]:
            vb = {x["name"]: x["parent"] for x in a["bones"]}
            cb = {x["name"]: x["parent"] for x in b["bones"]}
            miss = sorted(set(vb) - set(cb))[:8]
            extra = sorted(set(cb) - set(vb))[:8]
            moved = sorted(n for n in set(vb) & set(cb) if vb[n] != cb[n])[:8]
            problems.append(f"bones differ: missing {miss} extra {extra} reparented {moved}")
    vslots = [s for mm in vanilla["meshes"] for s in mm["material_slots"]]
    cslots = [s for mm in current["meshes"] for s in mm["material_slots"]]
    if vslots != cslots:
        problems.append(f"material slots differ (names and order must match vanilla): vanilla {vslots[:6]}... now {cslots[:6]}...")
    bones = {x["name"] for a in ca for x in a["bones"]}
    for mm in current["meshes"]:
        stray = [g for g in mm["vertex_groups"] if g not in bones]
        if stray:
            problems.append(f"{mm['name']}: vertex groups that are not bones: {stray[:8]}")
    return problems


COLOR_TOL = 0.02  # 8-bit vertex colour steps are 0.004; toon outline widths in the field were 0.04 against 0


def compare_colors(vanilla: dict, current: dict) -> tuple[list[str], list[str]]:
    """(problems, warnings) for per-slot vertex colours (the toon shader reads them, e.g. COL0 G as outline width).

    Problem: a channel vanilla keeps uniform over the slot now varies, i.e. a joined part (hands, feet) kept another
    mesh's colours and draws differently from the rest. Warning: the slot is uniform but at another value than vanilla
    (a whole donor body: deliberate, but the outline/shading then differs from the game's)."""
    probs, warns = [], []
    for slot, attrs in current.items():
        for attr, cur in attrs.items():
            van = vanilla.get(slot, {}).get(attr)
            if not van:
                continue
            split, moved = [], []
            for i, ch in enumerate("RGBA"):
                if van["max"][i] - van["min"][i] > COLOR_TOL:
                    continue  # vanilla itself varies here: no rule
                rng = f"{ch} {cur['min'][i]:.3f}-{cur['max'][i]:.3f} (vanilla {van['min'][i]:.3f})"
                if cur["max"][i] - cur["min"][i] > COLOR_TOL:
                    split.append(rng)
                elif abs(cur["min"][i] - van["min"][i]) > COLOR_TOL:
                    moved.append(rng)
            if split:
                probs.append(f"{slot}: vertex colour {attr} is not uniform: {', '.join(split)}: a part joined from "
                             "another mesh kept its colours and shades differently (e.g. a black outline on hands or "
                             "feet); " + COLOR_FIX)
            if moved:
                warns.append(f"{slot}: vertex colour {attr} differs from vanilla: {', '.join(moved)} (uniform, so one "
                             "look over the slot; toon outline/shading differs from the game's)")
    return probs, warns


COLOR_FIX = ("give the joined part the colour of the slot it joined (Blender: select the slot, Vertex Paint, fill with "
             "the value the rest of the slot has, or Data Transfer > Face Corner Data > Color from the body)")


def check(root: Path) -> tuple[dict, bool]:
    root = Path(root)
    out, ok = [], True
    for um in _uemodels(root):
        b = root / "work" / "mesh" / (um.stem + ".blend")
        van = load_json(root / "work" / "mesh" / (um.stem + ".vanilla.json"), {})
        if not b.is_file() or not van:
            raise ForgeError("NO_BLEND", f"{b.name} or its vanilla summary missing", "mrforge mesh blend")
        edited = van.get("blend_sha256") != sha256_file(b)
        cur = run_blender(["summary", str(b)] + ([str(SEAM.COLLECT)] if edited else []))
        probs = compare(van, cur)
        cwarns = []
        if edited and cur.get("vertex_colors"):
            if "vertex_colors" not in van:  # records from before 1.6.2: read the untouched import once
                van["vertex_colors"] = run_blender(["summary", str(vanilla_blend(root, um))]).get("vertex_colors", {})
                save_json(root / "work" / "mesh" / (um.stem + ".vanilla.json"), van)
            cprobs, cwarns = compare_colors(van["vertex_colors"], cur["vertex_colors"])
            probs += cprobs
        if edited and compare_morphs({}, cur.get("morphs", {})):  # only a suspect needs vanilla's own count
            if "morphs" not in van:
                van["morphs"] = run_blender(["summary", str(vanilla_blend(root, um))]).get("morphs", {})
                save_json(root / "work" / "mesh" / (um.stem + ".vanilla.json"), van)
            probs += compare_morphs(van["morphs"], cur["morphs"])
        entry = {"mesh": um.stem, "problems": probs,
                 "triangles": sum(x["triangles"] for x in cur["meshes"]),
                 "vanilla_triangles": sum(x["triangles"] for x in van["meshes"])}
        if edited:
            rig = rig_of(van)
            roots = soft_roots(root, rig)
            ev = SEAM.evaluate(cur["seams"], vanilla_seams(root, um), soft_bones(roots, rig))
            entry["seams"] = {**ev["report"], "soft_bones": roots, "fix": SEAM_FIX}
            entry["seam_problems"], entry["seam_warnings"] = ev["problems"], ev["warnings"] + cwarns
        else:
            entry["seams"] = "not tested: the .blend is the unedited import"
            entry["seam_problems"], entry["seam_warnings"] = [], []
        ok = ok and not probs and not entry["seam_problems"]
        out.append(entry)
    return {"checks": out}, ok


SEAM_FIX = ("weld the coincident vertices where the pieces are one surface (Blender: select them, Merge by Distance "
            "0.05 mm), or give the cloth the weights of the skin under it (Data Transfer modifier from the skin: vertex "
            "groups, nearest face interpolated) so both sides carry the same weights; seams.worst lists positions "
            "(metres) and both weight sets")
