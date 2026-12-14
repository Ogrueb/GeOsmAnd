#!/usr/bin/env python3
"""Write ATTRIBUTION.md for a build: Macrostrat plus every source map that
contributed polygons, with the number of units each supplied.

Usage: 08_attribution.py work/<name>/sources_kept.json out/<name>/ATTRIBUTION.md [--qfaults] [--fossils] [--strat] [--mines] [--mineral-belt]
       [--strike-dip out/<name>/strike_dip_report.json] [--ages out/<name>/ages_report.json]
       [--fossil-sites out/<name>/fossil_sites_report.json] [--refimages catalogue.csv]
The flags add the credit for each optional layer that went into the build.
Each source map gets its licence status from ../licences.json; a source_id that
file doesn't list is reported as "not yet checked". Every other dataset's citation,
link and licence also comes from licences.json (attribution_lib.py); a dataset
with no entry there stops the script. A "Licence status" section at
the end lists everything that isn't clear for public redistribution.
"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import attribution_lib as al

LIC = al.load() if os.path.exists(al.LIC_PATH) else {"source_maps": {}, "other_data": {}}
maplic = lambda sid: al.maplic(LIC, sid)
clean = al.clean
flagged = []   # (label, licence entry, units/measurements)

FLAGS = {f for f in sys.argv[3:] if f.startswith("--")}
arg = lambda f: sys.argv[sys.argv.index(f) + 1] if f in FLAGS else None

used = json.load(open(sys.argv[1]))
rows = sorted((u for u in used if u.get("kept_in_region")), key=lambda u: -u["kept_in_region"])
mac = al.other(LIC, "macrostrat")
L = ["# Attribution", "",
     f"Geologic map data from **Macrostrat** ({mac['doc_url']}), licensed "
     f"[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Cite as: {al.cite(LIC, 'macrostrat')}.", "",
     "Macrostrat harmonises the published maps below. Polygons were cut where maps overlap "
     "(larger scale first, then newest), clipped to the region, and converted for OsmAnd; "
     "unit names and descriptions are as published.", ""]
L += al.licences_section(LIC)
L += [f"## Source maps ({len(rows)}; units supplied in this file)", ""]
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
extra, more = al.other_data_lines(
    LIC, {f[2:] for f in FLAGS},
    strike_dip=json.load(open(arg("--strike-dip"))) if arg("--strike-dip") else None,
    ages=json.load(open(arg("--ages"))) if arg("--ages") else None,
    fossil_sites=json.load(open(arg("--fossil-sites"))) if arg("--fossil-sites") else None,
    refimages=arg("--refimages"))
flagged += more
if extra:
    i = L.index(next(x for x in L if x.startswith("## Source maps")))
    L[i:i] = ["## Other data in this build", ""] + extra + [""]
L += ["", "## Licence status", "",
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
