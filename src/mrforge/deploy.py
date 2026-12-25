"""mrforge deploy / undeploy / status: copy the triple into Paks/~mods/<prefix>-mrforge-<id>/ with a receipt.

The only write the forge makes into the game folder. Undeploy removes only files listed in the receipt whose
hash still matches, then the folder if it is empty. No other folder is ever touched (decision D10).
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from . import project as P
from .build import built_files, require_finished
from .game import find_game, game_running, layout, version
from .home import DEFAULT_PREFIX, config, home
from .util import ForgeError, load_json, save_json, sha256_file


def receipt_path(mod_id: str) -> Path:
    return home() / "receipts" / f"{mod_id}.json"


def folder_name(prefix: str, mod_id: str) -> str:
    return f"{prefix}-mrforge-{mod_id}"


def _built_for(rec: dict) -> int | None:
    """Game build a deployed mod was made for: from its deploy receipt, or (receipts before 1.13.0) from the project's
    build receipt when that still describes the deployed files."""
    if rec.get("changelist"):
        return rec["changelist"]
    rc = load_json(Path(rec["project"]) / "dist" / "receipt.json", {}) if rec.get("project") else {}
    outs = rc.get("outputs", {})
    same = rec.get("files") and all(outs.get(Path(f["path"]).name) == f["sha256"] for f in rec["files"])
    return rc.get("changelist") if same else None


STALE_WHY = ("the game reads properties by position, and a patch can shift the positions of a class: a mod that ships an "
             "edited blueprint or data asset can then crash the game or do nothing")
STALE_FIX = "in each project: mrforge rebase, mrforge build, mrforge validate, mrforge deploy"


def stale_deploys(changelist: int | None) -> list[dict]:
    """Deployed forge mods built for another game build than `changelist`; `built_for` None: not recorded."""
    out = []
    for p in sorted((home() / "receipts").glob("*.json")):
        rec = load_json(p, {})
        if not any(Path(f["path"]).is_file() for f in rec.get("files", [])):
            continue
        cl = _built_for(rec)
        if changelist and cl != changelist:
            out.append({"mod": rec.get("mod", p.stem), "built_for": cl, "project": rec.get("project")})
    return out


def deploy(root: Path, prefix: str | None = None, game_arg=None, running=None, accept_failed: str | None = None) -> dict:
    root = Path(root)
    m = P.manifest(root)
    tr = built_files(root, m)
    missing = [p.name for p in tr.values() if not p.is_file()]
    if missing:
        raise ForgeError("NOT_BUILT", f"missing {missing}", "mrforge build && mrforge validate")
    accepted = require_finished(root, accept_failed)
    if (running if running is not None else game_running()):
        raise ForgeError("GAME_RUNNING", "the game is running; files in ~mods are read at startup and may be locked",
                         "close Marvel Rivals and retry")
    groot, _ = find_game(game_arg)
    mods_dir = layout(groot)["mods_dir"]
    prefix = prefix or config().get("deploy_prefix") or DEFAULT_PREFIX
    old = load_json(receipt_path(m["id"]), {})
    if old.get("folder") and Path(old["folder"]).name != folder_name(prefix, m["id"]):
        undeploy(m["id"], running=False)
    dest = mods_dir / folder_name(prefix, m["id"])
    dest.mkdir(parents=True, exist_ok=True)
    keep = {p.name for p in tr.values()}
    for old_file in dest.glob(f"{m['pak_name']}_9999999_P.*"):
        if old_file.name not in keep:  # a container shape change (IoStore <-> pak-only) leaves no stale file behind
            old_file.unlink()
    files = []
    for p in tr.values():
        target = dest / p.name
        shutil.copyfile(p, target)
        files.append({"path": str(target), "sha256": sha256_file(target)})
    rec = {"mod": m["id"], "version": m["version"], "project": str(root), "folder": str(dest), "files": files,
           "changelist": load_json(root / "dist" / "receipt.json", {}).get("changelist"),
           "deployed": time.strftime("%Y-%m-%dT%H:%M:%S"), "game_root": str(groot)}
    if accepted:
        rec["accepted_failed_check"] = accept_failed
    save_json(receipt_path(m["id"]), rec)
    warnings = []
    left = other_copies(mods_dir, m["id"], dest)
    if left:
        warnings.append(f"older copies of this mod are still in ~mods: {left}; two copies load one of them by folder name. "
                        "mrforge did not write these files, or they were changed since: move them out yourself")
    cl = version(groot)["changelist"]
    if rec["changelist"] != cl:
        warnings.append(f"built for game build {rec['changelist'] or 'unknown'}, the game is {cl}: {STALE_WHY} ({STALE_FIX})")
    return {"folder": str(dest), "files": [f["path"] for f in files], "warnings": warnings,
            "next": f"start the game, look at the skin in the lobby, then: mrforge check-load {m['id']}"}


def deploy_folder(mod_id: str, prefix: str | None = None) -> str:
    """The folder name the next deploy uses."""
    return folder_name(prefix or config().get("deploy_prefix") or DEFAULT_PREFIX, mod_id)


def other_copies(mods_dir: Path, mod_id: str, dest: Path | None = None) -> list[str]:
    """Own deploy folders (`<prefix>-mrforge-<id>`) besides `dest` that still hold a container."""
    from .mods import is_own_deploy
    return sorted(d.name for d in Path(mods_dir).iterdir() if d.is_dir() and is_own_deploy(d.name, mod_id)
                  and d.name != (dest.name if dest else None) and any(d.rglob("*.pak"))) if Path(mods_dir).is_dir() else []


def undeploy(mod_id: str, running=None) -> dict:
    rec = load_json(receipt_path(mod_id), {})
    if not rec:
        raise ForgeError("NOT_DEPLOYED", f"no deploy receipt for {mod_id}", "mrforge deploy --status")
    if (running if running is not None else game_running()):
        raise ForgeError("GAME_RUNNING", "the game is running", "close Marvel Rivals and retry")
    removed, kept = [], []
    for f in rec["files"]:
        p = Path(f["path"])
        if not p.is_file():
            continue
        if sha256_file(p) == f["sha256"]:
            p.unlink()
            removed.append(str(p))
        else:
            kept.append({"path": str(p), "reason": "changed since deploy; left in place"})
    folder = Path(rec["folder"])
    folder_removed = False
    if folder.is_dir() and not any(folder.iterdir()) and "-mrforge-" in folder.name:
        folder.rmdir()
        folder_removed = True
    receipt_path(mod_id).unlink(missing_ok=True)
    return {"removed": removed, "kept": kept, "folder_removed": folder_removed}


def status() -> dict:
    out = []
    for p in sorted((home() / "receipts").glob("*.json")):
        rec = load_json(p)
        files_ok = all(Path(f["path"]).is_file() and sha256_file(Path(f["path"])) == f["sha256"] for f in rec["files"])
        out.append({"mod": rec["mod"], "version": rec.get("version"), "folder": rec["folder"], "intact": files_ok,
                    "built_for": _built_for(rec),
                    "deployed": rec.get("deployed")})
    return {"deployed": out}
