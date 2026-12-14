#!/usr/bin/env python3
"""Build an OsmAnd geology map (OBF) from Macrostrat for a US state or any box.

  geology-build colorado                      # a state (or "boulder")
  geology-build --bbox -106.5 38.5 -105.5 39.5 --name my_area
  geology-build --list                        # list region names
  geology-build --check                       # test the Macrostrat API only

Output goes to <data>/out/<name>/: the .obf, the field style, ATTRIBUTION.md
and verify_report.txt. Downloads are cached in <data>/raw/ so a rebuild, or a
neighbouring region, fetches nothing twice. <data> is the current folder
unless --data is given (in the Docker image it is /data).

Exit codes: 0 done, 1 a build step failed, 2 Macrostrat unreachable,
3 Macrostrat's API changed in a way the fetch cannot handle.
"""
import argparse, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "scripts")


def regions():
    d = json.load(open(os.path.join(HERE, "regions.json")))
    d.pop("_note", None)
    return d


def preflight():
    """Stop early, with a clear message, if a tool is missing."""
    missing = []
    for mod, what in (("requests", "requests"), ("shapely", "shapely"), ("osgeo", "GDAL Python bindings"),
                      ("lxml", "lxml"), ("packaging", "packaging"), ("ogr2osm", "ogr2osm"),
                      ("mapbox_vector_tile", "mapbox-vector-tile")):
        try:
            __import__(mod)
        except ImportError:
            missing.append(what)
    for exe in ("ogr2ogr", "ogrinfo", "java"):
        if not shutil.which(exe):
            missing.append(exe)
    mc = os.environ.get("MC_DIR", "/opt/mc")
    if not os.path.exists(os.path.join(mc, "utilities.sh")):
        missing.append(f"OsmAndMapCreator (looked in MC_DIR={mc})")
    if missing:
        sys.exit("Missing: " + ", ".join(missing) + ".\nUse the Docker image, or run install.sh "
                 "(Debian/Ubuntu/WSL); see the README.")


TIMEDIR = os.environ.get("TIMEDIR")
def timed(step, cmd):
    if not TIMEDIR:
        return cmd
    slug = re.sub(r"[^A-Za-z0-9]+", "_", step)[:60]
    return ["/usr/bin/time", "-v", "-o", os.path.join(TIMEDIR, slug + ".txt")] + list(cmd)


def run(step, cmd, env=None):
    cmd = timed(step, cmd)
    print(f"\n== {step}", flush=True)
    t = time.time()
    r = subprocess.run(cmd, env=env)
    if r.returncode:
        if r.returncode in (2, 3):
            sys.exit(r.returncode)          # fetch already printed a clear message
        print(f"\nThe build stopped at step '{step}' (exit code {r.returncode}). "
              "The messages above say why.", file=sys.stderr)
        sys.exit(1)
    print(f"   ({time.time() - t:.0f} s)", flush=True)


