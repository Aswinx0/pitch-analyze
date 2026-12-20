from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app, get_llm
from samples.generate_sample_deck import build
from tests.fakes import FakeLLM
from tests.fixtures import PARAMEDIC, SYNTHETIC

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset():
    yield
    app.dependency_overrides.clear()


def use(llm):
    app.dependency_overrides[get_llm] = lambda: llm
    return llm


def post(data, name="deck.pdf", ctype="application/pdf"):
    return client.post("/analyze", files={"file": (name, data, ctype)})


@pytest.fixture(scope="session")
def synthetic_pdf(tmp_path_factory):
    p = tmp_path_factory.mktemp("d") / "sample.pdf"
    build(p)
    return p.read_bytes()


def test_health():
    assert client.get("/health").status_code == 200


def test_synthetic_end_to_end(synthetic_pdf):
    llm = use(FakeLLM(SYNTHETIC))
    r = post(synthetic_pdf)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["company"] == "Loopa" and body["pages"] == 8
    rules = {f["rule"] for f in body["flags"]}
    assert {"funding_ask_conflict", "arr_vs_mrr", "users_conflict", "use_of_funds_percent_sum"} <= rules
    assert body["flags"][0]["severity"] == "high"          # sorted most severe first
    assert len(body["summary"]["funding_ask"]) == 2 and body["warnings"] == []
    assert "=== PDF PAGE 1 ===" in llm.calls[0]["user"]    # page markers reach the model


def test_paramedic_real_deck_end_to_end():
    use(FakeLLM(PARAMEDIC))
    r = post((ROOT / "samples" / "paramedic.pdf").read_bytes())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["warnings"] == []                            # every quote grounded in the real PDF text
    assert body["not_disclosed"] == ["users"]
    rules = {f["rule"] for f in body["flags"]}
    assert "investor_return_conflict" in rules and "opex_breakdown_sum" in rules


def test_hallucinated_quote_is_dropped_with_warning(synthetic_pdf):
    bad = {"metrics": [dict(SYNTHETIC["metrics"][2], quote="ARR of $9.9M", value=9_900_000)]}
    use(FakeLLM(bad))
    body = post(synthetic_pdf).json()
    assert body["summary"]["revenue"] == []
    assert any("ungrounded" in w.lower() for w in body["warnings"])
    assert "revenue" in body["not_disclosed"]


def test_wrong_page_number_is_corrected(synthetic_pdf):
    moved = {"metrics": [dict(SYNTHETIC["metrics"][2], page=2)]}
    use(FakeLLM(moved))
    body = post(synthetic_pdf).json()
    assert body["summary"]["revenue"][0]["page"] == 4


def test_not_a_pdf():
    use(FakeLLM(SYNTHETIC))
    assert post(b"hello", "x.txt", "text/plain").status_code == 400


def test_image_only_pdf_gives_clear_422(tmp_path):
    p = tmp_path / "blank.pdf"
    c = canvas.Canvas(str(p)); c.rect(10, 10, 100, 100, fill=1); c.showPage(); c.save()
    use(FakeLLM(SYNTHETIC))
    r = post(p.read_bytes())
    assert r.status_code == 422 and "ocr" in r.json()["detail"].lower()


def test_llm_failure_is_502(synthetic_pdf):
    use(FakeLLM(error="boom"))
    assert post(synthetic_pdf).status_code == 502


def test_malformed_llm_output_is_502(synthetic_pdf):
    use(FakeLLM({"metrics": [{"kind": "revenue"}]}))
    assert post(synthetic_pdf).status_code == 502


def test_missing_api_key_is_503(monkeypatch, synthetic_pdf):
    for k in ("ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    assert post(synthetic_pdf).status_code == 503


def test_provider_selection(monkeypatch):
    from app.llm import provider_name
    for k in ("ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    assert provider_name() is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert provider_name() == "anthropic"
    monkeypatch.setenv("GOOGLE_API_KEY", "y")
    assert provider_name() == "gemini"
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    assert provider_name() == "anthropic"
