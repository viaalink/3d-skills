#!/usr/bin/env python3
"""Split a logo SVG into one SVG per fill colour and report what is in each layer.

  python3 svg_layers.py logo.svg [--width MM] [--plate MM] [--relief MM] [--out DIR]
                        [--base rounded --margin MM --corner MM --base-colour #rrggbb] [--separate]

--base rounded adds a rounded-rectangle plate under the whole logo (margin around it), for a
logo without a background of its own: the logo then becomes raised relief on that plate.
--separate keeps the relief a body of its own (two bodies), so a slicer can give plate and logo
their own filament colour; export as 3MF.

Writes <outdir>/layer-0.svg (the back-most colour: usually the background plate),
layer-1.svg, ... and fg.svg (every layer except layer 0 together). Each keeps the
original viewBox, so all of them line up when inserted with the same width and
size_from "viewbox". Prints JSON: viewBox, size in mm, and per layer its fill, shapes
and area in mm^2 (rect, rounded rect, circle, ellipse, polygon; path area = null).
"""
import json, math, os, re, sys
import xml.etree.ElementTree as ET

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
SHAPES = {"rect", "circle", "ellipse", "polygon", "polyline", "path", "line"}

def tag(e): return e.tag.split("}")[-1]
def num(v, d=0.0):
    m = re.match(r"\s*(-?[\d.]+(?:e-?\d+)?)", str(v or "")) ; return float(m.group(1)) if m else d

def parse_transform(t):
    """SVG transform list -> affine (a, b, c, d, e, f) as in matrix(a b c d e f)."""
    M = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for name, args in re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", t or ""):
        v = [float(x) for x in re.findall(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", args)]
        if name == "matrix": N = tuple(v[:6])
        elif name == "translate": N = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale": N = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate":
            a = math.radians(v[0]); c, s_ = math.cos(a), math.sin(a)
            cx, cy = (v[1], v[2]) if len(v) > 2 else (0, 0)
            N = (c, s_, -s_, c, cx - c * cx + s_ * cy, cy - s_ * cx - c * cy)
        elif name == "skewX": N = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        else: N = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        M = mul(M, N)
    return M

def mul(A, B):
    a, b, c, d, e, f = A; g, h, i, j, k, l = B
    return (a*g + c*h, b*g + d*h, a*i + c*j, b*i + d*j, a*k + c*l + e, b*k + d*l + f)

def apply(M, pt):
    return (M[0]*pt[0] + M[2]*pt[1] + M[4], M[1]*pt[0] + M[3]*pt[1] + M[5])

IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
XF = {}   # element -> its full transform (parents included)

def fill_of(e, inherited):
    f = e.get("fill")
    st = dict(kv.split(":", 1) for kv in (e.get("style") or "").replace(" ", "").split(";") if ":" in kv)
    f = st.get("fill", f)
    return (f or inherited or "#000000").lower()

def area(e):
    a, info = _area(e)
    M = XF.get(e, IDENT)
    det = abs(M[0] * M[3] - M[1] * M[2])
    return (None if a is None else a * det), info

def _area(e):
    t = tag(e)
    if t == "rect":
        w, h = num(e.get("width")), num(e.get("height"))
        rx = num(e.get("rx", e.get("ry"))); ry = num(e.get("ry", e.get("rx")))
        r = min(rx, ry, w / 2, h / 2)
        return w * h - (4 - math.pi) * r * r, {"x": num(e.get("x")), "y": num(e.get("y")), "w": w, "h": h, "r": r}
    if t == "circle":
        r = num(e.get("r")); return math.pi * r * r, {"cx": num(e.get("cx")), "cy": num(e.get("cy")), "r": r}
    if t == "ellipse":
        a, b = num(e.get("rx")), num(e.get("ry")); return math.pi * a * b, {"rx": a, "ry": b}
    if t == "polygon":
        p = [float(v) for v in re.findall(r"-?[\d.]+", e.get("points", ""))]
        pts = list(zip(p[0::2], p[1::2]))
        s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))
        return abs(s) / 2, {"points": len(pts)}
    if t == "path":
        rings = path_rings(e.get("d", ""))
        if not rings: return None, {}
        def inside(pt, poly):
            x, y, c = pt[0], pt[1], False
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1): c = not c
            return c
        def sarea(poly): return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1])) / 2
        tot = 0.0
        for i, r in enumerate(rings):
            depth = sum(1 for j, o in enumerate(rings) if j != i and inside(r[0], o))
            tot += abs(sarea(r)) * (1 if depth % 2 == 0 else -1)   # a ring inside another is a hole, and so on
        return abs(tot), {"subpaths": len(rings)}
    return None, {}

def shape_points(e):
    M = XF.get(e, IDENT)
    return [apply(M, p) for p in _shape_points(e)]

