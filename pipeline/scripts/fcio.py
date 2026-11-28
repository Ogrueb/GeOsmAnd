"""Stream GeoJSON FeatureCollections one feature at a time.

The intermediate files (merged.geojson, enriched.geojson, lines.geojson) are
written with one feature per line, so the next step can read them feature by
feature instead of loading the whole state (Utah's 800 MB file took 5.6 GB as
Python objects). The files stay ordinary GeoJSON: GDAL and json.load read them
as before. iter_features() also reads any other GeoJSON, by loading it whole.
"""
import json

MARK = '"fcio": 1'


def write_features(path, features, **extra):
    """Write an iterable of features; returns the number written."""
    head = {"type": "FeatureCollection", **extra}
    n = 0
    with open(path, "w", encoding="utf-8") as w:
        w.write(json.dumps(head)[:-1] + ", " + MARK + ', "features": [\n')
        for f in features:
            if n:
                w.write(",\n")
            w.write(json.dumps(f, separators=(",", ":")))
            n += 1
        w.write("\n]}\n")
    return n


def iter_features(path):
    with open(path, encoding="utf-8") as r:
        first = r.readline()
        if MARK not in first:
            r.seek(0)
            yield from json.load(r)["features"]
            return
        for line in r:
            line = line.rstrip("\n").rstrip(",")
            if line and line != "]}":
                yield json.loads(line)


class FeatureWriter:
    """write_features() for code that produces features in several places."""

    def __init__(self, path, **extra):
        self.w = open(path, "w", encoding="utf-8")
        head = {"type": "FeatureCollection", **extra}
        self.w.write(json.dumps(head)[:-1] + ", " + MARK + ', "features": [\n')
        self.n = 0

    def add(self, f):
        if self.n:
            self.w.write(",\n")
        self.w.write(json.dumps(f, separators=(",", ":")))
        self.n += 1

    def close(self):
        self.w.write("\n]}\n")
        self.w.close()
