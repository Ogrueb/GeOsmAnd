#!/usr/bin/env python3
"""Get the two USGS mine datasets into <cache> (default raw/mines).

  * USMIN "Prospect- and mine-related features from U.S. Geological Survey
    7.5- and 15-minute topographic quadrangle maps" (ver. 10.0, May 2023),
    Horton and San Juan, public domain, doi:10.5066/F78W3CHG (a ScienceBase
    item; set USMIN_ITEM=<id> to skip the DOI lookup).
  * MRDS, the Mineral Resources Data System (Mason and Arndt 1996, USGS DS 20),
    public domain, as the flattened CSV from mrdata.usgs.gov.

Both are national files, fetched once and shared by every region; the
prepare step clips them to the region's box.

If a host can't be reached (some networks block sciencebase.gov or
mrdata.usgs.gov), download the files in a browser and either pass them with
--usmin / --mrds or drop them into <cache>. Any of these work:
  USMIN: the .zip as downloaded (shapefile or file geodatabase inside),
         an unpacked .gdb folder, or a .shp / .gpkg
  MRDS:  mrds-csv.zip as downloaded, or the mrds.csv inside it

Writes <cache>/inputs.json naming the files the prepare step should read.
Exit 2 if a file is missing and can't be downloaded.

Usage:
  fetch_mines.py --cache raw/mines
  fetch_mines.py --cache raw/mines --usmin ~/Downloads/USMIN_Topo.zip --mrds ~/Downloads/mrds-csv.zip
"""
import argparse, glob, json, os, re, shutil, sys

USMIN_DOI = "10.5066/F78W3CHG"
USMIN_ITEM = os.environ.get("USMIN_ITEM")
SCIENCEBASE = "https://www.sciencebase.gov/catalog/item/"
MRDS_URL = os.environ.get("MRDS_URL", "https://mrdata.usgs.gov/mrds/mrds-csv.zip")
UA = {"User-Agent": "geology-obf-builder/1.0 (OsmAnd offline geology map)"}


def download(url, dest):
    import requests
    tmp = dest + ".part"
    with requests.get(url, headers=UA, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    os.replace(tmp, dest)
    print(f"   {os.path.basename(dest)}: {os.path.getsize(dest) / 1e6:.1f} MB")


def usmin_pick(files):
    """From the ScienceBase item's file list, prefer the consolidated set
    (duplicate symbols from several topo editions merged), then a file
    geodatabase, then shapefiles."""
    def score(f):
        n = f["name"].lower()
        return (("consolid" in n) * 4 + ("gdb" in n or "geodatabase" in n) * 2 + ("shp" in n or "shape" in n),
                -f.get("size", 0))
    zips = [f for f in files if f["name"].lower().endswith(".zip")]
    return max(zips, key=score) if zips else None


def usmin_item():
    """The DOI resolves to the ScienceBase item page; its id is the last path part."""
    import requests
    if USMIN_ITEM:
        return USMIN_ITEM
    r = requests.get("https://doi.org/" + USMIN_DOI, headers=UA, timeout=60, allow_redirects=True)
    r.raise_for_status()
    m = re.search(r"/catalog/item/([0-9a-f]{24})", r.url) or re.search(r"/catalog/item/([0-9a-f]{24})", r.text)
    if not m:
        raise RuntimeError(f"doi:{USMIN_DOI} did not lead to a ScienceBase item ({r.url})")
    return m.group(1)


def fetch_usmin(cache):
    import requests
    item_id = usmin_item()
    r = requests.get(SCIENCEBASE + item_id, params={"format": "json"}, headers=UA, timeout=60)
    r.raise_for_status()
    item = r.json()
    files = item.get("files", [])
    for f in item.get("facets", []):
        files += f.get("files", [])
    f = usmin_pick(files)
    if not f:
        raise RuntimeError(f"no .zip on ScienceBase item {item_id}: {[x['name'] for x in files]}")
    dest = os.path.join(cache, f["name"])
    if not os.path.exists(dest):
        print(f"   downloading {f['name']} from ScienceBase")
        download(f.get("url") or f["downloadUri"], dest)
    return dest


def find_local(cache, kind):
    pats = {"usmin": ["*.gdb", "*[Tt]opo*.zip", "*USMIN*.zip", "*[Mm]ine*[Ff]eat*.zip", "*.shp", "*.gpkg"],
            "mrds": ["mrds*.csv", "mrds*.zip", "MRDS*.csv", "MRDS*.zip"]}[kind]
    for p in pats:
        hits = sorted(glob.glob(os.path.join(cache, p)))
        hits = [h for h in hits if not h.endswith(".part")]
        if hits:
            return hits[0]
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", default="raw/mines")
    ap.add_argument("--usmin", help="USMIN topo mine features you downloaded (zip, .gdb, .shp or .gpkg)")
    ap.add_argument("--mrds", help="MRDS you downloaded (mrds-csv.zip or mrds.csv)")
    ap.add_argument("--no-download", action="store_true", help="use only local files")
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    got, missing = {}, []
    for kind, given, fetch in (("usmin", a.usmin, fetch_usmin),
                               ("mrds", a.mrds, None)):
        path = None
        if given:
            if not os.path.exists(given):
                sys.exit(f"{given} does not exist")
            path = os.path.join(a.cache, os.path.basename(given.rstrip("/\\")))
            if os.path.abspath(path) != os.path.abspath(given) and not os.path.exists(path):
                (shutil.copytree if os.path.isdir(given) else shutil.copy)(given, path)
        path = path or find_local(a.cache, kind)
        if not path and not a.no_download:
            try:
                if kind == "usmin":
                    path = fetch_usmin(a.cache)
                else:
                    path = os.path.join(a.cache, os.path.basename(MRDS_URL))
                    print(f"   downloading {MRDS_URL}")
                    download(MRDS_URL, path)
            except Exception as e:  # network refused, HTTP error, changed item
                print(f"   could not download {kind.upper()}: {e}", file=sys.stderr)
                path = None
        if path:
            got[kind] = path
            print(f"{kind.upper()}: {path}")
        else:
            missing.append(kind)
    if missing:
        hint = {"usmin": f"USMIN topo mine features from https://doi.org/{USMIN_DOI} "
                         "(USGS_TopoMineSymbols_ver10_Geodatabase.zip under Attached Files)",
                "mrds": f"MRDS CSV from {MRDS_URL}"}
        print("\nMissing input. Download in a browser and put it in " + os.path.abspath(a.cache) +
              " (or pass --usmin / --mrds):\n  " + "\n  ".join(hint[k] for k in missing), file=sys.stderr)
        sys.exit(2)
    json.dump(got, open(os.path.join(a.cache, "inputs.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
