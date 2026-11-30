#!/bin/bash
# Build an OBF from the geology OSM file with OsmAndMapCreator.
#  1. Make a full rendering_types.xml = OsmAnd's stock file + our geology category
#     (the batch option renderingTypesFile replaces the stock file, so it must be complete)
#  2. Run generate-obf-files-in-batch with map + POI sections (no routing/address/transport)
# Env: OBF_NAME, MAP_ZOOMS (default "6-8;9-10;11-12;13-14;15-"), INDEX_POI.
# Usage: 06_build_obf.sh out/boulder_geology.osm out/   [MC_DIR=/opt/mc]
set -euo pipefail
OSM=$(realpath "$1"); OUTDIR=$(realpath "$2")
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE")
MC=${MC_DIR:-/opt/mc}
WORK=$(mktemp -d)
mkdir -p "$WORK/osm" "$WORK/gen" "$OUTDIR"
# 1. rendering types
unzip -p "$MC/lib/OsmAnd-java-master-snapshot.jar" net/osmand/osm/rendering_types.xml > "$WORK/stock.xml"
#    POI_ONLY_TAGS: stock tags that stay in the POI index (so a tap opens the card)
#    but are left out of the map section (map="false"), so stock styles draw
#    nothing for our points: with the geology style off, the add-on maps stay
#    invisible. Our own geology=* main tags still carry the points for the style.
#    The mines add-on sets it empty: stock styles keep drawing its mines (by choice).
#    Each such object also gets geology:poi=<value> (an additional type, which no
#    stock style draws): with the OpenGL renderer OsmAnd finds the POI for a tapped
#    symbol by a tag value equal to the POI type ("outcrop") when the symbol has no
#    caption that matches the name, so the map object must still carry that value.
POI_ONLY_TAGS=${POI_ONLY_TAGS-geological=outcrop} \
python3 - "$WORK/stock.xml" "$ROOT/osmand/geology_rendering_types.xml" "$WORK/rendering_types.xml" <<'PY'
import os, re, sys
stock, cat, out = sys.argv[1:]
s = open(stock, encoding="utf-8").read(); c = open(cat, encoding="utf-8").read()
for tv in os.environ.get("POI_ONLY_TAGS", "").split():
    k, v = tv.split("=", 1)
    pat = re.compile(r'(<type tag="%s" value="%s")(?![^>]*\bmap=)' % (re.escape(k), re.escape(v)))
    s, n = pat.subn(r'\1 map="false"', s)
    if n != 1:
        sys.exit(f"POI_ONLY_TAGS: {tv} matched {n} stock types (expected 1)")
    c += f'\n\t<type tag="geology:poi" value="{v}" additional="true" minzoom="6" />'
i = s.rindex("</osmand_types>")
open(out, "w", encoding="utf-8").write(s[:i] + c + "\n" + s[i:])
PY
# 2. batch build. The OBF takes the OSM file's base name.
# OBF_NAME renames the output.
# MAP_ZOOMS picks the zoom levels stored.
POI_ONLY_TAGS=${POI_ONLY_TAGS-geological=outcrop} \
python3 - "$OSM" "$WORK/osm/${OBF_NAME:-$(basename "$OSM" .osm)}.osm" <<'PY'
import os, re, sys
src, dst = sys.argv[1:]
pairs = [tv.split("=", 1) for tv in os.environ.get("POI_ONLY_TAGS", "").split()]
pats = [(re.compile(r'(<tag k="%s" v="%s"\s*/>)' % (re.escape(k), re.escape(v))), v) for k, v in pairs]
n = 0
with open(src, encoding="utf-8") as fi, open(dst, "w", encoding="utf-8") as fo:
    for line in fi:
        for pat, v in pats:
            line, k = pat.subn(lambda m: m.group(1) + '<tag k="geology:poi" v="%s"/>' % v, line)
            n += k
        fo.write(line)
print(f"geology:poi added to {n} objects")
PY
cat > "$WORK/batch.xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<batch_process>
  <process_attributes mapZooms="${MAP_ZOOMS:-6-8;9-10;11-12;13-14;15-}" renderingTypesFile="$WORK/rendering_types.xml" zoomWaySmoothness="" osmDbDialect="sqlite" mapDbDialect="sqlite"/>
  <process directory_for_osm_files="$WORK/osm" directory_for_index_files="$OUTDIR" directory_for_generation="$WORK/gen"
    indexPOI="${INDEX_POI:-true}" indexRouting="false" indexMap="true" indexTransport="false" indexAddress="false"/>
</batch_process>
XML
JAVA_OPTS=${JAVA_OPTS:--Xmx4g} "$MC/utilities.sh" generate-obf-files-in-batch "$WORK/batch.xml" 2>&1 | grep -vE "JAVA_TOOL_OPTIONS|_JAVA_OPTIONS"
ls -la "$OUTDIR"/*.obf | tail -1
rm -rf "$WORK"
