"""mrforge command line.

Every command prints one JSON object: {ok, command, version, data, errors[], warnings[], gaps[]}.
Exit codes: 0 ok, 1 failure, 2 usage, 3 environment (game/tool/mapping missing).
Global options (anywhere on the line): --game <dir>, --project <dir>, --pretty.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

from . import __version__
from .util import ForgeError, UsageError, fname_split, redact


class Out:
    def __init__(self):
        self.warnings: list[str] = []
        self.gaps: list[str] = []
        self.errors: list[dict] = []

    def warn(self, w):
        if isinstance(w, list):
            self.warnings += [str(x) for x in w]
        elif w:
            self.warnings.append(str(w))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        """Usage errors carry the call's usage line; a mistyped command, action or option value names the closest."""
        import difflib
        import re
        usage = re.sub(r"\x1b\[[0-9;]*m", "", self.format_usage())  # Python 3.14 colours usage on a terminal
        usage = " ".join(usage.split()).removeprefix("usage: ").replace("[-h] ", "")
        fix = f"{usage}  (details: {self.prog} --help)"
        nxt = f"{self.prog} --help"
        # Python 3.15 argparse inserts ", maybe you meant 'x'?" before the choices (suggest_on_error by default).
        m = re.search(r"argument ([^:]+): invalid choice: '([^']*)'(?:, maybe you meant '[^']*'\?)? \(choose from (.*)\)",
                      message)
        if m:
            arg, got, choices = m.group(1), m.group(2), re.findall(r"[\w-]+", m.group(3))
            near = difflib.get_close_matches(got, choices, n=1)
            if arg in ("cmd", "action"):  # a subcommand: the suggestion is a call
                message = f"unknown {'command' if arg == 'cmd' else 'action'} {got!r}; valid: {', '.join(choices)}"
                if near:
                    fix = f"did you mean: {self.prog} {near[0]}  (then {self.prog} {near[0]} --help)"
                    nxt = f"{self.prog} {near[0]} --help"
                elif arg == "cmd":
                    nxt = "mrforge capabilities"
            else:  # a value of an option or positional: keep the option in the suggestion
                opt = arg.split("/")[0]
                message = f"{opt}: {got!r} is not one of {', '.join(choices)}"
                if near:
                    fix = f"did you mean: {opt} {near[0]}" if opt.startswith("-") else f"did you mean: {near[0]}"
                    fix += f"  ({usage})"
        e = UsageError(message, fix)
        e.next = nxt
        raise e


GLOBAL = {"--game": True, "--project": True, "--pretty": False}


def split_globals(argv: list[str]) -> tuple[list[str], dict]:
    g = {"game": None, "project": None, "pretty": False}
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        key = a.split("=", 1)[0]
        if key in GLOBAL:
            name = key[2:]
            if GLOBAL[key]:
                if "=" in a:
                    g[name] = a.split("=", 1)[1]
                elif i + 1 < len(argv):
                    g[name] = argv[i + 1]
                    i += 1
                else:
                    raise UsageError(f"{key} needs a value", f"{key} <value> or {key}=<value>")
            else:
                g[name] = True
        else:
            rest.append(a)
        i += 1
    return rest, g


# --- helpers ----------------------------------------------------------------

# Listing commands stay under this many bytes of JSON by default (small models read the whole answer); --full lifts it.
LISTING_CEILING = 8000
_ROWS_BUDGET = 6500  # what the rows may take, leaving room for the envelope, warnings and the counts


def _bound(d: dict, key: str, args, full_cmd: str) -> dict:
    """Cut d[key] (a list) to the rows that fit the listing budget unless --full; say what was cut and how to get it."""
    rows = d.get(key) or []
    if getattr(args, "full", False):
        return d
    size = lambda x: len(json.dumps(x, ensure_ascii=False, default=str).encode("utf-8"))  # noqa: E731
    if size(d) <= _ROWS_BUDGET:
        return d
    fixed = size({k: v for k, v in d.items() if k != key})
    keep, used = [], fixed
    for r in rows:
        n = size(r) + 1
        if used + n > _ROWS_BUDGET:
            break
        keep.append(r)
        used += n
    return {**d, key: keep, "shown": len(keep), "total": len(rows), "truncated": True, "more": full_cmd,
            "next": d.get("next") or full_cmd}

def _game_info(args):
    from .game import find_game, layout, version
    root, src = find_game(args.game)
    return root, layout(root), version(root)


def _project(args) -> Path:
    from .project import find
    return find(args.project)


def _lock(root):
    from .extract import load_lock
    return load_lock(root)


# --- commands ---------------------------------------------------------------

def cmd_version(args, out):
    return {"version": __version__}


def cmd_game(args, out):
    from .game import info
    d = info(args.game)
    if not d["loader"]["present"]:
        out.warn("ASI loader or UTOC signature bypass missing: mods will not load")
    if d["running"]:
        out.warn("the game is running")
    return d


def cmd_setup(args, out):
    from .home import save_config
    from .tools import setup
    if args.game:
        save_config({"game": args.game})
    if args.ue:
        from .ue import build_version
        if build_version(Path(args.ue)) != (5, 3, 2):
            raise UsageError(f"{args.ue} is not an Unreal Engine 5.3.2 folder (Engine/Build/Build.version)",
                             "pass the folder that holds Engine/ of a 5.3.2 install: mrforge setup --ue <folder>")
        save_config({"ue_root": args.ue})
    if args.projects_root:
        save_config({"projects_root": args.projects_root})
    d = setup(args.from_dirs, args.offline, args.force, args.only)
    out.warn(d.pop("warnings", []))
    for e in d["errors"]:
        out.errors.append(e)
    if d["oodle"] and not d["oodle"]["present"]:
        out.warn("Oodle DLL not present yet: the first extraction downloads it (needs network)")
    return d


def cmd_sync(args, out):
    from .sync import sync
    _, _, ver = _game_info(args)
    d = sync(ver["changelist"], offline=args.offline, allow_nearest=args.allow_nearest)
    if not d.get("exact", True):
        out.warn(f"using mapping for build {d.get('build')} instead of {ver['changelist']}: property reads may be wrong")
    if d.get("warning"):
        out.warn(d["warning"])
    return d


def cmd_doctor(args, out):
    from .doctor import run_doctor
    d, _ = run_doctor(args.game)
    for s, checks in d["sections"].items():
        for c in checks:
            if c["status"] == "fail":
                out.errors.append({"code": "DOCTOR_" + c["id"].upper().replace("-", "_"), "section": s,
                                   "message": c["detail"], "fix": c["fix"]})
    for r in d["routes"]:
        if r["status"] != "available":
            out.gaps.append(f"route {r['route']}: {r['status']} (needs {r['needs']})")
    return d


def _walk(p: argparse.ArgumentParser, prefix: str) -> list[dict]:
    out = []
    for action in p._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                full = f"{prefix} {name}".strip()
                kids = _walk(sub, full)
                if kids:
                    out += kids
                else:
                    opts = []
                    for a in sub._actions:
                        if a.dest == "help":
                            continue
                        opts.append({"name": a.option_strings[0] if a.option_strings else a.dest,
                                     "required": bool(a.required) or not a.option_strings, "help": a.help or ""})
                    out.append({"command": full, "help": sub.description or "", "args": opts})
    return out


def cmd_capabilities(args, out):
    from .doctor import route_checks, toolchain_checks
    cmds = _walk(parser(), "")
    routes = None
    if not args.offline:
        try:
            _, tool_state = toolchain_checks()
            routes = {r["route"]: r["status"] for r in route_checks(tool_state, {"usmap": True})}
        except Exception as e:  # capability listing must work on a bare machine
            out.warn(f"route availability unknown: {e}")
    if not args.full:  # brief: one line per command; options with <command> --help or --full
        cmds = [{"command": c["command"], "help": _brief(c["help"])} for c in cmds]
    return {"forge": "MarvelRivals-Forge", "version": __version__, "commands": cmds, "routes": routes,
            "global": ["--game <folder>", "--project <folder>", "--pretty", "--json (accepted; output is always JSON)"],
            "exit_codes": {"0": "ok", "1": "failure", "2": "usage", "3": "environment"},
            "output": "{ok, command, version, data, errors[], warnings[], gaps[]}",
            **({} if args.full else {"next": "mrforge <command> --help for its options, or mrforge capabilities --full"})}


def _brief(text: str, limit: int = 60) -> str:
    """First clause of a help text, at most `limit` characters."""
    import re
    s = re.split(r"[;(]|: ", text or "", maxsplit=1)[0].strip().rstrip(",")
    return s if len(s) <= limit else s[:limit - 3].rstrip() + "..."


