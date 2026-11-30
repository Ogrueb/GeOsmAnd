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
  GeOsm_relief_<area>.sqlitedb             with --relief DIR: optional LiDAR relief packs, listed in the
                                           plugin's "LiDAR relief (optional)" download folder
--base-url defaults to the GitHub release download URL for --tag. A test plugin for a local server
can be made with --base-url http://10.0.2.2:8000 --plugin-only.
"""
import argparse, hashlib, json, os, shutil, sys, zipfile, time, io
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
    "strike_dip": "Add-on: strike and dip measurements (patchy coverage, public sources).",
    "ages": "Add-on: measured rock ages (USGS Geochron), with method and publication for each sample.",
}
STYLE_SRC = os.path.join(HERE, "..", "style", "geology.render.xml")
STYLE_NAME = "GeOsm_geology.render.xml"          # shown in OsmAnd as "GeOsm geology"
REFIMG_CATALOGUE = os.path.join(HERE, "..", "refimages", "sourced", "catalogue.csv")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import attribution_lib as al  # noqa: E402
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


def plugin(out, style_path, maps, base_url, version, relief=()):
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
         "icon": {"": "ic_world_globe_dark"}, "header-color": "#7A4A1E", "items": dl}]
        + ([{"scope-id": "geosm-relief", "path": "geosm/relief", "name": {"": "LiDAR relief (optional)"},
             "icon": {"": "ic_action_terrain"}, "header-color": "#7A4A1E",
             "description": {"text": {"": "Bare-earth relief from USGS 1 m LiDAR for a few areas. Switch on the "
                                          "Online maps plugin, then pick one under Configure map > "
                                          "Underlay map and adjust the transparency slider."}},
             "items": [{"name": {"": r["title"]}, "filename": r["file"], "type": "sqlite",
                        "timestamp": int(os.path.getmtime(r["path"])),
                        "containerSize": r["bytes"], "contentSize": r["bytes"],
                        "downloadurl": base_url.rstrip("/") + "/" + r["file"],
                        "firstsubname": {"": "GeOsm"}, "secondsubname": {"": ""},
                        "description": {"text": {"": r.get("why", "")}}} for r in relief]}] if relief else [])})
    items.append({"type": "SUGGESTED_DOWNLOADS", "pluginId": PLUGIN_ID, "items": [{"scope-id": "geosm-maps"}]})
    white = (255, 255, 255, 255)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("res/geosm_icon.png", png_bytes(strata(96, [white] * 3)))
        z.writestr("res/geosm_image.png", png_bytes(strata(256, [(0xC9, 0x7B, 0x3F, 255), (0xE8, 0xC1, 0x6A, 255),
                                                                 (0x8E, 0xA6, 0x5B, 255), (0x6B, 0x8F, 0xB8, 255)])))
        z.write(style_path, "rendering/" + STYLE_NAME)
        z.writestr("items.json", json.dumps({"version": 1, "items": items}, indent=1))


def release_attribution(attr, inputs, has_ages, catalogue, relief=None):
    """Add to a build's ATTRIBUTION.md what it lacks, generated from licences.json: the licences
    section, and the strike-and-dip, measured-ages and reference-picture credits (a clipped build
    can lose these, and older builds were made before they existed)."""
    lic = al.load()
    anchor = "\n\n## Source maps"
    assert anchor in attr
    rp = lambda n: os.path.join(inputs, n)
    sd = json.load(open(rp("strike_dip_report.json"))) if "Strike and dip (" not in attr and os.path.exists(rp("strike_dip_report.json")) else None
    ag = None
    if has_ages and "USGS Geochron" not in attr:
        ag = json.load(open(rp("ages_report.json"))) if os.path.exists(rp("ages_report.json")) else {}
    ri = catalogue if "Reference pictures" not in attr and os.path.exists(catalogue) else None
    extra, _ = al.other_data_lines(lic, set(), strike_dip=sd, ages=ag, refimages=ri, relief=relief or None)
    if extra:
        if "## Other data in this build" not in attr:
            extra = ["", "## Other data in this build", ""] + extra
        attr = attr.replace(anchor, "\n" + "\n".join(extra) + anchor, 1)
    if "## Licences\n" not in attr:
        first = attr.index("\n## ")
        attr = attr[:first] + "\n" + "\n".join(al.licences_section(lic)) + attr[first:]
    return attr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--inputs", required=True, help="clipped build dir (OBFs, ATTRIBUTION.md, refpoints/)")
    ap.add_argument("--style", default=STYLE_SRC)
    ap.add_argument("--tag", default="colorado-v1")
    ap.add_argument("--repo", default="Ogrueb/GeOsmAnd")
    ap.add_argument("--base-url")
    ap.add_argument("--plugin-version", type=int, default=2)
    ap.add_argument("--plugin-only", action="store_true", help="only write GeOsm_Colorado.osf (maps must exist in OUT)")
    ap.add_argument("--refimages-catalogue", default=REFIMG_CATALOGUE,
                    help="reference-picture catalogue for the picture credits (default refimages/sourced/catalogue.csv)")
    ap.add_argument("--maps-from", help="dir holding the .obf.zip files (default OUT)")
    ap.add_argument("--relief", help="dir of LiDAR relief packs from ../relief/build_relief.py (optional)")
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
    relief = []
    if a.relief:
        why = {k: v.get("why", "") for k, v in json.load(open(os.path.join(HERE, "..", "relief", "areas.json")))["areas"].items()}
        for r in json.load(open(os.path.join(a.relief, "relief_report.json"))):
            r = dict(r, path=os.path.join(a.relief, r["file"]), why=why.get(r["key"], ""))
            if not a.plugin_only:
                shutil.copyfile(r["path"], os.path.join(a.out, r["file"]))
            relief.append(r)
    plugin(os.path.join(a.out, "GeOsm_Colorado.osf"), a.style, maps, base, a.plugin_version, relief)
    print("plugin", base)
    if a.plugin_only:
        return
    shutil.copyfile(a.style, os.path.join(a.out, STYLE_NAME))
    # reference points with one icon per group (rc1 feedback), see recolor_refpoints.py
    import subprocess
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "recolor_refpoints.py"),
                    refpts_src, os.path.join(a.out, "GeOsm_Colorado_reference_images.osf")], check=True)
    # attribution: the clipped build's file, completed from licences.json (scripts/attribution_lib.py)
    # with any credit it lacks: the licences section, strike and dip, measured ages, reference pictures
    attr = release_attribution(open(attr_src).read(), a.inputs, "ages" in SRC, a.refimages_catalogue, relief)
    open(os.path.join(a.out, "ATTRIBUTION.md"), "w").write(attr)
    # install notes are kept in the repo next to this script (INSTALL.md); update them per release
    shutil.copyfile(os.path.join(HERE, "INSTALL.md"), os.path.join(a.out, "INSTALL.md"))
    names = sorted(f for f in os.listdir(a.out) if f not in ("SHA256SUMS.txt",) and not f.startswith("."))
    names = [f for f in names if os.path.isfile(os.path.join(a.out, f))]
    with open(os.path.join(a.out, "SHA256SUMS.txt"), "w") as f:
        for n in names:
            f.write(f"{sha(os.path.join(a.out, n))}  {n}\n")
    print("\n".join(names))


if __name__ == "__main__":
    main()
