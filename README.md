# GeOsmAnd

Geology maps for [OsmAnd](https://osmand.net): bedrock units, faults, mines, fossils and
strike/dip measurements packed as offline OsmAnd map files.

## Download

Finished releases are on the [Releases](https://github.com/Ogrueb/GeOsmAnd/releases) page.
The first is **Colorado v1** (tag `colorado-v1`): a geology map, a mines add-on, a
strike-and-dip add-on, reference pictures and the "GeOsm geology" map style, installed
through one OsmAnd plugin file. Each release page has install steps.

Only regions whose source-data licences have been checked are published. At the moment
that is Colorado (U.S. Geological Survey, National Park Service, Macrostrat and the
Paleobiology Database). Attribution for each build ships inside its release as
`ATTRIBUTION.md`.

## Build it yourself

The code that makes the maps is in [`pipeline/`](pipeline/). It downloads the open source
data, merges the maps, converts them with OsmAndMapCreator and checks the result. It runs
with Docker or on Debian/Ubuntu; see [`pipeline/README.md`](pipeline/README.md). Licence
status for every source map is in [`pipeline/licences.json`](pipeline/licences.json).

The repository holds code only, not downloaded source data or built maps.

## Licence

The code in this repository is under the GNU General Public License v3.0 (see `LICENSE`). The map data it
downloads and the maps it builds keep their own licences, listed in each release's
`ATTRIBUTION.md`.
