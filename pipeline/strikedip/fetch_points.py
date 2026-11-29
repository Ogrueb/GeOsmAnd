#!/usr/bin/env python3
"""Find the strike-and-dip inputs for a region and cache them.

  fetch_points.py --bbox W S E N --cache raw/strikedip [--csv Structural_Orientations_CSV.zip]

1. Macrostrat map points (CC BY 4.0). Every Macrostrat source map whose
   footprint touches the box is asked for its points
   (/geologic_units/map/points?source_id=N). Maps without points answer with
   none; a map whose request fails is reported and skipped. Answers are cached
   per map as macrostrat_<id>.json, with the map's citation in sources.json.
2. Horton and Caine 2019, "Structural geologic orientation data for primarily
   Proterozoic aged rocks, eastern-central Rocky Mountain Front Range,
   Colorado", USGS data release doi:10.5066/P96RZ6H8 (public domain):
   19,033 planar measurements from 24 maps. sciencebase.gov is often not
   reachable from build machines, so download Structural_Orientations_CSV.zip
   in a browser and pass --csv (zip or Planar_Features.csv), or drop it in the
   cache folder. Points outside Colorado's Front Range simply don't occur.
3. Downloadable point layers listed in sources.json (USGS open-file bedding
   databases, NPS Geologic Resources Inventory attitude layers; all public
   domain). Each one whose bbox touches the box is downloaded once into the
   cache. 1:24,000 sources go before the Macrostrat maps, 1:100,000 after.

Writes <cache>/inputs.json: [{"label", "path"}], the most detailed first
(the CSV, which names the unit for each measurement, then Macrostrat maps
from large to small scale), which is the order orientation.py expects.
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request, zipfile

API = os.environ.get("MACROSTRAT_API", "https://macrostrat.org/api/v2")
CSV_LABEL = "USGS (Horton and Caine 2019, doi:10.5066/P96RZ6H8)"
SCALE_RANK = {"large": 0, "medium": 1, "small": 2, "tiny": 3}


def get(path, params, tries=4):
    url = f"{API}{path}?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "geology-obf"}),
                                        timeout=300) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001 - network errors of any kind are retried
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def short_cite(p):
    a = (p.get("authors") or "").strip()
    first = a.split(",")[0].strip() if a else (p.get("name") or f"source {p['source_id']}")
    many = a.count(",") > 1 or " and " in a
    yr = (p.get("ref_year") or "").strip()
    src = (p.get("ref_source") or "").strip()
    return (f"{first}{' et al.' if many else ''} {yr}".strip() + (f", {src}" if src else "")
            + ", via Macrostrat (CC BY 4.0)")


def find_csv(cache, given):
    for cand in [given] if given else [os.path.join(cache, f) for f in
                                        ("Planar_Features.csv", "Structural_Orientations_CSV.zip")]:
        if not cand or not os.path.exists(cand):
            continue
        if cand.lower().endswith(".zip"):
            with zipfile.ZipFile(cand) as z:
                n = next((n for n in z.namelist() if n.endswith("Planar_Features.csv")), None)
                if not n:
                    sys.exit(f"{cand} has no Planar_Features.csv")
                with z.open(n) as src, open(os.path.join(cache, "Planar_Features.csv"), "wb") as dst:
                    dst.write(src.read())
            return os.path.join(cache, "Planar_Features.csv")
        return cand
    return None


def local_sources(cache, box, offline=False):
    """Entries of sources.json whose bbox touches box, downloaded into cache.
    Returns (detailed, coarse): scale <= 24000 and the rest."""
    fn = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sources.json")
    if not os.path.exists(fn):
        return [], []
    w, s, e, n = box
    fine, coarse = [], []
    for src in json.load(open(fn))["sources"]:
        bw, bs, be, bn = src["bbox"]
        if be < w or bw > e or bn < s or bs > n:
            continue
        path = os.path.join(cache, src["file"])
        if not os.path.exists(path):
            if offline:
                print(f"{src['id']}: {src['file']} not in {cache}, skipped (no download with --no-download)", file=sys.stderr)
                continue
            try:
                req = urllib.request.Request(src["url"], headers={"User-Agent": "geology-obf"})
                with urllib.request.urlopen(req, timeout=600) as r, open(path + ".part", "wb") as out:
                    out.write(r.read())
                os.replace(path + ".part", path)
            except Exception as ex:  # noqa: BLE001
                print(f"{src['id']}: download failed ({ex}), skipped. Put {src['file']} from {src['url']} "
                      f"in {cache} by hand.", file=sys.stderr)
                continue
        member = src.get("member")
        gdal_path = f"/vsizip/{os.path.abspath(path)}/{member}" if member and path.endswith(".zip") else os.path.abspath(path)
        entry = {"label": src["label"], "path": gdal_path, "citation": src.get("citation"),
                 "licence": src.get("licence"), "source": src["id"]}
        for k in ("layer", "srs", "skip_source_maps"):
            if src.get(k):
                entry[k] = src[k]
        (fine if src.get("scale", 100000) <= 24000 else coarse).append(entry)
        print(f"{src['id']}: {src['file']}")
    return fine, coarse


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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    ap.add_argument("--cache", default="raw/strikedip")
    ap.add_argument("--csv", help="Structural_Orientations_CSV.zip or Planar_Features.csv (Horton and Caine 2019)")
    ap.add_argument("--no-macrostrat", action="store_true")
    ap.add_argument("--no-local", action="store_true", help="leave out the point layers listed in sources.json")
    ap.add_argument("--no-download", action="store_true", help="use sources.json files only if already in the cache")
    ap.add_argument("--pause", type=float, default=0.5)
    ap.add_argument("--allow-unclear", action="store_true",
                    help="keep source maps whose licence status in ../licences.json is 'unclear'")
    a = ap.parse_args()
    UNCLEAR = {} if a.allow_unclear else unclear_sources()
    os.makedirs(a.cache, exist_ok=True)
    w, s, e, n = a.bbox
    inputs = []

    csv = find_csv(a.cache, a.csv)
    if csv:
        inputs.append({"label": CSV_LABEL, "path": os.path.abspath(csv)})
        print(f"Front Range CSV: {csv}")
    else:
        print("Front Range CSV not given and not in the cache: skipped (see --csv)", file=sys.stderr)

    fine, coarse = ([], []) if a.no_local else local_sources(a.cache, (w, s, e, n), a.no_download)
    inputs += fine

    if not a.no_macrostrat:
        from osgeo import ogr
        fn = os.path.join(a.cache, "sources.geojson")
        if not os.path.exists(fn):
            json.dump(get("/defs/sources", {"all": "", "format": "geojson"}), open(fn, "w"))
        feats = json.load(open(fn))["success"]["data"]["features"]
        box = ogr.CreateGeometryFromWkt(f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))")
        hits = []
        for f in feats:
            g = f.get("geometry") and ogr.CreateGeometryFromJson(json.dumps(f["geometry"]))
            if g and g.Intersects(box):
                hits.append(f["properties"])
        hits.sort(key=lambda p: (SCALE_RANK.get(p.get("scale"), 9), p["source_id"]))
        failed = []
        for p in hits:
            sid = p["source_id"]
            if sid in UNCLEAR:
                print(f"Macrostrat source {sid} ({p.get('name')}): skipped, licence unclear (see licences.json)")
                continue
            out = os.path.join(a.cache, f"macrostrat_{sid}.json")
            if not os.path.exists(out):
                try:
                    d = get("/geologic_units/map/points", {"source_id": sid})
                except RuntimeError as ex:
                    failed.append((sid, str(ex)[-80:])); continue
                if "success" not in d:
                    failed.append((sid, json.dumps(d)[:80])); continue
                json.dump(d, open(out, "w"))
                time.sleep(a.pause)
            d = json.load(open(out))
            pts = d["success"]["data"]["features"]
            planar = [f for f in pts if f["properties"].get("strike") is not None]
            inside = [f for f in planar if w <= f["geometry"]["coordinates"][0] <= e
                      and s <= f["geometry"]["coordinates"][1] <= n]
            if inside:
                inputs.append({"label": short_cite(p), "path": os.path.abspath(out), "source_id": sid,
                               "title": p.get("ref_title"), "url": p.get("url"), "doi": p.get("isbn_doi"),
                               "points_in_box": len(inside)})
                print(f"Macrostrat source {sid} ({p.get('name')}): {len(inside)} oriented points in the box")
        if failed:
            print("Macrostrat point requests that failed (skipped): " +
                  "; ".join(f"source {sid}: {msg}" for sid, msg in failed), file=sys.stderr)
    inputs += coarse
    json.dump(inputs, open(os.path.join(a.cache, "inputs.json"), "w"), indent=1, ensure_ascii=False)
    if not inputs:
        sys.exit("no strike-and-dip inputs for this box")


if __name__ == "__main__":
    main()
