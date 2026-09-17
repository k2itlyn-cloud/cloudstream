"""Historical 1-minute bars for backtesting, via yfinance (already a
cloudstream dependency, free, no account needed). Yahoo only retains 1m
data for the trailing ~7 days - fine for validating strategy/risk logic
end-to-end, not a substitute for a real historical data vendor if you want
to backtest over years. See docs/ALGOTRADER_DESIGN.md for the tradeoff.
"""

from ..models import Bar


def load_bars(symbol: str, period: str = "5d", interval: str = "1m") -> list[Bar]:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=period, interval=interval)
    if df.empty:
        return []

    bars = []
    for timestamp, row in df.iterrows():
        bars.append(
            Bar(
                symbol=symbol,
                timestamp=timestamp.to_pydatetime(),
                open=float(row["Open"]),
                high=float(row["High"]),
                low=float(row["Low"]),
                close=float(row["Close"]),
                volume=float(row.get("Volume", 0) or 0),
            )
        )
    return bars