def _shape_points(e):
    t = tag(e)
    if t == "rect":
        x, y, w, h = num(e.get("x")), num(e.get("y")), num(e.get("width")), num(e.get("height")); return [(x, y), (x + w, y + h)]
    if t in ("circle", "ellipse"):
        cx, cy = num(e.get("cx")), num(e.get("cy"))
        rx = num(e.get("r")) if t == "circle" else num(e.get("rx")); ry = num(e.get("r")) if t == "circle" else num(e.get("ry"))
        return [(cx - rx, cy - ry), (cx + rx, cy + ry)]
    if t in ("polygon", "polyline"):
        p = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", e.get("points", ""))]; return list(zip(p[0::2], p[1::2]))
    if t == "path": return [pt for r in path_rings(e.get("d", "")) for pt in r]
    return []

def path_rings(d, seg=256):
    """Flatten an SVG path into closed polygons (one per subpath). Handles M L H V C S Q T A Z, abs and rel."""
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d)
    rings, cur, i, cmd = [], [], 0, None
    x = y = sx = sy = 0.0; lc = None
    def nums(n):
        nonlocal i
        v = [float(t) for t in toks[i:i + n]]; i += n; return v
    def bez(p0, p1, p2, p3):
        return [((1-t)**3*p0[0]+3*(1-t)**2*t*p1[0]+3*(1-t)*t*t*p2[0]+t**3*p3[0],
                 (1-t)**3*p0[1]+3*(1-t)**2*t*p1[1]+3*(1-t)*t*t*p2[1]+t**3*p3[1]) for t in (k/seg for k in range(1, seg+1))]
    def arc(x1, y1, rx, ry, phi, fa, fs, x2, y2):
        rx, ry = abs(rx), abs(ry)
        if rx == 0 or ry == 0: return [(x2, y2)]
        ph = math.radians(phi); c, s_ = math.cos(ph), math.sin(ph)
        dx, dy = (x1 - x2) / 2, (y1 - y2) / 2; xp, yp = c*dx + s_*dy, -s_*dx + c*dy
        lam = xp*xp/(rx*rx) + yp*yp/(ry*ry)
        if lam > 1: rx, ry = rx*math.sqrt(lam), ry*math.sqrt(lam)
        num_ = rx*rx*ry*ry - rx*rx*yp*yp - ry*ry*xp*xp; den = rx*rx*yp*yp + ry*ry*xp*xp
        co = math.sqrt(max(0, num_/den)) * (-1 if fa == fs else 1)
        cxp, cyp = co*rx*yp/ry, -co*ry*xp/rx
        cx, cy = c*cxp - s_*cyp + (x1+x2)/2, s_*cxp + c*cyp + (y1+y2)/2
        ang = lambda ux, uy, vx, vy: math.atan2(ux*vy - uy*vx, ux*vx + uy*vy)
        t1 = ang(1, 0, (xp-cxp)/rx, (yp-cyp)/ry); dt = ang((xp-cxp)/rx, (yp-cyp)/ry, (-xp-cxp)/rx, (-yp-cyp)/ry)
        if not fs and dt > 0: dt -= 2*math.pi
        if fs and dt < 0: dt += 2*math.pi
        return [(cx + rx*math.cos(t1+dt*k/seg)*c - ry*math.sin(t1+dt*k/seg)*s_,
                 cy + rx*math.cos(t1+dt*k/seg)*s_ + ry*math.sin(t1+dt*k/seg)*c) for k in range(1, seg+1)]
    def close():
        nonlocal cur
        if len(cur) > 2: rings.append(cur)
        cur = []
    while i < len(toks):
        if toks[i].isalpha(): cmd = toks[i]; i += 1
        rel = cmd.islower(); C = cmd.upper(); ox, oy = (x, y) if rel else (0.0, 0.0)
        if C == "Z":
            close(); x, y = sx, sy; lc = None; continue
        if C == "M":
            close(); a = nums(2); x, y = a[0]+ox, a[1]+oy; sx, sy = x, y; cur = [(x, y)]; cmd = "l" if rel else "L"; lc = None
        elif C == "L": a = nums(2); x, y = a[0]+ox, a[1]+oy; cur.append((x, y)); lc = None
        elif C == "H": a = nums(1); x = a[0] + (ox if rel else 0); cur.append((x, y)); lc = None
        elif C == "V": a = nums(1); y = a[0] + (oy if rel else 0); cur.append((x, y)); lc = None
        elif C in "CS":
            if C == "C": a = nums(6); p1 = (a[0]+ox, a[1]+oy); p2 = (a[2]+ox, a[3]+oy); p3 = (a[4]+ox, a[5]+oy)
            else:
                a = nums(4); p1 = (2*x - lc[0], 2*y - lc[1]) if lc else (x, y); p2 = (a[0]+ox, a[1]+oy); p3 = (a[2]+ox, a[3]+oy)
            cur += bez((x, y), p1, p2, p3); lc = p2; x, y = p3
        elif C in "QT":
            if C == "Q": a = nums(4); q = (a[0]+ox, a[1]+oy); p3 = (a[2]+ox, a[3]+oy)
            else: a = nums(2); q = (2*x - lc[0], 2*y - lc[1]) if lc else (x, y); p3 = (a[0]+ox, a[1]+oy)
            p1 = (x + 2/3*(q[0]-x), y + 2/3*(q[1]-y)); p2 = (p3[0] + 2/3*(q[0]-p3[0]), p3[1] + 2/3*(q[1]-p3[1]))
            cur += bez((x, y), p1, p2, p3); lc = q; x, y = p3
        elif C == "A":
            a = nums(7); x2, y2 = a[5]+ox, a[6]+oy
            cur += arc(x, y, a[0], a[1], a[2], int(a[3]), int(a[4]), x2, y2); x, y = x2, y2; lc = None
        else: i += 1
    close()
    return rings

