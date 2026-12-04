"""Turn a two-winged SVG logo into a flying 3D animation in Blender.

  blender -b --factory-startup --python flight.py -- logo.svg --out DIR
      [--depth MM] [--flap DEG] [--flaps N] [--seconds S] [--fps F] [--size PX]
      [--samples N] [--preview-only] [--colour #rrggbb]

The logo's loose parts are split into a left and a right wing by which side of the
centre line they lie on. Each wing is extruded (with a small rounded rim), parented
to a hinge on the centre line, and flaps about it in a seamless loop while the whole
mark bobs and tilts a little. Output in DIR:

  flight.blend        the scene, ready to open and tweak
  preview.png         one still at a mid-flap frame (always rendered)
  frames/####.png     the loop, transparent background (unless --preview-only)
  report.json         what was built and rendered: parts per wing, size, frames, paths

Encode the frames with encode.sh (WebM with alpha for the web, MP4 on white).
Standard library + bpy only. Tested on Blender 5.3 (Cycles, CPU or GPU).
"""
import json, math, os, re, sys

import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default, cast=str):
    return cast(argv[argv.index(name) + 1]) if name in argv else default


SVG = os.path.abspath(argv[0])
OUT = os.path.abspath(opt("--out", os.path.join(os.path.dirname(SVG), "flight")))
DEPTH = opt("--depth", 6.0, float)          # wing thickness, mm (logo scaled to 100 mm wide)
FLAP = opt("--flap", 38.0, float)           # wing stroke, degrees each way
FLAPS = opt("--flaps", 2, int)              # wing beats per loop
SECONDS = opt("--seconds", 2.0, float)      # loop length
FPS = opt("--fps", 24, int)
SIZE = opt("--size", 800, int)
SAMPLES = opt("--samples", 32, int)
PREVIEW_ONLY = "--preview-only" in argv
os.makedirs(OUT, exist_ok=True)


def svg_colour():
    given = opt("--colour", "")
    if given:
        return given
    fills = re.findall(r'fill[=:]\s*"?(#[0-9a-fA-F]{6})', open(SVG).read())
    return max(set(fills), key=fills.count) if fills else "#e04a46"


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


# ── scene ──────────────────────────────────────────────────────────────
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
FRAMES = round(SECONDS * FPS)
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = FPS

# ── import and measure ─────────────────────────────────────────────────
before = set(bpy.data.objects)
bpy.ops.import_curve.svg(filepath=SVG)
curves = [o for o in bpy.data.objects if o not in before]
if not curves:
    sys.exit("no shapes imported from the SVG")
bpy.ops.object.select_all(action="DESELECT")
for o in curves:
    o.select_set(True)
bpy.context.view_layer.objects.active = curves[0]
if len(curves) > 1:
    bpy.ops.object.join()
