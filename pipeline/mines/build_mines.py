#!/usr/bin/env python3
"""Mine sites module: USGS topo mine symbols + MRDS minerals -> tagged extract.

  mines/build_mines.py colorado                 # fetch, clip, tag -> out/colorado_mines/
  mines/build_mines.py colorado --obf           # also a standalone test OBF
  mines/build_mines.py --bbox W S E N --name x --usmin USMIN.zip --mrds mrds-csv.zip

Runs on its own beside build.py and changes none of the shared build code.
Output in <data>/out/<name>/:
  mines.gpkg            layers mine_points and mine_areas, columns = OSM tags
  mines.osm             the same as OSM XML (ogr2osm)
  mines_report.json     counts per feature type, unmapped types, MRDS join
  <Name>_2.obf          with --obf: a mines-only OBF for a phone check
                        (stock OsmAnd shows adits, shafts and mines; the
                        geology style's mine symbols come later)

Downloads are cached in <data>/raw/mines/ for every region. If sciencebase.gov
or mrdata.usgs.gov can't be reached, download the files in a browser and pass
--usmin / --mrds, or drop them in raw/mines/ (see fetch_mines.py).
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
    ap.add_argument("--usmin", help="USMIN file you downloaded (zip, .gdb, .shp, .gpkg)")
    ap.add_argument("--mrds", help="MRDS file you downloaded (mrds-csv.zip or mrds.csv)")
    ap.add_argument("--join-m", default="50", help="merge an MRDS site into a topo symbol this close, metres (default 50)")
    ap.add_argument("--min-grade", choices=list("ABCDE"), help="drop MRDS records graded below this")
    ap.add_argument("--obf", action="store_true", help="also build a mines-only OBF (needs OsmAndMapCreator)")
    ap.add_argument("--outline", help="keep only sites inside this polygon (GeoJSON), e.g. the state's border; "
                    "build.py passes the state's outline")
    ap.add_argument("--data", default=".")
    ap.add_argument("--out", help="folder for the OBF and report (default out/<name>); build.py passes "
                    "the geology output folder so both maps land together")
    a = ap.parse_args()

    R = json.load(open(os.path.join(ROOT, "regions.json")))
    R.pop("_note", None)
    key = re.sub(r"[^a-z]+", "_", (a.region or "").lower()).strip("_") or None
    if key and key not in R and not a.bbox:
        ap.error(f"unknown region '{a.region}'")
    if not key and not a.bbox:
        ap.error("give a region or --bbox W S E N")
    bbox = a.bbox or R[key]["bbox"]
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", a.name or f"{key or 'custom'}_mines")
    py = sys.executable
    os.chdir(a.data)
    outline = os.path.abspath(a.outline) if a.outline else None
    out = a.out or f"out/{name}"
    # gpkg and OSM XML go to work/<name>/ when the OBF lands in a shared folder
    wrk = f"work/{name}" if a.out else out
    for d in (out, wrk):
        os.makedirs(d, exist_ok=True)
    B = [str(x) for x in bbox]

    run("1/3 find or download USMIN and MRDS",
        [py, f"{HERE}/fetch_mines.py", "--cache", "raw/mines",
         *(["--usmin", a.usmin] if a.usmin else []), *(["--mrds", a.mrds] if a.mrds else [])])
    run("2/3 clip, tag and join",
        [py, f"{HERE}/prepare_mines.py", "--inputs", "raw/mines/inputs.json", "--bbox", *B,
         "--join-m", a.join_m, *(["--outline", outline] if outline else []), *(["--min-grade", a.min_grade] if a.min_grade else []),
         "-o", f"{wrk}/mines.gpkg", "--report", f"{out}/mines_report.json"])
    o2o = os.environ.get("OGR2OSM_DIR", "/opt/o2o/ogr2osm-1.2.1")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (o2o, HERE, os.environ.get("PYTHONPATH")) if p))
    osm = f"{wrk}/{name}.osm"
    run("3/3 convert to OSM XML",
        [py, "-m", "ogr2osm", "-t", f"{HERE}/mines_translation.py", "--max-tag-length", "10000",
         "-f", "-o", osm, f"{wrk}/mines.gpkg"], env)

    if a.obf:
        # 06_build_obf.sh takes its rendering types from <its folder>/../osmand/;
        # run a copy beside a combined file so the shared one stays untouched.
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(f"{tmp}/scripts"); os.makedirs(f"{tmp}/osmand")
            shutil.copy(f"{ROOT}/scripts/06_build_obf.sh", f"{tmp}/scripts/")
            with open(f"{tmp}/osmand/geology_rendering_types.xml", "w", encoding="utf-8") as f:
                # the mines category is part of geology_rendering_types.xml now
                f.write(open(f"{ROOT}/osmand/geology_rendering_types.xml", encoding="utf-8").read())
            # remove only an earlier copy of this file, never the geology OBF beside it
            for f in os.listdir(out):
                if f.endswith(".obf") and f.lower().startswith(name.lower()):
                    os.remove(os.path.join(out, f))
            run("OBF (mines only)", ["bash", f"{tmp}/scripts/06_build_obf.sh", osm, out + "/"],
                # POI_ONLY_TAGS empty: mines stay visible in stock styles (decided 29 Nov 2026)
                dict(os.environ, INDEX_POI="true", POI_ONLY_TAGS=""))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        for f in os.listdir(out):
            if f.endswith(".gen.log"):
                os.remove(os.path.join(out, f))
    print(f"\nDone: {os.path.abspath(out)}")


if __name__ == "__main__":
    main()
