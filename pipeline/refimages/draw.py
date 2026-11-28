#!/usr/bin/env python3
"""Tier 1 drawings for the reference points: symbol key, regional columns, stereonets.

  draw.py FEATURES.pkl OUTDIR [--min-measurements 30] [--state co]

Writes into OUTDIR/media/ (file names geology_<state>_<id>.png) and
OUTDIR/tier1.json: one record per drawing (id, file, kind, anchor, keys,
position, caption, source, licence) that catalogue.py turns into CSV rows.

Drawings (all drawn here, nothing sourced):
  key_symbols   faults, folds, dikes, strike and dip, mines, rock-class colours,
                as the geology style draws them (geology_v22.render.xml)
  key_timescale geologic time scale with Macrostrat's colours and ages
  col_<id>      full Macrostrat column for each column touching the state
  sn_<cell>     lower-hemisphere equal-area stereonet of the poles in one
                7.5-minute quadrangle cell with >= --min-measurements measurements
"""
import argparse, collections, json, math, os, pickle, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_fc = {}


def F(size, bold=False):
    k = (size, bold)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(BOLD if bold else FONT, size)
    return _fc[k]


def hexrgb(h, alpha=1.0, bg=(255, 255, 255)):
    h = h.lstrip("#")
    if len(h) == 8:  # AARRGGBB (OsmAnd)
        alpha = int(h[:2], 16) / 255; h = h[2:]
    c = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(round(alpha * c[i] + (1 - alpha) * bg[i]) for i in range(3))


def wrap(d, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def save(img, path):
    # palette PNG: drawings have few colours; keeps a column near 60 KB instead of 400
    img.convert("RGB").quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)
    return os.path.getsize(path)


# ------------------------------------------------------------------ symbol key
def dashed(d, p0, p1, pattern, fill, width):
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L
    s, i, on = 0.0, 0, True
    while s < L:
        seg = pattern[i % len(pattern)]
        e = min(L, s + seg)
        if on:
            d.line([(x0 + ux * s, y0 + uy * s), (x0 + ux * e, y0 + uy * e)], fill=fill, width=width)
        s, i, on = e, i + 1, not on


