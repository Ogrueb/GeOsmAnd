#!/usr/bin/env python3
"""Download what the fossil-site segment needs, once, into a cache folder.

  pbdb_colls.json   PBDB collections in the box, with location, precision,
                    protection, geography, stratigraphy and time
                    (colls/list, show=loc,prot,geo,strat,time,ref)
  pbdb_occs.json    PBDB occurrences in the box (taxa per collection). The
                    same file and format as the main build's fossil summary
                    (scripts/03d_fossils.py), so a build that already has it
                    fetches nothing more.
  counties.json     US county outlines (us-atlas 3.0.1, US Census
                    cartographic boundaries 1:10m, public domain; ISC package),
                    from the npm registry, shared by every region

Data: Paleobiology Database (paleobiodb.org), CC0.

Usage:
  fetch_fossil_sites.py --bbox W S E N --cache raw/<name> [--shared raw]
Exit 2 if PBDB cannot be reached and there is no cache.
"""
import argparse, io, json, os, sys, tarfile, time

API = os.environ.get("PBDB_API", "https://paleobiodb.org/data1.2")
UA = "geology-obf-builder/1.0 (OsmAnd offline geology map)"
US_ATLAS = "https://registry.npmjs.org/us-atlas/-/us-atlas-3.0.1.tgz"


def get(url, params=None, pause=2.0, timeout=300):
    import requests
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": UA})
            if r.status_code == 200:
                return r
            print(f"{url}: HTTP {r.status_code}, retrying", file=sys.stderr)
        except requests.RequestException as ex:
            print(f"{url}: {ex}, retrying", file=sys.stderr)
        time.sleep(pause * 4 ** attempt)
    return None


def pbdb(endpoint, bbox, show, path, pause):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        n = len(json.load(open(path))["records"])
        print(f"{os.path.basename(path)}: cached, {n} records")
        return
    w, s, e, n = bbox
    params = {"lngmin": w, "lngmax": e, "latmin": s, "latmax": n, "show": show, "limit": "all"}
    r = get(f"{API}/{endpoint}.json", params, pause)
    if r is None:
        print("Could not reach the Paleobiology Database (paleobiodb.org). Rerun later.", file=sys.stderr)
        sys.exit(2)
    d = r.json()
    if "records" not in d:
        sys.exit(f"PBDB answered without 'records' ({list(d)[:5]}); its API may have changed.")
    json.dump({"license": "CC0 (Paleobiology Database)", "fetched": time.strftime("%Y-%m-%d"),
               "params": params, "records": d["records"]}, open(path, "w"))
    print(f"{os.path.basename(path)}: {len(d['records'])} records")


def counties(path, pause):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        print("counties.json: cached")
        return
    r = get(US_ATLAS, pause=pause, timeout=120)
    if r is None:
        print("Could not download the county outlines (us-atlas from registry.npmjs.org). The segment "
              "still runs, but coarse sites can only be placed on rock units, not counties.", file=sys.stderr)
        return
    with tarfile.open(fileobj=io.BytesIO(r.content)) as t:
        data = t.extractfile("package/counties-10m.json").read()
    open(path, "wb").write(data)
    print(f"counties.json: {len(data) / 1e6:.1f} MB")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    ap.add_argument("--cache", required=True, help="region cache folder (raw/<name>)")
    ap.add_argument("--shared", default="raw", help="folder for files shared by all regions (default raw)")
    ap.add_argument("--pause", type=float, default=2.0)
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    os.makedirs(a.shared, exist_ok=True)
    pbdb("colls/list", a.bbox, "loc,prot,geo,strat,time,ref", f"{a.cache}/pbdb_colls.json", a.pause)
    pbdb("occs/list", a.bbox, "class,strat", f"{a.cache}/pbdb_occs.json", a.pause)
    counties(f"{a.shared}/counties.json", a.pause)


if __name__ == "__main__":
    main()
