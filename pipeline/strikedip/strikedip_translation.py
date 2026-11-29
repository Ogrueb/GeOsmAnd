"""ogr2osm translation for the strike-and-dip add-on (orientation.py output).

kind=dip_point|strike|dip_tick|dip_bar|dip_triangle|dip_outline
(orientation and dip_label: the v15 tap square and label line, no longer built)
  -> geology=<kind>, geology:orientation, geology:strike, geology:dip, name,
     description (which ends with the source)
The point (dip_point) carries the full record; the drawn
pieces carry only their name, and the label line only the dip text.
"""
import ogr2osm


class StrikeDipTranslation(ogr2osm.TranslationBase):
    def filter_tags(self, attrs):
        if not attrs or "kind" not in attrs:
            return attrs
        g = lambda k: (attrs.get(k) or "").strip()
        kind = g("kind")
        if kind == "dip_label":
            return {"geology": "dip_label", "geology:dip": g("dip")}
        t = {"geology": kind, "name": g("name"), "geology:orientation": g("orientation")}
        if kind in ("orientation", "dip_point"):
            t.update({"geology:strike": g("strike"), "geology:dip": g("dip"),
                      "description": g("descrip")})
        if kind == "dip_point":
            # also a POI (OsmAndMapCreator indexes geological=outcrop): across the
            # phone rounds OsmAnd opened cards for POIs and area names, never for
            # plain map points or line labels. 06_build_obf.sh keeps this tag out
            # of the map section (POI_ONLY_TAGS), so other styles draw nothing
            # here; the geology style draws its own dot and dip label.
            t["geological"] = "outcrop"
        if kind in ("dip_triangle", "orientation"):
            t["area"] = "yes"
        if kind == "dip_outline":
            t["area"] = "no"     # a closed line, not an area
        return {k: v for k, v in t.items() if v}
