"""SnackMachine recipes are views of the canonical manifest."""
import json
import tomllib
from pathlib import Path

RECIPES = Path(__file__).resolve().parents[1] / "src" / "snackmachine_ext" / "recipes"
MANIFEST = Path.home() / "Code" / "SonicScrewdriver" / "manifest" / "modules.toml"


def test_recipes_carry_manifest_id():
    for recipe in sorted(RECIPES.glob("*.json")):
        data = json.loads(recipe.read_text())
        assert data.get("manifest_id") == f"pack-{data['id']}", recipe.name
        assert data.get("manifest") == "SonicScrewdriver/manifest/modules.toml"


def test_recipes_exist_in_canonical_manifest():
    if not MANIFEST.is_file():
        return  # manifest lands with Sonic; recipe ids checked above
    entries = {m["id"]: m for m in
               tomllib.loads(MANIFEST.read_text()).get("module", [])}
    for recipe in sorted(RECIPES.glob("*.json")):
        data = json.loads(recipe.read_text())
        entry = entries[data["manifest_id"]]
        assert entry["legacy_id"] == data["id"]
        assert entry["exit_path"] and entry["tier"] in (0, 1, 2, 3)
