#!/usr/bin/env python3
"""Fetch every Macrostrat map polygon of every source map that covers a region.

Why not a bbox query or a point grid: the Macrostrat v2 /geologic_units/map
endpoint has no bbox parameter, and sampling a grid of points (the proof of
concept) misses units smaller than the grid step. Two facts make a complete
fetch possible instead:

  * /defs/sources?format=geojson lists every source map with its footprint,
    scale and (usually) its polygon count.
  * map_ids are assigned in one contiguous block per source, and
    /geologic_units/map?map_id=a,b,c,... returns full polygons for a list
    of ids.

So for each source map whose footprint touches the region, the script finds
one map_id of that source (a point query inside the footprint), then walks
the id range up and down in batches until the source's polygons run out.
Nothing is sampled, so no unit is missed however small.

Which sources are fetched whole:
  * scale "large" and "medium" sources whose footprint touches the region,
  * except sources whose footprint is much bigger than the region
    (--max-area-factor, default 6x the region's area, e.g. the 312,000
    polygon USGS State Geologic Map Compilation), which 02_merge.py uses
    only to fill gaps, by point sampling,
  * except basement / interpretive maps (name matches --exclude-name),
  * except maps whose licence status in ../licences.json is "unclear"
    (no licence for redistributing a modified copy); --allow-unclear keeps them.
    Tweto's public-domain state map, or the gap-fill compilation, covers their
    ground instead, and 03b_lines drops their faults with their polygons.

Requests are serial with a pause between them (--pause, default 0.5 s), and
each source is cached under <cache>/src/<source_id>.geojson, so a rerun
fetches nothing it already has.

Data: Macrostrat (macrostrat.org), CC BY 4.0. The source list with the full
references is written to <cache>/sources_used.json for attribution.

Usage:
  01_fetch_sources.py --bbox -109.06 36.99 -102.04 41.003 --cache raw
"""
import argparse, json, os, random, re, sys, time
import requests
from shapely.geometry import shape, box, Point

API = os.environ.get("MACROSTRAT_API", "https://macrostrat.org/api/v2")
S = requests.Session()
S.headers["User-Agent"] = "geology-obf-builder/1.0 (OsmAnd offline geology map)"
PAUSE = 0.5
NREQ = 0


class ApiChanged(Exception):
    """Macrostrat answered, but not the way this script relies on."""


class Unreachable(Exception):
    """Macrostrat could not be reached at all."""


class HttpError(Exception):
    def __init__(self, status, path):
        super().__init__(f"HTTP {status} from {path}")
        self.status = status


def get(path, params, tries=6):
    global NREQ
    last = None
    for i in range(tries):
        time.sleep(PAUSE)
        try:
            NREQ += 1
            r = S.get(f"{API}{path}", params=params, timeout=180)
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    last = "a reply that is not JSON"
            elif r.status_code in (400, 404, 413, 414) and i >= 1:
                raise HttpError(r.status_code, path)
            else:
                last = f"HTTP {r.status_code}"
                if r.status_code == 429:
                    time.sleep(30)
        except requests.RequestException as e:
            last = type(e).__name__
        time.sleep(min(60, 2 ** (i + 1)))
    if last and (last.startswith("HTTP 5") or last == "HTTP 429"):
        raise Unreachable(f"{API}{path} kept answering {last}; Macrostrat may be down or "
                          "busy, try again later")
    if last and last.startswith(("HTTP", "a reply")):
        raise ApiChanged(f"{path} kept answering with {last} after {tries} tries")
    raise Unreachable(f"could not reach {API}{path} ({last})")


def field(d, *keys):
    """d[k1][k2]..., or ApiChanged naming the missing key."""
    for k in keys:
        try:
            d = d[k]
        except (KeyError, TypeError, IndexError):
            raise ApiChanged(f"the reply has no '{k}' where {'/'.join(map(str, keys))} was expected")
    return d


def load_sources(cache):
    fn = os.path.join(cache, "sources.geojson")
    if not os.path.exists(fn):
        d = get("/defs/sources", {"all": "", "format": "geojson"})
        json.dump(d, open(fn, "w"))
    feats = field(json.load(open(fn)), "success", "data", "features")
    if not feats or not all(k in feats[0]["properties"] for k in ("source_id", "scale", "name", "features")):
        os.remove(fn)
        raise ApiChanged("/defs/sources no longer lists source maps with source_id, scale, "
                         "name and features")
    return feats


