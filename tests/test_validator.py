from app.schemas import DeckExtraction
from app.validator import analyze
from tests.fixtures import PARAMEDIC, SYNTHETIC, m


def flags(payload):
    return {f.rule: f for f in analyze(DeckExtraction.model_validate(payload))}


def test_synthetic_planted_errors_all_found():
    f = flags(SYNTHETIC)
    assert {"funding_ask_conflict", "use_of_funds_percent_sum", "arr_vs_mrr", "users_conflict",
            "arpu_mismatch"} <= set(f)
    assert "105%" in f["use_of_funds_percent_sum"].message
    assert f["funding_ask_conflict"].severity == "high"
    assert "not_disclosed" not in f          # revenue, users and ask are all present


def test_paramedic_real_findings_and_no_false_positives():
    f = flags(PARAMEDIC)
    assert "investor_return_conflict" in f and f["investor_return_conflict"].severity == "high"
    assert "opex_breakdown_sum" in f
    assert "revenue_forecast_only" in f
    assert f["not_disclosed"].message.startswith("Users")
    # these are internally consistent in the deck, so must NOT fire
    for ok in ("valuation_vs_equity", "funding_ask_conflict", "revenue_conflict", "use_of_funds_percent_sum"):
        assert ok not in f


def test_clean_deck_has_no_flags():
    clean = {"metrics": [
        m("revenue", "ARR", 1_200_000, 1, "ARR $1.2M", basis="arr", period="2026"),
        m("revenue", "MRR", 100_000, 2, "MRR $100K", basis="mrr", period="2026"),
        m("users", "MAU", 10_000, 1, "10,000 MAU", unit="count", basis="mau", period="2026"),
        m("funding_ask", "Seed", 1_000_000, 3, "raising $1M"),
        m("funding_ask", "Seed", 1_020_000, 4, "ask of $1.02M"),   # within tolerance
    ]}
    assert flags(clean) == {}


def test_uber_like_deck_missing_data():
    uber = {"metrics": [m("funding_ask", "Raise", None, 25, "Raise a few million")]}
    f = flags(uber)
    assert f["funding_ask_not_quantified"].severity == "medium"
    names = [x.message for x in analyze(DeckExtraction.model_validate(uber)) if x.rule == "not_disclosed"]
    assert any(n.startswith("Revenue") for n in names) and any(n.startswith("Users") for n in names)


def test_ungrounded_metrics_are_ignored():
    p = {"metrics": [
        m("funding_ask", "A", 1_000_000, 1, "x"),
        m("funding_ask", "B", 9_000_000, 2, "y", grounded=False),
    ]}
    assert "funding_ask_conflict" not in flags(p)


def test_valuation_mismatch_flagged():
    p = {"metrics": [
        m("funding_ask", "Seed", 180_000, 1, "180k"),
        m("equity_offered", "Share", 26, 1, "26%", unit="percent"),
        m("valuation", "Val", 2_000_000, 1, "2M"),
    ]}
    assert "valuation_vs_equity" in flags(p)
