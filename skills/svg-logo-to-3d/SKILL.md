---
name: svg-logo-to-3d
description: Turn an SVG logo into a parametric, printable 3D plate in SolidCraft over MCP. The background colour becomes a plate, the other colours become raised relief; exports STL and STEP. Works with small local models such as Bonsai 2.5 27B.
license: MIT
compatibility: Requires SolidCraft's MCP server (solidcraft-cli mcp, tested on SolidCraft 0.46.2) and Python 3 (standard library only). Tested with Hermes Agent and Bonsai 2.5 27B on llama.cpp.
metadata:
  author: viaalink
  version: "1.0.0"
  tags: "cad,solidcraft,svg,logo,3d-print,stl,step,mcp,local-llm,bonsai"
---

# SVG logo → 3D plate (SolidCraft)

Result: one solid body. The logo's first (back-most) colour becomes a plate (`plaat_dikte`,
default 4 mm); every other colour stands on top as relief (`relief_hoogte`, default 2 mm).
Z is up, the plate lies on Z = 0, and the SVG sheet maps to X/Y 0..width.
Files: `<name>-3d.sc` (SolidCraft design), `<name>-3d.stl` and `<name>-3d.step`.

The recipe below is tested on SolidCraft 0.46.2. **Do not explore** with `list_commands`,
`describe_command` or `skill_reference`: every command and field you need is here.

## Rules (read these first)

1. **Never type geometry, paths or numbers yourself.** A script computes them. Copy its JSON
   into the tool call exactly as printed.
2. One tool call at a time. Read each reply before the next call.
3. A reply with `"ok": false` or a `mismatch`: read the message, fix that one field, retry
   once. Never send the same failing call twice.
4. If a tool says the server is "unreachable": stop and tell the user. Do not sleep and retry.
5. Parameter names are plain ASCII: `plaat_dikte` (plate thickness), `relief_hoogte` (relief height).

## Small local models

This skill is written so a 27B model can follow it: the script computes every number, and
SolidCraft checks every stage. Load only the tools it needs (`solidcraft`, a terminal, file
access). Background: [models/bonsai-2.5.md](../../models/bonsai-2.5.md).

## Steps

**1. Split the logo** (terminal, in the work folder). The script is `scripts/svg_layers.py` in
this skill's folder (for Hermes: `~/.hermes/skills/<category>/svg-logo-to-3d/`). Pass exactly the
options the task gives; add `--width <mm>` only when the user names a width (without it,
1 SVG unit = 1 mm):

```
python3 <skill folder>/scripts/svg_layers.py logo.svg --plate 4 --relief 2
```

Options the task may ask for:
- `--base rounded --margin 6 [--corner 9] [--base-colour #ffffff]`: for a logo **without a background
  of its own**: a rounded plate under the whole logo (margin in mm), the logo raised on it.
- `--separate`: the logo stays separate from the plate (the plate plus one body per loose logo
  part), so a slicer such as Bambu Studio can give plate and logo their own filament colour.
  Then export `.3mf` in step 6 as well; the relief check has no body count.

It prints JSON with `layers` (fill colour, shapes, area per layer), `step1_batch`,
`step2_batch` and `step3_check_parameters`. Tell the user in two lines what it found:
which colour is the plate and which shapes become relief, with the `type` and `area_mm2` the
script printed. Do not work out radii or sizes yourself.

**2. New design**: `new_design` with `{"name": "<name>-3d"}`.

**3. Plate**: `batch` with the `step1_batch` object as its arguments (`commands` and
`expect`). The reply must have `"expectation": {"ok": true}`.

**4. Relief** (only if `step2_batch` exists): `batch` with `step2_batch`.
Again `"expectation": {"ok": true}`, still 1 body.

**5. Parameter test**: `check_parameters` with `set`, `report` and `summary` from
`step3_check_parameters`. Compare `measure.total.volume_mm3` with `expect_volume_mm3`
(within 0.5 %) and the bbox max Z with `expect_height_mm`. `errors` must be empty.

**6. Save and export** (absolute paths, in the work folder):
- `save` `{"path": "<folder>/<name>-3d.sc"}`
- `execute` `{"command": "file.export", "params": {"path": "<folder>/<name>-3d.stl"}}`
- the same with `.step` (and `.3mf` when `--separate` was used: keeps the parts apart for a
  multi-colour print)

**7. Report** to the user, short:
parameters and values · volume · size (X × Y × Z mm) · result of the parameter test ·
the three file paths · anything that did not come out right.

## What the script handles (and why)

- Group and element `transform`s (translate, scale, rotate, matrix) are applied: the layer files carry
  them, and areas and the expected bounding box include them.
- SVG y runs down. Every insert uses `align: "center"` with `at` at the sheet's middle, so the
  sheet lands on X/Y 0..width whatever the viewBox origin is.
- `<rect rx>` loses its rounded corners in SolidCraft's SVG import; the script rewrites it as a
  path with arcs.
- Areas and the expected bounding box come from the real geometry: paths (lines, beziers, arcs)
  are flattened, and a subpath inside another is a hole (a shape inside that hole is solid again).
- The relief sketch sits on a plane at `Z = plaat_dikte` (`plane: {origin: [0,0,"plaat_dikte"],
  x_dir, y_dir}`), so it follows the parameter.
- All layers keep the SVG's viewBox and are inserted with `size_from: "viewbox"`, so they line up.

## When it does not fit

- **One colour only** (no background): without `--base`, `step1_batch` extrudes the logo itself as
  the plate; there is no `step2_batch`, and step 5 only changes `plaat_dikte`. A logo made of loose
  parts then becomes loose pieces: use `--base rounded` for one printable object.
- **Relief shapes that overlap each other**: their areas are summed, so the expected volume is
  too high; report the measured volume and say the shapes overlap.
- **Text (`<text>`)** becomes sketch text and **gradients/strokes** are ignored: ask for the
  logo with text converted to paths.
- **Relief overlapping the plate edge**, several bodies, or `expect` keeps failing: stop after one
  fix attempt and report what SolidCraft measured.
- **Size later**: the width is set at insert. A different size means a new run with `--width`.
