# Bonsai 2.5 27B (and other small local models)

What we learned running these skills with Bonsai 2.5 27B (PrismML) through Hermes Agent and
llama.cpp on one Intel Arc Pro B70 (32 GB). Each skill keeps a short "Small local models"
section; this file holds the background.

## What makes it work

- **Recipe, not discovery.** Without a skill, Bonsai spent over 12 minutes reading
  SolidCraft's command list and built nothing. With exact commands in the skill it finished in
  36 seconds to 2 minutes.
- **The script computes, the model copies.** Every number, path and coordinate comes from a
  script's JSON output. The model pastes it into the tool call. No mental arithmetic, no
  coordinate conversions.
- **Let the CAD tool check.** Each batch carries `expect` (volume, bounding box, body count),
  so SolidCraft reports a mismatch itself and the model only has to read `ok`.
- **Quote, don't describe.** Bonsai sometimes describes shapes in its own words with wrong
  numbers, while the model it built is right. Ask it to quote the script's output.
- **Few tools.** Start the agent with only the toolsets a skill needs
  (`-t solidcraft,terminal,file` in Hermes). The full tool list alone filled about a quarter of
  the context window.
- **One call at a time, one retry.** Never repeat an identical failing call; stop and report.

## Setup notes

- **Empty tool arguments.** If every MCP call arrives with an empty object ("`name` is
  required" while the model did fill it in): the agent added an empty `properties` list to a
  free-form object, and llama.cpp's grammar then only allows `{}`. Mark such objects
  `additionalProperties: true` in the agent's schema clean-up.
- **Intel Arc.** Bonsai on Arc runs best on PrismML's SYCL build of llama.cpp with the
  PTQ1_0-mtp file and a q4_0 KV cache (about 80 tokens/s on the B70).
