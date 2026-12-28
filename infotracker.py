#!/usr/bin/env python3
"""
infotracker - A friendly activity datalog for the Copilot.

Tracks what the user does, which apps they open/close, what content they
engage with, and how much time is spent productively (studying/working)
versus wasted. Stores everything in a JSON datalog so the local AI model
can read it and give friendly, personalised advice.

Usage:
    python3 infotracker.py log --app "Firefox" --action open --content "research"
    python3 infotracker.py log --app "Firefox" --action close
    python3 infotracker.py status
    python3 infotracker.py summary
    python3 infotracker.py export
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# ── Where the datalog lives ──────────────────────────────────────────────
COPILOT_DIR = Path(__file__).resolve().parent
DATALOG_PATH = COPILOT_DIR / "datalog.json"
CONFIG_PATH = COPILOT_DIR / "apps.yaml"

# Apps considered productive (studying / working)
PRODUCTIVE_APPS = {
    "code", "vscode", "cursor", "sublime", "vim", "neovim", "emacs",
    "python", "python3", "node", "npm", "cargo", "rustc", "gcc", "g++",
    "libreoffice", "writer", "calc", "impress", "obsidian", "notion",
    "zotero", "anki", "chrome", "chromium", "firefox",  # can go either way
    "terminal", "gnome-terminal", "konsole", "alacritty", "kitty",
    "tmux", "screen", "jupyter", "rstudio", "matlab",
}

# Apps usually just for entertainment / wasting time
WASTEFUL_APPS = {
    "steam", "epicgames", "origin", "uplay", "battlenet",
    "minecraft", "roblox", "league", "valorant", "fortnite",
    "spotify", "netflix", "youtube", "twitch", "discord",
    "telegram", "whatsapp", "messenger", "instagram", "tiktok",
    "reddit", "twitter", "x.com", "facebook",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_time(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def load_datalog() -> dict[str, Any]:
    if DATALOG_PATH.exists():
        try:
            with DATALOG_PATH.open("r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {
        "created_at": _now(),
        "version": 1,
        "entries": [],
        "app_stats": {},
        "content_stats": {},
    }


def save_datalog(datalog: dict[str, Any]) -> None:
    DATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DATALOG_PATH.open("w", encoding="utf-8") as f:
        json.dump(datalog, f, indent=2, ensure_ascii=False)


def categorise_app(app: str) -> str:
    low = app.lower()
    if low in PRODUCTIVE_APPS:
        return "productive"
    if low in WASTEFUL_APPS:
        return "wasteful"
    return "neutral"


def log_activity(
    app: str | None = None,
    action: str | None = None,
    content: str | None = None,
    category: str | None = None,
    duration_seconds: float | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Add an entry to the datalog."""
    datalog = load_datalog()
    entry: dict[str, Any] = {
        "id": str(uuid.uuid4())[:8],
        "timestamp": _now(),
        "app": app,
        "action": action,          # open | close | switch | use | done
        "content": content or "",
        "category": category or categorise_app(app or ""),
        "duration_seconds": duration_seconds,
        "note": note or "",
    }
    datalog["entries"].append(entry)

    # Update running stats
    app_key = app or "unknown"
    stats = datalog.setdefault("app_stats", {}).setdefault(
        app_key, {"opens": 0, "closes": 0, "total_seconds": 0.0, "last_seen": ""}
    )
    if action == "open":
        stats["opens"] += 1
    elif action == "close":
        stats["closes"] += 1
    if duration_seconds:
        stats["total_seconds"] = round(stats.get("total_seconds", 0.0) + duration_seconds, 2)
    stats["last_seen"] = entry["timestamp"]

    if content:
        cstats = datalog.setdefault("content_stats", {})
        cstats[content] = cstats.get(content, 0) + 1

    save_datalog(datalog)
    return entry


def close_app(app: str, content: str | None = None) -> dict[str, Any]:
    """Mark an app as closed, computing duration since its last open."""
    datalog = load_datalog()
    duration = None
    # Find the most recent open for this app without a matching close
    for entry in reversed(datalog["entries"]):
        if entry.get("app") == app and entry.get("action") == "open":
            # Check if already closed after this open
            already_closed = any(
                e.get("app") == app and e.get("action") == "close"
                and _parse_time(e["timestamp"]) > _parse_time(entry["timestamp"])
                for e in datalog["entries"]
            )
            if not already_closed:
                start = _parse_time(entry["timestamp"])
                duration = (datetime.now(timezone.utc) - start).total_seconds()
                break
    return log_activity(app=app, action="close", content=content, duration_seconds=duration)


