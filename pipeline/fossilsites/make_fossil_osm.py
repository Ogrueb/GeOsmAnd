#!/usr/bin/env python3
"""fossil_sites.geojson + fossil_areas.geojson -> OSM XML for the fossil add-on OBF.

Layer pattern (geology-layers/README.md): area outlines are stored as closed
lines (area=no) so unit colours stay untouched; every site and every area has
a marker point tagged geological=outcrop, which OsmAnd indexes as a POI so a
tap opens the card with the description.

Usage: make_fossil_osm.py OUT_DIR_OF_PREPARE out.osm
"""
import json, sys
from xml.sax.saxutils import quoteattr

KEEP = ["geology", "geological", "name", "description", "website", "protected", "fossil:precision",
        "fossil:area", "fossil:groups", "fossil:genera", "fossil:collections", "geology:formation", "age",
        "ref:pbdb", "protection:agency"]


class OSM:
    def __init__(self):
        self.n = 0; self.nodes = []; self.ways = []

    def _tags(self, t):
        return "".join(f"<tag k={quoteattr(k)} v={quoteattr(str(v))}/>" for k, v in t.items() if v not in (None, ""))

    def node(self, lon, lat, tags=None):
        self.n += 1
        self.nodes.append(f'<node id="-{self.n}" lat="{lat:.7f}" lon="{lon:.7f}" version="1">{self._tags(tags or {})}</node>')
        return self.n

    def way(self, coords, tags):
        ids = [self.node(x, y) for x, y in coords]
        self.n += 1
        self.ways.append(f'<way id="-{self.n}" version="1">' + "".join(f'<nd ref="-{i}"/>' for i in ids)
                         + self._tags(tags) + "</way>")

    def write(self, path):
        open(path, "w", encoding="utf-8").write('<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6">\n'
                                                + "\n".join(self.nodes) + "\n" + "\n".join(self.ways) + "\n</osm>\n")


def main():
    d, out = sys.argv[1:]
    osm = OSM()
    # build trap: the first way in the file did not draw; a dummy goes first
    osm.way([(-109.2, 36.9), (-109.2, 36.9001)], {"geology": "fossil_area", "area": "no"})
    n_pts = n_ways = 0
    for f in json.load(open(f"{d}/fossil_sites.geojson"))["features"]:
        p = f["properties"]; x, y = f["geometry"]["coordinates"]
        t = {k: p.get(k) for k in KEEP}
        t["geological"] = "outcrop"
        osm.node(x, y, t); n_pts += 1
    for f in json.load(open(f"{d}/fossil_areas.geojson"))["features"]:
        p = f["properties"]; g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        t = {"geology": "fossil_area", "area": "no", "name": p.get("name"),
             "protected": p.get("protected"), "fossil:area": p.get("fossil:area")}
        for poly in polys:
            ring = poly[0]
            if len(ring) >= 4:
                osm.way(ring, t); n_ways += 1
    osm.write(out)
    print(f"{n_pts} points, {n_ways} outline rings -> {out}")


if __name__ == "__main__":
    main()
