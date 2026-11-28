#!/usr/bin/env python3
"""Add a summary of the fossils known from each formation to the rock units.

Data: Paleobiology Database (paleobiodb.org), CC0. One request fetches every
fossil occurrence inside the region's box (Colorado: about 9,800 occurrences
in about 1,800 collections, 5 MB). It is cached, so a rebuild fetches nothing.

What goes on a unit is a statewide summary for its formation, never a
location. No coordinates, collection names or site names from PBDB reach the
map: vertebrate sites attract poaching, and many PBDB coordinates are only
approximate anyway. A polygon of the Morrison Formation says what the
Morrison yields across the region, not what was found at that spot.

How the join works:
  * Each PBDB occurrence names its formation (and sometimes only its group).
    Each Macrostrat unit has strat_name, often several names ("Dakota Group;
    Morrison Formation"), and a name.
  * Names are reduced to a key: lower case, without rank and rock words
    ("Formation", "Fm", "Shale", "Limestone", "Beds", ...), so "Greenhorn
    Limestone", "Greenhorn Formation" and "Greenhorn" meet. A unit matches a
    formation if one of its strat_name parts has that key, or, failing that,
    if its name has it as a whole part.
  * An age check stops false matches between formations that share a word
    (a Cretaceous "Dakota" against a Cambrian one): the fossils' ages must
    overlap the unit's age range, with 5 Myr of slack.

Tags added to the unit (all short; the whole set is the same for every
polygon of a formation, which keeps the OBF string table small):
  fossils          up to 6 plain-language groups, most collections first,
                   e.g. "dinosaurs; turtles; crocodilians; mammals; fish; plants"
  fossils_genera   up to 4 genera found in the most collections,
                   e.g. "Allosaurus; Stegosaurus; Apatosaurus; Camarasaurus"
  fossils_n        number of PBDB collections behind the summary, e.g. "87"
  fossils_fm       the formation name(s) matched (for checking the join)

Usage:
  03d_fossils.py --bbox W S E N --cache raw/pbdb_<name>.json \
                 work/enriched.geojson work/enriched.geojson [--report work/fossils_report.txt]
Input and output may be the same file. Exit 2 if PBDB cannot be reached and
there is no cache.
"""
import argparse, json, os, re, sys, time
from collections import Counter, defaultdict
from fcio import iter_features, write_features

API = os.environ.get("PBDB_API", "https://paleobiodb.org/data1.2")
UA = "geology-obf-builder/1.0 (OsmAnd offline geology map)"

