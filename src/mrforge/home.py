"""Forge home: tools, caches, keys, receipts, logs and config. Never inside the game folder."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .util import load_json, save_json

SUBDIRS = ("tools", "cache/usmap", "cache/index", "cache/vanilla", "logs", "receipts")
_MADE: set[str] = set()
DEFAULT_PREFIX = "000"  # sorts before the AAA-..ZZZ- folders of a mod manager: the earlier path wins (mods.py)
DEFAULT_CONFIG = {"game": None, "projects_root": None, "deploy_prefix": DEFAULT_PREFIX}


def forge_root() -> Path:
    """Where the forge keeps its state: `.mrforge/` (tools, caches, receipts, logs) and `projects/`.

    MRFORGE_ROOT wins. A checkout (or editable install) uses the repository root. A plain `pip install` / `uv tool
    install` has no repository around the package, so state goes to ~/MarvelRivalsForge: the user's home folder is
    not redirected for shells started by packaged desktop apps, unlike %LOCALAPPDATA%.
    """
    env = os.environ.get("MRFORGE_ROOT")
    if env:
        return Path(env)
    repo = Path(__file__).resolve().parents[2]
    return repo if (repo / "pyproject.toml").is_file() else Path.home() / "MarvelRivalsForge"


def home(create: bool = True) -> Path:
    env = os.environ.get("MRFORGE_HOME")
    h = Path(env) if env else forge_root() / ".mrforge"
    if create and str(h) not in _MADE:
        for s in SUBDIRS:
            (h / s).mkdir(parents=True, exist_ok=True)
        _MADE.add(str(h))
    return h


def config() -> dict:
    saved = load_json(home() / "config.json", {})
    if saved.get("deploy_prefix") == "ZZZ":  # the default until 1.12.0, which setup wrote into the file unasked
        del saved["deploy_prefix"]
    return {**DEFAULT_CONFIG, **saved}


def save_config(updates: dict) -> dict:
    save_json(home() / "config.json", {**load_json(home() / "config.json", {}), **updates})  # no defaults: they can change
    return config()


def projects_root() -> Path:
    p = config().get("projects_root")
    return Path(p) if p else forge_root() / "projects"


def log_line(kind: str, payload: dict) -> None:
    """Quiet diagnostic log: one JSON line per event, rotated at 2 MB."""
    try:
        log = home() / "logs" / "mrforge.log"
        if log.is_file() and log.stat().st_size > 2_000_000:
            os.replace(log, log.with_name("mrforge.1.log"))
        from .util import redact
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, **payload}
        with open(log, "a", encoding="utf-8") as f:
            f.write(redact(json.dumps(rec, ensure_ascii=False, default=str)) + "\n")
    except OSError:
        pass
