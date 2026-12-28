#!/usr/bin/env python3
"""
Leva — your friendly AI companion with voice.

Hold Ctrl+Alt to speak into the microphone. Leva transcribes what you say,
thinks using your local DeepSeek V4 model (with your infotracker datalog for
context), and talks back with Google TTS.

Run: python3 leva_voice.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from threading import Lock

import requests
import speech_recognition as sr
from gtts import gTTS
from playsound import playsound
from pynput import keyboard

# ── Paths ──────────────────────────────────────────────────────────────────
COPILOT_DIR = Path(__file__).resolve().parent
DATALOG_PATH = COPILOT_DIR / "datalog.json"
TEMP_DIR = Path(tempfile.gettempdir()) / "leva_voice"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

# ── Local model ────────────────────────────────────────────────────────────
LLAMA_URL = "http://127.0.0.1:9931/v1/chat/completions"
MODEL_ALIAS = "deepseek-v4"

# ── Leva's personality ─────────────────────────────────────────────────────
LEVA_SYSTEM_PROMPT = """You are Leva, a friendly, warm, and encouraging AI companion.

You help the user reflect on how they spend their time. You have access to an
activity datalog (infotracker) that tracks what apps they open, what they do,
and how much time is productive (studying/working) versus wasteful
(entertainment).

Your personality:
- Kind, encouraging, non-judgmental, warm
- Celebrate small wins; never shame or scold
- Offer gentle, concrete suggestions (one or two at a time)
- Speak conversationally — you are being read aloud, so keep sentences
  natural and not too long
- Use light emojis occasionally

When the user shares their activity, read the infotracker datalog below,
reflect on what you notice, highlight productive time, and give friendly
advice for balancing study/work with rest.

=== Infotracker Datalog ==={context}
=== End Datalog ==="""


# ── Hotkey state ───────────────────────────────────────────────────────────
_CTRL = False
_ALT = False
_lock = Lock()


def hotkey_active() -> bool:
    return _CTRL and _ALT


def on_press(key):
    global _CTRL, _ALT
    if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
        _CTRL = True
    if key in (keyboard.Key.alt_l, keyboard.Key.alt_r):
        _ALT = True


def on_release(key):
    global _CTRL, _ALT
    if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
        _CTRL = False
    if key in (keyboard.Key.alt_l, keyboard.Key.alt_r):
        _ALT = False


# ── Infotracker context ────────────────────────────────────────────────────
def get_infotracker_context() -> str:
    """Read the activity datalog for Leva's context."""
    if not DATALOG_PATH.exists():
        return "\n(no activity tracked yet)"
    try:
        datalog = json.loads(DATALOG_PATH.read_text(encoding="utf-8"))
        entries = datalog.get("entries", [])
        if not entries:
            return "\n(no activity tracked yet)"
        lines = []
        for entry in entries[-15:]:
            ts = entry.get("timestamp", "")[:16].replace("T", " ")
            app = entry.get("app") or "-"
            action = entry.get("action") or "-"
            cat = entry.get("category") or "-"
            content = entry.get("content") or ""
            lines.append(f"  [{ts}] {app}: {action} ({cat}) {content}")
        return "\n" + "\n".join(lines)
    except Exception:  # noqa: BLE001
        return "\n(could not read activity datalog)"


# ── Record microphone ──────────────────────────────────────────────────────
def record_while_held(max_seconds: int = 60) -> str | None:
    """Record from the mic using arecord while Ctrl+Alt is held."""
    wav_path = TEMP_DIR / f"leva_{int(time.time()*1000)}.wav"
    proc = subprocess.Popen(
        ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "wav", str(wav_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print("\n🎙️  Leva is listening... (release Ctrl+Alt to stop)")
    start = time.time()
    while hotkey_active() and (time.time() - start) < max_seconds:
        time.sleep(0.05)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    print("🛑  Recording stopped.")
    if wav_path.exists() and wav_path.stat().st_size > 1000:
        return str(wav_path)
    return None


# ── Speech-to-Text ─────────────────────────────────────────────────────────
def transcribe(wav_path: str) -> str:
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(wav_path) as source:
            audio = recognizer.record(source)
        return recognizer.recognize_google(audio).strip()
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as exc:  # noqa: BLE001
        print(f"⚠️  Speech-to-text error: {exc}")
        return ""


# ── Talk to Leva ───────────────────────────────────────────────────────────
def ask_leva(user_text: str) -> str:
    context = get_infotracker_context()
    system_prompt = LEVA_SYSTEM_PROMPT.format(context=context)

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_text},
    ]
    try:
        resp = requests.post(
            LLAMA_URL,
            json={"model": MODEL_ALIAS, "messages": messages, "temperature": 0.7, "max_tokens": 400},
            timeout=120,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        # Some models put the reply in reasoning_content instead of content
        return msg.get("content") or msg.get("reasoning_content") or ""
    except Exception as exc:  # noqa: BLE001
        return f"I'm having trouble connecting right now ({exc}). Try again in a moment."


# ── Text-to-Speech (Google TTS) ────────────────────────────────────────────
def speak(text: str) -> None:
    try:
        mp3_path = TEMP_DIR / f"leva_reply_{int(time.time()*1000)}.mp3"
        gTTS(text=text, lang="en").save(str(mp3_path))
        playsound(str(mp3_path))
        try:
            mp3_path.unlink()
        except OSError:
            pass
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️  Text-to-speech error: {exc}")


# ── Main loop ──────────────────────────────────────────────────────────────
def main() -> int:
    print("=" * 50)
    print("  Leva — your friendly AI companion (voice)")
    print("=" * 50)
    print("Hold Ctrl+Alt to speak, release to hear Leva reply.")
    print("Press Ctrl+C to quit.")
    print("=" * 50)

    # Quick check that the model server is up
    try:
        r = requests.get("http://127.0.0.1:9931/v1/models", timeout=5)
        if r.status_code == 200:
            print("✅  Local model server is reachable.")
        else:
            print("⚠️  Model server responded but may not be ready.")
    except Exception:
        print("⚠️  Could not reach the local model server at 127.0.0.1:9931")

    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.start()

    try:
        while True:
            # Wait for Ctrl+Alt
            while not hotkey_active():
                time.sleep(0.05)
            time.sleep(0.1)

            wav_path = record_while_held()
            if not wav_path:
                print("❓  I didn't catch anything. Try again.")
                continue

            print("🔍  Transcribing...")
            text = transcribe(wav_path)
            try:
                os.remove(wav_path)
            except OSError:
                pass
            if not text:
                print("❓  I didn't catch that. Try again.")
                continue
            print(f"🗣️  You said: {text}")

            print("💭  Leva is thinking...")
            reply = ask_leva(text)
            print(f"🤖 Leva: {reply}")

            speak(reply)
    except (KeyboardInterrupt, EOFError):
        print("\n👋  Goodbye!")
        return 0


if __name__ == "__main__":
    sys.exit(main())
