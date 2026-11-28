#!/usr/bin/env python3
"""USGS mine symbols (USMIN) + MRDS mineral sites -> one tagged GeoPackage.

Reads the national files that fetch_mines.py found, keeps what lies in the
region's box, turns each record into the OSM tags the OBF will carry, and
merges an MRDS site into the topo mine symbol it describes when the two are
within --join-m metres (default 50), so one point carries both the symbol
and the minerals instead of two stacked icons.

Output layers (columns are the OSM tags themselves, ready for ogr2osm):
  mine_points  USMIN point symbols (adits, shafts, prospect pits, ...) and
               the MRDS sites that matched none of them
  mine_areas   USMIN polygons (pits, quarries, dumps, tailings), if any

Tag plan (see README.md for every value):
  USMIN  geology=mine_feature, mine:class, mine:type, name, direction (adits),
         source:date, ref:usmin, description, plus a stock OsmAnd tag
         (man_made=adit|mineshaft, historic=mine, landuse=quarry,
         man_made=spoil_heap) so stock OsmAnd draws and indexes it
  MRDS   geology=mineral_site, name, mineral:commodity,
         mineral:commodity:minor, mineral:ore, mineral:gangue, mine:status,
         mine:operation, deposit:type, host_rock, mrds:grade, ref:mrds,
         website, description, plus historic=mine or geological=outcrop
  joined a USMIN feature that also carries the MRDS tags

A report of counts, unmapped feature types and the join goes to --report.

Usage:
  prepare_mines.py --inputs raw/mines/inputs.json --bbox W S E N -o work/x/mines.gpkg
"""
import argparse, collections, csv, io, json, math, os, re, sys, zipfile

from osgeo import ogr, osr, gdal

gdal.UseExceptions()
ogr.UseExceptions()

SAFETY = "Old mine opening: unstable ground and bad air. Do not enter."
CLAIM = "Reported to USGS; may be on a private claim."

# ---------------------------------------------------------------- USMIN types
# (pattern on the lower-cased Ftr_Type, mine:class, stock OsmAnd tags).
# First match wins, so specific patterns come first. Anything unmatched keeps
# geology=mine_feature + mine:type, gets mine:class=other, and is listed in
# the report so the table can be extended.
TYPE_RULES = [
    (r"tailings?\W*pond|slimes?\W*pond|settling pond|tailings?\W*impoundment|evaporat", "tailings_pond", {}),
    (r"air ?shaft|ventilation shaft", "shaft", {"man_made": "mineshaft", "mineshaft_type": "air"}),
    (r"shaft", "shaft", {"man_made": "mineshaft"}),
    (r"adit|tunnel|portal|mine entrance|drift", "adit", {"man_made": "adit"}),
    (r"prospect|trench", "prospect", {"historic": "mine"}),
    (r"tailings?|dump|waste|spoil|slag|tipple", "dump", {"man_made": "spoil_heap"}),
    (r"gravel|sand|borrow|clay|caliche|cinder|scoria|gypsum|limestone|marble|granite|stone",
     "pit", {"landuse": "quarry"}),
    (r"open[- ]?pit|strip|quarry|glory hole|\bpit\b|\bcut\b|excavation|disturbed", "pit", {"landuse": "quarry"}),
    (r"placer|hydraulic|dredg", "placer", {"historic": "mine"}),
    (r"mill|smelter|plant|arrastra|kiln|ore bin|ore chute|chute|hopper|tram|headframe|leach", "mill", {"historic": "mine"}),
    (r"mine|mining|diggings|workings", "mine", {"historic": "mine"}),
]
RESOURCE = [(r"gravel", "gravel"), (r"sand", "sand"), (r"clay", "clay"), (r"coal", "coal"),
            (r"gypsum", "gypsum"), (r"limestone", "limestone"), (r"cinder|scoria", "scoria"),
            (r"uranium", "uranium")]