logo = bpy.context.view_layer.objects.active
k = 100.0 / logo.dimensions.x                      # 100 mm wide, in Blender units of 1 mm
logo.data.extrude = DEPTH / 2 / k
logo.data.bevel_depth = min(0.8, DEPTH / 6) / k
logo.data.bevel_resolution = 3
bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
logo.scale = (k, k, k)
bpy.ops.object.convert(target="MESH")
logo = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
logo.location = (0, 0, 0)
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
bm = bmesh.new()
bm.from_mesh(logo.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(logo.data)
bm.free()

# ── split into wings by loose part ─────────────────────────────────────
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.separate(type="LOOSE")
bpy.ops.object.mode_set(mode="OBJECT")
parts = [o for o in bpy.context.selected_objects]
cx = 0.0
left, right = [], []
for p in parts:
    centre = sum((p.matrix_world @ Vector(c) for c in p.bound_box), Vector()) / 8
    (left if centre.x < cx else right).append(p)


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    return o


if not left or not right:
    sys.exit(f"could not find two wings: {len(left)} part(s) left of the centre, {len(right)} right")
wing_l, wing_r = join(left, "wing_left"), join(right, "wing_right")

# ── material from the logo's own colour ────────────────────────────────
hexc = svg_colour().lstrip("#")
rgb = [srgb_to_linear(int(hexc[i:i + 2], 16) / 255) for i in (0, 2, 4)]
mat = bpy.data.materials.new("logo")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (*rgb, 1)
bsdf.inputs["Roughness"].default_value = 0.42
for w in (wing_l, wing_r):
    w.data.materials.clear()
    w.data.materials.append(mat)
    for f in w.data.polygons:
        f.use_smooth = False

# ── rig: body empty → hinges on the centre line (axis = logo's Y) → wings ──
body = bpy.data.objects.new("body", None)
scene.collection.objects.link(body)
hinges = {}
for side, w, sign in (("left", wing_l, 1), ("right", wing_r, -1)):
    h = bpy.data.objects.new(f"hinge_{side}", None)
    scene.collection.objects.link(h)
    h.parent = body
    w.parent = h
    hinges[side] = (h, sign)

# Lay the mark down as a butterfly seen from the front and a little above: the logo's Y axis
# (its body line) points away from the camera, wings spread along X.
body.rotation_euler = (math.radians(62), 0, 0)

for f in range(1, FRAMES + 1):
    t = (f - 1) / FRAMES                     # 0..1, seamless: frame FRAMES+1 == frame 1
    beat = math.sin(2 * math.pi * FLAPS * t)
    for side, (h, sign) in hinges.items():
        h.rotation_euler = (0, math.radians(sign * FLAP * beat), 0)
        h.keyframe_insert("rotation_euler", frame=f)
    body.location = (0, 0, 4.0 * math.sin(2 * math.pi * FLAPS * t - 0.9))     # rise on the down stroke
    body.rotation_euler = (math.radians(62 + 4 * math.sin(2 * math.pi * t)), 0,
                           math.radians(6 * math.sin(2 * math.pi * t)))      # gentle sway, once per loop
    body.keyframe_insert("location", frame=f)
    body.keyframe_insert("rotation_euler", frame=f)
for o in [body] + [h for h, _ in hinges.values()]:
    ad = o.animation_data
    if ad and ad.action:
        for layer in getattr(ad.action, "layers", []):
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "LINEAR"
        for fc in getattr(ad.action, "fcurves", []):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

# ── camera, light, render settings ─────────────────────────────────────
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 70
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.location = (0, -235, 44)
direction = Vector((0, 0, 4)) - cam.location
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
key = bpy.data.lights.new("key", "AREA")
key.energy = 9e5
key.size = 220
kl = bpy.data.objects.new("key", key)
kl.location = (-160, -220, 260)
kl.rotation_euler = (Vector((0, 0, 0)) - kl.location).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(kl)
rim = bpy.data.lights.new("rim", "AREA")
rim.energy = 4e5
rim.size = 160
rl = bpy.data.objects.new("rim", rim)
rl.location = (180, 220, 160)
rl.rotation_euler = (Vector((0, 0, 0)) - rl.location).to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(rl)
world = bpy.data.worlds.new("world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.9, 0.92, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.25
scene.world = world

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

# Fit: make sure the widest flap pose stays inside the frame.
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "flight.blend"))

# ── render ─────────────────────────────────────────────────────────────
mid = 1 + FRAMES // (4 * FLAPS)                    # top of the first up stroke
scene.frame_set(mid)
scene.render.filepath = os.path.join(OUT, "preview.png")
bpy.ops.render.render(write_still=True)
frames_dir = os.path.join(OUT, "frames")
if not PREVIEW_ONLY:
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.filepath = os.path.join(frames_dir, "####")
    bpy.ops.render.render(animation=True)

dims = [round(v, 2) for v in (wing_l.dimensions + Vector())]
report = {
    "svg": SVG,
    "colour": "#" + hexc,
    "parts": {"left": len(left), "right": len(right)},
    "logo_mm": [100.0, round(100.0 * (max(wing_l.dimensions.y, wing_r.dimensions.y)) / 100.0, 2), DEPTH],
    "flap_deg": FLAP, "flaps_per_loop": FLAPS, "fps": FPS, "frames": FRAMES, "seconds": SECONDS,
    "size_px": SIZE, "device": scene.cycles.device,
    "blend": os.path.join(OUT, "flight.blend"),
    "preview": os.path.join(OUT, "preview.png"),
    "frames_dir": None if PREVIEW_ONLY else frames_dir,
    "frames_written": 0 if PREVIEW_ONLY else len([f for f in os.listdir(frames_dir) if f.endswith(".png")]),
}
json.dump(report, open(os.path.join(OUT, "report.json"), "w"), indent=1)
print("REPORT " + json.dumps(report))
