#!/usr/bin/env python3
"""Clip a build to the region's real outline (a state's border), not just its box.

A state's bounding box also takes in slivers of its neighbours. Since 26 Nov
2026 every layer of a state build is cut to the state's own border, so a
Colorado file holds Colorado only:

  * units: cut to the outline right after the merge (02_merge.py), so the
    enrichment, the fossils and ATTRIBUTION.md see only what is kept;
  * faults, folds and dikes: cut after the Qfaults step, so the fault tap
    markers (made from the lines in 04_normalise.sh) fall inside too;
  * mines and strike-and-dip: a point is kept if it lies inside the outline
    (mine areas are cut like units).

Outlines: <pipeline>/outlines/<region>.geojson ships with the pipeline for
Colorado. For other states, `outline.py fetch` downloads the state's
boundary from USGS The National Map (Governmental Unit Boundaries, from the
US Census Bureau, public domain) once and caches it in raw/outlines/.

  outline.py fetch colorado --name Colorado -o raw/outlines/colorado.geojson
  outline.py clip IN.geojson OUT.geojson --outline colorado.geojson [--min-area 500]

`clip` reads and writes the one-feature-per-line GeoJSON of fcio.py. It
keeps polygon parts of at least --min-area square metres and line parts of
any length, drops features left empty, and prints what it removed.
"""
import argparse, json, math, os, sys, tempfile, zipfile

TNM = os.environ.get("TNM_GOVTUNIT",
                     "https://prd-tnm.s3.amazonaws.com/StagedProducts/GovtUnit/GPKG/GOVTUNIT_{state}_State_GPKG.zip")
HERE = os.path.dirname(os.path.abspath(__file__))


def load(path):
    """The outline as one shapely (Multi)Polygon."""
    from shapely.geometry import shape
    from shapely.ops import unary_union
    from shapely.validation import make_valid
    d = json.load(open(path, encoding="utf-8"))
    feats = d["features"] if d.get("type") == "FeatureCollection" else [d]
    g = unary_union([make_valid(shape(f["geometry"] if "geometry" in f else f)) for f in feats])
    if g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon"):
        sys.exit(f"{path}: no polygon outline found")
    return g


class Outline:
    """Fast inside tests and cuts against an outline."""

    def __init__(self, path):
        from shapely.prepared import prep
        self.geom = load(path)
        self.prep = prep(self.geom)
        self.boundary = prep(self.geom.boundary)
        self.bounds = self.geom.bounds

    def contains_xy(self, lon, lat):
        from shapely.geometry import Point
        w, s, e, n = self.bounds
        if not (w <= lon <= e and s <= lat <= n):
            return False
        return self.prep.intersects(Point(lon, lat))

    def cut(self, g):
        """g cut to the outline: g itself if wholly inside, None if wholly outside."""
        if not self.prep.intersects(g):
            return None
        if not self.boundary.intersects(g):
            return g           # touches the outline's area but not its edge: inside
        return g.intersection(self.geom)


def _parts(g, dim):
    """Flatten g into its parts of one dimension (2 polygons, 1 lines)."""
    if g is None or g.is_empty:
        return []
    if hasattr(g, "geoms"):
        return [p for x in g.geoms for p in _parts(x, dim)]
    t = g.geom_type
    if dim == 2 and t == "Polygon":
        return [g]
    if dim == 1 and t in ("LineString", "LinearRing"):
        return [g] if g.length > 0 else []
    return []


def area_m2(p):
    lat = p.centroid.y
    return p.area * 111320.0 * 110574.0 * math.cos(math.radians(lat))


def read_head(path):
    """The FeatureCollection's members other than features (name, attribution ...)."""
    with open(path, encoding="utf-8") as r:
        first = r.readline()
    if '"fcio": 1' in first:
        return json.loads(first.split(', "fcio": 1')[0] + "}")
    d = json.load(open(path, encoding="utf-8"))
    return {k: v for k, v in d.items() if k != "features"}


