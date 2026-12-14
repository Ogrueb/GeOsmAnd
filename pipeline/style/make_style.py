#!/usr/bin/env python3
"""Write geology.render.xml, the field style for the Macrostrat geology OBF.

Generated because the 'Macrostrat colours' option needs one rule per web-safe
colour (216) and per fill strength. Edit the settings below, then run:
  python3 scripts/make_style.py > geology.render.xml
"""
V = ["00", "33", "66", "99", "cc", "ff"]
ALPHA = {"light": "40", "normal": "66", "strong": "A0"}   # fill opacity (hex) per strength
CLASS = {   # fill, outline
    "igneous": ("E8417A", "A0304F"),
    "metamorphic": ("A86BC9", "6A3E85"),
    "sedimentary": ("5AA0E0", "306A9E"),
    "unconsolidated": ("F2D16B", "A88B2E"),
    "unknown": ("A0A0A0", "707070"),
}
CLASSES = list(CLASS)


def fill_case(cond, rgb, outline):
    a = ALPHA
    return (f'\t\t\t\t<case {cond} color="#{a["normal"]}{rgb}" color_2="#99{outline}">\n'
            f'\t\t\t\t\t<apply_if geologyFill="light" color="#{a["light"]}{rgb}"/>\n'
            f'\t\t\t\t\t<apply_if geologyFill="strong" color="#{a["strong"]}{rgb}"/>\n'
            f'\t\t\t\t</case>\n')


def darker(rgb):
    return "".join("%02X" % int(int(rgb[i:i + 2], 16) * 0.6) for i in (0, 2, 4))


by_class = "".join(fill_case(f'additional="geology:class={c}"', *CLASS[c]) for c in CLASSES)
by_macro = "".join(fill_case(f'additional="geology:fill={r}{g}{b}"', (r + g + b).upper(), darker(r + g + b))
                   for r in V for g in V for b in V)
# mines add-on (<Name>_mines_2.obf): stock tags the mine features also carry,
# so stock OsmAnd shows them; this style draws its own symbol and turns the
# stock one off, so each site shows one icon
MINE_CLASSES = ["adit", "shaft", "prospect", "pit", "dump", "tailings_pond", "placer", "mill", "mine", "other"]
MINE_MARK = [f"mine:class={c}" for c in MINE_CLASSES] + [f"mrds:grade={g}" for g in "abcde"]   # OBF values are lower case
STOCK_MINE_PT = [("man_made", "adit"), ("man_made", "mineshaft"), ("historic", "mine"), ("geological", "outcrop"),
                 ("landuse", "quarry"), ("man_made", "spoil_heap")]
STOCK_MINE_AREA = [("landuse", "quarry"), ("man_made", "spoil_heap"), ("historic", "mine")]
ind = "\t\t\t"
stock_mine_pt_off = "".join(f'{ind}<case tag="{k}" value="{v}" additional="{m}" disable="true"/>\n'
                            for k, v in STOCK_MINE_PT for m in MINE_MARK)
stock_mine_area_off = "".join(f'{ind}<case tag="{k}" value="{v}" additional="{m}" disable="true"/>\n'
                              for k, v in STOCK_MINE_AREA for m in MINE_MARK)
# stock outcrop icon/label off on the fault tap points (they carry fault:activity)
FAULT_ACT = ["historic", "holocene", "late_quaternary", "middle_late_quaternary", "quaternary"]
# strike-and-dip points are outcrop POIs too (so taps open their card); the stock icon is off
SD_KINDS = ["bedding", "overturned", "vertical", "horizontal", "foliation", "strike_only"]
dip_outcrop_off = "".join(f'\t\t\t<case tag="geological" value="outcrop" additional="geology:orientation={x}" disable="true"/>\n'
                          for x in SD_KINDS)
fault_outcrop_off = '\t\t\t<case tag="geological" value="outcrop" additional="geology:tap=fault" disable="true"/>\n'
young_marks = "".join(
    f'\t\t\t<case minzoom="13" additional="fault:activity={x}" icon="outcrop" shield="red_round_shield" iconOrder="150" iconVisibleSize="14">\n'
    f'\t\t\t\t<apply_if minzoom="15" iconVisibleSize="18"/>\n\t\t\t</case>\n' for x in FAULT_ACT)
