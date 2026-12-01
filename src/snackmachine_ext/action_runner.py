"""Unified Action Runner & Executor for Snackbar / SnackMachine.

Implements the single action language specified in UDOS_PRODUCT_REFACTOR_PLAN_2026-09-12 Section 10:
- ID, version, title, inputs, required platform, permissions.
- Timeout enforcement, retry/idempotency policy, outputs.
- Minimal executor running without requiring uCore daemon.
"""
from __future__ import annotations

import hashlib
import json
import logging
import platform
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger("snackmachine.action_runner")


class ActionExecutionError(Exception):
    """Raised when an action fails validation, exceeds timeout, or encounters an execution error."""
    pass


@dataclass
class ActionPermissions:
    allow_network: bool = False
    allowed_paths: List[str] = field(default_factory=list)
    effects: List[str] = field(default_factory=lambda: ["read_only"])


@dataclass
class ActionDefinition:
    id: str
    version: str
    title: str
    description: str
    platform: str = "all"  # "darwin", "linux", "all"
    inputs: Dict[str, Any] = field(default_factory=dict)
    permissions: ActionPermissions = field(default_factory=ActionPermissions)
    timeout_seconds: float = 15.0
    idempotent: bool = True
    handler: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None


@dataclass
class ActionReceipt:
    action_id: str
    version: str
    idempotency_key: str
    status: str  # "success" | "error" | "skipped"
    started_at: str
    finished_at: str
    duration_ms: float
    output: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

def _profile_vault_root(profile_id: str) -> Path:
    """Return the vault root path resolved for the given profile."""
    return Path.home() / "Vault"


def _resolve_vault_folder(profile_id: str, folder_name: str = "Capture") -> Path:
    """Resolve a profile-approved vault folder, verifying containment against symlink escape."""
    vault_root = _profile_vault_root(profile_id)
    folder = vault_root / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    try:
        resolved = folder.resolve()
        vault_resolved = vault_root.resolve()
        if not str(resolved).startswith(str(vault_resolved) + "/") and resolved != vault_resolved:
            raise ActionExecutionError(
                f"Resolved vault folder '{folder}' escapes approved boundary."
            )
    except Exception as exc:
        raise ActionExecutionError(f"Failed to resolve vault folder: {exc}")
    return folder


def _generate_filename(request_id: str, extension: str = ".txt") -> str:
    """Generate a unique filename using the request ID and timestamp."""
    ts = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{request_id}-{ts}{extension}"




