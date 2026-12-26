"""Build reviewed snackboxes and skill packs into the Depot packaging store.

A snackbox is a versioned tarball plus a snackbox.json manifest.
A skill pack is a versioned tarball plus a skillpack.json manifest.
Secrets stay as snackbar:// references. Depot keeps the hash.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FORMAT = "udos-snackbox/1"
SKILL_FORMAT = "udos-skillpack/1"
SNACKBAR_REF = re.compile(r"snackbar://[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)+")
PRIVATE_KEY = re.compile(r"BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY")
LITERAL_SECRET = re.compile(
    r"""(?ix)
    (?:^|[\s\"'])
    ([A-Z0-9_]*(?:TOKEN|KEY|SECRET|PASSWORD))
    \s*[=:]\s*
    [\"']?(?!snackbar://)([^\s\"']+)
    """
)


class PackError(RuntimeError):
    """Raised when a snackbox cannot be built or verified."""


def recipes_dir() -> Path:
    return Path(__file__).resolve().parent / "recipes"


def code_root() -> Path:
    override = (os.environ.get("UDOS_CODE_ROOT") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / "Code"


def default_depot() -> Path:
    override = (os.environ.get("SONIC_DEPOT_ROOT") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return code_root() / "Depot"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def load_recipe(recipe_id: str) -> dict[str, Any]:
    path = recipes_dir() / f"{recipe_id}.json"
    if not path.is_file():
        known = ", ".join(sorted(p.stem for p in recipes_dir().glob("*.json")))
        raise PackError(f"Unknown pack recipe '{recipe_id}'. Known: {known or 'none'}")
    recipe = json.loads(path.read_text(encoding="utf-8"))
    if recipe.get("format") not in {FORMAT, SKILL_FORMAT}:
        raise PackError(f"{path.name} is not a {FORMAT} or {SKILL_FORMAT} recipe")
    if recipe.get("id") != recipe_id:
        raise PackError(f"{path.name} id does not match recipe name")
    return recipe


def list_recipes() -> list[dict[str, Any]]:
    rows = []
    for path in sorted(recipes_dir().glob("*.json")):
        recipe = json.loads(path.read_text(encoding="utf-8"))
        rows.append({
            "id": recipe.get("id"),
            "version": recipe.get("version"),
            "title": recipe.get("title"),
            "source_repo": recipe.get("source_repo"),
            "format": recipe.get("format"),
            "kind": "skillpack" if recipe.get("format") == SKILL_FORMAT else "snackbox",
        })
    return rows


def _scan_payload(rel: str, text: str) -> list[str]:
    if PRIVATE_KEY.search(text):
        raise PackError(f"{rel} contains private key material")
    found = SNACKBAR_REF.findall(text)
    for match in LITERAL_SECRET.finditer(text):
        name, value = match.group(1), match.group(2)
        if not str(value).startswith("snackbar://"):
            if value.lower() in {"true", "false", "none", "null"}:
                continue
            raise PackError(
                f"{rel} has a literal {name}; use a snackbar:// reference")
    return found


def collect_skill_payload(recipe: dict[str, Any], source: Path) -> tuple[list[dict[str, Any]], list[str]]:
    files = []
    secrets: list[str] = []
    names = list(recipe.get("skills") or [])
    if not names:
        raise PackError(f"{recipe.get('id')} has no skills")
    for name in names:
        root = (source / "skills" / name).resolve()
        try:
            root.relative_to(source.resolve())
        except ValueError as exc:
            raise PackError(f"skills/{name} escapes the source checkout") from exc
        if not (root / "SKILL.md").is_file():
            raise PackError(f"Missing skill: {root / 'SKILL.md'}")
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix == ".pyc" or "__pycache__" in path.parts or path.name == ".DS_Store":
                continue
            rel = path.relative_to(source).as_posix()
            data = path.read_bytes()
            secrets.extend(_scan_payload(rel, data.decode("utf-8", errors="replace")))
            files.append({
                "path": rel,
                "sha256": sha256_bytes(data),
                "bytes": len(data),
                "data": data,
            })
    return files, secrets


def collect_payload(recipe: dict[str, Any], source: Path) -> tuple[list[dict[str, Any]], list[str]]:
    if recipe.get("format") == SKILL_FORMAT:
        return collect_skill_payload(recipe, source)
    files = []
    secrets: list[str] = []
    for rel in recipe.get("include") or []:
        path = (source / rel).resolve()
        try:
            path.relative_to(source.resolve())
        except ValueError as exc:
            raise PackError(f"{rel} escapes the source checkout") from exc
        if not path.is_file():
            raise PackError(f"Missing pack file: {source / rel}")
        data = path.read_bytes()
        secrets.extend(_scan_payload(rel, data.decode("utf-8", errors="replace")))
        files.append({
            "path": rel.replace("\\", "/"),
            "sha256": sha256_bytes(data),
            "bytes": len(data),
            "data": data,
        })
    declared = list(recipe.get("secrets") or [])
    for ref in declared:
        if not str(ref).startswith("snackbar://"):
            raise PackError(f"Secret {ref} must be a snackbar:// reference")
    merged = []
    for ref in declared + secrets:
        if ref not in merged:
            merged.append(ref)
    return files, merged


def snackbox_manifest(recipe: dict[str, Any], files: list[dict[str, Any]],
                      secrets: list[str]) -> dict[str, Any]:
    skillpack = recipe.get("format") == SKILL_FORMAT
    manifest = {
        "format": SKILL_FORMAT if skillpack else FORMAT,
        "id": recipe["id"],
        "version": recipe["version"],
        "kind": "skillpack" if skillpack else "snackbox",
        "title": recipe.get("title") or recipe["id"],
        "owner": recipe.get("owner") or recipe.get("source_repo"),
        "source_repo": recipe.get("source_repo"),
        "product_roles": list(recipe.get("product_roles") or []),
        "capabilities": list(recipe.get("capabilities") or []),
        "secrets": secrets,
        "files": [
            {"path": row["path"], "sha256": row["sha256"], "bytes": row["bytes"]}
            for row in files
        ],
    }
    if skillpack:
        manifest["skills"] = list(recipe.get("skills") or [])
    return manifest


def _manifest_name(manifest: dict[str, Any]) -> str:
    return "skillpack.json" if manifest.get("format") == SKILL_FORMAT else "snackbox.json"


def _tar_bytes(manifest: dict[str, Any], files: list[dict[str, Any]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
        info = tarfile.TarInfo(_manifest_name(manifest))
        info.size = len(manifest_bytes)
        info.mtime = 0
        info.mode = 0o644
        tar.addfile(info, io.BytesIO(manifest_bytes))
        for row in files:
            info = tarfile.TarInfo(row["path"])
            info.size = len(row["data"])
            info.mtime = 0
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(row["data"]))
    return gzip.compress(buffer.getvalue(), mtime=0)


def pack_path(depot: Path, recipe: dict[str, Any]) -> Path:
    folder = "skills" if recipe.get("format") == SKILL_FORMAT else "snacks"
    return depot / "packs" / folder / f"{recipe['id']}-{recipe['version']}.tar.gz"


def build_snackbox(
    recipe_id: str,
    *,
    depot: Path | None = None,
    source: Path | None = None,
) -> dict[str, Any]:
    recipe = load_recipe(recipe_id)
    source_root = (source or (code_root() / recipe["source_repo"])).resolve()
    if not source_root.is_dir():
        raise PackError(f"Source checkout missing: {source_root}")
    files, secrets = collect_payload(recipe, source_root)
    manifest = snackbox_manifest(recipe, files, secrets)
    archive = _tar_bytes(manifest, files)
    depot_root = (depot or default_depot()).resolve()
    dest = pack_path(depot_root, recipe)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(archive)
    digest = sha256_file(dest)
    kind = "skillpack" if recipe.get("format") == SKILL_FORMAT else "snackbox"
    receipt = {
        "action": "pack",
        "kind": kind,
        "id": f"{recipe['id']}-{recipe['version']}",
        "format": recipe.get("format") or FORMAT,
        "file_name": dest.name,
        "relative_path": str(dest.relative_to(depot_root)),
        "sha256": digest,
        "size_bytes": dest.stat().st_size,
        "source": str(source_root),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "secrets": secrets,
    }
    receipts = depot_root / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    receipt_path = receipts / f"{kind}-{recipe['id']}-{recipe['version']}.json"
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "id": recipe["id"],
        "version": recipe["version"],
        "artifact_id": receipt["id"],
        "path": str(dest),
        "relative_path": receipt["relative_path"],
        "sha256": digest,
        "size_bytes": receipt["size_bytes"],
        "receipt": str(receipt_path),
        "manifest": manifest,
    }


def read_pack(archive: Path) -> dict[str, Any]:
    with tarfile.open(archive, mode="r:gz") as tar:
        names = set(tar.getnames())
        manifest_name = "skillpack.json" if "skillpack.json" in names else "snackbox.json"
        member = tar.extractfile(manifest_name)
        if member is None:
            raise PackError(f"{archive.name} has no {manifest_name}")
        manifest = json.loads(member.read().decode("utf-8"))
    expected = SKILL_FORMAT if manifest_name == "skillpack.json" else FORMAT
    if manifest.get("format") != expected:
        raise PackError(f"{archive.name} is not a {expected} pack")
    missing = [row["path"] for row in manifest.get("files") or [] if row["path"] not in names]
    if missing:
        raise PackError(f"{archive.name} is missing: {', '.join(missing)}")
    return manifest


def read_snackbox(archive: Path) -> dict[str, Any]:
    manifest = read_pack(archive)
    if manifest.get("format") != FORMAT:
        raise PackError(f"{archive.name} is not a {FORMAT} pack")
    return manifest


def verify_snackbox(archive: Path) -> dict[str, Any]:
    return verify_pack(archive)


def verify_pack(archive: Path) -> dict[str, Any]:
    manifest = read_pack(archive)
    with tarfile.open(archive, mode="r:gz") as tar:
        for row in manifest.get("files") or []:
            member = tar.extractfile(row["path"])
            if member is None:
                raise PackError(f"{archive.name} cannot read {row['path']}")
            data = member.read()
            digest = sha256_bytes(data)
            if digest != row["sha256"] or len(data) != row["bytes"]:
                raise PackError(f"{archive.name} payload hash mismatch: {row['path']}")
            _scan_payload(row["path"], data.decode("utf-8", errors="replace"))
    return {
        "ok": True,
        "id": manifest["id"],
        "version": manifest["version"],
        "sha256": sha256_file(archive),
        "files": len(manifest.get("files") or []),
        "secrets": list(manifest.get("secrets") or []),
    }


def list_depot_snackboxes(depot: Path | None = None) -> list[dict[str, Any]]:
    root = (depot or default_depot()) / "packs" / "snacks"
    if not root.is_dir():
        return []
    rows = []
    for archive in sorted(root.glob("*.tar.gz")):
        manifest = read_snackbox(archive)
        rows.append({
            "id": manifest["id"],
            "version": manifest["version"],
            "title": manifest.get("title"),
            "kind": "snackbox",
            "path": str(archive),
            "sha256": sha256_file(archive),
        })
    return rows


def list_depot_skillpacks(depot: Path | None = None) -> list[dict[str, Any]]:
    root = (depot or default_depot()) / "packs" / "skills"
    if not root.is_dir():
        return []
    rows = []
    for archive in sorted(root.glob("*.tar.gz")):
        manifest = read_pack(archive)
        rows.append({
            "id": manifest["id"],
            "version": manifest["version"],
            "title": manifest.get("title"),
            "kind": "skillpack",
            "path": str(archive),
            "sha256": sha256_file(archive),
        })
    return rows


def list_depot_packs(depot: Path | None = None) -> list[dict[str, Any]]:
    return list_depot_snackboxes(depot) + list_depot_skillpacks(depot)
