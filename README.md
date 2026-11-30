# GeOsmAnd

Geology maps for [OsmAnd](https://osmand.net): bedrock units, faults, mines, fossils and
strike/dip measurements packed as offline OsmAnd map files.

![Geologic map of the Front Range near Boulder in OsmAnd, with rock units, faults and mine symbols](docs/img/map-front-range.png)

| Tap a rock unit for its description | Optional reference points carry pictures |
|---|---|
| ![A tapped rock unit with its description card](docs/img/unit-card.png) | ![A reference point's Media row with a stereonet, two outcrop photos and two rock columns, beside the stereonet opened full screen](docs/img/reference-point.png) |

Screenshots are from the Colorado v1 release in OsmAnd on an Android tablet emulator. The two outcrop photo thumbnails are by James St. John, CC BY 2.0, from Wikimedia Commons.

## Download

Finished releases are on the [Releases](https://github.com/Ogrueb/GeOsmAnd/releases) page.
The first is **Colorado v1** (tag `colorado-v1`): a geology map, a mines add-on, a
strike-and-dip add-on, reference pictures and the "GeOsm geology" map style, installed
through one OsmAnd plugin file. Each release page has install steps.
The install notes ([`pipeline/release/INSTALL.md`](pipeline/release/INSTALL.md)) also show how to make
an optional 1 m LiDAR relief overlay for your own area with
[lidar2map](https://github.com/nico579/lidar2map) and USGS 3DEP data.

Only regions whose source-data licences have been checked are published. At the moment
that is Colorado (U.S. Geological Survey, National Park Service, Macrostrat and the
Paleobiology Database). Attribution for each build ships inside its release as
`ATTRIBUTION.md`.

## Build it yourself

The code that makes the maps is in [`pipeline/`](pipeline/). It downloads the open source
data, merges the maps, converts them with OsmAndMapCreator and checks the result. It runs
with Docker or on Debian/Ubuntu; see [`pipeline/README.md`](pipeline/README.md). Licence
status for every source map is in [`pipeline/licences.json`](pipeline/licences.json).

The repository holds code only, not downloaded source data or built maps, apart from the
14 sourced reference pictures in `pipeline/refimages/sourced/` and the screenshots in `docs/img/`.

## Notes

* [What we learned about OsmAnd](docs/osmand-notes.md): tap cards, article pages, styles,
  zoom levels, `.osf` plugins and pictures on waypoints. Useful for any custom OsmAnd map.
* [Building large states](docs/scaling.md): memory and time per step, measured on Utah.
* [Reference points](docs/reference-points.md): how the picture points are placed.

## Licence

The code in this repository is under the GNU General Public License v3.0 (see `LICENSE`). The map data it
downloads and the maps it builds keep their own licences, listed in each release's
`ATTRIBUTION.md`. The sourced reference pictures keep theirs too, listed in
[`pipeline/refimages/sourced/CREDITS.md`](pipeline/refimages/sourced/CREDITS.md).
