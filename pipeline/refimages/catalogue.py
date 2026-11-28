#!/usr/bin/env python3
"""Write the image catalogue: one CSV row per image file.

  catalogue.py OUT.csv --tier1 tier1.json [--sourced catalogue_pilot.csv --sourced-dir images/] [--state-tag co]

Tier 1 rows come from draw.py (tier1.json); sourced rows (tiers 2 and 3) come
from the sourced-images CSV (catalogue_sourced.csv), whose columns this catalogue keeps. Added here:
short_name (the waypoint name for site, line and area points), tier, kind,
line_ends (lat,lon;lat,lon for line anchors, parsed from position_note), bytes.

Subject keys (pipe-separated, "type:value"):
  formation:<name>   a formation wherever it is mapped (matched on the unit's strat_name)
  column:<id>        a Macrostrat column; its subject is every formation of that column
  quad:<cell>        a 7.5-minute cell (stereonets)
  qfault:<id>        a USGS Qfaults fault (all its sections)
  mrds:<id>          a mine (MRDS dep_id); a district image lists all its mines
  source-map:<name>, section:<name>, unit:<name>   descriptive, not matched
"""
import argparse, csv, json, os, re

FIELDS = ["file", "short_name", "tier", "kind", "anchor_type", "subject_keys", "lat", "lon", "view_dir",
          "position_note", "line_ends", "caption", "author", "title", "year", "source_url", "upstream_url",
          "licence", "licence_url", "modified", "credit", "checked_by", "checked_date", "bytes"]

SHORT = {  # sourced pilot rows: names for the waypoints they create
    "geology_co_ref06_dinoridge_tracks.jpg": "Dinosaur Ridge track site",
    "geology_co_ref07_redrocks_unconformity.jpg": "Red Rocks: the Great Unconformity",
    "geology_co_ref08_flatirons.jpg": "The Flatirons",
    "geology_co_ref09_tablemountain.jpg": "North and South Table Mountain",
    "geology_co_ref10_eldorado.jpg": "Eldorado Canyon",
    "geology_co_ref11_section_FF.png": "Cross-section F-F' (Fort Collins sheet)",
    "geology_co_ref12_section_GG.png": "Cross-section G-G' (Fort Collins sheet)",
    "geology_co_ref13_denverwest_correlation.png": "Denver West map explanation",
    "geology_co_ref14_denverwest_mapunits.png": "Denver West map explanation",
}
KIND = {"site": "classic locality", "line": "cross-section", "area": "map explanation", "subject": "formation in outcrop"}


def credit(r):
    who = r.get("author") or ""
    lic = r.get("licence") or ""
    via = "Wikimedia Commons" if "wikimedia" in (r.get("source_url") or "") else \
          "USGS" if "usgs" in (r.get("source_url") or "") else ""
    s = f"{who}" + (f", {r.get('year')}" if r.get("year") else "")
    return f"{s}, {lic}" + (f", via {via}" if via else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--tier1", required=True)
    ap.add_argument("--sourced"); ap.add_argument("--sourced-dir")
    ap.add_argument("--photo-px", type=int, default=1024, help="the long side make_osf.py resizes photos to (noted in 'modified')")
    a = ap.parse_args()
    rows = []
    for t in json.load(open(a.tier1)):
        rows.append(dict(file=t["file"], short_name=t["title"] if t["anchor"] != "subject" else "", tier=1, kind=t["kind"],
                         anchor_type=t["anchor"], subject_keys=t["keys"], lat=t.get("lat", ""), lon=t.get("lon", ""),
                         view_dir="", position_note=("centre of the measurements in the cell " +
                                                     "W,S,E,N " + ",".join(f"{v:g}" for v in t["quad_bbox"])) if t.get("quad_bbox") else "",
                         line_ends="", caption=t["caption"], author=t["author"], title=t["title"], year=t["year"],
                         source_url=t.get("url", ""), upstream_url="", licence=t["licence"], licence_url=t["licence_url"],
                         modified=t["changed"], credit=t["credit"], checked_by="build (drawn from data; data licences per source)",
                         checked_date="2026-11-25", bytes=t["bytes"]))
    n1 = len(rows)
    if a.sourced:
        for r in csv.DictReader(open(a.sourced, encoding="utf-8")):
            r = {k: (v or "").strip() for k, v in r.items()}
            ends = ""
            if r["anchor_type"] == "line":
                m = re.findall(r"(-?\d+\.\d+),\s*(-?\d+\.\d+)", r["position_note"])
                ends = ";".join(f"{la},{lo}" for la, lo in m[:2])
            tier = 2 if r["anchor_type"] in ("line", "area") else 3
            path = os.path.join(a.sourced_dir, r["file"]) if a.sourced_dir else ""
            if r["file"].lower().endswith(".jpg"):
                r["modified"] += f"; the bundle resizes it again to {a.photo_px} px long side (JPEG q75), resizing only"
            rows.append(dict(r, short_name=SHORT.get(r["file"], ""), tier=tier, kind=KIND.get(r["anchor_type"], ""),
                             line_ends=ends, credit=credit(r),
                             bytes=os.path.getsize(path) if path and os.path.exists(path) else ""))
    for r in rows:
        if not r.get("licence"):
            raise SystemExit(f"{r['file']}: no licence; no image ships with this empty")
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} rows ({n1} tier 1, {len(rows) - n1} sourced) -> {a.out}")


if __name__ == "__main__":
    main()