# --- plain-language groups --------------------------------------------------
# Checked in order; the first rule whose field matches wins. Fields are PBDB
# compact names: phl phylum, cll class, odl order, fml family.
GROUPS = [
    ("cll", {"Aves"}, "birds"),
    ("odl", {"Galliformes", "Avetheropoda"}, "birds"),
    ("cll", {"Ornithischia", "Saurischia", "Dinosauria"}, "dinosaurs"),
    ("odl", {"Pterosauria"}, "pterosaurs"),
    ("odl", {"Plesiosauria", "Ichthyosauria"}, "marine reptiles"),
    ("fml", {"Mosasauridae"}, "marine reptiles"),
    ("odl", {"Testudines"}, "turtles"),
    ("odl", {"Crocodylia", "Crocodyliformes", "Mesoeucrocodylia"}, "crocodilians"),
    ("odl", {"Squamata"}, "lizards and snakes"),
    ("cll", {"Mammalia"}, "mammals"),
    ("odl", {"Docodonta"}, "mammals"),
    # PBDB's Osteichthyes includes early four-limbed animals
    ("odl", {"Cotylosauria", "Pelycosauria", "Microsauria", "Aistopoda", "Dicynodontia",
             "Temnospondyli", "Lepospondyli", "Diadectomorpha"}, "early tetrapods"),
    ("cll", {"Reptilia", "Synapsida"}, "other reptiles"),
    ("cll", {"Amphibia"}, "amphibians"),
    ("cll", {"Chondrichthyes"}, "sharks and rays"),
    ("cll", {"Osteichthyes", "Actinopterygii", "Sarcopterygii", "Placodermi",
             "Pteraspidomorpha", "Actinistia"}, "fish"),
    ("cll", {"Conodonta"}, "conodonts"),
    ("cll", {"Insecta"}, "insects"),
    ("cll", {"Arachnida"}, "spiders and kin"),
    ("cll", {"Trilobita"}, "trilobites"),
    ("cll", {"Ostracoda"}, "ostracods"),
    ("cll", {"Malacostraca", "Branchiopoda", "Maxillopoda"}, "crustaceans"),
    ("odl", {"Ammonitida", "Ammonoidea", "Goniatitida", "Ceratitida", "Prolecanitida"}, "ammonites"),
    ("cll", {"Cephalopoda"}, "nautiloids"),
    ("cll", {"Bivalvia"}, "clams"),
    ("cll", {"Gastropoda"}, "snails"),
    ("phl", {"Brachiopoda"}, "brachiopods"),
    ("cll", {"Crinoidea"}, "crinoids"),
    ("cll", {"Echinoidea"}, "sea urchins"),
    ("phl", {"Echinodermata"}, "echinoderms"),
    ("phl", {"Cnidaria"}, "corals"),
    ("phl", {"Bryozoa"}, "bryozoans"),
    ("phl", {"Porifera"}, "sponges"),
    ("phl", {"Foraminifera"}, "forams"),
    ("cll", {"Fusulinata"}, "forams"),
    ("phl", {"Angiospermae"}, "plants"),
    ("phl", {"Gymnospermae", "Coniferophyta", "Cycadophyta", "Ginkgophyta", "Peltaspermophyta",
             "Pteridospermophyta", "Spermatophyta", "Pteridophyta", "Lycophyta", "Lycopodiophyta",
             "Equisetophyta", "Tracheophyta", "Marchantiophyta", "Bryophyta", "Charophyta"}, "plants"),
    ("phl", {"Cyanobacteria"}, "stromatolites"),
    ("phl", {"Arthropoda"}, "other arthropods"),
    ("phl", {"Mollusca"}, "other molluscs"),
    ("phl", {"Chordata"}, "other vertebrates"),
]
VAGUE = {"other arthropods", "other molluscs", "other vertebrates", "other reptiles"}


TRACKS = {"dinosaurs": "dinosaur tracks", "birds": "bird tracks", "mammals": "mammal tracks",
          "pterosaurs": "pterosaur tracks"}


def is_ichno(o):
    """PBDB flags ichnotaxa (tracks, burrows) with I in the occurrence flags."""
    return "I" in (o.get("flg") or "")


def group_of(o):
    for field, names, label in GROUPS:
        if o.get(field) in names:
            break
    else:
        label = None
    if is_ichno(o):
        if label in TRACKS:
            return TRACKS[label]
        return "reptile tracks" if o.get("phl") == "Chordata" else "burrows and trails"
    return label


# --- name keys --------------------------------------------------------------
RANK = r"(formation|fm|group|gp|member|mbr|beds?|supergroup|complex|sequence|unit)"
ROCK = (r"(limestone|shale|sandstone|siltstone|mudstone|claystone|conglomerate|arkose|"
        r"dolomite|quartzite|tuff|marl|chalk|coal|gravels?|sands?|clay|breccia|volcanics)")
DROP = r"(underlying|overlying|including|undivided|undifferentiated|unit|main body of)"
STOP = {"and", "of", "the", "upper", "lower", "middle", "undivided", "undifferentiated", "lake",
        "mountain", "creek", "river", "park", "canyon", "peak"}


