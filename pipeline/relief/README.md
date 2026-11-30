# LiDAR relief packs (pilot)

Optional raster overlays that show bare-earth relief from USGS 1 m LiDAR under the geology colours:
individual beds on a hogback, fault scarps, landslides, mine dumps. OsmAnd's own hillshade comes from
elevation data of about 30 m and shows none of that.

Relief is offered for a few areas only. All of Colorado at this detail would be tens of gigabytes,
against about 60 MB for the whole map release, so the plugin stays small and each pack is a separate
download of 25 to 60 MB.

## Build

    python3 pipeline/relief/build_relief.py OUT_DIR [--only golden_morrison,slumgullion]

Needs GDAL with its Python bindings, Pillow, and network access to `prd-tnm.s3.amazonaws.com`
(the public USGS download bucket). No account is needed. Areas are listed in `areas.json`
(west, south, east, north). For each area the script:

1. finds the 10 x 10 km USGS 1 m DEM tiles that touch it, across all lidar projects;
2. mosaics the window at 1 m in UTM, oldest project first so newer surveys win
   (only the window is downloaded, by range requests);
3. computes a multidirectional hillshade (`gdaldem hillshade -multidirectional -z 1.5`);
4. cuts web-mercator tiles for zooms 12 to 17 (0.9 m per pixel at zoom 17): JPEG quality 85,
   with transparent PNG tiles along the pack's edge at zooms 12 to 14;
5. writes `GeOsm_relief_<area>.sqlitedb`, OsmAnd's raster tile format, and a line in `relief_report.json`.

## Pilot packs

| Key | Area | km2 | Size | Build time |
|---|---|---|---|---|
| `garden_of_the_gods` | Garden of the Gods | 87 | 31 MB | 78 s |
| `golden_morrison` | Golden to Morrison hogback | 206 | 62 MB | 272 s |
| `zapata_sand_dunes` | Sangre de Cristo fault at Zapata | 235 | 61 MB | 181 s |
| `slumgullion` | Slumgullion earthflow | 82 | 24 MB | 69 s |
| `central_city` | Central City and Idaho Springs | 86 | 30 MB | 162 s |

Built 30 Nov 2026 on 4 cores.

## Release

`pipeline/release/build_release.py ... --relief OUT_DIR` copies the packs into the release folder,
adds a "LiDAR relief (optional)" folder with one Download row per pack to the plugin, and credits
the source in ATTRIBUTION.md. Without `--relief` the release is unchanged.

## Use in OsmAnd

1. Download a pack: Maps & Resources > Extra maps > GeOsm geology > LiDAR relief (optional).
   Or copy the `.sqlitedb` to `Android/data/net.osmand/files/tiles/`.
2. Switch on the **Online maps** plugin (Menu > Plugins). Without it the overlay setting is not shown.
3. Configure map > Overlay map > pick `GeOsm_relief_<area>`. Set the visibility slider near the middle.

Checked on OsmAnd 5.5.1 for Android (in an emulator): the Download row fetches the pack into `tiles/`,
and the pack draws over the GeOsm geology style with the slider. Not checked on a phone or on iOS.
At 50% the unit colours are paler; the slider on the map trades colour against relief.

## Source and credit

U.S. Geological Survey 3D Elevation Program, 1 m digital elevation models (public domain),
https://www.usgs.gov/3d-elevation-program. The idea of LiDAR relief overlays for OsmAnd follows
[lidar2map](https://github.com/nico579/lidar2map) (GPL-3), which is the tool to use for an area that
has no pack. No lidar2map code is used here.
