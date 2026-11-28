#!/usr/bin/env python3
"""Merge the fetched source maps into one seamless, non-overlapping layer.

Source maps overlap: a 1:24,000 quadrangle sits on top of the 1:500,000
state map, and neighbouring quadrangles share edges. For every place the
script keeps exactly one map, by priority:

  1. --prefer-source ids, in the order given,
  2. scale: large before medium before small,
  3. within a scale, the more detailed map: where two maps overlap by more
     than 1 km2, the one with at least --detail-margin (25%) more polygons per
     km2 inside the overlap wins,
  4. newest publication year first, for maps of about equal detail.
  The pairwise winners are turned into one order (a map that wins an overlap
  comes before the map it beats; ties and any cycle are settled by year).
  --by-year skips step 3 (the rule before 23 Nov 2026).

Each polygon is cut by the area already covered by higher-priority maps,
pieces under --min-area square metres (seam slivers) are dropped, and the
result is clipped to the region.

Gaps that no whole-fetched map covers (for example at the edge of a state
map) are filled from the big compilations (USGS State Geologic Map
Compilation, GMNA) by point queries inside each gap, throttled, and only
for gaps larger than --min-gap square metres.

Usage: 02_merge.py --bbox W S E N --cache raw -o work/merged.geojson
"""
import argparse, json, math, os, sys, time
import requests
from shapely.geometry import shape, box, mapping, Point, MultiPolygon, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree
from shapely.validation import make_valid
from fcio import FeatureWriter

API = os.environ.get("MACROSTRAT_API", "https://macrostrat.org/api/v2")
SCALE_RANK = {"large": 0, "medium": 1, "small": 2, "tiny": 3}


def polys(g):
    """Polygon parts of any geometry as a MultiPolygon (or None)."""
    if g is None or g.is_empty:
        return None
    if isinstance(g, Polygon):
        return MultiPolygon([g])
    if isinstance(g, MultiPolygon):
        return g
    parts = [p for p in getattr(g, "geoms", []) if isinstance(p, (Polygon, MultiPolygon))]
    out = []
    for p in parts:
        out.extend(p.geoms if isinstance(p, MultiPolygon) else [p])
    return MultiPolygon(out) if out else None


def m2(g, lat):
    """Approximate area in square metres of a lon/lat geometry."""
    return g.area * (111320.0 ** 2) * math.cos(math.radians(lat))