def find_seed(src, area, tries=80):
    """A map_id belonging to src, found by point queries inside area."""
    sid, scale = src["source_id"], src["scale"]
    minx, miny, maxx, maxy = area.bounds
    cand = [area.representative_point()]
    for n in (4, 8, 16, 32):
        pts = [Point(minx + (maxx - minx) * (i + .5) / n, miny + (maxy - miny) * (j + .5) / n)
               for i in range(n) for j in range(n)]
        pts = [p for p in pts if area.contains(p)]
        random.Random(sid * 100 + n).shuffle(pts)
        cand += pts[: max(4, tries // 4)]
    for k, p in enumerate(cand[:tries]):
        d = get("/geologic_units/map", {"lat": f"{p.y:.5f}", "lng": f"{p.x:.5f}",
                                        "scale": scale, "format": "json"})
        for row in field(d, "success", "data"):
            if field(row, "source_id") == sid:
                return row["map_id"]
    return None


BATCH = [400]          # ids per request; shrinks if the server refuses long lists


def fetch_batch(ids):
    """Polygons for a list of map_ids, splitting the list if it is refused."""
    while True:
        n = BATCH[0]
        try:
            out = []
            for k in range(0, len(ids), n):
                d = get("/geologic_units/map", {"map_id": ",".join(map(str, ids[k:k + n])),
                                                "format": "geojson"})
                out += field(d, "success", "data", "features")
            return out
        except HttpError as e:
            if n <= 25:
                raise ApiChanged(f"looking up polygons by a list of map_ids fails ({e}) "
                                 "even 25 ids at a time")
            BATCH[0] = n // 4
            print(f"\n  server refused {n} ids per request; using {BATCH[0]}", file=sys.stderr)


def scan_source(sid, seed, expected, batch=400, max_empty=4):
    """Walk map_ids around seed in both directions; keep features of sid."""
    feats = {}
    for direction in (+1, -1):
        empty = 0
        start = seed if direction > 0 else seed - 1
        while empty < max_empty:
            ids = list(range(start, start + batch)) if direction > 0 else \
                  list(range(start - batch + 1, start + 1))
            got = [f for f in fetch_batch(ids) if field(f, "properties", "source_id") == sid]
            if direction > 0 and start == seed and not any(
                    f["properties"]["map_id"] == seed for f in got):
                raise ApiChanged(f"map_id {seed} was found by a point query but a lookup by "
                                 "map_id list does not return it")
            for f in got:
                feats[f["properties"]["map_id"]] = f
            empty = 0 if got else empty + 1
            start += direction * batch
            if sys.stderr.isatty():
                print(f"\r  source {sid}: {len(feats)} polygons"
                      f"{'' if expected is None else f' of {expected}'}, {NREQ} requests",
                      end="", file=sys.stderr)
            if expected is not None and len(feats) >= expected:
                break
        if expected is not None and len(feats) >= expected:
            break
    print(("\n" if sys.stderr.isatty() else "") + f"  source {sid}: {len(feats)} polygons, "
          f"{NREQ} requests so far", file=sys.stderr)
    if expected and len(feats) < 0.9 * expected:
        raise ApiChanged(
            f"source {sid} lists {expected} polygons but only {len(feats)} were found next to "
            f"map_id {seed}: its polygons no longer seem to have consecutive map_ids")
    if not expected and len(feats) > 50:
        ids = [f["properties"]["map_id"] for f in feats.values()]
        if len(ids) < 0.5 * (max(ids) - min(ids) + 1):
            print(f"  warning: source {sid} ids are sparse ({len(ids)} in a range of "
                  f"{max(ids) - min(ids) + 1}); some polygons may be missing", file=sys.stderr)
    return list(feats.values())


def self_check(sid=161):
    """Fetch one small source map (Florissant Fossil Beds NM, 366 polygons) end to end."""
    print("Checking the Macrostrat API ...", file=sys.stderr)
    d = get("/defs/sources", {"source_id": sid, "format": "geojson"})
    f = field(d, "success", "data", "features", 0)
    p = f["properties"]
    for k in ("source_id", "scale", "name", "features"):
        field(p, k)
    seed = find_seed(p, shape(f["geometry"]), tries=20)
    if seed is None:
        raise ApiChanged(f"point queries inside source {sid} ({p['name']}) find none of its polygons")
    feats = scan_source(sid, seed, p["features"])
    print(f"OK: source {sid} ({p['name']}): {len(feats)} of {p['features']} polygons found "
          f"by map_id range, {NREQ} requests", file=sys.stderr)


def unclear_sources(path=None):
    """Source_ids whose licence status in licences.json is 'unclear' (no licence
    that allows redistributing a modified copy). They are left out of builds
    unless --allow-unclear is given (decided 26 Nov 2026 for public releases)."""
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "licences.json")
    if not os.path.exists(path):
        return {}
    m = json.load(open(path)).get("source_maps", {})
    return {int(k): v for k, v in m.items() if v.get("status") == "unclear"}


def main():
    global PAUSE
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    ap.add_argument("--check", action="store_true",
                    help="only test that the Macrostrat API still behaves as expected "
                         "(about 10 small requests), then exit")
    ap.add_argument("--cache", default="raw")
    ap.add_argument("--scales", default="large,medium")
    ap.add_argument("--max-area-factor", type=float, default=6.0)
    ap.add_argument("--exclude-name", default=r"basement",
                    help="regex; matching source names are skipped (interpretive maps)")
    ap.add_argument("--exclude-source", type=int, nargs="*", default=[])
    ap.add_argument("--include-source", type=int, nargs="*", default=[],
                    help="fetch these whole even if the area rule would skip them")
    ap.add_argument("--src-cache", help="folder for per-source downloads (default <cache>/src); "
                    "share it between regions so a source map is fetched once")
    ap.add_argument("--pause", type=float, default=0.5)
    ap.add_argument("--allow-unclear", action="store_true",
                    help="keep source maps whose licence status in licences.json is 'unclear'")
    a = ap.parse_args()
    PAUSE = a.pause
    UNCLEAR = {} if a.allow_unclear else unclear_sources()
    if a.check:
        return self_check()
    if not a.bbox:
        ap.error("--bbox is required")
    a.src_cache = a.src_cache or os.path.join(a.cache, "src")
    os.makedirs(a.src_cache, exist_ok=True)
    os.makedirs(a.cache, exist_ok=True)

    region = box(*a.bbox)
    scales = a.scales.split(",")
    whole, fill = [], []
    for f in load_sources(a.cache):
        p = f["properties"]
        if not f["geometry"]:
            continue
        fp = shape(f["geometry"])
        if not fp.intersects(region) or fp.intersection(region).area == 0:
            continue
        sid = p["source_id"]
        if sid in a.exclude_source or re.search(a.exclude_name, p["name"] or "", re.I):
            print(f"skip {sid} {p['name']} (excluded)", file=sys.stderr)
            continue
        if sid in UNCLEAR:
            print(f"skip {sid} {p['name']} (licence unclear: {UNCLEAR[sid]['licence']}; "
                  "see licences.json, --allow-unclear keeps it)", file=sys.stderr)
            continue
        if p["scale"] not in scales and sid not in a.include_source:
            if p["scale"] in ("small", "medium", "large"):
                fill.append(p)
            continue
        if fp.area > a.max_area_factor * region.area and sid not in a.include_source:
            fill.append(p)
            continue
        whole.append((p, fp.intersection(region)))

    used = []
    for p, area in whole:
        sid = p["source_id"]
        fn = os.path.join(a.src_cache, f"{sid}.geojson")
        print(f"source {sid} [{p['scale']}, {p['ref_year']}] {p['name']} "
              f"({p['features'] or '?'} polygons listed)", file=sys.stderr)
        if not os.path.exists(fn):
            seed = find_seed(p, area)
            if seed is None:
                print(f"  no polygon of source {sid} found inside the region; skipped", file=sys.stderr)
                json.dump({"type": "FeatureCollection", "features": []}, open(fn, "w"))
            else:
                feats = scan_source(sid, seed, p["features"])
                json.dump({"type": "FeatureCollection", "features": feats}, open(fn + ".tmp", "w"))
                os.replace(fn + ".tmp", fn)
        n = len(json.load(open(fn))["features"])
        if n:
            used.append(dict(p, role="whole", fetched=n, file=os.path.abspath(fn)))
    for p in fill:
        used.append(dict(p, role="gap-fill"))
    json.dump(used, open(os.path.join(a.cache, "sources_used.json"), "w"), indent=1)
    print(f"done: {sum(1 for u in used if u['role'] == 'whole')} sources fetched whole, "
          f"{len(fill)} kept for gap fill, {NREQ} requests this run", file=sys.stderr)


HELP = """
The build stopped because Macrostrat's API did not behave as this pipeline
expects. Nothing is wrong with your setup. What was seen:

    {msg}

The fetch relies on two undocumented behaviours of the Macrostrat v2 API:
polygons of one source map have consecutive map_ids, and
/geologic_units/map accepts a list of map_ids. If either has changed, the
fetch step (scripts/01_fetch_sources.py) needs updating; see
"If the build stops" in the README. Downloads already cached in raw/src/
are kept, and prebuilt maps remain usable.
"""


if __name__ == "__main__":
    try:
        main()
    except (ApiChanged, HttpError) as e:
        print(HELP.format(msg=e), file=sys.stderr)
        sys.exit(3)
    except Unreachable as e:
        print(f"\nCould not reach Macrostrat: {e}.\nCheck the internet connection (or proxy) "
              "and rerun; finished downloads are cached and will not be fetched again.",
              file=sys.stderr)
        sys.exit(2)
