#!/usr/bin/env python3
"""Strike and dip add-on: measured bedding and foliation -> <Name>_strike_dip_2.obf.

  strikedip/build_strikedip.py colorado --csv Structural_Orientations_CSV.zip
  strikedip/build_strikedip.py --bbox W S E N --name x

Runs on its own beside build.py (which calls it unless --no-strike-dip) and
needs no Macrostrat polygon fetch. Inputs (see fetch_points.py):
  * Horton and Caine 2019, USGS data release doi:10.5066/P96RZ6H8 (public
    domain): 19,033 measurements from 24 Front Range maps. Pass --csv, or put
    the zip in raw/strikedip/.
  * Macrostrat map points (CC BY 4.0) for every source map touching the box.
  * The point layers in strikedip/sources.json (USGS OFR 03-24 and 03-25
    bedding, NPS GRI park attitude layers), downloaded on first use.
Output in <out> (default out/<name>/):
  <Name>_2.obf               the add-on map (z15 and closer only)
  strike_dip_report.json     counts per source and symbol kind
OsmAnd styles can't rotate icons, so orientation.py builds every symbol as
real, pre-rotated geometry; the geology style (hideStrikeDip) draws it.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(step, cmd, env=None):
    print(f"\n== {step}", flush=True)
    r = subprocess.run(cmd, env=env)
    if r.returncode:
        print(f"\nStopped at '{step}' (exit {r.returncode}).", file=sys.stderr)
        sys.exit(r.returncode if r.returncode == 2 else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("region", nargs="?")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    ap.add_argument("--name")
    ap.add_argument("--csv", help="Structural_Orientations_CSV.zip or Planar_Features.csv you downloaded")
    ap.add_argument("--no-macrostrat", action="store_true", help="leave out Macrostrat map points")
    ap.add_argument("--no-local", action="store_true", help="leave out the sources.json point layers")
    ap.add_argument("--outline", help="keep only measurements inside this polygon (GeoJSON), e.g. the state's border")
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
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", a.name or f"{key or 'custom'}_strike_dip")
    csv = os.path.abspath(a.csv) if a.csv else None
    outline = os.path.abspath(a.outline) if a.outline else None
    py = sys.executable
    os.chdir(a.data)
    out = a.out or f"out/{name}"
    wrk = f"work/{name}"
    for d in (out, wrk):
        os.makedirs(d, exist_ok=True)
    B = [str(x) for x in bbox]

    run("1/4 find inputs (Front Range CSV, sources.json layers, Macrostrat map points)",
        [py, f"{HERE}/fetch_points.py", "--bbox", *B, "--cache", "raw/strikedip",
         *(["--csv", csv] if csv else []), *(["--no-macrostrat"] if a.no_macrostrat else []),
         *(["--no-local"] if a.no_local else [])])
    inputs = json.load(open("raw/strikedip/inputs.json"))
    run("2/4 build the symbols",
        [py, f"{HERE}/orientation.py", f"{wrk}/orientation.geojson", "--bbox", *B,
         "--report", f"{out}/strike_dip_report.json", *(["--outline", outline] if outline else []),
         "@raw/strikedip/inputs.json"])
    rep = json.load(open(f"{out}/strike_dip_report.json"))
    # a source whose measurements all lie outside the outline is not in the file, so not credited
    rep["sources"] = [i for i in inputs
                      if not outline or sum(v for k, v in rep["by_source"].get(i["label"], {}).items()
                                            if k not in ("skipped", "duplicate of an earlier source"))]
    json.dump(rep, open(f"{out}/strike_dip_report.json", "w"), indent=1, ensure_ascii=False)

    g = f"{wrk}/orientation.gpkg"
    if os.path.exists(g):
        os.remove(g)
    src = f"{wrk}/orientation.geojson"
    for i, (lyr, typ, geo) in enumerate((("orientation_points", "POINT", "Point"),
                                         ("orientation_lines", "LINESTRING", "LineString"),
                                         ("orientation_areas", "POLYGON", "Polygon"))):
        run(f"3/4 GeoPackage layer {lyr}",
            ["ogr2ogr", "-f", "GPKG", *(["-update"] if i else []), g, src, "-nln", lyr, "-nlt", typ,
             "-where", f"OGR_GEOMETRY='{geo}'"])
    o2o = os.environ.get("OGR2OSM_DIR", "/opt/o2o/ogr2osm-1.2.1")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (o2o, HERE, os.environ.get("PYTHONPATH")) if p))
    osm = f"{wrk}/{name}.osm"
    run("3/4 convert to OSM XML",
        [py, "-m", "ogr2osm", "-t", f"{HERE}/strikedip_translation.py", "--max-tag-length", "1000",
         "-f", "-o", osm, g], env)
    if a.no_obf:
        return
    # 06_build_obf.sh takes its rendering types from <its folder>/../osmand/;
    # run a copy beside a combined file so the shared one stays untouched.
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(f"{tmp}/scripts"); os.makedirs(f"{tmp}/osmand")
        shutil.copy(f"{ROOT}/scripts/06_build_obf.sh", f"{tmp}/scripts/")
        base = open(f"{ROOT}/osmand/geology_rendering_types.xml", encoding="utf-8").read()
        if 'name="geology_strikedip"' not in base and 'value="dip_tick"' not in base:
            base += "\n" + open(f"{HERE}/osmand/strikedip_rendering_types.xml", encoding="utf-8").read()
        open(f"{tmp}/osmand/geology_rendering_types.xml", "w", encoding="utf-8").write(base)
        for f in os.listdir(out):
            if f.endswith(".obf") and f.lower().startswith(name.lower()):
                os.remove(os.path.join(out, f))
        run("4/4 OBF (strike and dip only)", ["bash", f"{tmp}/scripts/06_build_obf.sh", osm, out + "/"],
            dict(os.environ, INDEX_POI="true"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in os.listdir(out):
        if f.endswith(".gen.log"):
            os.remove(os.path.join(out, f))
    print(f"\nDone: {os.path.abspath(out)} ({rep['measurements']} measurements)")


if __name__ == "__main__":
    main()