# Field names differ between the geodatabase, the shapefiles (10-char names)
# and releases; matched case-insensitively, first alias present wins.
USMIN_FIELDS = {
    "type": ["Ftr_Type", "FtrType", "Feature_Type", "FTR_TYPE"],
    "name": ["Ftr_Name", "FtrName", "Feature_Name"],
    "azimuth": ["Ftr_Azimuth", "Ftr_Azimut", "FtrAzimuth", "Azimuth"],
    "topo": ["Topo_Name", "TopoName"],
    "date": ["Topo_Date", "TopoDate"],
    "scale": ["Topo_Scale", "TopoScale", "Topo_Scal"],
    "remarks": ["Remarks", "Remark", "Comments"],
    # OBJECTID is unique per layer; GDA_ID identifies the topo map, not the feature
    "id": ["OBJECTID", "FID"],
}
GENERIC_LABELS = {"tunnel", "pit", "pits", "mine", "mines", "cave", "reclaimed", "shaft", "adit",
                  "prospect", "prospects", "quarry", "dump", "tailings", "mill", "gravel", "gravel pit",
                  "borrow pit", "sand pit", "open pit", "strip mine", "mine dump", "mine shaft"}
MRDS_FIELDS = {
    "id": ["dep_id"], "url": ["url"], "name": ["site_name", "name"],
    "lat": ["latitude", "lat"], "lon": ["longitude", "lon", "long"],
    "major": ["commod1"], "minor": ["commod2"], "trace": ["commod3"],
    "status": ["dev_stat"], "ore": ["ore"], "gangue": ["gangue"],
    "hrock": ["hrock_type"], "hunit": ["hrock_unit"], "deptype": ["dep_type"],
    "oper": ["oper_type"], "grade": ["score"],
}
MRDS_URL = "https://mrdata.usgs.gov/mrds/show-mrds.php?dep_id="
STATUS = {"occurrence": "occurrence", "prospect": "prospect", "producer": "producer",
          "past producer": "past_producer", "plant": "plant", "unknown": "unknown"}
GRADES = "ABCDE"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def classify(ftype):
    t = ftype.lower()
    for pat, cls, stock in TYPE_RULES:
        if re.search(pat, t):
            return cls, dict(stock)
    return "other", {}


def clean(v):
    if v is None:
        return ""
    v = str(v).strip()
    return "" if v.lower() in ("none", "null", "n/a", "unknown", "unnamed", "-", "<null>") else v


def resolve(names, aliases):
    low = {n.lower(): n for n in names}
    return {k: next((low[a.lower()] for a in al if a.lower() in low), None) for k, al in aliases.items()}


def split_list(v):
    """MRDS multi-values: 'Gold, Silver' or 'Gold;Silver' -> ['Gold', 'Silver'], deduped."""
    out = []
    for p in re.split(r"[;,]", v or ""):
        p = p.strip()
        if p and p.lower() not in [o.lower() for o in out]:
            out.append(p)
    return out


# ------------------------------------------------------------------- geometry
class LocalMetres:
    """Equirectangular metres around the box centre: plenty for a 50 m join."""
    def __init__(self, bbox):
        self.lat0 = math.radians((bbox[1] + bbox[3]) / 2)

    def xy(self, lon, lat):
        return lon * 111320 * math.cos(self.lat0), lat * 110574


