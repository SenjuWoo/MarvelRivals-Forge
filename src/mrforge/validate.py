"""mrforge validate: rules over the built triple, reported per evidence tier.

Tiers: static (names/flags/paths), build (receipt), package (round trip out of the container).
load and gameplay need the game running and are always `not_run` here.
"""
from __future__ import annotations

import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import index as I
from . import mat as M
from . import phys as PH
from . import project as P
from .build import built_files, triple
from .extract import load_lock
from .game import find_game, layout, version
from .mods import WINNER_BASIS, conflicts, is_own_deploy, own_path, parse_filters, parse_info, scan
from .sync import require_usmap
from .tools import run_tool
from .uat import extract_vanilla, parse_extract_texture, pattern_for
from .share import own_copies
from .util import ForgeError, full_numbered_names, fwd, load_json, sha256_file

LEAK_CLASSES = ("skeleton", "physics")


def _r(rule, status, detail, tier):
    return {"rule": rule, "status": status, "detail": detail, "tier": tier}


def _rmse(a: Path, b: Path) -> float | None:
    try:
        from PIL import Image, ImageChops, ImageStat
        ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
        if ia.size != ib.size:
            ib = ib.resize(ia.size)
        st = ImageStat.Stat(ImageChops.difference(ia, ib))
        return round(sum(x * x for x in st.rms) ** 0.5 / (255 * 3 ** 0.5) * 100, 3)
    except Exception:
        return None


def run(root: Path, game_arg=None, deep: bool = True) -> tuple[dict, bool]:
    root = Path(root)
    m = P.manifest(root)
    receipt = load_json(root / "dist" / "receipt.json", {})
    mesh_route = receipt.get("route") == "mesh" or "mesh" in receipt.get("routes", [])
    sound_route = "sound" in receipt.get("routes", [])
    lk = load_lock(root, required=not (mesh_route or sound_route))  # mesh and sound projects may have no lock
    lk.setdefault("changelist", receipt.get("changelist") or m.get("game_changelist"))
    res: list[dict] = []
    tr = built_files(root, m)
    missing = [p.name for p in tr.values() if not p.is_file()]
    shape = "pak" if len(tr) == 1 else "{pak,utoc,ucas}"
    res.append(_r("V-NAME", "fail" if missing else "pass",
                  f"missing {missing}" if missing else f"{m['pak_name']}_9999999_P.{shape}", "static"))
    res.append(_build_state_rule(root))
    if missing:
        return _summary(res), False
    if len(tr) == 1:
        return _pak_only(root, m, receipt, tr[".pak"], game_arg, res)
    utoc = tr[".utoc"]
    info = run_tool("retoc-rivals-cli", ["info", fwd(utoc)], timeout=120)
    pi = parse_info(info["stdout"] + info["stderr"])
    enc = "Encrypted" in pi.get("flags", [])
    res.append(_r("V-FLAGS", "fail" if (enc or info["rc"] != 0) else "pass",
                  f"flags {pi.get('flags')}" + (" (encrypted: the game reports encrypted mods)" if enc else ""), "static"))
    man = run_tool("retoc-rivals-cli", ["manifest", "--filters", fwd(utoc)], timeout=300)
    pkgs = parse_filters(man["stdout"])
    groot, _ = find_game(game_arg)
    cl = version(groot)["changelist"]
    idx = I.load(lk["changelist"])
    adds = {I.norm_pkg(a).lower() for a in m.get("adds", [])}
    unknown = [p for p in pkgs if not I.exists(idx, p) and p.lower() not in adds]
    own = sum(not I.exists(idx, p) and p.lower() in adds for p in pkgs)
    res.append(_r("V-PATHS", "fail" if (unknown or not pkgs) else "pass",
                  (f"not in vanilla build {lk['changelist']}: {unknown[:10]}" if unknown else
                   f"{len(pkgs)} packages, all vanilla paths" + (f" but {own} of the mod's own (adds)" if own else "")) if pkgs else "container lists no packages", "static"))
    # Deliberate edits of the skin's post-process AnimBlueprint (physics route) are not placeholder leaks.
    allow = {I.norm_pkg(a).lower() for a in m.get("allow", []) + receipt.get("physics_edits", [])}
    leaks = [p for p in pkgs if (I.classify(p) in LEAK_CLASSES or "placeholder" in p.lower()) and p.lower() not in allow]
    res.append(_r("V-LEAK", "fail" if leaks else "pass",
                  f"skeleton/physics/placeholder packages packed: {leaks}" if leaks else "no skeleton, physics or placeholder packages",
                  "static"))
    stale = receipt.get("changelist") != cl
    res.append(_r("V-STALE", "fail" if stale else "pass",
                  f"built for {receipt.get('changelist')}, game is {cl}" if stale else f"built for installed build {cl}", "build"))
    out_ok = receipt and all(receipt.get("outputs", {}).get(p.name) == sha256_file(p) for p in tr.values())
    res.append(_r("V-RECEIPT", "pass" if out_ok else "fail",
                  "receipt matches the built files" if out_ok else "dist files differ from receipt.json (rebuild)", "build"))
    res += _build_rules(root, receipt)
    if deep:
        res += _roundtrip(root, m, lk, pkgs, groot)
        res += _schema_rule(root, tr[".utoc"], idx, pkgs, groot, lk["changelist"])
        res += _shared_rule(root, m, lk, idx, pkgs, groot, allow)
        if mesh_route:
            res.append(_mesh_rule(root, groot, utoc, receipt, lk["changelist"]))
        if "sound" in receipt.get("routes", []):
            res.append(_sound_rule(root, tr[".pak"]))
    try:
        # Only this project's own deploy folder is excluded: redeploying it is not a conflict, another
        # forge project's deployed mod is.
        mods = [x for x in scan(layout(groot)["mods_dir"]) if not is_own_deploy(x["folder"], m["id"])]
        cf = conflicts(mods, pkgs, own_path(m["id"], m["pak_name"]))
        res.append(_r("V-CONFLICT", "warn" if cf else "pass", _conflict_detail(cf) if cf
                      else "no deployed mod touches these packages", "static"))
    except Exception as e:  # conflict scan is advisory
        res.append(_r("V-CONFLICT", "skip", f"mods scan failed: {e}", "static"))
    if "sound" in receipt.get("routes", []):
        try:
            res.append(_sound_conflicts(root, groot, m["id"]))
        except Exception as e:
            res.append(_r("V-CONFLICT", "skip", f"sound bank scan failed: {e}", "static"))
    ok = not any(r["status"] == "fail" for r in res)
    return _summary(res), ok


