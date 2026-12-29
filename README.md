# SnackShack

SnackShack is the store/catalogue/install lane for Snacks in the
MarkSmith family: packaged snack catalogs, install flows, and
Developer Mode snack operations. Snacks belong to SnackMachine;
SnackShack catalogues and installs them. Feeds belong to
FeedMaster.

**Easy install (family hosts):** Sonic 0.1.0 one platform-detected
install link (GitHub Releases) — Linux `sonic_0.1.0_amd64.deb`
bootstrap, macOS interim `Sonic-0.1.0.command` launcher — then the
Setup Story and health proof. The 0.1.0 tag is pending gate 1, the
CmMint reference-USB boot test. Host roles: Dell = Linux host,
iMac = Apple host, MacBook = workstation. One canonical venv per
device (`~/Code/MarkSmith/backend/.venv`); family code runs from it
via `PYTHONPATH` — no per-repo venvs or alias symlinks.

## Purpose

- Keep the MarkSmith/Snackbar core runtime lean and reliable.
- Deliver optional snack bundles and workflows independently.
- Provide a stable capability contract back to the host.

## Scope

This extension owns:

- snack package discovery
- package install/uninstall metadata
- optional snack catalogs
- extension capability handshake

The host (MarkSmith backend + SnackMachine) owns:

- backend daemon
- SnackBar and launchers (SnackMachine, canonical venv:
  `python -m snackbar.popcorn.unified_menu_simple`)
- health checks and lifecycle
- baseline snack queue/status APIs

## Product Model

This model is practical with the current split and should be treated as a
first-class contract:

- `SnackMachine` (runtime, slug `Snackbar`): runtime API and queue/orchestration substrate.
- `SnackBar` (menu): lightweight launcher and status controls.
- `SnackShack` (store/catalogue, slug `SnackMachine`): snack store/catalog browser, package manager and Developer Mode snack tooling.
- `Snack` (extension content unit): a small script or code action.
- `Snackbox` (extension bundle unit): a collection of related snacks.

Definitions (Fred, 2026-12-29): SnackShack = store/catalogue,
SnackMachine = runtime, SnackBar = menu, FeedMaster = feeds/social.

## Quick Start

No per-repo venv: run from the one canonical venv via `PYTHONPATH`
(`smx` is the installed console-script name for the same CLI).

```bash
cd ~/Code/SnackMachine
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli doctor
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli capabilities
```

## Contract

See [docs/INTEGRATION_CONTRACT.md](docs/INTEGRATION_CONTRACT.md) for host integration details.
See [docs/SNACK_TAXONOMY.md](docs/SNACK_TAXONOMY.md) for the canonical domain vocabulary.
See [docs/PACKS.md](docs/PACKS.md) for snackbox packaging into `~/Code/Depot/packs`.

## Vision (2026-12-28)

SnackMachine is the snack catalogue: discover, install and arrange Snacks; the runtime is SnackMachine.

Part of the Swiss-army library: Skills, Snacks and markdown (memory) that
users arrange their way; break-off modules that just work standalone,
including cut-down installs on older machines; offline-first with the
user and home network at the centre; Sonic Screwdriver for Terminal
ops, CmMint for Desktop, Macs first-class; Depot-pinned third-party
software so outsourced pieces are no maintenance; rid proprietary where
a lean open replacement does the job. Canonical statement:
`~/Code/MarkSmith/docs/VISION.md` (github.com/fredporter/MarkSmith,
`docs/VISION.md`). Developer notes live in `docs/developer-notes/`,
separated from general docs and specs — see the docs index.
