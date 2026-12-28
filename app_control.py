#!/usr/bin/env python3
"""
app_control - Let the Copilot AI open and close applications.

Every open/close is automatically logged to the infotracker datalog so the
local AI model can see what the user opens, when, and for how long.

Usage:
    python3 app_control.py open "Firefox" --content "research"
    python3 app_control.py open "code" --content "coding project"
    python3 app_control.py close "Firefox"
    python3 app_control.py list
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Add Copilot dir to path so we can import infotracker
COPILOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(COPILOT_DIR))

from infotracker import log_activity, close_app  # noqa: E402


def find_executable(app: str) -> str | None:
    """Return the full path to an executable, or None if not found."""
    # Try direct command lookup
    path = shutil.which(app)
    if path:
        return path
    # Try common prefixes
    for prefix in ("", "io.", "com.", "org.", "net."):
        candidate = shutil.which(prefix + app)
        if candidate:
            return candidate
    return None


def open_app(app: str, content: str | None = None) -> dict:
    """Launch an application. Returns a result dict."""
    exe = find_executable(app)
    if not exe:
        return {"ok": False, "error": f"Could not find executable for '{app}'"}

    try:
        # Launch detached so it outlives this script
        subprocess.Popen(
            [exe],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        entry = log_activity(app=app, action="open", content=content)
        return {
            "ok": True,
            "app": app,
            "path": exe,
            "logged_id": entry["id"],
            "message": f"Opened {app}",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "app": app}


def close_app_by_name(app: str, content: str | None = None) -> dict:
    """Ask an application to close (SIGTERM), then log it."""
    try:
        result = subprocess.run(
            ["pkill", "-TERM", "-x", app],
            capture_output=True,
            text=True,
            timeout=10,
        )
        # pkill returns 1 if no process matched; that's okay
        entry = close_app(app, content=content)
        return {
            "ok": True,
            "app": app,
            "logged_id": entry["id"],
            "duration_seconds": entry.get("duration_seconds"),
            "message": f"Closed {app}",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "app": app}


def list_running() -> list[str]:
    """Return a list of currently running process names."""
    try:
        result = subprocess.run(
            ["ps", "-e", "-o", "comm="],
            capture_output=True,
            text=True,
            timeout=10,
        )
        names = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        return sorted(set(names))
    except Exception:  # noqa: BLE001
        return []


def main() -> int:
    parser = argparse.ArgumentParser(description="app_control - open/close apps for Copilot")
    sub = parser.add_subparsers(dest="command", required=True)

    p_open = sub.add_parser("open", help="open an application")
    p_open.add_argument("app", help="application name to open")
    p_open.add_argument("--content", help="what the user is using it for")

    p_close = sub.add_parser("close", help="close an application")
    p_close.add_argument("app", help="application name to close")
    p_close.add_argument("--content", help="what was done before closing")

    sub.add_parser("list", help="list running processes")

    args = parser.parse_args()

    if args.command == "open":
        result = open_app(args.app, content=args.content)
        if result["ok"]:
            print(f"✅ {result['message']} (logged id={result['logged_id']})")
        else:
            print(f"❌ {result.get('error') or result.get('message')}")
            return 1
    elif args.command == "close":
        result = close_app_by_name(args.app, content=args.content)
        dur = result.get("duration_seconds")
        print(
            f"✅ {result['message']} (logged id={result['logged_id']})"
            + (f" after {dur:.0f}s" if dur else "")
        )
    elif args.command == "list":
        for name in list_running():
            print(name)

    return 0


if __name__ == "__main__":
    sys.exit(main())
