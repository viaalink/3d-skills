"""Turn an SVG logo into a clean 3D object in Blender, and render it.

  blender -b --factory-startup --python logo3d.py -- logo.svg --out DIR
      [--width MM] [--depth MM] [--bevel MM] [--layer-step MM] [--colour #rrggbb]
      [--render still|turntable] [--seconds S] [--fps F] [--size PX] [--samples N]

Every shape of the logo becomes a filled, extruded solid with a small rounded rim, in its
own colour from the SVG (CSS <style> rules, style="" and fill= are all read; @media blocks
such as dark mode are ignored). Shapes later in the file sit slightly in front of earlier
ones, so overlapping colours never flicker. The logo stands upright, facing the camera.

Output in DIR:
  logo.blend        the scene: one object per colour under the empty "logo", camera, lights
  logo.glb          the model for the web, three.js, game engines (metres, Y up)
  preview.png       one still, transparent background
  frames/####.png   with --render turntable: one full turn, seamless
  report.json       what was built: size, colours, parts, files
and prints  REPORT {...}  as its last line. Encode a turntable with encode.sh.
Standard library + bpy only. Tested on Blender 5.3 (Cycles, CPU or GPU).
"""
import json, math, os, re, sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default, cast=str):
    return cast(argv[argv.index(name) + 1]) if name in argv else default


SVG_IN = os.path.abspath(argv[0])
OUT = os.path.abspath(opt("--out", os.path.join(os.path.dirname(SVG_IN), "blender")))
WIDTH = opt("--width", 100.0, float)        # real width of the logo, mm
DEPTH = opt("--depth", 6.0, float)          # thickness, mm
BEVEL = opt("--bevel", -1.0, float)         # rounded rim, mm (default: depth / 6, at most 0.8)
STEP = opt("--layer-step", 0.4, float)      # how far each later shape sits in front, mm
RENDER = opt("--render", "still")
SECONDS = opt("--seconds", 6.0, float)
FPS = opt("--fps", 24, int)
SIZE = opt("--size", 800, int)
SAMPLES = opt("--samples", 32, int)
os.makedirs(OUT, exist_ok=True)
if RENDER not in ("still", "turntable"):
    sys.exit("--render must be still or turntable")

import xml.etree.ElementTree as ET

NAMED = {"black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000", "blue": "#0000ff",
         "currentcolor": "#000000"}
SHAPES = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "line"}


