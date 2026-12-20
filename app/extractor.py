from __future__ import annotations

import re

from pydantic import ValidationError

from .llm import LLM, LLMError
from .pdf_utils import format_for_llm
from .schemas import DeckExtraction

MAX_CHARS = 150_000

SYSTEM_PROMPT = """You extract financial claims from the text of a startup pitch deck.
The text may be OCR output: numbers can be garbled (e.g. '2826' for 2026, '8.6*' for 8.6x,
'82/83/84' for '02/03/04'), and tables are often split into a list of labels followed by a list
of values. Rebuild tables carefully by matching labels to values in order.

Extract every mention of:
- revenue (annual forecast/actual, ARR, MRR; set period, basis and is_forecast),
- users / customers / clients (set basis: mau, dau, paying, total, clients),
- funding_ask (amount being raised), equity_offered (percent), valuation,
- use_of_funds (each line item, in percent or usd),
- arpu, burn, runway_months,
- investor_return multiples (basis 'headline' for the stated return, 'sensitivity_base' for the
  base-case cell of a sensitivity grid: 0% growth column, row closest to the deck's stated gross margin),
- opex (basis 'total' for yearly totals, 'category' for each line of a category breakdown).

Rules:
1. Report every mention, even if it conflicts with another. NEVER reconcile or pick a winner.
2. NEVER estimate or invent a number. If a core item (revenue, users, funding_ask) is not stated
   anywhere, list it in not_disclosed. If the ask has no number ('raise a few million'), emit a
   funding_ask metric with value null and quote the text.
3. Normalise: $477k -> 477000, $1.2M -> 1200000, $4.2B -> 4200000000, 26% -> 26 (unit percent), 1.95x -> 1.95 (unit multiple).
4. 'quote' must be copied verbatim from the page text, at most 15 words, and must contain the number.
5. 'page' is the PDF page from the '=== PDF PAGE n ===' marker. 'slide' is the footer number if visible (e.g. '16/28').
6. Do not extract every cell of large sensitivity grids; only the base-case cell. Skip market-size and competitor data.
7. Mark projections, targets and best-case scenarios with is_forecast=true."""


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _ground(extraction: DeckExtraction, pages: list[str]) -> list[str]:
    """Verify every quote exists in the deck text; fix wrong page numbers; mark the rest ungrounded."""
    norm_pages = [_norm(p) for p in pages]
    warnings: list[str] = []
    for m in extraction.metrics:
        q = _norm(m.quote)
        if not q:
            m.grounded = False
        elif 1 <= m.page <= len(pages) and q in norm_pages[m.page - 1]:
            m.grounded = True
        else:
            hit = next((i + 1 for i, t in enumerate(norm_pages) if q in t), None)
            if hit:
                m.page, m.grounded = hit, True
            else:
                m.grounded = False
        if not m.grounded:
            warnings.append(
                f"Ignored ungrounded metric '{m.label}' ({m.value}): quote not found in deck text: {m.quote!r}"
            )
    return warnings


def extract(llm: LLM, pages: list[str]) -> tuple[DeckExtraction, list[str]]:
    text = format_for_llm(pages)
    warnings: list[str] = []
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS]
        warnings.append(f"Deck text truncated to {MAX_CHARS} characters.")
    raw = llm.structured(
        system=SYSTEM_PROMPT,
        user=text,
        tool_name="record_deck_metrics",
        tool_description="Record every financial metric found in the pitch deck.",
        schema=DeckExtraction.model_json_schema(),
    )
    try:
        extraction = DeckExtraction.model_validate(raw)
    except ValidationError as e:
        raise LLMError(f"Model output did not match the schema: {e.errors()[:3]}") from e
    warnings += _ground(extraction, pages)
    return extraction, warnings
