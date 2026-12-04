"""Thin wrapper over the optional Anthropic SDK."""

MODEL = "claude-opus-5-5"


def make_client():
    """Return an Anthropic client, or raise RuntimeError with a clear reason."""
    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError("install the optional dependency: pip install anthropic") from exc
    return anthropic.Anthropic()


def create_message(client, **kwargs):
    """Messages call with server-side refusal fallbacks enabled."""
    return client.beta.messages.create(
        model=MODEL,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        **kwargs,
    )
