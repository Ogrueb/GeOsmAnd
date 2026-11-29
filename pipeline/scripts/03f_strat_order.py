#!/usr/bin/env python3
"""Add stratigraphic order (the unit above, the unit below, thickness) to rock units.

Data: Macrostrat's regional stratigraphic columns (macrostrat.org, CC BY 4.0).
These are separate from its geologic maps: each column covers 20,000 to
45,000 km² and lists its units in order, with thickness and the units directly
above and below. Two requests (the column outlines, then the units of every
column touching the box) are cached, so a rebuild fetches nothing.

What goes on a unit is plain text for the tap card, the same for every polygon
of a formation in one column, e.g.

  Above: a gap in the record, then Lytle Sandstone Member (9 to 14 m)
  Below: Ralston Creek Formation (25 to 40 m)
  Thickness: 80 to 95 m
  Order from Macrostrat's Western Denver Basin column, a regional summary, not measured here

The four parts become separate " | " parts of the unit's description.

How the join works:
  * Each polygon goes to the column that contains a point inside it. If its
    formation isn't in that column, the nearest other columns (within about
    25 km) are tried, and the card names the column that matched.
  * Names are reduced to the same keys as the fossil join (03d_fossils.py):
    "Morrison Formation" and "Morrison Fm" meet. A map unit's strat_name parts
    (or, failing that, its name parts) are looked up among the column's unit,
    formation and member names, then among its group names.
  * An age check stops matches between units that share a name but not an age:
    a column unit must overlap the map unit's age range, with 20 Myr of slack.
    The slack is wide because some map units carry rough ages (a Niobrara
    polygon dated 95 to 97 Ma, a Dakota Group one 130 to 134 Ma), and within
    one column a shared name rarely means a different unit.
  * A member or part not in the column ("Upper unit of the Pierre Shale",
    "Parachute Creek Member of the Green River Formation") falls back to its
    formation. The card then says the order is that of the whole formation,
    and leaves the thickness out.
  * A map unit of several formations ("Morrison and Ralston Creek Formations")
    takes the top of the youngest and the base of the oldest, and its
    thickness is the sum of theirs.
  * Above and below: the column's own links (units_above, units_below). Where
    a column section ends, the next unit up or down in the column is used, and
    a break of more than 1 Myr is shown as "a gap in the record".
  * Only units classed sedimentary are joined (03_enrich.py puts deposits
    younger than 2.6 Ma in unconsolidated): order has no meaning for granite,
    gneiss or surficial deposits, and the columns are sedimentary. A match
    made only of Quaternary column units is dropped too.
  * Thickness is left out when one of a combined unit's formations is not in
    the column, or when the matched units sit side by side rather than stacked.

Tags added to the unit: strat_order (the card text, " | " separated) and
strat_col (the column name, for checking the join).

Usage:
  03f_strat_order.py --bbox W S E N --cache raw/<name> \
                     work/enriched.geojson work/enriched.geojson [--report out/strat_report.txt]
Input and output may be the same file. Exit 2 if Macrostrat cannot be reached
and there is no cache.
"""
import argparse, importlib.util, json, os, re, sys, time
from collections import Counter, defaultdict
from osgeo import ogr
from fcio import iter_features, write_features

API = os.environ.get("MACROSTRAT_API", "https://macrostrat.org/api/v2")
UA = "geology-obf-builder/1.0 (OsmAnd offline geology map)"
HERE = os.path.dirname(os.path.abspath(__file__))

# the same name keys as the fossil join
_spec = importlib.util.spec_from_file_location("fossils03d", os.path.join(HERE, "03d_fossils.py"))
_f = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_f)
key, parts = _f.key, _f.parts

GAP_MYR = 1.0       # a break longer than this between two units is a gap
NEAR_DEG = 0.25     # fallback columns within this distance of the polygon's point
ABBR = [(r"\bFm\b", "Formation"), (r"\bMbr\b", "Member"), (r"\bGp\b", "Group"),
        (r"\bSGp\b", "Supergroup"), (r"\bSs\b", "Sandstone"), (r"\bSh\b", "Shale"),
        (r"\bLs\b", "Limestone"), (r"\bCgl\b", "Conglomerate")]


