#!/usr/bin/env python3
"""Place reference points, fill each with images, write GPX with credits.

  place.py FEATURES.pkl CATALOGUE.csv OUTDIR [options]

Step 1, place the points
  * site, line and area images get fixed points (a line gets both ends and its
    midpoint; a site or area its lat/lon).
  * each subject is grouped into belts: its features within --belt-km of each
    other. A belt gets one point at the label position of its largest polygon
    (fault: the midpoint of its longest trace; mines: the mine nearest the
    belt's centre). A belt longer than --spacing-km gets a point every
    --spacing-km along its long axis.
    Subjects: formation:<name> (subject photos) and, for each regional column
    image, every formation of that column that is mapped inside the column.
  * a point within --merge-km of an existing point merges into it (fixed
    points first, then subject points from the largest belt down).
Step 2, fill each point (at most --max-images, then the "everywhere" images):
  1. images anchored at the point, 2. subject images for the unit under it,
  3. subject images for units within 500 m, Qfaults within 1 km, mines within
  300 m, 4. the regional column of the Macrostrat column it is in,
  5. the symbol key (always), then the other everywhere images if room is left.
  The description names what was matched and how far away, the captions and
  every image's credit.
Step 3, group: each point joins the GPX group (<type>) of its main subject.

Options: --belt-km 10 --spacing-km 40 --merge-km 1 --max-images 4
         --cap N (points per GPX file; beyond it the smallest belts are dropped)
         --split none|quadrant|column (one GPX per region)
         --min-belt-km2 0 (belts smaller than this get no point)
         --name NAME (GPX/track name prefix)
"""
import argparse, collections, csv, json, math, os, pickle, re, sys
from xml.sax.saxutils import escape
import numpy as np
from shapely.geometry import Point, LineString, MultiPoint, box
from shapely.ops import transform, polylabel
from shapely.strtree import STRtree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import norm  # noqa: E402

LAT0 = 39.0
KX, KY = 111320.0 * math.cos(math.radians(LAT0)), 110574.0   # metres per degree (local, +-3% statewide)
P = lambda g: transform(lambda x, y, z=None: (np.asarray(x) * KX, np.asarray(y) * KY), g)
UNP = lambda x, y: (y / KY, x / KX)   # -> lat, lon
CARD = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]

REACH_UNIT, REACH_FAULT, REACH_MINE = 500.0, 1000.0, 300.0
GROUP_STYLE = {  # group class -> (colour, icon)
    "formation": ("#1565C0", "special_photo_camera"),
    "site": ("#C62828", "special_star"),
    "line": ("#6A1B9A", "special_star"),
    "area": ("#2E7D32", "special_star"),
    "stereonet": ("#EF6C00", "special_star"),
    "column": ("#00838F", "special_photo_camera"),
}


def comps(strat):
    """Formation keys a unit's strat_name covers: the whole name and each named part
    ("Dakota, Morrison, and Sundance Formations" -> dakota, morrison, sundance...)."""
    if not strat:
        return set()
    out = {norm(strat)}
    for part in re.split(r",|;|\(|\)| and | or |/", strat):
        k = norm(part)
        if len(k) >= 4:
            out.add(k)
    return out


NAMEWORDS = re.compile(r"\b(formation|fomration|group|fm|gp|sandstone|shale|limestone|member|mbr|conglomerate|dolomite|quartzite|tuff)\b", re.I)


def name_agrees(name, key):
    """False when the unit's map name names some other formation than key."""
    if key in comps(name) or key in norm(name):
        return True
    return not NAMEWORDS.search(name or "")


