# What we learned about OsmAnd while building GeOsmAnd

Notes for anyone making custom OsmAnd maps, styles or plugins. They come from reading OsmAnd's
source code (Android master and the r5.4 branch, OsmAnd-core and the legacy renderer, November 2026)
and from testing on OsmAnd~ 5.4.10 (F-Droid) on a phone and OsmAnd 5.5.1 in an Android 9 emulator.
Other versions may differ.

## Tap cards

**Only tags that OsmAnd's built-in POI dictionary knows get a row.** All tags of a tapped object
reach the card, but a row is shown only if the key is in the app's `poi_types.xml`. Custom tags
such as `age`, `lith` or `fault:slip_rate` are stored in the OBF and silently dropped from the
card. Registering a tag in your `rendering_types.xml` only stores it; neither an OBF nor a style
can add to the app's dictionary.

**Known keys get OsmAnd's fixed, translated label and position.** Useful ones: `ref`
("Reference", near the top), `website`, `short_name`, `genus`, `operator`, `start_date`/`end_date`,
`depth`, `ele`. `origin` didn't show on 5.4. `rock` shows as "Natural: Rock".

**`description` is one row, but newlines survive.** "Label: value" lines in your own order
work. Long rows are cut at about 10 lines, and Description is always the last row.

**The article route: `short_description` plus `content`.** Any tapped object with a
`short_description` tag gets that text as a collapsible row and a **Read full article** button.
The button opens OsmAnd's Wikipedia reader, titled with the object's name, showing the `content`
tag as HTML (with OsmAnd's stylesheet and night mode). It doesn't need a `.wiki.obf` file, the
Wikipedia plugin or the paid build. The plain Description row is hidden once `short_description`
exists, so you can leave `description` out and save space. One downside: the reader also has a
"Read on Wikipedia" button that opens a Wikipedia page by name.

**Pictures in article pages: only data URIs work offline.** Relative paths, full local paths,
CSS backgrounds and a stylesheet in the travel folder all show a missing-image icon. Linked
https images are cached (50 MB cache) but need the internet the first time. Diagrams need their own
opaque light background: the reader can be dark grey in night mode, and black text on a
transparent SVG becomes invisible.

**GPX waypoint cards are different.** On 5.4, custom `<extensions>` tags did not show as rows,
but waypoints get the attached-media route below.

## Tapping at all

* OsmAnd opens a card only from a **drawn icon or a label on a point**. Invisible shapes and labels
  along invisible lines don't respond. Small polygons may be skipped on the phone until high zoom.
* For a reliable tap target, make the point a POI type whose cards always open (we use an outcrop
  POI) and hide its stock icon in the style. Our strike-and-dip symbols are pre-rotated line
  geometry, with a tiny dot point carrying the dip number as its label.
* Mines are found through the POI index, which keeps only known keys (`website`, `ref`,
  `description`, `short_description`, `content`). Storing page text in the POI index only
  (`map="false"`) saves space, but cards at zoom 15 to 16 then lost the page.

## Styles

* **Importing a `.render.xml` with the same file name doesn't reliably replace the copy OsmAnd is
  using.** We lost several test rounds drawing with an old style. Give every test style a new file
  name, delete the old one first, or ship the style inside a plugin (`.osf`), whose re-import does
  replace it.
* The 5.4 default style drops polygons smaller than about 75 px at low zoom, which thins small
  units. Check `ignorePolygonArea` if that matters.

## Zoom levels and basemaps

* There is no "basemap only below zoom 8" rule. Detailed (non-basemap) files are drawn at every
  zoom where the file stores a level, in both the OpenGL engine and the legacy renderer.
  "basemap" in a map section name gives no extra low-zoom rights; basemap objects are just dropped
  above zoom 11. A separate overview file isn't needed, and installing one alongside draws the
  fills twice (darker) at the overlapping zooms.
* Nothing is drawn below the lowest stored level (zoom 6 with `mapZooms="6-8;9-10;..."`).

## Plugins (`.osf`)

An `.osf` is a zip with an `items.json`. It can carry a plugin (name, description, icon, image),
map styles, OBF maps, travel OBFs, attached media, GPX tracks and a **download folder with links**
(`DOWNLOADS`), which appears under Maps & Resources > Extra maps. The current OsmAnd-iOS source
imports the same item types, but we haven't tested iOS.

What we found:

* **Thin plugin, hosted maps.** Put the style, icon and download links in the plugin (about
  100 KB) and host the OBFs as `.obf.zip` files with direct HTTPS links. GitHub Release assets work
  (redirect included); Google Drive's warning page for large files breaks in-app downloads.
  OsmAnd unzips on download, so users fetch less than half the OBF size.
* **Fat plugins cost about 3x the storage.** OsmAnd copies the whole `.osf` to `files/temp/`
  before unpacking and leaves the copy there.
* **Downloaded file names drop a trailing `_2`.** `Colorado_mines_2.obf.zip` was saved as
  `Colorado_mines.obf`. Use distinct names so hand-copied files don't load twice.
* **Updates are manual.** Re-importing a plugin with a higher `version` replaces it cleanly, but
  already downloaded maps are not flagged as outdated; users tap Download again.
* **Icons are tinted**: use a white shape on a transparent background, or it shows as a grey
  square. When a plugin replaces an older copy with the same `pluginId`, the "New plugin added"
  dialog shows the old icon until OsmAnd restarts.
* An item with `subtype: other` (to fill your own folder) is skipped by a plain import.

## Pictures on waypoints (attached media)

OsmAnd 5.4 added attached media: a GPX waypoint (or favourite) with
`<link href="osmand://media/NAME.jpg">` gets a **Media** row whose picture opens full screen,
offline. The file is stored once in OsmAnd's `media/` folder, and any number of points can link
to it. An `.osf` can carry the GPX and the pictures together; tick My Places on import. Map
features (units, faults, mines) can't show local pictures this way. The `media/` folder is shared
with the user's own photo notes, so prefix your file names. Keep a margin in pictures: wide
captions were cut at the edge.

The card's online "Media" / "Online photos" row is no use offline, and each tap sends the location
to osmand.net.

## Links from article pages

The article reader passes non-http links to Android, so a `geo:` link opens a map app. On the phone,
Android asks which app to use, and OsmAnd then moves the map behind the article to the spot with a
generic "Location" card, not the waypoint's own card. `geo:0,0?q=LAT,LON(Name)` titles that card
with the name; plain `geo:LAT,LON` uses the nearest address.

## Size rules of thumb (Colorado, about 49,500 unit polygons)

* 1 KB added to every unit page costs about 36 to 50 MB in the OBF, since there is little sharing
  between polygons. Put diagrams on fewer objects, or store pages only at zoom 15 and closer
  (text stored for each zoom band is otherwise stored twice).
* Map-level text compresses poorly; POI-index copies are gzipped (about 0.4 bytes per byte).
* A 1,200 px JPEG for attached media is about 60 to 120 KB, stored once however many points use it.