# --- fetch ------------------------------------------------------------------
def get(path, params, cache, pause):
    if os.path.exists(cache) and os.path.getsize(cache) > 0:
        return json.load(open(cache))
    import requests
    for attempt in range(4):
        try:
            r = requests.get(f"{API}/{path}", params=params, timeout=300, headers={"User-Agent": UA})
            if r.status_code == 200:
                d = r.json().get("success", {}).get("data")
                if d is None:
                    sys.exit(f"Macrostrat {path} answered without success.data; its API may have changed.")
                os.makedirs(os.path.dirname(cache) or ".", exist_ok=True)
                json.dump(d, open(cache + ".tmp", "w"))
                os.replace(cache + ".tmp", cache)
                return d
            print(f"Macrostrat {path}: HTTP {r.status_code}, retrying", file=sys.stderr)
        except requests.RequestException as ex:
            print(f"Macrostrat {path}: {ex}, retrying", file=sys.stderr)
        time.sleep(pause * 4 ** attempt)
    print("Could not reach Macrostrat's column API. Rerun later, or build with --no-strat.", file=sys.stderr)
    sys.exit(2)


def load_columns(bbox, cache, pause):
    w, s, e, n = bbox
    fc = get("columns", {"project_id": 1, "status_code": "active", "format": "geojson"},
             os.path.join(cache, "strat_columns.json"), pause)
    box = ogr.CreateGeometryFromWkt(f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))")
    cols = {}
    for f in fc["features"]:
        g = ogr.CreateGeometryFromJson(json.dumps(f["geometry"]))
        if g is not None and g.Intersects(box):
            cols[f["properties"]["col_id"]] = {"name": f["properties"]["col_name"], "geom": g,
                                               "env": g.GetEnvelope()}
    if not cols:
        return cols
    ids = ",".join(str(c) for c in sorted(cols))
    units = get("units", {"col_id": ids, "response": "long"},
                os.path.join(cache, "strat_units.json"), pause)
    for u in units:
        if u["col_id"] in cols:
            cols[u["col_id"]].setdefault("units", []).append(u)
    for cid, c in list(cols.items()):
        if not c.get("units"):
            del cols[cid]
            continue
        index_column(c)
    return cols


# --- one column -------------------------------------------------------------
def index_column(c):
    c["by_id"] = {u["unit_id"]: u for u in c["units"]}
    c["unit_keys"], c["group_keys"] = defaultdict(list), defaultdict(list)
    for u in c["units"]:
        for f in ("unit_name", "strat_name_long", "Fm", "Mbr"):
            k = key(u.get(f) or "")
            if k and u["unit_id"] not in c["unit_keys"][k]:
                c["unit_keys"][k].append(u["unit_id"])
        for f in ("Gp", "SGp"):
            k = key(u.get(f) or "")
            if k and u["unit_id"] not in c["group_keys"][k]:
                c["group_keys"][k].append(u["unit_id"])


def long_name(u):
    n = u.get("strat_name_long") or ""
    if not n:
        n = u.get("unit_name") or ""
        for a, b in ABBR:
            n = re.sub(a, b, n)
    if not n or n.lower() == "unnamed":
        return "Precambrian rocks" if u["b_age"] > 541 else "an unnamed unit"
    return n


def thick(units):
    lo = sum(u.get("min_thick") or 0 for u in units)
    hi = sum(u.get("max_thick") or 0 for u in units)
    if not hi:
        return ""
    f = lambda x: f"{x:,.0f}"
    if lo == hi:
        return f"about {f(hi)} m"
    return f"up to {f(hi)} m" if not lo else f"{f(lo)} to {f(hi)} m"


def overlap(a, b):
    """Two column units side by side in time (lateral equivalents, or one inside the other)."""
    return a["t_age"] < b["b_age"] - 0.01 and b["t_age"] < a["b_age"] - 0.01


