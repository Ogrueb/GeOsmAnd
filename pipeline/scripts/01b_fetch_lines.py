#!/usr/bin/env python3
"""Fetch Macrostrat geologic lines (faults, folds, dikes) for a bbox.

The v2 REST API has no lines endpoint, so lines come from the 'lines' layer of
Macrostrat's carto vector tiles (tiles.macrostrat.org/carto/{z}/{x}/{y}), and
tile pieces are merged back into whole lines per line_id. (Adapted from the
milestone 3 script.)

Default zoom 12: around Boulder it finds 814 lines from 16 tiles, against 843
from 64 tiles at z13 and 786 from 4 tiles at z11, so it keeps 97% of the
lines for a quarter of the requests. Colorado is about 5,100 tiles at z12.

Requests are throttled (--workers parallel, --pause seconds each) and every
tile's lines are cached under <cache>/<z>/<x>/<y>.json, so an interrupted
fetch resumes where it stopped.

If the tile server cannot be reached, or its tiles carry no lines layer, the
script writes an empty file and exits 0 with a warning: lines are optional and
the map builds without them.

Data: Macrostrat (macrostrat.org), CC BY 4.0.
Usage: 01b_fetch_lines.py --bbox W S E N --cache raw/tiles -o raw/<name>/lines.geojson
"""
import argparse, json, math, os, sys, time, threading, concurrent.futures as cf
import requests
from shapely.geometry import LineString, MultiLineString, mapping
from shapely.ops import linemerge

URL = os.environ.get("MACROSTRAT_TILES", "https://tiles.macrostrat.org/carto/{z}/{x}/{y}")
S = requests.Session()
S.headers["User-Agent"] = "geology-obf-builder/1.0 (OsmAnd offline geology map)"
LOCAL = threading.local()


def tile_xy(lon, lat, z):
    n = 2 ** z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def to_lonlat(px, py, x, y, z, ext):
    n = 2 ** z
    lon = (x + px / ext) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + py / ext) / n))))
    return round(lon, 6), round(lat, 6)


def fetch(z, x, y, cache, pause):
    """Lines of one tile as [(line_id, props, [[lon,lat],...]), ...], cached."""
    fn = os.path.join(cache, str(z), str(x), f"{y}.json")
    if os.path.exists(fn):
        return json.load(open(fn))
    import mapbox_vector_tile as mvt
    last = None
    for i in range(5):
        time.sleep(pause)
        try:
            r = S.get(URL.format(z=z, x=x, y=y), timeout=60)
            if r.status_code == 200:
                d = mvt.decode(r.content, default_options={"y_coord_down": True})
                break
            if r.status_code in (204, 404):
                d = {}
                break
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = type(e).__name__
        time.sleep(2 ** i)
    else:
        raise ConnectionError(f"tile {z}/{x}/{y}: {last}")
    out = []
    lay = d.get("lines")
    if lay:
        ext = lay.get("extent", 4096)
        for f in lay["features"]:
            g = f["geometry"]
            parts = [g["coordinates"]] if g["type"] == "LineString" else \
                g["coordinates"] if g["type"] == "MultiLineString" else []
            for c in parts:
                if len(c) >= 2:
                    out.append([f["properties"].get("line_id"), f["properties"],
                                [to_lonlat(px, py, x, y, z, ext) for px, py in c]])
    out = {"has_lines_layer": bool(lay) or not d, "lines": out}
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    json.dump(out, open(fn + ".tmp", "w"))
    os.replace(fn + ".tmp", fn)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, required=True)
    ap.add_argument("--zoom", type=int, default=12)
    ap.add_argument("--cache", default="raw/tiles")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--pause", type=float, default=0.25)
    ap.add_argument("-o", required=True)
    a = ap.parse_args()
    W, S_, E, N = a.bbox
    z = a.zoom
    x0, y0 = tile_xy(W, N, z)
    x1, y1 = tile_xy(E, S_, z)
    tiles = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    print(f"{len(tiles)} tiles at z{z}", file=sys.stderr)

    def empty(why):
        print(f"WARNING: no geologic lines ({why}). The map is built without faults and folds.",
              file=sys.stderr)
        json.dump({"type": "FeatureCollection", "features": []}, open(a.o, "w"))

    parts, props, done, with_layer, failed = {}, {}, 0, 0, []

    def safe(t):
        try:
            return fetch(z, *t, a.cache, a.pause)
        except ConnectionError as e:
            failed.append(str(e))
            if len(failed) >= 20 and len(failed) > 0.05 * len(tiles):
                raise
            return {"has_lines_layer": False, "lines": []}

    try:
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for t in ex.map(safe, tiles):
                done += 1
                with_layer += t["has_lines_layer"]
                for lid, p, coords in t["lines"]:
                    parts.setdefault(lid, []).append(LineString(coords))
                    props[lid] = p
                if done % 200 == 0 or done == len(tiles):
                    print(f"  {done}/{len(tiles)} tiles, {len(parts)} lines", file=sys.stderr)
    except ConnectionError as e:
        return empty(f"the tile server could not be reached: {e}; rerun later to add them, "
                     "fetched tiles are cached")
    if failed:
        print(f"WARNING: {len(failed)} of {len(tiles)} tiles failed (e.g. {failed[0]}); their lines "
              "are missing. Rerun to fetch just those tiles.", file=sys.stderr)
    if tiles and with_layer == 0:
        return empty(f"tiles at z{z} carry no 'lines' layer; Macrostrat may have changed its "
                     "tiles, try --zoom 11")
    feats = []
    for lid, ls in parts.items():
        g = linemerge(MultiLineString(ls))
        feats.append({"type": "Feature", "properties": props[lid], "geometry": mapping(g)})
    json.dump({"type": "FeatureCollection", "features": feats}, open(a.o, "w"))
    from collections import Counter
    print(f"{len(feats)} lines", dict(Counter(f["properties"].get("type") for f in feats).most_common(8)),
          file=sys.stderr)


if __name__ == "__main__":
    main()
