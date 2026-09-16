"""Thin wrapper around the Anthropic API for the narrative modules.

Every caller is expected to handle `run()` returning None - that's the
"no API key / call failed" signal, and callers fall back to printing raw
data instead of a narrative.
"""

from . import config


def run(system_prompt: str, user_content: str, max_tokens: int = 4096) -> str | None:
    if not config.has_llm():
        return None

    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    try:
        response = client.messages.create(
            model=config.MODEL,
            max_tokens=max_tokens,
            system=system_prompt,
            output_config={"effort": config.EFFORT},
            messages=[{"role": "user", "content": user_content}],
        )
    except anthropic.AuthenticationError:
        print("[cloudstream] Anthropic API key was rejected - check ANTHROPIC_API_KEY.")
        return None
    except anthropic.RateLimitError as exc:
        retry_after = exc.response.headers.get("retry-after", "unknown")
        print(f"[cloudstream] Rate limited by Anthropic API - retry after {retry_after}s.")
        return None
    except anthropic.APIStatusError as exc:
        print(f"[cloudstream] Anthropic API error ({exc.status_code}): {exc.message}")
        return None
    except anthropic.APIConnectionError:
        print("[cloudstream] Could not reach the Anthropic API - check your network connection.")
        return None

    if response.stop_reason == "refusal":
        print("[cloudstream] Model declined to respond to this request.")
        return None

    return next((b.text for b in response.content if b.type == "text"), None)
