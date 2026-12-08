"""Installed mods in Paks/~mods: package lists (retoc manifest --filters), container flags, conflicts.

Read-only. Results are cached per file by size + mtime so repeated scans are fast.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from .home import home
from .tools import run_tool
from .util import load_json, save_json

FLAGS_RE = re.compile(r"container_flags:\s*EIoContainerFlags\(([^)]*)\)")


def _cache_path() -> Path:
    return home() / "cache" / "mods.json"


def parse_info(text: str) -> dict:
    """Fields from `retoc-rivals-cli info`. IoStore prints container_flags; legacy paks print key: value lines."""
    out: dict = {}
    m = FLAGS_RE.search(text)
    if m:
        out["flags"] = [f.strip() for f in m.group(1).split("|") if f.strip()]
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("type:"):
            out["type"] = s.split(":", 1)[1].strip()
        elif s.startswith("encrypted index:"):
            out["encrypted_index"] = s.split(":", 1)[1].strip().lower() == "true"
        elif s.startswith("packages:"):
            try:
                out["package_count"] = int(s.split(":", 1)[1])
            except ValueError:
                pass
    return out


def parse_filters(text: str) -> list[str]:
    """Package paths from `manifest --filters`, normalised to Marvel/Content/... (no ../../../)."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s or not s.endswith((".uasset", ".umap")):
            continue
        while s.startswith("../"):
            s = s[3:]
        out.append(s)
    return sorted(set(out))


def bad_flags(rec: dict) -> list[str]:
    bad = []
    if "Encrypted" in rec.get("flags", []) or rec.get("encrypted_index"):
        bad.append("encrypted")
    if rec.get("error"):
        bad.append("unreadable (obfuscated or stripped?)")
    return bad


def _inspect(path: Path) -> dict:
    rec: dict = {}
    info = run_tool("retoc-rivals-cli", ["info", str(path)], timeout=120)
    text = info["stdout"] + info["stderr"]
    if info["rc"] != 0:
        rec["error"] = text.strip().splitlines()[-1][:300] if text.strip() else f"rc {info['rc']}"
        return rec
    rec.update(parse_info(text))
    if path.suffix.lower() == ".utoc":
        man = run_tool("retoc-rivals-cli", ["manifest", "--filters", str(path)], timeout=300)
        if man["rc"] == 0:
            rec["packages"] = parse_filters(man["stdout"])
        else:
            rec["error"] = (man["stdout"] + man["stderr"]).strip()[-300:]
    return rec


def scan(mods_dir, use_cache: bool = True) -> list[dict]:
    mods_dir = Path(mods_dir)
    if not mods_dir.is_dir():
        return []
    cache = load_json(_cache_path(), {}) if use_cache else {}
    found = []  # (path, folder, size, mtime) in listing order
    for dirpath, dirnames, filenames in os.walk(mods_dir):
        dirnames.sort()
        names = set(filenames)
        for fn in sorted(filenames):
            low = fn.lower()
            # IoStore containers by their .utoc; a .pak counts only without an IoStore companion (legacy pak)
            if not (low.endswith(".utoc") or (low.endswith(".pak") and fn[:-4] + ".utoc" not in names)):
                continue
            p = Path(dirpath) / fn
            st = p.stat()
            folder = Path(dirpath).relative_to(mods_dir).as_posix() if Path(dirpath) != mods_dir else "."
            found.append((p, folder, st.st_size, int(st.st_mtime)))
    todo = [p for p, _, size, mtime in found
            if not ((c := cache.get(str(p))) and c.get("size") == size and c.get("mtime") == mtime)]
    inspected: dict[str, dict] = {}
    if todo:
        # One retoc process per changed container; they only read, so a fresh scan of a few hundred mods runs in parallel.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(todo))) as ex:
            inspected = {str(p): rec for p, rec in zip(todo, ex.map(_inspect, todo))}
    out, fresh = [], {}
    for p, folder, size, mtime in found:
        key = str(p)
        rec = {"size": size, "mtime": mtime, **inspected[key]} if key in inspected else cache[key]
        fresh[key] = rec
        item = {"name": p.stem, "folder": folder, "path": key,
                "kind": "iostore" if p.suffix.lower() == ".utoc" else "legacy-pak",
                "flags": rec.get("flags", []), "packages": rec.get("packages", []),
                "package_count": rec.get("package_count", len(rec.get("packages", [])))}
        if rec.get("error"):
            item["error"] = rec["error"]
        fb = bad_flags(rec)
        if fb:
            item["flags_bad"] = fb
        out.append(item)
    save_json(_cache_path(), fresh)
    return out


def is_own_deploy(folder: str, mod_id: str) -> bool:
    """True for this project's own deploy folder (`<prefix>-mrforge-<id>`, any prefix): redeploying a project is not
    a conflict with itself. Other forge projects' deploy folders are real mods and stay in every conflict scan."""
    suffix = f"-mrforge-{mod_id}".lower()
    return any(part.lower().endswith(suffix) for part in Path(folder).parts)


def package_owners(mods: list[dict]) -> dict[str, list[str]]:
    owners: dict[str, list[str]] = {}
    for m in mods:
        for p in m["packages"]:
            owners.setdefault(p.lower(), []).append(m["folder"] + "/" + m["name"])
    return owners


def conflicts(mods: list[dict], only_packages: list[str] | None = None) -> list[dict]:
    owners = package_owners(mods)
    out = []
    if only_packages is not None:
        for p in only_packages:
            o = owners.get(p.lower(), [])
            if o:
                out.append({"package": p, "mods": o})
        return out
    for p, o in sorted(owners.items()):
        if len(o) > 1:
            out.append({"package": p, "mods": o})
    return out
