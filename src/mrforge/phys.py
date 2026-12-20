"""Physics route: KawaiiPhysics chains in the skin's post-process AnimBlueprint (Post_<skin>_Physics).

The vanilla asset is edited as UAssetTool (UAssetAPI) JSON; the anim graph itself is never changed (decision D23).
Structure (captured from Post_1061303_Physics, build 4066382): the class default object `Default__<name>_C` holds one
struct property per anim node in LinkID order; a node's input pose is a PoseLink/ComponentSpacePoseLink struct whose
`LinkID` indexes that list. AnimNode_KawaiiPhysics nodes carry `Chains` (array of KawaiiPhysicsChain); each chain has
BoneSettings (RootBone, AdditionalRootBones, DummyBoneLength, ...) and PhysicsSettings (PhysicsSettings struct with
Damping/Stiffness/... plus bUseCurve and curves). The game itself uses up to 11 chains per node.

Unversioned serialization keeps a per-struct header whose zero mask omits zero fields. When a zero field becomes
non-zero, the header of the struct holding it is dropped so UAssetTool rebuilds it (decision D25); the node-level
header is never dropped (that corrupts the export, verified).
"""
from __future__ import annotations

import copy
import fnmatch
import math
from pathlib import Path

from .util import ForgeError, UsageError, load_json, save_json

KAWAII = "AnimNode_KawaiiPhysics"
POSE_LINKS = ("PoseLink", "ComponentSpacePoseLink")

# Chain parameters the forge edits: name -> path of struct names from the chain element.
PARAMS = {
    "Damping": ("PhysicsSettings", "PhysicsSettings"),
    "Stiffness": ("PhysicsSettings", "PhysicsSettings"),
    "WorldDampingLocation": ("PhysicsSettings", "PhysicsSettings"),
    "WorldDampingRotation": ("PhysicsSettings", "PhysicsSettings"),
    "Radius": ("PhysicsSettings", "PhysicsSettings"),
    "LimitAngle": ("PhysicsSettings", "PhysicsSettings"),
    "LimitLinear": ("PhysicsSettings", "PhysicsSettings"),
    "GravityScale": ("PhysicsSettings", "PhysicsSettings"),
    "bUseCurve": ("PhysicsSettings",),
    "TeleportDistanceThreshold": ("PhysicsSettings",),
    "TeleportRotationThreshold": ("PhysicsSettings",),
    "DummyBoneLength": ("BoneSettings",),
}
BOOL_PARAMS = {"bUseCurve"}

# Starting points for soft-tissue chains. KawaiiPhysics semantics: Damping slows the bones (higher = calmer),
# Stiffness pulls them back to the animated pose, WorldDamping* = how much of the character's own movement the bones
# ignore (lower = more follow-through), LimitAngle caps the swing, DummyBoneLength adds a virtual tip (cm) so the
# last real bone rotates too.
PRESETS = {
    "jiggle": {"Damping": 0.15, "Stiffness": 0.08, "WorldDampingLocation": 0.7, "WorldDampingRotation": 0.7,
               "Radius": 2.0, "LimitAngle": 25.0, "GravityScale": 0.2, "DummyBoneLength": 6.0, "bUseCurve": False},
    "bouncy": {"Damping": 0.08, "Stiffness": 0.04, "WorldDampingLocation": 0.5, "WorldDampingRotation": 0.5,
               "Radius": 2.0, "LimitAngle": 35.0, "GravityScale": 0.3, "DummyBoneLength": 7.0, "bUseCurve": False},
    "firm": {"Damping": 0.3, "Stiffness": 0.2, "WorldDampingLocation": 0.85, "WorldDampingRotation": 0.85,
             "Radius": 2.0, "LimitAngle": 15.0, "GravityScale": 0.1, "DummyBoneLength": 4.0, "bUseCurve": False},
}


# Spring-bone jiggle (editor-built route, uepost.py). "reference" = the values a working community lobby-jiggle mod
# uses (stiffness 80, damping 6, 3 cm); AnimNode_SpringBone moves the bone itself, so springs go on the bones that
# carry the soft tissue (on 1061: L/R_Breast_01_Jnt and _02_Jnt, L/R_ButtScale).
SPRING_PRESETS = {
    "reference": {"stiffness": 80.0, "damping": 6.0, "max_displacement": 3.0},
    "soft": {"stiffness": 50.0, "damping": 4.0, "max_displacement": 4.0},
    "firm": {"stiffness": 120.0, "damping": 10.0, "max_displacement": 2.0},
}
EDITOR_OPS = ("springs",)
# Soft-tissue bones of the Rivals female body rig (read from the 1061303 lobby skeleton with skin weights): chest =
# breast joints, butt = ButtScale (child of the thigh, sits behind it), thighs = the thigh_muscle joints (front, outer,
# back). There is no belly bone on that rig. The build refuses names a skeleton lacks or that move no skin.
SPRING_REGIONS = {
    "chest": ["L_Breast_01_Jnt", "L_Breast_02_Jnt", "R_Breast_01_Jnt", "R_Breast_02_Jnt"],
    "butt": ["L_ButtScale", "R_ButtScale"],
    "thighs": ["thigh_muscle_01_l", "thigh_muscle_02_l", "thigh_muscle_03_l",
               "thigh_muscle_01_r", "thigh_muscle_02_r", "thigh_muscle_03_r"],
}


