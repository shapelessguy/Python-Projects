"""What is left to spend on the language models: OpenRouter's credits,
NanoGPT's balance, and how much of the ChatGPT plan (through ChatMock) is
used. Asked every minute by the public-IP loop (api/services/public_ip.py),
which already wakes that often; Personal's Balances tab shows the last
answers and their history (api/routers/balances.py).

Each provider is asked on its own: one failing keeps its last good figures,
with the error beside them, and the others carry on.

ChatGPT has no money balance and no endpoint to ask: ChatMock writes the
plan's usage windows to a file after each answer it relays, so those
figures are as old as the last request through it (`captured_at`).

History: each figure worth a chart goes into balances.db as a sample —
when it changes, and once an hour while it doesn't, so a flat stretch
still has points without a row a minute. Rows with `sim` = 1 are made-up
history for trying the charts (scripts/simulate_balances.py), flagged as
`simulated` in the answer and removed by it with --clear.
"""
import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime

import requests

from api.config import BALANCES_DB, CHATMOCK_LIMITS_FILE, NANOGPT_KEY, OPENROUTER_KEY
from api.db import connect as _connect

_SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts       REAL    NOT NULL,      -- unix seconds
    provider TEXT    NOT NULL,      -- openrouter | nanogpt | chatgpt
    metric   TEXT    NOT NULL,      -- balance_usd, used_usd, used_pct_<window minutes>
    value    REAL    NOT NULL,
    sim      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_samples ON samples(provider, metric, ts);
"""
# A figure that hasn't moved is still written this often.
_KEEPALIVE = 3600

_lock = threading.Lock()
_state: dict = {
    "openrouter": {"configured": bool(OPENROUTER_KEY), "checked": None, "error": ""},
    "nanogpt": {"configured": bool(NANOGPT_KEY), "checked": None, "error": ""},
    "chatgpt": {"configured": True, "checked": None, "error": ""},
}
_version = 0


@contextmanager
def connect():
    with _connect(BALANCES_DB) as conn:
        yield conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(_SCHEMA)


def _openrouter() -> dict:
    r = requests.get("https://openrouter.ai/api/v1/credits",
                     headers={"Authorization": f"Bearer {OPENROUTER_KEY}"}, timeout=15)
    r.raise_for_status()
    d = r.json()["data"]
    total, used = float(d["total_credits"]), float(d["total_usage"])
    return {"total_usd": total, "used_usd": used, "balance_usd": total - used}


def _nanogpt() -> dict:
    # POST only: a GET answers 405.
    r = requests.post("https://nano-gpt.com/api/check-balance",
                      headers={"x-api-key": NANOGPT_KEY}, timeout=15)
    r.raise_for_status()
    return {"balance_usd": float(r.json()["usd_balance"])}


def _window(w, captured: float) -> dict | None:
    # A window ChatMock saw no header for comes as zeros: not a window.
    if not isinstance(w, dict) or not w.get("window_minutes"):
        return None
    # Its reset is counted from when the file was written, which may be
    # long ago: turned into a moment, so the countdown stays true.
    return {"used_percent": float(w.get("used_percent") or 0),
            "window_minutes": int(w["window_minutes"]),
            "resets_at": captured + int(w.get("resets_in_seconds") or 0)}


def _chatgpt() -> dict:
    if not CHATMOCK_LIMITS_FILE.exists():
        raise RuntimeError("no usage yet: nothing has gone through ChatMock")
    d = json.loads(CHATMOCK_LIMITS_FILE.read_text(encoding="utf-8"))
    captured = datetime.fromisoformat(d["captured_at"]).timestamp()
    windows = [w for w in (_window(d.get("primary"), captured), _window(d.get("secondary"), captured)) if w]
    return {"captured_at": captured, "windows": windows}


_SOURCES = {"openrouter": (_openrouter, OPENROUTER_KEY),
            "nanogpt": (_nanogpt, NANOGPT_KEY),
            "chatgpt": (_chatgpt, True)}


def _metrics(name: str, fresh: dict) -> dict[str, float]:
    """The figures of an answer that get a history."""
    if name == "chatgpt":
        return {f"used_pct_{w['window_minutes']}": w["used_percent"] for w in fresh.get("windows", [])}
    return {k: fresh[k] for k in ("balance_usd", "used_usd") if k in fresh}


def _record(conn: sqlite3.Connection, name: str, metrics: dict[str, float], now: float) -> None:
    for metric, value in metrics.items():
        last = conn.execute(
            "SELECT ts, value FROM samples WHERE provider = ? AND metric = ? AND sim = 0 "
            "ORDER BY ts DESC LIMIT 1", (name, metric)).fetchone()
        if last is None or abs(last["value"] - value) > 1e-9 or now - last["ts"] >= _KEEPALIVE:
            conn.execute("INSERT INTO samples(ts, provider, metric, value) VALUES(?, ?, ?, ?)",
                         (now, name, metric, value))


def check() -> None:
    """Ask each configured provider once, and keep what is worth a chart."""
    global _version
    for name, (ask, configured) in _SOURCES.items():
        if not configured:
            continue
        try:
            fresh = {**ask(), "error": ""}
        except Exception as e:
            fresh = {"error": f"{e.__class__.__name__}: {e}"}
            # Said once, not every minute for as long as it lasts.
            if fresh["error"] != _state[name]["error"]:
                print(f"balances: {name}: {fresh['error']}")
        now = time.time()
        if not fresh["error"]:
            try:
                with connect() as conn:
                    _record(conn, name, _metrics(name, fresh), now)
            except Exception as e:
                print(f"balances: saving {name}: {e.__class__.__name__}: {e}")
        with _lock:
            before = dict(_state[name])
            _state[name] = {**before, **fresh, "checked": now}
            # The tab redraws on the counter: move it for a new figure, not
            # for the clock alone.
            if {k: v for k, v in before.items() if k != "checked"} != \
               {k: v for k, v in _state[name].items() if k != "checked"}:
                _version += 1


def history(days: int) -> dict:
    """{provider: {metric: [[ts, value], ...]}} of the last `days` days,
    oldest first, and whether any of it is simulated."""
    since = time.time() - days * 86400
    out: dict = {name: {} for name in _SOURCES}
    with connect() as conn:
        rows = conn.execute("SELECT ts, provider, metric, value FROM samples WHERE ts >= ? ORDER BY ts",
                            (since,)).fetchall()
        sim = conn.execute("SELECT 1 FROM samples WHERE ts >= ? AND sim = 1 LIMIT 1", (since,)).fetchone()
    for r in rows:
        out.setdefault(r["provider"], {}).setdefault(r["metric"], []).append([r["ts"], r["value"]])
    return {"series": out, "simulated": bool(sim)}


def status() -> dict:
    with _lock:
        return {name: dict(s) for name, s in _state.items()}


def version() -> int:
    return _version
