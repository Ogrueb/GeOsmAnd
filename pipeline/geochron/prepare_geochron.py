#!/usr/bin/env python3
"""USGS Geochron CSV files -> one tagged point per dated-sample location (ages.gpkg).

  prepare_geochron.py --src DIR_OR_ZIP --bbox W S E N -o ages.gpkg --report ages_report.json
                      [--outline state.geojson] [--units units.gpkg | --no-unit-lookup] [--cache raw/geochron]

Input: USGS Geochron ver. 4.0 (doi:10.5066/P9RZNPIF): samples_USGS_data_release_v4.csv, one
<method>_USGS_data_release_v4.csv per method and "Data Dictionary_v4.csv" (older or newer
versions with the same layout work too; the _v4 suffix is optional).

How the rows become points:
  * A method file holds the sample's summary ages and, under them, the single analyses
    (heating steps, zircon spots, grains) whose parent<method>id points at the summary.
    Only rows without a parent count, and only those whose ageintpnclass says what the age
    means (crystallization, eruption, cooling, maximum depositional...). "no interpretation",
    "none", "single step" and "detrital age" rows are analyses, not ages of the rock.
  * Per sample, the best-typed age for each meaning and material is kept (plateau, isochron,
    weighted mean or concordia before total fusion or a single analysis).
  * Samples at the same spot (to 1 m) become one point: OsmAndMapCreator keeps one map point
    per spot, and one icon with every age on its card reads better than a stack.
  * The point's colour comes from its lead age: formation (crystallization, emplacement,
    eruption), metamorphic, cooling, depositional, or other (not specified, minimum ages,
    inherited grains, radiocarbon and exposure ages).
  * When a sample names no rock unit, the unit is taken from the geology polygon beneath:
    from --units (a build's units.gpkg) or, standalone, from Macrostrat's map at that point
    (cached in --cache). The card says the unit came from the map.
"""
import argparse, collections, csv, io, json, math, os, re, sys, time, zipfile

csv.field_size_limit(10 ** 9)

METHODS = {   # file prefix: (card name, age column chain, unit of the age columns)
    "uthpbinsitu": ("U-Pb, in situ", ["age"], "Ma"),
    "uthpbtims": ("U-Pb, TIMS", ["age"], "Ma"),
    "ar40ar39": ("40Ar/39Ar", ["age"], "Ma"),
    "kar": ("K-Ar", ["age"], "Ma"),
    "rbsr": ("Rb-Sr", ["age"], "Ma"),
    "smnd": ("Sm-Nd", ["age"], "Ma"),
    "luhf": ("Lu-Hf", ["age"], "Ma"),
    "reos": ("Re-Os", ["age"], "Ma"),
    "fissiontrack": ("fission track", ["age"], "Ma"),
    "uthhe": ("(U-Th)/He", ["age"], "Ma"),
    "c14": ("radiocarbon", ["calibage", "uncalibage"], "ka"),
    "luminescence": ("luminescence", ["age", "ageqtz", "agefld", "camage", "meanage"], "ka"),
    "be10al26": ("cosmogenic 10Be/26Al", ["age"], "ka"),
    "useriessolution": ("U-series", ["age"], "ka"),
    "useriesinsitu": ("U-series, in situ", ["age"], "ka"),
}
SHORT_METHOD = {"uthpbinsitu": "U-Pb", "uthpbtims": "U-Pb", "ar40ar39": "Ar/Ar", "kar": "K-Ar", "rbsr": "Rb-Sr",
                "smnd": "Sm-Nd", "luhf": "Lu-Hf", "reos": "Re-Os", "fissiontrack": "fission track",
                "uthhe": "(U-Th)/He", "c14": "14C", "luminescence": "luminescence", "be10al26": "10Be/26Al",
                "useriessolution": "U-series", "useriesinsitu": "U-series"}