def cmd_guide(args, out):
    from .knowledge import routes
    return {"cold_start": ["mrforge doctor", "mrforge setup  (reuses hash-matching copies in the forge's .mrforge/tools, "
                           "else downloads the pinned releases; --from <folder> only to adopt copies kept elsewhere)",
                           "mrforge sync", "mrforge index", "mrforge plan \"<what the user wants>\"",
                           "follow the commands it prints"],
            "routes": [{"id": r["id"], "summary": r["summary"], "release": r.get("release"), "commands": r["commands"]}
                       for r in routes()],
            "rules": ["vanilla comes from the game containers only (never from ~mods)",
                      "look at build/preview/sheet.png before building",
                      "load and gameplay are proven only by someone looking in game: mrforge check-load --confirm"]}


def cmd_knowledge(args, out):
    from .knowledge import doc, docs
    if args.topic:
        return {"topic": args.topic, "text": doc(args.topic)}
    return {"topics": docs(), "hint": "mrforge knowledge <topic>"}


def cmd_facts(args, out):
    from .knowledge import facts
    rows = facts(args.grep)
    if not (args.full or args.grep):  # ids and tiers by default; the statements with --grep or --full
        return {"count": len(rows), "facts": [{"id": f.get("id"), "tier": f.get("tier")} for f in rows],
                "next": "mrforge facts --grep <text> (statements and sources), or mrforge facts --full"}
    return _bound({"count": len(rows), "facts": rows}, "facts", args,
                  f"mrforge facts --full{' --grep ' + args.grep if args.grep else ''}")


def cmd_plan(args, out):
    from .knowledge import plan
    status = None
    if not args.offline:
        try:
            from .doctor import data_checks, route_checks, toolchain_checks
            from .game import find_game, version
            _, ts = toolchain_checks()
            try:  # the mapping for the installed build, not assumed
                _, ds = data_checks({"changelist": version(find_game(args.game)[0])["changelist"]})
            except ForgeError:
                ds = {}
            status = {r["route"]: r["status"] for r in route_checks(ts, ds)}
        except Exception:
            status = None
    d = plan(" ".join(args.request), status)
    if d["route"] in ("physics", "unsupported"):
        out.gaps.append(d["summary"])
    elif d.get("release") not in ("v0.1", None) and d.get("availability") != "available":
        out.gaps.append(f"route {d['route']} ships in {d['release']}; availability: {d.get('availability')}")
    return d


def cmd_hero(args, out):
    from .catalog import find_hero, heroes
    if args.action == "list":
        return {"heroes": heroes()}
    if not args.text:
        raise UsageError("hero find needs text", "mrforge hero find <part of a hero name>, or: mrforge hero list")
    return {"heroes": find_hero(" ".join(args.text))}


def cmd_skin(args, out):
    from .catalog import find_skin, skins_of
    text = " ".join(args.text) if args.text else ""
    if args.action == "list":
        if not text:
            raise UsageError("skin list needs a hero name or id", "mrforge skin list \"Storm\"")
        return {"skins": skins_of(text)}
    if args.action == "find":
        if not text:
            raise UsageError("skin find needs text", "mrforge skin find <hero or skin name>")
        return {"skins": find_skin(text)}
    from .skin import inspect
    if not text:
        raise UsageError("skin inspect needs a skin id or name", "mrforge skin inspect <7-digit skin id>; find one: mrforge skin find <text>")
    d = inspect(text, args.quick, args.game, args.refresh)
    ov = d.get("overridden_by_mods")
    if isinstance(ov, dict) and ov and "skipped" not in ov:
        out.warn(f"{len(ov)} packages of this skin are overridden by deployed mods")
    if d.get("deep", {}).get("shared_from_other_skins"):
        out.warn("materials reference assets of other skin ids: editing those changes other skins too")
    if d.get("deep", {}).get("textures_other_skins_use"):
        out.warn("other skins use some of this skin's textures (textures_other_skins_use): mrforge tex own <texture> gives "
                 "this skin its own copy (not extracted yet: mrforge extract --package <its path>)")
    if d.get("deep", {}).get("draws_mesh_of") not in (None, d["skin"]["skin_id"]):
        out.warn(f"this skin has no body mesh of its own in use: it draws the one of {d['deep']['draws_mesh_of']}")
    if d.get("deep", {}).get("recolours_drawing_this_mesh"):
        out.warn(f"{', '.join(d['deep']['recolours_drawing_this_mesh'])} draw this skin's mesh: a mesh mod shows on them with "
                 "their own textures (mrforge mat copy-to <skin>)")
    return d


def cmd_catalog(args, out):
    from .catalog import sync
    return sync()


def cmd_clean(args, out):
    from .clean import run
    if args.keep < 1:
        raise UsageError("--keep must be 1 or more", "mrforge clean --keep 2")
    d = run(args.apply, args.keep, args.game)
    if d["failed"]:
        out.warn(f"{len(d['failed'])} item(s) could not be removed (in use?): {[f['path'] for f in d['failed'][:5]]}")
    if not args.full:  # largest first, paths relative to the forge home; reasons and every row with --full
        from .home import home
        h = str(home())
        d["items"] = [{"path": i["path"][len(h) + 1:] if i["path"].startswith(h) else i["path"], "kind": i["kind"],
                       "bytes": i["bytes"]} for i in sorted(d["items"], key=lambda i: -i["bytes"])]
    if not args.apply and d["count"]:
        d["next"] = "mrforge clean --apply"
    return _bound(d, "items", args, "mrforge clean --full")


def cmd_index(args, out):
    from .index import build, index_path
    _, lay, ver = _game_info(args)
    idx = build(lay["paks_dir"], ver["changelist"])
    return {"changelist": idx["changelist"], "packages": len(idx["packages"]), "containers": len(idx["containers"]),
            "seconds": idx["seconds"], "stored": str(index_path(ver["changelist"]))}


def cmd_mods(args, out):
    from .mods import scan
    _, lay, _ = _game_info(args)
    mods = scan(lay["mods_dir"], use_cache=not args.refresh)
    bad = [m for m in mods if m.get("flags_bad")]
    if bad:
        out.warn(f"{len(bad)} encrypted/obfuscated/stripped mods (reported by the game since Season 11)")
    total = len(mods)
    if args.grep:
        g = args.grep.lower()
        mods = [m for m in mods if g in m["name"].lower() or g in m["folder"].lower()
                or any(g in p.lower() for p in m.get("packages", []))]
    if not args.full:  # fields first: the full path and flags are in --full
        keep = ("name", "folder", "package_count", "flags_bad", "error") + (("packages",) if args.packages else ())
        mods = [{k: m[k] for k in keep if k in m} for m in mods]
        for m in mods:  # a body pack lists 100+ packages: the first ten, the rest with --full or --grep
            if len(m.get("packages", [])) > 10:
                m["packages"] = m["packages"][:10] + [f"... {len(m['packages']) - 10} more (--full)"]
    elif not args.packages:
        mods = [{k: v for k, v in m.items() if k != "packages"} for m in mods]
    return _bound({"mods_dir": str(lay["mods_dir"]), "count": total, "matched": len(mods), "mods": mods}, "mods", args,
                  "mrforge mods list --full" + (" --packages" if args.packages else "")
                  + (f" --grep {args.grep}" if args.grep else "") + "  (or narrow it: --grep <text>)")


def _project_packages(root: Path) -> list[str]:
    """Every package the project ships or will ship: the last build's staged list plus what the lock and the mesh
    export name now (edits made after the build count too)."""
    from .extract import load_lock
    from .util import load_json
    pk = set(load_json(root / "dist" / "receipt.json", {}).get("staged_packages", []))
    lk = load_lock(root, required=False)
    pk |= {x["package"] for sec in ("textures", "materials", "physics") for x in lk.get(sec, {}).values()}
    pk |= {x["package"] for x in load_json(root / "work" / "mesh" / "export.json", {}).get("meshes", [])}
    return sorted(pk)


def _trim_providers(rows: list[dict], args, keep: int = 5) -> list[dict]:
    """Default listing: the last `keep` providers per package (the predicted-winner end of the order) and a count."""
    if getattr(args, "full", False):
        return rows
    return [{**r, "mods": r["mods"][-keep:], "providers": len(r["mods"])} if len(r["mods"]) > keep else r for r in rows]