def key_symbols(path):
    W, S = 1200, 2  # drawn at 2x line widths of the z15 style for a phone screen
    rows = []
    FAULT = "#C8102E"
    rows.append(("h", "Faults, folds and dikes"))
    rows.append(("line", dict(color=FAULT, w=3 * S), "Fault (bedrock, from the source maps)"))
    rows.append(("line", dict(color=FAULT, w=3 * S, dash=[12 * S, 4 * S]), "Fault, approximately located"))
    rows.append(("line", dict(color=hexrgb("#B0C8102E"), w=3 * S, dash=[3 * S, 4 * S]), "Fault, concealed"))
    rows.append(("line", dict(color=FAULT, w=round(3.4 * S)), "Quaternary fault (USGS Qfaults), under 2.6 million years"))
    rows.append(("line", dict(color="#E3001B", w=4 * S), "Late Quaternary fault, under 130,000 years"))
    rows.append(("line", dict(color="#FF0000", w=round(4.6 * S), casing=("#FFD600", 8 * S)), "Holocene or historic fault, under 15,000 years"))
    rows.append(("qpoint", None, "Quaternary fault marker: tap it for the fault's card"))
    rows.append(("line", dict(color="#8E24AA", w=round(2.6 * S)), "Anticline or other fold axis"))
    rows.append(("line", dict(color="#8E24AA", w=round(2.6 * S), dash=[14 * S, 3 * S, 3 * S, 3 * S]), "Syncline axis"))
    rows.append(("line", dict(color="#5D4037", w=round(1.8 * S)), "Dike (from zoom 13)"))
    rows.append(("h", "Strike and dip (from zoom 15; the number is the dip)"))
    rows.append(("sd", "bedding", "Bedding: strike line, tick points down-dip"))
    rows.append(("sd", "overturned", "Overturned bedding: bar across the tick"))
    rows.append(("sd", "foliation", "Foliation: filled triangle on the down-dip side"))
    rows.append(("sd", "vertical", "Vertical bedding or foliation: tick on both sides"))
    rows.append(("sd", "horizontal", "Horizontal bedding: cross"))
    rows.append(("h", "Mines (mines map, from zoom 13 to 15)"))
    rows.append(("mine", "shaft", "Shaft"))
    rows.append(("mine", "adit", "Adit (tunnel entrance)"))
    rows.append(("mine", "mine", "Mine, mill, pit, dump or placer; smaller dot: prospect pit or occurrence"))
    rows.append(("dump", None, "Mine dump or tailings (brown area)"))
    rows.append(("h", "Unit colours (default \"rock class\" colouring)"))
    for cls, col, lab in (("igneous", "#66E8417A", "Igneous: granite, volcanic rock, intrusions"),
                          ("metamorphic", "#66A86BC9", "Metamorphic: gneiss, schist, quartzite"),
                          ("sedimentary", "#665AA0E0", "Sedimentary: sandstone, shale, limestone"),
                          ("unconsolidated", "#66F2D16B", "Unconsolidated: alluvium, glacial and wind deposits"),
                          ("unknown", "#66A0A0A0", "Not classified")):
        rows.append(("fill", col, lab))
    rows.append(("note", None, "With Geology colours = Macrostrat, units take Macrostrat's map colours, which mostly follow the period colours on the time-scale key."))
    ROW, H0 = 64, 120
    H = H0 + sum(56 if r[0] == "h" else ROW for r in rows) + 90
    img = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(img)
    d.text((40, 30), "Symbol key: geology map", font=F(46, True), fill="black")
    d.text((40, 84), "How the Colorado geology maps draw each feature", font=F(26), fill="#444")
    y = H0 + 10; X0, X1, TX = 60, 300, 340
    for r in rows:
        k = r[0]
        if k == "h":
            y += 10; d.text((40, y), r[1], font=F(32, True), fill="#222"); d.line([(40, y + 42), (W - 40, y + 42)], fill="#bbb", width=2)
            y += 46; continue
        cy = y + ROW // 2
        if k == "line":
            o = r[1]
            if "casing" in o:
                d.line([(X0, cy), (X1, cy)], fill=o["casing"][0], width=o["casing"][1])
            if "dash" in o:
                dashed(d, (X0, cy), (X1, cy), o["dash"], o["color"], o["w"])
            else:
                d.line([(X0, cy), (X1, cy)], fill=o["color"], width=o["w"])
        elif k == "qpoint":
            d.line([(X0, cy), (X1, cy)], fill=FAULT, width=round(3.4 * S))
            cx = (X0 + X1) // 2; d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill="#D32F2F", outline="white", width=3)
            d.polygon([(cx - 9, cy + 7), (cx, cy - 9), (cx + 9, cy + 7)], fill="white")
        elif k == "sd":
            cx = (X0 + X1) // 2; L = 60; t = 22; blk = "#1A1A1A"
            if r[1] != "horizontal":
                d.line([(cx - L, cy), (cx + L, cy)], fill=blk, width=5)
            if r[1] in ("bedding", "overturned"):
                d.line([(cx, cy), (cx, cy + t)], fill=blk, width=5)
                if r[1] == "overturned":
                    d.line([(cx - 9, cy + t), (cx + 9, cy + t)], fill=blk, width=5)
            elif r[1] == "foliation":
                d.polygon([(cx - 11, cy), (cx + 11, cy), (cx, cy + 20)], fill=blk)
            elif r[1] == "vertical":
                d.line([(cx, cy - t), (cx, cy + t)], fill=blk, width=5)
            else:
                d.line([(cx - 26, cy), (cx + 26, cy)], fill=blk, width=5); d.line([(cx, cy - 26), (cx, cy + 26)], fill=blk, width=5)
            d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill="black")
            if r[1] not in ("horizontal",):
                d.text((cx + 26, cy + 4), {"vertical": "", "horizontal": ""}.get(r[1], "40°"), font=F(20), fill=blk)
        elif k == "mine":
            cx = (X0 + X1) // 2; rad = 20 if r[1] != "small" else 15
            d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill="#795548", outline="white", width=3)
            if r[1] == "shaft":
                d.rectangle([cx - 8, cy - 8, cx + 8, cy + 8], outline="white", width=3); d.line([(cx - 8, cy - 8), (cx + 8, cy + 8)], fill="white", width=2)
            elif r[1] == "adit":
                d.pieslice([cx - 10, cy - 10, cx + 10, cy + 14], 180, 360, fill="white"); d.rectangle([cx - 10, cy + 2, cx + 10, cy + 6], fill="white")
            else:
                d.line([(cx - 9, cy + 9), (cx + 7, cy - 7)], fill="white", width=4); d.line([(cx + 1, cy - 11), (cx + 11, cy - 1)], fill="white", width=4)
                d.ellipse([cx + 34, cy - 12, cx + 58, cy + 12], fill="#795548", outline="white", width=2)
        elif k == "dump":
            d.polygon([(X0 + 40, cy + 22), (X0 + 120, cy - 22), (X1 - 40, cy + 6), (X1 - 80, cy + 24)],
                      fill=hexrgb("#808D6E63"), outline=hexrgb("#CC5D4037"))
        elif k == "fill":
            d.rectangle([X0, cy - 22, X1, cy + 22], fill=hexrgb(r[1]), outline=hexrgb("#99707070"), width=2)
        elif k == "note":
            for i, ln in enumerate(wrap(d, r[2], F(24), W - 100)):
                d.text((40, y + 8 + 30 * i), ln, font=F(24), fill="#444")
            y += ROW; continue
        for i, ln in enumerate(wrap(d, r[2], F(27), W - TX - 30)[:2]):
            d.text((TX, cy - (16 if len(wrap(d, r[2], F(27), W - TX - 30)) == 1 else 32) + 32 * i), ln, font=F(27), fill="black")
        y += ROW
    d.text((40, H - 60), "Drawn for this map from the geology style. Not every symbol appears at every zoom.", font=F(22), fill="#666")
    return save(img, path)