def _conflict_detail(cf: list[dict]) -> str:
    """Per overlapping package: who else ships it and who is predicted to win (mods.predicted_order)."""
    parts = []
    for c in cf[:5]:
        who = "yours" if c.get("ours_wins") else c["predicted_winner"]
        parts.append(f"{Path(c['package']).stem}: also in {c['mods'][:3]}, predicted winner {who}"
                     + (" (physics: the winner's chains deform the mesh)" if c.get("note") else ""))
    lost = [c for c in cf if c.get("ours_wins") is False]
    tail = (f"; {len(lost)} predicted to load from another mod: move "
            f"{sorted({c['predicted_winner'].split('/')[0] for c in lost})[:3]} out of ~mods to test yours" if lost else "")
    return f"deployed mods also provide {len(cf)} package(s) ({WINNER_BASIS}): " + "; ".join(parts) + tail


def _sound_rule(root: Path, pak: Path) -> dict:
    from . import snd as SN
    probs = SN.verify_pak(root, pak)
    n = len(SN.changed(root))
    return _r("V-SND", "fail" if probs else "pass",
              "; ".join(probs[:6]) if probs else f"{n} sound bank(s) read back from the mod: game's HIRC and untouched "
              "media kept, replaced media equal the new sounds", "package")


def _sound_conflicts(root: Path, groot: Path, mod_id: str) -> dict:
    """Since the September 2026 update the game loads one copy of a bank: another mod carrying it is a conflict.
    A pak that cannot be listed is named in a warning; the other paks are still checked."""
    from . import snd as SN
    mine = {f"{r.lower()}" for r in SN.changed(root)}
    mods_dir = layout(groot)["mods_dir"]
    hits, unreadable = [], []
    for pak in sorted(mods_dir.rglob("*.pak")):
        if is_own_deploy(pak.parent.relative_to(mods_dir).as_posix(), mod_id):
            continue
        try:
            banks = SN.mod_banks(pak)
        except ForgeError as e:
            unreadable.append(f"{pak.parent.name}/{pak.name} ({e.code})")
            continue
        both = sorted(mine & set(banks))
        if both:
            hits.append(f"{pak.parent.name}/{pak.name}: {both[:3]}")
    detail = (f"deployed mods also carry these sound banks (only one loads): {hits[:5]}" if hits
              else "no readable deployed mod carries these sound banks")
    if unreadable:
        detail += f"; not checked (cannot be listed: check the AES key with mrforge sync, or the pak is damaged): {unreadable[:5]}"
    return _r("V-CONFLICT", "warn" if hits or unreadable else "pass", detail, "static")


