"""ogr2osm translation: the stock geology tags plus the Qfaults tags.

Extends geology_translation.GeologyTranslation (unchanged) so the Qfaults
module needs no edit to the shared translation. Lines that 03c_qfaults.py
matched or added carry qf_* attributes; they become:

  fault:activity   historic | holocene | late_quaternary |
                   middle_late_quaternary | quaternary
  fault:age        the database's age text, e.g. "latest Quaternary"
  fault:slip_rate  e.g. "<0.2 mm/yr"
  fault:slip_sense e.g. "Normal"
  fault:qfaults_class  A | B
  ref:qfaults      e.g. "2307a"
  website          the USGS fault report
  source           "USGS Qfaults (public domain)" for Qfaults-only lines,
                   "Macrostrat ...; fault activity: USGS Qfaults" for matched ones
Use with: ogr2osm -t geology_translation_qfaults.py (05_to_osm.sh: QF_TRANSLATION).
"""
# imported as a module, not a class: ogr2osm takes the first TranslationBase
# subclass in this module's namespace, alphabetically, and GeologyTranslation
# would win over QfaultsTranslation
import geology_translation as _base

QF = {"qf_activity": "fault:activity", "qf_age": "fault:age", "qf_slip_rate": "fault:slip_rate",
      "qf_slip_sense": "fault:slip_sense", "qf_class": "fault:qfaults_class", "qf_ref": "ref:qfaults",
      "qf_url": "website"}


def cap(s):
    """First letter upper case, the rest as written."""
    return s[:1].upper() + s[1:] if s else s


class QfaultsTranslation(_base.GeologyTranslation):
    def filter_tags(self, attrs):
        if attrs and attrs.get("kind") == "fault_point":
            # tap point on a Quaternary fault (04_normalise.sh). geological=outcrop
            # is the stock POI type that makes OsmAndMapCreator index it, and a
            # POI is what OsmAnd opens a card for; the style draws its own marker
            g = lambda k: (attrs.get(k) or "").strip()
            q = bool(g("qf_source"))
            t = {"geology": "fault_point", "geological": "outcrop", "geology:tap": "fault",
                 "name": cap(g("name")) or ("Quaternary fault" if q else "Fault"),
                 "description": g("descrip"), "geology:certainty": g("certainty"),
                 "source": ("USGS Quaternary Fault and Fold Database (public domain)" if g("qf_source") == "qfaults"
                            else "Macrostrat (CC BY 4.0), source_id " + g("source_id")
                            + ("; fault activity: USGS Qfaults (public domain)" if q else ""))}
            for k, tag in QF.items():
                if g(k):
                    t[tag] = g(k)
            return {k: v for k, v in t.items() if v}
        t = super().filter_tags(attrs)
        if attrs and attrs.get("kind") in ("fault", "fold") and t.get("name"):
            t["name"] = cap(t["name"])     # Qfaults writes "unnamed fault near ..."
        if not attrs or attrs.get("kind") not in ("fault", "fold"):
            return t
        how = (attrs.get("qf_source") or "").strip()
        if not how:
            return t
        for k, tag in QF.items():
            v = (attrs.get(k) or "").strip()
            if v:
                t[tag] = v
        # the tap-card text ("Quaternary fault (USGS Qfaults); last movement ...") is
        # already in descrip, written by 03c_qfaults.py for matched and added lines
        if how == "qfaults":
            t["source"] = "USGS Quaternary Fault and Fold Database (public domain)"
        else:
            t["source"] = t.get("source", "Macrostrat (CC BY 4.0)") + "; fault activity: USGS Qfaults (public domain)"
        return t
