#!/usr/bin/env python3
"""Bundle placement output into one OsmAnd .osf: the GPX file(s) and every image they use.

  make_osf.py PLACE_DIR OUT.osf --catalogue catalogue.csv --media DIR [--media DIR ...]
              [--photo-px 1024 --photo-quality 75] [--track-name geology_co_reference]

Photos (JPEG) are resized so the long side is at most --photo-px and re-encoded:
resizing only, as the licence rule allows (no crops, marks or composites).
Drawings (PNG) go in as drawn. Images land in OsmAnd's media/ folder
(osmand://media/<file>), the GPX in tracks/. Importing a later bundle with
the same file names overwrites the earlier files, so a re-import updates.
"""
import argparse, csv, glob, hashlib, io, json, os, zipfile
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("place_dir"); ap.add_argument("out")
    ap.add_argument("--catalogue", required=True); ap.add_argument("--media", action="append", required=True)
    ap.add_argument("--photo-px", type=int, default=1024); ap.add_argument("--photo-quality", type=int, default=75)
    a = ap.parse_args()
    rep = json.load(open(os.path.join(a.place_dir, "placement_report.json")))
    used = rep["files_used_list"]
    find = {}
    for d in a.media:
        for p in glob.glob(os.path.join(d, "*")):
            find.setdefault(os.path.basename(p), p)
    items, sizes = [], {}
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for g in rep["gpx"]:
            z.write(os.path.join(a.place_dir, g["file"]), "tracks/" + g["file"])
            items.append({"type": "FILE", "file": "/tracks/" + g["file"], "subtype": "gpx"})
        for f in used:
            src = find[f]
            if f.lower().endswith((".jpg", ".jpeg")):
                im = Image.open(src); im.load()
                if max(im.size) > a.photo_px:
                    s = a.photo_px / max(im.size)
                    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
                b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=a.photo_quality, optimize=True, progressive=True)
                data = b.getvalue()
                z.writestr("media/" + f, data, compress_type=zipfile.ZIP_STORED)
            else:
                data = open(src, "rb").read()
                z.writestr("media/" + f, data, compress_type=zipfile.ZIP_STORED)
            sizes[f] = len(data)
            items.append({"type": "FILE", "file": "/media/" + f, "subtype": "attached_media"})
        z.writestr("items.json", json.dumps({"osmand_settings_version": 1, "items": items}, indent=1))
    h = hashlib.sha256(open(a.out, "rb").read()).hexdigest()
    info = dict(osf=os.path.basename(a.out), bytes=os.path.getsize(a.out), sha256=h, gpx=rep["gpx"], images=len(used),
                image_bytes=sum(sizes.values()),
                photo_bytes=sum(v for k, v in sizes.items() if k.endswith(".jpg")),
                drawing_bytes=sum(v for k, v in sizes.items() if k.endswith(".png")), sizes=sizes)
    json.dump(info, open(os.path.splitext(a.out)[0] + ".json", "w"), indent=1)
    print(f"{a.out}: {info['bytes']/1e6:.2f} MB, {len(used)} images ({info['photo_bytes']/1e6:.2f} MB photos, "
          f"{info['drawing_bytes']/1e6:.2f} MB drawings), sha256 {h[:16]}")


if __name__ == "__main__":
    main()