TIMESCALE = [  # name, top Ma, base Ma, colour (Macrostrat / ICS)
    ("Quaternary", 0, 2.58, "#F9F97F"), ("Neogene", 2.58, 23.03, "#FFE619"), ("Paleogene", 23.03, 66.0, "#FD9A52"),
    ("Cretaceous", 66.0, 145.0, "#7FC64E"), ("Jurassic", 145.0, 201.4, "#34B2C9"), ("Triassic", 201.4, 251.9, "#812B92"),
    ("Permian", 251.9, 298.9, "#F04028"), ("Pennsylvanian", 298.9, 323.2, "#99C2B5"), ("Mississippian", 323.2, 358.9, "#678F66"),
    ("Devonian", 358.9, 419.2, "#CB8C37"), ("Silurian", 419.2, 443.8, "#B3E1B6"), ("Ordovician", 443.8, 486.9, "#009270"),
    ("Cambrian", 486.9, 538.8, "#7FA056"), ("Neoproterozoic", 538.8, 1000, "#FEB342"), ("Mesoproterozoic", 1000, 1600, "#FDB462"),
    ("Paleoproterozoic", 1600, 2500, "#F74370"), ("Archean", 2500, 4000, "#F0047F")]
ERAS = [("Cenozoic", 0, 66.0, "#F2F91D"), ("Mesozoic", 66.0, 251.9, "#67C5CA"), ("Paleozoic", 251.9, 538.8, "#99C08D"),
        ("Proterozoic", 538.8, 2500, "#F73563"), ("Archean", 2500, 4000, "#F0047F")]
CO_EXAMPLES = {"Quaternary": "alluvium, glacial deposits", "Neogene": "Ogallala, Browns Park",
               "Paleogene": "Denver, Dawson, Wasatch, Green River", "Cretaceous": "Dakota, Benton, Niobrara, Pierre, Laramie",
               "Jurassic": "Morrison, Entrada", "Triassic": "Chinle, Lykins (part)", "Permian": "Lyons, Lykins (part), Maroon (part)",
               "Pennsylvanian": "Fountain, Minturn, Maroon (part)", "Mississippian": "Leadville",
               "Devonian": "Chaffee, Dyer", "Silurian": "rare in Colorado", "Ordovician": "Manitou, Harding, Fremont",
               "Cambrian": "Sawatch, Peerless", "Neoproterozoic": "Uinta Mountain Group (far northwest)",
               "Mesoproterozoic": "Pikes Peak, Silver Plume granites", "Paleoproterozoic": "Front Range gneiss and schist, Boulder Creek",
               "Archean": "not exposed in Colorado"}


