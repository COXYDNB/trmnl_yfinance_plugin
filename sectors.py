"""
Market sector performance data from yfinance for TRMNL polling.
Returns global sector ETF prices and daily % change in a JSON-friendly structure.
Uses iShares Global sector ETFs (and REET for Real Estate), benchmarked by MSCI World (URTH).
"""

import math
import warnings

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Any

# Suppress Pandas4Warning from yfinance's use of Timestamp.utcnow (Pandas 4)
try:
    from pandas.errors import Pandas4Warning
    warnings.filterwarnings("ignore", category=Pandas4Warning)
except ImportError:
    warnings.filterwarnings("ignore", message="Timestamp.utcnow is deprecated")

import yfinance as yf

# Global sector ETFs: symbol -> human name (iShares Global series + REET for Real Estate)
SECTOR_ETF_MAP = {
    "IXN": "Technology",
    "IXJ": "Health Care",
    "IXG": "Financials",
    "RXI": "Consumer Discretionary",
    "KXI": "Consumer Staples",
    "EXI": "Industrials",
    "MXI": "Materials",
    "IXC": "Energy",
    "IXP": "Communication Services",
    "JXI": "Utilities",
    "REET": "Real Estate",
}

# Global benchmark
BENCHMARK_SYMBOL = "URTH"
BENCHMARK_NAME = "MSCI World"


# Last week of trading days for recent_values_normalized (keeps payload under TRMNL 2kb)
RECENT_VALUES_CAP = 5


def _safe_float(x: float) -> float | None:
    """Return JSON-safe float; None if nan/inf."""
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    try:
        return round(float(x), 4)
    except (TypeError, ValueError):
        return None


def _normalize_to_01(values: list[float]) -> list[float]:
    """Map values to [0, 1] via min-max. Constant series -> all 0. Omits invalid numbers."""
    valid = [v for v in values if _safe_float(v) is not None]
    if not valid:
        return []
    lo, hi = min(valid), max(valid)
    if hi == lo:
        return [0.0] * len(valid)
    return [round((v - lo) / (hi - lo), 4) for v in valid]


def _daily_pct_changes(closes: list[float]) -> list[float]:
    """Day-over-day % change: (close[i] - close[i-1]) / close[i-1] * 100. Returns only valid numbers."""
    out: list[float] = []
    for i in range(1, len(closes)):
        if not closes[i - 1]:
            continue
        pct = (closes[i] - closes[i - 1]) / closes[i - 1] * 100
        f = _safe_float(pct)
        if f is not None:
            out.append(round(f, 2))
    return out


def _fetch_one(symbol: str, name: str) -> dict[str, Any] | None:
    """Fetch price, daily_change, monthly_change, and last week of daily % changes (normalized to [0,1]). Returns None on failure."""
    try:
        t = yf.Ticker(symbol)
        info = t.info or {}
        price = info.get("regularMarketPrice") or info.get("previousClose")
        daily_change = info.get("regularMarketChangePercent")
        if daily_change is None and price is not None and info.get("previousClose"):
            prev = info["previousClose"]
            if prev and prev != 0:
                daily_change = round((price - prev) / prev * 100, 2)

        hist = t.history(period="1mo")
        recent_values_normalized: list[float] = []
        monthly_change: float | None = None
        if hist is not None and not hist.empty and "Close" in hist.columns:
            closes_raw = hist["Close"].tolist()
            closes = []
            for x in closes_raw:
                f = _safe_float(x)
                if f is not None:
                    closes.append(round(f, 2))
            if price is None and closes:
                price = closes[-1]
                if len(closes) >= 2:
                    daily_change = round((closes[-1] - closes[-2]) / closes[-2] * 100, 2) if closes[-2] else None
            if len(closes) >= 2 and closes[0]:
                monthly_change = round((closes[-1] - closes[0]) / closes[0] * 100, 2)
            daily_pct = _daily_pct_changes(closes)
            if daily_pct:
                recent_values_normalized = _normalize_to_01(daily_pct)[-RECENT_VALUES_CAP:]
        elif price is None:
            return None

        safe_price = _safe_float(price)
        if safe_price is None:
            return None
        safe_daily = _safe_float(daily_change) if daily_change is not None else None
        safe_monthly = _safe_float(monthly_change) if monthly_change is not None else None

        return {
            "name": name,
            "symbol": symbol,
            "price": round(safe_price, 2),
            "daily_change": round(safe_daily, 2) if safe_daily is not None else None,
            "monthly_change": round(safe_monthly, 2) if safe_monthly is not None else None,
            "recent_values_normalized": recent_values_normalized,
        }
    except Exception:
        return None


# Max sectors to return (top by daily_change) to keep webhook under TRMNL 2kb
TOP_SECTORS_LIMIT = 10


def get_sector_performance(include_benchmark: bool = True) -> dict[str, Any]:
    """
    Fetch sector performance for global sector ETFs (and optionally URTH/MSCI World).
    Returns the top 10 sectors by daily_change. Root-level 'updated' and 'sectors' for TRMNL merge variables.
    """
    sectors: list[dict[str, Any]] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # Suppress Pandas4Warning from yfinance/pandas
        for symbol, name in SECTOR_ETF_MAP.items():
            row = _fetch_one(symbol, name)
            if row is not None:
                sectors.append(row)

        if include_benchmark:
            row = _fetch_one(BENCHMARK_SYMBOL, BENCHMARK_NAME)
            if row is not None:
                sectors.append(row)

    # Top 10 by daily_change (descending); None treated as lowest
    daily_key = lambda s: s.get("daily_change") if s.get("daily_change") is not None else -float("inf")
    sectors = sorted(sectors, key=daily_key, reverse=True)[:TOP_SECTORS_LIMIT]

    dt = datetime.now(timezone.utc).astimezone(ZoneInfo("Pacific/Auckland"))
    date_part = f"{dt.strftime('%b')} {dt.day}"
    hour_12 = dt.hour % 12 or 12
    ampm = "am" if dt.hour < 12 else "pm"
    time_part = f"{hour_12}:{dt.minute:02d}{ampm}" if dt.minute else f"{hour_12}{ampm}"
    updated = f"{date_part} {time_part}"

    return {
        "updated": updated,
        "sectors": sectors,
    }