def cmd_conflicts(args, out):
    from . import project as P
    from .mods import WINNER_BASIS, conflicts, is_own_deploy, losing, own_path, scan
    _, lay, _ = _game_info(args)
    mods = scan(lay["mods_dir"])
    legacy = [f"{m['folder']}/{m['name']}" for m in mods if m["kind"] == "legacy-pak"]
    if legacy:
        out.warn(f"{len(legacy)} legacy .pak mod(s) list no packages and are not in this scan (sound-bank overlaps: "
                 f"mrforge validate): {legacy[:5]}")
    if args.project or args.mine:
        root = _project(args)
        m = P.manifest(root)
        pk = _project_packages(root)
        if not pk:
            out.warn("the project names no packages yet (nothing extracted or built)")
        from .deploy import deploy_folder, other_copies
        mods = [x for x in mods if not is_own_deploy(x["folder"], m["id"])]
        copies = other_copies(lay["mods_dir"], m["id"])
        if len(copies) > 1:
            out.warn(f"this mod is in ~mods {len(copies)} times: {copies}; only one of them loads")
        mine = own_path(m["id"], m["pak_name"])
        rows = conflicts(mods, pk, mine)
        lost = losing(rows)
        if lost:
            out.warn(f"{len(lost)} package(s) predicted to load from another mod ({WINNER_BASIS}): "
                     f"{[r['package'].rsplit('/', 1)[-1] for r in lost[:5]]}; to see yours, move "
                     f"{sorted({r['predicted_winner'].split('/')[0] for r in lost})[:5]} out of ~mods and relaunch"
                     + (f". Deploying again puts yours in {deploy_folder(m['id'])}, which can change this"
                        if deploy_folder(m["id"]) != mine.split("/")[0] else ""))
        return _bound({"project": str(root), "packages": len(pk), "ours": mine, "conflicts": _trim_providers(rows, args)},
                      "conflicts", args, "mrforge conflicts --mine --full")
    rows = _trim_providers(conflicts(mods), args)
    return _bound({"count": len(rows), "conflicts": rows,
                   "hint": "mrforge conflicts --mine lists only this project's packages"}, "conflicts", args,
                  "mrforge conflicts --full")


def cmd_new(args, out):
    from .catalog import resolve_skin
    from .project import new
    s = resolve_skin(args.skin)
    cl = None
    try:
        _, _, ver = _game_info(args)
        cl = ver["changelist"]
    except ForgeError as e:
        out.warn(f"game not found ({e.code}); game_changelist will be set by mrforge extract")
    kinds = [k.strip() for k in args.kind.split(",") if k.strip()]
    root = new(args.name, s, kinds, cl, args.out, args.description or "")
    first = {"mesh": "mrforge mesh export --lobby", "physics": "mrforge extract --physics",
             "sound": "mrforge extract --sounds"}.get(
        kinds[0] if kinds else "", f"mrforge extract --textures \"T_{s['skin_id']}_*\"")
    return {"project": str(root), "skin": s, "next": f"cd \"{root}\" && {first}"}


def cmd_bump(args, out):
    from .project import bump
    return bump(_project(args), args.part, args.note or "")


def cmd_extract(args, out):
    from .extract import run
    sounds = args.sounds or args.bank
    if not (args.textures or args.materials or args.all or args.package or args.physics or sounds):
        raise UsageError("choose what to extract",
                         "--textures \"<glob>\" and/or --materials, --physics, --sounds, --all, --package <path>")
    root = _project(args)
    d = {}
    if args.textures or args.materials or args.all or args.package or args.physics:
        d = run(root, args.textures, args.materials, args.all, args.package, args.vfx, args.game, args.physics)
        out.warn(d.pop("warnings"))
    if sounds:
        from . import snd as SN
        from .project import manifest
        groot, _, ver = _game_info(args)
        s = SN.extract_banks(root, groot, ver["changelist"], manifest(root)["skin_id"], args.bank)
        out.warn(s.pop("warnings"))
        d["sounds"] = s["banks"]
        d.setdefault("next", "mrforge sound list, then mrforge sound replace <event> <file.wav|mp3|ogg>")
    return d


def cmd_sound(args, out):
    from . import snd as SN
    root = _project(args)
    a = args.action
    if a == "list":
        rows = SN.listing(root, args.event)
        return {"events": rows, "count": len(rows),
                "note": "left/right = primary/secondary fire, e/q/shift/f = abilities, display_* = hero select and MVP"}
    if a == "replace":
        if bool(args.event) == (args.media is not None):
            raise UsageError("give an event name or --media <id>", "mrforge sound list")
        d = SN.replace(root, args.event, Path(args.file), args.media, args.keep_layers, args.gain)
        if d["shared_with"]:
            out.warn(f"these events play the same media and change too: {d['shared_with'][:8]}")
        cut = (d.get("audio") or {}).get("truncated_to_s")
        if cut:
            out.warn(f"the audio is longer than {cut} s and was cut there")
        out.gaps.append("sound is proven only by hearing it in game (mrforge deploy, then check-load --confirm)")
        d["next"] = "mrforge build, then mrforge validate"
        return d
    if a == "reset":
        return {"reset": SN.reset(root, args.target)}
    raise UsageError(f"unknown sound action {a}", "mrforge sound --help")


def cmd_tex(args, out):
    from . import tex as X
    root = _project(args)
    lk = _lock(root)
    a = args.action
    if a == "list":
        return {"textures": X.listing(root, lk)}
    if a == "sheet":
        return X.sheet(root, lk, args.names or None)
    if a == "reset":
        return {"reset": X.reset(root, lk, args.texture)}
    if a == "own":
        from .share import own_texture
        return own_texture(root, args.texture, args.name, args.skin)
    if a == "hue":
        op = {"op": "hue", "shift": args.shift}
    elif a == "tint":
        op = {"op": "tint", "color": list(X.parse_color(args.color)), "strength": args.strength}
    elif a == "levels":
        op = {"op": "levels", "black": args.black, "white": args.white, "gamma": args.gamma}
    elif a == "overlay":
        op = {"op": "overlay", "opacity": args.opacity}
        if args.at:
            try:
                op["at"] = [int(v) for v in args.at.split(",")]
            except ValueError as e:
                raise UsageError("--at takes X,Y", "two whole pixel numbers, for example: --at 120,340") from e
    elif a == "replace":
        op = {"op": "replace", "keep_size": args.keep_size}
    else:
        raise UsageError(f"unknown tex action {a}", "mrforge tex --help")
    d = X.add_op(root, lk, args.texture, op, getattr(args, "force", False), getattr(args, "mask", None),
                 getattr(args, "image", None))
    out.warn(d.pop("warnings"))
    if a == "replace" and not args.keep_size:
        out.gaps.append("replace resizes to the size the game package declares (tex list: size); other sizes are "
                        "unverified in game (assumption A5)")
    elif a == "replace":
        out.gaps.append("--keep-size: a size other than the game's (tex list: size) builds and validates with a V-TEX "
                        "warning; unverified in game (assumption A5)")
    d["next"] = "mrforge tex sheet, look at build/preview/sheet.png, then mrforge build"
    return d


def cmd_mat(args, out):
    from . import mat as M
    root = _project(args)
    lk = _lock(root)
    if args.action == "list":
        keys = M.resolve_keys(lk, args.material) if args.material else sorted(lk["materials"])
        every = M.load_ops(root)
        ops, added, res = every["materials"], every["added"], []
        docs: dict = {}  # each material JSON loaded once for every sibling lookup
        for k in keys:
            try:
                d = docs.get(k) or M.base_json(root, lk, k)
                M.params(d)
            except M.ForgeError as e:  # one broken material must not hide the others
                out.warn(f"{k}: {e.message}. {e.fix}")
                res.append({"material": k, "error": e.message})
                continue
            docs[k] = d
            can = M.addable(d, M.siblings(root, lk, k, d, docs))
            res.append({"material": k, "parent": M.parent(d), "params": M.params(d), "edits": ops.get(k, {}),
                        "added": added.get(k, {}),
                        **({"copy_of": every["copies"][k]} if k in every["copies"] else {}),
                        **({"own_textures": [new.rsplit("/", 1)[1] for _, new in every["textures"][k]]}
                           if every["textures"].get(k) else {}),
                        "addable": [{"name": n, "type": s["type"], "from": s["from"]} for n, s in can.items()
                                    if n not in added.get(k, {})]})
        out.gaps.append("addable = parameters sibling instances of the same parent override (their ExpressionGUID is "
                        "reused); other parent parameters can be added with --add and a zero GUID")
        return {"materials": res}
    if args.action == "set":
        names = None
        if args.add:
            names = M.parent_names_from_game(root, lk.get("changelist"), args.game)
        done, warns = M.record(root, lk, args.material, args.param, args.value, args.add, names)
        out.warn(warns)
        if any(x.get("added") for x in done):
            out.gaps.append("an added override reads back from the built asset (validate V-MAT); its effect in game is "
                            "proven only by a look in game")
        return {"set": done, "next": "mrforge build, then mrforge validate"}
    if args.action == "reset":
        return {"reset": M.reset(root, lk, args.material)}
    if args.action == "copy-to":
        from .share import copy_materials
        d = copy_materials(root, args.skin, args.game)
        out.warn(d.pop("warnings"))
        return d
    raise UsageError("unknown mat action", "mrforge mat --help")


