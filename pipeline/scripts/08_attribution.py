#!/usr/bin/env python3
"""Write ATTRIBUTION.md for a build: Macrostrat plus every source map that
contributed polygons, with the number of units each supplied.

Usage: 08_attribution.py work/<name>/sources_kept.json out/<name>/ATTRIBUTION.md [--qfaults] [--fossils] [--strat] [--mines]
       [--strike-dip out/<name>/strike_dip_report.json] [--ages out/<name>/ages_report.json]
       [--refimages catalogue.csv]
The flags add the credit for each optional layer that went into the build.
Each source map gets its licence status from ../licences.json; a source_id that
file doesn't list is reported as "not yet checked". A "Licence status" section at
the end lists everything that isn't clear for public redistribution.
"""
import json, sys, datetime, os, csv

LIC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "licences.json")
LIC = json.load(open(LIC_PATH)) if os.path.exists(LIC_PATH) else {"source_maps": {}, "other_data": {}}
UNCHECKED = {"licence": "not yet checked", "status": "unchecked", "basis": "Not in licences.json; check before release."}
def maplic(sid):
    return LIC["source_maps"].get(str(sid), UNCHECKED)
flagged = []   # (label, licence entry, units/measurements)

FLAGS = {f for f in sys.argv[3:] if f.startswith("--")}

used = json.load(open(sys.argv[1]))
rows = sorted((u for u in used if u.get("kept_in_region")), key=lambda u: -u["kept_in_region"])
clean = lambda s: " ".join(str(s or "").split())
L = ["# Attribution", "",
     "Geologic map data from **Macrostrat** (https://macrostrat.org), licensed "
     "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Cite as: Peters, S.E. et al. "
     "Macrostrat: a platform for geological data integration and deep-time research. "
     f"https://macrostrat.org, accessed on {datetime.date.today().isoformat()}.", "",
     "Macrostrat harmonises the published maps below. Polygons were cut where maps overlap "
     "(larger scale first, then newest), clipped to the region, and converted for OsmAnd; "
     "unit names and descriptions are as published.", "",
     f"## Source maps ({len(rows)}; units supplied in this file)", ""]
for u in rows:
    who = clean(u.get("authors"))
    title = clean(u.get("ref_title"))
    pub = clean(u.get("ref_source"))
    ref = ". ".join(x.rstrip(". ") for x in [f"{who} ({u.get('ref_year')})" if who else "", title, pub] if x)
    doi = clean(u.get("isbn_doi"))
    lic = maplic(u["source_id"])
    if lic["status"] != "clear":
        flagged.append(((f"{who} ({u.get('ref_year')}), {title}" if who else title.rstrip(". ")) + f" (source_id {u['source_id']})", lic, f"{u['kept_in_region']:,} units"))
    L.append(f"- {ref}. Scale: {u.get('scale')}. {clean(u.get('url'))}"
             + (f" {doi}" if doi else "") + f" ({u['kept_in_region']:,} units; Macrostrat source_id {u['source_id']})"
             + f" Licence: {lic['licence']}" + ("" if lic["status"] == "clear" else f" (**{lic['status']}**)") + ".")
extra = []
if "--qfaults" in FLAGS:
    extra.append("- **Quaternary fault ages, slip rates and some fault traces:** U.S. Geological Survey and "
                 "state geological surveys, Quaternary fault and fold database for the United States (public "
                 f"domain), accessed {datetime.date.today().isoformat()}, from "
                 "https://www.usgs.gov/programs/earthquake-hazards/faults.")
if "--fossils" in FLAGS:
    extra.append("- **Fossil summaries per formation:** Paleobiology Database (https://paleobiodb.org), CC0. "
                 "Summarised by formation across the region; no collection sites are included.")
if "--strat" in FLAGS:
    extra.append("- **Stratigraphic order on unit cards (unit above, unit below, thickness):** Macrostrat "
                 "regional stratigraphic columns (https://macrostrat.org), CC BY 4.0, accessed "
                 f"{datetime.date.today().isoformat()}. Regional summaries matched to map units by "
                 "formation name, not measured at the outcrop.")
if "--mines" in FLAGS:
    extra.append("- **Mine features (mines add-on file):** Horton, J.D., and San Juan, C.A. (2016, rev. 2023), "
                 "Prospect- and mine-related features from U.S. Geological Survey 7.5- and 15-minute "
                 "topographic quadrangle maps of the United States, ver. 10.0, USGS data release, "
                 "https://doi.org/10.5066/F78W3CHG (public domain).")
    extra.append("- **Mineral sites (mines add-on file):** Mason, G.T., and Arndt, R.E. (1996), Mineral "
                 "Resources Data System (MRDS), USGS Data Series 20, https://mrdata.usgs.gov/mrds/ (public domain).")
