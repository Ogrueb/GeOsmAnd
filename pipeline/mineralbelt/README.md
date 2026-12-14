# Mineral belt add-on

`build_mineral_belt.py` writes `<Name>_mineral_belt_2.obf`: the outline of the Colorado
Mineral Belt. `build.py` runs it unless `--no-mineral-belt` is given, and it builds
nothing for a region the belt does not reach.

    python3 mineralbelt/build_mineral_belt.py colorado
    python3 mineralbelt/build_mineral_belt.py --bbox W S E N --name x

## Source

Wilson, A.B., 2017, Shapefile to accompany Colorado Mineral Belt revisited: U.S. Geological
Survey data release, https://doi.org/10.5066/F78S4N46 (public domain). The release holds
several published outlines of the belt; this add-on uses the one proposed by Wilson and Sims
(2003, Colorado mineral belt revisited, USGS Open-File Report 03-046), `Source =
Wilson_Sims_2002_proposed`. `COMB_outlines.zip` (22 kB) is downloaded once into
`raw/mineral_belt/`. If sciencebase.gov is unreachable, unzip it there yourself.

## What is in the file

| Object | Tags | Drawn |
|---|---|---|
| Edge of the belt, a line | `geology=mineral_belt`, `name`, `belt:certainty=certain` or `approximate` | teal on a white casing from z6, dashed where approximate; name along the line from z8 |
| Marker, a point about every 45 km along each edge | `geology=belt_point`, `geological=outcrop`, `geology:tap=belt`, `name`, `description`, `website` | boundary-stone icon on a teal dot from z11 |

The belt is stored as lines, never as an area: an overlay drawn as a tint would change the
unit colours under it. OsmAnd opens no card for a bare line, so the markers are the tap
targets. They are `geological=outcrop` points so that they are in the POI index, as in the
other add-ons, and `06_build_obf.sh` keeps that tag out of the map section, so other map
styles draw nothing. Markers start at z11: below that the newer OsmAnd engine titled the
card with the icon's name.

A build for a smaller box keeps the parts of the lines inside the box and the markers the
statewide build puts there.

The style's *Hide mineral belt* switch (Map rendering > Hide) turns it off.
`scripts/07f_verify_mineral_belt.sh` checks that every line and marker reached the file.