def key_timescale(path):
    W = 1200; ROW = 62; H0 = 150; H = H0 + ROW * len(TIMESCALE) + 110
    img = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(img)
    d.text((40, 30), "Symbol key: geologic time", font=F(46, True), fill="black")
    d.text((40, 86), "Periods with the colours Macrostrat uses (not to scale). Ages in millions of years (Ma).", font=F(24), fill="#444")
    y0 = H0
    # era column
    for name, t, b, c in ERAS:
        rows = [i for i, p in enumerate(TIMESCALE) if p[1] >= t - 1e-6 and p[2] <= b + 1e-6]
        if not rows:
            continue
        ya, yb = y0 + rows[0] * ROW, y0 + (rows[-1] + 1) * ROW
        d.rectangle([40, ya, 110, yb], fill=hexrgb(c), outline="#555", width=2)
        tw = d.textlength(name, font=F(22, True))
        txt = Image.new("RGBA", (int(tw) + 8, 30), (0, 0, 0, 0)); ImageDraw.Draw(txt).text((4, 2), name, font=F(22, True), fill="black")
        txt = txt.rotate(90, expand=True)
        if txt.height <= yb - ya:
            img.paste(txt, (75 - txt.width // 2, (ya + yb) // 2 - txt.height // 2), txt)
    for i, (name, t, b, c) in enumerate(TIMESCALE):
        y = y0 + i * ROW
        d.rectangle([110, y, 420, y + ROW], fill=hexrgb(c), outline="#555", width=2)
        d.text((124, y + 15), name, font=F(28, True), fill="black")
        d.text((440, y + 6), f"{t:g} to {b:g} Ma", font=F(24), fill="black")
        d.text((440, y + 34), CO_EXAMPLES.get(name, ""), font=F(21), fill="#555")
    d.text((40, H - 90), "Era and period colours: Macrostrat (CC BY 4.0), after the ICS chart. Ages: ICS 2023.", font=F(22), fill="#666")
    d.text((40, H - 58), "The examples are Colorado formations of that age.", font=F(22), fill="#666")
    return save(img, path)


# ------------------------------------------------------------------ regional columns
def thick(u):
    a, b = u.get("min_thick") or 0, u.get("max_thick") or 0
    if not b:
        return ""
    return f"up to {b:,.0f} m" if not a else f"{a:,.0f}-{b:,.0f} m"


def ma(x):
    return f"{x:,.0f}" if x >= 10 else f"{x:.2g}" if x > 0 else "0"


def lith_short(u):
    ls = sorted(u.get("lith") or [], key=lambda l: -(l.get("prop") or 0))
    seen = []
    for l in ls:
        if l["name"] not in seen:
            seen.append(l["name"])
    return ", ".join(seen[:3])


def column_png(path, cid, col, state_poly, cols_all):
    units = col["units"]
    W, ROW, H0 = 1200, 50, 210
    gaps = sum(1 for j in range(1, len(units)) if units[j]["t_age"] > units[j - 1]["b_age"] + 0.5)
    H = H0 + ROW * len(units) + 28 * gaps + 130
    img = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(img)
    d.text((40, 26), f"{col['name']}", font=F(44, True), fill="black")
    d.text((40, 82), f"Regional stratigraphic column, Macrostrat column {cid}", font=F(26), fill="#444")
    d.text((40, 116), "Youngest at the top. One row per unit, not to scale.", font=F(22), fill="#666")
    # locator: state outline + this column
    LX, LY, LW, LH = W - 250, 20, 210, 150
    sx0, sy0, sx1, sy1 = state_poly.bounds

    def tp(x, y):
        return LX + (x - sx0) / (sx1 - sx0) * LW, LY + (sy1 - y) / (sy1 - sy0) * LH
    for oc, other in cols_all.items():
        for g in getattr(other["geom"], "geoms", [other["geom"]]):
            if g.geom_type == "Polygon" and not g.is_empty:
                d.polygon([tp(*p) for p in g.exterior.coords], fill="#e8e8e8" if oc != cid else "#ff9800", outline="#bbb")
    d.rectangle([LX, LY, LX + LW, LY + LH], outline="#333", width=2)
    d.text((LX + 6, LY + LH - 24), "Colorado", font=F(18), fill="#333")
    # header row
    y = H0 - 36
    d.text((150, y), "Unit", font=F(22, True), fill="#333"); d.text((640, y), "Age (Ma)", font=F(22, True), fill="#333")
    d.text((800, y), "Thickness", font=F(22, True), fill="#333"); d.text((960, y), "Rocks", font=F(22, True), fill="#333")
    y = H0
    for j, u in enumerate(units):
        if j and u["t_age"] > units[j - 1]["b_age"] + 0.5:
            dashed(d, (40, y + 14), (W - 420, y + 14), [10, 6], "#c00", 2)
            d.text((W - 400, y + 2), f"gap: {ma(units[j-1]['b_age'])}-{ma(u['t_age'])} Ma missing", font=F(19), fill="#c00")
            y += 28
        d.rectangle([40, y + 4, 130, y + ROW - 4], fill=hexrgb(u.get("color") or "#cccccc"), outline="#555")
        name = u["unit_name"]
        nf = F(26, True)
        while d.textlength(name, font=nf) > 480 and nf.size > 16:
            nf = F(nf.size - 2, True)
        d.text((150, y + 4), name, font=nf, fill="black")
        d.text((150, y + 31), f"{u.get('t_int_name','')}" + (f" to {u.get('b_int_name')}" if u.get('b_int_name') != u.get('t_int_name') else ""),
               font=F(16), fill="#555")
        d.text((640, y + 12), f"{ma(u['t_age'])}-{ma(u['b_age'])}", font=F(22), fill="black")
        d.text((800, y + 12), thick(u), font=F(20), fill="black")
        lt = lith_short(u); lf = F(18)
        while d.textlength(lt, font=lf) > 210 and len(lt) > 4:
            lt = lt[:-2]
        if lt != lith_short(u):
            lt = lt.rstrip(", ") + "…"
        d.text((960, y + 14), lt, font=lf, fill="#333")
        d.line([(40, y + ROW), (W - 40, y + ROW)], fill="#e0e0e0")
        y += ROW
    d.text((40, H - 100), f"Data: Macrostrat column {cid} (macrostrat.org), CC BY 4.0. Drawn for this map, Nov 2026.", font=F(22), fill="#555")
    d.text((40, H - 68), "A formation's column depends on where you are: see the point's description for the column used.", font=F(20), fill="#777")
    return save(img, path)


# ------------------------------------------------------------------ stereonets
def vec(trend, plunge):
    t, p = math.radians(trend), math.radians(plunge)
    return np.array([math.sin(t) * math.cos(p), math.cos(t) * math.cos(p), math.sin(p)])  # E, N, down


def pole(m):
    kind, dip, dd, strike = m["kind"], m.get("dip"), m.get("dipdir"), m.get("strike")
    if kind == "strike_only" or strike is None and dd is None:
        return None
    if kind == "vertical":
        dip = 90; dd = (strike + 90) % 360 if dd is None else dd
    elif kind == "horizontal":
        dip = 0; dd = 0 if dd is None else dd
    if dip is None or dd is None:
        return None
    return vec((dd + 180) % 360, 90 - dip)


def proj(v, R, cx, cy):
    if v[2] < 0:
        v = -v
    plunge = math.degrees(math.asin(min(1, max(-1, v[2]))))
    trend = math.atan2(v[0], v[1])
    r = R * math.sqrt(2) * math.sin(math.radians(90 - plunge) / 2)
    return cx + r * math.sin(trend), cy - r * math.cos(trend)


def great_circle(n, R, cx, cy, steps=180):
    """Lower-hemisphere trace of the plane with normal n: from one end of its
    (horizontal) strike line, through the down-dip line, to the other end."""
    n = n / np.linalg.norm(n)
    a = np.cross(n, [0, 0, 1.0])
    if np.linalg.norm(a) < 1e-6:  # horizontal plane: the primitive circle
        a = np.array([1.0, 0, 0])
    a /= np.linalg.norm(a); b = np.cross(n, a); b /= np.linalg.norm(b)
    if b[2] < 0:
        b = -b
    return [proj(a * math.cos(math.pi * i / steps) + b * math.sin(math.pi * i / steps), R, cx, cy) for i in range(steps + 1)]


def stereonet_png(path, title, sub, ms, sources):
    W, H = 1200, 1440
    img = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(img)
    d.text((40, 26), title, font=F(42, True), fill="black")
    d.text((40, 80), sub, font=F(24), fill="#444")
    R, cx, cy = 470, W // 2, 640
    poles = [(pole(m), m["kind"]) for m in ms]
    poles = [(p, k) for p, k in poles if p is not None]
    P = np.array([p if p[2] >= 0 else -p for p, _ in poles])
    # density: Fisher kernel, contoured as shaded steps (multiples of uniform density)
    N = 260
    xs = np.linspace(-1, 1, N)
    X, Y = np.meshgrid(xs, -xs)
    rr = np.sqrt(X ** 2 + Y ** 2); inside = rr <= 1
    theta = 2 * np.arcsin(np.clip(rr / math.sqrt(2), 0, 1))  # colatitude from down
    tr = np.arctan2(X, Y)
    G = np.stack([np.sin(tr) * np.sin(theta), np.cos(tr) * np.sin(theta), np.cos(theta)], -1)
    k = 100.0
    dots = np.abs(G.reshape(-1, 3) @ P.T)
    dens = np.exp(k * (dots - 1)).sum(1).reshape(N, N)
    dens = dens / len(P) * k / (2 * math.pi) * (2 * math.pi)  # multiples of uniform (approx.)
    levels = [2, 4, 6, 8, 12]
    shades = ["#FFF3C4", "#FFD98A", "#FFB35C", "#FF8A3D", "#E8532B"]
    lay = Image.new("RGB", (N, N), "white"); lp = lay.load()
    for i in range(N):
        for j in range(N):
            if inside[i, j]:
                v = dens[i, j]; col = "#FFFFFF"
                for lv, sh in zip(levels, shades):
                    if v >= lv:
                        col = sh
                lp[j, i] = hexrgb(col)
    lay = lay.resize((2 * R, 2 * R), Image.NEAREST)
    mask = Image.new("L", (2 * R, 2 * R), 0); ImageDraw.Draw(mask).ellipse([0, 0, 2 * R - 1, 2 * R - 1], fill=255)
    img.paste(lay, (cx - R, cy - R), mask)
    # 10-degree grid: great circles (N-S) and small circles, light
    for dip in range(10, 90, 10):
        for dd in (90, 270):
            n = vec((dd + 180) % 360, 90 - dip)
            d.line(great_circle(n, R, cx, cy), fill="#d0d0d0", width=1)
    d.line([(cx - R, cy), (cx + R, cy)], fill="#d0d0d0"); d.line([(cx, cy - R), (cx, cy + R)], fill="#d0d0d0")
    colors = {"bedding": "#1565C0", "overturned": "#C62828", "foliation": "#212121", "vertical": "#212121", "horizontal": "#1565C0"}
    rad = 5 if len(P) < 300 else 4 if len(P) < 1000 else 3
    for p, kd in poles:
        x, y = proj(p, R, cx, cy)
        c = colors.get(kd, "#212121")
        if kd in ("bedding", "horizontal", "overturned"):
            d.ellipse([x - rad, y - rad, x + rad, y + rad], outline=c, width=2)
        else:
            d.ellipse([x - rad + 1, y - rad + 1, x + rad - 1, y + rad - 1], fill=c)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline="black", width=4)
    for lab, ang in (("N", 0), ("E", 90), ("S", 180), ("W", 270)):
        a = math.radians(ang); x, y = cx + (R + 34) * math.sin(a), cy - (R + 34) * math.cos(a)
        tw = d.textlength(lab, font=F(34, True)); d.text((x - tw / 2, y - 20), lab, font=F(34, True), fill="black")
        x1, y1 = cx + R * math.sin(a), cy - R * math.cos(a); x2, y2 = cx + (R - 16) * math.sin(a), cy - (R - 16) * math.cos(a)
        d.line([(x1, y1), (x2, y2)], fill="black", width=4)
    d.line([(cx - 10, cy), (cx + 10, cy)], fill="black", width=2); d.line([(cx, cy - 10), (cx, cy + 10)], fill="black", width=2)
    # mean plane: normal = principal eigenvector of the pole tensor
    T = P.T @ P / len(P); w, v = np.linalg.eigh(T)
    e1 = v[:, 2]; e1 = e1 if e1[2] >= 0 else -e1
    strength = w[2]
    pl = math.degrees(math.asin(e1[2])); trd = math.degrees(math.atan2(e1[0], e1[1])) % 360
    mdip, mdd = round(90 - pl), round((trd + 180) % 360)
    mstrike = (mdd - 90) % 360
    d.line(great_circle(e1, R, cx, cy), fill="#00897B", width=5)
    x, y = proj(e1, R, cx, cy)
    d.rectangle([x - 9, y - 9, x + 9, y + 9], outline="#00897B", width=4)
    # legend and stats
    y = cy + R + 70
    cnt = collections.Counter(k for _, k in poles)
    items = [("foliation", "Foliation", "#212121", True), ("bedding", "Bedding", "#1565C0", False),
             ("overturned", "Overturned bedding", "#C62828", False)]
    x = 40
    for key, lab, c, fill in items:
        n = cnt.get(key, 0) + (cnt.get("vertical", 0) if key == "foliation" else 0) + (cnt.get("horizontal", 0) if key == "bedding" else 0)
        if not n:
            continue
        if fill:
            d.ellipse([x, y + 8, x + 16, y + 24], fill=c)
        else:
            d.ellipse([x, y + 8, x + 16, y + 24], outline=c, width=3)
        t = f"{lab} poles: {n:,}"; d.text((x + 26, y), t, font=F(26), fill="black"); x += 26 + d.textlength(t, font=F(26)) + 40
    y += 46
    d.line([(40, y + 16), (90, y + 16)], fill="#00897B", width=5)
    d.text((104, y), f"Mean plane: strike {mstrike:03d}°, dip {mdip}° {CARD8[int(((mdd % 360) + 22.5)//45) % 8]}   (square: its pole; concentration {strength:.2f})",
           font=F(24), fill="black")
    y += 46
    x = 40
    d.text((x, y + 2), "Pole density:", font=F(24), fill="black"); x += 170
    for lv, sh in zip(levels, shades):
        d.rectangle([x, y, x + 40, y + 30], fill=hexrgb(sh), outline="#999"); d.text((x + 48, y + 2), f"{lv}×", font=F(22), fill="black"); x += 110
    d.text((x + 6, y + 2), "uniform", font=F(22), fill="#555")
    y += 54
    d.text((40, y), "Lower-hemisphere equal-area projection; each dot is the pole (normal) to one measured plane.", font=F(21), fill="#555")
    y += 32
    for ln in wrap(d, "Data: " + "; ".join(sources), F(20), W - 80)[:4]:
        d.text((40, y), ln, font=F(20), fill="#555"); y += 28
    return save(img, path), dict(n=len(P), strike=mstrike, dip=mdip, dipdir=mdd)


CARD8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def short_source(s):
    s = re.sub(r"^.+? quad, USGS \(", "USGS (", s)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("features"); ap.add_argument("outdir")
    ap.add_argument("--min-measurements", type=int, default=30)
    ap.add_argument("--state", default="co")
    ap.add_argument("--only", help="comma list of kinds: key,col,sn")
    a = ap.parse_args()
    D = pickle.load(open(a.features, "rb"))
    med = os.path.join(a.outdir, "media"); os.makedirs(med, exist_ok=True)
    only = set((a.only or "key,col,sn").split(","))
    recs = []
    pre = f"geology_{a.state}_"

    if "key" in only:
        for kid, fn, cap in (("key_symbols", key_symbols, "Symbol key: faults, folds, dikes, strike and dip, mines and unit colours as the geology map draws them"),
                             ("key_timescale", key_timescale, "Symbol key: geologic time scale with Macrostrat's period colours, ages and Colorado examples")):
            f = pre + kid + ".png"; size = fn(os.path.join(med, f))
            recs.append(dict(id=kid, file=f, bytes=size, tier=1, kind="symbol key", anchor="everywhere", keys="",
                             caption=cap, author="OsmAnd Geology project", title=cap.split(":")[0], year=2026,
                             url="", licence="CC BY 4.0 (drawing); time-scale colours Macrostrat CC BY 4.0",
                             licence_url="https://creativecommons.org/licenses/by/4.0/", changed="drawn by the build",
                             credit="Drawn for OsmAnd Geology; time-scale colours from Macrostrat (CC BY 4.0)"))
        print("key: 2 files", flush=True)

    if "col" in only:
        from shapely.geometry import box
        state = box(-109.06, 36.99, -102.04, 41.0)
        for cid, col in sorted(D["cols"].items(), key=lambda kv: int(kv[0])):
            f = pre + f"col_{cid}.png"; size = column_png(os.path.join(med, f), cid, col, state, D["cols"])
            fms = sorted({u["Fm"] or u["unit_name"] for u in col["units"] if (u.get("Fm") or u.get("unit_name"))})
            recs.append(dict(id=f"col_{cid}", file=f, bytes=size, tier=1, kind="regional column", anchor="subject",
                             keys=f"column:{cid}", caption=f"Full stratigraphic column of the {col['name']} region ({len(col['units'])} units), from Macrostrat",
                             author="Macrostrat", title=f"Macrostrat column {cid}: {col['name']}", year=2026,
                             url=f"https://macrostrat.org/columns/{cid}", licence="CC BY 4.0",
                             licence_url="https://creativecommons.org/licenses/by/4.0/", changed="drawn by the build from the data",
                             credit=f"Data: Macrostrat column {cid} (CC BY 4.0)", n_units=len(col["units"])))
        print(f"columns: {len(D['cols'])} files", flush=True)

    if "sn" in only:
        cells = collections.defaultdict(list)
        for m in D["sd"]:
            cells[(math.floor(m["lat"] * 8), math.floor(m["lon"] * 8))].append(m)
        # quad names: most common topo-map name of the mines in the cell, else the CSV's quad
        mq = collections.defaultdict(collections.Counter)
        for mi in D["mines"]:
            if mi["quad"] and mi["quad"].endswith("1:24,000"):  # 7.5' sheets only, not 15' or 1:100k
                mq[(math.floor(mi["lat"] * 8), math.floor(mi["lon"] * 8))][mi["quad"][:-len(" 1:24,000")]] += 1
        stats = dict(cells_with_data=len(cells), min_measurements=a.min_measurements)
        # a name is used only by the cell where it is most common (mines near a quad edge
        # can name the neighbour); RMNP1/2 are map names, not quads
        best = {}
        for c, cnt in mq.items():
            for nm, k in cnt.items():
                if k > best.get(nm, (0, None))[0]:
                    best[nm] = (k, c)
        n = 0
        for (iy, ix), ms in sorted(cells.items()):
            usable = [m for m in ms if pole(m) is not None]
            if len(usable) < a.min_measurements:
                continue
            csvq = collections.Counter(m["quad"] for m in ms if m["quad"]).most_common(1)
            name = next((nm for nm, _ in mq[(iy, ix)].most_common() if best[nm][1] == (iy, ix)), None)
            if not name and csvq and not csvq[0][0].startswith("RMNP") and csvq[0][0] not in best:
                name = csvq[0][0]
            s, w = iy / 8, ix / 8
            lat_s = f"{s:.3f}°N to {s+0.125:.3f}°N, {-w-0.125:.3f}°W to {-w:.3f}°W"
            cid = f"{iy:04d}_{-ix:04d}"
            srcs = sorted({short_source(m["source"]) for m in usable})
            title = f"{name} quadrangle" if name else f"7.5′ quadrangle at {s + 0.0625:.3f}°N, {-w - 0.0625:.3f}°W"
            f = pre + f"sn_{cid}.png"
            size, st = stereonet_png(os.path.join(med, f), f"Stereonet: {title}",
                                     f"{len(usable):,} measurements in the 7.5′ cell {s:.3f}-{s+0.125:.3f}°N, {-w-0.125:.3f}-{-w:.3f}°W", usable, srcs)
            lat = sum(m["lat"] for m in usable) / len(usable); lon = sum(m["lon"] for m in usable) / len(usable)
            lic = "public domain (USGS)" if all("USGS (" in x and "Macrostrat" not in x for x in srcs) else \
                  "CC BY 4.0 (Macrostrat)" if all("Macrostrat" in x for x in srcs) else "public domain (USGS) and CC BY 4.0 (Macrostrat)"
            recs.append(dict(id=f"sn_{cid}", file=f, bytes=size, tier=1, kind="stereonet", anchor="area",
                             keys=f"quad:{cid}", lat=round(lat, 5), lon=round(lon, 5), quad=name or "", quad_bbox=[w, s, w + 0.125, s + 0.125],
                             caption=f"Stereonet of {len(usable):,} measurements in the {title} (7.5′ cell {lat_s}); mean plane strike {st['strike']:03d}°, dip {st['dip']}°",
                             author="OsmAnd Geology project", title=f"Stereonet, {title}", year=2026, url="",
                             licence=lic, licence_url="https://creativecommons.org/licenses/by/4.0/", changed="drawn by the build from the data",
                             credit="Measurements: " + "; ".join(srcs), n=len(usable)))
            n += 1
        stats["stereonets"] = n
        print(f"stereonets: {n} files ({stats})", flush=True)
    json.dump(recs, open(os.path.join(a.outdir, "tier1.json"), "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
