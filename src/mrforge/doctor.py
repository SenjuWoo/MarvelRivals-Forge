"""mrforge doctor: one report on payload, toolchain, game, data and routes, each check with a fix."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from . import tools as T
from .util import ForgeError, KNOWLEDGE_DIR, run


def _c(id_, status, detail, fix=""):
    return {"id": id_, "status": status, "detail": detail, "fix": fix}


def payload_checks() -> list[dict]:
    out = []
    ok = sys.version_info >= (3, 11)
    out.append(_c("python", "ok" if ok else "fail", sys.version.split()[0], "" if ok else "install Python 3.11+"))
    try:
        import PIL
        out.append(_c("pillow", "ok", PIL.__version__))
    except ImportError:
        out.append(_c("pillow", "fail", "Pillow is not importable", "pip install Pillow (or run Install.ps1)"))
    need = ["facts.json", "routes.json", "errors.json", "skins.json", "texture_kinds.json"]
    missing = [n for n in need if not (KNOWLEDGE_DIR / n).is_file()]
    out.append(_c("knowledge", "fail" if missing else "ok", f"missing: {missing}" if missing else f"{len(need)} data files",
                  "reinstall the forge" if missing else ""))
    try:
        lk = T.lock()
        out.append(_c("tools_lock", "ok", f"{len(lk['tools'])} pinned tools"))
    except (OSError, ValueError) as e:
        out.append(_c("tools_lock", "fail", str(e), "reinstall the forge (src/mrforge/tools.lock.json is missing or unreadable)"))
    out += skill_checks()
    out += config_checks()
    return out


SKILL = "marvelrivals-forge"


def tree_hash(d: Path) -> str | None:
    """Content hash of a folder: relative paths and file bytes, line endings normalised (a copy keeps its meaning
    when git or an editor rewrote CRLF/LF). Never a version stamp."""
    import hashlib
    if not d.is_dir():
        return None
    h = hashlib.sha256()
    for f in sorted(p for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        h.update(f.relative_to(d).as_posix().encode("utf-8") + b"\0")
        h.update(f.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def skill_targets() -> list[Path]:
    """Where Install.ps1 -Skills puts the skill (only the agent folders that exist)."""
    return [Path.home() / ".claude" / "skills", Path.home() / ".agents" / "skills"]


def skill_checks(src: Path | None = None, targets: list[Path] | None = None) -> list[dict]:
    """Installed skill copies compared with the source skill by content hash."""
    src = src or Path(__file__).resolve().parents[2] / "skills" / SKILL
    want = tree_hash(src)
    if want is None:
        return [_c("skill_copies", "skip", "no source skill next to this install (package install)",
                   "the skill ships in the release ZIP / checkout: Install.ps1 -Skills from there")]
    rows, stale, missing, seen = [], [], [], 0
    for t in targets if targets is not None else skill_targets():
        if not t.is_dir():
            continue
        seen += 1
        have = tree_hash(t / SKILL)
        if have is None:
            missing.append(str(t / SKILL))
        elif have != want:
            stale.append(str(t / SKILL))
    if stale:
        rows.append(_c("skill_copies", "warn", f"installed skill differs from source: {', '.join(stale)}",
                       "run Install.ps1 -Skills from a normal terminal (refreshes the copies)"))
    elif missing:
        rows.append(_c("skill_copies", "warn", f"skill not installed in: {', '.join(missing)}",
                       "optional: Install.ps1 -Skills from a normal terminal"))
    else:
        rows.append(_c("skill_copies", "ok", f"{seen} installed skill cop{'y matches' if seen == 1 else 'ies match'} "
                       "the source (content hash)" if seen else "no agent skill folder on this PC"))
    return rows


def config_checks() -> list[dict]:
    """Paths saved in the forge config (setup --game/--ue/--projects-root) that no longer exist."""
    from .home import config
    cfg = config()
    gone = {k: v for k, v in cfg.items() if k in ("game", "ue_root", "projects_root") and v and not Path(v).exists()}
    if gone:
        return [_c("config_paths", "warn", f"configured paths no longer exist: {gone}",
                   "mrforge setup --game <folder> / --ue <folder> / --projects-root <folder> with the current place, "
                   "or remove the key from .mrforge/config.json")]
    return [_c("config_paths", "ok", "every configured path exists")]


def toolchain_checks() -> tuple[list[dict], dict]:
    out, state = [], {}
    try:
        lk = T.lock()
    except (OSError, ValueError):
        return out, state
    for t in lk["tools"]:
        st = T.status(t)
        optional = t.get("optional", False)
        bad = "warn" if optional else "fail"
        if not st["installed"]:
            out.append(_c(t["name"], bad, f"{t['tag']} not set up", "run: mrforge setup"))
            state[t["name"]] = False
            continue
        if not st["hash_ok"]:
            out.append(_c(t["name"], bad, "hash differs from tools.lock.json", "run: mrforge setup --force"))
            state[t["name"]] = False
            continue
        p = T.probe(t)
        state[t["name"]] = p["ok"]
        out.append(_c(t["name"], "ok" if p["ok"] else bad, p["output"], "" if p["ok"] else "run: mrforge setup --force"))
    try:
        dll = T.tool_dir(T.entry("uassettool")) / "oo2core_9_win64.dll"
        if state.get("uassettool"):
            present = dll.is_file()
            state["oodle"] = present
            out.append(_c("oodle", "ok" if present else "warn", "oo2core_9_win64.dll present" if present else
                          "missing; UAssetTool downloads it on the first extraction (needs network)",
                          "" if present else "run one extraction online, or mrforge setup --from <folder with the DLL>"))
    except ForgeError:
        pass
    return out, state


def game_checks(game_arg, flagged_scan: bool = True) -> tuple[list[dict], dict]:
    from . import game as G
    out, info = [], {}
    try:
        info = G.info(game_arg)
    except ForgeError as e:
        out.append(_c("game_found", "fail", e.message, e.fix))
        return out, {}
    out.append(_c("game_found", "ok", f"{info['root']} (via {info['source']})"))
    out.append(_c("game_build", "ok" if info["changelist"] else "fail", f"{info['version']} changelist {info['changelist']}",
                  "" if info["changelist"] else "verify game files in Steam"))
    ld = info["loader"]
    out.append(_c("loader", "ok" if ld["present"] else "warn",
                  f"ASI loader {'present' if ld['asi_loader'] else 'missing'}; plugins {ld['asi_plugins']}",
                  "" if ld["present"] else "install the ASI loader + UTOC signature bypass through your mod manager; mods will not load without it"))
    out.append(_c("mods_dir", "ok" if info["mods_dir_exists"] else "warn", info["mods_dir"],
                  "" if info["mods_dir_exists"] else "mrforge deploy creates it"))
    try:
        from .mesh import leftover_views
        lv = leftover_views(info["root"])
        if lv:
            out.append(_c("vanilla_views", "warn", f"leftover hardlink views: {lv}",
                          "mrforge clean --apply removes the ones whose process has exited (links only; the game files stay)"))
    except OSError:
        pass
    from .deploy import STALE_FIX, STALE_WHY, stale_deploys
    old = stale_deploys(info["changelist"])
    out.append(_c("deployed_builds", "warn" if old else "ok",
                  f"{len(old)} deployed forge mod(s) not built for game build {info['changelist']}: "
                  + ", ".join(f"{x['mod']} ({x['built_for'] or 'build not recorded'})" for x in old[:10]) + f"; {STALE_WHY}"
                  if old else "every deployed forge mod was built for the installed game build", STALE_FIX if old else ""))
    if info["running"]:
        out.append(_c("game_running", "warn", "the game is running", "close it before deploy/undeploy"))
    if flagged_scan:
        try:
            from .mods import scan
            mods = scan(info["mods_dir"])
            flagged = [m for m in mods if m.get("flags_bad")]
            out.append(_c("flagged_mods", "warn" if flagged else "ok",
                          f"{len(flagged)} encrypted/obfuscated/stripped mods: " + ", ".join(m["name"] for m in flagged[:10])
                          if flagged else f"{len(mods)} mods scanned, none encrypted/obfuscated/stripped",
                          "since Season 11 the game reports such mods; remove or replace them" if flagged else ""))
            galacta = [m for m in mods if "projectgalacta" in m.get("name", "").lower()
                       or "project galacta" in m.get("folder", "").lower()]
            out.append(_c("project_galacta", "ok" if galacta else "warn",
                          f"Project Galacta installed: {galacta[0]['name']} (mod loader + Skin Swapper; mrforge knowledge project-galacta)"
                          if galacta else "Project Galacta not found in the mods folder (optional: runtime loader + Skin Swapper)",
                          "" if galacta else "see mrforge knowledge project-galacta"))
        except ForgeError as e:
            out.append(_c("flagged_mods", "skip", e.message, e.fix))
    return out, info


def data_checks(info: dict) -> tuple[list[dict], dict]:
    from .sync import aes_key, usmap_for
    out, state = [], {}
    cl = info.get("changelist")
    if not cl:
        out.append(_c("usmap", "skip", "no game build known"))
        return out, state
    p = usmap_for(cl)
    state["usmap"] = bool(p)
    out.append(_c("usmap", "ok" if p else "fail", p.name if p else f"no mapping cached for build {cl}",
                  "" if p else "run: mrforge sync"))
    out.append(_c("aes_key", "ok" if aes_key() else "warn", "stored" if aes_key() else "not stored",
                  "" if aes_key() else "run: mrforge sync (needed for mesh export only)"))
    from .index import index_path
    ip = index_path(cl)
    state["index"] = ip.is_file()
    out.append(_c("index", "ok" if ip.is_file() else "warn", ip.name if ip.is_file() else "not built for this build",
                  "" if ip.is_file() else "run: mrforge index"))
    return out, state


def route_checks(tool_state: dict, data_state: dict) -> list[dict]:
    from .ue import detect
    out = []
    tex = tool_state.get("retoc-rivals-cli") and tool_state.get("uassettool") and data_state.get("usmap")
    out.append({"route": "texture", "status": "available" if tex else "unavailable",
                "needs": "retoc-rivals-cli + uassettool + exact usmap"})
    out.append({"route": "material", "status": "available" if tex else "unavailable",
                "needs": "same as texture (UAssetTool to_json/from_json)"})
    from .mesh import find_blender
    blender = find_blender()
    bver = None
    if blender:
        def _bv() -> dict:
            try:
                r = run([blender, "--version"], timeout=60)
            except ForgeError:
                return {"ok": False}
            first = (r["stdout"].splitlines() or [""])[0]
            return {"ok": r["rc"] == 0 and first.startswith("Blender"), "version": first.replace("Blender", "").strip()}
        bver = T.remembered(Path(blender), "blender-version", _bv).get("version")
    bok = False
    if bver:
        try:
            major, minor = (int(x) for x in bver.split(".")[:2])
            bok = (major, minor) >= (4, 2)
        except ValueError:
            pass
    mx = tool_state.get("fmodel-mcp") and tool_state.get("ueformat-blender") and bok and tool_state.get("oodle")
    out.append({"route": "mesh-export", "status": "available" if mx else "unavailable",
                "needs": "fmodel-mcp + ueformat-blender + Blender >= 4.2 + Oodle DLL",
                "blender": bver or ("not found: MRFORGE_BLENDER or PATH" if not blender else f"{blender}: no version"), "release": "v0.2"})
    ue = detect()
    mb = ue["found"] and mx and tool_state.get("rivals-mesh-material-manager") and tool_state.get("uassettool")
    out.append({"route": "mesh-build", "status": "available" if mb else "unavailable",
                "needs": "mesh-export + Unreal Engine 5.3.2 + rivals-mesh-material-manager + uassettool", "ue": ue,
                "release": "v0.2"})
    out.append({"route": "physics", "status": "available" if tex else "unavailable",
                "needs": "same as texture (UAssetTool to_json/from_json on Post_<skin>_Physics)", "release": "v1.0"})
    from .uepost import msvc_toolsets, pick_compiler
    msvc = pick_compiler(msvc_toolsets())
    pl = bool(ue["found"] and mx and msvc and tool_state.get("kawaii-physics-rivals") and tool_state.get("uassettool"))
    out.append({"route": "physics-lobby", "status": "available" if pl else "unavailable",
                "needs": "mesh-export + Unreal Engine 5.3.2 + Visual Studio 2022 MSVC v143 (14.34-14.38) + kawaii-physics-rivals",
                "msvc": msvc or "no VS 2022 MSVC 14.34-14.38", "release": "v1.1"})
    from .sync import aes_key
    ff = shutil.which("ffmpeg")
    sd = bool(tool_state.get("uassettool") and aes_key())
    out.append({"route": "sound", "status": "available" if sd else "unavailable",
                "needs": "uassettool (pak read/write) + the game's AES key (mrforge sync); ffmpeg for audio other than "
                         "16-bit WAV; no Wwise", "ffmpeg": ff or "not on PATH (16-bit WAV input only)", "release": "v1.2"})
    return out


def run_doctor(game_arg=None) -> tuple[dict, bool]:
    sections = {"payload": payload_checks()}
    sections["toolchain"], tool_state = toolchain_checks()
    sections["game"], info = game_checks(game_arg, flagged_scan=bool(tool_state.get("retoc-rivals-cli")))
    sections["data"], data_state = data_checks(info) if info else ([], {})
    routes = route_checks(tool_state, data_state)
    hard_fail = any(c["status"] == "fail" for s in sections.values() for c in s)
    summary = {s: {k: sum(1 for c in v if c["status"] == k) for k in ("ok", "warn", "fail", "skip")}
               for s, v in sections.items()}
    return {"summary": summary, "sections": sections, "routes": routes,
            "game": {k: info.get(k) for k in ("root", "version", "changelist")} if info else None}, not hard_fail