class Grid:
    def __init__(self, cell):
        self.cell, self.d = cell, collections.defaultdict(list)

    def add(self, x, y, item):
        self.d[(int(x // self.cell), int(y // self.cell))].append((x, y, item))

    def near(self, x, y, r):
        cx, cy = int(x // self.cell), int(y // self.cell)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for px, py, it in self.d.get((cx + i, cy + j), ()):
                    dist = math.hypot(px - x, py - y)
                    if dist <= r:
                        yield dist, it


# ---------------------------------------------------------------------- USMIN
def open_usmin(path):
    p = path
    if p.lower().endswith(".zip"):
        p = "/vsizip/" + os.path.abspath(p)
        # a zipped .gdb or a folder of shapefiles: open the first dataset inside
        names = zipfile.ZipFile(path).namelist()
        gdbs = sorted({n.split(".gdb/")[0] + ".gdb" for n in names if ".gdb/" in n})
        shps = [n for n in names if n.lower().endswith(".shp")]
        if gdbs:
            p += "/" + gdbs[0]
        elif shps:
            return [gdal.OpenEx(p + "/" + s, gdal.OF_VECTOR) for s in shps]
    return [gdal.OpenEx(p, gdal.OF_VECTOR)]


def read_usmin(path, bbox, report, dedupe_m=100):
    wgs = osr.SpatialReference(); wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    W, S, E, N = bbox
    clip = ogr.CreateGeometryFromWkt(f"POLYGON(({W} {S},{E} {S},{E} {N},{W} {N},{W} {S}))")
    points, areas = [], []
    types = collections.Counter()
    unmapped = collections.Counter()
    for ds in open_usmin(path):
        for li in range(ds.GetLayerCount()):
            lyr = ds.GetLayer(li)
            gt = ogr.GT_Flatten(lyr.GetGeomType())
            if gt not in (ogr.wkbPoint, ogr.wkbMultiPoint, ogr.wkbPolygon, ogr.wkbMultiPolygon):
                continue
            defn = lyr.GetLayerDefn()
            names = [defn.GetFieldDefn(i).GetName() for i in range(defn.GetFieldCount())]
            F = resolve(names, USMIN_FIELDS)
            if not F["type"]:
                print(f"   skipping layer {lyr.GetName()}: no feature-type field in {names}", file=sys.stderr)
                continue
            src = lyr.GetSpatialRef()
            tr = None
            if src is not None:
                src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
                if not src.IsSame(wgs):
                    tr = osr.CoordinateTransformation(src, wgs)
                    back = osr.CoordinateTransformation(wgs, src)
                    c = clip.Clone(); c.Transform(back)
                    lyr.SetSpatialFilter(c)
                else:
                    lyr.SetSpatialFilter(clip)
            n0 = len(points) + len(areas)
            for f in lyr:
                g = f.GetGeometryRef()
                if g is None:
                    continue
                g = g.Clone()
                if tr:
                    g.Transform(tr)
                if not g.Intersects(clip):
                    continue
                is_pt = ogr.GT_Flatten(g.GetGeometryType()) in (ogr.wkbPoint, ogr.wkbMultiPoint)
                if not is_pt:
                    g = g.Intersection(clip)
                    if g is None or g.IsEmpty():
                        continue
                get = lambda k: clean(f.GetField(F[k])) if F[k] else ""
                ftype = get("type") or "Unknown"
                cls, stock = classify(ftype)
                types[(ftype, cls)] += 1
                if cls == "other":
                    unmapped[ftype] += 1
                t = {"geology": "mine_feature", "mine:class": cls, "mine:type": slug(ftype)}
                t.update(stock)
                for pat, res in RESOURCE:
                    if cls == "pit" and re.search(pat, ftype.lower()):
                        t["resource"] = res
                        break
                # Ftr_Name holds proper names ("Johnson Shaft") but also bare map
                # descriptors ("Tunnel", "Pit", "Reclaimed"); those go in the text
                name, label = get("name"), ""
                if name and (name.lower() == ftype.lower() or name.lower().strip(". ") in GENERIC_LABELS):
                    name, label = "", name
                if name:
                    t["name"] = name
                az = get("azimuth")
                if cls == "adit" and az:
                    try:
                        a = float(az)
                        if 0 <= a <= 360:
                            t["direction"] = str(int(round(a)) % 360)
                    except ValueError:
                        pass
                date = get("date")
                if re.fullmatch(r"\d{4}(\.0+)?", date):
                    date = date[:4]
                if date:
                    t["source:date"] = date
                t["ref:usmin"] = f"{lyr.GetName()}:{get('id') or f.GetFID()}"
                topo, scale = get("topo"), get("scale")
                if scale and re.fullmatch(r"\d+(\.0+)?", scale):
                    scale = "1:" + f"{int(float(scale)):,}"
                where = " ".join(x for x in (topo, scale) if x)
                parts = [ftype]
                if where or date:
                    parts.append("shown on the " + " ".join(x for x in (where, "topo map") if x) +
                                 (f" ({date})" if date else ""))
                if label:
                    parts.append(f"labelled \"{label}\" on the map")
                if get("remarks"):
                    parts.append(get("remarks"))
                if cls in ("adit", "shaft"):
                    parts.append(SAFETY)
                t["description"] = " | ".join(parts)
                t["source"] = "USGS USMIN topo mine features, ver. 10.0 (public domain)"
                # scale rank for the cross-scale dedupe: Topo_Scale, else the layer name (24k, 625k)
                sc = re.sub(r"\D", "", get("scale").split(".")[0]) if get("scale") else ""
                if not sc:
                    m = re.search(r"(\d+)k", lyr.GetName())
                    sc = str(int(m.group(1)) * (100 if len(m.group(1)) == 3 else 1000)) if m else "0"
                t["_scale"] = int(sc)
                (points if is_pt else areas).append((g.ExportToWkt(), t))
            print(f"   USMIN layer {lyr.GetName()}: {len(points) + len(areas) - n0} features in the box")
    points, areas = dedupe_scales(points, areas, bbox, dedupe_m, report)
    report["usmin_types"] = sorted(([k[0], k[1], v] for k, v in types.items()), key=lambda r: -r[2])
    report["usmin_unmapped"] = dict(unmapped.most_common())
    report["usmin_points"], report["usmin_areas"] = len(points), len(areas)
    return points, areas


def dedupe_scales(points, areas, bbox, radius, report):
    """The geodatabase has one layer per map scale (1:24,000, 1:48,000,
    1:62,500), and most symbols on the old 15-minute maps were drawn again on
    the 7.5-minute maps (in Colorado 87% of 1:62,500 points have a same-class
    1:24,000 point within 50 m). Keep the finest-scale copy: drop a point
    when a finer-scale point of the same mine:class is within radius metres,
    and an area when it overlaps a finer-scale area of the same class. The
    kept feature takes the name if it had none."""
    lm = LocalMetres(bbox)
    kept_pts, grid, dropped = [], Grid(max(radius, 1) * 2), 0
    for wkt, t in sorted(points, key=lambda p: p[1]["_scale"]):
        lon, lat = map(float, re.findall(r"-?[\d.]+(?:e-?\d+)?", wkt)[:2])
        x, y = lm.xy(lon, lat)
        dup = min(((d, k) for d, k in grid.near(x, y, radius)
                   if kept_pts[k][1]["mine:class"] == t["mine:class"]
                   and kept_pts[k][1]["_scale"] < t["_scale"]), default=None)
        if dup:
            dropped += 1
            kt = kept_pts[dup[1]][1]
            if "name" in t and "name" not in kt:
                kt["name"] = t["name"]
            continue
        grid.add(x, y, len(kept_pts))
        kept_pts.append((wkt, t))
    kept_areas, adrop = [], 0
    geoms = []
    for wkt, t in sorted(areas, key=lambda p: p[1]["_scale"]):
        g = ogr.CreateGeometryFromWkt(wkt)
        env = g.GetEnvelope()
        if any(c == t["mine:class"] and sc < t["_scale"] and
               e[0] <= env[1] and env[0] <= e[1] and e[2] <= env[3] and env[2] <= e[3] and gg.Intersects(g)
               for gg, e, c, sc in geoms):
            adrop += 1
            continue
        geoms.append((g, env, t["mine:class"], t["_scale"]))
        kept_areas.append((wkt, t))
    for _, t in kept_pts + kept_areas:
        t.pop("_scale", None)
    report["usmin_dropped_coarser_duplicates"] = {"points": dropped, "areas": adrop, "radius_m": radius}
    print(f"   dropped {dropped} points and {adrop} areas already mapped at a finer scale")
    return kept_pts, kept_areas


# ----------------------------------------------------------------------- MRDS
def mrds_rows(path):
    if path.lower().endswith(".zip"):
        z = zipfile.ZipFile(path)
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        raw = z.read(name)
    else:
        raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return csv.DictReader(io.StringIO(text))


def read_mrds(path, bbox, min_grade, report):
    W, S, E, N = bbox
    rows = mrds_rows(path)
    F = resolve(rows.fieldnames or [], MRDS_FIELDS)
    for k in ("id", "lat", "lon"):
        if not F[k]:
            sys.exit(f"MRDS file has no {MRDS_FIELDS[k][0]} column; columns: {rows.fieldnames}")
    out, status, grade, dropped = [], collections.Counter(), collections.Counter(), 0
    for r in rows:
        get = lambda k: clean(r.get(F[k])) if F[k] else ""
        try:
            lat, lon = float(r[F["lat"]]), float(r[F["lon"]])
        except (TypeError, ValueError):
            continue
        if not (W <= lon <= E and S <= lat <= N):
            continue
        g = get("grade").upper()[:1]
        if min_grade and g in GRADES and GRADES.index(g) > GRADES.index(min_grade):
            dropped += 1
            continue
        st = STATUS.get(get("status").lower(), slug(get("status")) if get("status") else "")
        status[st or "(none)"] += 1
        grade[g or "(none)"] += 1
        major, minor = split_list(get("major")), split_list(get("minor")) + split_list(get("trace"))
        minor = [m for m in minor if m.lower() not in [x.lower() for x in major]]
        ore, gangue = split_list(get("ore")), split_list(get("gangue"))
        host = split_list(get("hrock"))
        t = {"geology": "mineral_site", "ref:mrds": get("id"),
             "website": get("url") or MRDS_URL + get("id")}
        if get("name"):
            t["name"] = get("name")
        if major:
            t["mineral:commodity"] = ";".join(major)
        if minor:
            t["mineral:commodity:minor"] = ";".join(minor)
        if ore:
            t["mineral:ore"] = ";".join(ore)
        if gangue:
            t["mineral:gangue"] = ";".join(gangue)
        if st:
            t["mine:status"] = st
        if get("oper"):
            t["mine:operation"] = slug(get("oper"))
        if get("deptype"):
            t["deposit:type"] = get("deptype")
        if host:
            t["host_rock"] = ";".join(host)
        if g:
            t["mrds:grade"] = g
        # stock OsmAnd POI type so the tap card shows: a mine for anything
        # that was worked or prospected, an outcrop for a bare occurrence
        if st == "occurrence":
            t["geological"] = "outcrop"
        else:
            t["historic"] = "mine"
        parts = []
        if st:
            parts.append(st.replace("_", " ").capitalize())
        com = ", ".join(major)
        if minor:
            com += ("; " if com else "") + "minor " + ", ".join(minor)
        if com:
            parts.append(com)
        if ore:
            parts.append("Ore: " + ", ".join(m.lower() for m in ore))
        if gangue:
            parts.append("Gangue: " + ", ".join(m.lower() for m in gangue))
        hs = ", ".join(host) + (f" ({get('hunit')})" if get("hunit") else "")
        if hs.strip():
            parts.append("Host: " + hs.strip())
        if g:
            parts.append(f"MRDS record grade {g}")
        parts.append(CLAIM)
        t["description"] = " | ".join(parts)
        t["source"] = "USGS MRDS (public domain)"
        out.append((lon, lat, t))
    report["mrds_in_box"] = len(out)
    out = merge_colocated(out, report)
    report["mrds_dropped_by_grade"] = dropped
    report["mrds_status"] = dict(status.most_common())
    report["mrds_grade"] = dict(sorted(grade.items()))
    return out


STATUS_RANK = ["producer", "past_producer", "plant", "prospect", "occurrence", "unknown", ""]
LISTS = ["mineral:commodity", "mineral:commodity:minor", "mineral:ore", "mineral:gangue", "host_rock"]


def merge_colocated(sites, report):
    """Several MRDS records often share one coordinate (a section centroid, or
    one deposit filed twice). OsmAndMapCreator keeps only one map point per
    spot, so merge them: lists are unioned, the most developed status and best
    grade win, the other names go to alt_name and each record keeps its own
    line in the description."""
    groups = collections.OrderedDict()
    for lon, lat, t in sites:
        groups.setdefault((round(lon, 5), round(lat, 5)), []).append((lon, lat, t))
    out, merged = [], 0
    for g in groups.values():
        if len(g) == 1:
            out.append(g[0])
            continue
        merged += len(g) - 1
        g.sort(key=lambda r: (STATUS_RANK.index(r[2].get("mine:status", "")) if r[2].get("mine:status", "") in STATUS_RANK else 5,
                              r[2].get("mrds:grade", "F")))
        lon, lat, t = g[0]
        t = dict(t)
        for _, _, o in g[1:]:
            for k in LISTS:
                if k in o:
                    vals = t.get(k, "").split(";") if t.get(k) else []
                    t[k] = ";".join(vals + [v for v in o[k].split(";") if v.lower() not in [x.lower() for x in vals]])
            for k in ("mine:operation", "deposit:type"):
                if k in o and k not in t:
                    t[k] = o[k]
        names = []
        for _, _, o in g:
            if o.get("name") and o["name"] not in names:
                names.append(o["name"])
        if names:
            t["name"] = names[0]
            if len(names) > 1:
                t["alt_name"] = ";".join(names[1:])
        t["ref:mrds"] = ";".join(o["ref:mrds"] for _, _, o in g)
        lines = []
        for _, _, o in g:
            d = " | ".join(p for p in o["description"].split(" | ") if p != CLAIM)
            lines.append((o.get("name", "") + ": " if o.get("name") else "") + d)
        t["description"] = f"{len(g)} MRDS records here || " + " || ".join(lines) + " | " + CLAIM
        out.append((lon, lat, t))
    report["mrds_colocated_merged"] = merged
    report["mrds_points"] = len(out)
    return out


# ----------------------------------------------------------------------- join
MRDS_ONTO_USMIN = ["mineral:commodity", "mineral:commodity:minor", "mineral:ore", "mineral:gangue",
                   "mine:status", "mine:operation", "deposit:type", "host_rock", "mrds:grade",
                   "ref:mrds", "website"]


def join(points, mrds, bbox, radius, report):
    """Greedy one-to-one match, nearest pairs first: each MRDS site goes onto
    the nearest still-free USMIN point within radius metres."""
    lm = LocalMetres(bbox)
    grid = Grid(max(radius, 1) * 2)
    for i, (wkt, t) in enumerate(points):
        lon, lat = map(float, re.findall(r"-?[\d.]+(?:e-?\d+)?", wkt)[:2])
        grid.add(*lm.xy(lon, lat), i)
    pairs = []
    for j, (lon, lat, _) in enumerate(mrds):
        for d, i in grid.near(*lm.xy(lon, lat), radius):
            pairs.append((d, i, j))
    pairs.sort()
    used_u, used_m, dists = set(), set(), []
    for d, i, j in pairs:
        if i in used_u or j in used_m:
            continue
        used_u.add(i); used_m.add(j); dists.append(d)
        t, m = points[i][1], mrds[j][2]
        for k in MRDS_ONTO_USMIN:
            if k in m:
                t[k] = m[k]
        if "name" in m and "name" not in t:
            t["name"] = m["name"]
        elif "name" in m and m["name"].lower() != t["name"].lower():
            t["alt_name"] = m["name"]
        # topo symbol, then the MRDS record, then the safety and claim notes
        uparts = [p for p in t["description"].split(" | ") if p != SAFETY]
        mparts = [p for p in m["description"].split(" | ") if p != CLAIM]
        tail = ([SAFETY] if SAFETY in t["description"] else []) + [CLAIM]
        t["description"] = " | ".join(uparts + mparts + tail)
        t["source"] += "; USGS MRDS (public domain)"
    rest = [(f"POINT ({lon} {lat})", t) for j, (lon, lat, t) in enumerate(mrds) if j not in used_m]
    report["joined"] = len(used_m)
    report["joined_median_m"] = round(sorted(dists)[len(dists) // 2], 1) if dists else None
    report["mrds_standalone"] = len(rest)
    return points + rest


# --------------------------------------------------------------------- output
def clip_outline(points, areas, path, report):
    """Keep the sites inside the outline (a state's border); cut mine areas to it."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
    from outline import Outline, _parts
    from shapely import wkt as swkt
    from shapely.geometry import MultiPolygon
    o = Outline(path)
    kp = []
    for w, t in points:
        g = swkt.loads(w)
        c = g.centroid if g.geom_type != "Point" else g
        if o.contains_xy(c.x, c.y):
            kp.append((w, t))
    ka = []
    for w, t in areas:
        c = o.cut(swkt.loads(w))
        if c is None:
            continue
        parts = _parts(c, 2)
        if parts:
            ka.append((w if c.wkt == w else MultiPolygon(parts).wkt, t))
    report["outline"] = os.path.basename(path)
    report["outside_outline_points"] = len(points) - len(kp)
    report["outside_outline_areas"] = len(areas) - len(ka)
    print(f"   outline {os.path.basename(path)}: {len(points) - len(kp)} points and "
          f"{len(areas) - len(ka)} areas outside it removed; {len(kp)} points, {len(ka)} areas kept")
    return kp, ka


def write_gpkg(path, layers):
    if os.path.exists(path):
        os.remove(path)
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(path)
    srs = osr.SpatialReference(); srs.ImportFromEPSG(4326)
    for name, gtype, feats in layers:
        if not feats:
            continue
        keys = sorted({k for _, t in feats for k in t})
        lyr = ds.CreateLayer(name, srs, gtype, ["GEOMETRY_NAME=geom"])
        for k in keys:
            lyr.CreateField(ogr.FieldDefn(k, ogr.OFTString))
        defn = lyr.GetLayerDefn()
        lyr.StartTransaction()
        for wkt, t in feats:
            f = ogr.Feature(defn)
            g = ogr.CreateGeometryFromWkt(wkt)
            if gtype == ogr.wkbMultiPolygon:
                g = ogr.ForceToMultiPolygon(g)
            elif ogr.GT_Flatten(g.GetGeometryType()) == ogr.wkbMultiPoint:
                g = g.Centroid()
            f.SetGeometry(g)
            for k, v in t.items():
                f.SetField(k, v)
            lyr.CreateFeature(f)
        lyr.CommitTransaction()
        print(f"   {name}: {lyr.GetFeatureCount()} features, {len(keys)} tags")
    ds = None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", required=True, help="inputs.json written by fetch_mines.py")
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    ap.add_argument("--join-m", type=float, default=50, help="merge an MRDS site into a topo symbol this close (m)")
    ap.add_argument("--dedupe-m", type=float, default=100,
                    help="drop a coarser-scale topo symbol this close to a finer one of the same class (m)")
    ap.add_argument("--min-grade", choices=list(GRADES), help="drop MRDS records graded below this (A best, E thinnest); default keeps all")
    ap.add_argument("--outline", help="keep only sites inside this polygon (GeoJSON); mine areas are cut to it")
    ap.add_argument("--no-mrds", action="store_true")
    ap.add_argument("--no-usmin", action="store_true")
    ap.add_argument("-o", "--out", required=True, help="output GeoPackage")
    ap.add_argument("--report", help="JSON report (default: next to the output)")
    a = ap.parse_args()
    inputs = json.load(open(a.inputs))
    base = os.path.dirname(os.path.abspath(a.inputs))
    p = lambda k: inputs[k] if os.path.isabs(inputs[k]) or os.path.exists(inputs[k]) else os.path.join(base, os.path.basename(inputs[k]))
    report = {"bbox": a.bbox, "join_m": a.join_m, "min_grade": a.min_grade}
    points, areas, mrds = [], [], []
    if not a.no_usmin:
        points, areas = read_usmin(p("usmin"), a.bbox, report, a.dedupe_m)
    if not a.no_mrds:
        mrds = read_mrds(p("mrds"), a.bbox, a.min_grade, report)
    allpts = join(points, mrds, a.bbox, a.join_m, report)
    if a.outline:
        allpts, areas = clip_outline(allpts, areas, a.outline, report)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    write_gpkg(a.out, [("mine_points", ogr.wkbPoint, allpts), ("mine_areas", ogr.wkbMultiPolygon, areas)])
    rp = a.report or os.path.splitext(a.out)[0] + "_report.json"
    json.dump(report, open(rp, "w"), indent=1)
    print(f"   USMIN {report.get('usmin_points', 0)} points, {report.get('usmin_areas', 0)} areas; "
          f"MRDS {report.get('mrds_in_box', 0)} in box, {report['joined']} merged into a topo symbol"
          + (f" (median {report['joined_median_m']} m)" if report["joined"] else "")
          + f", {report['mrds_standalone']} on their own")
    if report.get("usmin_unmapped"):
        print("   feature types with no rule (kept as mine:class=other): " +
              ", ".join(f"{k} ({v})" for k, v in report["usmin_unmapped"].items()))


if __name__ == "__main__":
    main()