def opt(name, default):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default

def main():
    src = os.path.abspath(sys.argv[1])
    out = os.path.abspath(opt("--out", os.path.dirname(src)))
    os.makedirs(out, exist_ok=True)
    root = ET.parse(src).getroot()
    vb = [num(v) for v in (root.get("viewBox") or f"0 0 {num(root.get('width'))} {num(root.get('height'))}").replace(",", " ").split()]
    layers, order = {}, []
    def walk(e, inh, M):
        f = fill_of(e, inh) if tag(e) != "svg" else inh
        M = mul(M, parse_transform(e.get("transform"))) if tag(e) != "svg" else M
        if tag(e) in SHAPES and f != "none":
            if f not in layers: layers[f] = []; order.append(f)
            XF[e] = M
            layers[f].append(e)
        for c in e: walk(c, f, M)
    walk(root, None, IDENT)
    if opt("--base", "") == "rounded":
        # A plate under everything: the logo's own outline box plus a margin, with round corners.
        kk = float(opt("--width", vb[2])) / vb[2]
        pts = [pt for f in order for e in layers[f] for pt in shape_points(e)]
        m = float(opt("--margin", 6)) / kk; rc = float(opt("--corner", float(opt("--margin", 6)) * 1.5)) / kk
        x0, y0 = min(p[0] for p in pts) - m, min(p[1] for p in pts) - m
        x1, y1 = max(p[0] for p in pts) + m, max(p[1] for p in pts) + m
        base = ET.Element(f"{{{NS}}}rect", {"x": f"{x0:g}", "y": f"{y0:g}", "width": f"{x1-x0:g}", "height": f"{y1-y0:g}",
                                           "rx": f"{min(rc, (x1-x0)/2, (y1-y0)/2):g}", "fill": opt("--base-colour", "#ffffff")})
        bf = "base:" + opt("--base-colour", "#ffffff")
        layers[bf] = [base]; order.insert(0, bf)
    def rounded_rect_to_path(e):
        """SolidCraft's SVG import drops rx/ry on <rect>: hand it a path with arcs instead."""
        if tag(e) != "rect": return e
        a, info = _area(e); r = info["r"]
        if r <= 0: return e
        x, y, w, h = info["x"], info["y"], info["w"], info["h"]
        d = (f"M {x+r:g} {y:g} H {x+w-r:g} A {r:g} {r:g} 0 0 1 {x+w:g} {y+r:g} V {y+h-r:g} "
             f"A {r:g} {r:g} 0 0 1 {x+w-r:g} {y+h:g} H {x+r:g} A {r:g} {r:g} 0 0 1 {x:g} {y+h-r:g} "
             f"V {y+r:g} A {r:g} {r:g} 0 0 1 {x+r:g} {y:g} Z")
        return ET.Element(f"{{{NS}}}path", {"d": d, "fill": e.get("fill", "#000")})
    def write(name, elems):
        r = ET.Element(f"{{{NS}}}svg", {"viewBox": " ".join(f"{v:g}" for v in vb)})
        for e in elems:
            M = XF.get(e, IDENT)
            src = rounded_rect_to_path(e)
            c = ET.Element(src.tag, {k: v for k, v in src.attrib.items() if k != "transform"})
            if M != IDENT:
                g = ET.SubElement(r, f"{{{NS}}}g", {"transform": "matrix(" + " ".join(f"{v:.6g}" for v in M) + ")"})
                g.append(c)
            else:
                r.append(c)
        ET.ElementTree(r).write(os.path.join(out, name)); return os.path.join(out, name)
    rep = {"viewBox": vb, "size_mm": [vb[2], vb[3]], "layers": []}
    for i, f in enumerate(order):
        tot, shapes = 0.0, []
        for e in layers[f]:
            a, info = area(e); shapes.append({"type": tag(e), **info, "area_mm2": None if a is None else round(a, 3)})
            tot = None if (a is None or tot is None) else tot + a
        rep["layers"].append({"file": write(f"layer-{i}.svg", layers[f]), "fill": f, "shapes": shapes,
                              "area_mm2": None if tot is None else round(tot, 3)})
    if len(order) > 1:
        rep["fg_file"] = write("fg.svg", [e for f in order[1:] for e in layers[f]])
        fa = [l["area_mm2"] for l in rep["layers"][1:]]
        rep["fg_area_mm2"] = None if None in fa else round(sum(fa), 3)
    # Ready-made SolidCraft batches. SVG y runs down: insert_svg puts the sheet below the X axis,
    # so `at: [0, height]` lifts it back to y = 0..height. Plain <rect rx> is written as a path.
    W = float(opt("--width", vb[2])); k = W / vb[2]; H = vb[3] * k
    t, rh = float(opt("--plate", 4)), float(opt("--relief", 2))
    # Place the SVG sheet by its middle: sheet x0..x0+w maps to 0..W, and y is flipped (SVG y runs down).
    ins = lambda f: {"command": "sketch.insert_svg", "params": {"path": f, "width": W, "size_from": "viewbox", "align": "center", "at": [round(W / 2, 4), round(H / 2, 4)]}}
    def bbox(elems):
        pts = [pt for e in elems for pt in shape_points(e)]
        xs = [(px - vb[0]) * k for px, _ in pts]; ys = [H - (py - vb[1]) * k for _, py in pts]
        return [round(min(xs), 2), round(min(ys), 2)], [round(max(xs), 2), round(max(ys), 2)]
    allel = [e for f in order for e in layers[f]]
    (bx0, by0), (bx1, by1) = bbox(layers[order[0]])
    (ax0, ay0), (ax1, ay1) = bbox(allel)
    a0 = rep["layers"][0]["area_mm2"]; afg = rep.get("fg_area_mm2")
    v1 = None if a0 is None else round(a0 * k * k * t, 2)
    plate = [{"command": "parameters.add", "params": {"name": "plaat_dikte", "expression": f"{t:g} mm"}},
             {"command": "parameters.add", "params": {"name": "relief_hoogte", "expression": f"{rh:g} mm"}},
             {"command": "sketch.create", "params": {"plane": "XY", "name": "Achtergrond"}},
             ins(rep["layers"][0]["file"]), {"command": "sketch.finish", "params": {}},
             {"command": "solid.extrude", "params": {"distance": "plaat_dikte", "operation": "new", "name": "Plaat"}}]
    exp1 = {"bodies": 1, "tol": 0.003, "bbox": {"min": [bx0, by0, 0], "max": [bx1, by1, t]}}
    if v1 is not None: exp1["volume_mm3"] = v1
    rep["step1_batch"] = {"commands": plate, "expect": exp1}
    if "fg_file" in rep:
        relief = [{"command": "sketch.create", "params": {"plane": {"origin": [0, 0, "plaat_dikte"], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]}, "name": "Relief"}},
                  ins(rep["fg_file"]), {"command": "sketch.finish", "params": {}},
                  {"command": "solid.extrude", "params": {"distance": "relief_hoogte", "operation": "join", "name": "Relief"}}]
        sep = "--separate" in sys.argv
        if sep:
            relief[-1]["params"].update({"operation": "new", "body_name": "Logo"})
        exp2 = {"tol": 0.003, "bbox": {"min": [min(ax0, bx0), min(ay0, by0), 0], "max": [max(ax1, bx1), max(ay1, by1), t + rh]}}
        if not sep: exp2["bodies"] = 1   # with --separate: the plate plus one body per loose logo part
        if v1 is not None and afg is not None: exp2["volume_mm3"] = round(v1 + afg * k * k * rh, 2)
        rep["step2_batch"] = {"commands": relief, "expect": exp2}
        if v1 is not None and afg is not None:
            rep["step3_check_parameters"] = {"set": {"plaat_dikte": f"{t*1.5:g} mm", "relief_hoogte": f"{rh*1.5:g} mm"},
                "report": ["measure", "errors"], "summary": True,
                "expect_volume_mm3": round(a0 * k * k * t * 1.5 + afg * k * k * rh * 1.5, 2), "expect_height_mm": round((t + rh) * 1.5, 3)}
    if "step2_batch" not in rep and v1 is not None:
        rep["step3_check_parameters"] = {"set": {"plaat_dikte": f"{t*1.5:g} mm"}, "report": ["measure", "errors"], "summary": True,
            "expect_volume_mm3": round(v1 * 1.5, 2), "expect_height_mm": round(t * 1.5, 3)}
    print(json.dumps(rep, indent=1))

main()