def _new_lobby(root, lk, out, game_arg=None, match: bool = False) -> str:
    """Register the skin's missing post-process blueprint (phys springs --new-lobby, or --new-match for the in-match
    mesh); returns its key."""
    from . import index as I
    from . import phys as PH
    from . import project as P
    from .extract import load_lock, lock_path
    from .game import find_game, version
    from .uepost import mesh_for
    from .util import save_json
    m = P.manifest(root)
    key = PH.match_key(m) if match else PH.lobby_key(m)
    flag, where = ("--new-match", "in-match") if match else ("--new-lobby", "lobby")
    have = lk.get("physics", {}).get(key)
    if have and not have.get("new"):
        raise UsageError(f"{key} is a vanilla asset of this skin (extracted): drop {flag}",
                         f"run the same phys springs call without {flag}")
    groot, _ = find_game(game_arg)
    cl = version(groot)["changelist"]
    idx = I.load(cl)
    rec = PH.new_lobby_record(m, key)
    if I.exists(idx, rec["package"]):
        raise UsageError(f"the game has {key}: use the vanilla one", "mrforge extract --physics, then phys springs")
    lobby_mesh = mesh_for(key, m)
    if not I.exists(idx, lobby_mesh):
        raise ForgeError("NO_LOBBY_MESH" if not match else "NO_MATCH_MESH", f"{lobby_mesh} is not in build {cl}",
                         "mrforge skin inspect <id> lists the meshes")
    lk2 = load_lock(root, required=False)
    lk2.setdefault("changelist", cl)
    lk2["physics"][key] = rec
    save_json(lock_path(root), lk2)
    lk.setdefault("physics", {})[key] = rec
    changed = False
    for field in ("adds", "allow"):
        if rec["package"] not in m.setdefault(field, []):
            m[field].append(rec["package"])
            changed = True
    if "mesh" not in m.get("kinds", []):
        m.setdefault("kinds", []).append("mesh")
        changed = True
    if changed:
        P.save_manifest(root, m)
    if not (root / "work" / "mesh" / (Path(lobby_mesh).stem + ".blend")).is_file():
        exp = "mrforge mesh export --lobby" if not match else f"mrforge mesh export --mesh {Path(lobby_mesh).stem}"
        out.warn(f"the {where} mesh must be rebuilt to use {key}: {exp}, then mrforge mesh blend "
                 "(the build cooks it even when unedited)")
    return key


def cmd_phys(args, out):
    from . import phys as PH
    from . import project as P
    from .extract import load_lock
    from .util import load_json, save_json
    a = args.action
    if a == "presets":  # static data: no project needed
        return {"chain_presets": PH.PRESETS, "chain_params": sorted(PH.PARAMS), "spring_presets": PH.SPRING_PRESETS,
                "outliers": {"Radius_over": PH.OUTLIER_RADIUS, "Stiffness_under": PH.OUTLIER_STIFFNESS}}
    root = _project(args)
    lk = load_lock(root, required=not (a == "springs" and (args.new_lobby or args.new_match)))
    if a == "list":
        import fnmatch
        res = []
        for k in PH.resolve_keys(lk, args.asset) if args.asset else sorted(lk.get("physics", {})):
            if lk["physics"][k].get("new"):
                res.append({"asset": k, "new": True, "package": lk["physics"][k]["package"],
                            "edits": PH.load_ops(root)["assets"].get(k, [])})
                continue
            info = PH.listing(PH.apply(root, lk, k))
            if args.bone:
                info["chains"] = [c for c in info["chains"] if any(fnmatch.fnmatchcase(r, args.bone) for r in c["roots"])]
            res.append({"asset": k, **info, "edits": PH.load_ops(root)["assets"].get(k, [])})
        if not res:
            raise ForgeError("PHYSICS_NOT_EXTRACTED", "no physics asset extracted", "mrforge extract --physics")
        out.gaps.append("chains and limits are the game's asset with the recorded edits applied: what the next build writes, not "
                        "read from a built mod (validate V-PHYS reads that back)")
        return {"assets": res}
    if a == "limits":
        return _phys_limits(args, out, root, lk)
    if a == "reset":
        ops = PH.load_ops(root)
        keys = PH.resolve_keys(lk, args.asset) if args.asset else sorted(ops["assets"])
        for k in keys:
            ops["assets"].pop(k, None)
        save_json(PH.ops_path(root), ops)
        return {"reset": keys}
    if a == "add-chain":
        params = PH.parse_params(args.param, args.preset)
        out.warn(PH.outlier_warnings(params, added=True))
        from .mesh import skeleton_names
        from .uepost import mesh_for
        rig = skeleton_names(root, mesh_for("Post_Physics", P.manifest(root)), args.game) if args.region else None
        roots = PH.region_bones(args.region, args.root, PH.CHAIN_REGIONS, rig)
        _warn_no_chains(out, lk, args.asset)
        done = []
        for bone in roots:
            op = {"op": "add_chain", "root": bone, "params": params}
            if args.host:
                op["host"] = args.host
            done += PH.record(root, lk, args.asset, op)
        names = set()
        for k in {x["asset"] for x in done}:
            names |= set(load_json(root / lk["physics"][k]["vanilla_json"]).get("NameMap", []))
        # Region bones are the body rig's known soft-tissue joints; vanilla in-match assets rarely name them yet.
        known = {x for r in args.region or [] for alt in PH.REGION_RIGS.get(r, []) for x in alt["chain"]}
        # a bone like Tail_3 is in the name map as Tail
        unknown = [b for b in roots if b not in names and fname_split(b)[0] not in names and b not in known]
        if unknown:
            out.warn(f"{unknown} not referenced by the vanilla asset: check the exact bone name (mrforge mesh blend + "
                     "Blender, or FModel); a wrong name simulates nothing")
        out.gaps.append("physics runs in game only: jiggle is proven by an in-game look (check-load --confirm)")
        return {"added": done, "roots": roots, "next": "mrforge build, then mrforge validate"}
    if a == "springs":
        params = PH.spring_params(args.preset, args.stiffness, args.damping, args.max_displacement, args.rotate)
        asset = args.asset
        if args.new_lobby and args.new_match:
            raise UsageError("--new-lobby and --new-match register different blueprints", "run phys springs once per flag")
        if args.new_lobby or args.new_match:
            asset = _new_lobby(root, lk, out, args.game, match=args.new_match)
            if not (args.region or args.bone):
                return {"registered": asset, "package": lk["physics"][asset]["package"],
                        "next": "mrforge phys springs --region ... (or --bone ...), then mrforge build"}
        from .mesh import skeleton_names
        from .uepost import mesh_for
        rig = (skeleton_names(root, mesh_for(asset or "Post_Lobby_Physics", P.manifest(root)), args.game)
               if args.region else None)
        bones = PH.region_bones(args.region, args.bone, None, rig)
        done = PH.record(root, lk, asset, {"op": "springs", "bones": bones, "params": params})
        out.gaps.append("springs are built in Unreal 5.3.2 at mrforge build (needs VS 2022 MSVC v143); the result is "
                        "proven only by an in-game look")
        return {"added": done, "note": "the asset is rebuilt from its vanilla graph plus these springs at build time",
                "next": "mrforge build, then mrforge validate"}
    if a == "set":
        if not (args.bone or args.node):
            raise UsageError("choose chains with --bone <glob> and/or --node <name>", "mrforge phys list shows them")
        value = args.value
        if args.param in PH.BOOL_PARAMS:
            value = str(value).lower() in ("1", "true", "yes", "on")
        else:
            try:
                value = float(value)
            except ValueError as e:
                raise UsageError(f"{value!r} is not a number", f"{args.param} takes a number, for example 0.5") from e
        op = {"op": "set", "param": args.param, "value": value}
        for k in ("bone", "node", "chain"):
            if getattr(args, k) is not None:
                op[k] = getattr(args, k)
        _warn_no_chains(out, lk, args.asset)
        out.warn(PH.outlier_warnings({args.param: value}, added=False))
        return {"set": PH.record(root, lk, args.asset, op), "next": "mrforge build"}
    raise UsageError(f"unknown phys action {a}", "mrforge phys --help")


def _chainless(lk, key) -> bool:
    rec = lk.get("physics", {}).get(key, {})
    return bool(rec.get("new")) or not rec.get("chains")


def _warn_no_chains(out, lk, asset) -> list[str]:
    """Warn for every named asset without KawaiiPhysics chains (a chain or collider edit does nothing there)."""
    from . import phys as PH
    if not asset:
        return []
    bad = [k for k in PH.resolve_keys(lk, asset) if _chainless(lk, k)]
    for k in bad:
        out.warn(f"{k} has no KawaiiPhysics chains: its cloth follows the animation, so chain and collider edits do "
                 "nothing there (mrforge phys list; lobby: shape cloth in the mesh, jiggle with phys springs)")
    return bad