# Chain roots / inflate centres per region: a chain swings the root's children (Breast_02 under Breast_01), and
# inflate takes each bone with its children, so only the top soft-tissue joint of each side is named.
CHAIN_REGIONS = {
    "chest": ["L_Breast_01_Jnt", "R_Breast_01_Jnt"],
    "butt": ["L_ButtScale", "R_ButtScale"],
    "thighs": SPRING_REGIONS["thighs"],
}


# Region bones per rig family, first match wins (a family matches when its first bone is in the skeleton; only the
# bones the skeleton has are used). "spring" = bones a SpringBone moves (must carry weights); "chain" = KawaiiPhysics
# chain roots and mesh-inflate centres (taken with their children).
# - breast-joint rig (1061303 and others): see SPRING_REGIONS / CHAIN_REGIONS above.
# - breast_l rig (Mantis 1020800, field report 2026-12-02): breast_l/_r carry the weights (breast_*_end does not);
#   thigh_vol_{ft,bk,up}_l/_r are unweighted parents of weighted _end bones. No butt or groin bone: the mound and
#   cheeks follow the pelvis, so butt jiggle there needs added soft weights (knowledge: physics-route).
REGION_RIGS = {
    "chest": [{"spring": SPRING_REGIONS["chest"], "chain": CHAIN_REGIONS["chest"]},
              {"spring": ["breast_l", "breast_r"], "chain": ["breast_l", "breast_r"]}],
    # Breast-joint rigs without ButtScale bones (1032304): the cheeks ride L/R_Leg_Fix_05_Jnt (field mod 2026-12-04).
    "butt": [{"spring": SPRING_REGIONS["butt"], "chain": CHAIN_REGIONS["butt"]},
             {"spring": ["L_Leg_Fix_05_Jnt", "R_Leg_Fix_05_Jnt"], "chain": ["L_Leg_Fix_05_Jnt", "R_Leg_Fix_05_Jnt"]}],
    "thighs": [{"spring": SPRING_REGIONS["thighs"], "chain": CHAIN_REGIONS["thighs"]},
               {"spring": [f"thigh_vol_{p}_end_{s}" for p in ("ft", "bk", "up") for s in "lr"],
                "chain": [f"thigh_vol_{p}_{s}" for p in ("ft", "bk", "up") for s in "lr"]}],
}
_SOFT = ("breast", "bust", "chest", "butt", "glute", "hip", "thigh", "pelvis", "groin", "belly")

# Collision limits (the capsules/spheres that keep cloth chains off the body) sit on the KawaiiPhysics node, shared by
# every chain of that node; each is placed on a driving bone. `phys limits --scale` scales the Radius of the capsule
# and sphere limits driven by a bone (box and planar limits are listed, not scaled). Regions name the driving bones a
# thicker body pushes into cloth: in-match 1032304 drives skirt capsules from thigh_l/_r and pelvis, the chest ones
# from spine_05 (1061303: spine_03 to _05); only the bones an asset uses are taken.
LIMIT_ARRAYS = {"CapsuleLimits": "capsule", "SphericalLimits": "sphere", "BoxLimits": "box", "PlanarLimits": "planar"}
SCALED_LIMITS = ("CapsuleLimits", "SphericalLimits")
LIMIT_REGIONS = {"thighs": ["thigh_l", "thigh_r"], "butt": ["pelvis"], "chest": ["spine_04", "spine_05"]}


def _candidates(names: set[str]) -> list[str]:
    # The mesh NameMap also holds morph targets (SK_..._bs) and asset names; keep bone-like names only.
    bonelike = (n for n in names if not n.lower().endswith("_bs") and not n.startswith(("SK_", "MI_", "T_", "/")))
    return sorted(n for n in bonelike if any(k in n.lower() for k in _SOFT))[:40]


