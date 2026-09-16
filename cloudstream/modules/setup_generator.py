"""Trade Setup Generator: 3 A+ setups with entry/stop/target/RR from live data."""

from .. import config, llm, prompts
from ..data import market_data

NO_LLM_NOTE = (
    "[cloudstream] No ANTHROPIC_API_KEY set - can't generate setups without a "
    "model to reason over the data. Showing the raw digest for manual review; "
    "set ANTHROPIC_API_KEY (see .env.example) to get written setups."
)


def generate(tickers: list[str] | None = None, use_llm: bool = True) -> str:
    tickers = tickers or config.WATCHLIST
    snapshots = market_data.fetch_watchlist(tickers)
    digest = market_data.format_digest(snapshots)

    if not use_llm:
        return digest

    narrative = llm.run(prompts.load("trade_setup"), digest)
    if narrative is None:
        return f"{NO_LLM_NOTE}\n\n{digest}"
    return narrative