def detail_order(order, rank, meta, load, region, lat0, margin):
    """Re-order maps of the same scale so the more detailed one wins each overlap.

    Detail = polygons per km2 of the map inside the overlap of two footprints.
    --prefer ids and the scale tiers keep their place; only maps within a tier move."""
    import heapq
    geoms, foot = {}, {}
    for sid in order:
        gs = []
        for f in load(sid)["features"]:
            if f["geometry"]:
                g = shape(f["geometry"])
                if g.intersects(region):
                    gs.append(make_valid(g).intersection(region))
        geoms[sid] = gs
        foot[sid] = unary_union(gs).buffer(0) if gs else Polygon()
    beats = {sid: set() for sid in order}       # sid -> maps it must come before
    for i, x in enumerate(order):
        for y in order[i + 1:]:
            if rank(x)[:2] != rank(y)[:2]:       # different --prefer slot or scale tier
                continue
            ov = foot[x].intersection(foot[y])
            km2 = m2(ov, lat0) / 1e6 if not ov.is_empty else 0
            if km2 < 1:
                continue
            n = {}
            for s in (x, y):
                t = STRtree(geoms[s])
                n[s] = len(t.query(ov, predicate="intersects"))
            if n[y] >= margin * n[x]:
                win, lose, why = y, x, "more detailed"
            elif n[x] >= margin * n[y]:
                win, lose, why = x, y, "more detailed"
            else:
                win, lose = (x, y) if rank(x) < rank(y) else (y, x)
                why = "similar detail, newer"
            beats[win].add(lose)
            print(f"overlap {km2:.0f} km2: {meta[win]['name'][:32]} ({n[win]} polygons) over "
                  f"{meta[lose]['name'][:32]} ({n[lose]}): {why}", file=sys.stderr)
    # topological order, ties by the old rank; a cycle is broken by the old rank
    indeg = {s: 0 for s in order}
    for s in order:
        for t in beats[s]:
            indeg[t] += 1
    pos = {s: k for k, s in enumerate(order)}
    heap = [(pos[s], s) for s in order if indeg[s] == 0]
    heapq.heapify(heap)
    out, done = [], set()
    while len(out) < len(order):
        if not heap:                              # cycle: take the best-ranked remaining map
            s = min((t for t in order if t not in done), key=pos.get)
            print(f"overlap rule has a cycle; {meta[s]['name'][:32]} placed by year", file=sys.stderr)
        else:
            s = heapq.heappop(heap)[1]
            if s in done:
                continue
        out.append(s); done.add(s)
        for t in beats[s]:
            indeg[t] -= 1
            if indeg[t] == 0 and t not in done:
                heapq.heappush(heap, (pos[t], t))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, required=True)
    ap.add_argument("--cache", default="raw")
    ap.add_argument("--prefer-source", type=int, nargs="*", default=[])
    ap.add_argument("--min-area", type=float, default=500.0, help="m2; smaller pieces are dropped")
    ap.add_argument("--min-gap", type=float, default=20000.0, help="m2; smaller gaps are left empty")
    ap.add_argument("--pause", type=float, default=0.5)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--detail-margin", type=float, default=1.25,
                    help="a map needs this many times the other's polygon density in their "
                         "overlap to win it on detail (default 1.25)")
    ap.add_argument("--by-year", action="store_true",
                    help="rank maps of the same scale by year only, not by detail")
    a = ap.parse_args()
    region = box(*a.bbox)
    lat0 = (a.bbox[1] + a.bbox[3]) / 2
    used = json.load(open(os.path.join(a.cache, "sources_used.json")))
    meta = {u["source_id"]: u for u in used}

    def rank(sid):
        u = meta.get(sid, {})
        pref = a.prefer_source.index(sid) if sid in a.prefer_source else 999
        try:
            year = int(str(u.get("ref_year") or 0)[:4])
        except ValueError:
            year = 0
        return (pref, SCALE_RANK.get(u.get("scale"), 9), -year, sid)

    order = sorted((u["source_id"] for u in used if u["role"] == "whole"), key=rank)
    def load(sid):
        # not cached: holding every source map's JSON at once was most of the
        # merge's memory (8.3 GB for Utah); each is read again when its turn comes
        return json.load(open(meta[sid]["file"]))

    if not a.by_year:
        order = detail_order(order, rank, meta, load, region, lat0, a.detail_margin)
    tmp_out = a.out + ".tmp"
    out = FeatureWriter(tmp_out, attribution="Macrostrat (macrostrat.org), CC BY 4.0")
    by_src = {}              # kept features are streamed to the output; counted per source here
    cover = []               # covered-area pieces of higher-priority maps
    for sid in order:
        fc = load(sid)
        tree = STRtree(cover) if cover else None
        mine, kept, cut = [], 0, 0
        for f in fc["features"]:
            if not f["geometry"]:
                continue
            g = shape(f["geometry"])
            if not g.intersects(region):
                continue
            g = polys(make_valid(g).intersection(region))
            if g is None:
                continue
            mine.append(g)
            if tree is not None:
                hits = [cover[i] for i in tree.query(g, predicate="intersects")]
                if hits:
                    g = polys(make_valid(g.difference(unary_union(hits))))
                    cut += 1
            if g is None:
                continue
            g = polys(MultiPolygon([p for p in g.geoms if m2(p, lat0) >= a.min_area]))
            if g is None:
                continue
            f["geometry"] = mapping(g)
            out.add(f)
            by_src[sid] = by_src.get(sid, 0) + 1
            kept += 1
        # covered area = this map's polygons (so lower maps fill only true gaps)
        cover.extend(p for g in mine for p in g.geoms)
        print(f"source {sid} [{meta[sid]['scale']} {meta[sid]['ref_year']}]: "
              f"{len(mine)} polygons in region, {kept} kept ({cut} trimmed by better maps)",
              file=sys.stderr)

    # gap fill by point sampling from the compilation maps
    fill_ids = [u["source_id"] for u in used if u["role"] == "gap-fill"]
    fill_ids.sort(key=rank)
    covered = unary_union(cover) if cover else Polygon()
    gaps = polys(region.difference(covered))
    gaps = [p for p in (gaps.geoms if gaps else []) if m2(p, lat0) >= a.min_gap]
    print(f"{len(gaps)} gaps over {a.min_gap:.0f} m2 "
          f"({sum(m2(p, lat0) for p in gaps) / 1e6:.1f} km2) to fill from {fill_ids}", file=sys.stderr)
    S = requests.Session()
    S.headers["User-Agent"] = "geology-obf-builder/1.0 (OsmAnd offline geology map)"
    seen, nreq = set(), 0
    for gap in gaps:
        todo = [gap]
        for _ in range(200):          # at most 200 queries per gap
            todo = [t for t in todo if m2(t, lat0) >= a.min_gap]
            if not todo:
                break
            t = todo.pop()
            p = t.representative_point()
            time.sleep(a.pause)
            nreq += 1
            try:
                r = S.get(f"{API}/geologic_units/map", timeout=120, params={
                    "lat": f"{p.y:.6f}", "lng": f"{p.x:.6f}", "format": "geojson"})
                feats = r.json()["success"]["data"]["features"]
            except Exception:
                continue
            feats = [f for f in feats if f["properties"]["source_id"] in fill_ids and f["geometry"]]
            if not feats:
                continue
            f = min(feats, key=lambda f: rank(f["properties"]["source_id"]))
            g = polys(make_valid(shape(f["geometry"])).intersection(t))
            rest = polys(t.difference(make_valid(shape(f["geometry"]))))
            if rest:
                todo.extend(rest.geoms)
            if g is None or f["properties"]["map_id"] in seen:
                continue
            seen.add(f["properties"]["map_id"])
            f["geometry"] = mapping(g)
            out.add(f)
            by_src[f["properties"]["source_id"]] = by_src.get(f["properties"]["source_id"], 0) + 1
    print(f"gap fill: {len(seen)} polygons from {nreq} point queries", file=sys.stderr)

    for u in used:
        u["kept_in_region"] = by_src.get(u["source_id"], 0)
    json.dump(used, open(os.path.join(os.path.dirname(a.out) or ".", "sources_kept.json"), "w"), indent=1)
    out.close()
    os.replace(tmp_out, a.out)
    print(f"wrote {out.n} polygons to {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