if "--strike-dip" in FLAGS:
    sd = json.load(open(sys.argv[sys.argv.index("--strike-dip") + 1]))
    extra.append(f"- **Strike and dip (strike-and-dip add-on file), {sd['measurements']:,} measurements:**")
    for src in sd.get("sources", []):
        n = sum(v for k, v in sd["by_source"].get(src["label"], {}).items()
                if k not in ("skipped", "duplicate of an earlier source"))
        if src.get("source_id"):
            lic = maplic(src["source_id"])
            if lic["status"] != "clear":
                flagged.append((f"Strike and dip from {clean(src.get('title'))} (source_id {src['source_id']})", lic, f"{n:,} measurements"))
            extra.append(f"  - {clean(src.get('title'))} ({src['label'].replace(', via Macrostrat (CC BY 4.0)', '')}; Macrostrat source_id {src['source_id']}). "
                         f"{clean(src.get('url'))} ({n:,} measurements; Macrostrat map points, CC BY 4.0; original: {lic['licence']})")
        elif src.get("citation"):
            extra.append(f"  - {clean(src['citation'])} ({n:,} measurements; {clean(src.get('licence') or 'licence not given')})")
        else:
            extra.append("  - Horton, J.D., and Caine, J.S. (2019), Structural geologic orientation data for "
                         "primarily Proterozoic aged rocks, eastern-central Rocky Mountain Front Range, Colorado, "
                         f"USGS data release, https://doi.org/10.5066/P96RZ6H8 (public domain; {n:,} measurements)")
if "--ages" in FLAGS:
    ag = json.load(open(sys.argv[sys.argv.index("--ages") + 1]))
    extra.append(f"- **Measured ages (measured-ages add-on file), {ag['samples']:,} dated samples at {ag['points']:,} "
                 "locations:** Hillenbrand, I.W., Thomson, K.D., Morgan, L.E., and others (2024, ver. 4.0 May 2025), "
                 "USGS Geochron: A database of geochronological and thermochronological dates and data, USGS data "
                 "release, https://doi.org/10.5066/P9RZNPIF (public domain). Each sample's card names the "
                 f"publication its age comes from ({ag.get('references', 0):,} publications)."
                 + (f" Rock units missing from a record are named from {ag['unit_fill_source']}." if ag.get("unit_fill_source") else ""))
if "--refimages" in FLAGS:
    rows_i = [r for r in csv.DictReader(open(sys.argv[sys.argv.index("--refimages") + 1])) if r.get("tier") != "1"]
    extra.append(f"- **Reference pictures (reference-points .osf), {len(rows_i)} sourced images** "
                 "(the generated drawings are the project's own, CC BY 4.0, from Macrostrat and USGS data):")
    for r in rows_i:
        extra.append(f"  - {clean(r['title'])}: {clean(r['author'])}, {clean(r['licence'])}, {clean(r['source_url'])}. {clean(r['modified'])}.")
        if not r.get("licence"):
            flagged.append((r["file"], UNCHECKED, "1 image"))
if extra:
    i = L.index(next(x for x in L if x.startswith("## Source maps")))
    L[i:i] = ["## Other data in this build", ""] + extra + [""]
L += ["## Licence status", "",
      f"Checked {LIC.get('checked', '(no licences.json)')}; details and reasons per source in the pipeline's `licences.json`. "
      "USGS and NPS maps and datasets are U.S. federal works in the public domain; Macrostrat's compilation is CC BY 4.0; "
      "the Paleobiology Database is CC0.", ""]
likely = [f for f in flagged if f[1]["status"] == "likely clear"]
unclear = [f for f in flagged if f[1]["status"] != "likely clear"]
if unclear:
    L.append(f"**Not clear for public redistribution ({len(unclear)}):** no licence was found that lets us "
             "redistribute a modified copy. Each needs the publisher's permission, or removal, before a public release.")
    L.append("")
    for label, lic, n in unclear:
        L.append(f"- {label}: {lic['licence']}, **{lic['status']}**, {n}. {lic['basis']}")
    L.append("")
if likely:
    L.append(f"**Likely clear ({len(likely)}):** public domain content with a gap in the paper trail.")
    L.append("")
    for label, lic, n in likely:
        L.append(f"- {label}: {lic['licence']}, {n}. {lic['basis']}")
if not flagged:
    L.append("Every source in this file is public domain or openly licensed; credit as above.")
open(sys.argv[2], "w").write("\n".join(L) + "\n")
print(f"wrote {sys.argv[2]}: {len(rows)} sources", file=sys.stderr)
