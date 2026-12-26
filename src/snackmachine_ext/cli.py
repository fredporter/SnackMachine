"""CLI for SnackMachine extension."""
from __future__ import annotations

import argparse
import json
import platform
import sys

from .activity_capture import ActivityCaptureEngine
from .action_runner import default_runner, ActionRunner
from .bridge_client import BridgeError, submit_capture
from .launcher import discover_launchers
from .manifest import capability_manifest
from .packs import (
    PackError,
    build_snackbox,
    default_depot,
    list_depot_packs,
    list_recipes,
    verify_pack,
)


def cmd_doctor() -> int:
    info = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "extension": "snackmachine-extension",
        "status": "ok",
        "python_compatible": sys.version.startswith("3.12"),
    }
    # Check bridge availability
    from .manifest import capability_manifest
    manifest = capability_manifest()
    info["bridge"] = manifest.get("bridge", {})
    print(json.dumps(info, indent=2))
    return 0


def cmd_capabilities() -> int:
    print(json.dumps(capability_manifest(), indent=2))
    return 0


def cmd_launchers(all_items: bool = False) -> int:
    launchers = discover_launchers(include_absent=all_items)
    print(json.dumps({
        "launchers": launchers,
        "count": len(launchers),
        "absent_hidden": not all_items,
    }, indent=2))
    return 0


def cmd_bridge() -> int:
    """Show bridge capability status."""
    from .manifest import capability_manifest
    manifest = capability_manifest()
    bridge = manifest.get("bridge", {})
    print(json.dumps({
        "bridge_available": bridge.get("available", False),
        "bridge_version": bridge.get("version"),
        "requires_profile_grant": bridge.get("requires_profile_grant", False),
    }, indent=2))
    return 0


def cmd_capture(sources: list[str] | None = None) -> int:
    engine = ActivityCaptureEngine()
    result = engine.run_sync(sources=sources)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


def cmd_actions() -> int:
    actions = default_runner.list_actions()
    print(json.dumps({"actions": actions, "count": len(actions)}, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="SnackMachine extension CLI")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("doctor", help="Show local extension health info")
    sub.add_parser("capabilities", help="Print uCore capability manifest")

    p_launchers = sub.add_parser("launchers", help="List discovered product launchers (absent hidden)")
    p_launchers.add_argument("--all", action="store_true", help="Include absent products")

    # Bridge command
    sub.add_parser("bridge", help="Show Apple Intelligence bridge capability status")

    p_capture = sub.add_parser("capture", help="Perform bounded Apple activity capture")
    p_capture.add_argument("--source", action="append", dest="sources", help="Specific sources (calendar, reminders, notes, mail)")

    # Text capture for bridge
    p_text_capture = sub.add_parser("text-capture", help="Capture bounded text for Apple Intelligence bridge")
    p_text_capture.add_argument("--text", required=True, help="Text content to capture")
    p_text_capture.add_argument("--profile-grant", required=True, help="Profile grant identifier")
    p_text_capture.add_argument("--request-id", required=True, help="Unique client request ID")

    p_submit = sub.add_parser("submit-capture", help="Submit a reviewed capture to uCore for a receipt")
    p_submit.add_argument("--text", required=True, help="Bounded UTF-8 text")
    p_submit.add_argument("--request-id", required=True, help="Unique client request ID")
    p_submit.add_argument("--title", default="capture", help="Short title for the Vault note")
    p_submit.add_argument("--base-url", default="http://127.0.0.1:8484", help="uCore base URL")

    sub.add_parser("actions", help="List available snack actions")

    sub.add_parser("recipes", help="List snackbox and skill-pack recipes")
    p_pack = sub.add_parser("pack", help="Build a snackbox or skill pack into the Depot packaging store")
    p_pack.add_argument("recipe_id", help="Recipe id, e.g. cogsocial or marksmith-shared")
    p_pack.add_argument("--depot", default=None, help="Depot root (default ~/Code/Depot)")
    p_pack.add_argument("--source", default=None, help="Override source checkout")
    p_packs = sub.add_parser("packs", help="List snackboxes and skill packs already in the Depot")
    p_packs.add_argument("--depot", default=None, help="Depot root (default ~/Code/Depot)")
    p_verify = sub.add_parser("verify-pack", help="Verify a snackbox or skill-pack tarball")
    p_verify.add_argument("archive", help="Path to a pack .tar.gz")

    args = parser.parse_args()

    if args.command == "doctor":
        raise SystemExit(cmd_doctor())
    if args.command == "capabilities":
        raise SystemExit(cmd_capabilities())
    if args.command == "launchers":
        raise SystemExit(cmd_launchers(all_items=args.all))
    if args.command == "bridge":
        raise SystemExit(cmd_bridge())
    if args.command == "capture":
        raise SystemExit(cmd_capture(sources=args.sources))
    if args.command == "text-capture":
        engine = ActivityCaptureEngine()
        result = engine.capture_text(
            text=args.text,
            profile_grant=args.profile_grant,
            request_id=args.request_id,
        )
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result.get("ok") else 1)
    if args.command == "submit-capture":
        try:
            receipt = submit_capture(
                args.text,
                args.request_id,
                title=args.title,
                base_url=args.base_url,
            )
        except BridgeError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
            raise SystemExit(1)
        print(json.dumps({"ok": True, **receipt}, indent=2))
        raise SystemExit(0)
    if args.command == "actions":
        raise SystemExit(cmd_actions())
    if args.command == "recipes":
        print(json.dumps({"recipes": list_recipes()}, indent=2))
        raise SystemExit(0)
    if args.command == "pack":
        from pathlib import Path
        try:
            result = build_snackbox(
                args.recipe_id,
                depot=Path(args.depot).expanduser() if args.depot else default_depot(),
                source=Path(args.source).expanduser() if args.source else None,
            )
        except PackError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
            raise SystemExit(1)
        print(json.dumps({k: v for k, v in result.items() if k != "manifest"}, indent=2))
        raise SystemExit(0)
    if args.command == "packs":
        from pathlib import Path
        depot = Path(args.depot).expanduser() if args.depot else default_depot()
        print(json.dumps({"packs": list_depot_packs(depot)}, indent=2))
        raise SystemExit(0)
    if args.command == "verify-pack":
        from pathlib import Path
        try:
            result = verify_pack(Path(args.archive).expanduser())
        except PackError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
            raise SystemExit(1)
        print(json.dumps(result, indent=2))
        raise SystemExit(0)

    parser.print_help()
    raise SystemExit(2)


if __name__ == "__main__":
    main()
