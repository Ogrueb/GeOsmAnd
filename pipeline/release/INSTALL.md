# GeOsm Colorado geology for OsmAnd: installing

An offline geologic map of Colorado for the OsmAnd app: tappable rock units, faults, mines,
strike-and-dip measurements, measured rock ages, fossil sites and the Colorado Mineral Belt, with reference
pictures (rock photos, columns, stereonets and fossils) as optional points.

## Files on this page

| File | Size | What it is |
|---|---|---|
| `GeOsm_Colorado.osf` | 20 KB | The plugin: the "GeOsm geology" map style and a download folder for the maps. Start here. |
| `GeOsm_Colorado_geology.obf.zip` | 34 MB (80 MB unpacked) | Rock units, faults and fault markers, fossil summaries, rock order (unit above and below). The main map. |
| `GeOsm_Colorado_mines.obf.zip` | 8 MB (30 MB) | Add-on: mine and prospect symbols, mineral sites. |
| `GeOsm_Colorado_strike_dip.obf.zip` | 10 MB (34 MB) | Add-on: 32,056 strike and dip measurements from USGS and National Park Service maps. |
| `GeOsm_Colorado_ages.obf.zip` | 1 MB (2.5 MB) | Add-on: measured rock ages (USGS Geochron), with method and publication for each sample. |
| `GeOsm_Colorado_fossil_sites.obf.zip` | 0.9 MB (1.8 MB) | Add-on: fossil sites from the Paleobiology Database. Sites on protected land are flagged. |
| `GeOsm_Colorado_mineral_belt.obf.zip` | 15 KB (36 KB) | Add-on: outline of the Colorado Mineral Belt. |
| `GeOsm_Colorado_reference_images.osf` | 9 MB | Optional: 414 reference points in three tracks (photos, stereonets, columns), each with pictures. |
| `GeOsm_Colorado_fossil_pictures.osf` | 16 MB | Optional: 298 picture points on the fossil sites (photos, drawings and silhouettes of what was found). |
| `GeOsm_geology.render.xml` | 100 KB | The map style on its own, for a manual install. |
| `ATTRIBUTION.md` | | Sources, credits and licences. |
| `SHA256SUMS.txt` | | Checksums. |

## Which OsmAnd

GeOsm works in both Android builds of OsmAnd, and the steps below are the same in each.

