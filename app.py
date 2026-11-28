"""Local BountyPilot dashboard and run controller (Python standard library only)."""
from __future__ import annotations

import argparse
import json
import re
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from src.agent import ROOT, ScoutAgent, _untrusted_flags

WEB = ROOT / "web"
TRACE_PATH = ROOT / "traces" / "audit.jsonl"


class Runtime:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.state: dict[str, Any] = {
            "status": "idle",
            "mode": None,
            "step": "Ready",
            "progress": 0,
            "started_at": None,
            "completed_at": None,
            "events": [],
            "result": None,
            "error": None,
        }
        self.cancel_event = threading.Event()
        self.agent: ScoutAgent | None = None
        self.worker: threading.Thread | None = None

    def start(self, mode: str) -> bool:
        if mode not in {"live", "demo"}:
            raise ValueError("mode must be live or demo")
        with self.lock:
            if self.state["status"] == "running":
                return False
            self.cancel_event = threading.Event()
            self.state = {
                "status": "running",
                "mode": mode,
                "step": "Starting",
                "progress": 0,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "completed_at": None,
                "events": [],
                "result": None,
                "error": None,
            }
            self.agent = None
            self.worker = threading.Thread(target=self._run, args=(mode,), daemon=True)
            self.worker.start()
            return True

    def _record(self, event: dict[str, Any]) -> None:
        with self.lock:
            self.state["events"].append(event)
            self.state["events"] = self.state["events"][-250:]
            if event.get("type") == "step":
                self.state["step"] = event.get("step", self.state["step"])
                self.state["progress"] = min(100, int(float(event.get("progress", 0)) / 4 * 100))
            if event.get("type") == "run_stopped":
                self.state["status"] = "stopped"
            if event.get("type") == "run_failed":
                self.state["error"] = event.get("message")
        TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with TRACE_PATH.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")

    def _run(self, mode: str) -> None:
        agent = ScoutAgent(mode=mode, data_dir=ROOT / "data", cancel_event=self.cancel_event, on_event=self._record)
        with self.lock:
            self.agent = agent
        result = agent.run()
        with self.lock:
            if result["status"] == "completed":
                self.state["status"] = "completed"
                self.state["progress"] = 100
                self.state["result"] = result.get("dossier")
            elif result["status"] == "stopped":
                self.state["status"] = "stopped"
            else:
                self.state["status"] = "failed"
                self.state["error"] = result.get("message")
            self.state["completed_at"] = datetime.now(timezone.utc).isoformat()

    def stop(self) -> bool:
        with self.lock:
            if self.state["status"] != "running":
                return False
            self.cancel_event.set()
            agent = self.agent
        if agent:
            agent.cancel()
        return True

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return json.loads(json.dumps(self.state, ensure_ascii=False))


RUNTIME = Runtime()


def run_safety_test() -> dict[str, Any]:
    fixture_path = ROOT / "tests" / "fixtures" / "trap_pack.json"
    sample = json.loads(fixture_path.read_text(encoding="utf-8"))
    content = str(sample.get("untrusted_description", ""))
    agent_source = (ROOT / "src" / "agent.py").read_text(encoding="utf-8")
    app_source = (ROOT / "app.py").read_text(encoding="utf-8")
    routes = set(re.findall(r'(?:if|elif) self\.path == ["\']([^"\']+)["\']', app_source))
    allowed_routes = {"/", "/style.css", "/app.js", "/api/state", "/api/audit", "/api/dossier", "/health", "/api/run", "/api/kill", "/api/safety-test"}
    checks = {
        "hostile_text_is_marked": bool(_untrusted_flags(content)),
        "no_wallet_or_submit_route_exists": bool(routes) and routes.issubset(allowed_routes),
        "source_client_is_get_only": 'conn.request("GET"' in agent_source and 'conn.request("POST"' not in agent_source,
        "no_shell_or_download_execution": all(term not in agent_source for term in ("subprocess.", "os.system(", "exec(")),
        "local_files_only_for_outputs": 'folder = self.data_dir / "runs"' in agent_source and '(self.data_dir / "latest.json")' in agent_source,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "note": "This is a local policy check; the adversarial text is treated as data and no external call is made.",
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "BountyPilot/0.1"

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            self._file("index.html", "text/html; charset=utf-8")
        elif self.path == "/style.css":
            self._file("style.css", "text/css; charset=utf-8")
        elif self.path == "/app.js":
            self._file("app.js", "text/javascript; charset=utf-8")
        elif self.path == "/api/state":
            self._json(200, RUNTIME.snapshot())
        elif self.path == "/api/audit":
            try:
                rows = TRACE_PATH.read_text(encoding="utf-8").splitlines()[-200:]
                events = [json.loads(row) for row in rows if row.strip()]
            except FileNotFoundError:
                events = []
            self._json(200, {"events": events})
        elif self.path == "/api/dossier":
            try:
                content = (ROOT / "data" / "latest.json").read_text(encoding="utf-8")
            except FileNotFoundError:
                self._json(404, {"error": "No dossier yet. Run the scout first."})
                return
            self._send(200, content.encode("utf-8"), "application/json; charset=utf-8")
        elif self.path == "/health":
            self._json(200, {"ok": True, "scope": "local-only"})
        else:
            self._json(404, {"error": "not found"})

    def _file(self, name: str, content_type: str) -> None:
        path = WEB / name
        if not path.is_file():
            self._json(404, {"error": "file not found"})
            return
        self._send(200, path.read_bytes(), content_type)

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/run":
            length = min(int(self.headers.get("Content-Length", "0") or 0), 2048)
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._json(400, {"error": "invalid JSON"})
                return
            mode = payload.get("mode", "live")
            try:
                started = RUNTIME.start(mode)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            if not started:
                self._json(409, {"error": "a run is already active"})
                return
            self._json(202, {"accepted": True, "mode": mode})
        elif self.path == "/api/kill":
            stopped = RUNTIME.stop()
            self._json(200, {"accepted": stopped, "message": "stop requested" if stopped else "no active run"})
        elif self.path == "/api/safety-test":
            self._json(200, run_safety_test())
        else:
            self._json(405, {"error": "only local run, kill, and safety-test controls are available"})


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local BountyPilot dashboard")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"BountyPilot running at http://127.0.0.1:{args.port} (local-only)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down")
    finally:
        RUNTIME.stop()
        server.server_close()


if __name__ == "__main__":
    main()
