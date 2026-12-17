# GeOsmAnd

Geology maps for [OsmAnd](https://osmand.net): bedrock units, faults, mines, fossil sites,
strike/dip measurements and measured rock ages packed as offline OsmAnd map files.
The current release covers Colorado. [Install it](#install) in three steps.

![Geologic map of the Front Range near Boulder in OsmAnd, with rock units, faults and mine symbols](docs/img/map-front-range.png)

| Tap a rock unit for its description | Optional reference points carry pictures |
|---|---|
| ![A tapped rock unit with its description card](docs/img/unit-card.png) | ![A reference point's Media row with a stereonet, two outcrop photos and two rock columns, beside the stereonet opened full screen](docs/img/reference-point.png) |

Screenshots are from the Colorado v1 release in OsmAnd on an Android tablet emulator, with the
"Geology colours" option set to rock class. Since v1.3 the default is Macrostrat's map
colours, which give each formation its own colour; the same option switches back to rock class. The two outcrop photo thumbnails are by James St. John, CC BY 2.0, from Wikimedia Commons.

## Install

You need the OsmAnd app. On Android it comes in two builds, and GeOsm works in both:

* **OsmAnd**, from Google Play: get it through the [official OsmAnd site](https://osmand.net).
* **OsmAnd~** (with the tilde), from [F-Droid](https://f-droid.org/packages/net.osmand.plus/),
  built by F-Droid from OsmAnd's open source code.

The install steps are the same in both. If you have both on the phone, each keeps its own maps
and plugins, so install GeOsm in the one you use.

The current release is **Colorado v1.3**, on the
[latest release](https://github.com/Ogrueb/GeOsmAnd/releases/latest) page. On Android:

1. Download [`GeOsm_Colorado.osf`](https://github.com/Ogrueb/GeOsmAnd/releases/latest/download/GeOsm_Colorado.osf)
   and open it with OsmAnd (or OsmAnd~; Android's "Open with" list shows the app's name).
2. In OsmAnd: Menu > Maps & Resources > Extra maps > GeOsm geology > Colorado. Tap Download on
   "Colorado geology" and on the add-ons you want.
3. Configure map > Map style > **GeOsm geology**.

The release holds the geology map (rock units, faults, fossil summaries, rock order), five
add-on maps (mines, strike and dip, measured ages from USGS Geochron, fossil sites from the
Paleobiology Database, the Colorado Mineral Belt outline), 414 optional reference points with
pictures, 298 optional fossil picture points, and the "GeOsm geology" map style. Its `INSTALL.md` has the full notes:
the differences between OsmAnd and OsmAnd~, reference and fossil pictures, planning a trip offline, a manual route for iPhone (the plugin is untested there), updating and
removing. Earlier versions are on the [Releases](https://github.com/Ogrueb/GeOsmAnd/releases) page.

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