def norm_colour(v):
    v = (v or "").strip().lower()
    if v in NAMED:
        return NAMED[v]
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        return "#" + "".join(c * 2 for c in v[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        return v
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m:
        return "#" + "".join(f"{int(x):02x}" for x in m.groups())
    return None if v in ("", "inherit") else ("none" if v in ("none", "transparent") else None)


def normalise_svg(path, out):
    """Write a copy where every shape carries its computed fill as an attribute (CSS <style>
    rules outside @media, style="", fill=, inherited from groups), so Blender's importer
    fills it. Returns the copy's path and the fills in document order."""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree = ET.parse(path)
    root = tree.getroot()
    tag = lambda e: e.tag.split("}")[-1]
    css = ""
    for e in root.iter():
        if tag(e) == "style" and e.text:
            css += e.text
    while "@media" in css:                       # drop @media blocks (dark mode etc.)
        i = css.index("@media"); j = css.index("{", i); d = 0
        for k in range(j, len(css)):
            d += {"{": 1, "}": -1}.get(css[k], 0)
            if d == 0:
                break
        css = css[:i] + css[k + 1:]
    rules = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        m = re.search(r"(?:^|;)\s*fill\s*:\s*([^;]+)", body)
        if m:
            for one in sel.split(","):
                rules.append((one.strip(), m.group(1).strip()))

    def own_fill(e):
        st = dict(kv.split(":", 1) for kv in (e.get("style") or "").split(";") if ":" in kv)
        st = {k.strip(): v.strip() for k, v in st.items()}
        if "fill" in st:
            return st["fill"]
        hit = None
        for sel, val in rules:
            if sel == tag(e) or (sel.startswith(".") and sel[1:] in (e.get("class") or "").split()) \
                    or (sel.startswith("#") and sel[1:] == e.get("id")):
                hit = val
        return hit if hit is not None else e.get("fill")

    fills = []

    def walk(e, inherited):
        f = own_fill(e)
        here = norm_colour(f) if f is not None else None
        cur = here or inherited
        if tag(e) in SHAPES:
            fill = cur or "#000000"              # SVG's default fill is black
            if fill != "none":
                e.set("fill", fill)
                if e.get("style"):
                    e.set("style", re.sub(r"fill\s*:[^;]*;?", "", e.get("style")))
                fills.append(fill)
        for c in list(e):
            walk(c, cur)

    walk(root, None)
    for e in list(root.iter()):
        for c in list(e):
            if tag(c) == "style":
                e.remove(c)
    root.attrib.pop("fill", None)
    tree.write(out)
    return out, fills



SVG, FILLS = normalise_svg(SVG_IN, os.path.join(OUT, "logo-normalised.svg"))
if not FILLS:
    sys.exit("no filled shapes in the SVG (text must be converted to paths)")


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def material(hexc):
    name = "logo " + hexc
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*[srgb_to_linear(int(hexc[i:i + 2], 16) / 255) for i in (1, 3, 5)], 1)
    b.inputs["Roughness"].default_value = 0.45
    return m


# ── scene and import ───────────────────────────────────────────────────
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
before = set(bpy.data.objects)
bpy.ops.import_curve.svg(filepath=SVG)
curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
if not curves:
    sys.exit("no shapes imported from the SVG")
# The importer keeps document order and names materials after the fill; read the fill back
# from our normalised file, in the same order.
if len(curves) != len(FILLS):
    print(f"note: {len(curves)} curves imported for {len(FILLS)} filled shapes")
lo = Vector((min(min((o.matrix_world @ Vector(c)).x for c in o.bound_box) for o in curves),
             min(min((o.matrix_world @ Vector(c)).y for c in o.bound_box) for o in curves), 0))
hi = Vector((max(max((o.matrix_world @ Vector(c)).x for c in o.bound_box) for o in curves),
             max(max((o.matrix_world @ Vector(c)).y for c in o.bound_box) for o in curves), 0))
bevel = BEVEL if BEVEL >= 0 else min(0.8, DEPTH / 6)
k = (WIDTH - 2 * bevel) / (hi.x - lo.x)            # Blender units = mm; the rim adds a bevel each side
mid = (lo + hi) / 2
root = bpy.data.objects.new("logo", None)
scene.collection.objects.link(root)
colour_of = {}
level, prev = 0, None
for i, o in enumerate(curves):
    hexc = opt("--colour", "") or (FILLS[i] if i < len(FILLS) else FILLS[-1])
    if prev is not None and hexc != prev:
        level += 1                                 # a new colour sits a little in front
    prev = hexc
    c = o.data
    c.dimensions = "2D"
    c.fill_mode = "BOTH"
    c.extrude = max(0.01, DEPTH / 2 - bevel) / k
    c.bevel_depth = bevel / k
    c.bevel_resolution = 3
    c.materials.clear()
    c.materials.append(material(hexc))
    o.location = ((o.location.x - mid.x) * k, (o.location.y - mid.y) * k, level * STEP)
    o.scale = (k, k, k)
    o.parent = root
    colour_of[o.name] = hexc
# Merge per colour into one mesh object each: easy to select, recolour and print.
bpy.ops.object.select_all(action="DESELECT")
for o in curves:
    o.select_set(True)
bpy.context.view_layer.objects.active = curves[0]
bpy.ops.object.convert(target="MESH")
meshes = [o for o in bpy.context.selected_objects if o.type == "MESH"]
by_colour = {}
for o in meshes:
    by_colour.setdefault(o.data.materials[0].name.split(" ", 1)[1], []).append(o)
objs = []
for hexc, group in by_colour.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in group:
        o.select_set(True)
    bpy.context.view_layer.objects.active = group[0]
    if len(group) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = "logo " + hexc
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for f in o.data.polygons:
        f.use_smooth = False
    objs.append(o)
root.rotation_euler = (math.radians(90), 0, 0)    # stand upright, facing -Y (the camera)
bpy.context.view_layer.update()

pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
size_mm = [round(max(p[a] for p in pts) - min(p[a] for p in pts), 2) for a in range(3)]
centre = Vector([(max(p[a] for p in pts) + min(p[a] for p in pts)) / 2 for a in range(3)])
root.location -= centre
bpy.context.view_layer.update()

# ── camera and light, fitted to the logo ───────────────────────────────
reach = max(size_mm[0], size_mm[2]) / 2           # half the larger of width and height
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 70
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
dist = reach * 1.2 / math.tan(cam_data.angle / 2)
cam.location = (dist * math.sin(math.radians(-18)), -dist * math.cos(math.radians(-18)), dist * 0.22)
cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
for name, loc, energy, sz in (("key", (-1.4, -1.8, 2.0), 9e5, 2.2), ("rim", (1.6, 1.8, 1.2), 4e5, 1.6)):
    L = bpy.data.lights.new(name, "AREA")
    s = reach / 50
    L.energy, L.size = energy * s * s, sz * reach
    lo_ = bpy.data.objects.new(name, L)
    lo_.location = Vector(loc) * reach * 2.4
    lo_.rotation_euler = (Vector((0, 0, 0)) - lo_.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(lo_)
world = bpy.data.worlds.new("world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.9, 0.92, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.3
scene.world = world

FRAMES = round(SECONDS * FPS)
scene.frame_start, scene.frame_end = 1, max(1, FRAMES)
scene.render.fps = FPS
turn = bpy.data.objects.new("turntable", None)
scene.collection.objects.link(turn)
root.parent = turn
if RENDER == "turntable":
    for f in range(1, FRAMES + 1):
        turn.rotation_euler = (0, 0, 2 * math.pi * (f - 1) / FRAMES)   # frame FRAMES+1 == frame 1
        turn.keyframe_insert("rotation_euler", frame=f)
    ad = turn.animation_data.action
    for fc in getattr(ad, "fcurves", []):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    for layer in getattr(ad, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"

scene.render.engine = "CYCLES"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.seed = 7
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = True
            scene.cycles.device = "GPU"
            break
except Exception:
    pass
scene.render.resolution_x = scene.render.resolution_y = SIZE
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "Standard"   # keeps brand colours as given

# ── save, export, render ───────────────────────────────────────────────
scene.frame_set(1)
blend = os.path.join(OUT, "logo.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend)
glb = os.path.join(OUT, "logo.glb")
turn.scale = (0.001, 0.001, 0.001)                 # glTF is in metres
bpy.context.view_layer.update()
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=False, export_animations=False,
                          export_cameras=False, export_lights=False)
turn.scale = (1, 1, 1)
scene.frame_set(1 + FRAMES // 8 if RENDER == "turntable" else 1)
scene.render.filepath = os.path.join(OUT, "preview.png")
bpy.ops.render.render(write_still=True)
frames_dir = os.path.join(OUT, "frames")
if RENDER == "turntable":
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.filepath = os.path.join(frames_dir, "####")
    bpy.ops.render.render(animation=True)

report = {
    "svg": SVG_IN,
    "size_mm": {"width": size_mm[0], "height": size_mm[2], "depth": size_mm[1]},
    "colours": {h: len(g) for h, g in by_colour.items()},
    "shapes": len(curves),
    "objects": [o.name for o in objs],
    "render": RENDER, "device": scene.cycles.device,
    "blend": blend, "glb": glb, "glb_bytes": os.path.getsize(glb),
    "preview": os.path.join(OUT, "preview.png"),
    "frames": FRAMES if RENDER == "turntable" else 0,
    "frames_written": len([f for f in os.listdir(frames_dir) if f.endswith(".png")]) if RENDER == "turntable" else 0,
}
json.dump(report, open(os.path.join(OUT, "report.json"), "w"), indent=1)
print("REPORT " + json.dumps(report))