def region_bones(regions: list[str] | None, bones: list[str] | None, table: dict | None = None,
                 names: set[str] | None = None) -> list[str]:
    """--region names expanded to bones, plus explicit bone names, in order without repeats.

    table: SPRING_REGIONS (default) or CHAIN_REGIONS. names: the skeleton's bone names when known; regions then
    resolve to that rig's bones (REGION_RIGS) and an unsupported region fails with the soft-tissue bones it has."""
    table = SPRING_REGIONS if table is None else table
    kind = "chain" if table is CHAIN_REGIONS else "spring"
    out = []
    for r in regions or []:
        if r not in table:
            raise UsageError(f"unknown region {r!r}", f"one of: {', '.join(table)}, or name bones explicitly")
        if not names:
            out += table[r]
            continue
        alt = next((a for a in REGION_RIGS[r] if a[kind][0] in names), None)
        have = [b for b in (alt or {}).get(kind, []) if b in names]
        if not have:
            flag = "--root" if kind == "chain" else "--bone"
            raise ForgeError("REGION_UNSUPPORTED_RIG", f"this skeleton has none of the known {r} bones",
                             f"name bones with {flag} <name>; soft-tissue bones on this rig: {', '.join(_candidates(names)) or 'none found'}")
        out += have
    out += bones or []
    if not out:
        raise UsageError("no bones: give --region and/or a bone name", f"regions: {', '.join(table)}")
    return list(dict.fromkeys(out))


def spring_params(preset: str | None, stiffness=None, damping=None, max_displacement=None, rotate=False) -> dict:
    if preset and preset not in SPRING_PRESETS:
        raise UsageError(f"unknown spring preset {preset!r}", f"one of: {', '.join(SPRING_PRESETS)}")
    p = dict(SPRING_PRESETS[preset or "reference"])
    for k, v in (("stiffness", stiffness), ("damping", damping), ("max_displacement", max_displacement)):
        if v is not None:
            if not math.isfinite(float(v)) or v <= 0:
                raise UsageError(f"{k} must be a finite number > 0", f"e.g. --{k.replace('_', '-')} 0.5, or a --preset")
            p[k] = float(v)
    p.update(limit=True, translate=[True, True, True], rotate=[bool(rotate)] * 3)
    return p


def editor_ops(ops: list[dict]) -> list[dict]:
    return [o for o in ops if o["op"] in EDITOR_OPS]


def json_ops(ops: list[dict]) -> list[dict]:
    return [o for o in ops if o["op"] not in EDITOR_OPS]


def verify_springs(d: dict, ops: list[dict]) -> list[str]:
    """Problems: a requested spring missing from (or different in) the built blueprint, or not feeding the output."""
    probs = []
    try:
        nodes = anim_nodes(d)
    except ForgeError as e:
        return [e.message]
    order = set(eval_order(d))
    springs = {}
    for i, n in enumerate(nodes):
        if n.get("StructType") == "AnimNode_SpringBone":
            try:
                bone = child(child(n, "SpringBone"), "BoneName").get("Value")
            except ForgeError:
                continue
            springs[bone] = (i, n)
    for op in editor_ops(ops):
        for bone in op["bones"]:
            if bone not in springs:
                probs.append(f"spring on {bone} missing")
                continue
            i, n = springs[bone]
            if i not in order:
                probs.append(f"spring on {bone} does not feed the output pose")
            for k, field in (("stiffness", "SpringStiffness"), ("damping", "SpringDamping"),
                             ("max_displacement", "MaxDisplacement")):
                want = op.get("params", {}).get(k)
                try:
                    got = _num(child(n, field).get("Value"))
                except ForgeError:
                    got = 0.0  # unversioned zero is omitted
                if want is not None and abs(float(got) - float(want)) > 1e-3:
                    probs.append(f"spring {bone}.{field} = {got}, expected {want}")
    return probs


# --- JSON access ----------------------------------------------------------------

def _num(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace("+", ""))
    except ValueError:
        return v


def _is_zero(v) -> bool:
    n = _num(v)
    return n is None or n is False or (isinstance(n, float) and n == 0.0)


def cdo(d: dict) -> list:
    for e in d.get("Exports", []):
        if str(e.get("ObjectName", "")).startswith("Default__"):
            data = e.get("Data")
            if not isinstance(data, list):
                raise ForgeError("PHYS_UNPARSED", f"{e.get('ObjectName')} did not parse with the mappings (raw export)",
                                 "check the usmap matches the game build (mrforge sync)")
            return data
    raise ForgeError("NOT_AN_ANIM_BLUEPRINT", "no class default object in this JSON",
                     "only Post_<skin>_Physics / Post_<skin>_Lobby_Physics are physics assets: mrforge extract --physics")


def child(node: dict, name: str) -> dict:
    for q in node.get("Value") or []:
        if isinstance(q, dict) and q.get("Name") == name:
            return q
    raise ForgeError("PHYS_FIELD_MISSING", f"{node.get('Name')} has no field {name!r}",
                     "the extracted JSON does not have the layout the forge expects: mrforge sync, then mrforge extract "
                     "--physics again; if it repeats, report the asset name")


def _walk(v, fn):
    if isinstance(v, dict):
        fn(v)
        if isinstance(v.get("Value"), list):
            for x in v["Value"]:
                _walk(x, fn)
    elif isinstance(v, list):
        for x in v:
            _walk(x, fn)