def _phys_limits(args, out, root, lk):
    """phys limits: list collision limits, or scale the capsule/sphere radii driven by bones (a replayed op)."""
    import math
    from . import phys as PH
    example = "e.g. mrforge phys limits --bone thigh_l --scale 1.38  (or --region thighs --scale 1.38)"
    if args.scale is None:
        res = []
        for k in PH.resolve_keys(lk, args.asset) if args.asset else sorted(lk.get("physics", {})):
            if lk["physics"][k].get("new"):
                res.append({"asset": k, "new": True, "chains": 0, "note": "new post-process blueprint: springs only, no limits"})
                continue
            d = PH.apply(root, lk, k)
            info = PH.listing(d)
            bones = _limit_bones(PH, args, d, k, required=False)
            lim = PH.limits_listing(d, bones if (args.bone or args.region) else None)
            res.append({"asset": k, "chains": len(info["chains"]), "simulation": info["simulation"], **lim,
                        "edits": [o for o in PH.load_ops(root)["assets"].get(k, []) if o["op"] == "limits"]})
        if not res:
            raise ForgeError("PHYSICS_NOT_EXTRACTED", "no physics asset extracted", "mrforge extract --physics")
        return {"assets": res, "next": "scale: mrforge phys limits --bone <driving bone> --scale <factor>"}
    try:
        scale = float(args.scale)
    except ValueError:
        scale = math.nan
    if not math.isfinite(scale) or scale <= 0:
        raise UsageError(f"--scale {args.scale!r}: needs a finite number above 0 (1.0 = vanilla)", example)
    if not (args.bone or args.region):
        raise UsageError("--scale needs the driving bone(s): --bone <name> and/or --region thighs|butt|chest", example)
    skipped = _warn_no_chains(out, lk, args.asset)
    if not args.asset:  # the default skips chainless assets: say so, that is where hero-select clipping lives
        skipped = [k for k in sorted(lk.get("physics", {})) if _chainless(lk, k)]
        if skipped:
            out.warn(f"skipped {', '.join(skipped)}: no KawaiiPhysics chains, so no collision limits act there (lobby / "
                     "hero-select cloth follows the animation: fix clipping in the mesh)")
    keys = [k for k in PH.resolve_keys(lk, args.asset) if k not in skipped]
    done = []
    from .util import sha256_file
    for k in keys:
        rec = lk["physics"][k]
        w = root / rec["work_json"]
        if w.is_file() and rec.get("json_sha256") and sha256_file(w) != rec["json_sha256"]:
            out.warn(f"{rec['work_json']} differs from vanilla (hand-edited): the scale applies on top of its radii")
        d = PH.apply(root, lk, k)
        for bone in _limit_bones(PH, args, d, k, required=True):
            op = {"op": "limits", "bone": bone, "scale": scale}
            if args.chain:
                op["chain"] = args.chain
            if args.node:
                op["node"] = args.node
            done += PH.record(root, lk, k, op)
    if done:
        out.gaps.append("collider size runs in game only: whether cloth clears the body is proven by an in-game look")
    return {"scaled": done, "skipped": skipped, "next": "mrforge build, then mrforge validate (V-PHYS reads the radii back)"
            if done else "nothing recorded: pick an asset with chains (mrforge phys list)"}


def _limit_bones(PH, args, d, key, required: bool) -> list[str]:
    """--region (LIMIT_REGIONS, only bones that drive limits in this asset) plus --bone, in order."""
    have = set(PH.limits_listing(d)["driving_bones"])
    out = []
    for r in args.region or []:
        if r not in PH.LIMIT_REGIONS:
            raise UsageError(f"unknown region {r!r}", f"one of: {', '.join(PH.LIMIT_REGIONS)}, or --bone <driving bone>")
        hit = [b for b in PH.LIMIT_REGIONS[r] if b in have]
        if not hit and required:
            raise ForgeError("REGION_NO_LIMITS", f"{key}: no limit is driven by the {r} bones "
                             f"({', '.join(PH.LIMIT_REGIONS[r])})",
                             f"name the bone with --bone; driving bones with limits here: {', '.join(sorted(have)) or 'none'}")
        out += hit
    out += args.bone or []
    return list(dict.fromkeys(out))


def cmd_mesh(args, out):
    from . import mesh as X
    root = _project(args)
    a = args.action
    if a == "export":
        if args.from_mod and args.lobby:
            raise UsageError("--lobby does not apply with --from-mod", "--from-mod exports every mesh the mod ships "
                             "for this hero; drop --lobby")
        if args.from_mod and args.mesh:
            raise UsageError("--mesh does not apply with --from-mod", "--from-mod exports every mesh the mod ships "
                             "for this hero; drop --mesh")
        d = (X.export_donor(root, args.from_mod, args.game) if args.from_mod
             else X.export(root, args.lobby, args.game, args.mesh))
        if args.from_mod:
            out.warn([f"not exported: {u['container']}{' ' + u['package'] if u.get('package') else ''}: {u['reason']}"
                      for u in d["unreadable"]])
    elif a == "blend":
        d = X.blend(root, args.force)
    elif a == "fbx":
        d = X.fbx(root)
    elif a == "inflate":
        from . import phys as PH
        rig = X.blend_bone_names(root) if args.region else None
        d = X.inflate(root, PH.region_bones(args.region, args.bone, PH.CHAIN_REGIONS, rig), args.factor, args.mesh,
                      not args.no_children)
    elif a == "preview":
        d = X.preview(root, args.focus, args.center, args.size, args.pose, args.jiggle, args.only, args.hide, args.views,
                      args.res, args.tex, not args.flat)
        out.gaps.append("preview poses through the armature only: corrective shape keys the game drives are not applied")
    elif a == "build":
        from .uebuild import build
        d = build(root, args.game)
        out.warn(d.pop("warnings"))
        d["next"] = "mrforge validate"
        _mesh_errors(out, d["mesh_checks"])
        out.gaps.append("load tier: mesh mods must be looked at in game (lobby and a match) before they count as working")
        return d
    elif a == "check":
        d, ok = X.check(root)
        for c in d["checks"]:
            for prob in c["problems"]:
                out.errors.append({"code": "MESH_CHECK", "message": f"{c['mesh']}: {prob}",
                                   "fix": "restore bone names/hierarchy and material slot names/order to vanilla"})
            for prob in c.get("seam_problems", []):
                out.errors.append({"code": "MESH_SEAM", "message": f"{c['mesh']}: {prob}", "fix": X.SEAM_FIX})
            out.warn([f"{c['mesh']}: {w}" for w in c.get("seam_warnings", [])])
    else:
        raise UsageError(f"unknown mesh action {a}", "mrforge mesh --help")
    return d


V_MESH_FIX = ("keep the vanilla skeleton (no moved or scaled bones, root scale 1), material slot names/order and tags; "
              "mrforge mesh check names each difference before the cook; mrforge knowledge mesh-route")


def _mesh_errors(out, checks: dict) -> None:
    """Mesh read-back problems from a build, one V-MESH error each, all with the same fix."""
    for pkg, c in checks.items():
        for prob in c["problems"]:
            out.errors.append({"code": "V-MESH", "message": f"{pkg}: {prob}", "fix": V_MESH_FIX})


def cmd_build(args, out):
    from .build import run
    d = run(_project(args), args.game, mesh_check=not args.no_mesh_check)
    out.warn(d.pop("warnings"))
    _mesh_errors(out, d["mesh_checks"])
    if "mesh" in d["routes"] or "physics" in d["routes"]:
        out.gaps.append("load tier: mesh and physics edits must be looked at in game before they count as working")
    d["next"] = "mrforge validate"
    return d


def cmd_rebase(args, out):
    from .rebase import rebase
    d = rebase(_project(args), args.game)
    out.warn(d.pop("warnings", []))
    return d


RULE_FIX = {"V-STALE": "mrforge rebase (moves the project to the installed game build), then mrforge build"}


def cmd_validate(args, out):
    from .validate import run
    d, ok = run(_project(args), args.game, not args.quick)
    for r in d["rules"]:
        if r["status"] == "fail":
            fix = r.get("fix") or RULE_FIX.get(r["rule"])
            out.errors.append({"code": r["rule"], "message": r["detail"], **({"fix": fix} if fix else {})})
        elif r["status"] == "warn":
            out.warn(f"{r['rule']}: {r['detail']}")
    out.gaps.append("load and gameplay tiers need an in-game check (mrforge deploy, then mrforge check-load --confirm)")
    return d


def cmd_package(args, out):
    from .package import run
    return run(_project(args), args.accept_failed)


def cmd_variant(args, out):
    from .variant import run
    d = run(_project(args), args.default, args.option or [], args.description, args.accept_failed)
    out.warn(d.pop("warnings", []))
    out.gaps.append("load tier: each option triple must be looked at in game (swap in options/<name>/, then mrforge check-load --confirm)")
    return d


def cmd_deploy(args, out):
    from . import deploy as D
    if args.status:
        return D.status()
    d = D.deploy(_project(args), args.prefix, args.game, accept_failed=args.accept_failed)
    out.warn(d.pop("warnings"))
    out.gaps.append("load tier: start the game and look at the skin, then mrforge check-load --confirm \"<what you saw>\"")
    return d


def cmd_undeploy(args, out):
    from . import deploy as D
    mod_id = args.id
    if not mod_id:
        from .project import manifest
        mod_id = manifest(_project(args))["id"]
    d = D.undeploy(mod_id)
    for k in d["kept"]:
        out.warn(f"kept {k['path']}: {k['reason']}")
    return d


