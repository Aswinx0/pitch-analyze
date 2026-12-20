from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Kind = Literal[
    "revenue", "users", "funding_ask", "equity_offered", "valuation", "use_of_funds",
    "arpu", "burn", "runway_months", "investor_return", "opex", "other",
]
Unit = Literal["usd", "count", "percent", "months", "multiple"]


class Metric(BaseModel):
    """One numeric claim from the deck, normalised to base units."""

    kind: Kind
    label: str = Field(description="Short label, e.g. 'ARR', 'Seed round', 'Engineering'")
    value: Optional[float] = Field(
        default=None,
        description="Normalised number ($477k -> 477000, 26% -> 26, 1.95x -> 1.95). "
        "null if the deck gives no number (e.g. 'raise a few million').",
    )
    unit: Unit = "usd"
    basis: Optional[str] = Field(
        default=None,
        description="revenue: arr|mrr|annual. users: mau|dau|paying|total|clients. "
        "arpu: monthly|annual. opex: total|category. investor_return: headline|sensitivity_base. "
        "Otherwise null.",
    )
    period: Optional[str] = Field(default=None, description="Year or date the number refers to, e.g. '2028', 'Nov 2026'")
    is_forecast: bool = Field(default=False, description="True for projections/targets, false for actuals")
    slide: Optional[str] = Field(default=None, description="Slide number from the page footer, e.g. '16/28'")
    page: int = Field(description="PDF page number from the '=== PDF PAGE n ===' marker")
    quote: str = Field(description="Short verbatim snippet (<= 15 words) containing the number")
    grounded: bool = Field(default=True, description="Set by the server, not the model")


class DeckExtraction(BaseModel):
    company: Optional[str] = None
    metrics: list[Metric] = Field(default_factory=list)
    not_disclosed: list[str] = Field(
        default_factory=list,
        description="Core items the deck never states, from: revenue, users, funding_ask",
    )


class Flag(BaseModel):
    rule: str
    severity: Literal["high", "medium", "low"]
    message: str
    evidence: list[Metric] = Field(default_factory=list)


class Summary(BaseModel):
    revenue: list[Metric]
    users: list[Metric]
    funding_ask: list[Metric]


class AnalysisResponse(BaseModel):
    filename: str
    pages: int
    company: Optional[str]
    summary: Summary
    not_disclosed: list[str]
    other_metrics: list[Metric]
    flags: list[Flag]
    warnings: list[str]