NOT_AN_AGE = {"", "no interpretation", "none", "single step", "detrital age"}
KINDS = ["formation", "metamorphic", "depositional", "cooling", "other"]   # lead-age priority


def kind_of(cls):
    c = cls.lower()
    if re.match(r"(crystalli[sz]ation|emplacement|eruption) age", c):
        return "formation"
    if c.startswith("metamorphic age"):
        return "metamorphic"
    if c.startswith("cooling age"):
        return "cooling"
    if c in ("maximum depositional age", "depositional age", "sedimentation age"):
        return "depositional"
    return "other"


def bound_of(cls):
    """'<=' for a maximum age, '>=' for a minimum age, '' otherwise."""
    c = cls.lower()
    if c == "maximum depositional age" or c.endswith(" maximum"):
        return "≤"
    if c.endswith(" minimum") or c == "minimum age":
        return "≥"
    return ""


def type_rank(t):
    t = (t or "").lower()
    if any(k in t for k in ("plateau", "isochron", "weighted mean", "concordia")):
        return 0
    if any(k in t for k in ("pooled", "central", "mean", "median")):
        return 1
    if t in ("", "not specified", "none"):
        return 2
    if any(k in t for k in ("total fusion", "total gas", "integrated")):
        return 3
    return 4   # single analysis, single grain, range


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x <= -9999 or math.isnan(x) else x


def decimals_for(unc):
    if not unc or unc <= 0:
        return None
    return max(0, -int(math.floor(math.log10(unc))) + (1 if unc < 2 * 10 ** math.floor(math.log10(unc)) else 0))


def fmt_card(age_ma, unc_ma):
    """'1,713 ± 10 Ma', '66.0 ± 0.2 Ma', '12.3 ± 0.4 ka'."""
    unit, a, u = ("ka", age_ma * 1000, unc_ma * 1000 if unc_ma else None) if age_ma < 1 else ("Ma", age_ma, unc_ma)
    d = decimals_for(u)
    if d is None:
        d = 0 if a >= 100 else 1 if a >= 10 else 2
    d = min(d, 4)
    s = f"{a:,.{d}f}"
    return f"{s} ± {u:,.{d}f} {unit}" if u else f"{s} {unit}"


def fmt_label(age_ma):
    if age_ma >= 1000:
        return f"{age_ma / 1000:.2f} Ga"
    if age_ma >= 100:
        return f"{age_ma:.0f} Ma"
    if age_ma >= 10:
        return f"{age_ma:.1f} Ma"
    if age_ma >= 1:
        return f"{age_ma:.2f} Ma"
    ka = age_ma * 1000
    return f"{ka:.0f} ka" if ka >= 10 else f"{ka:.1f} ka" if ka >= 1 else f"{ka * 1000:.0f} years"


def era_of(age_ma):
    for lim, name in ((2.58, "Quaternary"), (23.03, "Neogene"), (66.0, "Paleogene"), (251.9, "Mesozoic"),
                      (538.8, "Paleozoic")):
        if age_ma < lim:
            return name
    return "Precambrian"


def clean(s):
    return " ".join(str(s or "").split())


def short_citation(cit, year):
    """'Premo, W.R., and Fanning, C.M., 2000, ...' -> 'Premo and Fanning 2000'."""
    cit = clean(cit)
    y = str(int(float(year))) if num(year) else ""
    m = re.search(r",\s*((?:18|19|20)\d\d)[a-z]?\s*[,.:]", cit)
    head = cit[:m.start()] if m else cit[:120]
    y = y or (m.group(1) if m else "")
    names = re.findall(r"(?:^|,\s*(?:and\s+)?|\band\s+)([A-Z][A-Za-z'À-ſ\-]+(?:\s(?:de|van|von|der|la)\s[A-Z][a-z]+)?),\s*(?:[A-Z]\.)", head)
    if not names:
        a = head.split(",")[0].strip()
        return f"{a} {y}".strip()
    a = names[0] if len(names) == 1 else f"{names[0]} and {names[1]}" if len(names) == 2 else f"{names[0]} and others"
    return f"{a} {y}".strip()


