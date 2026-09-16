"""Market Context Engine: daily macro + technical summary across a watchlist."""

from .. import config, llm, prompts
from ..data import market_data

NO_LLM_NOTE = (
    "[cloudstream] No ANTHROPIC_API_KEY set - showing raw data digest only. "
    "Set ANTHROPIC_API_KEY (see .env.example) to get a written analyst summary."
)


def generate(tickers: list[str] | None = None, use_llm: bool = True) -> str:
    tickers = tickers or config.WATCHLIST
    snapshots = market_data.fetch_watchlist(tickers)
    digest = market_data.format_digest(snapshots)

    if not use_llm:
        return digest

    narrative = llm.run(prompts.load("market_context"), digest)
    if narrative is None:
        return f"{NO_LLM_NOTE}\n\n{digest}"
    return narrative
