---
name: svg-logo-to-blender
description: Turn any SVG logo into a clean 3D object in Blender, in the logo's own colours, and export it as a .blend scene, a GLB for the web and a rendered still or a turning video. Use when someone wants their logo in 3D, in Blender, as a 3D asset, a GLB/glTF, or a turntable render. Works with small local models such as Bonsai 2.5 27B.
license: MIT
compatibility: Requires Blender 4.2 or newer (tested on 5.3, Cycles on CPU or GPU) and, for videos, ffmpeg with libvpx-vp9 and libx264. Runs Blender headless from a terminal; no Blender MCP server needed.
metadata:
  author: viaalink
  version: "1.0.0"
  tags: "blender,svg,logo,3d,glb,gltf,render,turntable,local-llm,bonsai"
---

# SVG logo → 3D object in Blender

Result: every shape of the logo as a filled, extruded solid with a small rounded rim, one
object per colour, standing upright. Files in the output folder: `logo.blend`, `logo.glb`,
`preview.png`, `report.json`, and with a turntable also `frames/`, `turntable.webm`
(transparent), `turntable.mp4`, `turntable.gif`.

Two scripts in this skill's `scripts/` folder do all the work. **Do not write Blender Python
yourself**: run the scripts and read what they print.

## Rules

1. Never type numbers you did not get from the user or from a script's output.
2. One command at a time; read its output before the next.
3. A script that prints `Traceback`, `"ok": false` or exits with a message: report the last
   line and stop after one fix attempt (a wrong path or option). Never edit the scripts.
4. A turntable render takes minutes on a CPU: run it in the foreground with the longest
   timeout your terminal tool allows, and do not start it twice.

## Steps

**1. Build and render a still** (in the work folder):

```
blender -b --factory-startup --python <skill folder>/scripts/logo3d.py -- logo.svg --out <work folder>/blender
```

Add the user's wishes as options, and only those:

| The user asks for | Option |
|---|---|
| a real size ("10 cm wide") | `--width 100` (mm) |
| thicker or thinner | `--depth MM` (default 6) |
| one colour for everything | `--colour #rrggbb` |
| a turning video, a showcase, something for a website or social media | `--render turntable` |
| a longer or shorter turn | `--seconds S` (default 6) |
| a bigger or smaller video | `--size PX` (default 800) |
| a quick draft | `--samples 16` |

Read the `REPORT {...}` line and tell the user: the size (`size_mm`), the colours with the
number of shapes each, and the files.

**2. Look at `preview.png`** if you can see images. If you cannot, say that the user should.

**3. Only with `--render turntable`: encode**:

```
bash <skill folder>/scripts/encode.sh <work folder>/blender
```

It prints one JSON line; `ok` must be true and every `*_bytes` above 0.

**4. Report**: the files with what each is for. `logo.blend` opens in Blender (one object per
colour, under the empty `logo`); `logo.glb` loads in three.js, `<model-viewer>`, Unity and
Unreal; the WebM has a transparent background for websites:

```html
<video autoplay loop muted playsinline width="400">
  <source src="turntable.webm" type="video/webm">
  <source src="turntable.mp4" type="video/mp4">
</video>
```

## Small local models

Written so a 27B model can follow it: one or two commands, one check each. Load only a
terminal and file access. Background: [models/bonsai-2.5.md](../../models/bonsai-2.5.md).

## When it does not fit

- **Text** in the SVG is not imported; ask for the logo with text converted to paths.
- **Gradients, images and filters** are not 3D shapes; the script uses each shape's fill
  colour, and a shape with only a gradient comes out black.
- **A printable model** (STL, 3MF for a 3D printer): use the skill `svg-logo-to-3d` instead.