def main():
    R = regions()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("region", nargs="?", help="a US state (e.g. colorado, new_mexico) or 'boulder'")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"),
                    help="any box in degrees (overrides the region's box)")
    ap.add_argument("--name", help="output name (default: <region>_geology)")
    ap.add_argument("--points", action="store_true",
                    help="also add a point per unit, indexed as an outcrop POI: stock OsmAnd shows "
                         "it and Search finds units by name (Colorado: about +45 MB)")
    ap.add_argument("--no-fossils", action="store_true",
                    help="skip the fossil summary per unit's formation (Paleobiology Database, CC0; "
                         "one request; no site locations; Colorado: +0.6 MB)")
    ap.add_argument("--fossils", action="store_true", help=argparse.SUPPRESS)  # on by default now
    ap.add_argument("--no-strat", action="store_true",
                    help="skip the stratigraphic order on unit cards (unit above, unit below, thickness, "
                         "from Macrostrat's regional columns, CC BY 4.0; two requests)")
    ap.add_argument("--no-qfaults", action="store_true",
                    help="skip the USGS Quaternary faults (fault age and slip rate; young faults drawn stronger)")
    ap.add_argument("--qfaults-zip", help="Qfaults_GIS.zip you downloaded (default: raw/qfaults/, "
                    "downloaded from USGS if missing)")
    ap.add_argument("--no-mines", action="store_true",
                    help="skip the mines add-on file (<Name>_mines_2.obf: USGS topo mine symbols and MRDS sites)")
    ap.add_argument("--usmin", help="USMIN topo mine symbols file you downloaded (zip, .gdb, .shp, .gpkg); "
                    "see mines/README.md")
    ap.add_argument("--mrds", help="MRDS file you downloaded (mrds-csv.zip or mrds.csv)")
    ap.add_argument("--no-strike-dip", action="store_true",
                    help="skip the strike-and-dip add-on file (<Name>_strike_dip_2.obf: measured bedding "
                         "and foliation from Macrostrat map points and the USGS Front Range release)")
    ap.add_argument("--orientations-csv", help="Structural_Orientations_CSV.zip you downloaded (Horton and "
                    "Caine 2019, USGS; 19,033 Front Range measurements); see strikedip/build_strikedip.py")
    ap.add_argument("--no-fossil-sites", action="store_true",
                    help="skip the fossil-sites add-on file (<Name>_fossil_sites_2.obf: Paleobiology Database "
                         "collections, protected sites flagged); see fossilsites/README.md")
    ap.add_argument("--no-mineral-belt", action="store_true",
                    help="skip the mineral belt add-on file (<Name>_mineral_belt_2.obf: outline of the Colorado "
                         "Mineral Belt, USGS; only built where the belt reaches the region)")
    ap.add_argument("--no-ages", action="store_true",
                    help="skip the measured-ages add-on file (<Name>_ages_2.obf: dated samples from USGS Geochron)")
    ap.add_argument("--geochron", help="folder or zip with the USGS Geochron CSV files you downloaded "
                    "(ver. 4.0, doi:10.5066/P9RZNPIF); see geochron/README.md")
    ap.add_argument("--scales", default="large,medium",
                    help="Macrostrat map scales to fetch whole (default large,medium; 'medium' alone "
                         "gives a state-scale-only Lite map)")
    ap.add_argument("--piece-points", type=int, default=6_000_000,
                    help="vertices per piece in the OSM conversion (default 6,000,000: about 3 GB of memory)")
    ap.add_argument("--no-lines", action="store_true",
                    help="skip faults, folds and dikes (saves the tile downloads)")
    ap.add_argument("--lines-zoom", type=int, default=12,
                    help="tile zoom for lines (default 12; 13 finds a few more short lines "
                         "with 4x the requests)")
    ap.add_argument("--outline", help="clip every layer to this polygon (GeoJSON). Default for a state: its "
                    "border, from outlines/<state>.geojson or downloaded once from USGS The National Map")
    ap.add_argument("--no-clip", action="store_true",
                    help="keep the whole box, slivers of the neighbouring states included (the rule before 26 Nov 2026)")
    ap.add_argument("--prefer", type=int, nargs="+", metavar="SOURCE_ID",
                    help="source maps to rank first where maps overlap")
    ap.add_argument("--pause", type=float, default=0.5, help="seconds between requests (default 0.5)")
    ap.add_argument("--data", default=".", help="folder for raw/, work/ and out/ (default: current)")
    ap.add_argument("--keep-work", action="store_true", help="keep the intermediate files (about 1 GB per state)")
    ap.add_argument("--list", action="store_true", help="list region names and exit")
    ap.add_argument("--check", action="store_true", help="test the Macrostrat API and exit")
    a = ap.parse_args()

    if a.list:
        for k, v in R.items():
            print(f"{k:16} {v['name']:34} bbox {' '.join(map(str, v['bbox']))}")
        return
    if a.check:
        run("check Macrostrat API", [sys.executable, f"{SCRIPTS}/01_fetch_sources.py", "--check"])
        return
    if a.region:
        key = re.sub(r"[^a-z]+", "_", a.region.lower()).strip("_")
        if key not in R and not a.bbox:
            close = [k for k in R if k.startswith(key[:3])]
            ap.error(f"unknown region '{a.region}'" + (f"; did you mean {', '.join(close)}?" if close else
                     "; see --list, or give --bbox"))
    elif not a.bbox:
        ap.error("give a region (see --list) or --bbox W S E N")
    else:
        key = None
    bbox = a.bbox or R[key]["bbox"]
    w, s, e, n = bbox
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        ap.error(f"bbox {bbox} is not W S E N in degrees with W < E and S < N")
    name = a.name or f"{key or 'custom'}_geology"
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", name)

    preflight()
    os.chdir(a.data)
    raw, work, out = f"raw/{name}", f"work/{name}", f"out/{name}"
    for d in (raw, work, out, "raw/src"):
        os.makedirs(d, exist_ok=True)
    B = [str(x) for x in bbox]
    py = sys.executable
    env = dict(os.environ, POINTS="1" if a.points else "0", FOSSILS="0" if a.no_fossils else "1",
               STRAT="0" if a.no_strat else "1")
    # Clip to the state's own border, not just its box (26 Nov 2026): a state's
    # box takes in slivers of its neighbours, mapped from their own maps.
    outline = None
    if a.outline and not a.no_clip:
        outline = os.path.abspath(a.outline)
    elif key and key != "boulder" and not a.bbox and not a.no_clip:
        sys.path.insert(0, SCRIPTS)
        import outline as ol
        try:
            outline = os.path.abspath(ol.find(key, R[key]["name"]))
        except Exception as e:
            sys.exit(f"Could not get the outline of {R[key]['name']} ({e}). Pass --outline FILE, "
                     "or --no-clip to keep the whole box.")
    print(f"Building {name} for bbox {' '.join(B)}" + (" with unit points" if a.points else "")
          + (f", clipped to {os.path.basename(outline)}" if outline else ""))

    run("1/8 fetch source maps from Macrostrat",
        [py, f"{SCRIPTS}/01_fetch_sources.py", "--bbox", *B, "--cache", raw,
         "--src-cache", "raw/src", "--pause", str(a.pause), "--scales", a.scales])
    lines_raw = f"{raw}/lines_z{a.lines_zoom}.geojson"
    if not a.no_lines:
        run("1b/8 fetch faults and folds (Macrostrat vector tiles)",
            [py, f"{SCRIPTS}/01b_fetch_lines.py", "--bbox", *B, "--zoom", str(a.lines_zoom),
             "--cache", "raw/tiles", "-o", lines_raw])
    run("2/8 merge overlapping maps",
        [py, f"{SCRIPTS}/02_merge.py", "--bbox", *B, "--cache", raw, "--pause", str(a.pause),
         *(["--prefer-source", *map(str, a.prefer)] if a.prefer else []),
         "-o", f"{work}/merged.geojson"])
    if outline:
        run("2c/8 clip the units to the region's outline",
            [py, f"{SCRIPTS}/outline.py", "clip", f"{work}/merged.geojson", f"{work}/merged.geojson",
             "--outline", outline, "--recount", f"{work}/sources_kept.json"])
    if not os.path.exists("raw/lithologies.json"):
        import requests
        r = requests.get("https://macrostrat.org/api/v2/defs/lithologies", params={"all": ""}, timeout=120)
        r.raise_for_status()
        open("raw/lithologies.json", "wb").write(r.content)
    run("3/8 add lithology, age and class",
        [py, f"{SCRIPTS}/03_enrich.py", f"{work}/merged.geojson", "raw/lithologies.json",
         f"{work}/enriched.geojson", f"{work}/sources_kept.json"])
    if not a.no_fossils:
        run("3d/8 add fossil summaries by formation (Paleobiology Database)",
            [py, f"{SCRIPTS}/03d_fossils.py", "--bbox", *B, "--cache", f"{raw}/pbdb_occs.json",
             "--report", f"{out}/fossils_report.txt", f"{work}/enriched.geojson", f"{work}/enriched.geojson"])
    if not a.no_strat:
        run("3f/8 add stratigraphic order by formation (Macrostrat columns)",
            [py, f"{SCRIPTS}/03f_strat_order.py", "--bbox", *B, "--cache", raw,
             "--report", f"{out}/strat_report.txt", f"{work}/enriched.geojson", f"{work}/enriched.geojson"])
    if os.path.exists(f"{work}/lines.geojson"):
        os.remove(f"{work}/lines.geojson")
    if not a.no_lines:
        run("3b/8 keep the lines of the maps used",
            [py, f"{SCRIPTS}/03b_lines.py", lines_raw, f"{work}/enriched.geojson", *B,
             f"{work}/lines.geojson"])
        if not a.no_qfaults:
            qzip = a.qfaults_zip or "raw/qfaults/Qfaults_GIS.zip"
            if not os.path.exists(qzip):
                os.makedirs("raw/qfaults", exist_ok=True)
                try:
                    import requests
                    r = requests.get(os.environ.get("QFAULTS_URL",
                        "https://earthquake.usgs.gov/static/lfs/nshm/qfaults/Qfaults_GIS.zip"), timeout=300)
                    r.raise_for_status()
                    open(qzip + ".tmp", "wb").write(r.content); os.replace(qzip + ".tmp", qzip)
                except Exception as e:
                    print(f"WARNING: could not download Qfaults ({e}); put Qfaults_GIS.zip in "
                          f"{os.path.abspath('raw/qfaults')} to add fault ages.", file=sys.stderr)
            run("3c/8 add Quaternary fault ages (USGS Qfaults)",
                [py, f"{SCRIPTS}/03c_qfaults.py", "--zip", qzip, "--bbox", *B,
                 "--lines", f"{work}/lines.geojson", "-o", f"{work}/lines.geojson"])
            env["QF_COLS"] = (", qf_source, qf_activity, qf_age, qf_slip_rate, qf_slip_sense, "
                              "qf_class, qf_ref, qf_url")
        if outline:
            run("3e/8 clip the lines to the region's outline",
                [py, f"{SCRIPTS}/outline.py", "clip", f"{work}/lines.geojson", f"{work}/lines.geojson",
                 "--outline", outline])
    run("4/8 clean geometry", ["bash", f"{SCRIPTS}/04_normalise.sh", f"{work}/enriched.geojson",
                               f"{work}/units.gpkg", *B], env)
    # In pieces of about --piece-points vertices, so ogr2osm's memory stays near 3 GB
    # whatever the region's size (one piece for a small region; same map either way)
    run("5/8 convert to OSM XML", [py, f"{SCRIPTS}/05_to_osm_split.py", f"{work}/units.gpkg", f"{work}/{name}.osm",
                                   "--max-points", str(a.piece_points)], env)
    for f in os.listdir(out):
        if f.endswith(".obf"):
            os.remove(os.path.join(out, f))
    run("6/8 build the OBF with OsmAndMapCreator", ["bash", f"{SCRIPTS}/06_build_obf.sh", f"{work}/{name}.osm", out + "/"])
    obf = next(os.path.join(out, f) for f in sorted(os.listdir(out))
               if f.endswith(".obf") and not any(x in f.lower() for x in ("_mines", "_strike_dip", "_ages", "_fossil_sites", "_mineral_belt")))
    # Mines go in a separate add-on file (<Name>_mines_2.obf, about 27 MB for
    # Colorado): many users want the geology without 47,000 mine points, and
    # the mines can be rebuilt or dropped without touching the main map.
    mines_obf = None
    if not a.no_mines:
        mname = (key or "custom") + "_mines" if not a.name else name + "_mines"
        r = subprocess.run(timed("mines addon", [py, f"{HERE}/mines/build_mines.py", "--bbox", *B, "--name", mname,
                            "--data", ".", "--out", out, "--obf",
                            *(["--outline", outline] if outline else []),
                            *(["--usmin", a.usmin] if a.usmin else []),
                            *(["--mrds", a.mrds] if a.mrds else [])]))
        if r.returncode:
            print("WARNING: the mines add-on was not built (see above). Pass --usmin and --mrds with "
                  "downloaded files, or --no-mines. The geology map is unaffected.", file=sys.stderr)
        else:
            mines_obf = next((os.path.join(out, f) for f in sorted(os.listdir(out))
                              if f.endswith(".obf") and "_mines" in f.lower()), None)
    # Strike and dip is another add-on (<Name>_strike_dip_2.obf, 7.5 MB for
    # Colorado), stored at z15 and closer only, so it can be rebuilt without
    # touching the main map.
    sd_obf = None
    if not a.no_strike_dip:
        sdname = (key or "custom") + "_strike_dip" if not a.name else name + "_strike_dip"
        r = subprocess.run(timed("strike dip addon", [py, f"{HERE}/strikedip/build_strikedip.py", "--bbox", *B, "--name", sdname,
                            "--data", ".", "--out", out,
                            *(["--outline", outline] if outline else []),
                            *(["--csv", a.orientations_csv] if a.orientations_csv else [])]))
        if r.returncode:
            print("WARNING: the strike-and-dip add-on was not built (see above). Pass --orientations-csv "
                  "with the downloaded file, or --no-strike-dip. The geology map is unaffected.", file=sys.stderr)
        else:
            sd_obf = next((os.path.join(out, f) for f in sorted(os.listdir(out))
                           if f.endswith(".obf") and "_strike_dip" in f.lower()), None)
    # Measured ages are a third add-on (<Name>_ages_2.obf, under 1 MB): one
    # point per dated sample location, the rock unit named from units.gpkg.
    ages_obf = None
    if not a.no_ages:
        agname = (key or "custom") + "_ages" if not a.name else name + "_ages"
        r = subprocess.run(timed("ages addon", [py, f"{HERE}/geochron/build_geochron.py", "--bbox", *B, "--name", agname,
                            "--data", ".", "--out", out, "--units", f"{work}/units.gpkg",
                            *(["--outline", outline] if outline else []),
                            *(["--geochron", a.geochron] if a.geochron else [])]))
        if r.returncode:
            print("WARNING: the measured-ages add-on was not built (see above). Pass --geochron with the "
                  "downloaded files, or --no-ages. The geology map is unaffected.", file=sys.stderr)
        else:
            ages_obf = next((os.path.join(out, f) for f in sorted(os.listdir(out))
                             if f.endswith(".obf") and "_ages" in f.lower()), None)
    # Fossil sites are a fourth add-on (<Name>_fossil_sites_2.obf, about 2 MB):
    # PBDB collections as site points, coarse ones on their formation's outcrop
    # in their county (needs this build's units), protected sites flagged.
    fs_obf = None
    if not a.no_fossil_sites:
        fsname = (key or "custom") + "_fossil_sites" if not a.name else name + "_fossil_sites"
        r = subprocess.run(timed("fossil sites addon", [py, f"{HERE}/fossilsites/build_fossil_sites.py", "--bbox", *B,
                            "--name", fsname, "--data", ".", "--out", out, "--units", f"{work}/enriched.geojson",
                            *(["--outline", outline] if outline else [])]))
        if r.returncode:
            print("WARNING: the fossil-sites add-on was not built (see above). Rerun later if paleobiodb.org "
                  "was unreachable, or pass --no-fossil-sites. The geology map is unaffected.", file=sys.stderr)
        else:
            fs_obf = next((os.path.join(out, f) for f in sorted(os.listdir(out))
                           if f.endswith(".obf") and "_fossil_sites" in f.lower()), None)
    # The Colorado Mineral Belt outline is a fifth add-on (<Name>_mineral_belt_2.obf, about
    # 40 kB), built only where the belt reaches the region (exit 3 otherwise).
    mb_obf = None
    if not a.no_mineral_belt:
        mbname = (key or "custom") + "_mineral_belt" if not a.name else name + "_mineral_belt"
        r = subprocess.run(timed("mineral belt addon", [py, f"{HERE}/mineralbelt/build_mineral_belt.py", "--bbox", *B,
                            "--name", mbname, "--data", ".", "--out", out]))
        if r.returncode == 3:
            pass
        elif r.returncode:
            print("WARNING: the mineral belt add-on was not built (see above). Rerun later if sciencebase.gov "
                  "was unreachable, or pass --no-mineral-belt. The geology map is unaffected.", file=sys.stderr)
        else:
            mb_obf = next((os.path.join(out, f) for f in sorted(os.listdir(out))
                           if f.endswith(".obf") and "_mineral_belt" in f.lower()), None)
    with open(f"{out}/verify_report.txt", "w") as rep:
        print("\n== 7/8 check every unit is in the map", flush=True)
        r = subprocess.run(timed("7 verify", ["bash", f"{SCRIPTS}/07_verify_obf.sh", obf, f"{work}/units.gpkg"]),
                           capture_output=True, text=True)
        rep.write(r.stdout)
        print(r.stdout, r.stderr[-2000:] if r.returncode else "")
        if r.returncode:
            print("The check step failed; the OBF was built but not verified.", file=sys.stderr)
            sys.exit(1)
    if mines_obf:
        print("\n== 7b/8 check every mine site is in the mines add-on", flush=True)
        r = subprocess.run(["bash", f"{SCRIPTS}/07b_verify_mines.sh", mines_obf,
                            f"work/{mname}/mines.gpkg"],
                           capture_output=True, text=True)
        open(f"{out}/verify_report.txt", "a").write("\n" + r.stdout)
        print(r.stdout, r.stderr[-2000:] if r.returncode else "")
    if sd_obf:
        print("\n== 7c/8 check every strike-and-dip measurement is in the add-on", flush=True)
        r = subprocess.run(["bash", f"{SCRIPTS}/07c_verify_strikedip.sh", sd_obf,
                            f"{out}/strike_dip_report.json"], capture_output=True, text=True)
        open(f"{out}/verify_report.txt", "a").write("\n" + r.stdout)
        print(r.stdout, r.stderr[-2000:] if r.returncode else "")
    if ages_obf:
        print("\n== 7d/8 check every dated-sample point is in the ages add-on", flush=True)
        r = subprocess.run(["bash", f"{SCRIPTS}/07d_verify_ages.sh", ages_obf,
                            f"{out}/ages_report.json"], capture_output=True, text=True)
        open(f"{out}/verify_report.txt", "a").write("\n" + r.stdout)
        print(r.stdout, r.stderr[-2000:] if r.returncode else "")
    if fs_obf:
        print("\n== 7e/8 check every fossil site and area marker is in the fossil-sites add-on", flush=True)
        r = subprocess.run(["bash", f"{SCRIPTS}/07e_verify_fossil_sites.sh", fs_obf,
                            f"{out}/fossil_sites_report.json"], capture_output=True, text=True)
        open(f"{out}/verify_report.txt", "a").write("\n" + r.stdout)
        print(r.stdout, r.stderr[-2000:] if r.returncode else "")
    if mb_obf:
        print("\n== 7f/8 check every belt line and marker is in the mineral belt add-on", flush=True)
        r = subprocess.run(["bash", f"{SCRIPTS}/07f_verify_mineral_belt.sh", mb_obf,
                            f"{out}/mineral_belt_report.json"], capture_output=True, text=True)
        open(f"{out}/verify_report.txt", "a").write("\n" + r.stdout)
        print(r.stdout, r.stderr[-2000:] if r.returncode else "")
    run("8/8 write attribution", [py, f"{SCRIPTS}/08_attribution.py", f"{work}/sources_kept.json",
                                  f"{out}/ATTRIBUTION.md",
                                  *(["--qfaults"] if not (a.no_lines or a.no_qfaults) else []),
                                  *(["--fossils"] if not a.no_fossils else []),
                                  *(["--strat"] if not a.no_strat else []),
                                  *(["--mines"] if mines_obf else []),
                                  *(["--strike-dip", f"{out}/strike_dip_report.json"] if sd_obf else []),
                                  *(["--ages", f"{out}/ages_report.json"] if ages_obf else []),
                                  *(["--fossil-sites", f"{out}/fossil_sites_report.json"] if fs_obf else []),
                                  *(["--mineral-belt"] if mb_obf else [])])
    shutil.copy(os.path.join(HERE, "style", "geology.render.xml"), out)
    for f in os.listdir(out):
        if f.endswith(".gen.log"):
            os.remove(os.path.join(out, f))
    if not a.keep_work:
        shutil.rmtree(work)
        if mines_obf:
            shutil.rmtree(f"work/{mname}", ignore_errors=True)
        if sd_obf:
            shutil.rmtree(f"work/{sdname}", ignore_errors=True)
        if ages_obf:
            shutil.rmtree(f"work/{agname}", ignore_errors=True)
        if fs_obf:
            shutil.rmtree(f"work/{fsname}", ignore_errors=True)
        if mb_obf:
            shutil.rmtree(f"work/{mbname}", ignore_errors=True)
    if mines_obf:
        print(f"Mines add-on: {os.path.abspath(mines_obf)} ({os.path.getsize(mines_obf) / 1e6:.1f} MB)")
    if sd_obf:
        print(f"Strike-and-dip add-on: {os.path.abspath(sd_obf)} ({os.path.getsize(sd_obf) / 1e6:.1f} MB)")
    if ages_obf:
        print(f"Measured-ages add-on: {os.path.abspath(ages_obf)} ({os.path.getsize(ages_obf) / 1e6:.1f} MB)")
    if fs_obf:
        print(f"Fossil-sites add-on: {os.path.abspath(fs_obf)} ({os.path.getsize(fs_obf) / 1e6:.1f} MB)")
    if mb_obf:
        print(f"Mineral belt add-on: {os.path.abspath(mb_obf)} ({os.path.getsize(mb_obf) / 1e3:.0f} kB)")
    print(f"\nDone: {os.path.abspath(obf)} ({os.path.getsize(obf) / 1e6:.1f} MB)\n"
          f"Copy it and geology.render.xml to the phone and open them with OsmAnd.\n"
          f"Credit Macrostrat and the source maps in {out}/ATTRIBUTION.md when you share it.")


if __name__ == "__main__":
    main()
