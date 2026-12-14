#!/usr/bin/env python3
"""Mineral belt add-on: the Colorado Mineral Belt outline -> <Name>_mineral_belt_2.obf.

  mineralbelt/build_mineral_belt.py colorado
  mineralbelt/build_mineral_belt.py --bbox W S E N --name x

Runs beside build.py, which calls it unless --no-mineral-belt. Exits 3, having
written nothing, when the belt does not reach the box (every region outside
Colorado).

Input, fetched once and cached in raw/: COMB_outlines.zip from Wilson, A.B.,
2017, Shapefile to accompany Colorado Mineral Belt revisited, USGS data release,
https://doi.org/10.5066/F78S4N46 (public domain). Of its outlines this uses the
one proposed by Wilson and Sims (2003, USGS Open-File Report 03-046).

The belt is stored as lines, never as an area, so the style draws an outline and
unit colours stay as they are. A bare line opens no card in OsmAnd, so a marker
point (a POI) sits about every 45 km along each edge and carries the description.
Output in <out> (default out/<name>/):
  <Name>_2.obf                 the add-on map
  mineral_belt_report.json     counts
The geology style (hideMineralBelt) draws it.
"""
import argparse, io, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile
from xml.sax.saxutils import quoteattr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ITEM = "https://www.sciencebase.gov/catalog/item/58b07161e4b01ccd54fb2b26?format=json"
ZIP_NAME = "COMB_outlines.zip"
UA = "geology-obf-builder/1.0 (OsmAnd offline geology map)"
BELT_SOURCE = "Wilson_Sims_2002_proposed"     # value of the shapefile's Source field
BELT_NAME = "Colorado Mineral Belt"
MARKER_KM = 45
DOI = "https://doi.org/10.5066/F78S4N46"
DESC = ("Northeast-trending zone of Late Cretaceous and Tertiary intrusions and ore deposits, from the San Juan "
        "Mountains to the Front Range near Boulder. Most of Colorado's historic metal production came from within it. "
        "Outline: Wilson and Sims, 2003, Colorado mineral belt revisited (USGS Open-File Report 03-046); "
        "dashed where the edge is uncertain.")


def fetch(raw):
    """raw/mineral_belt/COMB_outlines.shp, downloading the zip from ScienceBase if it is not cached."""
    d = os.path.join(raw, "mineral_belt")
    shp = os.path.join(d, "COMB_outlines.shp")
    if os.path.exists(shp):
        print("COMB_outlines.shp: cached")
        return shp
    import requests
    os.makedirs(d, exist_ok=True)
    for attempt in range(3):
        try:
            item = requests.get(ITEM, timeout=120, headers={"User-Agent": UA}).json()
            url = next(f["url"] for f in item["files"] if f["name"] == ZIP_NAME)
            z = requests.get(url, timeout=300, headers={"User-Agent": UA})
            z.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
                for n in zf.namelist():
                    if os.path.basename(n).startswith("COMB_outlines.") and not n.endswith("/"):
                        open(os.path.join(d, os.path.basename(n)), "wb").write(zf.read(n))
            if os.path.exists(shp):
                print(f"COMB_outlines.zip: {len(z.content) / 1e3:.0f} kB")
                return shp
        except Exception as ex:   # network, JSON, zip: all mean "try again, then give up"
            print(f"ScienceBase: {ex}, retrying", file=sys.stderr)
        time.sleep(5 * 4 ** attempt)
    print(f"Could not download {ZIP_NAME} from ScienceBase ({DOI}). Rerun later, or unzip it into {d}/ yourself.",
          file=sys.stderr)
    sys.exit(2)