def get_summary() -> dict[str, Any]:
    datalog = load_datalog()
    entries = datalog["entries"]
    app_stats = datalog.get("app_stats", {})

    total_productive = 0.0
    total_wasteful = 0.0
    total_neutral = 0.0

    for app, stats in app_stats.items():
        cat = categorise_app(app)
        secs = stats.get("total_seconds", 0.0)
        if cat == "productive":
            total_productive += secs
        elif cat == "wasteful":
            total_wasteful += secs
        else:
            total_neutral += secs

    total = total_productive + total_wasteful + total_neutral
    productive_pct = (total_productive / total * 100) if total else 0.0
    wasteful_pct = (total_wasteful / total * 100) if total else 0.0

    # Most used apps
    top_apps = sorted(
        app_stats.items(), key=lambda kv: kv[1].get("total_seconds", 0), reverse=True
    )[:10]

    # Recent activity
    recent = sorted(entries, key=lambda e: e["timestamp"], reverse=True)[:20]

    return {
        "total_entries": len(entries),
        "total_hours": round(total / 3600, 2),
        "productive_hours": round(total_productive / 3600, 2),
        "wasteful_hours": round(total_wasteful / 3600, 2),
        "neutral_hours": round(total_neutral / 3600, 2),
        "productive_pct": round(productive_pct, 1),
        "wasteful_pct": round(wasteful_pct, 1),
        "top_apps": [
            {"app": a, "hours": round(s.get("total_seconds", 0) / 3600, 2), "opens": s.get("opens", 0)}
            for a, s in top_apps
        ],
        "recent": recent,
    }


def get_advice_context() -> str:
    """Return a human-readable summary the AI model can use for advice."""
    s = get_summary()
    lines = [
        "=== Infotracker Datalog Summary ===",
        f"Total tracked time: {s['total_hours']} hours",
        f"Productive (study/work): {s['productive_hours']} hours ({s['productive_pct']}%)",
        f"Wasteful (entertainment): {s['wasteful_hours']} hours ({s['wasteful_pct']}%)",
        f"Neutral/other: {s['neutral_hours']} hours",
        "",
        "Top apps used:",
    ]
    for item in s["top_apps"]:
        lines.append(f"  - {item['app']}: {item['hours']}h ({item['opens']} opens)")
    lines.append("")
    lines.append("Recent activity:")
    for entry in s["recent"][:10]:
        ts = entry["timestamp"][:16].replace("T", " ")
        lines.append(
            f"  [{ts}] {entry['app'] or '-'}: {entry['action'] or '-'} "
            f"({entry['category']}) {entry['content'] or ''}"
        )
    lines.append("")
    lines.append("End of datalog summary.")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="infotracker - activity datalog for Copilot")
    sub = parser.add_subparsers(dest="command", required=True)

    p_log = sub.add_parser("log", help="log an activity entry")
    p_log.add_argument("--app", help="application name")
    p_log.add_argument("--action", choices=["open", "close", "switch", "use", "done"], help="action")
    p_log.add_argument("--content", help="what content was engaged with")
    p_log.add_argument("--category", choices=["productive", "wasteful", "neutral"], help="override category")
    p_log.add_argument("--duration", type=float, help="duration in seconds")
    p_log.add_argument("--note", help="free-form note")

    p_close = sub.add_parser("close", help="close an app and compute duration")
    p_close.add_argument("app", help="application name")
    p_close.add_argument("--content", help="content used before closing")

    sub.add_parser("status", help="show brief status")
    sub.add_parser("summary", help="show full summary")
    sub.add_parser("context", help="print AI-readable context summary")
    sub.add_parser("export", help="export datalog to stdout as JSON")

    args = parser.parse_args()

    if args.command == "log":
        entry = log_activity(
            app=args.app,
            action=args.action,
            content=args.content,
            category=args.category,
            duration_seconds=args.duration,
            note=args.note,
        )
        print(f"Logged: {entry['id']} | {entry['app']} | {entry['action']} | {entry['category']}")
    elif args.command == "close":
        entry = close_app(args.app, content=args.content)
        dur = entry.get("duration_seconds")
        print(f"Closed {args.app} (id={entry['id']})" + (f" after {dur:.0f}s" if dur else ""))
    elif args.command == "status":
        s = get_summary()
        print(
            f"Tracked {s['total_entries']} entries, {s['total_hours']}h total. "
            f"Productive: {s['productive_hours']}h ({s['productive_pct']}%) | "
            f"Wasteful: {s['wasteful_hours']}h ({s['wasteful_pct']}%)"
        )
    elif args.command == "summary":
        print(json.dumps(get_summary(), indent=2, ensure_ascii=False))
    elif args.command == "context":
        print(get_advice_context())
    elif args.command == "export":
        print(json.dumps(load_datalog(), indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    sys.exit(main())
