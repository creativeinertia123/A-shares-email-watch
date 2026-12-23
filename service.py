# -*- coding: utf-8 -*-
"""Always-on dashboard service: HTTP view + 08:00 CST daily email."""
import json
import logging
import threading
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlparse

import dashboard as core
import ui

BASE = Path(__file__).resolve().parent
LOG_DIR = BASE / "logs"
CACHE_TTL = 300.0
LOG_DIR.mkdir(exist_ok=True)
log = logging.getLogger("industry-dashboard")
log.setLevel(logging.INFO)
_handler = RotatingFileHandler(LOG_DIR / "service.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
log.addHandler(_handler)

_cfg = core.load_config()
_cache = {"at": 0.0, "snap": None, "text": "", "html": "", "images": [], "error": None, "subject": ""}
_lock = threading.Lock()


def read_state() -> dict:
    return core.read_state()


def write_state(state: dict) -> None:
    core.write_state(state)


def snapshot(force: bool = False) -> dict:
    with _lock:
        fresh = _cache["snap"] is not None and (time.time() - _cache["at"]) < CACHE_TTL
        if fresh and not force:
            return _cache
        try:
            snap, subject, text, html, images = core.build_report(_cfg)
            core.save_artifacts(snap, text, html, images)
            _cache.update(at=time.time(), snap=snap, text=text, html=html, images=images,
                          error=None, subject=subject)
            risk = snap.get("risk") or {}
            log.info("snapshot rebuilt T=%s sectors=%s risk=%s", snap["t"], snap["industries"],
                     risk.get("error") or f"{len(risk.get('factors') or [])} factors")
        except Exception as exc:
            _cache["error"] = f"{exc}"
            log.error("snapshot failed: %s\n%s", exc, traceback.format_exc())
            if _cache["snap"] is None:
                raise
        return _cache


def deliver() -> str:
    snap_data = snapshot(force=True)
    if snap_data["snap"] is None:
        raise RuntimeError(snap_data["error"] or "no snapshot")
    core.send_email(_cfg, snap_data["subject"], snap_data["text"], snap_data["html"], snap_data.get("images"))
    now = datetime.now()
    key = core.slot_key(now, core.email_times(_cfg), (_cfg.get("schedule") or {}).get("window_end"))
    state = read_state()
    state.update(
        last_sent_date=now.date().isoformat(),
        last_sent_at=now.strftime("%Y-%m-%d %H:%M:%S"),
        last_sent_basis=int(snap_data["snap"]["t"]),
        claim_date=None,
        claim_at=None,
        claim_slot=None,
        last_error=None,
    )
    if key:
        state["last_sent_slot"] = key
    write_state(state)
    log.info("email sent to %s", ", ".join(_cfg["smtp"]["to"]))
    return now.strftime("%Y-%m-%d %H:%M:%S")


def is_due(now: datetime, state: dict) -> bool:
    key = core.slot_key(now, core.email_times(_cfg), (_cfg.get("schedule") or {}).get("window_end"))
    if key is None:
        return False
    if state.get("last_sent_slot") == key:
        return False
    claimed_at = float(state.get("claim_at") or 0)
    if state.get("claim_slot") == key and time.time() - claimed_at < core.CLAIM_TTL:
        return False  # the scheduled task is already delivering this slot
    return True


def scheduler() -> None:
    times = core.email_times(_cfg)
    log.info("scheduler armed for %s local time", ", ".join(times))
    cooldown = 0.0
    while True:
        try:
            now = datetime.now()
            if time.time() >= cooldown and is_due(now, read_state()):
                key = core.slot_key(now, times, (_cfg.get("schedule") or {}).get("window_end"))
                log.info("scheduled delivery starting for slot %s", key)
                rc = core.send_if_due(_cfg)
                cooldown = 0.0 if rc == 0 else time.time() + 300
        except Exception as exc:
            cooldown = time.time() + 300
            log.error("scheduled delivery failed (retry in 300s): %s\n%s", exc, traceback.format_exc())
            state = read_state()
            state["last_error"] = f"{datetime.now():%Y-%m-%d %H:%M:%S} {exc}"
            write_state(state)
        time.sleep(30)


def page() -> tuple[int, bytes]:
    data = snapshot()
    if data["snap"] is None:
        msg = (
            "<html><body style='background:#0B0B0C;color:#E5484D;"
            "font-family:Inter,Microsoft YaHei,sans-serif;padding:32px'>"
            f"取数失败：{data['error']}</body></html>"
        )
        return 503, msg.encode("utf-8")
    return 200, ui.render(data["snap"], read_state()).encode("utf-8")


def _plotly_js() -> bytes | None:
    try:
        import plotly
        path = Path(plotly.__file__).resolve().parent / "package_data" / "plotly.min.js"
        if path.exists():
            return path.read_bytes()
    except Exception:
        pass
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "IndustryDashboard/2.0"

    def log_message(self, fmt, *args):
        pass

    def _respond(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/health":
                data = snapshot()
                ok = data["snap"] is not None
                return self._respond(200 if ok else 503, b"ok" if ok else b"stale", "text/plain; charset=utf-8")
            if path == "/table.txt":
                data = snapshot()
                if data["snap"] is None:
                    return self._respond(503, data["error"].encode("utf-8"), "text/plain; charset=utf-8")
                return self._respond(200, data["text"].encode("utf-8"), "text/plain; charset=utf-8")
            if path == "/plotly.min.js":
                js = _plotly_js()
                if js is None:
                    return self._respond(404, b"not found", "text/plain; charset=utf-8")
                return self._respond(200, js, "application/javascript; charset=utf-8")
            if path == "/api/table.json":
                data = snapshot()
                if data["snap"] is None:
                    return self._respond(503, b'{"error":"unavailable"}', "application/json")
                snap = data["snap"]
                payload = {
                    "t": snap["t"],
                    "dates": snap["dates"],
                    "offsets": snap["offsets"],
                    "returns_pct": core.returns_frame(snap).reset_index()
                    .rename(columns={"index": "SwIndustry"})
                    .to_dict(orient="records"),
                    "rows": snap["matrix"].reset_index().to_dict(orient="records"),
                    "intraday": snap.get("intraday"),
                    "risk": snap.get("risk"),
                    "source": snap.get("source"),
                    "generated": snap["generated"],
                }
                return self._respond(200, json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8"),
                                     "application/json; charset=utf-8")
            if path == "/refresh":
                snapshot(force=True)
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
                return
            if path == "/send":
                sent_at = deliver()
                body = f"已发送 {sent_at} → {', '.join(_cfg['smtp']['to'])}".encode("utf-8")
                return self._respond(200, body, "text/plain; charset=utf-8")
            if path in ("/", "/index.html"):
                code, body = page()
                return self._respond(code, body, "text/html; charset=utf-8")
            return self._respond(404, b"not found", "text/plain; charset=utf-8")
        except Exception as exc:
            log.error("request %s failed: %s\n%s", path, exc, traceback.format_exc())
            return self._respond(500, str(exc).encode("utf-8"), "text/plain; charset=utf-8")


def main():
    host = _cfg["http"]["host"]
    port = _cfg["http"]["port"]
    threading.Thread(target=scheduler, name="scheduler", daemon=True).start()
    try:
        snapshot()
    except Exception as exc:
        log.error("initial snapshot failed: %s", exc)
    try:
        server = ThreadingHTTPServer((host, port), Handler)
    except OSError as exc:
        log.error("bind %s:%s failed (%s) — another instance already running", host, port, exc)
        return
    log.info("listening on http://%s:%s", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        log.info("service stopped")


if __name__ == "__main__":
    main()
