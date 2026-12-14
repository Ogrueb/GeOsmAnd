#!/usr/bin/env python3
"""PBDB fossil collections -> site points and coarse-record areas, as GeoJSON.

Input: the caches written by fetch_fossil_sites.py (PBDB collections and
occurrences, US county outlines) and the build's rock units
(work/<name>/enriched.geojson from step 3 of build.py).

Each PBDB collection is sorted by how well its coordinates are known. PBDB
gives a two-letter code `prc`: the basis (T stated in text, L nearby
landmark, P political unit, M estimated from map, U unpublished field data)
and the precision (D degrees, M minutes, S seconds, or 1-8 decimal places).

  fine    seconds, or 3+ decimals, not placed by political unit.
          A point, good to about 100 m.
  approx  minutes or 2 decimals, not placed by political unit.
          A point, good to about 1 to 2 km.
  coarse  placed by political unit (P), whole degrees, or 1 decimal; also
          geogscale "basin". Often a county centre. Never drawn as a point.

Coarse collections are assigned to an area, only where that is confident:

  unit    The collection names a formation (or group), and that formation is
          mapped inside the area the record can lie in: its stated county
          (when the coordinate does lie in that county), or else a circle
          of 8 km around the coordinate for a 1-decimal record that was not
          placed by political unit. Whole-degree records and political-unit
          records with no county are never placed. Its ages must overlap
          the unit's (5 Myr slack). The output area is the formation's
          outcrop inside that county or circle, so it says "somewhere in the
          Morrison of Garfield County", which is what the record supports.
          Collections with the same formation and county share one area.
  county  No formation, or its formation is not mapped there, but the
          stated county agrees with the coordinate: the county outline.
  none    Neither is confident. Not on the map; still counted in the
          per-formation summary on the unit card (scripts/03d_fossils.py).

Every feature carries the protected flag from PBDB (FED: federal land, NPS:
National Park Service). Protected features get protected=yes, a magenta
marker colour and a protected-site warning at the start of `description`.

Outputs (in --out):
  fossil_sites.geojson   points (fine and approx); collections at the same
                         coordinates are merged into one site
  fossil_areas.geojson   polygons for coarse collections (unit and county)
  fossil_sites_report.json, fossil_sites_report.txt

Data: Paleobiology Database (paleobiodb.org), CC0. US county outlines:
US Census Bureau via us-atlas, public domain. Rock units: Macrostrat, CC BY 4.0.

Usage:
  prepare_fossil_sites.py --cache raw/<name> --counties raw/counties.json \
      --units work/<name>/enriched.geojson [--outline outlines/colorado.geojson] --out out/<name>_fossils
"""
import argparse, importlib.util, json, math, os, re, sys, time
from collections import Counter, defaultdict

from shapely.geometry import shape, mapping, Point, Polygon, MultiPolygon
from shapely import affinity, STRtree, union_all, make_valid
from shapely.prepared import prep

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
from fcio import iter_features, write_features  # noqa: E402

# the per-formation module: same name keys, groups and aliases, so a site
# and the unit card speak the same language
_spec = importlib.util.spec_from_file_location("fossils03d", os.path.join(SCRIPTS, "03d_fossils.py"))
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)

PROTECTED_COLOR = "#E6007E"   # magenta
SITE_COLOR = "#8D5A2B"        # brown
WARN = {
    "NPS": "PROTECTED SITE (National Park Service): collecting any fossil is prohibited. Look, photograph, leave it.",
    "FED": "PROTECTED SITE (federal land): fossils here are protected by law. Vertebrate fossils may only be "
           "collected with a federal permit. Leave the site undisturbed.",
}
AREA_WARN = "PROTECTED SITES: {n} of the {m} collections in this area are on {what}. Fossils there are protected by law."
PBDB_URL = "https://paleobiodb.org/classic/displayCollResults?collection_no={}"

# nominal radius in metres for the precision digit
FINE_R = {"S": 50, "3": 100, "4": 20, "5": 5, "6": 5, "7": 5, "8": 5}
APPROX_R = {"M": 1500, "2": 1000}
COARSE_R = {"D": 60000, "1": 8000, "P": 30000}


