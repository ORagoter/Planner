#!/usr/bin/env python3
"""Local same-origin proxy for the official Lenta MCP endpoint.

The application stays in the browser. This tiny standard-library server only:
- serves the planner HTML on 127.0.0.1;
- forwards MCP requests to https://mcp.lenta.com/mcp;
- returns a local health check.

No tokens or credentials are stored. The server listens on loopback only.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit
import webbrowser

HOST = "127.0.0.1"
PORT = 8765
APP_FILE = "Планировщик_праздника_Пермь_v4.html"
UPSTREAM = "https://mcp.lenta.com/mcp"
ROOT = Path(__file__).resolve().parent


class PlannerHandler(SimpleHTTPRequestHandler):
    server_version = "PartyPlannerLocal/1.0"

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
        if parsed.path == "/health":
            self._send_json(200, {
                "ok": True,
                "service": "party-planner-local-proxy",
                "upstream": "https://mcp.lenta.com/mcp",
                "listening": "127.0.0.1:8765",
            })
            return
        if parsed.path == "/":
            if not (ROOT / APP_FILE).is_file():
                self._send_json(500, {"ok": False, "error": f"Не найден файл {APP_FILE}"})
                return
            self.path = "/" + quote(APP_FILE)
            return super().do_GET()
        # Only serve the planner file and health endpoint; do not expose the directory.
        if parsed.path == "/" + quote(APP_FILE):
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
            "User-Agent": "PartyBudgetPlanner/4.0 (local browser proxy)",
        }
        # Forward the standard MCP session/protocol headers without altering them.
        for name in ("mcp-session-id", "MCP-Protocol-Version", "Last-Event-ID"):
            value = self.headers.get(name)
            if value:
                headers[name] = value

        request = urllib.request.Request(UPSTREAM, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                response_body = response.read()
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type", "application/json; charset=utf-8"))
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Cache-Control", "no-store")
                session_id = response.headers.get("mcp-session-id")
                if session_id:
                    self.send_header("mcp-session-id", session_id)
                protocol_version = response.headers.get("MCP-Protocol-Version")
                if protocol_version:
                    self.send_header("MCP-Protocol-Version", protocol_version)
                self.end_headers()
                if response_body:
                    self.wfile.write(response_body)
        except urllib.error.HTTPError as exc:
            response_body = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json; charset=utf-8"))
            self.send_header("Content-Length", str(len(response_body)))
            self.send_header("Cache-Control", "no-store")
            session_id = exc.headers.get("mcp-session-id")
            if session_id:
                self.send_header("mcp-session-id", session_id)
            self.end_headers()
            if response_body:
                self.wfile.write(response_body)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            self._send_json(502, {
                "ok": False,
                "error": "Не удалось связаться с официальным MCP-сервером «Ленты».",
                "detail": str(reason)[:400],
                "hint": "Проверь подключение к интернету, доступность mcp.lenta.com и настройки прокси/антивируса.",
            })

    def do_OPTIONS(self) -> None:
        # Kept for local diagnostics and possible browser preflight requests.
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main() -> int:
    if not (ROOT / APP_FILE).is_file():
        print(f"ОШИБКА: рядом с lenta_proxy.py не найден {APP_FILE}", file=sys.stderr)
        return 2

    try:
        server = ThreadingHTTPServer((HOST, PORT), PlannerHandler)
    except OSError as exc:
        print(f"Не удалось запустить локальный сервер на {HOST}:{PORT}: {exc}", file=sys.stderr)
        print("Закрой другое приложение на этом порту или измени PORT в lenta_proxy.py.", file=sys.stderr)
        return 3

    url = f"http://{HOST}:{PORT}/"
    print("Планировщик запущен.", flush=True)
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