def cmd_selftest(args, out):
    from .selftest import mesh, physics, sound, texture
    if args.route == "mesh":
        d, ok = mesh(args.skin, args.keep, args.game, args.lobby)
    elif args.route == "physics":
        d, ok = physics(args.skin, args.keep, args.game)
    elif args.route == "sound":
        d, ok = sound(args.skin, args.event, args.keep, args.game)
    else:
        d, ok = texture(args.skin, args.texture, args.keep, args.game)
    for r in d.get("rules", []):
        if r["status"] == "warn":
            out.warn(f"{r['rule']}: {r['detail']}")
    if not ok:
        for s in d["steps"]:
            if not s.get("ok"):
                out.errors.append({"code": s.get("code", "SELFTEST_STEP_FAILED"), "message": s.get("message", s["step"]),
                                   "fix": s.get("fix") or "rerun with --keep and inspect the kept project; "
                                                          "mrforge doctor names a missing tool or mapping"})
    out.gaps.append("selftest never deploys: load/gameplay not_run")
    return d


def cmd_checkload(args, out):
    from .checkload import run
    root = None
    try:
        root = _project(args)
    except ForgeError:
        if args.confirm:
            raise
    d = run(args.id, root, args.game, args.confirm, args.tier)
    out.warn(d.pop("warnings", []))
    if not args.confirm:
        out.gaps.append("load/gameplay are recorded only from your observation: mrforge check-load --confirm \"<note>\"")
    return d


ACCEPT_HELP = ("take a build whose own mesh read-back failed (BUILD_REJECTED) after you looked into it; "
               "deploy keeps the reason in its receipt")


# --- parser -----------------------------------------------------------------

