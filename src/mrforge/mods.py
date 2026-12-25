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
        # One sequential retry for a container that failed now: a file just written can still be held by a scanner
        # or the mod manager, and an error record is cached until the file changes.
        for p in todo:
            if inspected[str(p)].get("error"):
                inspected[str(p)] = _inspect(p)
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


# Measured on the mount list Project Galacta v1.7.1 writes to Galacta.log (263 mods, 2026-12-25; highest priority
# first, the game's own paks last): the number in _<n>_P decides, then the EARLIER ~mods path, case-insensitive. An
# earlier log printed the orders themselves: an AEM- folder 1052 against 1006 for a ZZZ- one, and the AEM mod showed.
WINNER_BASIS = ("higher _<n>_P number wins, then the earlier-sorted ~mods path (measured from Project Galacta v1.7.1's "
                "mount list; not measured without it)")
PHYSICS_NOTE = "physics asset: the winner's chain params are what deforms the mesh"


_PATCH_NO = re.compile(r"_(\d+)_P$", re.I)


def pak_order(container: str) -> int:
    """Mount order the _<n>_P suffix gives: 100 per n in 32 bits, so eight nines (1410065308) beat nine (1215752092)
    and nine beat the usual seven (999999900). The measured list sorts exactly so."""
    m = _PATCH_NO.search(container)
    return (100 * int(m.group(1))) % 2 ** 32 if m else 0


def _is_physics(pkg: str) -> bool:
    stem = Path(pkg).stem.lower()
    return stem.startswith("post_") and stem.endswith("_physics")


def predicted_order(providers: list[str]) -> list[str]:
    """Providers of one package in predicted load order, last wins (WINNER_BASIS)."""
    return sorted(sorted(providers, key=str.lower, reverse=True), key=pak_order)


def _row(pkg: str, others: list[str], mine: str | None) -> dict:
    order = predicted_order(others + ([mine] if mine else []))
    row = {"package": pkg, "mods": predicted_order(others), "predicted_winner": order[-1], "basis": WINNER_BASIS}
    if mine:
        row["ours_wins"] = order[-1] == mine
    if _is_physics(pkg):
        row["note"] = PHYSICS_NOTE
    return row


def conflicts(mods: list[dict], only_packages: list[str] | None = None, mine: str | None = None) -> list[dict]:
    """Packages more than one installed mod provides (or, with only_packages, that any installed mod provides).
    `mine`: this project's deploy path (`<folder>/<container>`), ranked with the others for `predicted_winner`."""
    owners = package_owners(mods)
    out = []
    if only_packages is not None:
        for p in only_packages:
            o = owners.get(p.lower(), [])
            if o:
                out.append(_row(p, o, mine))
        return out
    for p, o in sorted(owners.items()):
        if len(o) > 1:
            out.append(_row(p, o, None))
    return out


def own_path(mod_id: str, pak_name: str) -> str:
    """Where this project's container sits (or would sit) in ~mods: its deploy receipt, else the configured prefix."""
    from .deploy import folder_name, receipt_path
    from .home import DEFAULT_PREFIX, config
    rec = load_json(receipt_path(mod_id), {})
    folder = Path(rec["folder"]).name if rec.get("folder") else folder_name(config().get("deploy_prefix") or DEFAULT_PREFIX, mod_id)
    return f"{folder}/{pak_name}_9999999_P"


def losing(rows: list[dict]) -> list[dict]:
    """Rows whose predicted winner is another mod."""
    return [r for r in rows if r.get("ours_wins") is False]