def _build_state_rule(root: Path) -> dict:
    """V-BUILD: the last build finished (one that failed after it started staging leaves an older dist/)."""
    from .build import unfinished
    st = unfinished(root)
    if st and st["state"] == "rejected":
        return _r("V-BUILD", "fail", f"the last build failed its own check of the packed mod: {st.get('error')}", "build")
    return _r("V-BUILD", "fail" if st else "pass",
              (f"the last build did not finish ({st['state']}" + (f": {st['error']}" if st.get("error") else "")
               + "): dist/ is older than the edits (rebuild)") if st else "the last build finished", "build")


def _build_rules(root: Path, receipt: dict) -> list[dict]:
    """V-INPUTS: the work files the build used (edited PNGs, .blend files, replacement audio) are unchanged since."""
    out = []
    inputs = receipt.get("inputs") or {}
    changed = []
    for rel_, sha in sorted(inputs.items()):
        f = Path(root) / rel_
        if not f.is_file() or sha256_file(f) != sha:
            changed.append(rel_)
    out.append(_r("V-INPUTS", "fail" if changed else "pass",
                  f"changed since the build: {changed[:6]}" + (f" (+{len(changed) - 6})" if len(changed) > 6 else "")
                  + " (rebuild)" if changed else f"{len(inputs)} build inputs unchanged since the build", "build"))
    return out


def _pak_only(root: Path, m: dict, receipt: dict, pak: Path, game_arg, res: list) -> tuple[dict, bool]:
    """A sound-only mod: one legacy .pak with the edited banks (decision D32)."""
    groot, _ = find_game(game_arg)
    cl = version(groot)["changelist"]
    stale = receipt.get("changelist") != cl
    res.append(_r("V-STALE", "fail" if stale else "pass",
                  f"built for {receipt.get('changelist')}, game is {cl}" if stale else f"built for installed build {cl}", "build"))
    out_ok = bool(receipt) and receipt.get("outputs", {}).get(pak.name) == sha256_file(pak)
    res.append(_r("V-RECEIPT", "pass" if out_ok else "fail",
                  "receipt matches the built files" if out_ok else "dist files differ from receipt.json (rebuild)", "build"))
    res += _build_rules(root, receipt)
    res.append(_sound_rule(root, pak))
    try:
        res.append(_sound_conflicts(root, groot, m["id"]))
    except Exception as e:  # conflict scan is advisory
        res.append(_r("V-CONFLICT", "skip", f"mods scan failed: {e}", "static"))
    ok = not any(r["status"] == "fail" for r in res)
    return _summary(res), ok