# measured-ages points (<Name>_ages_2.obf) are outcrop POIs too; the stock icon is off
AGE_KINDS = {   # geochron:kind: shield, label colour
    "formation": ("red_round_shield", "#B71C1C"),
    "metamorphic": ("purple_round_shield", "#6A1B9A"),
    "cooling": ("darkcyan_round_shield", "#00695C"),
    "depositional": ("orange_round_shield", "#BF4A00"),
    "other": ("gray_round_shield", "#555555"),
}
age_outcrop_off = "".join(f'\t\t\t<case tag="geological" value="outcrop" additional="geochron:kind={x}" disable="true"/>\n'
                          for x in AGE_KINDS)
# fossil sites (<Name>_fossil_sites_2.obf) are outcrop POIs too; the stock icon is off
# mineral belt markers (<Name>_mineral_belt_2.obf) are outcrop POIs too; the stock icon is off
belt_outcrop_off = '\t\t\t<case tag="geological" value="outcrop" additional="geology:tap=belt" disable="true"/>\n'
fossil_outcrop_off = "".join(f'\t\t\t<case tag="geological" value="outcrop" additional="{m}" disable="true"/>\n'
                             for m in ("fossil:precision=fine", "fossil:precision=approx", "fossil:area=unit", "fossil:area=county"))
age_icons = "".join(f'\t\t\t\t<case additional="geochron:kind={k}" shield="{sh}"/>\n' for k, (sh, _) in AGE_KINDS.items())
age_labels = "".join(f'\t\t\t<case additional="geochron:kind={k}" nameTag="geochron:label" textSize="10" textColor="{c}" '
                     f'textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="11" textOrder="150" textMinDistance="20"/>\n'
                     for k, (_, c) in AGE_KINDS.items())
hide_outcrop = "".join(f'\t\t\t<case tag="geological" value="outcrop" additional="geology:class={c}" disable="true"/>\n'
                       for c in CLASSES)

print(f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Geology (Macrostrat): field style for the Macrostrat geology OBF.
     Inherits OsmAnd's default style, so roads, trails, contours and POIs stay.
     Adds: semi-transparent unit fills in Macrostrat's own map colours (or by
     rock class), unit outlines, faults / fold axes / dikes, unit names at walking
     zoom; young faults (USGS Qfaults) drawn stronger; mine symbols from the
     mines add-on map. Our unit-point outcrop markers are hidden (tap the coloured area
     instead), so they no longer crowd climbing and other POI icons.
     Options appear under Configure map > Other map attributes (and Hide).
     OsmAnd lists the style by its file name, so it shows as "Geology".
     Generated by scripts/make_style.py.

     Geologic map data: Macrostrat (macrostrat.org), CC BY 4.0, compiled from
     USGS and NPS geologic maps: Kellogg et al. 2008 (USGS SIM 3000); Colton
     1976 (USGS I-855-G); Trimble and Machette 2003 (USGS I-856-H); NPS GRE
     2006 (Rocky Mountain National Park); and, where no detailed map exists,
     Tweto 1979 (Geologic map of Colorado, 1:500,000) and Horton et al. 2017
     (USGS DS 1052). Full list in README.md. -->
