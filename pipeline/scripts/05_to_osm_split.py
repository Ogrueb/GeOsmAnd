#!/usr/bin/env python3
"""GeoPackage -> OSM XML in pieces, so ogr2osm never holds a whole state.

ogr2osm keeps every node of its input in memory (about 0.9 KB per node: Utah's
13.7 M nodes took 12.1 GB). This script feeds it the state in pieces and joins
the results into one OSM file that OsmAndMapCreator reads exactly as before:

  1. Units are split by feature (whole polygons, never cut, never simplified)
     into runs of consecutive fids holding about --max-points vertices each.
     fids follow the merge order, which goes map by map, so a piece is a
     compact area and few shared borders fall between pieces.
     Lines and fault tap points go in a piece of their own.
  2. Each piece runs through ogr2osm with the same translation as 05_to_osm.sh.
     The id counter is carried from piece to piece (--idfile / --saveid), so
     every node, way and relation id in the joined file is unique.
  3. The pieces are joined by streaming: all nodes, then all ways, then all
     relations (ogr2osm writes one element per line). Memory stays flat.

What changes against a one-piece build: a vertex on the border between two
units in different pieces is written twice, once per piece (same position,
two ids). OsmAnd stores area coordinates per object, so the map is unchanged;
the OSM file is a little larger.

Usage: 05_to_osm_split.py work/units.gpkg out.osm [--max-points 6000000]
"""
import argparse, os, shutil, subprocess, sys, tempfile, time
from osgeo import ogr

HERE = os.path.dirname(os.path.abspath(__file__))


def fid_runs(gpkg, max_points):
    """[(first_fid, last_fid, points)] runs of units holding <= max_points vertices."""
    ogr.UseExceptions()
    ds = ogr.Open(gpkg)
    lyr = ds.ExecuteSQL("SELECT fid, ST_NPoints(geom) AS n FROM units ORDER BY fid")
    runs, start, last, acc = [], None, None, 0
    for f in lyr:
        fid, n = f.GetFID(), f.GetField("n") or 0   # the fid column becomes the feature id
        if start is not None and acc + n > max_points:
            runs.append((start, last, acc))
            start, acc = None, 0
        if start is None:
            start = fid
        last, acc = fid, acc + n
    if start is not None:
        runs.append((start, last, acc))
    ds.ReleaseResultSet(lyr)
    other = [n for n in ("lines", "fault_points") if ds.GetLayerByName(n)]
    return runs, other


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gpkg")
    ap.add_argument("out")
    ap.add_argument("--max-points", type=int, default=6_000_000,
                    help="vertices per piece before ogr2osm's own merging of shared nodes "
                         "(default 6 M: about 3 M nodes, 3 GB)")
    ap.add_argument("--keep", action="store_true", help="keep the piece files")
    a = ap.parse_args()

    py = os.environ.get("PY", "python3")
    o2o = os.environ.get("OGR2OSM_DIR", "/opt/o2o/ogr2osm-1.2.1")
    tr = os.path.join(HERE, os.environ.get("TRANSLATION", "geology_translation_qfaults.py"))
    env = dict(os.environ, PYTHONPATH=f"{o2o}:{HERE}")
    tmp = tempfile.mkdtemp(prefix="o2o_", dir=os.path.dirname(os.path.abspath(a.out)))
    idfile = os.path.join(tmp, "id.txt")
    open(idfile, "w").write("0")

    runs, other = fid_runs(a.gpkg, a.max_points)
    pieces = [("units", f"fid >= {s} AND fid <= {e}", p) for s, e, p in runs]
    pieces += [(n, None, None) for n in other]
    print(f"{len(runs)} unit pieces (max {a.max_points:,} vertices each)"
          + (f" + {', '.join(other)}" if other else ""), flush=True)

    osms = []
    for i, (layer, where, pts) in enumerate(pieces):
        t = time.time()
        g = os.path.join(tmp, f"p{i:03d}.gpkg")
        cmd = ["ogr2ogr", "-f", "GPKG", g, a.gpkg, layer, "-nln", layer]
        if where:
            cmd += ["-where", where]
        subprocess.run(cmd, check=True)
        o = os.path.join(tmp, f"p{i:03d}.osm")
        subprocess.run([py, "-m", "ogr2osm", "-t", tr, "--max-tag-length", "10000", "-f",
                        "--idfile", idfile, "--saveid", idfile, "-o", o, g],
                       check=True, env=env, stdout=subprocess.DEVNULL)
        os.remove(g)
        osms.append(o)
        print(f"  piece {i + 1}/{len(pieces)} {layer}"
              + (f" {where} ({pts:,} vertices)" if where else "")
              + f": {os.path.getsize(o) / 1e6:.0f} MB, {time.time() - t:.0f} s", flush=True)

    counts = {}
    with open(a.out + ".tmp", "w", encoding="utf-8") as w:
        w.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<osm version="0.6" generator="ogr2osm 1.2.1 (pieces joined by 05_to_osm_split.py)" '
                'upload="false">\n')
        for kind in ("node", "way", "relation"):
            pre = f"<{kind} "
            n = 0
            for o in osms:
                with open(o, encoding="utf-8") as r:
                    for line in r:
                        if line.startswith(pre):
                            w.write(line)
                            n += 1
            counts[kind] = n
        w.write("</osm>\n")
    os.replace(a.out + ".tmp", a.out)
    if not a.keep:
        shutil.rmtree(tmp)
    print(f"nodes: {counts['node']}  ways: {counts['way']}  relations: {counts['relation']}")


if __name__ == "__main__":
    main()
