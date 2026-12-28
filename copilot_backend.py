#!/usr/bin/env python3
"""Copilot backend — actually opens apps, folders, files, and web searches on Linux.

Run:
    python3 copilot_backend.py
Then open: http://localhost:8765
"""
import json
import os
import re
import subprocess
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import quote

PORT = 8765
UI_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai-listening-ui.html")


def run_detached(cmd):
    """Launch a process detached from this backend."""
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, None
    except Exception as exc:
        return False, str(exc)


def open_app(name):
    return run_detached([name.strip()])


def close_app(name):
    try:
        subprocess.run(
            ["pkill", "-f", name.strip()],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True, None
    except Exception as exc:
        return False, str(exc)


def open_path(path):
    path = os.path.expanduser(path.strip())
    if not os.path.exists(path):
        return False, f"Path not found: {path}"
    return run_detached(["xdg-open", path])


def search_web(query):
    url = "https://www.google.com/search?q=" + quote(query)
    try:
        webbrowser.open(url)
        return True, None
    except Exception as exc:
        return False, str(exc)


# (regex, handler, action-name)
COMMANDS = [
    (re.compile(r"^\s*open (?:app\s+)?(.+)\s*$", re.I),
     lambda m: open_app(m.group(1)), "open_app"),
    (re.compile(r"^\s*close (?:app\s+)?(.+)\s*$", re.I),
     lambda m: close_app(m.group(1)), "close_app"),
    (re.compile(r"^\s*search(?: for)? (.+)\s*$", re.I),
     lambda m: search_web(m.group(1)), "search"),
    (re.compile(r"^\s*open folder (.+)\s*$", re.I),
     lambda m: open_path(m.group(1)), "open_folder"),
    (re.compile(r"^\s*open file (.+)\s*$", re.I),
     lambda m: open_path(m.group(1)), "open_file"),
    (re.compile(r"^\s*log (?:habit\s+)?(.+)\s*$", re.I),
     lambda m: (True, None), "log_habit"),
    (re.compile(r"^\s*track (?:project\s+)?(.+)\s*$", re.I),
     lambda m: (True, None), "track_project"),
]


def execute(text):
    for pattern, fn, action in COMMANDS:
        m = pattern.match(text)
        if m:
            ok, err = fn(m)
            return {
                "ok": ok,
                "action": action,
                "detail": m.group(1).strip(),
                "error": err,
                "text": text,
            }
    return {
        "ok": False,
        "action": "unknown",
        "detail": text,
        "error": "No matching command",
        "text": text,
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence default request logging
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204, {})

    def do_POST(self):
        if self.path == "/execute":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw)
            except Exception:
                data = {}
            result = execute(data.get("text", ""))
            self._send(200, result)
        else:
            self._send(404, {"error": "not found"})

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            try:
                with open(UI_FILE, "rb") as f:
                    content = f.read()
            except FileNotFoundError:
                self._send(404, {"error": "ui not found"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            self._send(404, {"error": "not found"})


if __name__ == "__main__":
    print(f"Copilot backend running on http://127.0.0.1:{PORT}")
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
