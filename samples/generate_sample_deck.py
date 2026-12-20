"""Generate a fictional 8-slide pitch deck with deliberately planted inconsistencies.

Planted issues (for testing the analyzer):
  1. Funding ask: $2.0M on the cover vs $2.5M on the ask slide.
  2. Use of funds: percentages add up to 105%.
  3. Revenue: "$1.2M ARR" vs "$80K MRR" (x12 = $960K).
  4. Users: "24,000 MAU" vs "18,500 monthly active users" for the same period.
  5. ARPU: stated $9/month, but implied ARR/MAU is ~ $4.17/month.
"""
import sys
from pathlib import Path

from reportlab.lib.pagesizes import landscape, A4
from reportlab.pdfgen import canvas

SLIDES = [
    ("Loopa - Cover", [
        "Loopa: AI-powered reordering for independent grocers",
        "Seed round - raising $2.0M",
        "Founders: A. Rao (CEO), M. Silva (CTO)",
    ]),
    ("Problem", [
        "Independent grocers lose ~8% of revenue to stock-outs and spoilage.",
        "Reordering is done manually via spreadsheets and phone calls.",
    ]),
    ("Solution", [
        "Loopa predicts demand per SKU and auto-drafts supplier orders.",
        "Integrates with 12 POS systems in under a day.",
    ]),
    ("Traction", [
        "Annual recurring revenue (ARR): $1.2M as of Nov 2026",
        "24,000 monthly active users (MAU) as of Nov 2026",
        "310 paying stores across 4 states",
        "Net revenue retention: 112%",
    ]),
    ("Business model", [
        "Subscription: $9 per user per month (ARPU $9/month)",
        "Average contract: 12 months, billed monthly",
    ]),
    ("Financials", [
        "Current MRR: $80K (Nov 2026)",
        "Gross margin: 71%",
        "Monthly burn: $140K",
    ]),
    ("Product usage", [
        "18,500 monthly active users in Nov 2026",
        "Average session: 6 minutes, 4.2 sessions per week",
    ]),
    ("The Ask", [
        "We are raising $2.5M seed round",
        "Use of funds:",
        "  Engineering and product - 50%",
        "  Sales and marketing - 35%",
        "  Operations and G&A - 20%",
        "Target runway: 18 months",
    ]),
]


def build(path: Path) -> None:
    w, h = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(w, h))
    c.setTitle("Loopa pitch deck (fictional sample)")
    for i, (title, lines) in enumerate(SLIDES, 1):
        c.setFont("Helvetica-Bold", 28)
        c.drawString(60, h - 80, title)
        c.setFont("Helvetica", 18)
        y = h - 150
        for line in lines:
            c.drawString(70, y, line)
            y -= 34
        c.setFont("Helvetica", 10)
        c.drawString(w - 90, 30, f"{i} / {len(SLIDES)}")
        c.showPage()
    c.save()


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("sample_deck.pdf")
    build(out)
    print(f"wrote {out}")