# ---------------------------------------------------------------- precision
def precision(c):
    """-> (class, radius_m, why)."""
    prc = (c.get("prc") or "").strip()
    if len(prc) != 2:
        return "coarse", COARSE_R["P"], "no precision code"
    basis, digit = prc[0], prc[1]
    if c.get("gsc") == "basin":
        return "coarse", COARSE_R["D"], "geographic scale: basin"
    if basis == "P":
        return "coarse", COARSE_R["P"], "placed by political unit"
    if digit in "D1":
        return "coarse", COARSE_R[digit], "degrees" if digit == "D" else "1 decimal place"
    if digit in APPROX_R:
        return "approx", APPROX_R[digit], "minutes" if digit == "M" else "2 decimal places"
    if digit in FINE_R:
        return "fine", FINE_R[digit], "seconds" if digit == "S" else f"{digit} decimal places"
    return "coarse", COARSE_R["P"], f"unknown code {prc}"


# ---------------------------------------------------------------- counties
def norm_county(s):
    s = (s or "").lower().replace("&", "and")
    s = re.sub(r"\b(county|co\.?|parish|borough)\b", " ", s)
    return re.sub(r"[^a-z]+", "", s)


def load_counties(path):
    """us-atlas TopoJSON -> {(state_name_lower, county_key): (name, geom)}, STRtree, list."""
    if not path or not os.path.exists(path):
        return {}, None, []
    t = json.load(open(path))
    sx, sy = t["transform"]["scale"]
    tx, ty = t["transform"]["translate"]
    arcs = []
    for arc in t["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(ids):
        pts = []
        for i in ids:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        return pts

    def geom(g):
        if g["type"] == "Polygon":
            polys = [g["arcs"]]
        elif g["type"] == "MultiPolygon":
            polys = g["arcs"]
        else:
            return None
        out = []
        for p in polys:
            rings = [r for r in (ring(r) for r in p) if len(r) >= 4]
            if rings:
                out.append(Polygon(rings[0], rings[1:]))
        if not out:
            return None
        return make_valid(MultiPolygon(out) if len(out) > 1 else out[0])

    states = {g["id"]: g["properties"]["name"].lower() for g in t["objects"]["states"]["geometries"]}
    by_key, items = {}, []
    for g in t["objects"]["counties"]["geometries"]:
        gm = geom(g)
        if gm is None:
            continue
        st = states.get(str(g["id"])[:2], "")
        name = g["properties"]["name"]
        rec = (name, st, gm)
        by_key[(st, norm_county(name))] = rec
        items.append(rec)
    return by_key, STRtree([r[2] for r in items]), items


def county_at(pt, tree, items):
    if tree is None:
        return None
    for i in tree.query(pt):
        if items[i][2].contains(pt):
            return items[i]
    return None


def circle(lon, lat, r_m):
    """A circle of r metres in lon/lat (an ellipse in degrees)."""
    c = Point(lon, lat).buffer(r_m / 111320.0, 32)
    return affinity.scale(c, xfact=1 / max(0.2, math.cos(math.radians(lat))), yfact=1, origin=(lon, lat))


# ---------------------------------------------------------------- formations
def coll_keys(c):
    """The formation (with aliases) and group keys a collection names."""
    ks = []
    k = F.key(c.get("sfm") or "")
    k = F.ALIASES.get(k, k)
    if k:
        ks.append(k)
    g = F.key(c.get("sgr") or "")
    if g and g not in ks:
        ks.append(g)
    return ks


def unit_keys(p, known, rx=None):
    """Formation keys a unit carries: strat_name parts, else name parts, else
    a known formation named inside the unit name ("Salt Wash Sandstone Member
    of the Morrison Formation", "Denver Formation or lower part of Dawson
    Arkose"); the age check still applies afterwards."""
    ks = [F.key(x) for x in F.parts(p.get("strat_name"))]
    ks = [F.ALIASES.get(k, k) for k in ks if k]
    ks = [k for k in ks if k in known]
    if not ks:
        ks = [k for k in (F.key(x) for x in F.parts(p.get("name"))) if k in known]
    if not ks and rx is not None:
        txt = " ".join(re.sub(r"[^a-z ]+", " ", (p.get(f) or "").lower()) for f in ("strat_name", "name"))
        ks = list(dict.fromkeys(m.group(1) for m in rx.finditer(txt)))
    return ks


def known_rx(known):
    ks = sorted((k for k in known if len(k) >= 5), key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(k) for k in ks) + r")\b") if ks else None


