"""mrforge package: byte-identical zip of the built triple (same triple in, same zip out; a rebuild's cook
can differ, so verify the zip against dist/deployed files, never against a fresh build)."""
from __future__ import annotations

from pathlib import Path

from . import project as P
from .build import built_files, require_finished
from .util import ForgeError, sha256_file, write_zip


def skin_line(m: dict) -> str:
    """'<id> <hero> <skin>' without repeating the hero when the skin title already starts with it."""
    hero, skin = str(m.get("hero") or "").strip(), str(m.get("skin") or "").strip()
    if hero and (skin.lower() == hero.lower() or skin.lower().startswith(hero.lower() + " ")):
        hero = ""
    return " ".join(x for x in (str(m["skin_id"]), hero, skin) if x)


def run(root: Path, accept_failed: str | None = None) -> dict:
    root = Path(root)
    m = P.manifest(root)
    tr = built_files(root, m)
    missing = [p.name for p in tr.values() if not p.is_file()]
    if missing:
        raise ForgeError("NOT_BUILT", f"missing {missing}", "mrforge build && mrforge validate")
    accepted = require_finished(root, accept_failed)
    entries: list[tuple[str, bytes]] = []
    for p in tr.values():
        # Inside the zip the triple sits in a folder named like the mod, so a mod manager keeps it together.
        entries.append((f"{m['pak_name']}/{p.name}", p.read_bytes()))
    if m.get("description"):
        text = f"{m['name']} {m['version']}\nSkin: {skin_line(m)}\n\n{m['description']}\n"
        entries.append((f"{m['pak_name']}/README.txt", text.replace("\r\n", "\n").encode("utf-8")))
    entries.sort(key=lambda e: e[0])
    out = root / "dist" / f"{m['pak_name']}-{m['version']}.zip"
    write_zip(out, entries)
    return {"zip": str(out), "sha256": sha256_file(out), "entries": [e[0] for e in entries],
            "size": out.stat().st_size, **({"accepted_failed_check": accept_failed} if accepted else {})}
