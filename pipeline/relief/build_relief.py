#!/usr/bin/env python3
"""Build LiDAR relief packs: bare-earth hillshade from USGS 3DEP 1 m DEMs as OsmAnd raster packs.

  python3 build_relief.py OUT_DIR [--areas areas.json] [--only golden_morrison,...] [--work WORK_DIR]

For each area in areas.json this writes OUT_DIR/GeOsm_relief_<key>.sqlitedb (OsmAnd's raster tile
format: JPEG tiles, PNG with transparency at the pack's edge) and adds a line to OUT_DIR/relief_report.json. Needs only GDAL (gdalwarp, gdaldem and the osgeo Python
bindings, plus Pillow) and network access to prd-tnm.s3.amazonaws.com.

Source: USGS 3D Elevation Program 1 m DEMs (public domain), read as cloud-optimised GeoTIFFs with
range requests, so only the window that is needed is downloaded. The DEMs are 10 x 10 km tiles in
UTM, grouped by lidar project. Projects overlap and edge tiles can be part-empty, so every tile that
touches an area is used, oldest first, and newer projects are drawn over older ones.

In OsmAnd: copy the .sqlitedb to Android/data/net.osmand/files/tiles/ (or use the Download row in
the GeOsm plugin folder), switch on the Online maps plugin, then Configure map > Underlay map
(an underlay keeps the map readable; see README.md).
"""
import argparse, json, math, os, re, sqlite3, subprocess, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BUCKET = "https://prd-tnm.s3.amazonaws.com/"
ROOT = "StagedProducts/Elevation/1m/Projects/"
ENV = dict(os.environ, GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
           GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="3", VSI_CACHE="TRUE", GDAL_CACHEMAX="1024")
MERC = 6378137.0 * math.pi  # half the web-mercator world width, metres


def run(*cmd):
    r = subprocess.run(cmd, env=ENV, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FAILED: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r.stdout


def s3_list(prefix, delimiter=None):
    """Keys (and common prefixes) under a prefix of the public USGS bucket."""
    keys, prefixes, token = [], [], None
    while True:
        q = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        if delimiter:
            q["delimiter"] = delimiter
        if token:
            q["continuation-token"] = token
        x = urllib.request.urlopen(BUCKET + "?" + urllib.parse.urlencode(q), timeout=120).read().decode()
        keys += re.findall(r"<Key>([^<]*)</Key>", x)
        prefixes += re.findall(r"<CommonPrefixes><Prefix>([^<]*)</Prefix>", x)
        m = re.search(r"<NextContinuationToken>([^<]*)<", x)
        if not m:
            return keys, prefixes
        token = m.group(1)


def project_year(name):
    """Collection year from a project name, for 'newest wins' ordering (e.g. ..._2020_D20 -> 2020)."""
    years = [int(y) for y in re.findall(r"(?<!\d)(20[0-3]\d)(?!\d)", name)]
    tags = [2000 + int(t) for t in re.findall(r"_[A-D](\d\d)(?:_|$)", name)]
    return max(years + tags) if years + tags else 0


def tile_index(work, states):
    """{'13_x48y440': [[project, key], ...]} for the projects of the given state prefixes. Cached."""
    path = os.path.join(work, "tile_index_%s.json" % "_".join(states))
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < 30 * 86400:
        return json.load(open(path))
    _, projects = s3_list(ROOT, "/")
    index = {}
    for p in projects:
        name = p[len(ROOT):].strip("/")
        if not name.startswith(tuple(s + "_" for s in states)):
            continue
        keys, _ = s3_list(p + "TIFF/")
        for k in keys:
            if not k.endswith(".tif"):
                continue
            m = re.search(r"_x(\d+)y(\d+)_", k)
            if not m:
                continue
            z = re.search(r"USGS_1[Mm]_(\d+)_x", k)   # newer names carry the UTM zone
            zone = z.group(1) if z else "?"            # older ones do not: the zone is read from the file
            index.setdefault(f"{zone}_x{m.group(1)}y{m.group(2)}", []).append([name, k])
    json.dump(index, open(path, "w"))
    return index


def utm(lon, lat, zone):
    """WGS84 lon/lat to UTM easting/northing in the given zone (good to well under a metre)."""
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    phi, lam = math.radians(lat), math.radians(lon - (zone * 6 - 183))
    N = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    T, C, A = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2, lam * math.cos(phi)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    x = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000
    y = k0 * (M + N * math.tan(phi) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24
                                       + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720))
    return x, y


