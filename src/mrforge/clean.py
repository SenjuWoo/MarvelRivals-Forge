"""mrforge clean: report (default) or remove forge state nothing uses any more.

Only the forge's own home is touched, plus leftover hardlink views next to the game (folders of links the mesh route
makes and removes; a killed run can leave one). Never projects, receipts, logs, keys or config.

Classes:
- build caches (index, vanilla extracts, mappings) of game builds older than the newest `keep` builds; the installed
  build is always kept,
- per-process fmodel-mcp files (`cache/fmcp/<name>-<pid>.json`) and vanilla views whose process has exited,
- tool folders and downloaded assets that tools.lock.json no longer names,
- Unreal cook output every cook regenerates (`ue/Marvel/Saved`: Cooked, MaterialStats*, older logs); the plugin
  build cache under `ue/Marvel/Intermediate` is reported as information only and never removed.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from . import tools as T
from .home import home
from .util import load_json, pid_alive, save_json

PID_FILE = re.compile(r"^.+-(\d+)\.json$")
USMAP_BUILD = re.compile(r"-(\d+)\+\+\+")


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def _item(p: Path, reason: str, kind: str, links: bool = False) -> dict:
    """links: a hardlink view - removing it frees only directory entries, never the game files' bytes."""
    return {"path": str(p), "kind": kind, "reason": reason, "bytes": 0 if links else _size(p)}


def _builds(cache: Path) -> dict[int, list[Path]]:
    """game build -> its cache entries (index file, vanilla folder, mapping)."""
    out: dict[int, list[Path]] = {}
    for f in (cache / "index").glob("*.json"):
        if f.stem.isdigit():
            out.setdefault(int(f.stem), []).append(f)
    vd = cache / "vanilla"
    if vd.is_dir():
        for d in vd.iterdir():
            if d.is_dir() and d.name.isdigit():
                out.setdefault(int(d.name), []).append(d)
    for f in (cache / "usmap").glob("*.usmap"):
        m = USMAP_BUILD.search(f.name)
        if m:
            out.setdefault(int(m.group(1)), []).append(f)
    return out


def ue_output(h: Path) -> list[dict]:
    """Output of the Unreal cook project that every cook regenerates: Saved/Cooked (wiped before each cook anyway),
    Saved/MaterialStats*, and every Saved/Logs log but the newest. Intermediate/ (the plugin build cache; deleting it
    forces a slow plugin rebuild) is never listed: run() reports its size as information only."""
    saved = h / "ue" / "Marvel" / "Saved"
    out = []
    if not saved.is_dir():
        return out
    cooked = saved / "Cooked"
    if cooked.is_dir():
        out.append(_item(cooked, "Unreal cook output (rebuilt by every mesh/lobby cook)", "ue-output"))
    for d in sorted(saved.glob("MaterialStats*")):
        if d.is_dir():
            out.append(_item(d, "Unreal material statistics (rebuilt by every cook)", "ue-output"))
    logs = sorted((saved / "Logs").glob("*.log"), key=lambda p: p.stat().st_mtime) if (saved / "Logs").is_dir() else []
    for f in logs[:-1]:
        out.append(_item(f, "Unreal log of an earlier run (the newest is kept)", "ue-output"))
    return out


def plan(keep: int = 2, installed: int | None = None, game_root: Path | None = None) -> list[dict]:
    h = home()
    cache = h / "cache"
    items: list[dict] = []
    builds = _builds(cache)
    kept = set(sorted(builds, reverse=True)[:max(keep, 1)])
    if installed:
        kept.add(installed)
    for b in sorted(builds):
        if b not in kept:
            items += [_item(p, f"cache of game build {b} (kept: {sorted(kept)})", "build-cache") for p in builds[b]]
    fd = cache / "fmcp"
    if fd.is_dir():
        for f in sorted(fd.glob("*.json")):
            m = PID_FILE.match(f.name)
            if m and not pid_alive(int(m.group(1))):
                items.append(_item(f, f"fmodel-mcp config of exited process {m.group(1)}", "process-file"))
    if game_root:
        from .mesh import VIEW_PREFIX, leftover_views
        for v in leftover_views(game_root):
            pid = v.rsplit(VIEW_PREFIX, 1)[-1]
            if pid.isdigit() and not pid_alive(int(pid)):
                items.append(_item(Path(v), f"hardlink view of exited process {pid} (links only, game files stay)",
                                   "process-file", links=True))
    items += ue_output(h)
    try:
        lk = T.lock()
    except (OSError, ValueError):
        lk = None
    td = h / "tools"
    if lk and td.is_dir():
        pinned = {t["name"]: t for t in lk["tools"]}
        assets = {t["asset"] for t in lk["tools"]}
        for d in sorted(td.iterdir()):
            if d.name == "_downloads":
                for a in sorted(d.iterdir()):
                    if a.name not in assets:
                        items.append(_item(a, "download not named by tools.lock.json", "tool"))
            elif d.is_dir() and d.name not in pinned:
                items.append(_item(d, "tool folder not in tools.lock.json", "tool"))
            elif d.is_dir():
                for tag in sorted(d.iterdir()):
                    if tag.is_dir() and tag.name != pinned[d.name]["tag"]:
                        items.append(_item(tag, f"{d.name} {tag.name} (pinned: {pinned[d.name]['tag']})", "tool"))
    return items


def run(apply: bool = False, keep: int = 2, game_arg=None) -> dict:
    installed, groot = None, None
    try:
        from .game import find_game, version
        groot, _ = find_game(game_arg)
        installed = version(groot)["changelist"]
    except Exception:  # no game: build caches are judged by age alone, views are not looked for
        pass
    items = plan(keep, installed, groot)
    removed, failed = [], []
    if apply:
        for it in items:
            p = Path(it["path"])
            try:
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink()
                removed.append(it["path"])
            except OSError as e:
                failed.append({"path": it["path"], "error": str(e)})
        _forget_removed_mappings()
    total = sum(i["bytes"] for i in items)
    by_kind: dict[str, dict] = {}
    for i in items:
        k = by_kind.setdefault(i["kind"], {"count": 0, "mb": 0.0})
        k["count"] += 1
        k["mb"] = round(k["mb"] + i["bytes"] / 1e6, 1)
    kept = home() / "ue" / "Marvel" / "Intermediate"
    info = {"ue_intermediate_mb": round(_size(kept) / 1e6, 1), "note": "Unreal plugin build cache: never removed "
            "(deleting it forces a slow plugin rebuild at the next lobby cook)"} if kept.is_dir() else None
    return {"applied": apply, "installed_build": installed, "keep_builds": keep, "by_kind": by_kind, "items": items,
            "count": len(items), "bytes": total, "mb": round(total / 1e6, 1),
            "removed": len(removed), "failed": failed, **({"kept": info} if info else {})}


def _forget_removed_mappings() -> None:
    """Drop mapping index entries whose file is gone (sync.usmap_for already ignores them; keep the index honest)."""
    from .sync import usmap_dir
    ip = usmap_dir() / "index.json"
    idx = load_json(ip, {})
    live = {n: r for n, r in idx.items() if (usmap_dir() / n).is_file()}
    if idx and live != idx:
        save_json(ip, live)
