"""Synthesize plain-English product launch explanations (deterministic + optional Gemini API)."""

from __future__ import annotations

from newstrader.models import RawItem


def _deterministic_explanation(
    company_name: str,
    product_name: str,
    launch_window: str,
    sources: list[RawItem],
) -> str:
    """Create a concise, factual summary from top discovered sources without external AI."""
    if not sources:
        return f"{company_name} has an upcoming release ({product_name}) expected {launch_window}."

    lead = sources[0]
    snippet = lead.snippet.strip()
    if snippet and len(snippet) > 40:
        # Trim to 1-2 clean sentences
        sentences = [s.strip() for s in snippet.split(". ") if len(s.strip()) > 15]
        summary = ". ".join(sentences[:2]).rstrip(".") + "."
        if len(summary) > 260:
            summary = summary[:257].rsplit(" ", 1)[0] + "..."
        return f"{lead.title}. {summary}"

    if len(sources) > 1:
        return (
            f"{lead.title}. Reported across {len(sources)} sources "
            f"({', '.join(sorted({s.source_name for s in sources})[:3])}) ahead of {launch_window}."
        )
    return f"{lead.title} (Source: {lead.source_name}, window: {launch_window})."


def call_gemini_interaction(
    prompt: str,
    gemini_api_key: str | None,
    response_schema: dict | None = None,
) -> str | None:
    """Invoke Gemini 4 Hydrogen via Interactions API, returning response text or None on fallback."""
    if not gemini_api_key:
        return None
    try:
        from google import genai

        client = genai.Client(api_key=gemini_api_key)
        kwargs: dict = {"model": "gemini-4-hydrogen", "input": prompt}
        if response_schema is not None:
            kwargs["response_format"] = {
                "type": "text",
                "mime_type": "application/json",
                "schema": response_schema,
            }
        interaction = client.interactions.create(**kwargs)
        text = (interaction.output_text or "").strip()
        return text or None
    except Exception:
        return None


def synthesize_explanation(
    ticker: str,
    company_name: str,
    product_name: str,
    launch_window: str,
    sources: list[RawItem],
    gemini_api_key: str | None = None,
) -> str:
    """Return a concise explanation of what is launching and why it may cause an opening pop."""
    if not gemini_api_key or not sources:
        return _deterministic_explanation(company_name, product_name, launch_window, sources)

    bullets = "\n".join(
        f"- [{s.source_name} | {s.platform}] {s.title}: {s.snippet[:220]}"
        for s in sources[:5]
    )
    prompt = (
        f"Summarize in 2 concise sentences what product/platform {company_name} ({ticker}) "
        f"is releasing around {launch_window}, and why it could trigger an initial market pop. "
        f"Stick strictly to facts in the sources below.\n\n{bullets}"
    )
    text = call_gemini_interaction(prompt, gemini_api_key=gemini_api_key)
    if text:
        return text

    return _deterministic_explanation(company_name, product_name, launch_window, sources)
