# Pitch Deck Analyzer

FastAPI service: upload a startup pitch deck PDF -> an LLM extracts **revenue, users and funding ask**
(plus supporting numbers) -> deterministic rules **flag inconsistencies**.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export GOOGLE_API_KEY=your-key   # free key from aistudio.google.com. Windows PowerShell: $env:GOOGLE_API_KEY="your-key"
# (or use Claude instead: ANTHROPIC_API_KEY, optionally LLM_PROVIDER=anthropic)
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs, choose `POST /analyze`, upload `samples/paramedic.pdf`.
Or: `python -m app.cli samples/paramedic.pdf` (no server). Optional: `GEMINI_MODEL` or `ANTHROPIC_MODEL` to pick a model.

## How it works
```
PDF -> text per page (pypdfium2) -> LLM extraction (forced tool call -> JSON schema)
    -> grounding check (quote must exist in the PDF) -> rule engine -> JSON response
```
Design choices:
- **LLM reads, Python judges.** The model only extracts numbers (it is told to report every mention and
  never reconcile). All inconsistency checks are plain, unit-tested Python, so results are explainable.
- **Grounding check.** Each metric carries a verbatim quote. Quotes not found in the deck text are
  dropped and reported in `warnings`, which blocks hallucinated numbers. A wrong page number is auto-corrected.
- **Missing data is a finding, not an error.** If revenue/users/ask are absent (or the ask is "a few
  million") the response says so instead of guessing.
- **Image-only PDFs** return a clear `422` asking for OCR (`ocrmypdf --force-ocr in.pdf out.pdf`).

## Rules (`app/validator.py`)
| Rule | Severity |
|---|---|
| funding ask differs between slides | high |
| ARR vs MRR x 12 mismatch; same-period revenue conflict; same-basis user counts conflict | high |
| investor return multiple differs between slides (e.g. headline vs sensitivity base case) | high |
| use-of-funds percentages != 100% (or amounts != ask) | medium/high |
| stated ARPU vs revenue / users; stated valuation vs ask / equity %; ask not quantified | medium |
| revenue only forecast; core metric not disclosed; opex categories don't sum to total; runway vs ask / burn | low |

Tolerance is 5% (15% ARPU, 25% runway) so rounding like "$1.2M" vs "$1.19M" is not flagged.

## API
`POST /analyze` (multipart `file`) -> `{company, pages, summary{revenue, users, funding_ask}, not_disclosed,
other_metrics, flags[{rule, severity, message, evidence[]}], warnings}`.
Errors: 400 not a PDF / corrupt, 413 too large (15 MB), 422 no text layer, 502 LLM failure, 503 no API key set.
`GET /health`.

## Tests
`pytest -q` — uses a fake LLM, so no key or network needed. Covers each rule, a clean deck (no false
positives), a deck with missing data, hallucinated quotes, wrong pages, and all error codes. The
real `samples/paramedic.pdf` is run through the full API with a canned model response.
`samples/generate_sample_deck.py` builds a synthetic deck with deliberately planted errors.

## Limitations / next steps
- Image-only decks need OCR first; next step is a per-page vision fallback (pypdfium2 can render pages).
- Charts that are pictures are not read. Quote grounding is lenient (punctuation-insensitive) because of OCR noise.
- Rules assume USD; multi-currency decks and richer growth/CAGR checks are not covered.
- The live Anthropic call is thin (`app/llm.py`) and was exercised in tests only through a fake client.