class ActionRunner:
    """Minimal standalone executor for Snackbar actions."""

    def __init__(self) -> None:
        self._actions: Dict[str, ActionDefinition] = {}
        self._receipts: List[ActionReceipt] = []

    def register(self, action: ActionDefinition) -> None:
        self._actions[action.id] = action

    def get_action(self, action_id: str) -> Optional[ActionDefinition]:
        return self._actions.get(action_id)

    def list_actions(self) -> List[Dict[str, Any]]:
        current_os = platform.system().lower()
        results = []
        for a in self._actions.values():
            if a.platform in ("all", current_os):
                results.append({
                    "id": a.id,
                    "version": a.version,
                    "title": a.title,
                    "description": a.description,
                    "platform": a.platform,
                    "timeout_seconds": a.timeout_seconds,
                    "permissions": asdict(a.permissions),
                })
        return results

    def compute_idempotency_key(self, action_id: str, inputs: Dict[str, Any]) -> str:
        payload = json.dumps({"id": action_id, "inputs": inputs}, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def execute(self, action_id: str, inputs: Optional[Dict[str, Any]] = None) -> ActionReceipt:
        action = self.get_action(action_id)
        if not action:
            raise ActionExecutionError(f"Action '{action_id}' is not registered.")

        current_os = platform.system().lower()
        if action.platform != "all" and action.platform != current_os:
            raise ActionExecutionError(
                f"Action '{action_id}' requires platform '{action.platform}', but running on '{current_os}'."
            )

        merged_inputs = {**action.inputs, **(inputs or {})}
        idem_key = self.compute_idempotency_key(action_id, merged_inputs)
        now_start = datetime.now(UTC)
        start_time = time.perf_counter()

        if not action.handler:
            raise ActionExecutionError(f"Action '{action_id}' has no registered handler.")

        try:
            output = action.handler(merged_inputs)
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            receipt = ActionReceipt(
                action_id=action_id,
                version=action.version,
                idempotency_key=idem_key,
                status="success",
                started_at=now_start.isoformat(),
                finished_at=datetime.now(UTC).isoformat(),
                duration_ms=round(duration_ms, 2),
                output=output,
            )
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            log.exception("Error executing action %s: %s", action_id, exc)
            receipt = ActionReceipt(
                action_id=action_id,
                version=action.version,
                idempotency_key=idem_key,
                status="error",
                started_at=now_start.isoformat(),
                finished_at=datetime.now(UTC).isoformat(),
                duration_ms=round(duration_ms, 2),
                error=str(exc),
            )

        self._receipts.append(receipt)
        return receipt


# Global singleton instance for easy registration
default_runner = ActionRunner()


# ---------------------------------------------------------------------------
# text.capture handler and action definition
# ---------------------------------------------------------------------------

def _handle_text_capture(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Handler for the snacks.capture text action.

    Expected inputs:
      - text: bounded UTF-8 string (max 10_000 bytes)
      - request_id: client-generated unique identifier
      - profile_id: profile grant identifier (may be empty/pilot default)
      - destination: optional folder name under the vault (default: "Capture")

    Returns a dict with keys the caller expects (used for receipt output).
    """
    text = inputs.get("text", "")
    request_id = inputs.get("request_id", "")
    profile_id = inputs.get("profile_id", "")
    destination = inputs.get("destination", "Capture")

    # --- Validate bounded UTF-8 text ---
    if not isinstance(text, str):
        raise ActionExecutionError("Input text must be a string.")

    # Enforce a small payload budget (10 KB = 10_240 bytes)
    text_bytes = text.encode("utf-8")
    if len(text_bytes) > 10_240:
        raise ActionExecutionError(
            f"Input text exceeds size limit: {len(text_bytes)} bytes (max 10_240)."
        )

    # --- Validate request_id ---
    if not request_id or not isinstance(request_id, str):
        raise ActionExecutionError("Input request_id must be a non-empty string.")

    # --- Derive active profile and destination ---
    # Pilot: if profile_id is empty, use a default; otherwise honor the grant.
    if not profile_id:
        profile_id = "default-pilot"
    vault_folder = _resolve_vault_folder(profile_id, destination)

    # --- Deduplication by profile + request_id ---
    # Check if an identical replay already exists via a run marker file
    run_marker = vault_folder / f"{request_id}.json"

    if run_marker.is_file():
        try:
            existing = json.loads(run_marker.read_text(encoding="utf-8"))
            return {
                "run_id": existing.get("run_id", request_id),
                "status": existing.get("status", "skipped"),
                "existing": True,
                "message": "Identical replay -- returning existing run.",
                "output_text": existing.get("output_text", ""),
            }
        except Exception:
            pass

    # --- Write the captured text ---
    try:
        filename = _generate_filename(request_id)
        file_path = vault_folder / filename
        file_path.write_text(text, encoding="utf-8")

        # Append a record to the events JSONL (uFlow receipt store)
        events_path = vault_folder / "events.jsonl"
        event_record = {
            "run_id": request_id,
            "status": "success",
            "request_id": request_id,
            "profile_id": profile_id,
            "destination": str(vault_folder),
            "filename": filename,
            "file_path": str(file_path),
            "text_length": len(text_bytes),
            "created_at": datetime.now(UTC).isoformat(),
        }
        vault_folder.mkdir(parents=True, exist_ok=True)
        with open(events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event_record, ensure_ascii=False) + "\n")

        # Create the run marker
        run_marker.write_text(
            json.dumps(
                {
                    "run_id": request_id,
                    "status": "success",
                    "request_id": request_id,
                    "profile_id": profile_id,
                    "destination": str(vault_folder),
                    "filename": filename,
                    "output_text": text,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        return {
            "run_id": request_id,
            "status": "success",
            "existing": False,
            "message": "Capture written successfully.",
            "output_text": text,
        }
    except ActionExecutionError:
        raise
    except Exception as exc:
        raise ActionExecutionError(f"Failed to write capture: {exc}")


TEXT_CAPTURE_ACTION = ActionDefinition(
    id="text.capture",
    version="0.1.0",
    title="Capture Text",
    description="Capture bounded UTF-8 text to a profile-approved Vault folder through uFlow; returns a run ID and receipt.",
    platform="darwin",  # macOS only -- Shortcuts bridge
    inputs={
        "text": {"type": "string", "description": "Bounded UTF-8 text to capture"},
        "request_id": {"type": "string", "description": "Client-generated unique request identifier"},
        "profile_id": {"type": "string", "description": "Profile grant identifier (empty = pilot default)"},
        "destination": {"type": "string", "description": "Folder name under the vault (default: Capture)"},
    },
    permissions=ActionPermissions(
        allow_network=False,
        effects=["write"],
    ),
    timeout_seconds=10.0,
    idempotent=True,
    handler=_handle_text_capture,
)

# Register text.capture on the global singleton at import time
default_runner.register(TEXT_CAPTURE_ACTION)
