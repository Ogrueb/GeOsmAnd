#!/usr/bin/env python3
"""Assemble the GeOsm Colorado release files (roadmap step 3).

  python3 build_release.py OUT_DIR [--tag colorado-v1] [--base-url URL] [--plugin-version 2]

  python3 build_release.py OUT_DIR --inputs BUILD_DIR [--style STYLE.render.xml]

BUILD_DIR is a finished, clipped and licence-checked build: Colorado_{geology,mines,strike_dip}_2.obf
(and Colorado_ages_2.obf with its ages_report.json when the build has the measured-ages add-on),
its ATTRIBUTION.md, and refpoints/geology_refpoints_default.osf (from refimages/build.sh, then
refimages/clip_osf.py). The style defaults to ../style/geology.render.xml. Writes:
  GeOsm_Colorado.osf                       thin plugin: style + icon + "GeOsm geology" download folder
  GeOsm_Colorado_geology.obf.zip           maps, each zip holding GeOsm_Colorado_<x>.obf
  GeOsm_Colorado_mines.obf.zip
  GeOsm_Colorado_strike_dip.obf.zip
  GeOsm_Colorado_ages.obf.zip              (when the build has it)
  GeOsm_Colorado_reference_images.osf      reference points, default variant (3 tracks + pictures)
  GeOsm_geology.render.xml                 the style on its own (iOS / manual fallback)
  ATTRIBUTION.md, INSTALL.md, SHA256SUMS.txt
--base-url defaults to the GitHub release download URL for --tag. A test plugin for a local server
can be made with --base-url http://10.0.2.2:8000 --plugin-only.
"""
import argparse, hashlib, json, os, shutil, zipfile, time, io
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = {}           # filled in main() from --inputs
LAYERS = ("geology", "mines", "strike_dip", "ages")
OPTIONAL = ("ages",)   # left out of the release when the build has no such file
TITLES = {"geology": "Colorado geology", "mines": "Colorado mines", "strike_dip": "Colorado strike and dip",
          "ages": "Colorado measured ages"}
DESCS = {
    "geology": "Rock units, faults and fault markers, fossils per formation. Required for the others to make sense.",
    "mines": "Add-on: USGS mine and prospect symbols and MRDS mineral sites.",
    "strike_dip": "Add-on: strike and dip measurements from USGS and National Park Service maps.",
    "ages": "Add-on: measured rock ages (USGS Geochron), with method and publication for each sample.",
}
STYLE_SRC = os.path.join(HERE, "..", "style", "geology.render.xml")
STYLE_NAME = "GeOsm_geology.render.xml"          # shown in OsmAnd as "GeOsm geology"
ATTR_EXTRA = os.path.join(HERE, "attribution_extra.md")
PLUGIN_ID = "geosm.colorado"


def strata(size, colours):
    """Strata cut by a fault: bands on a transparent background. White bands = tint-safe icon."""
    s = 4  # supersample
    W = size * s
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m, n = W * 0.08, len(colours)
    band, gap, off = (W - 2 * m) / (n + 0.6), W * 0.055, W * 0.11
    fx0, fx1 = W * 0.60, W * 0.40          # fault line top x -> bottom x
    for i, c in enumerate(colours):
        y0 = m + i * band
        y1 = y0 + band - gap
        # left block (up-thrown), right block shifted down by off
        for left in (True, False):
            dy = 0 if left else off
            a, b = y0 + dy, y1 + dy
            if b > W - m * 0.3:
                continue
            xa = fx0 + (fx1 - fx0) * (a / W)
            xb = fx0 + (fx1 - fx0) * (b / W)
            g = W * 0.025
            poly = ([(m, a), (xa - g, a), (xb - g, b), (m, b)] if left
                    else [(xa + g, a), (W - m, a), (W - m, b), (xb + g, b)])
            d.polygon(poly, fill=c)
    return im.resize((size, size), Image.LANCZOS)