def _links(node: dict) -> list[int]:
    out = []

    def fn(v):
        if v.get("StructType") in POSE_LINKS:
            for x in v.get("Value") or []:
                if isinstance(x, dict) and x.get("Name") == "LinkID" and isinstance(x.get("Value"), int):
                    out.append(x["Value"])
    for x in node.get("Value") or []:
        _walk(x, fn)
    return out


def anim_nodes(d: dict) -> list[dict]:
    """Anim node properties of the CDO in LinkID order (index = LinkID)."""
    return [p for p in cdo(d) if str(p.get("StructType", "")).startswith("AnimNode_")]


def eval_order(d: dict) -> list[int]:
    """Node indices from the graph input to the Root, following pose links (depth-first, inputs before users)."""
    nodes = anim_nodes(d)
    root = next((i for i, p in enumerate(nodes) if p.get("StructType") == "AnimNode_Root"), None)
    if root is None:
        return list(range(len(nodes)))
    order, seen = [], set()

    def visit(i):
        if i in seen or not (0 <= i < len(nodes)):
            return
        seen.add(i)
        for j in _links(nodes[i]):
            visit(j)
        order.append(i)
    visit(root)
    return order


def _chain_list(node: dict) -> list:
    return child(node, "Chains").get("Value") or []


def roots_of(chain: dict) -> list[str]:
    bs = child(chain, "BoneSettings")
    out = [child(child(bs, "RootBone"), "BoneName").get("Value")]
    for extra in child(bs, "AdditionalRootBones").get("Value") or []:
        try:
            out.append(child(child(extra, "RootBone"), "BoneName").get("Value"))
        except ForgeError:
            pass
    return [r for r in out if r]


def _param_holder(chain: dict, name: str) -> list[dict]:
    """[outer struct, ..., struct holding the field] for a chain parameter."""
    path = PARAMS.get(name)
    if not path:
        raise UsageError(f"unknown physics parameter {name!r}", f"one of: {', '.join(sorted(PARAMS))}")
    cur, chain_of = chain, []
    for p in path:
        cur = child(cur, p)
        chain_of.append(cur)
    return chain_of


def get_param(chain: dict, name: str):
    return _num(child(_param_holder(chain, name)[-1], name).get("Value"))


def set_param(chain: dict, name: str, value) -> None:
    holders = _param_holder(chain, name)
    field = child(holders[-1], name)
    if name in BOOL_PARAMS:
        value = bool(value)
    else:
        value = float(value)
    if _is_zero(field.get("Value")) and not _is_zero(value):
        holders[-1]["OriginalStructHeader"] = None  # the zero mask would keep omitting the field (D25)
    field["Value"] = value
    field["IsZero"] = False


def kawaii_nodes(d: dict) -> list[tuple[int, dict]]:
    return [(i, p) for i, p in enumerate(anim_nodes(d)) if p.get("StructType") == KAWAII]


def listing(d: dict) -> dict:
    nodes = anim_nodes(d)
    order = eval_order(d)
    pos = {i: n for n, i in enumerate(order)}
    out = []
    for i, p in kawaii_nodes(d):
        for ci, ch in enumerate(_chain_list(p)):
            out.append({"node": p["Name"], "link": i, "eval": pos.get(i), "chain": ci, "roots": roots_of(ch),
                        "params": {k: get_param(ch, k) for k in PARAMS}})
    out.sort(key=lambda x: (x["eval"] if x["eval"] is not None else 1 << 30, x["chain"]))
    host = default_host(d)
    types: dict[str, int] = {}
    for p in nodes:
        t = str(p.get("StructType", ""))[len("AnimNode_"):]
        types[t] = types.get(t, 0) + 1
    springs = types.get("SpringBone", 0)
    limits = sum(len(node_limits(p)) for _, p in kawaii_nodes(d))
    return {"anim_nodes": len(nodes), "kawaii_nodes": len(kawaii_nodes(d)), "chains": out,
            "summary": {"chains": len(out), "springs": springs, "collision_limits": limits,
                        "node_types": dict(sorted(types.items()))},
            "simulation": simulation_note(len(out), springs, types),
            "default_host": host, "bones_in_name_map": len(d.get("NameMap", []))}


_PLUMBING = {"Root", "LinkedInputPose", "ConvertLocalToComponentSpace", "ConvertComponentToLocalSpace"}


def simulation_note(chains: int, springs: int, types: dict[str, int]) -> str:
    """One line saying what simulates in an asset; with no chains, that chain and collider edits do nothing there."""
    other = {t: n for t, n in types.items() if t not in _PLUMBING and t not in ("KawaiiPhysics", "SpringBone")}
    rest = ", ".join(f"{n} {t}" for t, n in sorted(other.items())) or "none"
    if chains:
        return f"{chains} KawaiiPhysics chains, {springs} spring bones; other nodes: {rest}"
    return (f"no KawaiiPhysics chains ({springs} spring bones; other nodes: {rest}): cloth here follows the animation, "
            "so phys set / phys limits change nothing in this asset (lobby / hero select: shape cloth in the mesh, "
            "jiggle with phys springs)")