def _roundtrip(root: Path, m: dict, lk: dict, pkgs: list[str], groot: Path) -> list[dict]:
    out = []
    usmap = require_usmap(lk["changelist"])
    tex = {n: t for n, t in lk["textures"].items() if t["package"] in pkgs}
    mats = {k: r for k, r in lk["materials"].items() if r["package"] in pkgs}
    phys = {k: r for k, r in lk.get("physics", {}).items() if r["package"] in pkgs}
    if not tex and not mats and not phys:
        return out
    tmp = Path(tempfile.mkdtemp(prefix="mrf-validate-"))
    try:
        patterns = [pattern_for(x["package"]) for x in (*tex.values(), *mats.values(), *phys.values())]
        extract_vanilla(layout(groot)["paks_dir"], tmp / "raw", patterns, mod=str(triple(root, m)[".utoc"]))
        problems, warns, details = [], [], []
        for n, t in tex.items():
            ua = tmp / "raw" / t["package"]
            png = tmp / "png" / f"{n}.png"
            if not ua.is_file():
                problems.append(f"{n}: not extractable from the mod")
                continue
            r = run_tool("uassettool", ["extract_texture", fwd(ua), fwd(png), "--usmap", fwd(usmap)], timeout=600)
            info = parse_extract_texture(r["stdout"] + r["stderr"])
            if not info.get("ok"):
                problems.append(f"{n}: extract_texture failed")
                continue
            if info.get("format") != t.get("format"):
                problems.append(f"{n}: pixel format {info.get('format')} != vanilla {t.get('format')}")
            if not info.get("mips") or (t.get("mips") and info["mips"] < 2 <= t["mips"]):
                problems.append(f"{n}: mips {info.get('mips')} (vanilla {t.get('mips')})")
            if (info.get("width"), info.get("height")) != (t.get("width"), t.get("height")):
                warns.append(f"{n}: size {info.get('width')}x{info.get('height')} differs from vanilla {t.get('width')}x{t.get('height')}")
            details.append({"texture": n, "format": info.get("format"), "mips": info.get("mips"),
                            "size": f"{info.get('width')}x{info.get('height')}",
                            "rmse_vs_edit_pct": _rmse(root / t["work_png"], png)})
        if tex:
            st = "fail" if problems else ("warn" if warns else "pass")
            out.append({**_r("V-TEX", st, "; ".join(problems + warns) or f"{len(tex)} textures round-trip with vanilla format and mips",
                             "package"), "textures": details})
        mprob, mdetail = [], []
        for k, rec in mats.items():
            ua = tmp / "raw" / rec["package"]
            jd = tmp / "json"
            jd.mkdir(exist_ok=True)
            r = run_tool("uassettool", ["to_json", fwd(ua), fwd(usmap), fwd(jd)], timeout=600)
            j = jd / (Path(rec["package"]).stem + ".json")
            if r["rc"] != 0 or not j.is_file():
                mprob.append(f"{k}: not readable from the mod")
                continue
            jd_ = load_json(j)
            want = M.load_ops(root)["materials"].get(k, {})
            probs = M.verify(jd_, k, want) + M.check_imports(root, lk, k, jd_)
            probs += [f"{k}: imports {n}, which only this mod has and the container does not hold"
                      for n in sorted(own_copies(lk, M.package_refs(jd_))) if not (tmp / "raw" / lk["textures"][n]["package"]).is_file()]
            mprob += probs
            if not probs:
                got = {p["name"]: p["value"] for p in M.params(jd_)}
                mdetail.append({"material": k, "read_back": {p: got.get(p) for p in want}})
            j.unlink(missing_ok=True)
        if mats:
            out.append({**_r("V-MAT", "fail" if mprob else "pass",
                             "; ".join(mprob) or f"{len(mats)} materials read back from the mod with the edited values",
                             "package"), "materials": mdetail,
                        **({"fix": "mrforge mat reset <material> (or restore a hand-edited work/materials JSON), "
                                   "mrforge build, mrforge validate; report the material and parameter if it repeats"}
                           if mprob else {})})
        pprob, pdetail = [], []
        all_ops = PH.load_ops(root)["assets"]
        for k, rec in phys.items():
            ua = tmp / "raw" / rec["package"]
            jd = tmp / "pjson"
            jd.mkdir(exist_ok=True)
            r = run_tool("uassettool", ["to_json", fwd(ua), fwd(usmap), fwd(jd)], timeout=600)
            j = jd / (Path(rec["package"]).stem + ".json")
            if r["rc"] != 0 or not j.is_file():
                pprob.append(f"{k}: not readable from the mod")
                continue
            try:
                d = load_json(j)
                kops = all_ops.get(k, [])
                # limit scales are relative: compare with vanilla plus the ops, as the build made it
                expected = PH.apply(root, lk, k) if any(o["op"] == "limits" for o in kops) else None
                probs = PH.verify(d, kops, expected) + PH.verify_springs(d, kops)
                info = PH.listing(d)
            except Exception as e:  # an unparsed export is a failure, not a crash
                probs, info = [f"{getattr(e, 'message', e)}"], {"chains": [], "kawaii_nodes": 0}
            pprob += [f"{k}: {p}" for p in probs]
            pdetail.append({"asset": k, "kawaii_nodes": info["kawaii_nodes"], "chains": len(info["chains"]),
                            "ops": len(all_ops.get(k, [])),
                            "limits_scaled": sum(1 for o in all_ops.get(k, []) if o["op"] == "limits")})
        if phys:
            out.append({**_r("V-PHYS", "fail" if pprob else "pass",
                             "; ".join(pprob[:8]) or f"{len(phys)} physics assets read back from the mod with every edit "
                             "(chains, roots, parameters, limit radii)", "package"), "physics": pdetail})
    except Exception as e:
        out.append({**_r("V-ROUNDTRIP", "fail", f"round trip failed: {getattr(e, 'message', e)}", "package"),
                    "fix": getattr(e, "fix", None) or "mrforge doctor; rebuild with mrforge build, then mrforge validate; "
                    "if it repeats, report the message (log: .mrforge/logs/mrforge.log)"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _shared_rule(root: Path, m: dict, lk: dict, idx: dict, pkgs: list[str], groot: Path, allow: set[str]) -> list[dict]:
    """V-SHARED: other skins of the hero that change with this mod: they use a texture it replaces, or they draw the mesh
    it replaces with their own colour textures, which are laid out for the game's mesh."""
    from . import share as SH
    sid = str(m["skin_id"])
    hero = sid[:4]
    tex = [p for p in pkgs if I.classify(p) == "texture" and I.exists(idx, p) and p.lower() not in allow]
    mesh = [p for p in pkgs if I.classify(p) == "mesh" and Path(p).stem.startswith(f"SK_{hero}") and f"/{sid}/" in p
            and p.lower() not in allow]
    if not tex and not mesh:
        return []
    try:
        imports, draws = SH.read_hero(groot, lk["changelist"], hero)
        key = {r["package"].lower(): n for n, r in lk.get("textures", {}).items()}
        users = {key.get(p.lower(), M.game_path(p)): skins for p, skins in SH.users(imports, tex).items()}
        shared = {t: [s for s in skins if s != sid] for t, skins in users.items() if set(skins) - {sid}}
        copies = {lk["materials"][k]["package"].lower() for k in M.load_ops(root)["copies"] if k in lk.get("materials", {})}
        fitted = copies & {p.lower() for p in pkgs}
        slots = {s: SH.counterparts(idx, sid, s) for s in SH.recolours(draws, sid)} if mesh else {}
        unknown = [s for s, d in draws.items() if d is None and s != sid] if mesh else []
        bare = [s for s, c in slots.items() if not c or any(p.lower() not in fitted for p in c)]
        odd = {s: n for s, c in slots.items() if s not in bare and (n := len(SH.body_materials(idx, s)) - len(c))}
    except Exception as e:  # advisory: the mod itself is fine
        return [_r("V-SHARED", "skip", f"other skins not checked: {getattr(e, 'message', e)}", "package")]
    parts, fix = [], []
    if shared:
        rows = [f"{t}: {', '.join(s)}" for t, s in sorted(shared.items())]
        parts.append(f"{len(rows)} replaced texture(s) are used by other skins, which change too: {'; '.join(rows[:8])}"
                     + (f" (+{len(rows) - 8})" if len(rows) > 8 else ""))
        first = sorted(shared)[0]
        own = next((n for n, r in lk.get("textures", {}).items() if r.get("own_copy_of") == first and r.get("own_for") == sid), None)
        if own:  # on how many of the materials that import the original in the game
            path, orig = (M.game_path(lk["textures"][n]["package"]) for n in (own, first))
            on = sum(any(new == path for _, new in pairs) for pairs in M.load_ops(root)["textures"].values())
            every = on >= sum(orig.lower() in refs for refs in imports.get(sid, []))
        if own and every:
            step = f"this skin draws its own copy {own}: edit that one; mrforge tex reset {first} takes the edits off the shared original"
        elif own:
            step = f"mrforge tex own {own} puts this skin's own copy back on every material, then mrforge tex reset {first}"
        elif sid in users[first]:
            step = f"mrforge tex own {first} gives this skin its own copy"
        else:
            step = f"no material of this skin uses {first}: mrforge tex reset {first} leaves it out"
        fix.append(step + "; meant to change them all: list the package under \"allow\" in mrforge.json")
    allowed = f"list {' and '.join(mesh)} under \"allow\" in mrforge.json"
    if unknown:
        parts.append(f"which mesh these skins draw could not be read: {', '.join(unknown)}")
        fix.append(f"look at them in game; when they are right: {allowed}")
    if odd:
        parts.append("recolours fitted to the mesh, except for materials with no counterpart in this skin: "
                     + ", ".join(f"{s} ({n})" for s, n in odd.items()))
        fix.append(f"look at {next(iter(odd))} in game (mrforge mat copy-to {next(iter(odd))} names the materials); when it is right: {allowed}")
    if bare:
        parts.append(f"recolours without a mesh of their own draw this one with their own colour textures: {', '.join(bare)}")
        fix.append((f"mrforge mat copy-to {bare[0]}" if slots[bare[0]] else f"{bare[0]} has no material named like one of {sid}, so "
                    "mat copy-to cannot fit it: look at it in game")
                   + f"; fitted another way or left on purpose: {allowed}")
    return [{**_r("V-SHARED", "warn" if parts else "pass", " | ".join(parts) or "no other skin of the hero uses what this mod "
                  "replaces", "package"), **({"skins": shared, "recolours": bare, "fix": " | ".join(fix)} if parts else {})}]


BULK_NAMES = ("T_", "MI_", "M_", "SK_", "SM_")


def _numbered(uasset: Path) -> set[str]:
    """Names ending in _<number> in a package's name table (zero-terminated text)."""
    return {n.decode() for n in re.findall(rb"([\x20-\x7e]+_\d+)\0", uasset.read_bytes())} if uasset.is_file() else set()


def _schema_rule(root: Path, utoc: Path, idx: dict, pkgs: list[str], groot: Path, changelist: int) -> list[dict]:
    """V-SCHEMA: blueprints and data assets the mod replaces were edited from the bytes the installed game has.

    Their properties are stored by position in the class layout of one game build, and a patch that adds a property to
    a class shifts every later one: a blueprint edited from the old bytes then reads the wrong fields and can crash the
    game, while textures, materials and meshes stay byte-identical. Also V-NAMES: names stored whole (util.fname_split)."""
    pick = [p for p in pkgs if I.exists(idx, p) and not Path(p).name.startswith(BULK_NAMES)]
    if not pick:
        return []
    out = []
    tmp = Path(tempfile.mkdtemp(prefix="mrf-schema-"))
    try:
        paks = layout(groot)["paks_dir"]
        extract_vanilla(paks, tmp / "game", [pattern_for(p) for p in pick])
        differs, absent = [], []
        for p in pick:
            have, now = root / "vanilla" / "raw" / p, tmp / "game" / p
            if not now.is_file():
                differs.append(f"{Path(p).stem} (not in the game)")
            elif not have.is_file():
                absent.append(Path(p).stem)
            else:
                differs += [Path(p).stem + e for e in (".uasset", ".uexp")
                            if now.with_suffix(e).is_file()
                            and (not have.with_suffix(e).is_file()
                                 or have.with_suffix(e).read_bytes() != now.with_suffix(e).read_bytes())]
        st = "fail" if differs else "warn" if absent else "pass"
        detail = "; ".join(
            ([f"the game changed since they were extracted: {differs[:8]}: rebuild them from the installed game"] if differs else [])
            + ([f"no vanilla copy under vanilla/raw to compare: {absent[:8]}"] if absent else []))
        out.append({**_r("V-SCHEMA", st, detail or f"{len(pick)} blueprint/data packages were edited from the installed "
                         "game's bytes", "package"),
                    **({"fix": "mrforge rebase (or extract them again with your own tool), redo or replay the edit, "
                               "mrforge build, mrforge validate"} if differs else {})})
        usmap = require_usmap(changelist)
        extract_vanilla(paks, tmp / "mod", [pattern_for(p) for p in pick], mod=str(utoc))

        def whole_names(job) -> list[str]:
            i, p = job
            known = _numbered(tmp / "game" / p)
            if not _numbered(tmp / "mod" / p) - known:  # reading a package as JSON takes seconds
                return []
            d = tmp / f"json{i}"
            d.mkdir()
            run_tool("uassettool", ["to_json", fwd(tmp / "mod" / p), fwd(usmap), fwd(d)], timeout=600)
            doc = load_json(d / (Path(p).stem + ".json"), None)
            if doc is None:
                raise ForgeError("READBACK_FAILED", f"{p}: no JSON from uassettool to_json", "mrforge doctor")
            return [f"{Path(p).stem}: {n}" for n in full_numbered_names(doc, known)]
        with ThreadPoolExecutor(4) as pool:
            whole = [n for found in pool.map(whole_names, enumerate(pick)) for n in found]
        out.append({**_r("V-NAMES", "fail" if whole else "pass",
                         f"names ending in _<number> stored as whole text, which the game cannot find: {whole[:6]}" if whole
                         else "names ending in _<number> are stored as base and number", "package"),
                    **({"fix": "before uassettool from_json add the name without its trailing _<number> to NameMap, not "
                               "the full string (mrforge knowledge packaging)"} if whole else {})})
    except Exception as e:
        out.append(_r("V-SCHEMA", "fail", f"not checked: {getattr(e, 'message', e)}", "package"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _mesh_rule(root: Path, groot: Path, utoc: Path, receipt: dict, changelist: int) -> dict:
    """V-MESH: every packed mesh parses with the game's mappings; bones, slot names/order and tags equal vanilla;
    the lobby mesh is paired with the in-match mesh."""
    from .uebuild import provided, verify_against_vanilla
    usmap = require_usmap(changelist)
    problems, warns, details = [], [], {}
    pkgs = receipt.get("mesh_packages", receipt.get("staged_packages", []))
    exists = provided(changelist, receipt.get("staged_packages", [])) if pkgs else None
    for pkg in pkgs:
        van = root / "vanilla" / "raw" / pkg
        if not van.is_file():
            problems.append(f"{pkg}: vanilla copy missing (rebuild)")
            continue
        c = verify_against_vanilla(root, groot, utoc, pkg, van, usmap, exists)
        details[pkg] = c
        problems += [f"{Path(pkg).stem}: {p}" for p in c["problems"]]
    present = [pkg for pkg in pkgs if pkg in details]
    if present:
        from .mesh import bind_check, readback_problem
        try:
            for pkg, probs in bind_check(root, utoc, present).items():
                details[pkg]["bind_pose"] = "equal to vanilla" if not probs else probs[:6]
                problems += [f"{Path(pkg).stem}: {readback_problem(p)}" for p in probs[:6]]
        except Exception as e:  # a read-back that cannot run is a failure: an unchecked bind pose deforms in game
            problems.append(f"bind pose not checked: {getattr(e, 'message', e)}")
    if pkgs and not any(p.endswith("_Lobby.uasset") for p in pkgs):
        warns.append("lobby mesh not built: hero select shows the vanilla model")
    st = "fail" if problems else ("warn" if warns else "pass")
    return {**_r("V-MESH", st, "; ".join(problems + warns) or f"{len(pkgs)} meshes match vanilla bones, bind pose, normals, slots and tags; every skeleton/physics reference exists",
                 "package"), "meshes": details}


def _summary(res: list[dict]) -> dict:
    tiers = {}
    for tier in ("static", "build", "package"):
        rs = [r for r in res if r["tier"] == tier]
        tiers[tier] = ("fail" if any(r["status"] == "fail" for r in rs) else "pass") if rs else "not_run"
    tiers["load"] = "not_run"
    tiers["gameplay"] = "not_run"
    return {"tiers": tiers, "rules": res}
