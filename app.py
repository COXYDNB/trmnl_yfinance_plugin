"""
HTTP service that serves market sector performance for TRMNL.
- Webhook mode: pushes sector JSON to TRMNL every 10 minutes (configurable).
- GET / and GET /sectors still return cached sector data for local use.
"""

import warnings

# Suppress yfinance/pandas Timestamp.utcnow deprecation warnings (Pandas 4) — must run before importing sectors
warnings.filterwarnings("ignore", module=r"yfinance")

import json
import logging
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from flask import Flask, jsonify

from sectors import get_sector_performance

app = Flask(__name__)

TRMNL_WEBHOOK_BASE = "https://usetrmnl.com/api/custom_plugins"
TRMNL_PLUGIN_UUID = os.environ.get("TRMNL_PLUGIN_UUID", "")
WEBHOOK_INTERVAL_MINUTES = float(os.environ.get("WEBHOOK_INTERVAL_MINUTES", "10"))

CACHE_KEY = "sectors"
CACHE_TTL_MINUTES = float(os.environ.get("CACHE_TTL_MINUTES", "10"))
_cache: dict[str, Any] = {}
_cache_expires_at: float = 0


def _get_cached_sectors() -> dict[str, Any]:
    global _cache, _cache_expires_at
    now = time.monotonic()
    ttl_seconds = CACHE_TTL_MINUTES * 60
    if CACHE_KEY in _cache and now < _cache_expires_at:
        return _cache[CACHE_KEY]
    data = get_sector_performance()
    _cache[CACHE_KEY] = data
    _cache_expires_at = now + ttl_seconds
    return data


def _push_to_trmnl() -> None:
    """Fetch sector data and POST to TRMNL webhook (merge_variables)."""
    if not TRMNL_PLUGIN_UUID:
        app.logger.warning("TRMNL_PLUGIN_UUID not set; skipping webhook push")
        return
    url = f"{TRMNL_WEBHOOK_BASE}/{TRMNL_PLUGIN_UUID}"
    data = get_sector_performance()
    body = {"merge_variables": data}
    try:
        payload = json.dumps(body, allow_nan=False).encode("utf-8")
    except ValueError as e:
        app.logger.warning("TRMNL webhook payload has invalid JSON (e.g. nan/inf): %s", e)
        return
    size_kb = len(payload) / 1024
    if size_kb > 2:
        app.logger.warning("TRMNL webhook payload %.2f kb exceeds 2 kb limit", size_kb)
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            if 200 <= resp.getcode() < 300:
                app.logger.info("Data sent to TRMNL (updated: %s, %.2f kb)", data.get("updated", ""), size_kb)
            else:
                app.logger.warning("TRMNL webhook returned %s", resp.getcode())
    except urllib.error.HTTPError as e:
        msg = e.reason
        try:
            msg = e.read().decode("utf-8", errors="replace").strip() or msg
        except Exception:
            pass
        app.logger.warning("TRMNL webhook HTTP error %s: %s", e.code, msg)
    except Exception as e:
        app.logger.warning("TRMNL webhook failed: %s", e)


def _webhook_loop() -> None:
    """Run push every WEBHOOK_INTERVAL_MINUTES. First push after 15s to let app boot."""
    time.sleep(15)
    interval_seconds = max(60, WEBHOOK_INTERVAL_MINUTES * 60)
    while True:
        _push_to_trmnl()
        time.sleep(interval_seconds)


@app.route("/")
@app.route("/sectors")
def sectors():
    """Return sector performance JSON (cached)."""
    return jsonify(_get_cached_sectors())


@app.route("/health")
def health():
    """Simple health check for deployment."""
    return jsonify({"ok": True})


# Start webhook loop when the app is loaded (so it runs under gunicorn too)
_webhook_daemon = threading.Thread(target=_webhook_loop, daemon=True)
_webhook_daemon.start()


def main():
    """Run the Flask dev server (for local use). In production, use gunicorn."""
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
