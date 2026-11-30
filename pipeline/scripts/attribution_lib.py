"""Credits for ATTRIBUTION.md, generated from ../licences.json.

Every dataset's citation, link and licence lives in licences.json beside its licence check, so
08_attribution.py (per build) and release/build_release.py (per release) write the same text and a
new source can't ship without an entry. Missing entries stop the build (MissingLicence).
"""
import csv, datetime, json, os

LIC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "licences.json")
# keep in step with refimages/make_osf.py --photo-px / --photo-quality defaults
BUNDLE_PHOTO_NOTE = "the bundle resizes it again to 1024 px long side (JPEG q75), resizing only"
UNCHECKED = {"licence": "not yet checked", "status": "unchecked", "basis": "Not in licences.json; check before release."}


class MissingLicence(SystemExit):
    pass


def load(path=LIC_PATH):
    return json.load(open(path))


def clean(s):
    return " ".join(str(s or "").split())


def today():
    return datetime.date.today().isoformat()


def other(lic, key):
    """licences.json other_data entry with a citation, or stop: a dataset can't be credited without one."""
    e = lic.get("other_data", {}).get(key)
    if not e or not e.get("cite") or not e.get("licence"):
        raise MissingLicence(f"licences.json: other_data['{key}'] needs 'licence' and 'cite' before it can be credited")
    return e


def cite(lic, key, accessed=None):
    return other(lic, key)["cite"].format(accessed=accessed or today()).rstrip(".")


def maplic(lic, sid):
    return lic.get("source_maps", {}).get(str(sid), UNCHECKED)


def licences_section(lic):
    """Code, data and tools: what each licence covers, at the top of ATTRIBUTION.md."""
    code = lic.get("code")
    if not code:
        raise MissingLicence("licences.json: 'code' entry missing")
    L = ["## Licences", "",
         f"- **GeOsm code** ({clean(code['what'])}): {code['licence']}, {code['doc_url']}. "
         "Modified versions that are redistributed must ship their source under the same licence.",
         "- **Map data and pictures** keep their own licences, given with each credit below. "
         "The GPL notice covers the code only and does not relicense them.",
         "- **Tools used to build the maps** are not bundled in the release files and keep their own licences:"]
    for k, t in lic.get("tools", {}).items():
        if k.startswith("_"):
            continue
        L.append(f"  - {t['name']} ({t['use']}): {t['licence']}, {t['doc_url']}")
    return L + [""]


def other_data_lines(lic, flags, strike_dip=None, ages=None, refimages=None, accessed=None, relief=None):
    """'Other data in this build' lines plus the entries that aren't clear, as
    (lines, flagged). flags: names among qfaults, fossils, strat, mines. strike_dip / ages: the
    add-ons' report dicts; refimages: path to the reference-picture catalogue.csv; relief: the
    LiDAR relief packs' relief_report.json list."""
    a = accessed or today()
    out, flagged = [], []
    if "qfaults" in flags:
        e = other(lic, "qfaults")
        out.append(f"- **Quaternary fault ages, slip rates and some fault traces:** {cite(lic, 'qfaults', a)}. Licence: {e['licence']}.")
    if "fossils" in flags:
        e = other(lic, "pbdb")
        out.append(f"- **Fossil summaries per formation:** {cite(lic, 'pbdb', a)}, {e['licence']}. "
                   "Summarised by formation across the region; no collection sites are included.")
    if "strat" in flags:
        e = other(lic, "macrostrat_columns")
        out.append("- **Stratigraphic order on unit cards (unit above, unit below, thickness):** "
                   f"{cite(lic, 'macrostrat_columns', a)}, {e['licence']}. Regional summaries matched to map "
                   "units by formation name, not measured at the outcrop.")
    if "mines" in flags:
        out.append(f"- **Mine features (mines add-on file):** {cite(lic, 'usmin', a)}. Licence: {other(lic, 'usmin')['licence']}.")
        out.append(f"- **Mineral sites (mines add-on file):** {cite(lic, 'mrds', a)}. Licence: {other(lic, 'mrds')['licence']}.")
    if strike_dip is not None:
        sd = strike_dip
        out.append(f"- **Strike and dip (strike-and-dip add-on file), {sd['measurements']:,} measurements:**")
        for src in sd.get("sources", []):
            n = sum(v for k, v in sd["by_source"].get(src["label"], {}).items()
                    if k not in ("skipped", "duplicate of an earlier source"))
            if src.get("source_id"):
                ml = maplic(lic, src["source_id"])
                pts = other(lic, "macrostrat_points")
                if ml["status"] != "clear":
                    flagged.append((f"Strike and dip from {clean(src.get('title'))} (source_id {src['source_id']})", ml, f"{n:,} measurements"))
                out.append(f"  - {clean(src.get('title'))} ({src['label'].replace(', via Macrostrat (CC BY 4.0)', '')}; "
                           f"Macrostrat source_id {src['source_id']}). {clean(src.get('url'))} ({n:,} measurements; "
                           f"Macrostrat map points, {pts['licence'].split(' (')[0].split(';')[0]}; original: {ml['licence']})")
            elif src.get("citation"):
                out.append(f"  - {clean(src['citation'])} ({n:,} measurements; {clean(src.get('licence') or 'licence not given')})")
            else:
                e = other(lic, "horton_caine_2019")
                out.append(f"  - {cite(lic, 'horton_caine_2019', a)} ({n:,} measurements; licence: {e['licence']})")
    if ages is not None:
        ag, e = ages, other(lic, "geochron")
        n = f", {ag['samples']:,} dated samples at {ag['points']:,} locations" if ag.get("samples") else ""
        refs = f" ({ag['references']:,} publications)" if ag.get("references") else ""
        out.append(f"- **Measured ages (measured-ages add-on file){n}:** {cite(lic, 'geochron', a)}. Licence: {e['licence']}. "
                   f"Each sample's card names the publication its age comes from{refs}."
                   + (f" Rock units missing from a record are named from {ag['unit_fill_source']}." if ag.get("unit_fill_source") else ""))
    if refimages:
        rows = [r for r in csv.DictReader(open(refimages)) if r.get("tier") != "1"]
        pd = other(lic, "project_drawings")
        out.append(f"- **Reference pictures (reference-points .osf), {len(rows)} sourced images** "
                   f"(the generated drawings are the project's own, {pd['licence'].split(' (')[0]}, from Macrostrat and USGS data):")
        for r in rows:
            mod = clean(r['modified']).rstrip(".")
            if r["file"].lower().endswith((".jpg", ".jpeg")):   # refimages/make_osf.py re-encodes photos
                mod += "; " + BUNDLE_PHOTO_NOTE
            out.append(f"  - {clean(r['title'])}: {clean(r['author'])}, {clean(r['licence'])}, {clean(r['source_url'])}. {mod}.")
            if not r.get("licence"):
                flagged.append((r["file"], UNCHECKED, "1 image"))
    if relief:
        e = other(lic, "usgs_3dep")
        projects = ", ".join(sorted({p for r in relief for p in r.get("projects", [])}))
        out.append(f"- **LiDAR relief packs (optional GeOsm_relief_*.sqlitedb files), {len(relief)} areas:** hillshade "
                   f"computed by GeOsm from {cite(lic, 'usgs_3dep', a)}. Licence: {e['licence']}. Lidar projects: {projects}.")
    return out, flagged
