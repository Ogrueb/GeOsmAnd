# Reference points

The `GeOsm_Colorado_reference_images.osf` file in each release adds a GPX layer of points whose
cards carry pictures: formation photos, regional stratigraphic columns, stereonets, cross-sections
and the map explanation. OsmAnd can't show local pictures on map features, only on waypoints
(see [osmand-notes.md](osmand-notes.md#pictures-on-waypoints-attached-media)), so the pictures
sit on points next to the features they illustrate. Code: `pipeline/refimages/`.

## Pictures

* **Drawn by the build** (`draw.py`): one regional column per Macrostrat column that reaches the
  state, one stereonet per USGS 7.5-minute quadrangle with at least 30 usable strike-and-dip
  measurements, and two keys (map symbols and time scale).
* **Sourced** (`sourced/`): 10 Wikimedia Commons photos of formations and classic sites, and 4
  crops from USGS map sheets (two cross-sections from the Fort Collins sheet, SIM 3399, and the
  correlation chart and unit list from Denver West, SIM 3000). Credits and licences are in
  `sourced/CREDITS.md`; they are resized only.

`catalogue.py` puts both into one catalogue: file, subject keys, position, caption, credit and licence.

## Where points go

* **Fixed points:** classic localities, each cross-section at both ends and the middle, the map
  explanation, and each stereonet at the centre of its measurements.
* **Subject points:** one per belt of a formation (its outcrops grouped together), at the label
  position of its largest polygon, plus one every 40 km along longer belts. The subjects are the
  photographed formations and every formation a regional column names and that is mapped inside that column.
  That places each column where its formations crop out.
* **Pictures per point** (up to 4, plus the key): pictures anchored at the point, then photos of
  the unit under it, then photos of units within 500 m, then the column for that spot.
* **Description:** the map unit under the point, what the point is for, which features the
  pictures matched and how far away, then each picture's caption, credit, licence and link.
* **Names and groups:** subject points are named after the subject and their quadrangle
  ("Morrison Formation (Eldorado Springs quad)"), because a group list shows names only. Each
  point joins the group of its subject, so the card's group list shows the other points for the
  same formation.

`place.py` takes the belt width, spacing and merge distance as options. The release uses the
default variant (10 km belts, 40 km spacing, 1 km merge). A sparse variant (20 km, 80 km, 2 km)
has about half the points. After clipping to the state border, Colorado v1 has 414 points.

## Known limits

* The photos carry no GPS, so their positions are estimates from the locality in each file's description.
* The Idaho Springs Formation photo matches no map unit (the maps call those rocks "felsic gneiss",
  "biotite gneiss" and so on), so it falls back to its own position.
* At Dinosaur Ridge the Morrison photo doesn't reach the track-site point, because the estimated
  position lies on mapped alluvium more than 500 m from Morrison outcrop.
* Full columns are 2,000 to 3,000 px tall and need a pinch to read on the phone.