<renderingStyle name="Geology (Macrostrat)" depends="default" version="1">

	<renderingProperty attr="geologyColors" name="Geology colours" description="Colour geologic units with Macrostrat's map colours, or by rock class"
		type="string" possibleValues="class" defaultValueDescription="macrostrat" category="details"/>
	<renderingProperty attr="geologyFill" name="Geology fill strength" description="How strongly geologic units are tinted"
		type="string" possibleValues="light,strong" defaultValueDescription="normal" category="details"/>
	<renderingProperty attr="geologyMarkers" name="Geology unit markers" description="Show a marker inside each geologic unit (hidden by default; tap the coloured area instead)"
		type="boolean" possibleValues="" category="details"/>
	<renderingProperty attr="hideGeologyLabels" name="Hide geology labels" description="Hide geologic unit and fold names"
		type="boolean" possibleValues="" category="hide"/>
	<renderingProperty attr="hideGeologyLines" name="Hide faults and folds" description="Hide faults, fold axes and dikes"
		type="boolean" possibleValues="" category="hide"/>
	<!-- every hide* switch has category "hide", so OsmAnd lists it under
	     Configure map > Map rendering > Hide (v09: "details" put them elsewhere) -->
	<renderingProperty attr="hideMines" name="Hide mines" description="Hide mine and prospect symbols and mine dumps (mines add-on map)"
		type="boolean" possibleValues="" category="hide"/>
	<renderingProperty attr="hideMineProspects" name="Hide prospect pits" description="Hide the small prospect pits and mineral occurrences, keep adits, shafts and mines"
		type="boolean" possibleValues="" category="hide"/>
	<renderingProperty attr="hideStrikeDip" name="Hide strike and dip" description="Hide strike-and-dip symbols (bedding and foliation measurements)"
		type="boolean" possibleValues="" category="hide"/>
	<renderingProperty attr="hideDatedSamples" name="Hide dated samples" description="Hide measured rock ages (USGS Geochron samples, measured ages add-on map)"
		type="boolean" possibleValues="" category="hide"/>
	<renderingProperty attr="hideFossils" name="Hide fossil sites" description="Hide fossil sites and fossil areas (fossil sites add-on map, Paleobiology Database)"
		type="boolean" possibleValues="" category="hide"/>

	<renderingProperty attr="hideMineralBelt" name="Hide mineral belt" description="Hide the Colorado Mineral Belt outline and its markers (mineral belt add-on map)"
		type="boolean" possibleValues="" category="hide"/>

	<order>
		<switch area="true" point="false" objectType="3">
			<case tag="geology" value="unit" order="9"/>
			<case tag="geology" value="mine_feature" order="10"/>
			<case tag="geology" value="dip_triangle" order="30"/>
			<case tag="geology" value="orientation" order="31"/>
		</switch>
		<!-- above polygons and default lines (13), below roads and trails (35+) -->
		<switch area="false" point="false" objectType="2">
			<case tag="geology" value="fossil_area" order="24"/>
			<case tag="geology" value="mineral_belt" order="25"/>
			<case tag="geology" value="dike" order="27"/>
			<case tag="geology" value="fold" order="28"/>
			<case tag="geology" value="fault" order="29"/>
			<case tag="geology" value="strike" order="30"/>
			<case tag="geology" value="dip_tick" order="30"/>
			<case tag="geology" value="dip_bar" order="30"/>
			<case tag="geology" value="dip_label" order="30"/>
			<case tag="geology" value="dip_outline" order="30"/>
		</switch>
		<switch point="true">
			<case tag="geology" value="unit_point" order="128"/>
		</switch>
	</order>

	<polygon>
		<switch minzoom="6" tag="geology" value="unit" strokeWidth_2="1">
			<apply_if maxzoom="11" strokeWidth_2="0"/>
			<!-- Macrostrat's map colours unless "class" is chosen; a unit with no map
			     colour falls through to its rock class -->
			<switch geologyColors="class">
{by_class}			</switch>
{by_macro}{by_class}		</switch>
		<!-- mines add-on: dumps and tailings over the unit fill; pits keep OsmAnd's
		     quarry pattern and get an outline -->
		<switch hideMines="false" minzoom="13" tag="geology" value="mine_feature">
			<case additional="mine:class=dump" color="#808D6E63" color_2="#CC5D4037" strokeWidth_2="1"/>
			<case additional="mine:class=tailings_pond" color="#8090A4AE" color_2="#CC546E7A" strokeWidth_2="1"/>
			<case additional="mine:class=pit" color="#00FFFFFF" color_2="#CC6D4C41" strokeWidth_2="1"/>
			<case additional="mine:class=placer" color="#808D6E63" color_2="#CC5D4037" strokeWidth_2="1"/>
		</switch>
		<switch hideMines="true">
			<case tag="geology" value="mine_feature" disable="true"/>
{stock_mine_area_off}		</switch>
		<!-- foliation: filled triangle on the down-dip side -->
		<switch hideStrikeDip="false">
			<case minzoom="15" tag="geology" value="dip_triangle" color="#1A1A1A"/>
			<!-- invisible tap square around each symbol, carrying the record -->
			<case minzoom="15" tag="geology" value="orientation" color="#01FFFFFF"/>
		</switch>
	</polygon>

	<line>
		<!-- mineral belt add-on: the belt's edge as a teal line on a white casing, dashed
		     where the source draws it as uncertain. An outline, never a fill, so unit
		     colours stay. -->
		<switch hideMineralBelt="false">
			<switch minzoom="6" tag="geology" value="mineral_belt" color="#00695C" color_0="#E6FFFFFF" cap="ROUND">
				<case maxzoom="8" strokeWidth="2.4" strokeWidth_0="5"/>
				<case maxzoom="11" strokeWidth="2.8" strokeWidth_0="5.5"/>
				<case strokeWidth="3.2" strokeWidth_0="6"/>
				<apply_if additional="belt:certainty=approximate" pathEffect="10_6"/>
			</switch>
		</switch>
		<!-- fossil sites add-on: outlines of a formation's outcrop in the county a coarse PBDB
		     record names (never a fill, so unit colours stay). Dotted so it never reads as a
		     fault; magenta when protected; from z11 (at 9-10 a county's outcrop is a tangle) -->
		<switch hideFossils="false">
			<switch minzoom="11" tag="geology" value="fossil_area" color="#6D4C41" color_0="#B3FFFFFF" cap="ROUND" pathEffect="2_5">
				<case maxzoom="12" strokeWidth="1.6" strokeWidth_0="3.6"/>
				<case strokeWidth="2.2" strokeWidth_0="4.6"/>
				<apply_if additional="protected=yes" color="#D0007A"/>
			</switch>
		</switch>
		<switch hideGeologyLines="false">
			<switch minzoom="7" tag="geology" value="fault" color="#C8102E" cap="ROUND">
				<case maxzoom="12" strokeWidth="1.2"/>
				<case maxzoom="14" strokeWidth="2"/>
				<case strokeWidth="3"/>
				<!-- young faults (USGS Qfaults, stored from z9) drawn stronger: wider,
				     brighter, and the youngest with a yellow casing -->
				<apply_if maxzoom="12" additional="fault:activity=quaternary" strokeWidth="1.5"/>
				<apply_if minzoom="13" maxzoom="14" additional="fault:activity=quaternary" strokeWidth="2.4"/>
				<apply_if minzoom="15" additional="fault:activity=quaternary" strokeWidth="3.4"/>
				<apply_if maxzoom="12" additional="fault:activity=middle_late_quaternary" strokeWidth="1.6"/>
				<apply_if minzoom="13" maxzoom="14" additional="fault:activity=middle_late_quaternary" strokeWidth="2.6"/>
				<apply_if minzoom="15" additional="fault:activity=middle_late_quaternary" strokeWidth="3.6"/>
				<apply_if maxzoom="12" additional="fault:activity=late_quaternary" strokeWidth="2" color="#E3001B"/>
				<apply_if minzoom="13" maxzoom="14" additional="fault:activity=late_quaternary" strokeWidth="3" color="#E3001B"/>
				<apply_if minzoom="15" additional="fault:activity=late_quaternary" strokeWidth="4" color="#E3001B"/>
				<apply_if maxzoom="12" additional="fault:activity=holocene" strokeWidth="2.4" color="#FF0000" color_0="#B3FFD600" strokeWidth_0="5"/>
				<apply_if minzoom="13" maxzoom="14" additional="fault:activity=holocene" strokeWidth="3.4" color="#FF0000" color_0="#B3FFD600" strokeWidth_0="6.5"/>
				<apply_if minzoom="15" additional="fault:activity=holocene" strokeWidth="4.6" color="#FF0000" color_0="#B3FFD600" strokeWidth_0="8"/>
				<apply_if maxzoom="12" additional="fault:activity=historic" strokeWidth="2.4" color="#FF0000" color_0="#B3FFD600" strokeWidth_0="5"/>
				<apply_if minzoom="13" maxzoom="14" additional="fault:activity=historic" strokeWidth="3.4" color="#FF0000" color_0="#B3FFD600" strokeWidth_0="6.5"/>
				<apply_if minzoom="15" additional="fault:activity=historic" strokeWidth="4.6" color="#FF0000" color_0="#B3FFD600" strokeWidth_0="8"/>
				<apply_if additional="geology:certainty=approximate" pathEffect="12_4"/>
				<apply_if additional="geology:certainty=concealed" pathEffect="3_4" color="#B0C8102E"/>
			</switch>
			<switch minzoom="7" tag="geology" value="fold" color="#8E24AA" cap="ROUND">
				<case maxzoom="12" strokeWidth="1.2"/>
				<case maxzoom="14" strokeWidth="2"/>
				<case strokeWidth="2.6"/>
				<apply_if additional="geology:fold=syncline" pathEffect="14_3_3_3"/>
				<apply_if additional="geology:certainty=concealed" pathEffect="3_4" color="#B08E24AA"/>
			</switch>
			<case minzoom="13" tag="geology" value="dike" color="#5D4037" strokeWidth="1.2" cap="ROUND">
				<apply_if minzoom="15" strokeWidth="1.8"/>
				<apply_if additional="geology:certainty=concealed" pathEffect="3_4"/>
			</case>
		</switch>
		<!-- strike and dip from z15: real geometry built in the pipeline (40 m strike
		     line, 12 m dip tick), so it turns with the map in compass mode.
		     A thin white casing keeps it readable over any fill. -->
		<switch hideStrikeDip="false">
			<switch minzoom="15" tag="geology" color="#1A1A1A" color_0="#99FFFFFF" cap="BUTT">
				<case value="strike" strokeWidth="2" strokeWidth_0="4">
					<apply_if minzoom="17" strokeWidth="2.6" strokeWidth_0="5"/>
				</case>
				<case value="dip_tick" strokeWidth="2" strokeWidth_0="4">
					<apply_if minzoom="17" strokeWidth="2.6" strokeWidth_0="5"/>
				</case>
				<case value="dip_bar" strokeWidth="2" strokeWidth_0="4">
					<apply_if minzoom="17" strokeWidth="2.6" strokeWidth_0="5"/>
				</case>
			</switch>
			<!-- foliation triangle outline: OsmAnd skips small polygons on the
			     phone (v18: the filled triangle only from z20), lines always draw -->
			<!-- wide at z15 to 17 so the small triangle reads as filled there (v21:
			     hollow at z16 and z17, the fill itself only draws from z18) -->
			<case minzoom="15" tag="geology" value="dip_outline" color="#1A1A1A" strokeWidth="4" cap="ROUND" join="ROUND">
				<apply_if minzoom="17" strokeWidth="5"/>
				<apply_if minzoom="18" strokeWidth="2"/>
			</case>
			<!-- v15 add-on only: invisible line that carried the dip label -->
			<case minzoom="17" tag="geology" value="dip_label" color="#01FFFFFF" strokeWidth="1"/>
		</switch>
	</line>

	<point>
		<!-- mines add-on: one symbol per site. The stock icon for the same object
		     (adit, mineshaft, historic mine, outcrop...) is turned off. -->
		<switch>
{stock_mine_pt_off}		</switch>
		<!-- OSM's own adits and shafts (OsmAnd's base map) in the same brown dot,
		     so every mine icon on the map looks alike (v12: stock adits had no dot) -->
		<switch shield="brown_round_shield" iconVisibleSize="24">
			<case minzoom="15" tag="man_made" value="adit" icon="man_made_adit" iconOrder="60"/>
			<case minzoom="15" tag="man_made" value="mineshaft" icon="man_made_mineshaft" iconOrder="60"/>
		</switch>
		<switch hideMines="false">
			<!-- same look as OsmAnd's own mines (icon on a brown dot, 24 px), so
			     these match the OSM mines nearby. Thinned by zoom: 13 mines only; 14 adds
			     mills, placers and MRDS producers; 15 adits, shafts, pits, dumps and
			     tailings; prospects and other mineral sites from 16 -->
			<switch tag="geology" value="mine_feature" shield="brown_round_shield" iconVisibleSize="24">
				<case minzoom="15" additional="mine:class=shaft" icon="man_made_mineshaft" iconOrder="60"/>
				<case minzoom="15" additional="mine:class=adit" icon="man_made_adit" iconOrder="60"/>
				<case minzoom="13" additional="mine:class=mine" icon="historic_mine" iconOrder="61"/>
				<case minzoom="14" additional="mine:class=mill" icon="historic_mine" iconOrder="62"/>
				<case minzoom="14" additional="mine:class=placer" icon="historic_mine" iconOrder="62"/>
				<case minzoom="15" additional="mine:class=pit" icon="historic_mine" iconOrder="63"/>
				<case minzoom="15" additional="mine:class=dump" icon="historic_mine" iconOrder="64"/>
				<case minzoom="15" additional="mine:class=tailings_pond" icon="historic_mine" iconOrder="64"/>
				<switch hideMineProspects="false">
					<case minzoom="16" additional="mine:class=prospect" icon="historic_mine" iconVisibleSize="20" iconOrder="230"/>
					<case minzoom="16" additional="mine:class=other" icon="historic_mine" iconVisibleSize="20" iconOrder="230"/>
				</switch>
			</switch>
			<!-- MRDS sites with no topo symbol nearby: producers from z14, the rest from z16 -->
			<switch tag="geology" value="mineral_site" shield="brown_round_shield" iconVisibleSize="24">
				<case minzoom="14" additional="mine:status=producer" icon="historic_mine" iconOrder="62"/>
				<case minzoom="14" additional="mine:status=past_producer" icon="historic_mine" iconOrder="62"/>
				<case minzoom="14" additional="mine:status=plant" icon="historic_mine" iconOrder="62"/>
				<switch hideMineProspects="false">
					<case minzoom="16" icon="historic_mine" iconVisibleSize="20" iconOrder="231"/>
				</switch>
			</switch>
		</switch>
		<!-- hide the outcrop icon on our own unit points (real OSM outcrops have no
		     geology:class, so they keep theirs); geologyMarkers brings back a small
		     marker that gives way to climbing and other POI icons -->
		<!-- Quaternary fault tap points: a small red marker on the fault, from z13.
		     The stock outcrop icon on the same point is turned off. -->
		<switch hideGeologyLines="false" tag="geology" value="fault_point">
			<!-- Quaternary faults: red, from z13 -->
{young_marks}			<!-- other faults: grey, from z15 -->
			<case minzoom="15" icon="outcrop" shield="gray_round_shield" iconVisibleSize="16" iconOrder="160"/>
		</switch>
		<switch geologyMarkers="false">
{fault_outcrop_off}{dip_outcrop_off}{age_outcrop_off}{fossil_outcrop_off}{belt_outcrop_off}{hide_outcrop}			<case tag="geology" value="unit_point" disable="true"/>
		</switch>
		<switch geologyMarkers="true">
{fault_outcrop_off}{dip_outcrop_off}{age_outcrop_off}{fossil_outcrop_off}{belt_outcrop_off}{hide_outcrop}			<case minzoom="15" tag="geology" value="unit_point" icon="outcrop" iconVisibleSize="16" iconOrder="220"/>
		</switch>
		<!-- strike and dip: a small dot at each measurement. It is what makes the
		     measurement tappable (OsmAnd opens a card only from a drawn icon or
		     point label; v18: tap squares and text along lines did nothing) and
		     the anchor for the dip label -->
		<switch hideStrikeDip="false">
			<!-- OsmAnd's small black bollard dot, the smallest stock icon: it sits on
			     the junction of strike line and tick without covering them -->
			<case minzoom="15" tag="geology" value="dip_point" icon="barrier_small_black_4" iconVisibleSize="4" iconOrder="230">
				<apply_if minzoom="16" icon="barrier_small_black_3"/>
				<apply_if minzoom="18" icon="barrier_small_black_2"/>
			</case>
		</switch>
		<switch hideStrikeDip="true">
			<case tag="geology" value="dip_point" disable="true"/>
		</switch>
		<!-- measured ages add-on: a clock on a dot coloured by the kind of age
		     (formation, metamorphic, cooling, maximum depositional, other) from
		     z12, the age as a label from z13. The point is an outcrop POI, so a
		     tap opens its card; the stock outcrop icon is turned off above. -->
		<switch hideDatedSamples="false">
			<switch minzoom="12" tag="geology" value="dated_sample" icon="craft_clockmaker" iconVisibleSize="16" iconOrder="150">
				<apply_if minzoom="14" iconVisibleSize="20"/>
{age_icons}			</switch>
		</switch>
		<switch hideDatedSamples="true">
			<case tag="geology" value="dated_sample" disable="true"/>
		</switch>
		<!-- fossil sites add-on (PBDB): OsmAnd's palaeontological-site icon. Protected sites
		     (PBDB FED or NPS) on the blue shield with a red rim, others green (OsmAnd's
		     shields have no magenta; red, brown, purple, teal and blue are in use).
		     Sites from z11; one marker per fossil area from z11 (below 11 the newer engine
		     titled a marker's card with the icon name). Ahead of mines (iconOrder 62). -->
		<switch hideFossils="false">
			<switch tag="geology" value="fossil_area_marker" icon="palaeontological_site" shield="green_round_shield" iconOrder="48">
				<case minzoom="11" additional="protected=yes" shield="blue_red_round_shield" iconVisibleSize="20"/>
				<case minzoom="11" iconVisibleSize="20"/>
			</switch>
			<switch tag="geology" value="fossil_site" icon="palaeontological_site" shield="green_round_shield" iconOrder="50">
				<case minzoom="11" additional="protected=yes" shield="blue_red_round_shield" iconVisibleSize="18">
					<apply_if minzoom="14" iconVisibleSize="24"/>
				</case>
				<case minzoom="11" iconVisibleSize="18">
					<apply_if minzoom="14" iconVisibleSize="24"/>
				</case>
			</switch>
		</switch>
		<switch hideFossils="true">
			<case tag="geology" value="fossil_site" disable="true"/>
			<case tag="geology" value="fossil_area_marker" disable="true"/>
		</switch>
		<!-- mineral belt add-on: markers along the belt's edge are the tap targets (a bare
		     line opens no card). From z11: below that the newer engine titled the card
		     with the icon's name. Ahead of mines (iconOrder 62). -->
		<switch hideMineralBelt="false">
			<case minzoom="11" tag="geology" value="belt_point" icon="historic_boundary_stone" shield="darkcyan_round_shield" iconOrder="40" iconVisibleSize="22"/>
		</switch>
		<switch hideMineralBelt="true">
			<case tag="geology" value="belt_point" disable="true"/>
		</switch>
	</point>

	<text>
		<!-- Quaternary faults: name along the line from z13. OsmAnd opens a card
		     only for a drawn label or icon (v12: invisible areas and bare lines
		     are not tappable), so the label is what makes the fault tappable -->
		<switch hideGeologyLines="false" minzoom="13" tag="geology" value="fault">
			<case additional="fault:activity=historic" nameTag="" textOnPath="true" textSize="11" textColor="#B71C1C" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="-7" textOrder="190" textMinDistance="150"/>
			<case additional="fault:activity=holocene" nameTag="" textOnPath="true" textSize="11" textColor="#B71C1C" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="-7" textOrder="190" textMinDistance="150"/>
			<case additional="fault:activity=late_quaternary" nameTag="" textOnPath="true" textSize="10" textColor="#B71C1C" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="-6" textOrder="191" textMinDistance="150"/>
			<case additional="fault:activity=middle_late_quaternary" nameTag="" textOnPath="true" textSize="10" textColor="#B71C1C" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="-6" textOrder="192" textMinDistance="150"/>
			<case additional="fault:activity=quaternary" nameTag="" textOnPath="true" textSize="10" textColor="#B71C1C" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="-6" textOrder="192" textMinDistance="150"/>
		</switch>
		<switch hideGeologyLabels="true">
			<case tag="geology" value="unit" disable="true"/>
			<case tag="geology" value="fold" disable="true"/>
		</switch>
		<switch hideStrikeDip="true">
			<case tag="geology" value="dip_label" disable="true"/>
			<case tag="geology" value="dip_point" disable="true"/>
		</switch>
		<!-- measured ages: "1.71 Ga" under the icon from z13, in the colour of its kind;
		     the card title (name) is not drawn -->
		<switch hideDatedSamples="true">
			<case tag="geology" value="dated_sample" disable="true"/>
		</switch>
		<switch minzoom="13" tag="geology" value="dated_sample">
{age_labels}		</switch>
		<!-- fossil sites: area names from z11, site names from z14; magenta when protected -->
		<switch hideFossils="true">
			<case tag="geology" value="fossil_site" disable="true"/>
			<case tag="geology" value="fossil_area" disable="true"/>
			<case tag="geology" value="fossil_area_marker" disable="true"/>
		</switch>
		<switch tag="geology" value="fossil_area_marker" nameTag="" textSize="11" textBold="true" textColor="#4E342E" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="12" textOrder="120" textWrapWidth="18">
			<case minzoom="11" additional="protected=yes" textColor="#A0005E"/>
			<case minzoom="11"/>
		</switch>
		<switch tag="geology" value="fossil_site" nameTag="" textSize="10" textColor="#4E342E" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="11" textOrder="130" textWrapWidth="16">
			<case minzoom="14" additional="protected=yes" textColor="#A0005E"/>
			<case minzoom="14"/>
		</switch>
		<!-- mineral belt: its name along the line from z8; the markers carry no label -->
		<switch hideMineralBelt="true">
			<case tag="geology" value="mineral_belt" disable="true"/>
			<case tag="geology" value="belt_point" disable="true"/>
		</switch>
		<case minzoom="8" tag="geology" value="mineral_belt" nameTag="" textOnPath="true" textSize="12" textBold="true" textColor="#004D40" textHaloRadius="2" textHaloColor="#E6FFFFFF" textDy="-8" textOrder="110" textMinDistance="250"/>
		<!-- mines: the name once, from our symbol; the stock objects' names are off.
		     Every text rule names its tag (nameTag): a rule without one is tried
		     on every text tag, which drew descriptions and "mine_dump" in v09 -->
		<switch>
{stock_mine_pt_off}		</switch>
		<switch hideMines="true">
			<case tag="geology" value="mine_feature" disable="true"/>
			<case tag="geology" value="mineral_site" disable="true"/>
		</switch>
		<switch hideMineProspects="true">
			<case tag="geology" value="mine_feature" additional="mine:class=prospect" disable="true"/>
			<case tag="geology" value="mineral_site" disable="true"/>
		</switch>
		<switch minzoom="15" tag="geology" value="mine_feature">
			<case additional="mine:class=prospect" disable="true"/>
			<case nameTag="" textSize="11" textColor="#4E342E" textHaloRadius="2" textHaloColor="#CCFFFFFF" textDy="12"
				textWrapWidth="14" textOrder="140" textMinDistance="40"/>
		</switch>
		<switch minzoom="16" tag="geology" value="mineral_site">
			<case nameTag="" textSize="11" textColor="#4E342E" textHaloRadius="2" textHaloColor="#CCFFFFFF" textDy="12"
				textWrapWidth="14" textOrder="140" textMinDistance="40"/>
		</switch>
		<!-- the tap square's name shows on tap, not on the map -->
		<case tag="geology" value="orientation" disable="true"/>
		<!-- the unit point's name is already on the polygon label -->
		<switch>
{fault_outcrop_off}{dip_outcrop_off}{age_outcrop_off}{fossil_outcrop_off}{belt_outcrop_off}			<case tag="geology" value="fault_point" disable="true"/>
			<case tag="geology" value="dated_sample" disable="true"/>
{hide_outcrop}			<case tag="geology" value="unit_point" disable="true"/>
			<case tag="geology" value="fault" disable="true"/>
			<case tag="geology" value="dike" disable="true"/>
		</switch>
		<!-- low priority (high textOrder) so road, trail, peak and POI labels win -->
		<!-- from z13, and closer together: OsmAnd opens the unit card from its
		     name label (v12), so each unit needs a label in reach -->
		<switch minzoom="13" tag="geology" value="unit">
			<!-- geology:label is the abbreviated name (Fm, Mbr, Ss...), cut to 36 characters -->
			<case nameTag="geology:label" textSize="11" textColor="#3B2A1A" textHaloRadius="2" textHaloColor="#CCFFFFFF"
				textWrapWidth="16" textOrder="230" textMinDistance="40"/>
		</switch>
		<switch minzoom="14" tag="geology" value="fold">
			<case nameTag="" textOnPath="true" textSize="10" textColor="#6A1B9A" textHaloRadius="2" textHaloColor="#CCFFFFFF"
				textDy="-6" textOrder="231" textMinDistance="120"/>
		</switch>
		<!-- dip label ("64°") along the invisible down-dip line, past the tick;
		     lowest priority, so trail, peak and POI labels win -->
		<!-- from z17 (v06 phone test: at z16 the numbers showed at a zoom where
		     the symbols did not yet) -->
		<!-- dip label ("64°") centred on the measurement's dot (v21 request), from z16 (v18: the
		     symbols show from z16 on the phone); lowest priority -->
		<switch minzoom="16" tag="geology" value="dip_point">
			<case nameTag="geology:dip" textSize="11" textColor="#1A1A1A" textHaloRadius="2" textHaloColor="#E6FFFFFF"
				textDy="-11" textOrder="232" textMinDistance="4"/>
		</switch>
		<switch minzoom="17" tag="geology" value="dip_label">
			<case nameTag="geology:dip" textOnPath="true" textSize="11" textColor="#1A1A1A" textHaloRadius="2" textHaloColor="#E6FFFFFF"
				textOrder="232" textMinDistance="4"/>
		</switch>
	</text>

</renderingStyle>''')
