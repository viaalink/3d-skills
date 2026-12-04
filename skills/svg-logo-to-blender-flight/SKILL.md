---
name: svg-logo-to-blender-flight
description: Turn a two-winged SVG logo (a butterfly, bird or any mark with a left and a right half) into a 3D Blender model that flaps its wings in a seamless loop, and render it as a transparent WebM, an MP4 and a GIF for a website. Works with small local models such as Bonsai 2.5 27B.
license: MIT
compatibility: Requires Blender 4.2 or newer (tested on 5.3, Cycles on CPU or GPU), ffmpeg with libvpx-vp9 and libx264, and Python's standard library. Runs Blender headless from a terminal; no Blender MCP server needed.
metadata:
  author: viaalink
  version: "1.1.0"
  tags: "blender,svg,logo,animation,butterfly,webm,3d,local-llm,bonsai"
---

# SVG logo → flying 3D animation (Blender)

Result: the logo as a 3D object in its own colour, split into a left and a right wing that flap
about the centre line, with a small bob and sway, looping without a jump. Files in the output
folder: `flight.blend`, `preview.png`, `frames/`, `flight.webm` (transparent, for websites),
`flight.mp4` (on white), `flight.gif`, `report.json`.

Two scripts in this skill's `scripts/` folder do all the work. **Do not write Blender Python
yourself** and do not explore Blender's API: run the scripts and read what they print.

## Rules

1. Never type numbers you did not get from the user or from a script's output.
2. One command at a time; read its output before the next.
3. A script that prints `Traceback` or `"ok": false`: report the last line of the error and stop
   after one fix attempt (a wrong path or option). Never edit the scripts.
4. Rendering takes minutes on a CPU. Run it in the foreground with a long timeout (20 minutes);
   do not start it twice.

## Steps

**1. Preview** (fast, one still). In the work folder:

```
blender -b --factory-startup --python <skill folder>/scripts/flight.py -- logo.svg --out <work folder>/flight --preview-only
```

Read the `REPORT {...}` line. Check:
- `parts.left` ≥ 1 and `parts.right` ≥ 1 (otherwise the logo has no two halves: stop and say so);
- `colour` is the logo's colour.
Tell the user in two lines: how many parts per wing, the colour, the size (`logo_mm`).

**2. Look at the preview** if you can see images (`preview.png`): the whole logo must be in the
picture, not cut off. If you cannot see images, say that the user should look at it.

**3. Full loop**: the same command without `--preview-only`. Pass the user's options if they gave
any:

| Option | Default | Meaning |
|---|---|---|
| `--flap DEG` | 38 | wing stroke each way |
| `--flaps N` | 2 | wing beats per loop |
| `--seconds S` | 2 | loop length |
| `--size PX` | 800 | square video size |
| `--samples N` | 32 | render quality (16 for a quick draft) |
| `--depth MM` | 6 | thickness of the 3D logo (logo is 100 mm wide) |
| `--colour #rrggbb` | the SVG's fill | override the colour |

Check `frames_written` equals `frames` in the REPORT line.

**4. Encode**:

```
bash <skill folder>/scripts/encode.sh <work folder>/flight
```

It prints one JSON line. `ok` must be true and every `*_bytes` above 0.

**5. Report** to the user: the three video files with their sizes, the frame count and length,
the `.blend` path (to tweak in Blender), and how to show it on a website:

```html
<video autoplay loop muted playsinline width="400">
  <source src="flight.webm" type="video/webm">   <!-- transparent: Chrome, Firefox, Edge -->
  <source src="flight.mp4" type="video/mp4">     <!-- white background: Safari -->
</video>
```

## Small local models

This skill is written so a 27B model can follow it: two commands and one check each. Load only
a terminal and file access. Background: [models/bonsai-2.5.md](../../models/bonsai-2.5.md).

## When it does not fit

- **One piece only** (the halves touch or overlap): the script stops with "could not find two
  wings". The logo needs a gap between its halves, or the user has to split it in an editor.
- **More than two wings, or a body in the middle**: every part left of the centre line goes to
  the left wing. A middle body then flaps with one side; say so.
- **Colours**: fills set in CSS (`<style>`), in `style=""` or as `fill=` are all read, and
  shapes are always filled. `parts_across_centre` in the REPORT counts parts that run across
  the centre line: they move with one wing. Say so when it is above 0.
- **Just a 3D logo**, without flying: use the skill `svg-logo-to-blender`.
- **Text** in the SVG is not imported; ask for the logo with text converted to paths.