def unit_age(p):
    s = p.get("age_ma") or ""
    if s.count("-") != 1:
        return None, None
    return tuple(F.to_float(x) for x in s.split("-", 1))


def ages_overlap(c, ua, slack=5.0):
    t, b = ua
    lo, hi = F.to_float(c.get("lag")), F.to_float(c.get("eag"))
    if None in (t, b, lo, hi):
        return True
    return not (lo > b + slack or hi < t - slack)


# ---------------------------------------------------------------- taxa
def taxa_by_collection(occs):
    by = defaultdict(list)
    for o in occs:
        by[o.get("cid")].append(o)
    return by


def summary_text(occs, ngroups=6, ngenera=6):
    groups, genera, _ = F.summarise(occs)
    # summarise() ranks by collections; for one site rank genera by occurrences
    gen = Counter()
    for o in occs:
        g = re.sub(r"\s*\(.*", "", o.get("gnl") or "")
        if g and o.get("rnk") in (3, 4, 5) and not g.startswith("NO_") and not F.is_ichno(o):
            gen[g] += 1
    return groups[:ngroups], [g for g, _ in gen.most_common(ngenera)]


def fmt_age(c):
    lo, hi = F.to_float(c.get("lag")), F.to_float(c.get("eag"))
    iv = (c.get("oei") or "").strip()
    if lo is None or hi is None:
        return iv
    return f"{iv} ({hi:g}-{lo:g} Ma)" if iv else f"{hi:g}-{lo:g} Ma"


