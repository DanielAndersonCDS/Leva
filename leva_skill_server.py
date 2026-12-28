#!/usr/bin/env python3
"""
leva_skill_server.py - stdio JSON-RPC skill server for the Leva OpenCode skill.

Bridges OpenCode tool calls to Leva's Python functions:
- open_app / close_app (app_control)
- infotracker_log / infotracker_summary / infotracker_context (infotracker)
- leva_listen / leva_speak / leva_voice_turn (voice: Google STT + local model + Google TTS)

Requests:  {"jsonrpc":"2.0","id":<id>,"method":"tools/<name>","params":{...}}
Responses: {"jsonrpc":"2.0","id":<id>,"result":{...}}
           {"jsonrpc":"2.0","id":<id>,"error":{...}}
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

COPILOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(COPILOT_DIR))

import speech_recognition as sr  # noqa: E402
from gtts import gTTS  # noqa: E402
from playsound import playsound  # noqa: E402

from infotracker import (  # noqa: E402
    close_app as it_close_app,
    get_advice_context,
    get_summary,
    log_activity,
    load_datalog,
)
from app_control import (  # noqa: E402
    close_app_by_name,
    list_running,
    open_app,
)
from leva_voice import ask_leva  # noqa: E402

TEMP_DIR = Path(tempfile.gettempdir()) / "leva_voice"
TEMP_DIR.mkdir(parents=True, exist_ok=True)


# ── Voice tool handlers ────────────────────────────────────────────────────

def _os_remove(path: str) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass


def _handle_listen(params: dict) -> dict:
    """Record microphone via arecord while Ctrl+Alt is held, transcribe with Google STT."""
    max_seconds = int(params.get("max_seconds", 30))
    wav_path = str(TEMP_DIR / f"leva_listen_{int(time.time()*1000)}.wav")
    try:
        proc = subprocess.Popen(
            ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "wav", wav_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        time.sleep(min(max_seconds, 60))
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

        if not Path(wav_path).exists() or Path(wav_path).stat().st_size < 1000:
            return {"text": "", "error": "No audio recorded."}

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio = recognizer.record(source)
        text = recognizer.recognize_google(audio)
        return {"text": text}
    except sr.UnknownValueError:
        return {"text": "", "error": "I didn't catch that."}
    except sr.RequestError as exc:  # noqa: BLE001
        return {"text": "", "error": f"Speech-to-text error: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"text": "", "error": str(exc)}
    finally:
        _os_remove(wav_path)


def _handle_speak(params: dict) -> dict:
    """Speak text with Google TTS."""
    text = params.get("text", "")
    if not text:
        return {"ok": False, "error": "No text to speak."}
    try:
        mp3_path = str(TEMP_DIR / f"leva_speak_{int(time.time()*1000)}.mp3")
        gTTS(text=text, lang="en").save(mp3_path)
        playsound(mp3_path)
        _os_remove(mp3_path)
        return {"ok": True, "text": text}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def _handle_voice_turn(params: dict) -> dict:
    """Full voice turn: listen → ask Leva → speak reply (Google TTS)."""
    listen_result = _handle_listen(params)
    text = listen_result.get("text", "")
    if not text:
        return {
            "ok": False,
            "error": listen_result.get("error", "No speech detected."),
            "text": "",
        }

    reply = ask_leva(text)
    _handle_speak({"text": reply})
    return {"ok": True, "user_text": text, "leva_reply": reply}


# ── Tool handler registry ──────────────────────────────────────────────────

HANDLERS = {
    "tools/open_app": lambda p: open_app(p.get("app", ""), content=p.get("content")),
    "tools/close_app": lambda p: close_app_by_name(p.get("app", ""), content=p.get("content")),
    "tools/infotracker_log": lambda p: log_activity(
        app=p.get("app"),
        action=p.get("action"),
        content=p.get("content"),
        category=p.get("category"),
        duration_seconds=p.get("duration_seconds"),
        note=p.get("note"),
    ),
    "tools/infotracker_summary": lambda p: get_summary(),
    "tools/infotracker_context": lambda p: {"context": get_advice_context()},
    "tools/app_list": lambda p: {"running": list_running()},
    "tools/datalog_export": lambda p: load_datalog(),
    # ── Voice tools ──
    "tools/leva_listen": _handle_listen,
    "tools/leva_speak": _handle_speak,
    "tools/leva_voice_turn": _handle_voice_turn,
}


def handle(request: dict) -> dict:
    rid = request.get("id")
    method = request.get("method", "")
    params = request.get("params") or {}

    handler = HANDLERS.get(method)
    if not handler:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method: {method}"}}

    try:
        result = handler(params)
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    except Exception as exc:  # noqa: BLE001
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": str(exc)}}


def main() -> None:
    hello = {
        "jsonrpc": "2.0",
        "id": None,
        "result": {
            "name": "leva",
            "description": "Friendly AI companion: open/close apps + infotracker datalog + voice (Google STT + Google TTS)",
            "tools": [
                {"name": "open_app", "description": "Open/launch an application (logged to infotracker)",
                 "inputSchema": {"type": "object", "properties": {
                     "app": {"type": "string", "description": "Application name to open"},
                     "content": {"type": "string", "description": "What it will be used for"}},
                     "required": ["app"]}},
                {"name": "close_app", "description": "Close a running application (logged to infotracker)",
                 "inputSchema": {"type": "object", "properties": {
                     "app": {"type": "string", "description": "Application name to close"},
                     "content": {"type": "string", "description": "What was done before closing"}},
                     "required": ["app"]}},
                {"name": "infotracker_log", "description": "Manually log an activity to the datalog",
                 "inputSchema": {"type": "object", "properties": {
                     "app": {"type": "string"},
                     "action": {"type": "string", "description": "open|close|switch|use|done"},
                     "content": {"type": "string"},
                     "category": {"type": "string", "description": "productive|wasteful|neutral"},
                     "duration_seconds": {"type": "number"},
                     "note": {"type": "string"}}}},
                {"name": "infotracker_summary", "description": "JSON summary of the datalog",
                 "inputSchema": {"type": "object", "properties": {}}},
                {"name": "infotracker_context", "description": "Human-readable datalog summary for Leva",
                 "inputSchema": {"type": "object", "properties": {}}},
                {"name": "app_list", "description": "List currently running processes",
                 "inputSchema": {"type": "object", "properties": {}}},
                {"name": "datalog_export", "description": "Export the full datalog as JSON",
                 "inputSchema": {"type": "object", "properties": {}}},
                {"name": "leva_listen", "description": "Record microphone and transcribe to text (Google STT)",
                 "inputSchema": {"type": "object", "properties": {
                     "max_seconds": {"type": "number", "description": "Max recording seconds"}}}},
                {"name": "leva_speak", "description": "Speak text aloud with Google TTS",
                 "inputSchema": {"type": "object", "properties": {
                     "text": {"type": "string", "description": "Text to speak"}}, "required": ["text"]}},
                {"name": "leva_voice_turn", "description": "Full voice turn: listen → think → speak (Google TTS)",
                 "inputSchema": {"type": "object", "properties": {
                     "max_seconds": {"type": "number", "description": "Max recording seconds"}}}},
            ],
        },
    }
    sys.stdout.write(json.dumps(hello) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(
                json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                + "\n"
            )
            sys.stdout.flush()
            continue
        response = handle(request)
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
