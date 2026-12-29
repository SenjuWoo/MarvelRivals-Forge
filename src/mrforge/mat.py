"""Material instance parameters on UAssetTool's UAssetAPI JSON: read, set, record as ops.

Structure (captured from MI_1061303_Body_01): Exports[0].Data has ScalarParameterValues /
VectorParameterValues / TextureParameterValues arrays; each entry's Value[0] is ParameterInfo (Value[0] = Name),
Value[1] is ParameterValue (float, LinearColor struct, or an import index). Zero floats can be strings "+0"/"-0".
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

from .util import ForgeError, UsageError, ensure_name, fname_split, load_json, save_json, sha256_file

_LINEAR_COLOR = {"$type": "UAssetAPI.PropertyTypes.Structs.LinearColorPropertyData, UAssetAPI", "Name": "ParameterValue",
                 "ArrayIndex": 0, "IsZero": False, "PropertyTagFlags": "None", "PropertyTagExtensions": "NoExtension",
                 "Value": {"$type": "UAssetAPI.UnrealTypes.FLinearColor, UAssetAPI", "R": 0.0, "G": 0.0, "B": 0.0, "A": 0.0}}

ARRAYS = {"ScalarParameterValues": "scalar", "VectorParameterValues": "vector", "TextureParameterValues": "texture"}


def num(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace("+", ""))


ZERO_GUID = "{00000000-0000-0000-0000-000000000000}"
_GUID = {"$type": "UAssetAPI.PropertyTypes.Structs.GuidPropertyData, UAssetAPI", "Name": "ExpressionGUID", "ArrayIndex": 0,
         "IsZero": False, "PropertyTagFlags": "None", "PropertyTagExtensions": "NoExtension", "Value": ZERO_GUID}


def _export(d: dict) -> dict:
    raw = []
    for e in d.get("Exports", []):
        data = e.get("Data")
        if not isinstance(data, list):  # RawExport: UAssetTool could not parse it; Data is the bytes as a string
            raw.append(str(e.get("ObjectName")))
            continue
        if any(isinstance(p, dict) and p.get("Name") in ARRAYS for p in data):
            return e
    if raw:
        raise ForgeError("MAT_UNPARSED", f"{', '.join(raw)}: export unparsed (raw bytes, not properties)",
                         "the asset does not read back with the game's mappings: mrforge mat reset <material> and "
                         "mrforge build; if it was extracted that way, mrforge sync, then mrforge extract --materials")
    raise ForgeError("NOT_A_MATERIAL_INSTANCE", "no parameter arrays in this JSON",
                     "name a material instance (MI_*): mrforge mat list; if it is one, mrforge sync and mrforge extract "
                     "--materials again")


def _import_path(d: dict, idx) -> str | None:
    try:
        i = int(idx)
    except (TypeError, ValueError):
        return None
    if i >= 0:
        return None
    imps = d.get("Imports", [])
    if -i > len(imps):
        return None
    imp = imps[-i - 1]
    outer = imp.get("OuterIndex", 0)
    if outer and outer < 0 and -outer <= len(imps):
        return f"{imps[-outer - 1]['ObjectName']}.{imp['ObjectName']}"
    return imp["ObjectName"]


def _entry_name(ent: dict) -> str:
    return ent["Value"][0]["Value"][0]["Value"]


def params(d: dict) -> list[dict]:
    out = []
    for p in _export(d).get("Data", []):
        kind = ARRAYS.get(p.get("Name"))
        if not kind:
            continue
        for ent in p.get("Value", []):
            name = _entry_name(ent)
            pv = ent["Value"][1]
            if kind == "scalar":
                val = num(pv["Value"]) if pv.get("Value") is not None else 0.0
            elif kind == "vector":
                if not pv.get("Value"):  # zero colour: unversioned serialization omits the value (IsZero)
                    val = [0.0, 0.0, 0.0, 0.0]
                else:
                    c = pv["Value"][0]["Value"]
                    val = [round(num(c[k]), 6) for k in ("R", "G", "B", "A")]
            else:
                val = _import_path(d, pv.get("Value"))
            out.append({"name": name, "type": kind, "value": val})
    return out


def parent(d: dict) -> str | None:
    for p in _export(d).get("Data", []):
        if p.get("Name") == "Parent":
            return _import_path(d, p.get("Value"))
    return None


def package_refs(d: dict) -> list[str]:
    return sorted({i["ObjectName"] for i in d.get("Imports", []) if i.get("ClassName") == "Package"
                   and str(i.get("ObjectName", "")).startswith("/Game/")})


def game_path(pkg: str) -> str:
    """Marvel/Content/X/Y.uasset -> /Game/X/Y, the way assets refer to each other."""
    return "/Game/" + pkg.removeprefix("Marvel/Content/").removesuffix(".uasset")


def _strings(node) -> set[str]:
    """Every string value below node, the name map left out."""
    out, todo = set(), [node]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            todo += [v for k, v in x.items() if k != "NameMap"]
        elif isinstance(x, list):
            todo += x
        elif isinstance(x, str):
            out.add(x)
    return out


def _swap(node, words: dict[str, str]):
    """Exact string values replaced everywhere below node, the name map left out."""
    if isinstance(node, dict):
        return {k: v if k == "NameMap" else _swap(v, words) for k, v in node.items()}
    if isinstance(node, list):
        return [_swap(v, words) for v in node]
    return words.get(node, node) if isinstance(node, str) else node


def _rename_in_map(d: dict, words: dict[str, str]) -> None:
    """The name map holds a name whole or as its base (util.fname_split). An entry nothing uses any more takes the new
    text, so no index moves; otherwise the new text is appended."""
    names = d.setdefault("NameMap", [])
    used = {x for s in _strings(d) for x in (s, fname_split(s)[0])}
    for old, new in words.items():
        new = fname_split(new)[0]
        for entry in (old, fname_split(old)[0]):
            if entry in names and entry not in used and new not in names:
                names[names.index(entry)] = new
        if new not in names:
            names.append(new)


def rename_package(d: dict, old_pkg: str, new_pkg: str) -> None:
    """The asset under another package path and object name (in place)."""
    old, new = game_path(old_pkg), game_path(new_pkg)
    words = {old: new, old.rsplit("/", 1)[1]: new.rsplit("/", 1)[1]}
    done = _swap(d, words)
    d.clear()
    d.update(done)
    _rename_in_map(d, words)


def retarget(d: dict, old: str, new: str) -> bool:
    """Import the texture `new` (a /Game/ path) where the instance imports `old`. False when it does not import it."""
    imports = d.get("Imports", [])
    hit = [i for i, x in enumerate(imports) if x.get("ClassName") == "Package" and str(x.get("ObjectName", "")).lower() == old.lower()]
    if not hit:
        return False
    was, obj, now = imports[hit[0]]["ObjectName"], old.rsplit("/", 1)[1], new.rsplit("/", 1)[1]
    for i in hit:
        imports[i]["ObjectName"] = new
        for x in imports:  # the object inside that package; another package may hold one of the same name
            if x.get("OuterIndex") == -(i + 1) and str(x.get("ObjectName", "")).lower() == obj.lower():
                obj, x["ObjectName"] = x["ObjectName"], now
    done = _swap(d, {was: new, f"{was}.{obj}": f"{new}.{now}"})
    d.clear()
    d.update(done)
    _rename_in_map(d, {was: new, obj: now})
    return True


def identity_problems(d: dict, pkg: str) -> list[str]:
    """Whether an asset read back is the one its package path says."""
    path = game_path(pkg)
    probs = [f"holds the package {d['FolderName']}"] if d.get("FolderName") not in (None, path) else []
    held = [e.get("ObjectName") for e in d.get("Exports", [])]
    if path.rsplit("/", 1)[1] not in held:
        probs.append(f"holds {held[:3]} instead of {path.rsplit('/', 1)[1]}")
    return probs


def _linear(srgb: float) -> float:
    return srgb / 12.92 if srgb <= 0.04045 else ((srgb + 0.055) / 1.055) ** 2.4


def parse_value(kind: str, text: str, current=None):
    """`r,g,b[,a]` numbers are linear, as the material stores them; `#rrggbb[aa]` is the colour a picture
    shows (sRGB) and is converted. Without an alpha the parameter keeps the one it has in `current`."""
    t = str(text).strip()
    alpha = 1.0
    if isinstance(current, (list, tuple)) and len(current) == 4:
        alpha = float(current[3])
    if kind == "scalar":
        try:
            return float(t)
        except ValueError as e:
            raise UsageError(f"{t!r} is not a number", "scalar parameters take one number, e.g. 0.5") from e
    if kind == "vector":
        if re.fullmatch(r"#?[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", t):
            h = t.lstrip("#")
            vals = [int(h[i:i + 2], 16) / 255.0 for i in range(0, len(h), 2)]
            vals = [_linear(v) for v in vals[:3]] + (vals[3:] or [alpha])
            return [round(v, 6) for v in vals]
        parts = [x for x in re.split(r"[,\s]+", t) if x]
        try:
            vals = [float(x) for x in parts]
        except ValueError as e:
            raise UsageError(f"{t!r} is not a colour", "use r,g,b[,a] (0-1, HDR allowed) or #rrggbb") from e
        if len(vals) == 3:
            vals.append(alpha)
        if len(vals) != 4:
            raise UsageError(f"{t!r} needs 3 or 4 numbers", "use r,g,b[,a]")
        return vals
    raise UsageError("texture parameters cannot be set in v0.1",
                     "change the texture itself with mrforge tex ... instead")


def set_param(d: dict, name: str, value) -> dict:
    for p in _export(d).get("Data", []):
        kind = ARRAYS.get(p.get("Name"))
        if not kind:
            continue
        for ent in p.get("Value", []):
            if _entry_name(ent) != name:
                continue
            pv = ent["Value"][1]
            if kind in ("scalar", "vector") and isinstance(value, (list, tuple)) != (kind == "vector"):
                raise ForgeError("PARAM_TYPE", f"{name} is a {kind} on this material, not {value!r}",
                                 "mrforge mat list shows the type of each parameter")
            if kind == "scalar":
                if (pv.get("IsZero") or _zero(pv.get("Value"))) and float(value) != 0.0:
                    # A zero scalar is not serialized: the entry's captured unversioned header marks it zero. Writing a
                    # value under that header adds 4 bytes the reader skips, and the whole export reads back as raw
                    # bytes (MI_1032304_Body RoughnessPower, verified 2026-12-04). Drop the header so it is rebuilt.
                    pv["IsZero"] = False
                    ent["OriginalStructHeader"] = None
                pv["Value"] = float(value)
            elif kind == "vector":
                if not pv.get("Value"):
                    # Zero colour had no serialized value. Add one and drop the captured unversioned header,
                    # whose zero mask would otherwise keep writing the field as zero (verified 2026-11-15).
                    pv["Value"] = [dict(_LINEAR_COLOR, Value=dict(_LINEAR_COLOR["Value"]))]
                    pv["IsZero"] = False
                    ent["OriginalStructHeader"] = None
                c = pv["Value"][0]["Value"]
                for k, v in zip(("R", "G", "B", "A"), value):
                    c[k] = float(v)
            else:
                raise UsageError("texture parameters cannot be set with mat set",
                                 "edit the texture itself: mrforge tex replace <texture> <png>; scalar and vector parameters: mrforge mat list")
            return {"name": name, "type": kind, "value": value}
    raise ForgeError("PARAM_NOT_FOUND", f"parameter {name!r} is not set on this material instance",
                     "mrforge mat list <material> shows the parameters it overrides and the ones it can add; add one "
                     "with mrforge mat set <material> <param> <value> --add")


def _zero(v) -> bool:
    try:
        return num(v) == 0.0
    except (TypeError, ValueError):
        return False


# --- adding an override -------------------------------------------------------
# An override entry is {ParameterInfo {Name, Association, Index}, ParameterValue, ExpressionGUID}. The game finds an
# override by ParameterInfo (name); ExpressionGUID is the parent's expression GUID. The cooked parent does not carry
# those GUIDs (editor-only data), but every instance of one parent repeats them (MI_1032304_Body, _Head and the Lobby
# Body share each GUID, verified 2026-12-04), so an added entry takes the GUID from a sibling instance of the same
# parent. Without a sibling the GUID stays zero, as vanilla ships it on some entries (MI_1032304_Body
# RefractionDepthBias).

def overrides(d: dict) -> dict[str, dict]:
    """{name: {"type", "guid"}} of every scalar/vector override in an instance."""
    out = {}
    for p in _export(d).get("Data", []):
        kind = ARRAYS.get(p.get("Name"))
        if kind not in ("scalar", "vector"):
            continue
        for ent in p.get("Value", []):
            out[_entry_name(ent)] = {"type": kind, "guid": _entry_guid(ent)}
    return out


def _entry_guid(ent: dict) -> str:
    for x in ent.get("Value", []):
        if x.get("Name") == "ExpressionGUID":
            v = x.get("Value")
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return str(v[0].get("Value") or ZERO_GUID)
            return ZERO_GUID
    return ZERO_GUID


def addable(d: dict, siblings: list[dict]) -> dict[str, dict]:
    """Parameters sibling instances (same parent) override and this one does not: {name: {"type", "guid", "from"}}.
    siblings: [{"material": key, "doc": json}] already filtered to the same parent."""
    have = {p["name"] for p in params(d)}
    out = {}
    for s in siblings:
        for name, spec in overrides(s["doc"]).items():
            if name in have:
                continue
            cur = out.get(name)
            if cur is None or (cur["guid"] == ZERO_GUID and spec["guid"] != ZERO_GUID):
                out[name] = {**spec, "from": s["material"]}
    return dict(sorted(out.items()))


def infer_kind(text: str) -> str:
    """scalar for one number, vector for a colour (r,g,b[,a] or #hex)."""
    t = str(text).strip()
    try:
        float(t)
        return "scalar"
    except ValueError:
        return "vector"


def add_param(d: dict, name: str, kind: str, guid: str = ZERO_GUID) -> bool:
    """Append an override entry for `name` (zero value; set_param fills it). False when it is already there.

    The new entry is a copy of the instance's first entry of that array (same struct layout) with its unversioned
    headers dropped, so UAssetTool writes headers that match the new values."""
    if kind not in ("scalar", "vector"):
        raise UsageError(f"{kind} parameters cannot be added", "only scalar and vector parameters can be added; "
                         "change a texture with mrforge tex replace <texture> <png>")
    arr_name = next(k for k, v in ARRAYS.items() if v == kind)
    arr = next((p for p in _export(d).get("Data", []) if p.get("Name") == arr_name), None)
    if arr is None or not arr.get("Value"):
        raise ForgeError("MAT_NO_TEMPLATE", f"this instance has no {kind} override to copy the entry layout from",
                         "add the parameter on a material instance that already overrides another "
                         f"{kind} parameter (mrforge mat list shows them)")
    if any(_entry_name(e) == name for e in arr["Value"]):
        return False
    el = copy.deepcopy(arr["Value"][0])
    el["Name"] = str(len(arr["Value"]))
    el["OriginalStructHeader"] = None
    info, pv, *rest = el["Value"]
    info["OriginalStructHeader"] = None
    for f in info.get("Value", []):
        if f.get("Name") == "Name":
            f["Value"] = name
        elif f.get("Name") == "Association":
            f["Value"] = "GlobalParameter"
        elif f.get("Name") == "Index":
            f["Value"] = -1
    if kind == "scalar":
        pv["Value"], pv["IsZero"] = "+0", True
    else:
        pv["Value"], pv["IsZero"] = [], True
    for g in rest:
        if g.get("Name") == "ExpressionGUID":
            g["OriginalStructHeader"] = None
            if guid and guid != ZERO_GUID:
                g["Value"], g["IsZero"] = [dict(_GUID, Value=guid)], False
            else:
                g["Value"], g["IsZero"] = [], True
    arr["Value"].append(el)
    ensure_name(d, name)
    return True


# --- project integration ----------------------------------------------------

def ops_path(root: Path) -> Path:
    return Path(root) / "work" / "mat_ops.json"


def load_ops(root: Path) -> dict:
    """{"materials": {key: {param: value}}, "added": {key: {param: {"type", "guid"}}}, "copies": {key: key},
    "textures": {key: [[old, new]]}}: values to set, the overrides `mat set --add` appends before they are set, the
    material another one is a copy of (`mat copy-to`), and the textures imported instead of the game's (`tex own`)."""
    ops = load_json(ops_path(root), {"materials": {}})
    ops.setdefault("materials", {})
    ops.setdefault("added", {})
    ops.setdefault("copies", {})
    ops.setdefault("textures", {})
    return ops


def edited_keys(ops: dict) -> set[str]:
    """Materials any recorded edit touches."""
    return {k for part in ("materials", "added", "copies", "textures") for k, v in ops.get(part, {}).items() if v}


def resolve_keys(lock: dict, name: str) -> list[str]:
    mats = lock.get("materials", {})
    if name in mats:
        return [name]
    n = name.replace("\\", "/")
    hits = [k for k in mats if k.endswith("/" + n) or k.split("/")[-1] == n]
    if not hits:
        raise ForgeError("MATERIAL_NOT_EXTRACTED", f"no extracted material matches {name!r}",
                         "mrforge mat list shows extracted materials; mrforge extract --materials extracts them")
    return sorted(hits)


def dropped(ops: dict, key: str) -> str:
    """What a reset of this material takes with it, for the messages that suggest one."""
    what = [f"{p} {v}" for p, v in ops["materials"].get(key, {}).items()]
    what += [new.rsplit("/", 1)[-1] for _, new in ops["textures"].get(key, [])]
    return f" (it also drops {', '.join(what)}: set them again afterwards)" if what else ""


FILE_PROBLEMS = ("HAND_EDIT_CONFLICT", "WORK_JSON_MISSING", "WORK_JSON_BROKEN")  # these carry their own way out


def hand_edited(root: Path, lock: dict, key: str) -> bool:
    rec = lock["materials"][key]
    if not (Path(root) / rec["work_json"]).is_file():
        raise ForgeError("WORK_JSON_MISSING", f"{rec['work_json']} is gone", f"copy {rec['vanilla_json']} there")
    return sha256_file(Path(root) / rec["work_json"]) != rec["json_sha256"]


def base_json(root: Path, lock: dict, key: str, ops: dict | None = None) -> dict:
    """Work JSON when hand-edited, otherwise the pristine vanilla JSON; for a copy the finished original, renamed."""
    rec = lock["materials"][key]
    ops = ops or load_ops(root)
    of = ops["copies"].get(key)
    if of:
        if hand_edited(root, lock, key):
            raise ForgeError("HAND_EDIT_CONFLICT", f"{key} is edited by hand and would be a copy of {of}, which drops those "
                             "edits", f"to have the copy: copy {rec['vanilla_json']} over {rec['work_json']}; to keep the "
                             f"edits: no copy-to for this skin, mrforge mat reset {key} ends one already made{dropped(ops, key)}")
        d = apply(root, lock, of, ops)
        rename_package(d, lock["materials"][of]["package"], rec["package"])
        return d
    work = Path(root) / rec["work_json"]
    if not work.is_file():
        raise ForgeError("WORK_JSON_MISSING", f"{rec['work_json']} is gone", f"copy {rec['vanilla_json']} there")
    try:
        doc = load_json(work)
        params(doc)
    except (ForgeError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        if sha256_file(work) == rec["json_sha256"]:  # the game's own file, of a kind the forge does not read
            return doc
        raise ForgeError("WORK_JSON_BROKEN", f"{rec['work_json']} does not read as a material instance: {getattr(e, 'message', e)}",
                         f"correct it, or copy {rec['vanilla_json']} over it to start from the game's") from e
    return doc


def siblings(root: Path, lock: dict, key: str, d: dict | None = None, docs: dict | None = None) -> list[dict]:
    """Other extracted instances with the same parent: [{"material", "doc"}] (they share its expression GUIDs).
    docs: a {key: doc} cache shared across calls (mat list over every material)."""
    d = d if d is not None else base_json(root, lock, key)
    par = parent(d)
    out = []
    if not par:
        return out
    docs = {} if docs is None else docs
    for k in sorted(lock.get("materials", {})):
        if k == key:
            continue
        try:
            if k not in docs:
                docs[k] = base_json(root, lock, k)
            if parent(docs[k]) == par:
                out.append({"material": k, "doc": docs[k]})
        except (ForgeError, OSError, ValueError, KeyError):
            docs[k] = {}  # an unreadable sibling only gives no donor
            continue
    return out


def record(root: Path, lock: dict, name: str, param: str, text: str, add: bool = False,
           parent_names=None) -> tuple[list[dict], list[str]]:
    """Validate and store `param = text` on every material `name` resolves to. add: append the override when the
    instance does not have it. parent_names(key, doc) -> set of names of the parent material, or None when unreadable.
    Returns (results, warnings)."""
    keys = resolve_keys(lock, name)
    ops = load_ops(root)
    done, warns = [], []
    for key in keys:
        d = base_json(root, lock, key)
        cur = {p["name"]: p for p in params(d)}
        spec = None
        if param not in cur:
            sib = siblings(root, lock, key, d)
            can = addable(d, sib)
            if not add:
                import difflib
                near = difflib.get_close_matches(param, sorted(set(cur) | set(can)), n=3)  # a typo, not a missing override
                hint = f"; it can be added: mrforge mat set {name} {param} {text} --add" if param in can else \
                    (f"; did you mean: {', '.join(near)}" if near else "") + \
                    f"; add it with --add if the parent material has it (mrforge mat set {name} {param} {text} --add)"
                raise ForgeError("PARAM_NOT_FOUND", f"{key} does not override {param!r}",
                                 f"overridden: {', '.join(sorted(cur))}"
                                 + (f"; addable (sibling instances override them): {', '.join(can)}" if can else "")
                                 + hint)
            donor = can.get(param)
            if donor:
                spec = {"type": donor["type"], "guid": donor["guid"]}
                src = f"ExpressionGUID from {donor['from']} (same parent)"
            else:
                names = parent_names(key, d) if parent_names else None
                if names is not None and param not in names:
                    import difflib
                    near = difflib.get_close_matches(param, sorted(names), n=3)
                    raise ForgeError("MAT_PARAM_NOT_ON_PARENT", f"{param!r} is not a name of {key}'s parent material "
                                     f"{parent(d)}", (f"did you mean: {', '.join(near)}; " if near else "")
                                     + "mrforge mat list shows the parameters this instance overrides and can add")
                spec = {"type": infer_kind(text), "guid": ZERO_GUID}
                src = "no sibling instance overrides it: zero ExpressionGUID (the game matches overrides by name)"
                warns.append(f"{key}.{param}: added as {spec['type']} with a zero ExpressionGUID (no extracted sibling "
                             "instance overrides it; " + ("the name is in the parent material's name map" if names is not None
                                                          else "the parent material was not readable, so the name is "
                                                          "not checked: check the spelling") + ")")
            value = parse_value(spec["type"], text)
            trial = copy.deepcopy(d)  # fails here (no template, wrong type) before anything is stored
            add_param(trial, param, spec["type"], spec["guid"])
            set_param(trial, param, value)
            ops["added"].setdefault(key, {})[param] = spec
            ops["materials"].setdefault(key, {})[param] = value
            done.append({"material": key, "param": param, "type": spec["type"], "old": None, "new": value,
                         "added": True, "identity": src})
            continue
        value = parse_value(cur[param]["type"], text, cur[param]["value"])
        ops["materials"].setdefault(key, {})[param] = value
        done.append({"material": key, "param": param, "type": cur[param]["type"], "old": cur[param]["value"], "new": value})
    _check_copies(root, lock, keys, ops)
    save_json(ops_path(root), ops)
    return done, warns


def verify(d: dict, key: str, want: dict) -> list[str]:
    """Problems of a material read back from a built asset: an export that no longer parses, or an edited value
    (set or added) that is missing or different. Never raises."""
    try:
        got = {p["name"]: p["value"] for p in params(d)}
    except ForgeError as e:
        return [f"{key}: export unparsed after edit ({e.message})"]
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as e:
        return [f"{key}: export unparsed after edit (unexpected layout: {e!r})"]
    probs = []
    for param, val in want.items():
        g = got.get(param)
        if isinstance(val, list):
            same = isinstance(g, list) and len(g) == len(val) and all(abs(a - b) < 1e-4 for a, b in zip(g, val))
        else:
            same = isinstance(g, (int, float)) and abs(g - float(val)) < 1e-4
        if not same:
            probs.append(f"{key}.{param}: {'missing' if g is None else g} != {val}")
    return probs


def reset(root: Path, lock: dict, name: str) -> list[str]:
    ops = load_ops(root)
    keys = resolve_keys(lock, name)
    for k in keys:
        for part in ("materials", "added", "copies", "textures"):
            ops[part].pop(k, None)
    _check_copies(root, lock, keys, ops)
    save_json(ops_path(root), ops)
    return keys


def _check_copies(root: Path, lock: dict, keys: list[str], ops: dict) -> None:
    """Refuse a change of these materials that a copy of them could not follow: a copy may set a parameter that only the
    original's edits brought in, or have one of the same name and another type."""
    for k in sorted(c for c, of in ops["copies"].items() if of in keys and of in lock["materials"]):
        try:
            apply(root, lock, k, ops)
        except ForgeError as e:
            if e.code in FILE_PROBLEMS:
                raise
            raise ForgeError("COPY_LOSES_EDIT", f"{k} is a copy of this material and its own edits do not fit any more: "
                             f"{e.message}", f"mrforge mat reset {k} first, its copy-to ends too{dropped(ops, k)}") from e


def _same_texture(lock: dict, path: str) -> list[str]:
    """`path`, then the game's texture it goes back to and that one's own copies: a copied material may import any of
    them, depending on what `tex own` and `mat reset` did to the original since."""
    recs = lock.get("textures", {})
    name = next((n for n, r in recs.items() if game_path(r["package"]).lower() == path.lower()), None)
    root = recs[name].get("own_copy_of") or name if name else None
    kin = [r for n, r in recs.items() if n == root] + [r for r in recs.values() if root and r.get("own_copy_of") == root]
    return [path, *(p for r in kin if (p := game_path(r["package"])).lower() != path.lower())]


def apply(root: Path, lock: dict, key: str, ops: dict | None = None) -> dict:
    """Vanilla (or hand-edited work JSON) with this material's ops: added overrides appended when missing, then every
    value set. Replays the same on a new game build (rebase)."""
    ops = ops or load_ops(root)
    d = base_json(root, lock, key, ops)
    for param, spec in ops["added"].get(key, {}).items():
        add_param(d, param, spec["type"], spec.get("guid", ZERO_GUID))
    for param, value in ops["materials"].get(key, {}).items():
        set_param(d, param, value)
    for old, new in ops["textures"].get(key, []):
        if not any(retarget(d, o, new) for o in _same_texture(lock, old) if o != new) and new not in package_refs(d):
            raise ForgeError("TEXTURE_NOT_IMPORTED", f"{key} does not import {old.rsplit('/', 1)[1]} any more, so it cannot "
                             f"use {new.rsplit('/', 1)[1]} instead", f"the material changed: mrforge mat reset {key}"
                             f"{dropped(ops, key)}, then mrforge tex own for the texture it uses now")
    return d


def check_imports(root: Path, lock: dict, key: str, d: dict) -> list[str]:
    """Problems of a copy or a retargeted material read back from a built asset: another identity or other imports."""
    ops = load_ops(root)
    if key not in ops["copies"] and not ops["textures"].get(key):
        return []
    want, got = set(package_refs(apply(root, lock, key))), set(package_refs(d))
    probs = identity_problems(d, lock["materials"][key]["package"])
    if want != got:
        probs.append(f"imports differ: missing {sorted(want - got)[:4]}, unexpected {sorted(got - want)[:4]}")
    return [f"{key}: {p}" for p in probs]


def parent_package(d: dict) -> str | None:
    """Game package path of the parent material, e.g. Marvel/Content/Marvel/Characters/Common/Materials/M_x.uasset."""
    par = parent(d)
    if not par:
        return None
    pkg = par.split(".")[0]
    if not pkg.startswith("/Game/"):
        return None
    return "Marvel/Content/" + pkg[len("/Game/"):] + ".uasset"


def parent_names_from_game(root: Path, changelist: int, game_arg=None):
    """parent_names callback for record(): the parent material's NameMap, read from the game containers once and
    cached in vanilla/parents/<build>/. None when it cannot be read (no game, not in the index, tool failure)."""
    cache: dict[str, set | None] = {}

    def names(key: str, d: dict):
        pkg = parent_package(d)
        if not pkg:
            return None
        if pkg in cache:
            return cache[pkg]
        cache[pkg] = None
        try:
            from .game import find_game, layout
            from .sync import require_usmap
            from .tools import run_tool
            from .uat import extract_vanilla, pattern_for
            from .util import fwd
            base = Path(root) / "vanilla" / "parents" / str(changelist)
            j = base / "json" / (Path(pkg).stem + ".json")
            if not j.is_file():
                groot, _ = find_game(game_arg)
                extract_vanilla(layout(groot)["paks_dir"], base / "raw", [pattern_for(pkg)])
                ua = base / "raw" / pkg
                if not ua.is_file():
                    return None
                j.parent.mkdir(parents=True, exist_ok=True)
                r = run_tool("uassettool", ["to_json", fwd(ua), fwd(require_usmap(changelist)), fwd(j.parent)], timeout=600)
                if r["rc"] != 0 or not j.is_file():
                    return None
            cache[pkg] = set(load_json(j).get("NameMap", []))
        except Exception:  # the check is advisory: an unreadable parent leaves the name unchecked (warned)
            cache[pkg] = None
        return cache[pkg]
    return names
