"""Loads the prompt templates in cloudstream/prompts/ as a name -> text dict."""

from pathlib import Path

_PROMPTS_DIR = Path(__file__).parent / "prompts"


def load(name: str) -> str:
    path = _PROMPTS_DIR / f"{name}.md"
    return path.read_text().strip()