# --- collision limits ------------------------------------------------------------

def _limit_field(el: dict, name: str):
    for q in el.get("Value") or []:
        if isinstance(q, dict) and q.get("Name") == name:
            return q
    return None


def limit_bone(el: dict) -> str | None:
    db = _limit_field(el, "DrivingBone")
    if not db:
        return None
    bn = _limit_field(db, "BoneName")
    v = bn.get("Value") if bn else None
    return str(v) if v else None


def node_limits(node: dict) -> list[dict]:
    """Collision limits of one KawaiiPhysics node: [{type, array, index, bone, radius, length}]."""
    out = []
    for arr, kind in LIMIT_ARRAYS.items():
        prop = _limit_field(node, arr)
        for i, el in enumerate((prop or {}).get("Value") or []):
            if not isinstance(el, dict):
                continue
            row = {"type": kind, "array": arr, "index": i, "bone": limit_bone(el)}
            for f in ("Radius", "Length"):
                q = _limit_field(el, f)
                if q is not None:
                    row[f.lower()] = _num(q.get("Value"))
            out.append(row)
    return out


def limits_listing(d: dict, bones: list[str] | None = None) -> dict:
    """Per KawaiiPhysics node (evaluation order): its chains' roots and its limits (driven by `bones`, globs, when
    given); plus a summary per driving bone."""
    order = {i: n for n, i in enumerate(eval_order(d))}
    nodes, by_bone = [], {}
    for i, p in sorted(kawaii_nodes(d), key=lambda x: order.get(x[0], 1 << 30)):
        lim = [x for x in node_limits(p)
               if bones is None or any(fnmatch.fnmatchcase(x["bone"] or "", b) for b in bones)]
        for x in lim:
            b = by_bone.setdefault(x["bone"] or "(none)", {"capsule": 0, "sphere": 0, "box": 0, "planar": 0, "radius": []})
            b[x["type"]] += 1
            if isinstance(x.get("radius"), float):
                b["radius"].append(x["radius"])
        if lim:
            nodes.append({"node": p["Name"], "chains": [roots_of(ch)[0] if roots_of(ch) else None for ch in _chain_list(p)],
                          "limits": lim})
    for b in by_bone.values():
        r = b.pop("radius")
        b["radius_min"], b["radius_max"] = (min(r), max(r)) if r else (None, None)
        for k in [k for k in ("capsule", "sphere", "box", "planar") if b[k] == 0]:
            del b[k]
    return {"nodes": nodes, "driving_bones": dict(sorted(by_bone.items()))}


def limit_targets(d: dict, bone: str, chain: str | None = None, node: str | None = None) -> list[tuple[str, str, int, dict]]:
    """(node, array, index, element) of the capsule/sphere limits driven by `bone` (glob), on nodes that have a chain
    rooted at `chain` (glob) and, with `node`, on that node only."""
    out = []
    for _, p in kawaii_nodes(d):
        if node and p["Name"] != node:
            continue
        if chain and not any(fnmatch.fnmatchcase(r, chain) for ch in _chain_list(p) for r in roots_of(ch)):
            continue
        for arr in SCALED_LIMITS:
            prop = _limit_field(p, arr)
            for i, el in enumerate((prop or {}).get("Value") or []):
                if isinstance(el, dict) and fnmatch.fnmatchcase(limit_bone(el) or "", bone):
                    out.append((p["Name"], arr, i, el))
    return out


def scale_limits(d: dict, op: dict) -> dict:
    """Multiply the Radius of the limits an op selects (replayed on vanilla at every build, so never twice)."""
    hits = limit_targets(d, op["bone"], op.get("chain"), op.get("node"))
    if not hits:
        bones = sorted(limits_listing(d)["driving_bones"])
        raise ForgeError("PHYS_NO_LIMITS", f"no capsule or sphere limit is driven by {op['bone']!r}"
                         + (f" on nodes with a chain rooted at {op['chain']!r}" if op.get("chain") else ""),
                         f"driving bones with limits here: {', '.join(bones) or 'none'} (mrforge phys limits)")
    scale = float(op["scale"])
    changed = []
    for name, arr, i, el in hits:
        q = _limit_field(el, "Radius")
        if q is None or _is_zero(q.get("Value")):
            continue  # a zero radius stays zero
        q["Value"] = round(float(_num(q["Value"])) * scale, 4)
        q["IsZero"] = False
        changed.append(f"{name}.{arr}[{i}]")
    return {"limits": op["bone"], "scale": scale, "scaled": len(changed), "targets": changed}


