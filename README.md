# Viaalink 3D & CAD Skills

Agent skills ([agentskills.io](https://agentskills.io) format) for 3D and CAD work in
**SolidCraft** and **Blender**. Each skill moves the hard part (geometry, numbers, file formats)
into a script, so the model only runs, checks and reports. That makes them work with small
local models such as **Bonsai 2.5 27B**, and with any agent that reads `SKILL.md` files:
Hermes Agent, Claude Code, Codex, Cursor, Gemini CLI and others.

Made by [Viaalink](https://viaalink.com). Separate from the [Viaalink product skills](https://github.com/viaalink/skills).

## Skills

| Skill | Tool | What it does |
| :--- | :--- | :--- |
| [`svg-logo-to-3d`](skills/svg-logo-to-3d/SKILL.md) | SolidCraft | Turns an SVG logo into a parametric 3D plate: background colour as the plate, the other colours as raised relief, STL, STEP and 3MF export. With `--base rounded --separate` it adds a plate behind a one-colour logo and keeps the logo as its own bodies, ready for a two-colour print. |
| [`svg-logo-to-blender`](skills/svg-logo-to-blender/SKILL.md) | Blender | Turns any SVG logo into a clean 3D object in its own colours: a `.blend` scene, a GLB for the web and a still or a turning video with a transparent background. |
| [`svg-logo-to-blender-flight`](skills/svg-logo-to-blender-flight/SKILL.md) | Blender | Turns a two-winged SVG logo (a butterfly, a bird) into a 3D model that flaps its wings in a seamless loop, rendered as a transparent WebM, an MP4 and a GIF for a website. |

![Badge](docs/badge-v.gif) ![Ring](docs/ring.gif) ![Leaf](docs/blad.gif)

*Three example logos, built by Bonsai 2.5 27B on one Intel Arc Pro B70: 36 seconds to just over
2 minutes each, volume within 0.02 % of the computed one. Shown in the logos' own colours; the
model and the STL/STEP files have no colour.*

## Models

Each skill has a short "Small local models" section. What we learned per model is in
[`models/`](models/):

- [Bonsai 2.5 27B](models/bonsai-2.5.md): recipe instead of discovery, the script computes and
  the model copies, few tools, and a fix for empty tool arguments with llama.cpp.

## Install

Any agent that supports the skills CLI:

```bash
npx skills add viaalink/3d-skills
```

Hermes Agent:

```bash
git clone https://github.com/viaalink/3d-skills
mkdir -p ~/.hermes/skills/creative
cp -r 3d-skills/skills/* ~/.hermes/skills/creative/
```

## Run `svg-logo-to-3d` with Hermes and a local model

0. Install SolidCraft from [solidcraft.io](https://solidcraft.io) or its [releases page](https://github.com/tangency-labs/solidcraft/releases). The command-line tool `solidcraft-cli` comes with it.

1. Add SolidCraft's MCP server to `~/.hermes/config.yaml`:

   ```yaml
   mcp_servers:
     solidcraft:
       command: solidcraft-cli
       args: ["mcp", "--headless", "--compact", "--allow-path", "/path/to/work"]
   ```

2. Start Hermes with the skill preloaded and only the tools it needs:

   ```bash
   cd /path/to/work
   hermes chat -m bonsai-2.5-27b --provider <your llama.cpp provider> \
     -s svg-logo-to-3d -t solidcraft,terminal,file
   ```

3. Give it the task, for example:

   ```
   Use the skill svg-logo-to-3d. Work folder: /path/to/work. Logo: logo.svg.
   Make a 3D plate of it: plate 4 mm, relief 2 mm. Run the script with:
   --plate 4 --relief 2. File names: logo-3d.
   ```

## Run the Blender skills

Needs Blender 4.2 or newer and ffmpeg; no MCP server. Load only a terminal and file access:

```bash
hermes chat -m bonsai-2.5-27b --provider <your llama.cpp provider> \
  -s svg-logo-to-blender,svg-logo-to-blender-flight -t terminal,file
```

```
Here is my logo: /path/to/work/logo.svg. I want it in 3D for my website.
```

## Develop

```bash
python3 -m unittest discover tests   # runs the scripts on the example files
```

## License

MIT