def parser() -> argparse.ArgumentParser:
    p = Parser(prog="mrforge", description="MarvelRivals-Forge: make Marvel Rivals skin mods")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)

    def add(name, fn, help_):
        sp = sub.add_parser(name, description=help_, help=help_)
        sp.set_defaults(fn=fn, cmdname=name)
        return sp

    add("version", cmd_version, "print the forge version")
    add("game", cmd_game, "find the installed game; build, loader, mod manager")
    s = add("setup", cmd_setup, "fetch or adopt the pinned tools into .mrforge/tools")
    s.add_argument("--from", dest="from_dirs", action="append", help="extra folder with existing tool copies (matched by hash); not needed for the forge's own .mrforge/tools")
    s.add_argument("--offline", action="store_true", help="never download")
    s.add_argument("--force", action="store_true", help="re-resolve even when installed")
    s.add_argument("--only", action="append", help="limit to one tool name (repeatable)")
    s.add_argument("--ue", help="Unreal Engine 5.3.2 folder to remember")
    s.add_argument("--projects-root", help="where mrforge new creates projects")
    s = add("sync", cmd_sync, "download the mapping (.usmap) for the installed build and the AES key")
    s.add_argument("--offline", action="store_true", help="use the cache only")
    s.add_argument("--allow-nearest", action="store_true", help="accept the nearest lower build's mapping")
    add("doctor", cmd_doctor, "check payload, tools, game, data and routes")
    s = add("clean", cmd_clean, "report (or --apply: remove) forge caches of old game builds, files of exited "
                                "processes and tool versions the lock no longer pins")
    s.add_argument("--apply", action="store_true", help="remove what the report lists (default: report only)")
    s.add_argument("--keep", type=int, default=2, help="newest game builds whose caches stay (default 2; the "
                                                       "installed build always stays)")
    s.add_argument("--full", action="store_true", help="every item with its full path and reason")
    s = add("capabilities", cmd_capabilities, "all commands (generated from the parser) and route availability; "
                                              "brief by default, --full adds every option")
    s.add_argument("--offline", action="store_true", help="skip tool probes")
    s.add_argument("--full", action="store_true", help="every command with its options (large)")
    add("guide", cmd_guide, "cold-start runbook and routes")
    s = add("knowledge", cmd_knowledge, "list or read knowledge docs")
    s.add_argument("topic", nargs="?", help="doc name")
    s = add("facts", cmd_facts, "verified facts with tier and source; ids by default, statements with --grep or --full")
    s.add_argument("--grep", help="filter text")
    s.add_argument("--full", action="store_true", help="every fact with its statement and source")
    s = add("plan", cmd_plan, "route a request to exact commands")
    s.add_argument("request", nargs="+", help="what the mod should do")
    s.add_argument("--offline", action="store_true", help="skip availability probes")

    s = add("hero", cmd_hero, "hero names and ids")
    s.add_argument("action", choices=["list", "find"])
    s.add_argument("text", nargs="*")
    s = add("skin", cmd_skin, "skin names, ids and contents")
    s.add_argument("action", choices=["list", "find", "inspect"])
    s.add_argument("text", nargs="*")
    s.add_argument("--quick", action="store_true", help="inspect: index only, no extraction")
    s.add_argument("--refresh", action="store_true", help="inspect: re-run instead of using the cached deep result")
    s = add("catalog", cmd_catalog, "refresh the skin name table from upstream into an override layer")
    s.add_argument("action", choices=["sync"])
    add("index", cmd_index, "build the vanilla package index for the installed build")
    s = add("mods", cmd_mods, "installed mods with flags (read-only); bounded by default, --full for every field and row")
    s.add_argument("action", choices=["list"])
    s.add_argument("--packages", action="store_true", help="include package lists")
    s.add_argument("--grep", help="only mods whose name, folder or one of whose packages contains this text")
    s.add_argument("--refresh", action="store_true", help="re-scan instead of using the scan cache")
    s.add_argument("--full", action="store_true", help="every mod with its path and flags (large)")
    s = add("conflicts", cmd_conflicts, "packages provided by more than one mod (or by deployed mods and this project), "
                                        "with the predicted load-order winner (rule measured from Project Galacta's mount list)")
    s.add_argument("--mine", action="store_true", help="compare the current project with deployed mods")
    s.add_argument("--full", action="store_true", help="every overlapping package (the global scan can be large)")

    s = add("new", cmd_new, "create a mod project")
    s.add_argument("name")
    s.add_argument("--skin", required=True, help="7-digit skin id or skin name")
    s.add_argument("--kind", default="texture", help="any of texture,material,mesh,physics,sound (comma-separated)")
    s.add_argument("--out", help="project folder (default <projects root>/<slug>)")
    s.add_argument("--description", help="text for README.txt in the package")
    s = add("bump", cmd_bump, "bump the project version and add a changelog entry")
    s.add_argument("part", nargs="?", default="patch", choices=["major", "minor", "patch"])
    s.add_argument("--note", help="changelog line")
    s = add("extract", cmd_extract, "extract vanilla textures/materials/physics assets of the project's skin")
    s.add_argument("--textures", action="append", help="glob over texture names, e.g. \"T_*_Body_*\" (repeatable)")
    s.add_argument("--materials", action="store_true", help="all material instances of the skin")
    s.add_argument("--all", action="store_true", help="all textures and materials of the skin")
    s.add_argument("--package", action="append", help="any vanilla package path, e.g. a shared texture (repeatable)")
    s.add_argument("--vfx", action="store_true", help="include VFX folders")
    s.add_argument("--physics", action="store_true",
                   help="the skin's post-process AnimBlueprints (Post_<skin>_Physics and _Lobby_Physics)")
    s.add_argument("--sounds", action="store_true",
                   help="the skin's sound banks (bnk_sfx_<skin>, bnk_display_<skin>) with their events")
    s.add_argument("--bank", action="append", help="another sound bank by name, e.g. bnk_vo_1061001 (repeatable)")

    s = add("tex", cmd_tex, "texture edits (recorded ops, re-applied on build)")
    ts = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    ts.add_parser("list", description="extracted textures and their state")
    t = ts.add_parser("sheet", description="vanilla|edited comparison image in build/preview/sheet.png")
    t.add_argument("names", nargs="*")
    t = ts.add_parser("reset", description="drop ops and restore vanilla")
    t.add_argument("texture")

    def tex_common(t, colour=True):
        t.add_argument("texture", help="texture name or glob")
        t.add_argument("--mask", help="grayscale PNG: white = apply, black = keep vanilla")
        if colour:
            t.add_argument("--force", action="store_true", help="allow colour ops on normal maps")

    t = ts.add_parser("hue", description="rotate hue")
    tex_common(t)
    t.add_argument("--shift", type=float, required=True, help="degrees")
    t = ts.add_parser("tint", description="blend toward a colour (keeps shading)")
    tex_common(t)
    t.add_argument("--color", required=True, help="#rrggbb or r,g,b")
    t.add_argument("--strength", type=float, default=0.6, help="0..1")
    t = ts.add_parser("levels", description="black/white point and gamma")
    tex_common(t)
    t.add_argument("--black", type=int, default=0)
    t.add_argument("--white", type=int, default=255)
    t.add_argument("--gamma", type=float, default=1.0)
    t = ts.add_parser("overlay", description="composite a PNG (logo, decal, pattern) over the texture")
    tex_common(t, colour=False)
    t.add_argument("image", help="PNG with alpha")
    t.add_argument("--opacity", type=float, default=1.0)
    t.add_argument("--at", help="X,Y to place at native size (default: stretch to the texture)")
    t = ts.add_parser("replace", description="use your own PNG (captures hand paint)")
    tex_common(t, colour=False)
    t.add_argument("image", help="PNG")
    t.add_argument("--keep-size", action="store_true",
                   help="keep the image's own size (default: resize to the size the game package declares, tex list)")
    t = ts.add_parser("own", description="give this skin its own copy of a texture, so other skins that use it stay as "
                                         "they are; edits made so far move to the copy")
    t.add_argument("texture")
    t.add_argument("--name", help="name of the copy, e.g. T_MyMod_Body_D (default: made from the mod and texture name)")
    t.add_argument("--skin", help="for a recolour skin prepared with mat copy-to: only its materials use the copy")
    for name, sp in ts.choices.items():
        sp.set_defaults(fn=cmd_tex, cmdname=f"tex {name}")

    s = add("mat", cmd_mat, "material instance parameters")
    ms = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    t = ms.add_parser("list", description="parameters each extracted material overrides, and the ones it can add (--add)")
    t.add_argument("material", nargs="?")
    t = ms.add_parser("set", description="set a scalar or vector parameter (applies to game and Lobby copies with a bare name)")
    t.add_argument("material")
    t.add_argument("param")
    t.add_argument("value")
    t.add_argument("--add", action="store_true",
                   help="append the override when the instance does not have it yet (mat list: addable; identity from a "
                        "sibling instance of the same parent, else a zero ExpressionGUID)")
    t = ms.add_parser("reset", description="drop edits for a material (values, own textures, copy-to)")
    t.add_argument("material")
    t = ms.add_parser("copy-to", description="make another skin's materials copies of this skin's (a recolour without a mesh "
                                             "of its own draws the mesh this mod replaces)")
    t.add_argument("skin", help="7-digit skin id; mrforge skin inspect lists the skins without a mesh")
    for name, sp in ms.choices.items():
        sp.set_defaults(fn=cmd_mat, cmdname=f"mat {name}")

    s = add("sound", cmd_sound, "sound route: replace the skin's sounds with your own audio (no Wwise needed)")
    ss = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    t = ss.add_parser("list", description="events of the extracted banks with their media (variations, layers)")
    t.add_argument("event", nargs="?", help="glob over event names, e.g. \"*left*\"")
    t = ss.add_parser("replace", description="replace an event's sound (every variation) with any audio file ffmpeg reads")
    t.add_argument("event", nargs="?", help="event name from sound list, e.g. sfx_1061303_left_release2_play")
    t.add_argument("file", help="audio file (.wav, .mp3, .ogg, .flac, ...), cut at 30 s")
    t.add_argument("--media", type=int, help="replace one media id instead of an event")
    t.add_argument("--keep-layers", action="store_true",
                   help="keep the event's other layers (default: they get 10 ms of silence so your sound plays once)")
    t.add_argument("--gain", type=float, default=0.0, help="volume change in dB")
    t = ss.add_parser("reset", description="drop sound replacements")
    t.add_argument("target", nargs="?", help="event name or media id (default: all)")
    for name, sp in ss.choices.items():
        sp.set_defaults(fn=cmd_sound, cmdname=f"sound {name}")

    s = add("phys", cmd_phys, "physics route: KawaiiPhysics chains (jiggle, hair, cloth) in the skin's post-process AnimBlueprint")
    ps = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    t = ps.add_parser("list", description="per asset: chains, springs and other nodes (summary, simulation), then chains "
                                          "per KawaiiPhysics node (evaluation order), roots and parameters")
    t.add_argument("asset", nargs="?", help="Post_<skin>_Physics (default: every extracted asset)")
    t.add_argument("--bone", help="only chains whose root matches this glob")
    ps.add_parser("presets", description="parameter presets for add-chain (jiggle, bouncy, firm)")
    t = ps.add_parser("add-chain", description="simulate a bone chain that has no physics yet (e.g. chest or butt jiggle)")
    t.add_argument("--region", action="append",
                   help="body region: chest, butt, thighs (repeatable; expands to the soft-tissue chain roots)")
    t.add_argument("--root", action="append", help="root bone; its children swing (repeatable)")
    t.add_argument("--preset", choices=["jiggle", "bouncy", "firm"], default="jiggle")
    t.add_argument("--param", action="append", help="Param=value override, e.g. Damping=0.2 (repeatable)")
    t.add_argument("--host", help="KawaiiPhysics node to add the chain to (default: the node evaluated last)")
    t.add_argument("--asset", help="physics asset (default: every extracted asset with KawaiiPhysics nodes)")
    t = ps.add_parser("set", description="change a parameter on existing chains (e.g. softer hair, stiffer skirt)")
    t.add_argument("param")
    t.add_argument("value")
    t.add_argument("--bone", help="chains whose root matches this glob, e.g. *hair*")
    t.add_argument("--node", help="one KawaiiPhysics node by name")
    t.add_argument("--chain", type=int, help="chain index inside the node")
    t.add_argument("--asset", help="physics asset (default: every extracted asset with KawaiiPhysics nodes)")
    t = ps.add_parser("springs", description="spring-bone jiggle rebuilt in Unreal (hero select / lobby: no KawaiiPhysics node there)")
    t.add_argument("--region", action="append",
                   help="body region: chest, butt, thighs (repeatable; expands to the rig's soft-tissue bones)")
    t.add_argument("--bone", action="append", help="bone that jiggles, e.g. L_Breast_01_Jnt (repeatable)")
    t.add_argument("--preset", choices=["reference", "soft", "firm"], default="reference")
    t.add_argument("--stiffness", type=float, help="spring stiffness (reference 80)")
    t.add_argument("--damping", type=float, help="spring damping (reference 6)")
    t.add_argument("--max-displacement", type=float, help="cm the bone may move (reference 3)")
    t.add_argument("--rotate", action="store_true", help="also spring the rotation (default: translation only)")
    t.add_argument("--asset", help="post-process asset (default: Post_<skin>_Lobby_Physics)")
    t.add_argument("--new-lobby", action="store_true",
                   help="the skin has no lobby post-process blueprint: build a new one from springs only and assign "
                        "it to the lobby mesh (needs mesh export --lobby + mesh blend)")
    t.add_argument("--new-match", action="store_true",
                   help="the skin's in-match mesh has no post-process blueprint: build Post_<skin>_Physics from springs "
                        "only and assign it to the in-match mesh (needs mesh export + mesh blend)")
    t = ps.add_parser("limits", description="collision limits that keep cloth chains off the body: list them per node "
                                            "(type, driving bone, radius, length), or with --scale scale the capsule/"
                                            "sphere radii driven by a bone (thicker body; replayed on every build, "
                                            "undone by phys reset)")
    t.add_argument("--bone", action="append", help="driving bone, e.g. thigh_l (glob; repeatable)")
    t.add_argument("--region", action="append",
                   help="thighs (thigh_l, thigh_r), butt (pelvis), chest (spine_04, spine_05); bones the asset uses")
    t.add_argument("--scale", help="radius factor, e.g. 1.38 (1.0 = vanilla; the same bone again replaces the factor)")
    t.add_argument("--chain", help="only nodes with a chain rooted at this glob, e.g. *Skrit*")
    t.add_argument("--node", help="one KawaiiPhysics node by name")
    t.add_argument("--asset", help="physics asset (default: every extracted asset; with --scale: those with chains)")
    t = ps.add_parser("reset", description="drop physics edits")
    t.add_argument("asset", nargs="?")
    for name, sp in ps.choices.items():
        sp.set_defaults(fn=cmd_phys, cmdname=f"phys {name}")

    s = add("mesh", cmd_mesh, "mesh route: export vanilla mesh, Blender .blend/FBX, body-shape edits, check, Unreal build")
    xs = s.add_subparsers(dest="action", required=True, parser_class=Parser)
    t = xs.add_parser("export", description="export the skin's vanilla body meshes (.uemodel + materials + PNG) via "
                      "fmodel-mcp: SK_<hero>_<skin> and any other body of the skin (a pilot beside its mech); "
                      "--from-mod: another mod's meshes (.blend), textures, materials and physics into work/example")
    t.add_argument("--lobby", action="store_true", help="also export the _Lobby meshes")
    t.add_argument("--mesh", action="append", metavar="NAME",
                   help="export this skeletal mesh of the skin instead of its body meshes: a name or glob from skin "
                        "inspect, e.g. SK_1042_Girl_1042001_Lobby or SK_WP_*_Launcher_L (repeatable)")
    t.add_argument("--from-mod", metavar="PATH", help="a mod folder or its .utoc/.pak: export its meshes for this hero "
                   "(any skin) as donor/reference .blend files, plus its textures (PNG), material parameters and physics "
                   "(JSON), into work/example/<container>/; never becomes the project's vanilla")
    t = xs.add_parser("blend", description="import the exported .uemodel into a .blend (headless Blender)")
    t.add_argument("--force", action="store_true", help="re-import over an existing .blend")
    xs.add_parser("fbx", description="export the .blend to build/fbx/*.fbx (no leaf bones)")
    t = xs.add_parser("inflate", description="weight-driven body-shape edit: grow or shrink the skin around bones")
    t.add_argument("--region", action="append",
                   help="body region: chest, butt, thighs (repeatable; the rig's soft-tissue bones with their children)")
    t.add_argument("--bone", action="append", help="bone name, e.g. L_Breast_01_Jnt (repeatable)")
    t.add_argument("--factor", type=float, default=1.2, help="1.2 = 20%% bigger, 0.9 = 10%% smaller")
    t.add_argument("--mesh", choices=["all", "game", "lobby"], default="all")
    t.add_argument("--no-children", action="store_true", help="only the named bones' own weights")
    t = xs.add_parser("preview", description="vanilla | edited renders, textured, in build/preview/<mesh>[.<label>].png "
                      "(contact sheet) and build/preview/views/; optionally posed, jiggled, close-up, slots hidden")
    t.add_argument("--focus", help="close-up: chest, crotch, hem, face, or a bone name, e.g. spine_04 (default: whole body)")
    t.add_argument("--center", metavar="X,Y,Z", help="close-up centre in metres (Blender space: faces -Y, +Z up)")
    t.add_argument("--size", type=float, help="metres the view spans (default: whole body, or the --focus size)")
    t.add_argument("--pose", type=float, default=0.0, metavar="DEG",
                   help="swing the thighs DEG degrees, one forward and one back, through the armature")
    t.add_argument("--jiggle", type=float, default=0.0, metavar="DEG",
                   help="rotate the soft-tissue/jiggle bones (chest, butt, physics chain roots) DEG degrees, as physics would")
    t.add_argument("--only", action="append", metavar="SLOT", help="show only slots whose name contains SLOT (repeatable)")
    t.add_argument("--hide", action="append", metavar="SLOT", help="hide slots whose name contains SLOT (repeatable)")
    t.add_argument("--views", help="comma list of front,back,side,below,q34,backlow,backq,frontlow,top (default front,back,side,below,q34)")
    t.add_argument("--res", type=int, default=512, help="pixels per view (default 512; 800 for close-ups)")
    t.add_argument("--tex", action="append", metavar="SLOT=PNG",
                   help="show this image on slots whose name contains SLOT, edited side (repeatable)")
    t.add_argument("--flat", action="store_true", help="flat colours instead of the slots' diffuse textures")
    xs.add_parser("check", description="bones, hierarchy, material slots and vertex groups must match vanilla; seam test: "
                  "coincident vertices with different weights on jiggle bones fail, other seams and new open skin edges warn")
    xs.add_parser("build", description="mrforge build with every exported mesh cooked (edited or not) through Unreal 5.3.2")
    for name, sp in xs.choices.items():
        sp.set_defaults(fn=cmd_mesh, cmdname=f"mesh {name}")

    add("rebase", cmd_rebase, "after a game patch: re-extract the project's vanilla data for the installed build, keep every edit")
    s = add("build", cmd_build, "build every changed texture, material, physics asset and mesh into one mod container")
    s.add_argument("--no-mesh-check", action="store_true",
                   help="cook edited meshes even when mesh check finds problems (bones, slots, seams that tear)")
    s = add("validate", cmd_validate, "rules over the built mod; evidence tiers")
    s.add_argument("--quick", action="store_true", help="skip the round-trip extraction")
    s = add("package", cmd_package, "byte-identical zip of the built triple for a mod manager (same triple in, same zip out)")
    s.add_argument("--accept-failed", metavar="WHY", help=ACCEPT_HELP)
    s = add("variant", cmd_variant, "one zip (byte-identical for the same triples): default triple at the root + options/<name>/ swap-in triples")
    s.add_argument("--default", help="folder with the default triple (default: the project's built triple in dist/)")
    s.add_argument("--option", action="append", metavar="NAME=DIR",
                   help="alternate triple folder -> options/NAME/ (repeatable; DIR holds a built .utoc/.ucas/.pak)")
    s.add_argument("--description", help="text for the README.txt (default: the manifest description)")
    s.add_argument("--accept-failed", metavar="WHY", help=ACCEPT_HELP)
    s = add("deploy", cmd_deploy, "copy the mod into ~mods/<prefix>-mrforge-<id>/")
    s.add_argument("--prefix", help="folder prefix (default 000: the earlier-sorted ~mods folder wins)")
    s.add_argument("--accept-failed", metavar="WHY", help=ACCEPT_HELP)
    s.add_argument("--status", action="store_true", help="list deployed forge mods")
    s = add("undeploy", cmd_undeploy, "remove a deployed forge mod (receipt-listed files only)")
    s.add_argument("id", nargs="?")
    s = add("selftest", cmd_selftest, "real-toolchain smoke run (no deploy)")
    s.add_argument("route", choices=["texture", "mesh", "physics", "sound"])
    s.add_argument("--lobby", action="store_true", help="mesh: also round-trip the lobby mesh")
    s.add_argument("--skin", default="1061303")
    s.add_argument("--texture")
    s.add_argument("--event", help="sound: event to replace (default sfx_<skin>_left_release2_play)")
    s.add_argument("--keep", action="store_true")
    s = add("check-load", cmd_checkload, "after an in-game look: deploy state, loader, log signatures; --confirm records it")
    s.add_argument("id", nargs="?")
    s.add_argument("--confirm", help="what you saw in game")
    s.add_argument("--tier", default="load", choices=["load", "gameplay"])
    return p