def verify_limits(d: dict, expected: dict, ops: list[dict]) -> list[str]:
    """Problems: a limit an op scaled whose radius in d (read back) differs from expected (vanilla with the ops)."""
    probs = []
    lim_ops = [o for o in ops if o.get("op") == "limits"]
    if not lim_ops:
        return probs
    try:
        got = {p["Name"]: p for _, p in kawaii_nodes(d)}
    except ForgeError as e:
        return [e.message]
    for op in lim_ops:
        for name, arr, i, el in limit_targets(expected, op["bone"], op.get("chain"), op.get("node")):
            want = _num((_limit_field(el, "Radius") or {}).get("Value"))
            node = got.get(name)
            prop = _limit_field(node, arr) if node else None
            lst = (prop or {}).get("Value") or []
            have = _num((_limit_field(lst[i], "Radius") or {}).get("Value")) if i < len(lst) else None
            if not isinstance(have, float) or not isinstance(want, float) or abs(have - want) > 1e-3:
                probs.append(f"{name}.{arr}[{i}] ({op['bone']}) radius {have}, expected {want}")
    return probs


def default_host(d: dict) -> str | None:
    """The KawaiiPhysics node evaluated last: a chain there runs after every constraint/rivet node (D24)."""
    nodes = anim_nodes(d)
    ks = [i for i in eval_order(d) if nodes[i].get("StructType") == KAWAII]
    return nodes[ks[-1]]["Name"] if ks else None


def find_node(d: dict, name: str) -> dict:
    for _, p in kawaii_nodes(d):
        if p["Name"] == name:
            return p
    raise ForgeError("PHYS_NODE_NOT_FOUND", f"no KawaiiPhysics node {name!r}", "mrforge phys list shows the nodes")


def select_chains(d: dict, node: str | None = None, bone: str | None = None, chain: int | None = None) -> list[tuple[str, int, dict]]:
    out = []
    for _, p in kawaii_nodes(d):
        if node and p["Name"] != node:
            continue
        for ci, ch in enumerate(_chain_list(p)):
            if chain is not None and ci != chain:
                continue
            if bone and not any(fnmatch.fnmatchcase(r, bone) for r in roots_of(ch)):
                continue
            out.append((p["Name"], ci, ch))
    return out


def add_chain(d: dict, root_bone: str, params: dict, host: str | None = None) -> dict:
    """Append one chain rooted at root_bone to the host node, copied from the host's first chain."""
    host = host or default_host(d)
    if not host:
        raise ForgeError("PHYS_NO_KAWAII_NODE", "this AnimBlueprint has no KawaiiPhysics node to host a chain",
                         "lobby post-process assets often have none; edit the in-match Post_<skin>_Physics instead")
    for name, ci, ch in select_chains(d):
        if root_bone in roots_of(ch):
            raise ForgeError("PHYS_BONE_ALREADY_SIMULATED", f"{root_bone} already roots {name} chain {ci}",
                             f"tune it instead: mrforge phys set --bone {root_bone} <Param> <value>")
    node = find_node(d, host)
    chains = child(node, "Chains")
    if not chains.get("Value"):
        raise ForgeError("PHYS_NO_TEMPLATE", f"{host} has no chain to copy", "pick another --host")
    el = copy.deepcopy(chains["Value"][0])
    el["Name"] = str(len(chains["Value"]))
    bs = child(el, "BoneSettings")
    child(child(bs, "RootBone"), "BoneName")["Value"] = root_bone
    for lst in ("AdditionalRootBones", "ExcludeBones"):
        try:
            child(bs, lst)["Value"] = []
        except ForgeError:
            pass
    for k, v in params.items():
        set_param(el, k, v)
    names = d.setdefault("NameMap", [])
    if root_bone not in names:
        names.append(root_bone)
    chains["Value"].append(el)
    return {"host": host, "chain": int(el["Name"]), "root": root_bone, "params": {k: get_param(el, k) for k in PARAMS}}


# Outlier envelope (warn only; authors sometimes mean it). The forge's own guidance (knowledge quality rule 7: Radius 5,
# Stiffness 0.04) stays inside it. Field report 2026-12-11: Radius 8, Stiffness 0.03, GravityScale 0, DummyBoneLength 0
# on an added chain went unnoticed, and retuning them to `firm` did not change the in-game shape.
OUTLIER_RADIUS = 3 * max(p["Radius"] for p in PRESETS.values())            # 6.0
OUTLIER_STIFFNESS = 0.5 * min(p["Stiffness"] for p in PRESETS.values())    # 0.02


def outlier_warnings(params: dict, added: bool) -> list[str]:
    """Warnings for chain parameters far outside every preset; `added`: the params of a new chain (add-chain)."""
    out = []
    r, s = params.get("Radius"), params.get("Stiffness")
    if isinstance(r, (int, float)) and not isinstance(r, bool) and r > OUTLIER_RADIUS:
        out.append(f"Radius {r:g} is over 3x every preset ({OUTLIER_RADIUS:g}); a large collision radius pushes the "
                   "chain off the body")
    if isinstance(s, (int, float)) and not isinstance(s, bool) and s < OUTLIER_STIFFNESS:
        out.append(f"Stiffness {s:g} is under half the softest preset ({OUTLIER_STIFFNESS:g}); the bones barely "
                   "return to the animated pose")
    if added:
        for k in ("GravityScale", "DummyBoneLength"):
            if k in params and isinstance(params[k], (int, float)) and params[k] == 0:
                out.append(f"{k} 0 on an added chain: every preset sets it (" +
                           ", ".join(f"{n} {p[k]:g}" for n, p in PRESETS.items()) + ")")
    if out:
        out.append("warn only, the edit is recorded; presets: mrforge phys presets")
    return out


