#!/bin/bash
# Native install for Debian / Ubuntu (22.04+) and Windows WSL, without Docker.
# Installs the system packages, ogr2osm and mapbox-vector-tile, downloads
# OsmAndMapCreator, and writes a `geology-build` launcher to ~/.local/bin.
#
#   ./install.sh                 # then: geology-build colorado
#
# Needs sudo for apt. Everything else goes under ~/.local.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
MC_DIR=${MC_DIR:-$HOME/.local/share/geology-obf/mc}
MC_URL=${MC_URL:-https://download.osmand.net/latest-night-build/OsmAndMapCreator-main.zip}

if ! command -v apt-get >/dev/null; then
  echo "This installer is for Debian/Ubuntu (or WSL). Elsewhere use Docker; see README." >&2
  exit 1
fi
echo "== system packages (sudo)"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  python3 python3-pip python3-gdal python3-shapely python3-requests python3-lxml \
  python3-protobuf python3-packaging gdal-bin libsqlite3-mod-spatialite openjdk-17-jre-headless curl unzip

echo "== Python packages (user)"
PIP="python3 -m pip install --user --quiet"
$PIP --no-deps ogr2osm==1.2.1 2>/dev/null || $PIP --break-system-packages --no-deps ogr2osm==1.2.1
$PIP mapbox-vector-tile==2.2.0 2>/dev/null || $PIP --break-system-packages mapbox-vector-tile==2.2.0

echo "== OsmAndMapCreator -> $MC_DIR"
if [ ! -x "$MC_DIR/utilities.sh" ]; then
  mkdir -p "$MC_DIR"
  curl -fL --progress-bar "$MC_URL" -o "$MC_DIR/mc.zip"
  unzip -q -o "$MC_DIR/mc.zip" -d "$MC_DIR" && rm "$MC_DIR/mc.zip"
  chmod +x "$MC_DIR"/*.sh
fi

chmod +x "$HERE"/build.py "$HERE"/scripts/*.sh "$HERE"/scripts/*.py
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/geology-build" <<EOF
#!/bin/bash
export MC_DIR="$MC_DIR"
exec python3 "$HERE/build.py" "\$@"
EOF
chmod +x "$HOME/.local/bin/geology-build"
echo "== checking"
python3 -c "import osgeo, shapely, requests, lxml, ogr2osm, mapbox_vector_tile; print('python modules ok')"
java -version 2>&1 | head -1
echo
echo "Installed. Try:  geology-build --check   then   geology-build colorado"
echo "(If 'geology-build' is not found, add ~/.local/bin to your PATH or open a new shell.)"
