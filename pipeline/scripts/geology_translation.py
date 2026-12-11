"""ogr2osm translation: Macrostrat units and lines -> OSM tags for OsmAnd.

Polygons (kind=unit)        -> geology=unit + attributes; the full text is in
                               'description' ("age | lith | strat_name | descrip"),
                               which OsmAnd shows under Details on tap
Lines (kind=fault|fold|dike)-> geology=fault|fold|dike, geology:fold,
                               geology:certainty, geology:overturned
Points (kind=unit_point)    -> geology=unit_point + the same attributes (only
                               with POINTS=1). With POI_FALLBACK on they also
                               get geological=outcrop, so stock OsmAnd indexes
                               them as POIs (POI index only: 06_build_obf.sh
                               keeps the tag out of the map section). Env GEOLOGY_POI_FALLBACK=0 turns
                               that off.
Tags shared with the field style: geology:class, geology:fill, geology:label.
"""
import os
import ogr2osm
from short_label import short_label   # shared with the strike-and-dip build

POI_FALLBACK = os.environ.get("GEOLOGY_POI_FALLBACK", "1") != "0"


class GeologyTranslation(ogr2osm.TranslationBase):
    def filter_tags(self, attrs):
        if not attrs or "kind" not in attrs:
            return attrs  # relation members etc.
        g = lambda k: (attrs.get(k) or "").strip()
        if g("kind") in ("fault", "fold", "dike"):
            t = {
                "geology": g("kind"),
                "name": g("name"),
                "geology:fold": g("fold"),
                "geology:overturned": g("overturned"),
                "geology:certainty": g("certainty"),
                "description": g("descrip"),
                "source": "Macrostrat (CC BY 4.0), source_id " + g("source_id"),
            }
            return {k: v for k, v in t.items() if v}
        t = {
            "geology": g("kind"),
            "name": g("name"),
            "strat_name": g("strat_name"),
            "age": g("age"),
            "age:ma": g("age_ma"),
            "lith": g("lith"),
            "descrip": g("descrip"),
            "geology:class": g("geology_class"),
            "geology:color": g("color"),
            "geology:fill": g("fill"),
            # abbreviated name drawn on the map by the field style; tap shows 'name'
            "geology:label": short_label(g("name")) if g("name") else "",
            "ref:macrostrat": g("map_id"),
            # PBDB summary for the unit's formation (03c_fossils.py); no locations
            "fossils": g("fossils"),
            "fossils:genera": g("fossils_genera"),
            "fossils:collections": g("fossils_n"),
            "source": "Macrostrat (CC BY 4.0), " + (g("source_map") or "source_id " + g("source_id")),
        }
        parts = [t["age"], t["lith"], t["strat_name"], t["descrip"]]
        if g("scale") == "medium":
            parts.append("Mapped at state scale (about 1:500,000), so boundaries are approximate")
        if g("strat_order"):
            # unit above, unit below, thickness, from Macrostrat's regional
            # column (03f_strat_order.py); already " | " separated
            parts.append(g("strat_order"))
        if t["fossils"]:
            # what has been found in this formation across the region (PBDB), never
            # where; worded as a record, not an invitation to collect
            n = int(t["fossils:collections"] or 0)
            # genera get a sentence of their own: in brackets after the list they
            # read as examples of the last group only ("bird tracks (e.g. Inoceramus)")
            f = "Fossils known from this formation in the region: " + t["fossils"].replace("; ", ", ") + "."
            if t["fossils:genera"]:
                f += " Genera found include " + t["fossils:genera"].replace("; ", ", ") + "."
            f += f" Based on {n} PBDB collection{'s' if n != 1 else ''}" + (", few records." if n < 4 else ".")
            parts.append(f)
        t["description"] = " | ".join(p for p in parts if p)
        if t["geology"] == "unit":
            # polygons keep the text in 'description' only; a second copy in
            # 'descrip' doubled the state-wide file size
            del t["descrip"]
        if POI_FALLBACK and t["geology"] == "unit_point":
            t["geological"] = "outcrop"
        return {k: v for k, v in t.items() if v}