def parse_params(pairs: list[str] | None, preset: str | None) -> dict:
    if preset and preset not in PRESETS:
        raise UsageError(f"unknown preset {preset!r}", f"one of: {', '.join(PRESETS)}")
    out = dict(PRESETS[preset]) if preset else {}
    for pr in pairs or []:
        if "=" not in pr:
            raise UsageError(f"{pr!r} is not Param=value", "e.g. --param Damping=0.2")
        k, v = pr.split("=", 1)
        k = k.strip()
        if k not in PARAMS:
            raise UsageError(f"unknown physics parameter {k!r}", f"one of: {', '.join(sorted(PARAMS))}")
        if k in BOOL_PARAMS:
            out[k] = v.strip().lower() in ("1", "true", "yes", "on")
            continue
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = math.nan
        if not math.isfinite(out[k]):
            raise UsageError(f"{pr!r}: {k} needs a finite number", f"e.g. --param {k}=0.2")
    return out


# --- ops (recorded, re-applied on build) -------------------------------------------

def ops_path(root: Path) -> Path:
    return Path(root) / "work" / "phys_ops.json"


def load_ops(root: Path) -> dict:
    return load_json(ops_path(root), {"assets": {}})


def apply_ops(d: dict, ops: list[dict]) -> list[dict]:
    done = []
    for op in json_ops(ops):
        if op["op"] == "add_chain":
            done.append(add_chain(d, op["root"], op.get("params", {}), op.get("host")))
        elif op["op"] == "set":
            hits = select_chains(d, op.get("node"), op.get("bone"), op.get("chain"))
            if not hits:
                raise ForgeError("PHYS_NO_MATCH", f"no chain matches {op}", "mrforge phys list")
            for name, ci, ch in hits:
                set_param(ch, op["param"], op["value"])
            done.append({"set": op["param"], "value": op["value"], "chains": [f"{n}[{c}]" for n, c, _ in hits]})
        elif op["op"] == "limits":
            done.append(scale_limits(d, op))
        else:
            raise ForgeError("PHYS_BAD_OP", f"unknown op {op.get('op')}",
                             "work/phys_ops.json was edited by hand or by a newer forge: mrforge phys reset <asset> and "
                             "redo the edit (ops: add_chain, set, limits, springs)")
    return done


def verify(d: dict, ops: list[dict], expected: dict | None = None) -> list[str]:
    """Problems: an op whose result is not in d (d = JSON read back from a built asset). Limit scales are relative,
    so they are checked against `expected` (the edited JSON the asset was built from); without it they are skipped.

    Chain parameters are compared with their final value: the ops are folded in recorded order, so a `set` after an
    `add_chain` (same chain) wins over the preset value the chain was added with (field report 2026-12-11)."""
    probs = []
    ops = json_ops(ops)
    if not ops:
        return []
    try:
        chains = select_chains(d)
    except ForgeError as e:
        return [e.message]
    if expected is not None:
        probs += verify_limits(d, expected, ops)
    added_at = {op["root"]: i for i, op in enumerate(ops) if op["op"] == "add_chain"}
    want: dict[tuple[str, int], dict] = {}  # (node, chain index) -> {param: final value}
    handles: dict[tuple[str, int], dict] = {}
    for i, op in enumerate(ops):
        if op["op"] == "limits":
            continue
        if op["op"] == "add_chain":
            hits = [(n, c, ch) for n, c, ch in chains if op["root"] in roots_of(ch)]
            if not hits:
                probs.append(f"chain rooted at {op['root']} missing")
                continue
            params = op.get("params", {})
        else:
            # A chain added by a later op did not exist when this set ran at build time: it does not count here.
            hits = [(n, c, ch) for n, c, ch in select_chains(d, op.get("node"), op.get("bone"), op.get("chain"))
                    if not any(added_at.get(r, -1) > i for r in roots_of(ch))]
            if not hits:
                probs.append(f"no chain matches {op.get('node') or ''}{op.get('bone') or ''}")
                continue
            params = {op["param"]: op["value"]}
        for n, c, ch in hits:
            want.setdefault((n, c), {}).update(params)
            handles[(n, c)] = ch
    for (n, c), params in want.items():
        ch = handles[(n, c)]
        for k, value in params.items():
            got = get_param(ch, k)
            ok = (bool(got) == bool(value)) if k in BOOL_PARAMS else (isinstance(got, float) and abs(got - float(value)) < 1e-4)
            if not ok:
                probs.append(f"{n}[{c}].{k} = {got}, expected {value}")
    return probs