# ---------------------------------------------------------------------------- input files
class Source:
    """A folder or a zip holding the Geochron CSV files."""

    def __init__(self, path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if os.path.isfile(path) and zipfile.is_zipfile(path) else None
        names = self.zip.namelist() if self.zip else [os.path.join(dp, f) for dp, _, fs in os.walk(path) for f in fs]
        self.files = {}
        for n in names:
            b = os.path.basename(n)
            m = re.match(r"([a-z0-9]+)_USGS_data_release(?:_v\d+)?\.csv$", b, re.I)
            if m:
                self.files[m.group(1).lower()] = n
            elif re.match(r"data[ _]dictionary.*\.csv$", b, re.I):
                self.files["_dictionary"] = n
        if "samples" not in self.files:
            sys.exit(f"No samples_USGS_data_release*.csv in {path}. Download the Geochron CSV files "
                     "(doi:10.5066/P9RZNPIF) and pass the folder or zip with --src.")

    def rows(self, key):
        n = self.files[key]
        f = io.TextIOWrapper(self.zip.open(n), encoding="utf-8-sig") if self.zip else open(n, encoding="utf-8-sig")
        with f:
            yield from csv.DictReader(f)


def sigma_note(src):
    """Per method, '1σ' or '2σ' from the data dictionary's description of the age uncertainty."""
    out = {}
    if "_dictionary" not in src.files:
        return out
    for r in src.rows("_dictionary"):
        t = (r.get("Table_Name") or "").split("_USGS")[0].lower()
        col, d = r.get("Column_Name"), (r.get("Description") or "").lower()
        if col in ("ageunc", "calibageunc") and t not in out:
            out[t] = "2σ" if "two sigma" in d else "1σ" if "one sigma" in d else ""
    return out


# ---------------------------------------------------------------------------- rock units
class UnitsFromGpkg:
    def __init__(self, path):
        from osgeo import ogr
        ogr.UseExceptions()
        self.ogr = ogr
        self.ds = ogr.Open(path)
        self.lyr = self.ds.GetLayerByName("units")
        self.label = "the geologic map in this build"

    def __call__(self, lat, lon):
        p = self.ogr.CreateGeometryFromWkt(f"POINT ({lon} {lat})")
        self.lyr.SetSpatialFilter(p)
        best = None
        for f in self.lyr:
            if f.GetGeometryRef() and f.GetGeometryRef().Contains(p):
                best = f.GetField("name")
                break
        self.lyr.SetSpatialFilter(None)
        return clean(best) or None


class UnitsFromMacrostrat:
    URL = "https://macrostrat.org/api/v2/geologic_units/map"

    def __init__(self, cache):
        import requests
        self.s = requests.Session()
        self.path = os.path.join(cache, "units_at_points.json")
        self.cache = json.load(open(self.path)) if os.path.exists(self.path) else {}
        self.label = "Macrostrat's geologic map at the sample's location (CC BY 4.0)"
        self.asked = 0

    def __call__(self, lat, lon):
        k = f"{lat:.5f},{lon:.5f}"
        if k not in self.cache:
            for attempt in range(3):
                try:
                    r = self.s.get(self.URL, params={"lat": f"{lat:.5f}", "lng": f"{lon:.5f}"}, timeout=60)
                    r.raise_for_status()
                    data = r.json().get("success", {}).get("data", [])
                    break
                except Exception as e:   # noqa: BLE001 - keep going without a unit
                    if attempt == 2:
                        print(f"  Macrostrat lookup failed at {k}: {e}", file=sys.stderr)
                        return None
                    time.sleep(3)
            order = {"large": 0, "medium": 1, "small": 2, "tiny": 3}
            data.sort(key=lambda u: order.get(u.get("scale"), 9))
            self.cache[k] = clean(data[0].get("name")) if data else ""
            self.asked += 1
            if self.asked % 100 == 0:
                self.save()
                print(f"  {self.asked} unit lookups", flush=True)
            time.sleep(0.25)
        return self.cache[k] or None

    def save(self):
        json.dump(self.cache, open(self.path, "w"), indent=0)


# ---------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--bbox", nargs=4, type=float, required=True)
    ap.add_argument("--outline")
    ap.add_argument("--units")
    ap.add_argument("--no-unit-lookup", action="store_true")
    ap.add_argument("--cache", default="raw/geochron")
    ap.add_argument("--max-lines", type=int, default=8, help="samples listed on one point's card (default 8)")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--report", required=True)
    a = ap.parse_args()
    W, S, E, N = a.bbox
    src = Source(a.src)
    sig = sigma_note(src)
    shape = None
    if a.outline:
        from shapely.geometry import shape as mkshape, Point
        from shapely.prepared import prep
        g = json.load(open(a.outline))
        geoms = [f["geometry"] for f in g["features"]] if "features" in g else [g.get("geometry", g)]
        from shapely.ops import unary_union
        shape = prep(unary_union([mkshape(x) for x in geoms]))

    def keep(lat, lon):
        if lat is None or lon is None or not (W <= lon <= E and S <= lat <= N):
            return False
        return shape is None or shape.contains(Point(lon, lat))

    rep = collections.OrderedDict(source=os.path.basename(os.path.normpath(a.src)))
    # samples
    samples, out_of_outline = {}, 0
    for r in src.rows("samples"):
        lat, lon = num(r.get("lat")), num(r.get("long"))
        if lat is None or lon is None or not (W <= lon <= E and S <= lat <= N):
            continue
        if not keep(lat, lon):
            out_of_outline += 1
            continue
        samples[r["sampleid"]] = r
    rep["samples_in_area"] = len(samples)
    rep["samples_outside_outline"] = out_of_outline
    # ages
    ages = collections.defaultdict(list)
    for m, (mname, chain, unit) in METHODS.items():
        if m not in src.files:
            continue
        pcol = None
        for r in src.rows(m):
            if pcol is None:
                pcol = [c for c in r if c.startswith("parent") and c not in ("parentrel", "parentsampleid")]
            sid = r.get("sampleid")
            if sid not in samples or any(r.get(c) for c in pcol):
                continue
            cls = clean(r.get("ageintpnclass"))
            if cls.lower() in NOT_AN_AGE:
                continue
            val, col = next(((num(r.get(c)), c) for c in chain if num(r.get(c)) is not None), (None, None))
            if val is None or val <= 0:
                continue
            unc = num(r.get(col + "unc"))
            f = 0.001 if unit == "ka" else 1.0
            ages[sid].append(dict(method=m, cls=cls, type=clean(r.get("ageintpntype")), material=clean(r.get("samplematerial")),
                                  age=val * f, unc=(unc * f if unc and unc > 0 else None),
                                  uncal=(m == "c14" and col == "uncalibage"),
                                  sigma="2σ" if m == "c14" and col == "calibage" else sig.get(m, "")))
    rep["samples_without_interpreted_age"] = len(samples) - len(ages)

    def pick(lst):
        """best-typed age per (meaning, material, method); ordered lead first"""
        best = {}
        for x in lst:
            k = (x["cls"].lower(), x["material"].lower(), x["method"])
            if k not in best or (type_rank(x["type"]), x["unc"] or 1e9) < (type_rank(best[k]["type"]), best[k]["unc"] or 1e9):
                best[k] = x
        return sorted(best.values(), key=lambda x: (KINDS.index(kind_of(x["cls"])), bound_of(x["cls"]) != "",
                                                   type_rank(x["type"]), (x["unc"] or 1e9) / x["age"]))

    for sid in list(ages):
        ages[sid] = pick(ages[sid])
    # locations
    locs = collections.defaultdict(list)
    for sid in ages:
        r = samples[sid]
        locs[(round(num(r["lat"]), 5), round(num(r["long"]), 5))].append(sid)
    lookup = None
    if not a.no_unit_lookup:
        lookup = UnitsFromGpkg(a.units) if a.units and os.path.exists(a.units) else UnitsFromMacrostrat(a.cache)
    os.makedirs(a.cache, exist_ok=True)

    def age_phrase(x, with_method=True):
        s = bound_of(x["cls"]) + fmt_card(x["age"], x["unc"])
        if x["uncal"]:
            s += " (radiocarbon years, uncalibrated)"
        elif x["unc"] and x["sigma"]:
            s += f" ({x['sigma']})"
        s += ", " + x["cls"].replace(" age minimum", " age, minimum").replace(" age maximum", " age, maximum")
        return s

    def method_phrase(x, typed=True):
        mname = METHODS[x["method"]][0]
        mat = x["material"] if x["material"].lower() not in ("", "not specified", "unknown") else ""
        base, _, rest = mname.partition(", ")
        s = base + (f" on {mat}" if mat else "") + (f", {rest}" if rest else "")
        t = x["type"]
        if typed and t and t.lower() not in ("not specified", "none") and t.lower() != x["cls"].lower():
            s += f" ({t[0].lower() + t[1:] if not t[:2].isupper() and not t[0].isdigit() else t})"
        return s

    def title_of(x):
        mat = x["material"] if x["material"].lower() not in ("", "not specified", "unknown", "whole rock") else \
            ("whole rock" if x["material"].lower() == "whole rock" else "")
        lab = bound_of(x["cls"]) + fmt_label(x["age"])
        return clean(f"{lab} {SHORT_METHOD[x['method']]} {mat}")

    def rock_of(r, lat, lon, filled):
        rock = clean(r.get("fieldname"))
        rock = rock[0].upper() + rock[1:] if rock and rock.lower() not in ("not specified", "unknown") else ""
        unit = clean(r.get("geologicalunit"))
        if unit:
            return unit if rock and unit.lower().startswith(rock.lower()) else ", ".join(x for x in (rock, unit) if x)
        mu = lookup(lat, lon) if lookup else None
        if mu:
            filled.append(1)
            return f"{rock}, in map unit {mu} (from the geologic map)" if rock else f"map unit {mu} (from the geologic map)"
        return rock

    def record_of(r):
        bits = [f"USGS Geochron sample {clean(r.get('sample_id')) or r['sampleid']}"]
        s = clean(r.get("samplesrc"))
        if s and s.lower() not in ("unknown", "not specified"):
            bits.append(f"from {s}")
        lt = clean(r.get("locprectype")).lower()
        lp = num(r.get("locprec"))
        if lt == "given coordinates":
            bits.append("coordinates as published")
        elif lt == "georeferenced":
            bits.append("location read from a published map" + (f", within about {lp:,.0f} m" if lp else ""))
        return "; ".join(bits)

    feats, filled = [], []
    by_kind, by_method, by_era, refs = collections.Counter(), collections.Counter(), collections.Counter(), set()
    n_ages = 0
    for (lat, lon), sids in locs.items():
        sids.sort(key=lambda s: (KINDS.index(kind_of(ages[s][0]["cls"])), type_rank(ages[s][0]["type"]),
                                 -(num(samples[s].get("publication_year")) or 0)))
        lead_s = sids[0]
        lead = ages[lead_s][0]
        r0 = samples[lead_s]
        for s in sids:
            n_ages += len(ages[s])
            by_kind[kind_of(ages[s][0]["cls"])] += 1
            for x in ages[s]:
                by_method[METHODS[x["method"]][0]] += 1
            by_era[era_of(ages[s][0]["age"])] += 1
            refs.add(clean(samples[s].get("citation")))
        L = []
        if len(sids) == 1:
            L.append("Age: " + age_phrase(lead))
            L.append("Method: " + method_phrase(lead))
            for x in ages[lead_s][1:4]:
                L.append("Also: " + age_phrase(x) + "; " + method_phrase(x))
            if len(ages[lead_s]) > 4:
                L.append(f"Also: {len(ages[lead_s]) - 4} more ages in USGS Geochron")
            rock = rock_of(r0, lat, lon, filled)
            if rock:
                L.append("Rock: " + rock)
            cit = clean(r0.get("citation")).rstrip(",;. ")
            L.append("Source: " + (cit if len(cit) <= 260 else cit[:257].rsplit(" ", 1)[0] + "…")
                     + (f" {clean(r0.get('url'))}" if r0.get("url") else ""))
            L.append("Record: " + record_of(r0))
        else:
            L.append(f"{len(sids)} dated samples here:")
            # samples sharing one age (an isochron through several samples) share a line
            lines = collections.OrderedDict()
            for s in sids:
                x = ages[s][0]
                k = (f"{bound_of(x['cls'])}{fmt_card(x['age'], x['unc'])} {x['cls']}, {method_phrase(x, False)}",
                     short_citation(samples[s].get("citation"), samples[s].get("publication_year")))
                lines.setdefault(k, []).append(clean(samples[s].get("sample_id")) or s)
            for (txt, cit), ids in list(lines.items())[:a.max_lines]:
                who = f"sample {ids[0]}" if len(ids) == 1 else f"{len(ids)} samples ({ids[0]} to {ids[-1]})"
                L.append(f"{txt}; {who}, {cit}")
            if len(lines) > a.max_lines:
                rest = sum(len(v) for v in list(lines.values())[a.max_lines:])
                L.append(f"and {rest} more samples here in USGS Geochron")
            rock = rock_of(r0, lat, lon, filled)
            if rock:
                L.append("Rock (first sample): " + rock)
            L.append("Record (first sample): " + record_of(r0))
        url = clean(r0.get("url"))
        title = title_of(lead) + (f" · {len(sids)} samples" if len(sids) > 1 else "")
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                      "properties": {"geology": "dated_sample", "geological": "outcrop", "name": title,
                                     "geochron:kind": kind_of(lead["cls"]),
                                     "geochron:label": bound_of(lead["cls"]) + fmt_label(lead["age"]),
                                     "geochron:age_ma": f"{lead['age']:.6g}", "geochron:n": str(len(sids)),
                                     "description": "\n".join(L),
                                     "ref": "; ".join(clean(samples[s].get("sample_id")) or s for s in sids[:6])
                                            + ("; …" if len(sids) > 6 else ""),
                                     "website": ("https://" + url if url and not url.startswith("http") else url)}})
    if isinstance(lookup, UnitsFromMacrostrat):
        lookup.save()
    # write
    gj = a.out.rsplit(".", 1)[0] + ".geojson"
    json.dump({"type": "FeatureCollection", "features": feats}, open(gj, "w"), ensure_ascii=False)
    if os.path.exists(a.out):
        os.remove(a.out)
    import subprocess
    subprocess.run(["ogr2ogr", "-f", "GPKG", a.out, gj, "-nln", "dated_samples", "-nlt", "POINT"], check=True)
    rep.update(samples=sum(len(v) for v in locs.values()), ages=n_ages, points=len(feats),
               references=len(refs), units_filled_from_map=len(filled),
               unit_fill_source=(lookup.label if lookup and filled else ""),
               by_kind_of_lead_age=dict(by_kind.most_common()), by_era_of_lead_age=dict(by_era.most_common()),
               ages_by_method=dict(by_method.most_common()),
               largest_group=max((len(v) for v in locs.values()), default=0))
    json.dump(rep, open(a.report, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(rep, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
