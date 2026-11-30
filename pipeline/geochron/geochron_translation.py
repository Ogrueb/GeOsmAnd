"""ogr2osm translation for ages.gpkg (prepare_geochron.py).

The GeoPackage columns already are the OSM tags (geology=dated_sample,
geological=outcrop, name, geochron:*, description, ref, website), so this only
drops empty values. geological=outcrop goes to the POI index only (taps open
the card); 06_build_obf.sh keeps it out of the map section, so other styles
draw nothing for these points.
"""
import ogr2osm


class GeochronTranslation(ogr2osm.TranslationBase):
    def filter_tags(self, attrs):
        if not attrs:
            return attrs
        return {k: v.strip() for k, v in attrs.items() if v and v.strip() and k not in ("fid", "ogc_fid")}