def prepare(shp, bbox, osm_path):
    """Write the OSM XML; return {"lines": n, "markers": n}."""
    from osgeo import ogr, osr
    from shapely import wkb
    from shapely.geometry import box
    ogr.UseExceptions()
    ds = ogr.Open(shp); lyr = ds.GetLayer()
    wgs = osr.SpatialReference(); wgs.ImportFromEPSG(4326); wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    src = lyr.GetSpatialRef(); src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, wgs)
    clip = box(*bbox)
    nid = 0; nodes = []; ways = []

    def tags(t):
        return "".join(f"<tag k={quoteattr(k)} v={quoteattr(str(v))}/>" for k, v in t.items())

    def node(lon, lat, t=None):
        nonlocal nid
        nid -= 1
        nodes.append(f'<node id="{nid}" lat="{lat:.6f}" lon="{lon:.6f}" version="1">{tags(t or {})}</node>')
        return nid

    def way(coords, t):
        nonlocal nid
        ids = [node(x, y) for x, y in coords]
        nid -= 1
        ways.append(f'<way id="{nid}" version="1">' + "".join(f'<nd ref="{i}"/>' for i in ids) + tags(t) + "</way>")

    nline = nmark = 0
    for f in lyr:
        if f["Source"] != BELT_SOURCE or f.GetGeometryRef() is None:
            continue
        cert = "approximate" if f["boundary"] == "dashed" else "certain"
        g = f.GetGeometryRef()
        m = wkb.loads(bytes(g.ExportToWkb()))            # metres, for the marker spacing
        g2 = g.Clone(); g2.Transform(tr)
        ll = wkb.loads(bytes(g2.ExportToWkb()))
        parts = list(ll.geoms) if ll.geom_type.startswith("Multi") else [ll]
        mparts = list(m.geoms) if m.geom_type.startswith("Multi") else [m]
        for p, mp in zip(parts, mparts):
            inside = p.intersection(clip)
            pieces = [q for q in (list(inside.geoms) if hasattr(inside, "geoms") else [inside])
                      if q.geom_type == "LineString" and len(q.coords) > 1]
            for q in pieces:
                way(list(q.coords), {"geology": "mineral_belt", "name": BELT_NAME, "belt:certainty": cert,
                                     "source": "USGS (Wilson 2017, doi 10.5066/F78S4N46)"})
                nline += 1
            # markers are spaced along the whole edge, so a small box gets the same ones as the state build
            k = max(1, round(mp.length / 1000 / MARKER_KM))
            for i in range(k):
                pt = p.interpolate((i + 0.5) / k, normalized=True)
                if clip.contains(pt):
                    node(pt.x, pt.y, {"geology": "belt_point", "geological": "outcrop", "geology:tap": "belt",
                                      "name": BELT_NAME + " (edge)", "description": DESC, "website": DOI,
                                      "source": "USGS (Wilson 2017)"})
                    nmark += 1
    if nline:
        open(osm_path, "w", encoding="utf-8").write(
            '<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6">\n' + "\n".join(nodes) + "\n" + "\n".join(ways) + "\n</osm>\n")
    return {"lines": nline, "markers": nmark}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("region", nargs="?")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    ap.add_argument("--name")
    ap.add_argument("--data", default=".")
    ap.add_argument("--out", help="folder for the OBF and report (default out/<name>)")
    ap.add_argument("--no-obf", action="store_true", help="stop after the OSM XML")
    a = ap.parse_args()

    R = json.load(open(os.path.join(ROOT, "regions.json")))
    R.pop("_note", None)
    key = re.sub(r"[^a-z]+", "_", (a.region or "").lower()).strip("_") or None
    if key and key not in R and not a.bbox:
        ap.error(f"unknown region '{a.region}'")
    if not key and not a.bbox:
        ap.error("give a region or --bbox W S E N")
    bbox = a.bbox or R[key]["bbox"]
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", a.name or f"{key or 'custom'}_mineral_belt")
    os.chdir(a.data)
    out = a.out or f"out/{name}"
    wrk = f"work/{name}"
    os.makedirs(wrk, exist_ok=True)

    print("\n== 1/3 fetch the belt outline (USGS, Wilson 2017)", flush=True)
    shp = fetch("raw")
    print("\n== 2/3 lines and markers to OSM XML", flush=True)
    osm = f"{wrk}/{name}.osm"
    rep = prepare(shp, bbox, osm)
    if not rep["lines"]:
        print("The Colorado Mineral Belt does not reach this box: no mineral belt add-on.")
        shutil.rmtree(wrk, ignore_errors=True)
        sys.exit(3)
    os.makedirs(out, exist_ok=True)
    json.dump({"belt": rep, "source": DOI}, open(f"{out}/mineral_belt_report.json", "w"), indent=1)
    print(json.dumps(rep))
    if a.no_obf:
        return
    # 06_build_obf.sh takes its rendering types from <its folder>/../osmand/;
    # run a copy beside a combined file so the shared one stays untouched.
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(f"{tmp}/scripts"); os.makedirs(f"{tmp}/osmand")
        shutil.copy(f"{ROOT}/scripts/06_build_obf.sh", f"{tmp}/scripts/")
        base = open(f"{ROOT}/osmand/geology_rendering_types.xml", encoding="utf-8").read()
        if 'name="geology_mineral_belt"' not in base:
            base += "\n" + open(f"{HERE}/osmand/belt_rendering_types.xml", encoding="utf-8").read()
        open(f"{tmp}/osmand/geology_rendering_types.xml", "w", encoding="utf-8").write(base)
        for f in os.listdir(out):
            if f.endswith(".obf") and f.lower().startswith(name.lower()):
                os.remove(os.path.join(out, f))
        print("\n== 3/3 OBF (mineral belt only)", flush=True)
        r = subprocess.run(["bash", f"{tmp}/scripts/06_build_obf.sh", osm, out + "/"],
                           env=dict(os.environ, INDEX_POI="true",
                                    MAP_ZOOMS=os.environ.get("BELT_MAP_ZOOMS", "6-8;9-10;11-12;13-14;15-")))
        if r.returncode:
            print(f"\nStopped at the OBF step (exit {r.returncode}).", file=sys.stderr)
            sys.exit(1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in os.listdir(out):
        if f.endswith(".gen.log"):
            os.remove(os.path.join(out, f))
    print(f"\nDone: {os.path.abspath(out)} ({rep['lines']} lines, {rep['markers']} markers)")


if __name__ == "__main__":
    main()
