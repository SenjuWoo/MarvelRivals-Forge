"""Seam test for `mrforge mesh check`: places where a mesh tears when bones move apart.

Pure Python (no bpy, no numpy): mesh_tool.py imports it inside Blender to collect the data, mrforge imports it to
judge the data against vanilla. Positions are Blender world space in metres.

Field case (skin 1032304, 2026-12-04): a cut-up chest passed every other check and tore in game when the chest
jiggled: 27 coincident vertices carried different breast-bone weights and the skin had 312 open edges where the
vanilla import had 118. The accepted rebuild had 0 such vertices on the chest.
"""
from __future__ import annotations

import math
from collections import Counter

VERSION = 3          # bump when the collected data changes: cached vanilla baselines are then recomputed
TOL = 0.00005        # 0.05 mm: vertices this close are one point of the surface
# Largest per-bone weight difference that still moves together. Chosen on the field meshes (1032304 game mesh): on
# the soft-tissue/jiggle bones the vanilla import and the accepted mesh have 0 groups over 0.02 and the torn one 12
# (7 over 0.1), so jiggle bones use 0.02. Other bones barely move apart and vanilla itself has 76 groups over 0.02 (14
# over 0.1, mostly the skirt), so they are reported (warnings) only over 0.1.
SOFT_THRESHOLD = 0.02
THRESHOLD = 0.1
COLLECT = min(SOFT_THRESHOLD, THRESHOLD)  # what Blender records; evaluate() applies the two thresholds
WEIGHT_MIN = 1e-4    # weights below this are noise
EDGE_BONE_MIN = 0.05  # a bone counts for an open edge when an end vertex carries at least this weight
SKIN_TOKENS = ("body", "skin")
REGION_ORDER = ("chest", "butt", "thighs", "physics")


def is_skin(slot: str) -> bool:
    s = slot.lower()
    return any(t in s for t in SKIN_TOKENS)