def tiles_for(bbox, index, pad_m=300):
    """Source tiles touching the bbox, oldest project first. Returns (zone, [(project, key)])."""
    w, s, e, n = bbox
    zone = int(((w + e) / 2 + 180) // 6) + 1
    hits = {}
    for z in (zone - 1, zone, zone + 1):       # a pack near a zone edge may need the neighbour's tiles
        pts = [utm(lon, lat, z) for lon in (w, (w + e) / 2, e) for lat in (s, (s + n) / 2, n)]
        x0, x1 = min(p[0] for p in pts) - pad_m, max(p[0] for p in pts) + pad_m
        y0, y1 = min(p[1] for p in pts) - pad_m, max(p[1] for p in pts) + pad_m
        if z != zone and not (x1 > 160000 and x0 < 840000):
            continue
        for tx in range(int(x0 // 10000), int(x1 // 10000) + 1):
            for ty in range(int(y0 // 10000) + 1, int(y1 // 10000) + 2):   # name = north edge
                for zname in (str(z), "?"):
                    for proj, key in index.get(f"{zname}_x{tx}y{ty}", []):
                        if zname == "?" and not unnamed_zone_ok(proj, key, z):
                            continue
                        hits[key] = proj
    out = sorted(((project_year(p), p, k) for k, p in hits.items()))
    return zone, [(p, k) for _, p, k in out]


_zone_cache = {}


def unnamed_zone_ok(proj, key, zone):
    """Older tile names have no UTM zone; read it from the file header (one small range request)."""
    m = re.search(r"UTM(\d\d)", proj)
    if m:
        return int(m.group(1)) == zone
    if proj not in _zone_cache:
        info = json.loads(run("gdalinfo", "-json", "/vsicurl/" + BUCKET + key))
        z = re.search(r"UTM zone (\d+)N", info["coordinateSystem"]["wkt"])
        _zone_cache[proj] = int(z.group(1)) if z else 0
    return _zone_cache[proj] == zone


def tile_rows(hs, zoom, d, quality, keep_partial):
    """Cut one zoom level into 256 px tiles. Full tiles are JPEG. Tiles at the edge of the pack are
    PNG with transparency at the lower zooms, so the overlay has no black border, and are left out
    at the higher zooms, where they would add a third to the file for a strip a few hundred metres wide."""
    import io
    from osgeo import gdal
    from PIL import Image
    gdal.UseExceptions()
    info = json.loads(run("gdalinfo", "-json", hs))
    (x0, y0), (x1, y1) = info["wgs84Extent"]["coordinates"][0][1], info["wgs84Extent"]["coordinates"][0][3]
    span = 2 * MERC / 2 ** zoom                                   # tile width in mercator metres
    tx0, tx1 = int((mx(min(x0, x1)) + MERC) // span), int((mx(max(x0, x1)) + MERC) // span)
    ty0, ty1 = int((MERC - my(max(y0, y1))) // span), int((MERC - my(min(y0, y1))) // span)
    lvl = os.path.join(d, f"z{zoom}.tif")
    run("gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-dstalpha",
        "-te", str(tx0 * span - MERC), str(MERC - (ty1 + 1) * span), str((tx1 + 1) * span - MERC), str(MERC - ty0 * span),
        "-ts", str((tx1 - tx0 + 1) * 256), str((ty1 - ty0 + 1) * 256), "-r", "bilinear" if zoom >= 17 else "average",
        "-multi", "-wo", "NUM_THREADS=ALL_CPUS", "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", "-co", "BIGTIFF=YES", hs, lvl)
    ds = gdal.Open(lvl)
    for ty in range(ty0, ty1 + 1):
        strip = ds.ReadAsArray(0, (ty - ty0) * 256, ds.RasterXSize, 256)      # [grey, alpha] x 256 x width
        for tx in range(tx0, tx1 + 1):
            g, al = (strip[i][:, (tx - tx0) * 256:(tx - tx0 + 1) * 256] for i in (0, 1))
            if not al.any():
                continue
            buf = io.BytesIO()
            if al.all():
                Image.fromarray(g, "L").save(buf, "JPEG", quality=quality)
            elif not keep_partial:
                continue
            else:
                Image.merge("LA", (Image.fromarray(g, "L"), Image.fromarray(al, "L"))).save(buf, "PNG", optimize=True)
            yield tx, ty, buf.getvalue()
    ds = None
    os.remove(lvl)


def mx(lon):
    return math.radians(lon) * 6378137.0


def my(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137.0


def to_sqlitedb(hs, out, zmin, zmax, d, quality):
    """OsmAnd .sqlitedb ('BigPlanet' numbering: z = 17 - zoom, rows counted from the north)."""
    if os.path.exists(out):
        os.remove(out)
    db = sqlite3.connect(out)
    db.execute("CREATE TABLE tiles (x int, y int, z int, s int, image blob, PRIMARY KEY (x,y,z,s))")
    db.execute("CREATE TABLE info (maxzoom Int, minzoom Int)")
    db.execute("CREATE TABLE android_metadata (locale TEXT)")
    db.execute("INSERT INTO android_metadata VALUES ('en_US')")
    n = 0
    for z in range(zmax, zmin - 1, -1):
        for tx, ty, img in tile_rows(hs, z, d, quality, z <= zmin + 2):
            db.execute("INSERT INTO tiles VALUES (?,?,?,0,?)", (tx, ty, 17 - z, img)); n += 1
        db.commit()
    db.execute("INSERT INTO info VALUES (?,?)", (17 - zmin, 17 - zmax))   # inverted, like z
    db.commit(); db.execute("VACUUM"); db.close()
    return n


def build(key, area, index, out_dir, work):
    t0 = time.time()
    w, s, e, n = area["bbox"]
    zmax, zmin = int(area.get("maxzoom", 17)), int(area.get("minzoom", 12))
    zone, tiles = tiles_for(area["bbox"], index)
    if not tiles:
        sys.exit(f"{key}: no 1 m DEM tiles found for {area['bbox']}")
    d = os.path.join(work, key); os.makedirs(d, exist_ok=True)
    srs = f"EPSG:{26900 + zone}"
    # 1. mosaic window in UTM at 1 m, newest project last so it wins; padded so shading has no edge
    pts = [utm(lon, lat, zone) for lon in (w, e) for lat in (s, n)]
    pad = 200
    te = [str(math.floor(min(p[0] for p in pts)) - pad), str(math.floor(min(p[1] for p in pts)) - pad),
          str(math.ceil(max(p[0] for p in pts)) + pad), str(math.ceil(max(p[1] for p in pts)) + pad)]
    dem = os.path.join(d, "dem.tif")
    run("gdalwarp", "-q", "-overwrite", "-t_srs", srs, "-te", *te, "-tr", "1", "1", "-r", "bilinear",
        "-multi", "-wo", "NUM_THREADS=ALL_CPUS", "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", "-co", "BIGTIFF=YES",
        *["/vsicurl/" + BUCKET + k for _, k in tiles], dem)
    # 2. shade. Multidirectional light shows ridges of every trend; z 1.5 lifts low scarps.
    hs = os.path.join(d, "hs.tif")
    run("gdaldem", "hillshade", "-q", "-multidirectional", "-z", str(area.get("exaggeration", 1.5)),
        "-compute_edges", "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", dem, hs)
    # 3. tiles for every zoom, straight from the UTM shading
    out = os.path.join(out_dir, f"GeOsm_relief_{key}.sqlitedb")
    ntiles = to_sqlitedb(hs, out, zmin, zmax, d, int(area.get("quality", 85)))
    z0, z1 = zmin, zmax
    for f in (dem, hs):
        os.remove(f)
    km2 = (mx(e) - mx(w)) * (my(n) - my(s)) * math.cos(math.radians((s + n) / 2)) ** 2 / 1e6
    rep = {"key": key, "title": area["title"], "bbox": area["bbox"], "km2": round(km2, 1), "zooms": [z0, z1],
           "tiles": ntiles, "bytes": os.path.getsize(out), "file": os.path.basename(out),
           "projects": sorted({p for p, _ in tiles}), "source_tiles": len(tiles), "seconds": round(time.time() - t0)}
    print(json.dumps(rep))
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--areas", default=os.path.join(HERE, "areas.json"))
    ap.add_argument("--only", help="comma-separated area keys")
    ap.add_argument("--work", default="work_relief")
    a = ap.parse_args()
    cfg = json.load(open(a.areas))
    os.makedirs(a.out, exist_ok=True); os.makedirs(a.work, exist_ok=True)
    index = tile_index(a.work, cfg.get("states", ["CO"]))
    keys = a.only.split(",") if a.only else list(cfg["areas"])
    rpath = os.path.join(a.out, "relief_report.json")
    report = {r["key"]: r for r in json.load(open(rpath))} if os.path.exists(rpath) else {}
    for k in keys:
        report[k] = build(k, cfg["areas"][k], index, a.out, a.work)
        json.dump(list(report.values()), open(rpath, "w"), indent=1)


if __name__ == "__main__":
    main()