def neighbours(c, S, side):
    """Units directly above (side='above') or below the set S, plus whether a gap separates them."""
    ids = {u["unit_id"] for u in S}
    linked = set()
    for u in S:
        for i in u.get(f"units_{side}") or []:
            if i and i not in ids and i in c["by_id"]:
                linked.add(i)
    # a unit linked both above and below S sits inside it (a tongue or member): not a neighbour
    other = "below" if side == "above" else "above"
    inside = {i for u in S for i in (u.get(f"units_{other}") or [])}
    linked -= inside
    if side == "above":
        edge = min(u["t_age"] for u in S)
        # only units at or above the top of S (a combined map unit's own links can point inside it)
        cand = [c["by_id"][i] for i in linked if c["by_id"][i]["b_age"] <= edge + 0.5]
        if not cand:   # top of a section: the next younger unit in the column
            younger = [u for u in c["units"] if u["unit_id"] not in ids and u["b_age"] <= edge + 0.01]
            if younger:
                b = max(u["b_age"] for u in younger)
                cand = [u for u in younger if abs(u["b_age"] - b) < 0.01]
        gap = bool(cand) and edge - max(u["b_age"] for u in cand) > GAP_MYR
    else:
        edge = max(u["b_age"] for u in S)
        cand = [c["by_id"][i] for i in linked if c["by_id"][i]["t_age"] >= edge - 0.5]
        if not cand:
            older = [u for u in c["units"] if u["unit_id"] not in ids and u["t_age"] >= edge - 0.01]
            if older:
                t = min(u["t_age"] for u in older)
                cand = [u for u in older if abs(u["t_age"] - t) < 0.01]
        gap = bool(cand) and min(u["t_age"] for u in cand) - edge > GAP_MYR
    cand.sort(key=lambda u: (-(u.get("max_thick") or 0), u["unit_id"]))
    return cand, gap


def describe(cand, gap, side):
    if not cand:
        return "nothing younger in the column" if side == "above" else "nothing older in the column"
    names = []
    for u in cand[:3]:
        t = thick([u])
        names.append(long_name(u) + (f" ({t})" if t else ""))
    txt = " or ".join(names) + (" and others" if len(cand) > 3 else "")
    return ("a gap in the record, then " + txt) if gap else txt


def match(c, keys, t_age, b_age, slack):
    """Column units for the map unit's names; also whether every name found one."""
    found, all_found = [], True
    for k in keys:
        n = len(found)
        ids = c["unit_keys"].get(k) or c["group_keys"].get(k) or []
        for i in ids:
            u = c["by_id"][i]
            if None not in (t_age, b_age) and (u["t_age"] > b_age + slack or u["b_age"] < t_age - slack):
                continue
            if u not in found:
                found.append(u)
        if len(found) == n:
            all_found = False
    return found, all_found


def order_text(c, S, complete=True, whole=None):
    above, gap_a = neighbours(c, S, "above")
    below, gap_b = neighbours(c, S, "below")
    out = [f"Above: {describe(above, gap_a, 'above')}", f"Below: {describe(below, gap_b, 'below')}"]
    # sum thicknesses only for units stacked one on another, not side by side,
    # and only when every formation of the map unit is in the column
    if complete and not any(overlap(a, b) for i, a in enumerate(S) for b in S[i + 1:]):
        t = thick(S)
        if t:
            out.append(f"Thickness: {t}")
    of = f"Order of the {whole} as a whole, from" if whole else "Order from"
    out.append(f"{of} Macrostrat's {c['name']} column, a regional summary, not measured here")
    return " | ".join(out)