def png_bytes(im):
    b = io.BytesIO(); im.save(b, "PNG", optimize=True); return b.getvalue()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def plugin(out, style_path, maps, base_url, version):
    items = [
        {"type": "PLUGIN", "pluginId": PLUGIN_ID, "version": version,
         "icon": {"": "@geosm_icon.png"}, "image": {"": "@geosm_image.png"},
         "name": {"": "GeOsm Colorado geology"},
         "description": {"": "Geologic map of Colorado for OsmAnd: rock units, faults, mines"
                              + (", strike-and-dip measurements and measured rock ages" if "ages" in SRC
                                 else " and strike-and-dip measurements")
                              + ", drawn with the \"GeOsm geology\" map style. "
                              "Download the layers under Maps & Resources > Extra maps > GeOsm geology. "
                              "Data: U.S. Geological Survey, National Park Service, Macrostrat (CC BY 4.0) "
                              "and the Paleobiology Database; see ATTRIBUTION.md on the release page."}},
        {"type": "RESOURCES", "pluginId": PLUGIN_ID, "file": "res"},
        {"type": "FILE", "pluginId": PLUGIN_ID, "subtype": "rendering_style", "file": "/rendering/" + STYLE_NAME},
    ]
    dl = []
    for key, zpath, obf_size in maps:
        n = os.path.basename(zpath)
        dl.append({"name": {"": TITLES[key]}, "filename": n, "type": "map",
                   "timestamp": int(os.path.getmtime(SRC[key])),
                   "containerSize": os.path.getsize(zpath), "contentSize": obf_size,
                   "downloadurl": base_url.rstrip("/") + "/" + n,
                   "firstsubname": {"": "GeOsm"}, "secondsubname": {"": ""},
                   "description": {"text": {"": DESCS[key]}}})
    items.append({"type": "DOWNLOADS", "pluginId": PLUGIN_ID, "items": [
        {"path": "geosm", "name": {"": "GeOsm geology"}, "icon": {"": "ic_world_globe_dark"},
         "header-color": "#7A4A1E",
         "description": {"text": {"": "Geology layers. Download the ones you want, then pick "
                                      "Configure map > Map style > GeOsm geology."}}},
        {"scope-id": "geosm-maps", "path": "geosm/colorado", "name": {"": "Colorado"},
         "icon": {"": "ic_world_globe_dark"}, "header-color": "#7A4A1E", "items": dl}]})
    items.append({"type": "SUGGESTED_DOWNLOADS", "pluginId": PLUGIN_ID, "items": [{"scope-id": "geosm-maps"}]})
    white = (255, 255, 255, 255)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("res/geosm_icon.png", png_bytes(strata(96, [white] * 3)))
        z.writestr("res/geosm_image.png", png_bytes(strata(256, [(0xC9, 0x7B, 0x3F, 255), (0xE8, 0xC1, 0x6A, 255),
                                                                 (0x8E, 0xA6, 0x5B, 255), (0x6B, 0x8F, 0xB8, 255)])))
        z.write(style_path, "rendering/" + STYLE_NAME)
        z.writestr("items.json", json.dumps({"version": 1, "items": items}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--inputs", required=True, help="clipped build dir (OBFs, ATTRIBUTION.md, refpoints/)")
    ap.add_argument("--style", default=STYLE_SRC)
    ap.add_argument("--tag", default="colorado-v1")
    ap.add_argument("--repo", default="Ogrueb/GeOsmAnd")
    ap.add_argument("--base-url")
    ap.add_argument("--plugin-version", type=int, default=2)
    ap.add_argument("--attr-extra", default=ATTR_EXTRA,
                    help="credits inserted before the source-map list (default attribution_extra.md, v1 numbers; v1.1 uses attribution_extra_v1.1.md)")
    ap.add_argument("--plugin-only", action="store_true", help="only write GeOsm_Colorado.osf (maps must exist in OUT)")
    ap.add_argument("--maps-from", help="dir holding the .obf.zip files (default OUT)")
    a = ap.parse_args()
    for key in LAYERS:
        p = os.path.join(a.inputs, f"Colorado_{key}_2.obf")
        if key in OPTIONAL and not os.path.exists(p):
            print(f"no {os.path.basename(p)} in the build; the {key} layer is left out")
            continue
        SRC[key] = p
    refpts_src = os.path.join(a.inputs, "refpoints", "geology_refpoints_default.osf")
    attr_src = os.path.join(a.inputs, "ATTRIBUTION.md")
    base = a.base_url or f"https://github.com/{a.repo}/releases/download/{a.tag}"
    os.makedirs(a.out, exist_ok=True)
    mdir = a.maps_from or a.out
    maps = []
    for key, src in SRC.items():
        inner = f"GeOsm_Colorado_{key}.obf"
        zp = os.path.join(mdir, inner + ".zip")
        if not a.plugin_only:
            t = time.localtime(os.path.getmtime(src))[:6]
            zi = zipfile.ZipInfo(inner, t); zi.compress_type = zipfile.ZIP_DEFLATED
            with zipfile.ZipFile(zp, "w", compresslevel=9) as z, open(src, "rb") as f, z.open(zi, "w", force_zip64=True) as w:
                shutil.copyfileobj(f, w, 1 << 20)
            print("zipped", zp, os.path.getsize(zp))
        maps.append((key, zp, os.path.getsize(src)))
    plugin(os.path.join(a.out, "GeOsm_Colorado.osf"), a.style, maps, base, a.plugin_version)
    print("plugin", base)
    if a.plugin_only:
        return
    shutil.copyfile(a.style, os.path.join(a.out, STYLE_NAME))
    # reference points with one icon per group (rc1 feedback), see recolor_refpoints.py
    import subprocess, sys
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "recolor_refpoints.py"),
                    refpts_src, os.path.join(a.out, "GeOsm_Colorado_reference_images.osf")], check=True)
    # attribution: the clipped build's file plus strike-and-dip and reference-picture credits
    attr = open(attr_src).read()
    extra = open(a.attr_extra).read().rstrip("\n")
    anchor = "\n\n## Source maps"
    assert anchor in attr
    if "ages" in SRC and "USGS Geochron" not in attr + extra:
        # a build made before the ages add-on existed: credit it from the add-on's report
        rp = os.path.join(a.inputs, "ages_report.json")
        ag = json.load(open(rp)) if os.path.exists(rp) else {}
        n = f", {ag['samples']:,} dated samples at {ag['points']:,} locations" if ag else ""
        extra += ("\n- **Measured ages (measured-ages add-on file)" + n + ":** Hillenbrand, I.W., Thomson, K.D., "
                  "Morgan, L.E., and others (2024, ver. 4.0 May 2025), USGS Geochron: A database of "
                  "geochronological and thermochronological dates and data, USGS data release, "
                  "https://doi.org/10.5066/P9RZNPIF (public domain). Each sample's card names the publication "
                  "its age comes from."
                  + (f" Rock units missing from a record are named from {ag['unit_fill_source']}."
                     if ag.get("unit_fill_source") else ""))
    attr = attr.replace(anchor, "\n" + extra + anchor, 1)
    open(os.path.join(a.out, "ATTRIBUTION.md"), "w").write(attr)
    names = sorted(f for f in os.listdir(a.out) if f not in ("SHA256SUMS.txt",) and not f.startswith("."))
    names = [f for f in names if os.path.isfile(os.path.join(a.out, f))]
    with open(os.path.join(a.out, "SHA256SUMS.txt"), "w") as f:
        for n in names:
            f.write(f"{sha(os.path.join(a.out, n))}  {n}\n")
    print("\n".join(names))


if __name__ == "__main__":
    main()