def record(root: Path, lock: dict, asset: str | None, op: dict) -> list[dict]:
    """Validate an op against the current state of each target asset, then store it."""
    keys = resolve_keys(lock, asset, editor=op["op"] in EDITOR_OPS)
    ops = load_ops(root)
    out = []
    for key in keys:
        have = ops["assets"].get(key, [])
        if (op["op"] in EDITOR_OPS and json_ops(have)) or (op["op"] not in EDITOR_OPS and editor_ops(have)):
            raise ForgeError("PHYS_ROUTE_MIX", f"{key} already has {'chain' if json_ops(have) else 'spring'} edits",
                             "one asset is edited either by JSON chains (add-chain/set) or rebuilt with springs; "
                             f"mrforge phys reset {key} first")
        if op["op"] in EDITOR_OPS:
            dup = [b for b in op["bones"] if any(b in o["bones"] for o in editor_ops(have))]
            if dup:
                raise ForgeError("PHYS_BONE_ALREADY_SIMULATED", f"springs already on {dup}", f"mrforge phys reset {key}")
            ops["assets"].setdefault(key, []).append(op)
            out.append({"asset": key, "result": [{"springs": op["bones"], "params": op["params"]}]})
            continue
        d = base_json(root, lock, key)
        if op["op"] == "limits":  # the same selector again replaces its scale (idempotent), it does not compound
            have = [o for o in have if not (o["op"] == "limits" and same_limit_selector(o, op))]
        apply_ops(d, have)  # earlier ops first: a bone added before can be tuned now
        res = apply_ops(d, [op])
        ops["assets"][key] = have + [op]
        out.append({"asset": key, "result": res})
    save_json(ops_path(root), ops)
    return out


def same_limit_selector(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in ("bone", "chain", "node"))


def resolve_keys(lock: dict, asset: str | None, editor: bool = False) -> list[str]:
    ph = lock.get("physics", {})
    if not ph:
        raise ForgeError("PHYSICS_NOT_EXTRACTED", "no physics asset extracted", "mrforge extract --physics")
    if not asset and editor:
        lobby = [k for k in ph if k.endswith("_Lobby_Physics")]
        if not lobby:
            raise ForgeError("PHYS_NO_LOBBY_ASSET", "no lobby post-process asset extracted",
                             "mrforge extract --physics; if the skin has none (its lobby mesh uses no post-process "
                             "blueprint), mrforge phys springs --new-lobby ... builds one (needs mesh export --lobby)")
        return lobby
    if not asset:
        with_kawaii = [k for k, v in ph.items() if v.get("kawaii_nodes")]
        if not with_kawaii:
            raise ForgeError("PHYS_NO_KAWAII_NODE", "no extracted physics asset has KawaiiPhysics nodes",
                             "mrforge phys list shows what each asset contains")
        return with_kawaii
    hits = [k for k in ph if k == asset or k.lower() == asset.lower() or fnmatch.fnmatchcase(k, asset)]
    if not hits:
        raise ForgeError("PHYSICS_NOT_EXTRACTED", f"no extracted physics asset matches {asset!r}",
                         f"extracted: {', '.join(sorted(ph))}")
    return sorted(hits)


def base_json(root: Path, lock: dict, key: str) -> dict:
    rec = lock["physics"][key]
    if rec.get("new"):
        raise ForgeError("PHYS_NEW_ASSET_SPRINGS_ONLY", f"{key} is a new post-process blueprint (no vanilla graph): it takes "
                         "springs only", f"mrforge phys springs --asset {key} ...")
    return load_json(Path(root) / rec["work_json"])


def lobby_key(m: dict) -> str:
    return f"Post_{m['skin_id']}_Lobby_Physics"


def match_key(m: dict) -> str:
    return f"Post_{m['skin_id']}_Physics"


def new_lobby_record(m: dict, key: str | None = None) -> dict:
    """Lock record of a post-process blueprint the skin does not have (lobby by default, or the in-match one with
    key=match_key): built at its conventional path from springs only, and assigned to its mesh at build time."""
    pkg = f"Marvel/Content/Marvel/Characters/{m['hero_id']}/{m['skin_id']}/{key or lobby_key(m)}.uasset"
    return {"package": pkg, "new": True, "kawaii_nodes": 0, "chains": 0, "anim_nodes": 0}


def new_lobby_targets(lock: dict, ops: dict) -> dict[str, str]:
    """{asset key: package} of new post-process blueprints (lobby or in-match) that have springs to build."""
    return {k: r["package"] for k, r in lock.get("physics", {}).items()
            if r.get("new") and editor_ops(ops.get(k, []))}


def apply(root: Path, lock: dict, key: str) -> dict:
    d = base_json(root, lock, key)
    apply_ops(d, load_ops(root)["assets"].get(key, []))
    return d
