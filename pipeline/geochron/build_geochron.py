#!/usr/bin/env python3
"""Measured ages add-on: USGS Geochron samples -> <Name>_ages_2.obf.

  geochron/build_geochron.py colorado --geochron ~/Downloads/geochron_v4/
  geochron/build_geochron.py --bbox W S E N --name x --geochron geochron_v4.zip

Runs on its own beside build.py (which calls it unless --no-ages).
Input: USGS Geochron, a database of geochronological and thermochronological
dates and data (ver. 4.0, May 2025), USGS data release doi:10.5066/P9RZNPIF,
public domain. sciencebase.gov is often blocked from build machines: download
the CSV files in a browser and pass the folder (or a zip of it) with
--geochron, or put them in raw/geochron/.

Steps: keep the samples in the box (and outline) that carry an interpreted age,
reduce each sample's analyses to its interpreted ages, group samples that share
a spot into one point, name the rock unit from the geology polygon beneath when
the sample names none, then write one tagged point per location.
Output in <out> (default out/<name>/):
  <Name>_2.obf          the add-on map (dated-sample points with tap cards)
  ages_report.json      counts per method, kind of age, era and source
The geology style (hideDatedSamples) draws it.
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
    ap.add_argument("--geochron", help="folder or zip with the Geochron CSV files you downloaded")
    ap.add_argument("--units", help="units.gpkg from a geology build (layer 'units'): names the rock unit "
                    "beneath samples that name none. Default: ask Macrostrat per location (cached)")
    ap.add_argument("--no-unit-lookup", action="store_true", help="leave the unit blank when the sample names none")
    ap.add_argument("--outline", help="keep only samples inside this polygon (GeoJSON), e.g. the state's border")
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
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", a.name or f"{key or 'custom'}_ages")
    src = os.path.abspath(a.geochron) if a.geochron else None
    units = os.path.abspath(a.units) if a.units else None
    outline = os.path.abspath(a.outline) if a.outline else None
    py = sys.executable
    os.chdir(a.data)
    out = a.out or f"out/{name}"
    wrk = f"work/{name}"
    for d in (out, wrk, "raw/geochron"):
        os.makedirs(d, exist_ok=True)
    B = [str(x) for x in bbox]

    run("1/3 read Geochron, reduce to samples, group by location",
        [py, f"{HERE}/prepare_geochron.py", "--src", src or "raw/geochron", "--bbox", *B,
         "--cache", "raw/geochron", "-o", f"{wrk}/ages.gpkg", "--report", f"{out}/ages_report.json",
         *(["--outline", outline] if outline else []), *(["--units", units] if units else []),
         *(["--no-unit-lookup"] if a.no_unit_lookup else [])])
    o2o = os.environ.get("OGR2OSM_DIR", "/opt/o2o/ogr2osm-1.2.1")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (o2o, HERE, os.environ.get("PYTHONPATH")) if p))
    osm = f"{wrk}/{name}.osm"
    run("2/3 convert to OSM XML",
        [py, "-m", "ogr2osm", "-t", f"{HERE}/geochron_translation.py", "--max-tag-length", "10000",
         "-f", "-o", osm, f"{wrk}/ages.gpkg"], env)
    if a.no_obf:
        return
    # 06_build_obf.sh takes its rendering types from <its folder>/../osmand/;
    # run a copy beside a combined file so the shared one stays untouched.
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(f"{tmp}/scripts"); os.makedirs(f"{tmp}/osmand")
        shutil.copy(f"{ROOT}/scripts/06_build_obf.sh", f"{tmp}/scripts/")
        base = open(f"{ROOT}/osmand/geology_rendering_types.xml", encoding="utf-8").read()
        if 'name="geology_geochron"' not in base:
            base += "\n" + open(f"{HERE}/osmand/geochron_rendering_types.xml", encoding="utf-8").read()
        open(f"{tmp}/osmand/geology_rendering_types.xml", "w", encoding="utf-8").write(base)
        for f in os.listdir(out):
            if f.endswith(".obf") and f.lower().startswith(name.lower()):
                os.remove(os.path.join(out, f))
        run("3/3 OBF (measured ages only)", ["bash", f"{tmp}/scripts/06_build_obf.sh", osm, out + "/"],
            # one zoom band (11 and closer): the points are the same at every zoom, and
            # each band would store every card again (3.5 MB with the default five bands)
            dict(os.environ, INDEX_POI="true", MAP_ZOOMS=os.environ.get("AGES_MAP_ZOOMS", "11-")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in os.listdir(out):
        if f.endswith(".gen.log"):
            os.remove(os.path.join(out, f))
    rep = json.load(open(f"{out}/ages_report.json"))
    print(f"\nDone: {os.path.abspath(out)} ({rep['samples']} samples at {rep['points']} points)")


if __name__ == "__main__":
    main()
