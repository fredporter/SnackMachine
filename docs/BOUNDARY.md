> Moved 2026-12-28 from `MarkSmith/docs/SNACKMACHINE_BOUNDARY.md` — this module owns this doc now. Old location keeps a redirect stub.

# SnackMachine boundary

SnackMachine is a separate product: snack catalogues, install flows and snack lifecycle. It owns ~/Code/SnackMachine and its own surface.

MarkSmith owns workflow: binders, vault, uFlow missions/tasks, Library, editions bridge, federation/BitChat and Mission Control. Workflow surfaces never manage snack installation.

Snackbar/Popcorn owns local Apple sync, clipboard, secret store, menu presence and health. Popcorn may link out to SnackMachine and MarkSmith, but embeds neither catalogue management nor workflow logic.

Seams: SnackMachine registry read-only status in Popcorn; MarkSmith consumes installed snack capabilities through the extension registry; Muse operates all three through MCP scopes. No shared mutable state.