def _log(argv, code, secs, errors=()):
    try:
        from .home import log_line
        rec = {"argv": [redact(a) for a in argv], "exit": code, "seconds": secs}
        if errors:
            rec["errors"] = [{k: redact(str(e[k]))[:400] for k in ("code", "message", "trace") if e.get(k)} for e in errors]
        log_line("cli", rec)
    except Exception:
        pass


def _leaf(p: argparse.ArgumentParser, args) -> argparse.ArgumentParser:
    """The deepest subparser the parsed args went through (e.g. `mrforge phys add-chain`)."""
    for name in (getattr(args, "cmdname", None), getattr(args, "action", None)):
        sub = next((a for a in p._actions if isinstance(a, argparse._SubParsersAction)), None)
        if not sub or not isinstance(name, str) or name not in sub.choices:
            break
        p = sub.choices[name]
    return p


def main(argv: list[str] | None = None) -> int:
    argv = [x for x in (sys.argv[1:] if argv is None else argv) if x != "--json"]  # output is always JSON: accept the --json agents pass to every forge
    if argv[:1] in (["--version"], ["-V"]):  # the flag every CLI answers; same document as `mrforge version`
        argv = ["version", *argv[1:]]
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    out = Out()
    t = time.time()
    command = argv[0] if argv else ""
    data = None
    pretty = "--pretty" in argv
    usage_next = None
    try:
        rest, g = split_globals(argv)
        pretty = g["pretty"]
        if rest and rest[0] in ("-h", "--help") or (len(rest) > 1 and rest[-1] in ("-h", "--help")):
            parser().parse_args(rest)  # prints help, exits 0
        p = parser()
        args, extra = p.parse_known_args(rest)
        if extra:  # name the subcommand's own usage, not the top-level listing
            _leaf(p, args).error(f"unrecognized arguments: {' '.join(extra)}")
        args.game, args.project = g["game"], g["project"]
        command = getattr(args, "cmdname", command)
        action = getattr(args, "action", None)
        usage_next = f"mrforge {command}{' ' + action if isinstance(action, str) and not command.endswith(' ' + action) else ''} --help"
        data = args.fn(args, out)
        code = 1 if out.errors else 0
    except ForgeError as e:
        out.errors.append(e.as_dict())
        data = e.data or None
        code = e.exit_code
        if code == 2:
            usage_next = getattr(e, "next", None) or usage_next or "mrforge capabilities"
    except KeyboardInterrupt:
        out.errors.append({"code": "INTERRUPTED", "message": "stopped by Ctrl+C; child processes were ended",
                           "fix": "rerun the command; a build or extract restarts from its inputs"})
        code = 130
    except SystemExit as e:  # --help
        return int(e.code or 0)
    except Exception as e:  # bugs are reported as JSON too
        out.errors.append({"code": "INTERNAL_ERROR", "message": f"{type(e).__name__}: {e}",
                           "fix": "report this with the command you ran",
                           "trace": traceback.format_exc().splitlines()[-12:]})
        code = 1
    res = {"ok": code == 0, "command": command, "version": __version__, "data": data,
           "errors": out.errors, "warnings": out.warnings, "gaps": out.gaps}
    if code == 2 and out.errors:  # usage error: the fleet envelope fields on top, the exact command to run next
        res.update(error=out.errors[0].get("message", ""), fix=out.errors[0].get("fix", ""), next=usage_next)
    text = json.dumps(res, indent=2 if pretty else None, ensure_ascii=False, default=str)
    sys.stdout.write(redact(text) + "\n")
    _log(argv, code, round(time.time() - t, 2), out.errors)
    return code
