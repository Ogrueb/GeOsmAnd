#!/usr/bin/env python3
"""Drop reference points outside a region outline from a reference-points .osf,
and check the "Map unit here: ..." line of every kept point against a units GeoPackage.

  clip_osf.py IN.osf OUT.osf --outline colorado.geojson --units work/.../units.gpkg [--report r.txt]

Added 26 Nov 2026 when the Colorado maps were clipped to the state border:
points placed on neighbouring-state slivers would otherwise sit off the map.
Media files no kept point uses are dropped too.
"""
import argparse, json, os, re, sys, zipfile, html
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from outline import Outline

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--outline", required=True); ap.add_argument("--units")
ap.add_argument("--report")
a = ap.parse_args()
o = Outline(a.outline)
units = None
if a.units:
    from osgeo import ogr; ogr.UseExceptions()
    from shapely import wkb, STRtree, Point
    ds = ogr.Open(a.units); L = ds.GetLayerByName("units")
    G, N = [], []
    for f in L:
        G.append(wkb.loads(bytes(f.GetGeometryRef().ExportToWkb()))); N.append(f.GetField("name") or "")
    T = STRtree(G)
    def units(lon, lat):
        p = Point(lon, lat)
        return [N[i] for i in T.query(p, predicate="intersects")]
zin = zipfile.ZipFile(a.src)
rep, dropped, mism, renamed, kept = [], [], [], [], 0
def norm(t):
    t = re.sub(r"\([^()]*\)", "", t.lower())
    t = re.sub(r",? *(undivided|undifferentiated)", "", t)
    return " ".join(t.split())
gpx = {}
for n in zin.namelist():
    if n.endswith(".gpx"):
        s = zin.read(n).decode("utf-8")
        def keep(m):
            global kept
            w = m.group(0)
            lat, lon = float(re.search(r'lat="([^"]+)"', w).group(1)), float(re.search(r'lon="([^"]+)"', w).group(1))
            name = html.unescape(re.search(r"<name>(.*?)</name>", w, re.S).group(1))
            if not o.contains_xy(lon, lat):
                dropped.append(f"{os.path.basename(n)}: {name} ({lat}, {lon})"); return ""
            kept += 1
            mu = re.search(r"Map unit here: (.*?)(?: \([^()]*\))?\n", html.unescape(w))
            if units and mu:
                here = units(lon, lat)
                card = mu.group(1).strip()
                if not any(card.lower() == h.strip().lower() for h in here):
                    # same unit under another map's name (one name holds the other): keep the point
                    # and give the card the name on the map; otherwise the point was made for a
                    # unit the clipped map no longer has here, so drop it
                    near = [h for h in here if norm(card) in norm(h) or norm(h) in norm(card)]
                    if near:
                        renamed.append(f"{name} ({lat}, {lon}): {card!r} -> {near[0]!r}")
                        w = w.replace("Map unit here: " + html.escape(card, quote=False), "Map unit here: " + html.escape(near[0], quote=False), 1)
                        w = w.replace("Map unit here: " + card, "Map unit here: " + near[0], 1)
                    else:
                        kept -= 1
                        mism.append(f"{os.path.basename(n)}: {name} ({lat}, {lon}): made for {card!r}, map now has {here}")
                        return ""
            return w
        s2 = re.sub(r"\s*<wpt\b.*?</wpt>", lambda m: keep(m), s, flags=re.S)
        gpx[n] = s2
used = "".join(gpx.values())
items = json.loads(zin.read("items.json"))
keep_items = [i for i in items["items"] if i.get("subtype") != "attached_media" or os.path.basename(i["file"]) in used]
items["items"] = keep_items
with zipfile.ZipFile(a.dst + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
    for n in zin.namelist():
        if n in gpx:
            z.writestr(zin.getinfo(n), gpx[n])
        elif n == "items.json":
            z.writestr(zin.getinfo(n), json.dumps(items, indent=1))
        elif n.startswith("media/") and os.path.basename(n) not in used:
            continue
        else:
            z.writestr(zin.getinfo(n), zin.read(n))
os.replace(a.dst + ".tmp", a.dst)
out = [f"{os.path.basename(a.src)} -> {os.path.basename(a.dst)}: kept {kept} points, dropped {len(dropped)} outside the outline",
       *("  dropped: " + d for d in dropped),
       f"  dropped because the unit they were made for is no longer mapped there: {len(mism)}", *("  " + m for m in mism),
       f"  kept, 'Map unit here' renamed to the map's name for the same unit: {len(renamed)}", *("  " + m for m in renamed)]
print("\n".join(out))
if a.report:
    open(a.report, "a").write("\n".join(out) + "\n\n")
