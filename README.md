# Bonsai Skills

Agent skills ([agentskills.io](https://agentskills.io) format) written for small local models such as
**Bonsai 2.5 27B**. Each skill moves the hard part (geometry, numbers, file formats) into a
script, so the model only runs, checks and reports. They work with any agent that reads
`SKILL.md` files: Hermes Agent, Claude Code, Codex, Cursor, Gemini CLI and others.

Made by [Viaalink](https://viaalink.com). Separate from the [Viaalink product skills](https://github.com/viaalink/skills).
Not affiliated with PrismML, the makers of Bonsai.

## Skills

| Skill | What it does |
| :--- | :--- |
| [`svg-logo-to-3d`](skills/svg-logo-to-3d/SKILL.md) | Turns an SVG logo into a parametric 3D plate in SolidCraft over MCP: background colour as the plate, the other colours as raised relief, STL and STEP export. |

![Badge](docs/badge-v.gif) ![Ring](docs/ring.gif) ![Leaf](docs/blad.gif)

*Three example logos, built by Bonsai 2.5 27B on one Intel Arc Pro B70: 36 seconds to just over
2 minutes each, volume within 0.02 % of the computed one. Shown in the logos' own colours; the
model and the STL/STEP files have no colour.*

## Install

Any agent that supports the skills CLI:

```bash
npx skills add viaalink/bonsai-skills
```

Hermes Agent:

```bash
git clone https://github.com/viaalink/bonsai-skills
mkdir -p ~/.hermes/skills/creative
cp -r bonsai-skills/skills/svg-logo-to-3d ~/.hermes/skills/creative/
```

## Run `svg-logo-to-3d` with Hermes and a local model

1. Add SolidCraft's MCP server to `~/.hermes/config.yaml`:

   ```yaml
   mcp_servers:
     solidcraft:
       command: solidcraft-cli
       args: ["mcp", "--headless", "--compact", "--allow-path", "/path/to/work"]
   ```

2. Start Hermes with the skill preloaded and only the tools it needs (this keeps the context small):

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

### If every MCP call arrives empty

SolidCraft's `params` argument is a free-form JSON object. Some agent versions add an empty
`properties` list to such objects, and llama.cpp's tool-call grammar then only allows `{}`. The
symptom is errors like "`name` is required" while the model did fill in the name. The fix is to
mark free-form objects `additionalProperties: true` in the agent's schema clean-up.

## Develop

```bash
python3 -m unittest discover tests   # runs the script on the example logos
```

## License

MIT
