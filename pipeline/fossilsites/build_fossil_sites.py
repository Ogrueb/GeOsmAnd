#!/usr/bin/env python3
"""Fossil sites add-on: PBDB fossil collections -> <Name>_fossil_sites_2.obf.

  fossilsites/build_fossil_sites.py colorado --units work/colorado_geology/enriched.geojson
  fossilsites/build_fossil_sites.py --bbox W S E N --name x --units enriched.geojson

Runs beside build.py, which calls it after step 3 unless --no-fossil-sites.
It needs the build's rock units (enriched.geojson) to place coarse records on
their formation's outcrop and to check each site against the mapped unit.

Inputs, fetched once and cached (fetch_fossil_sites.py):
  * Paleobiology Database collections and occurrences in the box (CC0).
  * US county outlines (us-atlas 3.0.1, US Census 1:10m, public domain), from
    the npm registry.

Steps: classify each collection by how well PBDB locates it; keep fine and
approximate ones as site points (collections on the same spot merged); put
coarse ones on their formation's outcrop in their county, or on the county,
only when that is confident; carry PBDB's protected flag (FED, NPS) into a
warning at the start of every description. See README.md.
Output in <out> (default out/<name>/):
  <Name>_2.obf                 the add-on map (sites, area outlines, area markers)
  fossil_sites_report.json     counts, precision classes, outcomes, checks
The geology style (hideFossils) draws it.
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
    ap.add_argument("--units", required=True, help="enriched.geojson from a geology build (step 3)")
    ap.add_argument("--outline", help="keep only collections inside this polygon (GeoJSON), e.g. the state's border")
    ap.add_argument("--data", default=".")
    ap.add_argument("--out", help="folder for the OBF and report (default out/<name>)")
    ap.add_argument("--pause", type=float, default=2.0)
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
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", a.name or f"{key or 'custom'}_fossil_sites")
    units = os.path.abspath(a.units)
    outline = os.path.abspath(a.outline) if a.outline else None
    py = sys.executable
    os.chdir(a.data)
    out = a.out or f"out/{name}"
    wrk, raw = f"work/{name}", f"raw/{name}"
    for d in (out, wrk, raw):
        os.makedirs(d, exist_ok=True)
    B = [str(x) for x in bbox]

    run("1/4 fetch PBDB collections and occurrences, county outlines",
        [py, f"{HERE}/fetch_fossil_sites.py", "--bbox", *B, "--cache", raw, "--shared", "raw",
         "--pause", str(a.pause)])
    run("2/4 classify, place coarse records, flag protected sites",
        [py, f"{HERE}/prepare_fossil_sites.py", "--cache", raw, "--counties", "raw/counties.json",
         "--units", units, *(["--outline", outline] if outline else []), "--out", wrk])
    shutil.copy(f"{wrk}/fossil_sites_report.json", f"{out}/fossil_sites_report.json")
    osm = f"{wrk}/{name}.osm"
    run("3/4 convert to OSM XML", [py, f"{HERE}/make_fossil_osm.py", wrk, osm])
    if a.no_obf:
        return
    # 06_build_obf.sh takes its rendering types from <its folder>/../osmand/;
    # run a copy beside a combined file so the shared one stays untouched.
    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(f"{tmp}/scripts"); os.makedirs(f"{tmp}/osmand")
        shutil.copy(f"{ROOT}/scripts/06_build_obf.sh", f"{tmp}/scripts/")
        base = open(f"{ROOT}/osmand/geology_rendering_types.xml", encoding="utf-8").read()
        if 'name="geology_fossils"' not in base:
            base += "\n" + open(f"{HERE}/osmand/fossil_rendering_types.xml", encoding="utf-8").read()
        open(f"{tmp}/osmand/geology_rendering_types.xml", "w", encoding="utf-8").write(base)
        for f in os.listdir(out):
            if f.endswith(".obf") and f.lower().startswith(name.lower()):
                os.remove(os.path.join(out, f))
        run("4/4 OBF (fossil sites only)", ["bash", f"{tmp}/scripts/06_build_obf.sh", osm, out + "/"],
            # everything draws from z11: two bands, the outlines simplified less in the closer one
            dict(os.environ, INDEX_POI="true", MAP_ZOOMS=os.environ.get("FOSSIL_MAP_ZOOMS", "11-12;13-")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in os.listdir(out):
        if f.endswith(".gen.log"):
            os.remove(os.path.join(out, f))
    rep = json.load(open(f"{out}/fossil_sites_report.json"))
    print(f"\nDone: {os.path.abspath(out)} ({rep['site_points']} site points, {rep['area_markers']} area markers)")


if __name__ == "__main__":
    main()