def clip_file(src, dst, outline_path, min_area=500.0, recount=None):
    sys.path.insert(0, HERE)
    from fcio import iter_features, FeatureWriter
    from shapely.geometry import shape, mapping, MultiPolygon, MultiLineString
    from shapely.validation import make_valid
    o = Outline(outline_path)
    head = {k: v for k, v in read_head(src).items() if k not in ("type",)}
    tmp = dst + ".clip.tmp"
    w = FeatureWriter(tmp, **head)
    n_in = n_cut = n_gone = 0
    per_src = {}
    def keep(f):
        sid = (f.get("properties") or {}).get("source_id")
        per_src[sid] = per_src.get(sid, 0) + 1
        w.add(f)
    for f in iter_features(src):
        n_in += 1
        if not f.get("geometry"):
            n_gone += 1
            continue
        g = shape(f["geometry"])
        if not g.is_valid:
            g = make_valid(g)
        c = o.cut(g)
        if c is g:
            keep(f)
            continue
        dim = 2 if g.geom_type in ("Polygon", "MultiPolygon") else 1 if "Line" in g.geom_type else 0
        if dim == 0:
            if c is None or c.is_empty:
                n_gone += 1
            else:
                keep(f)
            continue
        parts = _parts(c, dim)
        if dim == 2:
            parts = [p for p in parts if area_m2(p) >= min_area]
        if not parts:
            n_gone += 1
            continue
        n_cut += 1
        if dim == 2:
            ng = parts[0] if len(parts) == 1 and g.geom_type == "Polygon" else MultiPolygon(parts)
        else:
            ng = parts[0] if len(parts) == 1 and g.geom_type == "LineString" else MultiLineString(parts)
        keep(dict(f, geometry=mapping(ng)))
    w.close()
    os.replace(tmp, dst)
    print(f"   {os.path.basename(src)}: {n_in} features, {n_cut} cut at the outline, "
          f"{n_gone} outside it removed, {w.n} kept", flush=True)
    if recount:
        # sources_kept.json (02_merge.py) counts units per source map for ATTRIBUTION.md:
        # count again, so a map that only supplied the neighbours' slivers drops out
        used = json.load(open(recount))
        for u in used:
            before = u.get("kept_in_region") or 0
            u["kept_in_region"] = per_src.get(u["source_id"], per_src.get(str(u["source_id"]), 0))
            if before != u["kept_in_region"]:
                u["kept_before_outline"] = before
                print(f"     source {u['source_id']}: {before} -> {u['kept_in_region']} units"
                      + ("  (now none: dropped from ATTRIBUTION.md)" if before and not u["kept_in_region"] else ""))
        json.dump(used, open(recount + ".tmp", "w"), indent=1)
        os.replace(recount + ".tmp", recount)
    return n_in, n_cut, n_gone, w.n


def fetch(region, name, out):
    """Download the state's boundary from The National Map and write it as GeoJSON."""
    import requests
    from osgeo import ogr, osr
    url = TNM.format(state=name.replace(" ", "_"))
    print(f"   downloading the {name} outline: {url}", flush=True)
    with tempfile.TemporaryDirectory() as td:
        z = os.path.join(td, "govtunit.zip")
        with requests.get(url, stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(z, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        with zipfile.ZipFile(z) as zf:
            gp = next(n for n in zf.namelist() if n.lower().endswith(".gpkg"))
            zf.extract(gp, td)
        ds = ogr.Open(os.path.join(td, gp))
        lyr = ds.GetLayerByName("GU_StateOrTerritory")
        dst = osr.SpatialReference(); dst.ImportFromEPSG(4326)
        dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        src = lyr.GetSpatialRef(); src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        tr = osr.CoordinateTransformation(src, dst)
        geoms = []
        for f in lyr:
            if (f.GetField("STATE_NAME") or "").lower() == name.lower():
                g = f.GetGeometryRef().Clone(); g.Transform(tr)
                geoms.append(json.loads(g.ExportToJson()))
        if not geoms:
            sys.exit(f"no state named {name!r} in {url}")
    feats = [{"type": "Feature", "geometry": g,
              "properties": {"state": name, "source": "USGS The National Map, Governmental Unit Boundaries "
                             "(layer GU_StateOrTerritory; boundary from the U.S. Census Bureau). Public domain.",
                             "url": url}} for g in geoms]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump({"type": "FeatureCollection", "features": feats}, open(out + ".tmp", "w"), separators=(",", ":"))
    os.replace(out + ".tmp", out)
    print(f"   outline written to {out}")


def find(region, name, raw="raw/outlines", fetch_missing=True):
    """The outline file for a named region: shipped copy, cached copy, or a fresh download."""
    for p in (os.path.join(os.path.dirname(HERE), "outlines", f"{region}.geojson"),
              os.path.join(raw, f"{region}.geojson")):
        if os.path.exists(p):
            return p
    if not fetch_missing:
        return None
    p = os.path.join(raw, f"{region}.geojson")
    fetch(region, name, p)
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download a state's outline")
    f.add_argument("region"); f.add_argument("--name", required=True, help="state name, e.g. 'New Mexico'")
    f.add_argument("-o", "--out", required=True)
    c = sub.add_parser("clip", help="cut a GeoJSON layer to an outline")
    c.add_argument("src"); c.add_argument("dst"); c.add_argument("--outline", required=True)
    c.add_argument("--min-area", type=float, default=500.0, help="drop polygon parts under this many m² (500)")
    c.add_argument("--recount", help="sources_kept.json to update with the units each source map keeps")
    a = ap.parse_args()
    if a.cmd == "fetch":
        fetch(a.region, a.name, a.out)
    else:
        clip_file(a.src, a.dst, a.outline, a.min_area, a.recount)


if __name__ == "__main__":
    main()