def bearing(dx, dy):
    return CARD[int(((math.degrees(math.atan2(dx, dy)) % 360) + 22.5) // 45) % 8]


def dist_txt(d):
    return "here" if d < 50 else f"{d:,.0f} m" if d < 1000 else f"{d/1000:.1f} km"


class Pt:
    __slots__ = ("x", "y", "name", "group", "gclass", "anchored", "subjects", "prio", "fixed", "notes")

    def __init__(self, x, y, name, group, gclass, prio, fixed):
        self.x, self.y, self.name, self.group, self.gclass = x, y, name, group, gclass
        self.anchored, self.subjects, self.prio, self.fixed, self.notes = [], [], prio, fixed, []


def belts_of(geoms, belt_m):
    """Single-linkage clusters of geometries closer than belt_m."""
    n = len(geoms)
    if n == 0:
        return []
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    tree = STRtree(geoms)
    a, b = tree.query(geoms, predicate="dwithin", distance=belt_m)
    for i, j in zip(a, b):
        ri, rj = find(int(i)), find(int(j))
        if ri != rj:
            parent[ri] = rj
    cl = collections.defaultdict(list)
    for i in range(n):
        cl[find(i)].append(i)
    return list(cl.values())


def belt_points(geoms, idx, spacing_m, kind, ok=None):
    """Points for one belt: one per spacing_m along the belt's long axis."""
    reps = np.array([[geoms[i].representative_point().x, geoms[i].representative_point().y] for i in idx])
    coords = []
    for i in idx:
        g = geoms[i]
        for part in getattr(g, "geoms", [g]):
            c = np.asarray(part.exterior.coords if part.geom_type == "Polygon" else part.coords)
            coords.append(c[:: max(1, len(c) // 50)])
    coords = np.vstack(coords)
    ctr = coords.mean(0)
    if len(coords) > 2:
        _, _, vt = np.linalg.svd(coords - ctr, full_matrices=False); ax = vt[0]
    else:
        ax = np.array([1.0, 0])
    t = (coords - ctr) @ ax
    L = float(t.max() - t.min()) if len(t) else 0.0
    n = max(1, math.ceil(L / spacing_m)) if spacing_m > 0 else 1
    tr = (reps - ctr) @ ax
    out = []
    for s in range(n):
        lo, hi = t.min() + s * L / n, t.min() + (s + 1) * L / n
        sel = [k for k, i in enumerate(idx) if (lo <= tr[k] <= hi) or (n == 1)]
        if not sel:
            continue
        if kind == "poly":
            if ok is not None:
                # the point goes on a polygon whose map name agrees with its formation; source maps
                # sometimes name a unit differently from its strat_name ("Wind River Formation" with
                # strat_name White River Formation), and the card would then contradict the title
                sel = [k for k in sel if ok[idx[k]]]
                if not sel:
                    continue
            k = max(sel, key=lambda k: geoms[idx[k]].area)
            g = geoms[idx[k]]
            if g.geom_type == "MultiPolygon":
                g = max(g.geoms, key=lambda p: p.area)
            try:
                p = polylabel(g, tolerance=10)
                if not g.contains(p):
                    p = g.representative_point()
            except Exception:
                p = g.representative_point()
        elif kind == "line":
            k = max(sel, key=lambda k: geoms[idx[k]].length)
            p = geoms[idx[k]].interpolate(0.5, normalized=True)
        else:
            c = reps[sel].mean(0)
            k = min(sel, key=lambda k: (reps[k][0] - c[0]) ** 2 + (reps[k][1] - c[1]) ** 2)
            p = Point(reps[k])
        out.append((p.x, p.y))
    return out, L


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("features"); ap.add_argument("catalogue"); ap.add_argument("outdir")
    ap.add_argument("--belt-km", type=float, default=10); ap.add_argument("--spacing-km", type=float, default=40)
    ap.add_argument("--merge-km", type=float, default=1); ap.add_argument("--max-images", type=int, default=4)
    ap.add_argument("--cap", type=int, default=0); ap.add_argument("--split", default="none", choices=["none", "quadrant", "column", "layer"])
    ap.add_argument("--merge-column-km", type=float, default=0, help="a point made only for a regional column merges into any point this close (0: use --merge-km)")
    ap.add_argument("--min-belt-km2", type=float, default=0)
    ap.add_argument("--name", default="geology_co_reference")
    ap.add_argument("--title", default="Geology reference points")
    a = ap.parse_args()
    belt_m, spacing_m, merge_m = a.belt_km * 1000, a.spacing_km * 1000, a.merge_km * 1000

    D = pickle.load(open(a.features, "rb"))
    cat = list(csv.DictReader(open(a.catalogue, encoding="utf-8")))
    byfile = {r["file"]: r for r in cat}
    units = D["units"]
    ugeo = [P(u["geom"]) for u in units]
    utree = STRtree(ugeo)
    ucomps = [comps(u["strat"]) for u in units]
    faults = D["faults"]; fgeo = [P(f["geom"]) for f in faults]; ftree = STRtree(fgeo) if fgeo else None
    mines = D["mines"]; mgeo = [P(Point(m["lon"], m["lat"])) for m in mines]; mtree = STRtree(mgeo)
    cols = D["cols"]; cid_list = list(cols); cgeo = [P(cols[c]["geom"]) for c in cid_list]; ctree = STRtree(cgeo)

    # ---- index the catalogue
    subj_imgs = collections.defaultdict(list)     # ("formation", key) -> [file]
    col_img = {}                                   # col id -> file
    everywhere = []
    fixed_specs = []                               # (x, y, file, gclass, name)
    rep = collections.Counter(); unmatched = []
    for r in cat:
        keys = [k.split(":", 1) for k in (r["subject_keys"] or "").split("|") if ":" in k]
        at = r["anchor_type"]
        if at == "everywhere":
            everywhere.append(r["file"])
        elif at == "subject":
            for t, v in keys:
                if t == "column":
                    col_img[v] = r["file"]
                elif t in ("formation", "qfault", "mrds"):
                    subj_imgs[(t, norm(v) if t == "formation" else v)].append(r["file"])
        elif at in ("site", "area"):
            x, y = float(r["lon"]) * KX, float(r["lat"]) * KY
            gc = "stereonet" if r["kind"] == "stereonet" else at
            fixed_specs.append((x, y, r["file"], gc, r["short_name"] or r["title"]))
        elif at == "line":
            ends = [tuple(map(float, e.split(","))) for e in (r["line_ends"] or "").split(";") if "," in e]
            pts = ends[:1] + [(float(r["lat"]), float(r["lon"]))] + ends[1:]
            for i, (la, lo) in enumerate(pts):
                lab = ["start", "middle", "end"][i] if len(pts) == 3 else ""
                fixed_specs.append((lo * KX, la * KY, r["file"], "line", (r["short_name"] or r["title"]) + (f", {lab}" if lab else "")))

    # formation display names: the most common exact strat_name for the key
    fname = {}
    cnt = collections.defaultdict(collections.Counter)
    for u in units:
        if u["strat"]:
            cnt[norm(u["strat"])][u["strat"]] += 1
    for r in cat:
        for k in (r["subject_keys"] or "").split("|"):
            if k.startswith("formation:"):
                fname.setdefault(norm(k[10:]), k[10:])

    def fdisplay(k):
        if k in fname:
            return fname[k]
        return cnt[k].most_common(1)[0][0] if cnt[k] else k

    # subjects -> features. Column subjects: formations of the column mapped inside it.
    subjects = {}   # (type, key) -> dict(idx=[feature idx], kind, why)
    for (t, k), files in subj_imgs.items():
        if t == "formation":
            idx = [i for i, c in enumerate(ucomps) if k in c]
            subjects[(t, k)] = dict(idx=idx, kind="poly", why="photo")
        elif t == "qfault":
            subjects[(t, k)] = dict(idx=[i for i, f in enumerate(faults) if f["qfault"] == k], kind="line", why="photo")
        elif t == "mrds":
            subjects[(t, k)] = dict(idx=[i for i, m in enumerate(mines) if m["mrds"] == k], kind="pt", why="photo")
    colfm = collections.defaultdict(list)
    for i, u in enumerate(units):
        if u["in_col"] and u["col"] in col_img:
            colfm[u["key"]].append(i)
    for k, idx in colfm.items():
        if ("formation", k) in subjects:
            continue  # photo subject: already all its polygons
        subjects[("formation", k)] = dict(idx=idx, kind="poly", why="column")
    rep["subjects_photo"] = sum(1 for s in subjects.values() if s["why"] == "photo")
    rep["subjects_column"] = sum(1 for s in subjects.values() if s["why"] == "column")

    # photo subjects that match nothing on the map fall back to their photo position
    for (t, k), s in subjects.items():
        if not s["idx"]:
            for f in subj_imgs[(t, k)]:
                r = byfile[f]
                if r.get("lat"):
                    fixed_specs.append((float(r["lon"]) * KX, float(r["lat"]) * KY, f, "site", fdisplay(k)))
                    unmatched.append(f"{t}:{k} ({f}): not on the map, placed at the photo position")

    # ---- step 1: points
    pts = []
    grid = collections.defaultdict(list)
    G = max(merge_m, 1.0)

    def near(x, y):
        best, bd = None, merge_m
        gx, gy = int(x // G), int(y // G)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for p in grid[(gx + i, gy + j)]:
                    d = math.hypot(p.x - x, p.y - y)
                    if d <= bd:
                        best, bd = p, d
        return best

    def add(p):
        pts.append(p); grid[(int(p.x // G), int(p.y // G))].append(p)

    for x, y, f, gc, nm in fixed_specs:
        q = near(x, y)
        if q is not None:
            if f not in q.anchored:
                q.anchored.append(f)
            rep["merged_fixed"] += 1; continue
        p = Pt(x, y, nm, {"site": "Classic localities", "line": "Cross-sections", "area": "Map explanations",
                          "stereonet": "Stereonets"}[gc], gc, 1e12, True)
        p.anchored.append(f); add(p)
    rep["points_fixed"] = len(pts)

    belt_rows = []
    cand = []
    for (t, k), s in subjects.items():
        if not s["idx"]:
            continue
        geoms = [ugeo[i] for i in s["idx"]] if t == "formation" else [fgeo[i] for i in s["idx"]] if t == "qfault" else [mgeo[i] for i in s["idx"]]
        bl = belts_of(geoms, belt_m)
        for b in bl:
            area = sum(geoms[i].area for i in b) / 1e6 if s["kind"] == "poly" else 0
            if s["kind"] == "poly" and area < a.min_belt_km2:
                rep["belts_below_min_area"] += 1; continue
            okv = [name_agrees(units[s["idx"][i]]["name"], k) for i in range(len(geoms))] if t == "formation" else None
            bp, L = belt_points(geoms, b, spacing_m, s["kind"], okv)
            belt_rows.append(dict(subject=f"{t}:{k}", name=fdisplay(k) if t == "formation" else k, why=s["why"],
                                  features=len(b), km2=round(area, 2), length_km=round(L / 1000, 1), points=len(bp)))
            for (x, y) in bp:
                cand.append((area + (1e6 if s["why"] == "photo" else 0), x, y, t, k, s["why"]))
    cand.sort(key=lambda c: -c[0])
    mcol = a.merge_column_km * 1000

    def near_r(x, y, r):
        best, bd = None, r
        for p in pts:
            d = math.hypot(p.x - x, p.y - y)
            if d <= bd:
                best, bd = p, d
        return best
    for prio, x, y, t, k, why in cand:
        q = near(x, y)
        if q is None and why == "column" and mcol > merge_m:
            q = near_r(x, y, mcol)
            if q is not None:
                rep["merged_column_wide"] += 1
        if q is not None:
            if (t, k) not in q.subjects:
                q.subjects.append((t, k))
            rep["merged_subject"] += 1; continue
        nm = fdisplay(k) if t == "formation" else k
        p = Pt(x, y, nm, nm, "formation" if why == "photo" else "column", prio, False)
        p.subjects.append((t, k)); add(p)
    rep["points_total"] = len(pts)

    # place hint for names: the 7.5' quadrangle (USGS topo sheet) the point is in, taken from the
    # mines' "shown on the X topo map" names, else the nearest named cell. Points of one group
    # list each other by name only, so "Morrison Formation" 55 times would be unreadable.
    qn = collections.defaultdict(collections.Counter)
    for m in mines:
        if m["quad"] and m["quad"].endswith("1:24,000"):
            qn[(math.floor(m["lat"] * 8), math.floor(m["lon"] * 8))][m["quad"][:-9]] += 1
    qcells = {c: n.most_common(1)[0][0] for c, n in qn.items()}
    qkeys = np.array(list(qcells))

    def quad_of(lat, lon):
        c = (math.floor(lat * 8), math.floor(lon * 8))
        if c in qcells:
            return qcells[c]
        i = int(np.argmin(((qkeys - np.array(c)) ** 2).sum(1)))
        return "near " + qcells[tuple(qkeys[i])]

    # ---- step 2: fill
    def unit_at(x, y):
        hits = utree.query(Point(x, y), predicate="intersects")
        return min(hits, key=lambda i: ugeo[i].area) if len(hits) else None

    out_pts = []
    nimg = collections.Counter()
    for p in pts:
        here = Point(p.x, p.y)
        imgs, matched, why = [], [], {}

        def take(f, reason, limit=a.max_images):
            if f not in imgs and len(imgs) < limit:
                imgs.append(f); why[f] = reason
        for f in p.anchored:
            take(f, "anchored")
        ui = unit_at(p.x, p.y)
        if ui is not None:
            u = units[ui]
            for k in sorted(ucomps[ui]):
                for f in subj_imgs.get(("formation", k), []):
                    take(f, "here"); matched.append((fdisplay(k), 0, ""))
        # in reach: units, faults, mines
        reach = []
        for i in utree.query(here, predicate="dwithin", distance=REACH_UNIT):
            for k in ucomps[i]:
                if ("formation", k) in subj_imgs:
                    d = ugeo[i].distance(here); c = ugeo[i].exterior.interpolate(ugeo[i].exterior.project(here)) if ugeo[i].geom_type == "Polygon" else ugeo[i].representative_point()
                    reach.append((d, "formation", k, c))
        if ftree is not None:
            for i in ftree.query(here, predicate="dwithin", distance=REACH_FAULT):
                k = faults[i]["qfault"]
                if ("qfault", k) in subj_imgs:
                    reach.append((fgeo[i].distance(here), "qfault", k, fgeo[i].interpolate(fgeo[i].project(here))))
        for i in mtree.query(here, predicate="dwithin", distance=REACH_MINE):
            k = mines[i]["mrds"]
            if ("mrds", k) in subj_imgs:
                reach.append((mgeo[i].distance(here), "mrds", k, mgeo[i]))
        seen = {m[0] for m in matched}
        for d, t, k, c in sorted(reach, key=lambda r: r[0]):
            label = fdisplay(k) if t == "formation" else (next((f["name"] for f in faults if f["qfault"] == k), k) if t == "qfault" else
                                                         next((m["name"] for m in mines if m["mrds"] == k), k))
            if label in seen:
                continue
            seen.add(label)
            for f in subj_imgs[(t, k)]:
                take(f, "near")
            matched.append((label, d, bearing(c.x - p.x, c.y - p.y) if d >= 50 else ""))
        # regional column
        hits = ctree.query(here, predicate="intersects")
        cid = cid_list[hits[0]] if len(hits) else cid_list[ctree.nearest(here)]
        if cid in col_img:
            take(col_img[cid], "column")
        # everywhere: the first always, the rest if there is room
        for i, f in enumerate(everywhere):
            if i == 0:
                if f not in imgs:
                    imgs.append(f); why[f] = "key"
            else:
                take(f, "key", a.max_images + 1)  # room left only when fewer than max_images matched
        nimg[len(imgs)] += 1
        lat, lon = UNP(p.x, p.y)
        # description
        lines = []
        if ui is not None:
            u = units[ui]
            lines.append(f"Map unit here: {u['name']}" + (f" ({u['age']})" if u.get("age") else ""))
        subj_names = [fdisplay(k) if t == "formation" else k for t, k in p.subjects]
        if subj_names and not p.fixed:
            lines.append("Point for: " + ", ".join(dict.fromkeys(subj_names)))
        if matched:
            lines.append("Pictures matched to: " + ", ".join(
                f"{n} ({'here' if d < 50 else dist_txt(d) + ' ' + b})" for n, d, b in matched))
        lines.append(f"Regional column: {cols[cid]['name']} (Macrostrat column {cid})")
        lines.append("")
        for i, f in enumerate(imgs, 1):
            r = byfile[f]
            lines.append(f"{i}. {r['caption']}")
            lines.append(f"   Credit: {r['credit']}" + (f". Licence: {r['licence']}" if r['licence'] not in r['credit'] else "")
                         + (f". {r['source_url']}" if r.get("source_url") else ""))
        name = p.name if p.fixed else f"{p.name} ({quad_of(lat, lon)} quad)"
        out_pts.append(dict(lat=round(lat, 6), lon=round(lon, 6), name=name, group=p.group, gclass=p.gclass,
                            fixed=p.fixed, prio=p.prio, images=imgs, why=why, desc="\n".join(lines),
                            col=cid, unit=units[ui]["name"] if ui is not None else "",
                            subjects=[f"{t}:{k}" for t, k in p.subjects]))

    # ---- step 3: files (split, cap) and groups
    def region(pt):
        if a.split == "quadrant":
            return ("north" if pt["lat"] >= 39.0 else "south") + ("west" if pt["lon"] < -106.0 else "east")
        if a.split == "column":
            return f"col{pt['col']}"
        if a.split == "layer":  # one track per kind, so each can be shown on its own
            return {"stereonet": "stereonets", "column": "columns"}.get(pt["gclass"], "photos")
        return ""
    files = collections.defaultdict(list)
    for pt in out_pts:
        files[region(pt)].append(pt)
    dropped = 0
    if a.cap:
        for k in files:
            fl = sorted(files[k], key=lambda p: -p["prio"])
            dropped += max(0, len(fl) - a.cap); files[k] = fl[: a.cap]
    os.makedirs(a.outdir, exist_ok=True)
    gpx_files = []
    for reg, fl in sorted(files.items()):
        name = a.name + (f"_{reg}" if reg else "")
        title = a.title + (f" ({ {'photos': 'photos and localities', 'stereonets': 'stereonets', 'columns': 'regional columns'}.get(reg, reg) })" if reg else "")
        w = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<gpx version="1.1" creator="OsmAnd Geology reference points" xmlns="http://www.topografix.com/GPX/1/1" '
             'xmlns:osmand="https://osmand.net">',
             f"  <metadata><name>{escape(title)}</name><desc>Reference pictures for the geology map. Each point lists its "
             "pictures, what they were matched to, and their credits. Points of one group list each other on their cards."
             "</desc></metadata>"]
        for pt in sorted(fl, key=lambda p: (p["group"], -p["lat"])):
            col, icon = GROUP_STYLE[pt["gclass"]]
            links = "".join(f'\n    <link href="osmand://media/{escape(f)}"><text>{escape(byfile[f]["short_name"] or byfile[f]["title"])}</text>'
                            f'<type>{"image/png" if f.endswith(".png") else "image/jpeg"}</type></link>' for f in pt["images"])
            w.append(f'  <wpt lat="{pt["lat"]}" lon="{pt["lon"]}">\n    <name>{escape(pt["name"])}</name>\n'
                     f'    <desc>{escape(pt["desc"])}</desc>{links}\n    <type>{escape(pt["group"])}</type>\n'
                     f'    <extensions><osmand:icon>{icon}</osmand:icon><osmand:background>circle</osmand:background>'
                     f'<osmand:color>{col}</osmand:color></extensions>\n  </wpt>')
        w.append("</gpx>")
        fn = os.path.join(a.outdir, name + ".gpx")
        open(fn, "w", encoding="utf-8").write("\n".join(w) + "\n")
        gpx_files.append(dict(file=os.path.basename(fn), points=len(fl), bytes=os.path.getsize(fn)))

    kept = [p for fl in files.values() for p in fl]
    used = sorted({f for p in kept for f in p["images"]})
    groups = collections.Counter(p["group"] for p in kept)
    report = dict(options=vars(a), points=len(kept), points_dropped_by_cap=dropped, gpx=gpx_files,
                  points_by_class=dict(collections.Counter(p["gclass"] for p in kept)),
                  images_per_point=dict(sorted(collections.Counter(len(p["images"]) for p in kept).items())),
                  groups=len(groups), group_sizes=dict(groups.most_common()),
                  belts=len(belt_rows), belt_points_before_merge=sum(b["points"] for b in belt_rows),
                  formations=len({b["subject"] for b in belt_rows}),
                  files_used=len(used), files_used_list=used, unmatched_subjects=unmatched,
                  counts=dict(rep))
    json.dump(report, open(os.path.join(a.outdir, "placement_report.json"), "w"), indent=1, ensure_ascii=False)
    with open(os.path.join(a.outdir, "belts.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, ["subject", "name", "why", "features", "km2", "length_km", "points"]); wr.writeheader()
        wr.writerows(sorted(belt_rows, key=lambda b: (b["name"], -b["km2"])))
    json.dump(dict(type="FeatureCollection", features=[dict(type="Feature", geometry=dict(type="Point", coordinates=[p["lon"], p["lat"]]),
              properties={k: v for k, v in p.items() if k not in ("lat", "lon", "why")} | {"images": "|".join(p["images"])}) for p in kept]),
              open(os.path.join(a.outdir, "points.geojson"), "w"), ensure_ascii=False)
    print(json.dumps({k: report[k] for k in ("points", "points_dropped_by_cap", "points_by_class", "images_per_point",
                                             "groups", "belts", "belt_points_before_merge", "formations", "files_used", "counts")}, indent=1))
    for u in unmatched:
        print("note:", u)


if __name__ == "__main__":
    main()
