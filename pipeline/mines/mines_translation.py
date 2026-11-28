"""ogr2osm translation for mines.gpkg (prepare_mines.py).

The GeoPackage columns already are the OSM tags, so this only drops empty
values. The main geology_translation.py passes such layers through
unchanged too (no 'kind' column), so mine_points and mine_areas can later be
added to units.gpkg without a new translation.
"""
import ogr2osm


class MinesTranslation(ogr2osm.TranslationBase):
    def filter_tags(self, attrs):
        if not attrs:
            return attrs
        return {k: v.strip() for k, v in attrs.items() if v and v.strip() and k not in ("fid", "ogc_fid")}
