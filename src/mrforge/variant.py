"""mrforge variant: one deterministic zip with the default triple at the root and swap-in option triples.

A mod that ships two looks (e.g. a default neckline and a no-peek option) is built as one triple per
variant, then merged here: the default triple sits in ``<PakName>/`` (drop-in, unchanged) and each option
in ``<PakName>/options/<name>/`` (swap the default triple for that folder's to use it). One mod folder, two
looks. Zip assembly from the given triple files is byte-identical on every OS; that does not extend to the
builds that produced those files (a UE cook can differ between runs), so the result reports each entry's
hash for comparison against the folders that fed it.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from . import project as P
from .build import built_files
from .util import ForgeError, sha256_bytes, sha256_file

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
TRIPLE_EXT = (".pak", ".utoc", ".ucas")


def _triple_files(folder: Path) -> list[Path]:
    """The container files of one built triple in ``folder`` (an IoStore triple, or a lone .pak for sound-only)."""
    folder = Path(folder)
    if not folder.is_dir():
        raise ForgeError("VARIANT_NO_TRIPLE", f"not a folder: {folder}",
                         "pass a folder that holds a built .utoc/.ucas/.pak triple (mrforge build writes it to dist/)")
    files = sorted(p for p in folder.iterdir() if p.suffix in TRIPLE_EXT and p.is_file())
    if not files:
        raise ForgeError("VARIANT_NO_TRIPLE", f"no .pak/.utoc/.ucas in {folder}",
                         "build the variant first (mrforge build), then pass its folder")
    stems = {p.stem for p in files}
    if len(stems) != 1:
        raise ForgeError("VARIANT_MANY_TRIPLES", f"{folder} holds more than one container: {sorted(stems)}",
                         "pass a folder with exactly one triple")
    have = {p.suffix for p in files}
    if ".utoc" in have and not {".utoc", ".ucas", ".pak"} <= have:
        raise ForgeError("VARIANT_PARTIAL_TRIPLE", f"{folder} is missing part of its triple: {sorted(have)}",
                         "build the variant again so .utoc, .ucas and .pak are all present")
    return files


def _readme(m: dict, options: list[str], description: str) -> bytes:
    lines = [f"{m['name']} {m['version']}",
             f"Skin: {m['skin_id']} {m.get('hero', '')} {m.get('skin', '')}".rstrip(), ""]
    if description:
        lines += [description, ""]
    lines += ["This mod ships more than one look in one folder.", "",
              "Default (drop-in): the .pak/.utoc/.ucas in this folder."]
    for name in options:
        lines += ["", f"Option '{name}' (swap-in): replace the three files in this folder with the ones in",
                  f"  options/{name}/ (keep this folder's name), then reload the game."]
    return ("\n".join(lines) + "\n").replace("\r\n", "\n").encode("utf-8")


def run(root: Path, default: str | None, options: list[str], description: str | None) -> dict:
    root = Path(root)
    m = P.manifest(root)
    warnings: list[str] = []
    if default:
        default_files = _triple_files(Path(default))
        # A --default folder captured before a rebuild ships the previous version as the new default while
        # validate (which inspects dist/ only) passes. Warn when what is in dist/ right now differs; the
        # caller decides which capture is stale (rebuild the default last, then recapture --default).
        tr = built_files(root, m)
        stale = [p.suffix for p in default_files
                 if tr.get(p.suffix) and tr[p.suffix].is_file() and sha256_file(p) != sha256_file(tr[p.suffix])]
        if stale:
            warnings.append(f"--default {Path(default)} differs from the built triple in dist/ for "
                            f"{', '.join(sorted(stale))}: the zip root ships the --default folder as given; "
                            "if dist/ holds the intended default, recapture --default from it "
                            "(rebuild the default triple last)")
    else:
        tr = built_files(root, m)
        missing = [p.name for p in tr.values() if not p.is_file()]
        if missing:
            raise ForgeError("NOT_BUILT", f"missing {missing}", "mrforge build && mrforge validate")
        default_files = list(tr.values())

    opts: list[tuple[str, list[Path]]] = []
    seen: set[str] = set()
    for spec in options or []:
        name, sep, path = spec.partition("=")
        name = name.strip()
        if not sep or not name or not path.strip():
            raise ForgeError("VARIANT_BAD_OPTION", f"option {spec!r} is not NAME=DIR",
                             "use --option <name>=<folder with a built triple>")
        if name in seen:
            raise ForgeError("VARIANT_DUP_OPTION", f"option {name!r} given twice", "give each option a unique name")
        seen.add(name)
        opts.append((name, _triple_files(Path(path.strip()))))
    if not opts:
        raise ForgeError("VARIANT_NO_OPTIONS", "no --option given",
                         "a variant needs at least one --option <name>=<folder>; for a single look use mrforge package")

    entries: list[tuple[str, bytes]] = []
    triple_entries: list[str] = []
    for p in default_files:
        entries.append((f"{m['pak_name']}/{p.name}", p.read_bytes()))
        triple_entries.append(entries[-1][0])
    for name, files in opts:
        for p in files:
            entries.append((f"{m['pak_name']}/options/{name}/{p.name}", p.read_bytes()))
            triple_entries.append(entries[-1][0])
        entries.append((f"{m['pak_name']}/options/{name}/README.txt",
                        _readme(m, [n for n, _ in opts], description or m.get("description", ""))))
    entries.append((f"{m['pak_name']}/README.txt", _readme(m, [n for n, _ in opts], description or m.get("description", ""))))
    entries.sort(key=lambda e: e[0])

    out = root / "dist" / f"{m['pak_name']}-{m['version']}-variant.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as zf:
        for name, data in entries:
            zi = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            zi.compress_type = zipfile.ZIP_STORED  # identical bytes on every OS; the containers are already compressed
            zi.external_attr = 0o644 << 16
            zi.create_system = 0
            zf.writestr(zi, data)
    tmp.replace(out)
    by_name = dict(entries)
    return {"zip": str(out), "sha256": sha256_file(out), "entries": [e[0] for e in entries],
            "files": {name: sha256_bytes(by_name[name]) for name in triple_entries},
            "warnings": warnings,
            "size": out.stat().st_size, "default": m["pak_name"], "options": [n for n, _ in opts]}