def to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    ap.add_argument("--cache", required=True, help="folder for the two Macrostrat downloads")
    ap.add_argument("--pause", type=float, default=2.0)
    ap.add_argument("--slack", type=float, default=20.0, help="Myr of slack in the age check")
    ap.add_argument("--report", help="write a join report here")
    ap.add_argument("src")
    ap.add_argument("out")
    a = ap.parse_args()

    cols = load_columns(a.bbox, a.cache, a.pause)
    print(f"Macrostrat columns touching the box: {len(cols)} "
          f"({sum(len(c['units']) for c in cols.values())} units)")

    stats = Counter()
    area = Counter()
    used = Counter()
    missed = Counter()
    cache = {}

    def column_order(pt):
        x, y = pt.GetX(), pt.GetY()
        inside, near = [], []
        for cid, c in cols.items():
            e = c["env"]
            if e[0] - NEAR_DEG <= x <= e[1] + NEAR_DEG and e[2] - NEAR_DEG <= y <= e[3] + NEAR_DEG:
                d = c["geom"].Distance(pt)
                if d == 0:
                    inside.append(cid)
                elif d <= NEAR_DEG:
                    near.append((d, cid))
        return inside + [cid for _, cid in sorted(near)]

    def tag(f):
        p = f["properties"]
        p["strat_order"] = p["strat_col"] = ""   # every feature gets the columns, so 04_normalise can select them
        stats["units"] += 1
        # sedimentary units only: the columns are sedimentary, and a gneiss or
        # granite matched by a generic name would get a meaningless order
        if p.get("kind", "unit") != "unit" or p.get("geology_class") != "sedimentary":
            return f
        names = [k for k in (key(x) for x in parts(p.get("strat_name"))) if k]
        if not names:
            names = [k for k in (key(x) for x in parts(p.get("name"))) if k]
        if not names:
            return f
        # the formation a member or part belongs to: "Upper unit of the Pierre Shale" -> "pierre"
        parents = {}
        for x in parts(p.get("strat_name") or p.get("name")):
            m = re.search(r"\bof (?:the )?(.+)$", x.strip(), re.I)
            if m and key(m.group(1)):
                parents.setdefault(key(m.group(1)), m.group(1).strip())
        g = ogr.CreateGeometryFromJson(json.dumps(f["geometry"])) if f.get("geometry") else None
        if g is None or g.IsEmpty():
            return f
        sed_area = g.GetArea()
        stats["named"] += 1
        area["named"] += sed_area
        pt = g.PointOnSurface()
        if pt is None:
            return f
        am = p.get("age_ma") or ""
        t_age, b_age = (to_float(x) for x in am.split("-", 1)) if am.count("-") == 1 else (None, None)
        label = p.get("strat_name") or p.get("name")
        for cid in column_order(pt):
            ck = (cid, tuple(names), tuple(parents), t_age, b_age)
            if ck not in cache:
                c = cols[cid]
                S, complete = match(c, list(dict.fromkeys(names)), t_age, b_age, a.slack)
                whole = None
                if not S and parents:
                    S, _ = match(c, list(parents), t_age, b_age, a.slack)
                    complete = False
                    whole = " and ".join(parents.values())
                if S and all(u["b_age"] <= 2.6 for u in S):
                    S = []   # surficial deposits: no order
                cache[ck] = order_text(c, S, complete, whole) if S else ""
            if cache[ck]:
                p["strat_order"] = cache[ck]
                p["strat_col"] = cols[cid]["name"]
                stats["matched"] += 1
                area["matched"] += sed_area
                used[(cols[cid]["name"], label)] += 1
                return f
        missed[label] += 1
        return f

    if cols:
        write_features(a.out + ".tmp", (tag(f) for f in iter_features(a.src)))
        os.replace(a.out + ".tmp", a.out)
    else:
        print("No Macrostrat column touches the box; nothing added.")

    pct = 100 * area["matched"] / max(area["named"], 1e-12)
    lines = [
        f"units: {stats['units']}; sedimentary with a formation name: {stats['named']}",
        f"units with stratigraphic order: {stats['matched']} "
        f"({pct:.0f}% of their area)",
        "",
        "Matched (column, map unit name, polygons):",
    ]
    lines += [f"  {cn:30} {nm[:60]:60} {n:6}" for (cn, nm), n in used.most_common()]
    lines += ["", "Named units not matched (polygons):"]
    lines += [f"  {nm[:80]:80} {n:6}" for nm, n in missed.most_common()]
    print("\n".join(lines[:2]))
    if a.report:
        open(a.report, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
