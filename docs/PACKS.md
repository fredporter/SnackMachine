# Packaging store

Reviewed snacks and skills ship as Depot packs. Installed hosts read the
verified tarball. Wizard source can stay in the owning checkout while a
pack is authored.

Depot root: `~/Code/Depot`

```text
packs/snacks/<id>-<version>.tar.gz
packs/skills/<id>-<version>.tar.gz
depot_manifest.json
receipts/
```

## Snackbox

Format `udos-snackbox/1`. SnackMachine builds it.

Each archive contains `snackbox.json` plus the listed payload files.
The manifest records id, version, owner, product roles, capabilities,
`snackbar://` secret names, and per-file SHA-256. Literal tokens, keys,
and private key material fail the pack.

```sh
cd ~/Code/SnackMachine
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack cogsocial --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack ollama-addon --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli verify-pack ~/Code/Depot/packs/snacks/cogsocial-0.1.0.tar.gz
```

Then register the tarball with Sonic so `sonic depot verify` can prove it:

```sh
cd ~/Code/SonicScrewdriver
PYTHONPATH=cli ~/Code/MarkSmith/backend/.venv/bin/python -m sonic depot register \
  ~/Code/Depot/packs/snacks/cogsocial-0.1.0.tar.gz \
  --id cogsocial-0.1.0 --kind snackbox --version 0.1.0 \
  --depot ~/Code/Depot
```

## Skill pack

Format `udos-skillpack/1`. Same Depot layout under `packs/skills/`.
A skill pack is a reviewed `SKILL.md` tree for one owner or product role.
Each archive contains `skillpack.json` plus the listed skill files.
`sonic host apply` will install from the pack hash. Runtime builtin
skills stay in MarkSmith; those are host Python modules.

```sh
cd ~/Code/SnackMachine
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack marksmith-shared --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack marksmith-linux-server --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack marksmith-mac --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack ucode --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli pack wp-operations --depot ~/Code/Depot
PYTHONPATH=src ~/Code/MarkSmith/backend/.venv/bin/python -m snackmachine_ext.cli verify-pack ~/Code/Depot/packs/skills/marksmith-shared-0.1.0.tar.gz
```

User and community overlays stay in `~/Documents/Vault` and
`~/Documents/Shared`.
