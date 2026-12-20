"""Canned 'LLM outputs' standing in for the model, with quotes copied from the real decks."""
from __future__ import annotations


def m(kind, label, value, page, quote, unit="usd", **kw):
    d = dict(kind=kind, label=label, value=value, unit=unit, page=page, quote=quote)
    d.update(kw)
    return d


# samples/sample_deck.pdf (synthetic, planted errors)
SYNTHETIC = {
    "company": "Loopa",
    "metrics": [
        m("funding_ask", "Seed round", 2_000_000, 1, "raising $2.0M"),
        m("funding_ask", "Seed round", 2_500_000, 8, "raising $2.5M seed round"),
        m("revenue", "ARR", 1_200_000, 4, "ARR): $1.2M", basis="arr", period="Nov 2026"),
        m("revenue", "MRR", 80_000, 6, "Current MRR: $80K", basis="mrr", period="Nov 2026"),
        m("users", "MAU", 24_000, 4, "24,000 monthly active users", unit="count", basis="mau", period="Nov 2026"),
        m("users", "MAU", 18_500, 7, "18,500 monthly active users", unit="count", basis="mau", period="Nov 2026"),
        m("arpu", "ARPU", 9, 5, "ARPU $9/month", basis="monthly"),
        m("use_of_funds", "Engineering", 50, 8, "Engineering and product - 50%", unit="percent"),
        m("use_of_funds", "Sales", 35, 8, "Sales and marketing - 35%", unit="percent"),
        m("use_of_funds", "Ops", 20, 8, "Operations and G&A - 20%", unit="percent"),
        m("burn", "Monthly burn", 140_000, 6, "Monthly burn: $140K"),
        m("runway_months", "Runway", 18, 8, "Target runway: 18 months", unit="months"),
    ],
}

# samples/paramedic.pdf (real deck, OCR'd; image-only original)
PARAMEDIC = {
    "company": "Paramedic",
    "not_disclosed": ["users"],
    "metrics": [
        m("revenue", "Revenue 2026", 31_000, 21, "$31k", period="2026", basis="annual", is_forecast=True),
        m("revenue", "Revenue 2027", 203_000, 22, "$203k", period="2027", basis="annual", is_forecast=True),
        m("revenue", "Revenue 2028", 477_000, 21, "$477k revenue in 2028", period="2028", basis="annual", is_forecast=True),
        m("funding_ask", "Seed round", 180_000, 24, "Raising $180k"),
        m("equity_offered", "Investor share", 26, 25, "Equity - for 26%", unit="percent"),
        m("valuation", "Valuation today", 679_000, 25, "Valued at $679k"),
        m("investor_return", "Investor return", 1.95, 26, "25% a year, 1.95", unit="multiple", basis="headline"),
        m("investor_return", "Base-case return", 7.4, 39, "7.4x", unit="multiple", basis="sensitivity_base"),
        m("opex", "Opex 2026", 161_000, 21, "$161k", period="2026", basis="total"),
        m("opex", "Opex 2027", 185_000, 22, "$185k", period="2027", basis="total"),
        m("opex", "Opex 2028", 294_000, 22, "$294k", period="2028", basis="total"),
        m("opex", "Contractors", 245_000, 33, "$245k", basis="category"),
        m("opex", "Founder draw", 164_000, 34, "$164k", basis="category"),
        m("opex", "Demand generation", 96_000, 34, "$96k", basis="category"),
        m("opex", "Cloud tools", 60_000, 34, "$60k", basis="category"),
        m("opex", "Legal and accounting", 32_000, 34, "$32k", basis="category"),
    ],
}
