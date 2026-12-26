"""Snackbox packs stay hash-stable and refuse literal secrets."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from snackmachine_ext.packs import (  # noqa: E402
    PackError,
    build_snackbox,
    list_recipes,
    verify_pack,
    verify_snackbox,
)


def _write_source(root: Path) -> None:
    snack = root / "CogSocial" / "snacks" / "cogsocial"
    snack.mkdir(parents=True)
    (root / "CogSocial" / "builder").mkdir()
    (root / "CogSocial" / "docs").mkdir()
    (snack / "config-sheet.toml").write_text(
        'API_TOKEN = "snackbar://feedmachine/fredporter/api-token"\n',
        encoding="utf-8")
    (snack / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (snack / "Dockerfile.tmpl").write_text("FROM scratch\n", encoding="utf-8")
    (root / "CogSocial" / "builder" / "build_snack.py").write_text(
        "print('build')\n", encoding="utf-8")
    (root / "CogSocial" / "docs" / "CONFIG-SHEET.md").write_text(
        'Use snackbar://feedmachine/<workspace>/api-token, never snackbar://...\n',
        encoding="utf-8")
    (root / "CogSocial" / "docs" / "UNIVERSAL-SNACK.md").write_text(
        "snack\n", encoding="utf-8")


def test_recipes_include_first_snackboxes():
    ids = {row["id"] for row in list_recipes()}
    assert ids >= {
        "cogsocial", "ollama-addon", "marksmith-shared",
        "marksmith-linux-server", "marksmith-mac", "ucode", "wp-operations",
    }


def test_build_and_verify_snackbox(tmp_path, monkeypatch):
    _write_source(tmp_path)
    monkeypatch.setenv("UDOS_CODE_ROOT", str(tmp_path))
    depot = tmp_path / "Depot"
    first = build_snackbox("cogsocial", depot=depot)
    second = build_snackbox("cogsocial", depot=depot)
    assert first["sha256"] == second["sha256"]
    report = verify_snackbox(Path(first["path"]))
    assert report["ok"] is True
    assert report["secrets"] == ["snackbar://feedmachine/fredporter/api-token"]
    receipt = json.loads(
        (depot / "receipts" / "snackbox-cogsocial-0.1.0.json").read_text())
    assert receipt["sha256"] == first["sha256"]


def test_literal_secret_fails_closed(tmp_path, monkeypatch):
    _write_source(tmp_path)
    sheet = tmp_path / "CogSocial" / "snacks" / "cogsocial" / "config-sheet.toml"
    sheet.write_text('API_TOKEN = "live-secret-value"\n', encoding="utf-8")
    monkeypatch.setenv("UDOS_CODE_ROOT", str(tmp_path))
    try:
        build_snackbox("cogsocial", depot=tmp_path / "Depot")
        raise AssertionError("literal secret must fail the pack")
    except PackError as exc:
        assert "snackbar://" in str(exc)


def test_build_and_verify_skillpack(tmp_path, monkeypatch):
    names = [
        "ecosystem", "setup-story", "owning-system-diagnosis",
        "late-shift-rotation", "schedule-blocks", "marksmith-flows", "home-ssh",
    ]
    for name in names:
        skill = tmp_path / "MarkSmith" / "skills" / name
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Fixture skill.\n---\n# {name}\n",
            encoding="utf-8")
    extra = tmp_path / "MarkSmith" / "skills" / "ecosystem" / "scripts"
    extra.mkdir()
    (extra / "check.py").write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setenv("UDOS_CODE_ROOT", str(tmp_path))
    depot = tmp_path / "Depot"
    first = build_snackbox("marksmith-shared", depot=depot)
    second = build_snackbox("marksmith-shared", depot=depot)
    assert first["sha256"] == second["sha256"]
    report = verify_pack(Path(first["path"]))
    assert report["ok"] is True
    assert report["files"] >= 8
    assert Path(first["path"]).parent.name == "skills"
    receipt = json.loads(
        (depot / "receipts" / "skillpack-marksmith-shared-0.1.0.json").read_text())
    assert receipt["kind"] == "skillpack"
    assert receipt["sha256"] == first["sha256"]