def coincident_groups(points, tol: float = TOL) -> list[list[int]]:
    """Groups (2+ vertex indices) of points within tol of each other, chained (union-find over a tol grid).

    Near-linear on degenerate input too (a hidden part collapsed to a speck: ~90k vertices in a few cells): a cell
    whose points are already one component is checked once per new point, not point by point."""
    parent = list(range(len(points)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cells: dict = {}   # cell -> its points
    single: dict = {}  # cell -> True while every point of the cell is in one component
    t2 = tol * tol
    for i, (x, y, z) in enumerate(points):
        cx, cy, cz = math.floor(x / tol), math.floor(y / tol), math.floor(z / tol)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    c = (cx + dx, cy + dy, cz + dz)
                    pts = cells.get(c)
                    if not pts:
                        continue
                    one = single[c]
                    if one and find(pts[0]) == find(i):
                        continue  # the whole cell is already in i's component
                    for j in pts:
                        px, py, pz = points[j]
                        if (px - x) ** 2 + (py - y) ** 2 + (pz - z) ** 2 <= t2:
                            a, b = find(i), find(j)
                            if a != b:
                                parent[a] = b
                            if one:
                                break  # one hit joins the whole single-component cell
        c = (cx, cy, cz)
        pts = cells.get(c)
        if pts is None:
            cells[c], single[c] = [i], True
        else:
            single[c] = single[c] and find(pts[0]) == find(i)
            pts.append(i)
    out: dict = {}
    for i in range(len(points)):
        out.setdefault(find(i), []).append(i)
    return [g for g in out.values() if len(g) > 1]


def weight_diff(a: dict, b: dict) -> tuple[float, dict]:
    """Largest per-bone weight difference and every bone's difference."""
    diffs = {k: abs(a.get(k, 0.0) - b.get(k, 0.0)) for k in set(a) | set(b)}
    return (max(diffs.values()) if diffs else 0.0), diffs


def _rw(w: dict) -> dict:
    return {k: round(v, 3) for k, v in sorted(w.items(), key=lambda kv: -kv[1])}


def mismatches(groups, weights, slots_of, points, threshold: float = COLLECT) -> list[dict]:
    """One record per coincident group in which some vertex pair differs by more than threshold on a bone.

    weights[i]: {bone: weight}; slots_of[i]: slot names of the faces using vertex i. diffs holds each bone's largest
    difference over every pair of the group (a skin-skin-cloth group can tear on one bone between one pair and on
    another bone between another); weights shows the most different pair. A bone's largest pair difference is its
    range (max - min, a missing bone weighing 0), so a group costs O(size x bones), not O(size^2)."""
    out = []
    for g in groups:
        bones = sorted({k for v in g for k in weights[v]})
        worst: dict = {}
        best = (0.0, None, None)
        for k in bones:
            hi = lo = None
            for v in g:
                w = weights[v].get(k, 0.0)
                if hi is None or w > hi[0]:
                    hi = (w, v)
                if lo is None or w < lo[0]:
                    lo = (w, v)
            r = hi[0] - lo[0]
            if r > 0.0:
                worst[k] = r
            if r > best[0]:
                best = (r, hi[1], lo[1])
        d, i, j = best
        if i is None or d <= threshold:
            continue
        if g.index(j) < g.index(i):
            i, j = j, i
        over = {k: round(v, 3) for k, v in worst.items() if v > threshold}
        out.append({"pos": [round(c, 4) for c in points[i]], "d": round(d, 3), "bones": sorted(over), "diffs": over,
                    "slots": sorted({sl for v in g for sl in slots_of[v]}),
                    "weights": [_rw(weights[i]), _rw(weights[j])]})
    return out


def lone_edges(edges, partnered: set, weights, points, slot_names) -> list[dict]:
    """Open edges (one face) of skin slots without a coincident partner vertex on both ends: holes in the skin.

    edges: (vertex a, vertex b, slot index of its face); partnered: vertices in a coincident group."""
    out = []
    for a, b, s in edges:
        slot = slot_names[s] if 0 <= s < len(slot_names) else str(s)
        if not is_skin(slot) or (a in partnered and b in partnered):
            continue
        bones = sorted({k for v in (a, b) for k, w in weights[v].items() if w >= EDGE_BONE_MIN})
        out.append({"slot": slot, "pos": [round((p + q) / 2, 4) for p, q in zip(points[a], points[b])], "bones": bones})
    return out


# --- judging (mrforge side) ----------------------------------------------------------------------------------------

def region_of(bones, soft: dict) -> str:
    """The soft-tissue region a set of bones touches (chest before butt before thighs before physics), else other."""
    hit = {soft[b] for b in bones if b in soft}
    return next((r for r in REGION_ORDER if r in hit), next(iter(sorted(hit)), "other"))


def _mkey(r: dict) -> tuple:
    """Identity of a mismatch that survives moving vertices: its slots and its two weight sets."""
    w = sorted(tuple(sorted((k, round(v, 2)) for k, v in x.items())) for x in r["weights"])
    return tuple(r["slots"]), tuple(w)


def new_records(current: list[dict], vanilla: list[dict], key) -> tuple[list[dict], int]:
    """Records of current that vanilla does not have (multiset difference by key), and how many were inherited."""
    left = Counter(key(r) for r in vanilla)
    out, inherited = [], 0
    for r in current:
        k = key(r)
        if left[k] > 0:
            left[k] -= 1
            inherited += 1
        else:
            out.append(r)
    return out, inherited


def judge(records: list[dict], soft: dict) -> list[dict]:
    """Recorded mismatches that count: a soft bone differing by more than SOFT_THRESHOLD (region = its region), else
    any bone by more than THRESHOLD (region "other"). bones then lists only the bones that made it count."""
    out = []
    for r in records:
        diffs = r.get("diffs") or weight_diff(*r["weights"])[1]
        sb = sorted(b for b, v in diffs.items() if b in soft and v > SOFT_THRESHOLD)
        if sb:
            out.append(dict(r, region=region_of(sb, soft), bones=sb))
        elif r["d"] > THRESHOLD:
            out.append(dict(r, region="other", bones=sorted(b for b, v in diffs.items() if v > THRESHOLD)))
    return out


def evaluate(current: dict, vanilla: dict, soft: dict, worst: int = 5) -> dict:
    """Judge an edited mesh's seam data against the vanilla import's.

    soft: bone -> region for the soft-tissue/jiggle bones (with their children). Returns report, problems (new
    mismatches on soft bones: the mesh tears when they jiggle) and warnings (other new mismatches, new holes)."""
    cur_m = judge(current.get("mismatches", []), soft)
    van_m = judge(vanilla.get("mismatches", []), soft)
    new_m, inherited = new_records(cur_m, van_m, _mkey)
    by = Counter((r["region"], " / ".join(r["slots"])) for r in new_m)
    van_by = Counter((r["region"], " / ".join(r["slots"])) for r in van_m)
    new_m.sort(key=lambda r: (r["region"] == "other", -r["d"]))

    def ekey(e):
        return e["slot"], region_of(e["bones"], soft)
    cur_e = Counter(ekey(e) for e in current.get("lone_skin_edges", []))
    van_e = Counter(ekey(e) for e in vanilla.get("lone_skin_edges", []))
    edges = [{"slot": s, "region": r, "count": n, "vanilla": van_e.get((s, r), 0)} for (s, r), n in sorted(cur_e.items())]
    new_edges = [e for e in edges if e["count"] > e["vanilla"]]
    edge_pos = [e for e in current.get("lone_skin_edges", []) if ekey(e) in {(x["slot"], x["region"]) for x in new_edges}]

    problems, warnings = [], []
    for (region, slots), n in sorted(by.items(), key=lambda kv: (kv[0][0] == "other", -kv[1])):
        bones = sorted({b for r in new_m if (r["region"], " / ".join(r["slots"])) == (region, slots) for b in r["bones"]})[:6]
        line = (f"seam: {n} coincident vertex groups in {slots} carry different weights on {', '.join(bones)} "
                f"(vanilla has {van_by.get((region, slots), 0)} there)")
        if region == "other":
            warnings.append(line)
        else:
            problems.append(line + f": they tear apart when the {region} bones move")
    for e in new_edges:
        warnings.append(f"seam: {e['count'] - e['vanilla']} more open skin edges without a partner in {e['slot']} "
                        f"({e['region']}) than vanilla ({e['vanilla']}): holes show when the skin moves, unless "
                        "they are under tight cloth on purpose")
    report = {"tolerance_mm": TOL * 1000, "threshold_soft_bones": SOFT_THRESHOLD, "threshold_other_bones": THRESHOLD,
              "coincident_groups": current.get("coincident_groups"),
              "mismatches": {"total": len(cur_m), "same_as_vanilla": inherited, "new": len(new_m),
                             "new_on_soft_bones": sum(1 for r in new_m if r["region"] != "other"),
                             "by_region": [{"region": r, "slots": s, "count": n, "vanilla": van_by.get((r, s), 0)}
                                           for (r, s), n in sorted(by.items())]},
              "worst": [{k: r.get(k) for k in ("region", "pos", "d", "bones", "slots", "weights")} for r in new_m[:worst]],
              "lone_skin_edges": {"by_slot": edges, "new": sum(e["count"] - e["vanilla"] for e in new_edges),
                                  "examples": [{"pos": e["pos"], "slot": e["slot"]} for e in edge_pos[:3]]}}
    return {"report": report, "problems": problems, "warnings": warnings}
