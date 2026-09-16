"""Live market data + basic technicals via yfinance.

Requires network access to Yahoo Finance at call time. Every function here
degrades to a per-ticker error field rather than raising, so a bad symbol or
a transient outage doesn't take down the whole watchlist.
"""

from dataclasses import dataclass
from typing import Optional

import pandas as pd


@dataclass
class Snapshot:
    ticker: str
    price: Optional[float] = None
    pct_change: Optional[float] = None
    sma20: Optional[float] = None
    sma50: Optional[float] = None
    sma200: Optional[float] = None
    rsi14: Optional[float] = None
    atr14: Optional[float] = None
    high_20d: Optional[float] = None
    low_20d: Optional[float] = None
    trend: Optional[str] = None
    error: Optional[str] = None


def _rsi(closes: pd.Series, period: int = 14) -> Optional[float]:
    if len(closes) < period + 1:
        return None
    delta = closes.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean().iloc[-1]
    avg_loss = loss.rolling(period).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def _atr(df: pd.DataFrame, period: int = 14) -> Optional[float]:
    if len(df) < period + 1:
        return None
    high, low, close = df["High"], df["Low"], df["Close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    value = tr.rolling(period).mean().iloc[-1]
    return round(float(value), 4) if pd.notna(value) else None


def _classify_trend(price, sma20, sma50, sma200) -> Optional[str]:
    if price is None:
        return None
    mas = [ma for ma in (sma20, sma50, sma200) if ma is not None]
    if not mas:
        return None
    above = sum(1 for ma in mas if price > ma)
    if above == len(mas):
        return "uptrend"
    if above == 0:
        return "downtrend"
    return "mixed"


def fetch_snapshot(ticker: str, period: str = "1y") -> Snapshot:
    import yfinance as yf

    try:
        df = yf.Ticker(ticker).history(period=period, interval="1d")
        if df.empty:
            return Snapshot(ticker=ticker, error="no data returned")

        closes = df["Close"]
        price = round(float(closes.iloc[-1]), 4)
        prev = float(closes.iloc[-2]) if len(closes) > 1 else None
        pct_change = round((price - prev) / prev * 100, 2) if prev else None

        sma20 = round(float(closes.tail(20).mean()), 4) if len(closes) >= 20 else None
        sma50 = round(float(closes.tail(50).mean()), 4) if len(closes) >= 50 else None
        sma200 = round(float(closes.tail(200).mean()), 4) if len(closes) >= 200 else None

        recent = df.tail(20)
        high_20d = round(float(recent["High"].max()), 4) if not recent.empty else None
        low_20d = round(float(recent["Low"].min()), 4) if not recent.empty else None

        return Snapshot(
            ticker=ticker,
            price=price,
            pct_change=pct_change,
            sma20=sma20,
            sma50=sma50,
            sma200=sma200,
            rsi14=_rsi(closes),
            atr14=_atr(df),
            high_20d=high_20d,
            low_20d=low_20d,
            trend=_classify_trend(price, sma20, sma50, sma200),
        )
    except Exception as exc:  # network errors, bad symbol, etc.
        return Snapshot(ticker=ticker, error=str(exc))


def fetch_watchlist(tickers: list[str]) -> list[Snapshot]:
    return [fetch_snapshot(t) for t in tickers]


def format_digest(snapshots: list[Snapshot]) -> str:
    header = "ticker | price | %chg | RSI14 | trend | SMA20 | SMA50 | SMA200 | ATR14 | 20d high | 20d low"
    lines = [header, "-" * len(header)]
    for s in snapshots:
        if s.error:
            lines.append(f"{s.ticker} | ERROR: {s.error}")
            continue
        lines.append(
            f"{s.ticker} | {s.price} | {s.pct_change}% | {s.rsi14} | {s.trend} | "
            f"{s.sma20} | {s.sma50} | {s.sma200} | {s.atr14} | {s.high_20d} | {s.low_20d}"
        )
    return "\n".join(lines)