def key(name):
    """'Greenhorn Limestone' -> 'greenhorn'; 'Pawnee Creek Beds' -> 'pawnee creek'."""
    s = re.sub(r"\(.*?\)", " ", (name or "").lower())
    s = re.sub(r"[^a-z ]+", " ", s)
    s = re.sub(r"\b(in|near|at|east of|west of|north of|south of)\b .*$", " ", s)  # "... in San Luis Valley"
    s = re.sub(rf"\b({RANK}|{ROCK}|{DROP})\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # a key made only of generic words ("creek", "upper") would match too much
    if len(s) < 3 or all(w in STOP for w in s.split()):
        return ""
    return s


def parts(text):
    """Split a strat_name or unit name into its formation names."""
    return [p for p in re.split(r"\s*(?:;|,|/|\band\b|\bor\b|&|\+)\s*", text or "") if p.strip()]


# PBDB formation names that Macrostrat's Colorado maps record under another
# name. Keep this short and only for established equivalents.
ALIASES = {
    "debeque": "wasatch",   # DeBeque Fm: the Wasatch of the Piceance basin (Donnell 1969)
}


# --- fetch ------------------------------------------------------------------
def fetch(bbox, cache, pause):
    if os.path.exists(cache) and os.path.getsize(cache) > 0:
        return json.load(open(cache))["records"]
    import requests
    w, s, e, n = bbox
    params = {"lngmin": w, "lngmax": e, "latmin": s, "latmax": n,
              "show": "class,strat", "limit": "all"}
    for attempt in range(4):
        try:
            r = requests.get(f"{API}/occs/list.json", params=params, timeout=300,
                             headers={"User-Agent": UA})
            if r.status_code == 200:
                d = r.json()
                if "records" not in d:
                    sys.exit(f"PBDB answered without 'records' ({list(d)[:5]}); its API may have changed.")
                os.makedirs(os.path.dirname(cache) or ".", exist_ok=True)
                json.dump({"license": "CC0 (Paleobiology Database)", "fetched": time.strftime("%Y-%m-%d"),
                           "params": params, "records": d["records"]}, open(cache, "w"))
                return d["records"]
            print(f"PBDB: HTTP {r.status_code}, retrying", file=sys.stderr)
        except requests.RequestException as ex:
            print(f"PBDB: {ex}, retrying", file=sys.stderr)
        time.sleep(pause * 4 ** attempt)
    print("Could not reach the Paleobiology Database (paleobiodb.org). Rerun later, or build "
          "without --fossils.", file=sys.stderr)
    sys.exit(2)


# --- summarise --------------------------------------------------------------
def summarise(occs):
    """occs of one formation -> (groups, genera, n_collections, age range)."""
    coll_by_group = defaultdict(set)
    coll_by_genus = defaultdict(set)
    colls = set()
    for o in occs:
        c = o.get("cid")
        colls.add(c)
        g = group_of(o)
        if g:
            coll_by_group[g].add(c)
        gen = re.sub(r"\s*\(.*", "", o.get("gnl") or "")   # drop the subgenus
        if gen and o.get("rnk") in (3, 4, 5) and not gen.startswith("NO_") and not is_ichno(o):
            coll_by_genus[gen].add(c)
    ranked = sorted(coll_by_group, key=lambda g: (-len(coll_by_group[g]), g))
    named = [g for g in ranked if g not in VAGUE]
    groups = (named + [g for g in ranked if g in VAGUE])[:6]
    genera = sorted(coll_by_genus, key=lambda g: (-len(coll_by_genus[g]), g))[:4]
    return groups, genera, len(colls)


def to_float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    ap.add_argument("--cache", required=True, help="PBDB download cache (JSON)")
    ap.add_argument("--pause", type=float, default=2.0)
    ap.add_argument("--slack", type=float, default=5.0, help="Myr of slack in the age check")
    ap.add_argument("--report", help="write a join report here")
    ap.add_argument("src")
    ap.add_argument("out")
    a = ap.parse_args()

    occs = fetch(a.bbox, a.cache, a.pause)

    # formation key -> occurrences; group-only records are kept under the group's key
    # A record also counts towards its group, which is used for units mapped
    # only at group level (e.g. "White River Group" gets the Brule records).
    by_fm = defaultdict(list)
    fm_names = defaultdict(Counter)
    by_gp = defaultdict(list)
    no_fm = 0
    for o in occs:
        nm = o.get("sfm") or o.get("sgr") or ""
        k = key(nm)
        k = ALIASES.get(k, k)
        gk = key(o.get("sgr") or "")
        if gk and gk != k:
            by_gp[gk].append(o)
            fm_names[gk][o["sgr"]] += 0
        if not k:
            no_fm += 1
            continue
        by_fm[k].append(o)
        fm_names[k][nm] += 1
    for gk, lst in by_gp.items():      # group key: its own records plus its formations'
        by_fm[gk] = by_fm.get(gk, []) + lst
    summary = {}
    for k, lst in by_fm.items():
        groups, genera, n = summarise(lst)
        ages = [(to_float(o.get("lag")), to_float(o.get("eag"))) for o in lst]
        ages = [(t, b) for t, b in ages if t is not None and b is not None]
        # middle 90% of occurrence ages, so one mis-dated record can't widen the range
        tops = sorted(t for t, _ in ages)
        bots = sorted(b for _, b in ages)
        if ages:
            lo = tops[int(0.05 * (len(tops) - 1))]
            hi = bots[int(0.95 * (len(bots) - 1))]
        else:
            lo = hi = None
        summary[k] = {"groups": groups, "genera": genera, "n": n, "age": (lo, hi),
                      "name": fm_names[k].most_common(1)[0][0]}

    matched_units = 0
    n_units = 0
    used = Counter()
    age_rejects = Counter()

    def tag(f):
        nonlocal matched_units, n_units
        n_units += 1
        p = f["properties"]
        for t in ("fossils", "fossils_genera", "fossils_n", "fossils_fm"):
            p[t] = ""  # every feature gets the columns, so 04_normalise can select them
        keys = [key(x) for x in parts(p.get("strat_name"))]
        keys = [k for k in keys if k in summary]
        if not keys:
            keys = [k for k in (key(x) for x in parts(p.get("name"))) if k in summary]
        if not keys:
            return f
        t_age, b_age = (to_float(x) for x in (p.get("age_ma") or "-").split("-", 1)) \
            if (p.get("age_ma") or "").count("-") == 1 else (None, None)
        ok = []
        for k in dict.fromkeys(keys):
            lo, hi = summary[k]["age"]
            if None not in (t_age, b_age, lo, hi) and (lo > b_age + a.slack or hi < t_age - a.slack):
                age_rejects[k] += 1
                continue
            ok.append(k)
        if not ok:
            return f
        if len(ok) == 1:
            s = summary[ok[0]]
            groups, genera, n = s["groups"], s["genera"], s["n"]
        else:  # a unit mapped as several formations: pool their records
            groups, genera, n = summarise([o for k in ok for o in by_fm[k]])
        p["fossils"] = "; ".join(groups)
        p["fossils_genera"] = "; ".join(genera)
        p["fossils_n"] = str(n)
        p["fossils_fm"] = "; ".join(summary[k]["name"] for k in ok)
        matched_units += 1
        for k in ok:
            used[k] += 1
        return f

    # streamed (src and out may be the same file)
    write_features(a.out + ".tmp", (tag(f) for f in iter_features(a.src)))
    os.replace(a.out + ".tmp", a.out)

    occ_used = sum(len(by_fm[k]) for k in used)
    lines = [
        f"PBDB occurrences in box: {len(occs)} ({no_fm} without a formation or group name)",
        f"formations in PBDB: {len(summary)}; matched to at least one unit: {len(used)}",
        f"occurrences whose formation reached the map: {occ_used} of {len(occs)} "
        f"({100 * occ_used / max(1, len(occs)):.0f}%)",
        f"units with a fossils tag: {matched_units} of {n_units}",
        "",
        "Matched formations (units, collections, summary):",
    ]
    for k, c in sorted(used.items(), key=lambda kv: -summary[kv[0]]["n"]):
        s = summary[k]
        lines.append(f"  {s['name']:28} {c:6} units {s['n']:5} coll  {'; '.join(s['groups'])}"
                     f"  [{'; '.join(s['genera'])}]")
    lines += ["", "PBDB formations not matched (collections):"]
    for k in sorted(set(summary) - set(used), key=lambda k: -summary[k]["n"]):
        why = f"  (age mismatch on {age_rejects[k]} units)" if age_rejects[k] else ""
        lines.append(f"  {summary[k]['name']:28} {summary[k]['n']:5}{why}")
    txt = "\n".join(lines) + "\n"
    print("\n".join(lines[:4]))
    if a.report:
        open(a.report, "w").write(txt)


if __name__ == "__main__":
    main()
