#!/usr/bin/env python3
"""Give each reference-point group its own OsmAnd icon (rc1 phone feedback: stars say nothing,
photos and columns both used the camera). Rewrites the <osmand:icon> of each waypoint by its colour
(colour = group, set in geology-refimages/pipeline/place.py) and copies everything else unchanged.

  python3 -I recolor_refpoints.py IN.osf OUT.osf
"""
import re, sys, zipfile
ICONS = {  # colour -> (group, icon)
    "#1565C0": ("formation photo", "special_photo_camera"),
    "#C62828": ("classic site", "tourism_viewpoint"),
    "#6A1B9A": ("cross-section line", "ford_stepping_stones"),
    "#2E7D32": ("map explanation", "information_map"),
    "#EF6C00": ("stereonet", "man_made_survey_point"),
    "#00838F": ("regional column", "barrier_cattle_grid"),
}
def fix(gpx):
    def wpt(m):
        w = m.group(0)
        c = re.search(r"<osmand:color>([^<]*)", w)
        if c and c.group(1).upper() in ICONS:
            w = re.sub(r"<osmand:icon>[^<]*", "<osmand:icon>" + ICONS[c.group(1).upper()][1], w)
        return w
    return re.sub(r"<wpt .*?</wpt>", wpt, gpx, flags=re.S)
src, dst = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
    for i in zi.infolist():
        data = zi.read(i.filename)
        if i.filename.endswith(".gpx"):
            data = fix(data.decode("utf-8")).encode("utf-8")
        zo.writestr(i, data, compress_type=i.compress_type)
print(dst)
