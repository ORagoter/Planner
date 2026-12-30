#!/usr/bin/env python3
"""Local same-origin proxy for the official Lenta MCP endpoint.

Serves the planner from this folder and forwards MCP requests to Lenta.
Uses only the Python standard library; listens on loopback only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlsplit
import webbrowser

HOST = "127.0.0.1"
PORT = int(os.environ.get("PLANNER_PORT", "8765"))
UPSTREAM = "https://mcp.lenta.com/mcp"
ROOT = Path(__file__).resolve().parent
PREFERRED_APP_FILES = (
    "index.html",
    "Планировщик_праздника_Пермь_v5.html",
    "Планировщик_праздника_Пермь_v4.html",
    "Планировщик_праздника_Пермь_v3.html",
)
APP_FILE: Optional[str] = None


def find_app_file() -> Optional[str]:
    """Find the planner HTML beside this script; allow custom PLANNER_HTML."""
    configured = os.environ.get("PLANNER_HTML", "").strip()
    candidates = ([configured] if configured else []) + list(PREFERRED_APP_FILES)
    for name in candidates:
        candidate = (ROOT / name).resolve()
        if candidate.parent == ROOT and candidate.is_file() and candidate.suffix.lower() == ".html":
            return candidate.name

    html_files = [p for p in ROOT.glob("*.html") if p.is_file()]
    planner_files = [p for p in html_files if "планировщик" in p.name.lower() or "planner" in p.name.lower()]
    if len(planner_files) == 1:
        return planner_files[0].name
    if planner_files:
        def version_key(path: Path) -> tuple[int, int]:
            match = re.search(r"v(\d+)", path.stem, re.IGNORECASE)
            return (int(match.group(1)) if match else 0, path.stat().st_mtime_ns)
        return max(planner_files, key=version_key).name
    if len(html_files) == 1:
        return html_files[0].name
    return None


class PlannerHandler(SimpleHTTPRequestHandler):
    server_version = "PartyPlannerLocal/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        print("[planner] " + (fmt % args), flush=True)

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parsed.path == "/health":
            self._send_json(200, {
                "ok": True,
                "service": "party-planner-local-proxy",
                "app_file": APP_FILE,
                "upstream": UPSTREAM,
                "listening": f"{HOST}:{PORT}",
            })
            return
        if parsed.path == "/":
            if not APP_FILE:
                self._send_json(500, {
                    "ok": False,
                    "error": "Рядом с lenta_proxy.py не найден HTML-файл планировщика.",
                    "hint": "Положи index.html или файл Планировщик_праздника_Пермь_vN.html в ту же папку.",
                })
                return
            self.path = "/" + quote(APP_FILE)
            return super().do_GET()
        if APP_FILE and parsed.path in ("/" + quote(APP_FILE), "/" + APP_FILE):
            return super().do_GET()
        self._send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path != "/api/lenta/mcp":
            self._send_json(404, {"ok": False, "error": "Unknown local API route"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"ok": False, "error": "Некорректный Content-Length"})
            return
        if length <= 0 or length > 2_000_000:
            self._send_json(413, {"ok": False, "error": "Размер запроса должен быть от 1 байта до 2 МБ"})
            return

        body = self.rfile.read(length)
        headers = {
            "Content-Type": self.headers.get("Content-Type", "application/json"),
            "Accept": self.headers.get("Accept", "application/json, text/event-stream"),
            "User-Agent": "PartyBudgetPlanner/5.0 (local browser proxy)",
        }
        for name in ("mcp-session-id", "MCP-Protocol-Version", "Last-Event-ID"):
            value = self.headers.get(name)
            if value:
                headers[name] = value

        request = urllib.request.Request(UPSTREAM, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                response_body = response.read()
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type", "application/json; charset=utf-8"))
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Cache-Control", "no-store")
                for name in ("mcp-session-id", "MCP-Protocol-Version"):
                    value = response.headers.get(name)
                    if value:
                        self.send_header(name, value)
                self.end_headers()
                if response_body:
                    self.wfile.write(response_body)
        except urllib.error.HTTPError as exc:
            response_body = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json; charset=utf-8"))
            self.send_header("Content-Length", str(len(response_body)))
            self.send_header("Cache-Control", "no-store")
            for name in ("mcp-session-id", "MCP-Protocol-Version"):
                value = exc.headers.get(name)
                if value:
                    self.send_header(name, value)
            self.end_headers()
            if response_body:
                self.wfile.write(response_body)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            self._send_json(502, {
                "ok": False,
                "error": "Не удалось связаться с официальным MCP-сервером «Ленты».",
                "detail": str(reason)[:400],
                "hint": "Проверь интернет, доступность mcp.lenta.com и настройки прокси/антивируса.",
            })

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main() -> int:
    global APP_FILE
    if sys.version_info < (3, 8):
        print(f"Требуется Python 3.8 или новее. Обнаружен: {sys.version.split()[0]}", file=sys.stderr)
        return 2

    APP_FILE = find_app_file()
    if not APP_FILE:
        found = ", ".join(p.name for p in ROOT.glob("*.html")) or "HTML-файлов нет"
        print("ОШИБКА: рядом с lenta_proxy.py не найден файл планировщика.", file=sys.stderr)
        print("Положи index.html или Планировщик_праздника_Пермь_vN.html в эту папку.", file=sys.stderr)
        print(f"Найденные HTML-файлы: {found}", file=sys.stderr)
        return 2

    try:
        server = ThreadingHTTPServer((HOST, PORT), PlannerHandler)
    except OSError as exc:
        print(f"Не удалось запустить локальный сервер на {HOST}:{PORT}: {exc}", file=sys.stderr)
        print("Возможно, порт занят. Закрой другое приложение или задай PLANNER_PORT.", file=sys.stderr)
        return 3

    url = f"http://{HOST}:{PORT}/"
    print("Планировщик запущен.", flush=True)
    print(f"HTML: {APP_FILE}", flush=True)
    print(f"Открой в браузере: {url}", flush=True)
    print("Для обновления цен оставь это окно открытым. Остановка: Ctrl+C.", flush=True)
    try:
        webbrowser.open_new_tab(url)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановка локального сервера…", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