def cid_num(c):
    return int(str(c["oid"]).split(":")[-1])


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", required=True, help="folder with pbdb_colls.json and pbdb_occs.json")
    ap.add_argument("--counties", help="counties.json (us-atlas TopoJSON)")
    ap.add_argument("--units", required=True, help="enriched.geojson of the build")
    ap.add_argument("--outline", help="keep only collections inside this polygon (GeoJSON), 2 km slack")
    ap.add_argument("--slack", type=float, default=5.0, help="Myr of slack in the age check")
    ap.add_argument("--simplify-m", type=float, default=30, help="simplify area outlines (metres)")
    ap.add_argument("--max-circle-km", type=float, default=10,
                    help="without a county, place coarse records only if their error circle is this small")
    ap.add_argument("--shared-point", type=int, default=10,
                    help="this many collections on one coordinate make it a study-area point (approx)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    os.makedirs(a.out, exist_ok=True)

    colls = json.load(open(f"{a.cache}/pbdb_colls.json"))["records"]
    occs = json.load(open(f"{a.cache}/pbdb_occs.json"))["records"]
    taxa = taxa_by_collection(occs)
    county_by_key, ctree, citems = load_counties(a.counties)
    rep = {"collections_in_box": len(colls)}

    # ---- keep what is in the region
    if a.outline:
        og = union_all([shape(f["geometry"]) for f in iter_features(a.outline)])
        og = prep(og.buffer(0.01))
        kept = [c for c in colls if og.contains(Point(c["lng"], c["lat"]))]
        rep["outside_outline"] = len(colls) - len(kept)
        colls = kept
    rep["collections"] = len(colls)

    # ---- classify and check the county
    for c in colls:
        c["_cls"], c["_r"], c["_why"] = precision(c)
        c["_pt"] = Point(c["lng"], c["lat"])
        c["_keys"] = coll_keys(c)
        at = county_at(c["_pt"], ctree, citems)
        c["_county_at"] = at
        stated = None
        if c.get("cny"):
            stated = county_by_key.get(((c.get("stp") or "").lower(), norm_county(c["cny"])))
        # the stated county agrees with the coordinate (whatever state PBDB wrote)
        c["_county_ok"] = bool(at and c.get("cny") and norm_county(at[0]) == norm_county(c["cny"]))
        c["_state_mismatch"] = bool(at and (c.get("stp") or "").lower() != at[1])
        c["_county_conflict"] = bool(c.get("cny") and at and not c["_county_ok"])
        c["_stated_county_found"] = stated is not None
    rep["precision"] = dict(Counter(c["_cls"] for c in colls))
    rep["precision_codes"] = {k: dict(Counter(c.get("prc") or "" for c in colls if c["_cls"] == k))
                              for k in ("fine", "approx", "coarse")}
    rep["protected"] = {k: dict(Counter(c.get("ptd") or "none" for c in colls if c["_cls"] == k))
                        for k in ("fine", "approx", "coarse")}
    rep["state_field_disagrees_with_coordinate"] = sorted(c["oid"] for c in colls if c["_state_mismatch"])
    rep["county_field_disagrees_with_coordinate"] = sum(c["_county_conflict"] for c in colls)

    # ---- one pass over the units: unit at each point, and the outcrop of
    # every formation a collection names (kept only for those formations)
    known = {k for c in colls for k in c["_keys"]}
    rx = known_rx(known)
    pts = [c for c in colls if c["_cls"] != "coarse"]
    ptree = STRtree([c["_pt"] for c in pts])
    outcrop = defaultdict(list)          # key -> [(geom, (top, base))]
    n_units = 0
    for f in iter_features(a.units):
        n_units += 1
        p = f["properties"]
        ks = unit_keys(p, known, rx)
        g = None
        if ks:
            g = make_valid(shape(f["geometry"]))
            ua = unit_age(p)
            for k in ks:
                outcrop[k].append((g, ua))
        hits = ptree.query(shape(f["geometry"]) if g is None else g, predicate="contains") if pts else []
        for i in hits:
            c = pts[i]
            # several maps can overlap after the merge; keep the first (the merge picks one)
            c.setdefault("_unit", (p, ks))
    rep["units_read"] = n_units
    rep["formations_named_by_collections"] = len(known)
    rep["formations_mapped"] = len(outcrop)
    otrees = {k: STRtree([g for g, _ in v]) for k, v in outcrop.items()}

    def matched_outcrop(c, area):
        """Unit polygons of the collection's formation, age-consistent, inside area."""
        out = []
        for k in c["_keys"]:
            if k not in otrees:
                continue
            for i in otrees[k].query(area, predicate="intersects"):
                g, ua = outcrop[k][i]
                if ages_overlap(c, ua, a.slack):
                    out.append((k, g))
            if out:          # formation first; group only if the formation gave nothing
                break
        return out

    # ---- site points
    check = Counter()
    for c in pts:
        p, ks = c.get("_unit", (None, []))
        mine = set(c["_keys"])
        if not mine:
            c["_check"] = "no_formation"
        elif p is None:
            c["_check"] = "no_unit"
        elif mine & set(ks) and ages_overlap(c, unit_age(p), a.slack):
            c["_check"] = "agrees"
        elif matched_outcrop(c, circle(c["lng"], c["lat"], max(c["_r"], 250))):
            c["_check"] = "nearby"      # its formation is mapped within the location error
        elif p.get("geology_class") == "unconsolidated" and \
                matched_outcrop(c, circle(c["lng"], c["lat"], max(c["_r"], 1500))):
            c["_check"] = "under_cover"  # mapped as alluvium etc., its formation crops out close by
        else:
            c["_check"] = "differs"
        check[(c["_cls"], c["_check"])] += 1
    rep["site_formation_check"] = {f"{k[0]} {k[1]}": v for k, v in sorted(check.items())}

    stacks = defaultdict(list)
    for c in pts:
        stacks[(round(c["lat"], 6), round(c["lng"], 6))].append(c)
    site_feats = []
    for (lat, lng), cs in stacks.items():
        cs.sort(key=lambda c: -(c.get("noc") or 0))
        c0 = cs[0]
        allocc = [o for c in cs for o in taxa.get(c["oid"], [])]
        groups, genera = summary_text(allocc)
        ptd = next((c.get("ptd") for c in cs if c.get("ptd") == "NPS"), None) or \
            next((c.get("ptd") for c in cs if c.get("ptd")), None)
        cls = "fine" if all(c["_cls"] == "fine" for c in cs) else "approx"
        r = max(c["_r"] for c in cs)
        fms = list(dict.fromkeys(x for c in cs for x in [c.get("sfm") or c.get("sgr")] if x))
        name = c0.get("nam") or "Fossil site"
        shared = len(cs) >= a.shared_point
        if shared:
            # many differently named localities on one coordinate: the point
            # stands for a study area, not a spot (e.g. 300 DMNH localities)
            cls, r = "approx", max(r, 2000)
            fm1 = re.sub(r"\s+(Fm\.?|Formation)$", "", fms[0]) if fms else "Fossil"
            name = f"{fm1} fossils ({len(cs)} sites)"   # short: it is the on-map label
        elif len(cs) > 1:
            name += f" (+{len(cs) - 1} more)"
        unit = c0.get("_unit", (None, []))[0]
        desc = []
        if ptd:
            desc.append(WARN[ptd])
        if groups:
            desc.append("Fossils: " + ", ".join(groups) + ".")
        if genera:
            desc.append("Genera: " + ", ".join(genera) + ".")
        if fms:
            desc.append("Formation: " + "; ".join(fms[:3]) + ".")
        desc.append("Age: " + fmt_age(c0) + ".")
        desc.append(f"Location good to about {r if r < 1000 else f'{r / 1000:g} km'}"
                    f"{' m' if r < 1000 else ''} (PBDB).")
        if shared:
            desc.append(f"{len(cs)} PBDB collections share this point; it stands for a wider study area.")
        if c0["_check"] == "differs":
            desc.append("The map shows a different unit at this point.")
        desc.append(f"PBDB collection {cid_num(c0)}" + (f" and {len(cs) - 1} more" if len(cs) > 1 else "") + ".")
        props = {
            "geology": "fossil_site",
            "geological": "outcrop",        # so OsmAnd indexes it as a POI and a tap opens the card
            "name": name,
            "fossil:groups": "; ".join(groups),
            "fossil:genera": "; ".join(genera),
            "fossil:occurrences": str(sum(c.get("noc") or 0 for c in cs)),
            "fossil:collections": str(len(cs)),
            "fossil:precision": cls,
            "fossil:uncertainty_m": str(r),
            "fossil:shared_point": "yes" if shared else "no",
            "fossil:unit_check": c0["_check"],
            "fossil:environment": c0.get("env") or "",
            "geology:formation": "; ".join(fms[:3]),
            "geology:member": c0.get("smb") or "",
            "age": fmt_age(c0),
            "unit_at_point": (unit or {}).get("name", ""),
            "protected": "yes" if ptd else "no",
            "protection:agency": ptd or "",
            "marker:color": PROTECTED_COLOR if ptd else SITE_COLOR,
            "description": " ".join(desc),
            "ref:pbdb": ";".join(str(cid_num(c)) for c in cs),
            "website": PBDB_URL.format(cid_num(c0)),
            "source:ref": c0.get("ref") or "",
            "source": "Paleobiology Database (CC0)",
        }
        site_feats.append({"type": "Feature", "geometry": mapping(Point(lng, lat)), "properties": props})
    rep["site_points"] = len(site_feats)
    rep["site_points_protected"] = dict(Counter(f["properties"]["protection:agency"] or "none" for f in site_feats))
    rep["collections_merged_into_shared_points"] = sum(len(v) - 1 for v in stacks.values())

    # ---- coarse: unit areas and counties
    coarse = [c for c in colls if c["_cls"] == "coarse"]
    unit_groups = defaultdict(list)     # (formation key, area id) -> collections
    county_groups = defaultdict(list)
    area_geom = {}
    outcome = Counter()
    reasons = Counter()
    for c in coarse:
        if c["_county_ok"]:
            aid, area = "county:" + c["_county_at"][1] + ":" + c["_county_at"][0], c["_county_at"][2]
            label = c["_county_at"][0] + " County"
        elif c["_r"] <= a.max_circle_km * 1000 and c["_why"] != "placed by political unit":
            r = c["_r"]
            aid, area = f"circle:{c['oid']}", circle(c["lng"], c["lat"], r)
            label = f"within {r / 1000:g} km of the reported spot"
        else:
            # a political-unit point with no county, or whole degrees: the
            # record could be anywhere in a region we can't name; not confident
            aid = area = None
        m = matched_outcrop(c, area) if c["_keys"] and area is not None else []
        if m:
            k = m[0][0]
            unit_groups[(k, aid)].append(c)
            area_geom[aid] = (area, label)
            c["_assigned"] = "unit"
        elif c["_county_ok"]:
            county_groups[aid].append(c)
            area_geom[aid] = (area, label)
            c["_assigned"] = "county"
            reasons["county: " + ("no formation named" if not c["_keys"] else
                                  "formation not mapped in the county" if any(k in otrees for k in c["_keys"])
                                  else "formation not on the map")] += 1
        else:
            c["_assigned"] = "none"
            reasons["none: " + ("county disagrees with the coordinate" if c["_county_conflict"] else
                                "no county given" if not c.get("cny") else "county not found") +
                    ("" if area is not None else " (region too vague)") +
                    ("; no formation named" if not c["_keys"] else
                     "; formation not mapped nearby" if any(k in otrees for k in c["_keys"])
                     else "; formation not on the map")] += 1
        outcome[c["_assigned"]] += 1
    rep["coarse_outcome"] = dict(outcome)
    rep["coarse_reasons"] = dict(reasons.most_common())
    rep["coarse_protected_by_outcome"] = {o: dict(Counter(c.get("ptd") or "none" for c in coarse if c["_assigned"] == o))
                                          for o in outcome}

    tol = a.simplify_m / 111320.0

    def area_props(kind, cs, name, label, extra=None):
        allocc = [o for c in cs for o in taxa.get(c["oid"], [])]
        groups, genera = summary_text(allocc)
        prot = Counter(c.get("ptd") for c in cs if c.get("ptd"))
        npr = sum(prot.values())
        what = ("National Park Service land" if set(prot) == {"NPS"} else
                "federal land" if set(prot) == {"FED"} else "federal or National Park Service land")
        desc = []
        if npr:
            desc.append(AREA_WARN.format(n=npr, m=len(cs), what=what))
        desc.append(f"{len(cs)} fossil collection{'s' if len(cs) > 1 else ''} reported {label}; "
                    "PBDB gives no exact spot.")
        if groups:
            desc.append("Fossils: " + ", ".join(groups) + ".")
        if genera:
            desc.append("Genera: " + ", ".join(genera) + ".")
        ages = sorted({fmt_age(c) for c in cs})
        if len(ages) <= 3:
            desc.append("Age: " + "; ".join(ages) + ".")
        props = {
            "geology": "fossil_area",
            "fossil:area": kind,
            "name": name,
            "fossil:groups": "; ".join(groups),
            "fossil:genera": "; ".join(genera),
            "fossil:collections": str(len(cs)),
            "fossil:occurrences": str(sum(c.get("noc") or 0 for c in cs)),
            "fossil:precision": "coarse",
            "protected": "yes" if npr else "no",
            "protection:agency": ";".join(sorted(prot)),
            "fossil:protected_collections": str(npr),
            "marker:color": PROTECTED_COLOR if npr else SITE_COLOR,
            "description": " ".join(desc),
            "ref:pbdb": ";".join(str(cid_num(c)) for c in sorted(cs, key=cid_num)),
            "source": "Paleobiology Database (CC0)",
        }
        props.update(extra or {})
        return props

    area_feats = []
    for (k, aid), cs in sorted(unit_groups.items(), key=lambda kv: -len(kv[1])):
        area, label = area_geom[aid]
        pieces = [g.intersection(area) for c in cs[:1] for _, g in matched_outcrop(c, area)]
        g = union_all([x for x in pieces if not x.is_empty])
        g = make_valid(g.simplify(tol, preserve_topology=True))
        g = MultiPolygon([x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon" and not x.is_empty]) \
            if g.geom_type not in ("Polygon", "MultiPolygon") else g
        if g.is_empty:
            for c in cs:
                c["_assigned"] = "none"
            continue
        fm = Counter(c.get("sfm") or c.get("sgr") for c in cs).most_common(1)[0][0]
        fm_label = fm if re.search(r"\b(Fm|Formation|Group|Gp|Shale|Limestone|Sandstone|Beds?)\b", fm or "") \
            else f"{fm} Formation"
        name = f"{fm_label}, {label}" if aid.startswith("county:") else f"{fm_label} (approximate)"
        lbl = f"from the {fm_label} {'in ' + label if aid.startswith('county:') else label}"
        area_feats.append({"type": "Feature", "geometry": mapping(g),
                           "properties": area_props("unit", cs, name, lbl,
                                                    {"geology:formation": fm, "fossil:area_basis": label})})
    for aid, cs in sorted(county_groups.items(), key=lambda kv: -len(kv[1])):
        area, label = area_geom[aid]
        g = make_valid(area.simplify(tol, preserve_topology=True))
        area_feats.append({"type": "Feature", "geometry": mapping(g),
                           "properties": area_props("county", cs, f"Fossil collections, {label}", "in " + label,
                                                    {"fossil:area_basis": label})})
    # One tappable marker per area (a bare area opens no card in OsmAnd and
    # its label did not draw). County-wide areas get the marker only.
    marker_feats = []
    for f in area_feats:
        g = shape(f["geometry"])
        big = max(getattr(g, "geoms", [g]), key=lambda x: x.area)
        mp = dict(f["properties"], geology="fossil_area_marker", geological="outcrop")
        marker_feats.append({"type": "Feature", "geometry": mapping(big.representative_point()), "properties": mp})
    area_feats = [f for f in area_feats if f["properties"]["fossil:area"] != "county"]
    rep["area_markers"] = len(marker_feats)
    rep["area_features"] = dict(Counter(f["properties"]["fossil:area"] for f in area_feats))
    rep["area_collections"] = {k: sum(int(f["properties"]["fossil:collections"]) for f in area_feats
                                      if f["properties"]["fossil:area"] == k) for k in ("unit",)}

    meta = {"source": "Paleobiology Database (paleobiodb.org), CC0; county outlines US Census via us-atlas "
                      "(public domain); rock units Macrostrat (CC BY 4.0)",
            "fetched": json.load(open(f"{a.cache}/pbdb_colls.json")).get("fetched")}
    write_features(f"{a.out}/fossil_sites.geojson", site_feats + marker_feats, **meta)
    write_features(f"{a.out}/fossil_areas.geojson", area_feats, **meta)
    rep["seconds"] = round(time.time() - t0, 1)
    json.dump(rep, open(f"{a.out}/fossil_sites_report.json", "w"), indent=1)

    # ---- text report
    L = [f"PBDB collections in box: {rep['collections_in_box']}; in the region: {rep['collections']}",
         "Precision: " + ", ".join(f"{k} {v}" for k, v in rep["precision"].items()),
         f"Site points: {rep['site_points']} ({rep['collections_merged_into_shared_points']} collections "
         f"merged into shared points); protected: {rep['site_points_protected']}",
         "Site formation check (mapped unit at the point vs the formation PBDB names):"]
    L += [f"  {k:28} {v}" for k, v in rep["site_formation_check"].items()]
    L += [f"Coarse: {len(coarse)} -> " + ", ".join(f"{k} {v}" for k, v in rep["coarse_outcome"].items()),
          f"  areas: {rep['area_features']} holding {rep['area_collections']} collections; "
          f"{rep['area_markers']} area markers (county areas are markers only)",
          "  why not on a unit:"]
    L += [f"    {k:60} {v}" for k, v in rep["coarse_reasons"].items()]
    L += ["Protected by outcome: " + json.dumps(rep["coarse_protected_by_outcome"]),
          f"State field disagrees with the coordinate: {len(rep['state_field_disagrees_with_coordinate'])}; "
          f"county field disagrees: {rep['county_field_disagrees_with_coordinate']}",
          "", "Largest unit areas:"]
    for f in [x for x in area_feats if x["properties"]["fossil:area"] == "unit"][:15]:
        p = f["properties"]
        L.append(f"  {p['name'][:60]:60} {p['fossil:collections']:>4} coll  prot {p['fossil:protected_collections']:>3}  {p['fossil:groups']}")
    txt = "\n".join(L) + "\n"
    open(f"{a.out}/fossil_sites_report.txt", "w").write(txt)
    print(txt)


if __name__ == "__main__":
    main()