| | OsmAnd | OsmAnd~ |
|---|---|---|
| Where to get it | Google Play, through the [official OsmAnd site](https://osmand.net) | [F-Droid](https://f-droid.org/packages/net.osmand.plus/) |
| Name in Android's "Open with" list | OsmAnd | OsmAnd~ |
| App folder (for copying files by hand) | `Android/data/net.osmand/files/` | `Android/data/net.osmand.plus/files/` |
| Tested with | 5.5.1 | 5.4.10 |

* If both are on the phone, each keeps its own maps, plugins and tracks. Install GeOsm in the
  one you use.
* F-Droid usually ships a new OsmAnd version some weeks after Google Play. Everything here,
  the reference pictures included, needs OsmAnd 5.4 or later, which both have.
* If you moved OsmAnd's storage to another place, copy files to the folder shown under
  Menu > Settings > OsmAnd settings > Data storage folder instead.
* On iPhone, get OsmAnd from the App Store through the [official OsmAnd site](https://osmand.net)
  and see [iPhone and manual install](#iphone-and-manual-install).

## Android (recommended route)

1. On the phone, download `GeOsm_Colorado.osf` and open it with OsmAnd (from the browser's
   download notice, or from the Files app: Download > tap the file > OsmAnd).
   OsmAnd asks before installing. You then see "New plugin added: GeOsm Colorado geology".
2. Menu > Maps & Resources > Downloads, section Extra maps > GeOsm geology > Colorado. Tap Download on "Colorado geology", and on the
   add-ons you want. OsmAnd unpacks them itself. This needs an internet connection.
3. Menu > Configure map > Map style > **GeOsm geology**.
4. Go to Colorado and zoom in. Tap a rock unit, a fault marker, a mine, a strike-and-dip symbol,
   a dated sample (clock symbol, from zoom 12), a fossil site or a mineral belt marker (both from zoom 11)
   to open its card; "Read full" opens the longer page.

With OsmAnd~ from F-Droid, open the file with OsmAnd~ in step 1; the rest is the same.

## Reference pictures (optional)

1. Download `GeOsm_Colorado_reference_images.osf` and open it with OsmAnd.
2. On the import screen tick My places, tap Continue, wait, then Close.
3. Menu > My places > Tracks: three tracks named `geology_co_reference_photos`, `..._stereonets`
   and `..._columns`. Show the ones you want; each can be switched on and off on its own.
   Tap a point to see its pictures.

## Fossil sites and their pictures

The fossil sites map shows where the Paleobiology Database records fossil finds. A site on federal or
National Park Service land has a blue-and-red marker and a magenta name, and its card starts with
"PROTECTED SITE": fossils there are protected by law. Elsewhere, check who owns the land before you collect.
Records that the database places only by county are not drawn as points. They show as a dotted outline of
the formation in that county, with one marker.

`GeOsm_Colorado_fossil_pictures.osf` is optional and adds pictures:

1. Download it and open it with OsmAnd. Tick My places, tap Continue, wait, then Close.
2. Menu > My places > Tracks: show the track `geology_co_fossil_pictures`. If it is not listed, restart OsmAnd.
3. Each picture point is named "Pictures: ..." and sits on its fossil site. Tap the spot and OsmAnd lists
   both; the "Pictures" one has the photos, drawings or silhouettes, with their credits. The pictures show
   what the fossils reported there look like. None was taken at the site.

Hide the track to see only the site markers. When you replace an older copy of the file, delete the old
track first.

## Planning a trip (works offline)

The GeOsm maps have no roads. To find places and get directions without a signal, also download
OsmAnd's own Colorado map before you go.

**Before you leave (with internet)**

1. Menu > Maps & Resources > Download maps > North America > United States > Colorado: download the map.
2. Install the GeOsm maps as above.
3. If you use the reference pictures, show their tracks (My places > Tracks). OsmAnd only searches the
   points of tracks that are shown on the map.

**Finding places**

* **Mines and mineral sites:** tap Search and type the name, for example "Fairday Mine". Results are sorted by
  distance from the map, so for a mine far away, move the map there first or tap Show more.
* **Faults:** search by name, for example "Sangre de Cristo".
* **Reference points** (classic localities, rock photos, columns, stereonets): search by name, for example
  "Great Unconformity", or a formation name such as "Fountain Formation".
* **Rock units** are not in Search: many units share a name. Find them on the map, or search a reference point named after the
  formation, then tap the unit's name on the map to open its card.

**Getting there**

* On any card, tap **Navigation**. OsmAnd sets the spot as your destination and routes from your position.
  To plan from somewhere else, tap From and pick a place.
* To plan a day with several stops, tap **Marker** (or **Add**, to save a favourite) on each card first, then
  add them as stops with the **+** next to "To" in the route screen.
* A rock unit as destination shows up under the nearest address, not its name. Save it as a favourite first if
  you want to keep the name.
* Routes end at the nearest road or track. For the last stretch to an outcrop, switch the profile to walking.

## Optional: LiDAR relief for your own area

OsmAnd's own terrain (hillshade and slope) is about 30 m per pixel, too coarse to show ledges,
hogbacks, landslide scarps or old mine dumps. USGS 3DEP has 1 m LiDAR elevation for all of
Colorado, but a statewide 1 m relief layer would be far too large to ship. You can make one for
the area you care about with [lidar2map](https://github.com/nico579/lidar2map), a free program
(GPL-3) that downloads the USGS data and writes a relief overlay OsmAnd can show under the geology.

**Size to expect:** up to about 0.35 MB per km² with the settings below (zooms 13 to 17); flat
plains come out at about half that. A 3 x 3 km area at Dinosaur Ridge came to 3.4 MB, so a
10 x 10 km area in the foothills is roughly 35 MB. Stopping at zoom 16
(`--zoom-max 16`) makes it less than half the size (1.4 MB for the same area).

### 1. Make the relief file (on a computer)

1. Get lidar2map: either the ready-made program for Windows, macOS or Linux from its
   [Releases page](https://github.com/nico579/lidar2map/releases), or the Python script
   (Python 3.12, then `git clone https://github.com/nico579/lidar2map`). The script sets up its
   own Python environment on first launch (about 650 MB, a few minutes, once).
   See its [Getting started](https://github.com/nico579/lidar2map/blob/main/docs/getting-started.md).
2. Find your area's corners in degrees: west, south, east, north (for example from
   [bboxfinder.com](http://bboxfinder.com) or by long-pressing two corners in OsmAnd).
   Keep it small to start; every 10 x 10 km is about 35 MB.
3. Run (with the program, replace `python lidar2map.py` by `lidar2map.exe` or `./lidar2map`):

   ```
   python lidar2map.py --lidar --provider us-tnm --zone-bbox W,S,E,N --shadings multi --file-formats sqlitedb --zoom-max 17
   ```

   For example, Dinosaur Ridge near Morrison:
   `--zone-bbox -105.215,39.665,-105.180,39.692`.

   * `--provider us-tnm` is USGS 3DEP 1 m through The National Map. No account or key is needed.
     It reads only the part of each USGS tile it needs (about 30 MB for the example).
   * `--shadings multi` is a hillshade lit from four directions, so ridges look right whatever
     their strike. lidar2map has other shadings (sky-view factor, local relief model) described in
     its [shadings guide](https://github.com/nico579/lidar2map/blob/main/docs/shadings.md).
   * `--zoom-max 17` matches the 1 m data. The default is 18, which is about four times
     larger and shows no more detail.
4. The file is written to `Documents/lidar2map/Projets/<area>/lidar/us/` and ends in
   `_multi_ombrage_z13-17.sqlitedb`. Rename it to something readable, for example
   `Dinosaur_Ridge_relief.sqlitedb`; OsmAnd lists it by file name.

If it stops with "Tile discovery unavailable", The National Map's search service is busy or down;
try again later.

### 2. Show it in OsmAnd (Android)

1. Copy the `.sqlitedb` file to the `tiles` folder in OsmAnd's app folder on the phone:
   `Android/data/net.osmand/files/tiles/` for OsmAnd, `Android/data/net.osmand.plus/files/tiles/`
   for OsmAnd~ (see [Which OsmAnd](#which-osmand)). With a USB cable from a computer is easiest; on
   Android 11 and later the phone's own file manager may not open the `Android/data` folder.
2. Menu > Plugins > turn on **Online maps** (the relief is stored on the phone; the plugin is just
   what lets OsmAnd show extra map layers, and nothing is downloaded).
3. Menu > Configure map > **Overlay map** > pick your file. Set the transparency slider near 50%
   so the rock colours show through the relief.
4. Keep Map style on GeOsm geology. The relief appears from zoom 13 inside your area.

To remove it, turn Overlay map off and delete the file from the `tiles` folder.

## iPhone and manual install

The plugin route has not been tested on iPhone. The manual route works without it:

1. Download the `.obf.zip` files you want. In the Files app, tap each zip to unpack it.
2. Open each `.obf` with OsmAnd (long-press > Share > OsmAnd).
3. Download `GeOsm_geology.render.xml` and open it with OsmAnd in the same way.
4. Configure map > Map style > GeOsm geology.

The reference pictures `.osf` can be opened the same way.

## Updating

OsmAnd does not mark these maps as out of date, and it doesn't update the plugin by itself.
When a new version is announced:

1. Download the new `GeOsm_Colorado.osf` and open it with OsmAnd. It replaces the plugin and the
   style; there is no need to delete the old one first.
2. Maps & Resources > Extra maps > GeOsm geology > Colorado. For each map that changed, tap its ⋮ menu >
   Download; the new file replaces the old one. A new add-on shows with a Download button.
3. Restart OsmAnd so the new style and the plugin icon are loaded.

If you used earlier test copies, delete them first, or OsmAnd loads both: in Maps & Resources > Local,
delete `Colorado_geology_2`, `Colorado_mines_2` and `Colorado_strike_dip_2`; under Plugins, delete any
older "GeOsm Colorado geology"; and delete the old `geology_co_reference_...` tracks in My places.

## Removing

Menu > Plugins > GeOsm Colorado geology > Delete. Then delete the GeOsm maps in
Maps & Resources > Local, and the reference and fossil picture tracks in My places > Tracks.

## Known limits

* If Configure map > Map magnifier is set well above 100%, faults and symbols draw several times their
  normal size and the map shows less detail than usual for the zoom. Set it back to 100%.
* OsmAnd 5.5 lists the `geology_` pictures in its Media library next to your own photos. Deleting one
  there also removes it from the geology points; importing the `.osf` again restores it.
* Fossil sites are where the Paleobiology Database places a record, which can be off by hundreds of
  metres or more. Each card says how well the site is located.

* Faults come from many source maps. Where two maps meet, their faults can stop at the edge and
  not line up (for example around Paradox Valley).
* Strike and dip covers the areas public datasets have measured: the Front Range, the upper Arkansas
  valley, the Golden and Boulder areas, and several national parks and monuments.
* Rock order on unit cards comes from Macrostrat's regional columns, a summary for the basin, not
  measured at that spot.
* Unit names and descriptions are as published by the source maps; the map is for orientation,
  not a substitute for the published sheets.
* The map covers Colorado only and stops at the state border.

## Credits

See `ATTRIBUTION.md`. In short: Macrostrat (CC BY 4.0), the U.S. Geological Survey and National
Park Service maps it compiles (public domain), USGS Quaternary fault, mine and mineral-site
data, USGS Geochron ages and the USGS mineral belt outline (public domain), the Paleobiology Database (CC0),
and the photographers and artists named for each picture (Wikimedia Commons and PhyloPic).

A relief layer you make yourself with lidar2map uses USGS 3D Elevation Program (3DEP) 1 m
elevation data (public domain, U.S. Geological Survey) and is made with lidar2map by nico579 (GPL-3).
Credit "USGS 3DEP" if you share pictures or files made from it.
