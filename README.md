# Pitch Deck Analyzer

A FastAPI service that reads a startup pitch deck (PDF), uses an LLM to extract **revenue, users and
the funding ask**, and then runs rule-based checks to **flag inconsistencies** inside the deck.

> Example: a deck says it is raising $2.0M on the cover and $2.5M on the ask slide, or quotes
> "$1.2M ARR" next to "$80K MRR". The analyzer finds the claims, shows where each one appears,
> and reports the conflict.

## Contents
- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API](#api)
- [Consistency rules](#consistency-rules)
- [Sample decks](#sample-decks)
- [Project structure](#project-structure)
- [Tests](#tests)
- [Design decisions](#design-decisions)
- [Limitations and next steps](#limitations-and-next-steps)

## How it works

```
PDF upload
  -> text per page (pypdfium2)                      app/pdf_utils.py
  -> LLM extraction (structured JSON, schema-bound) app/extractor.py, app/llm.py
  -> grounding check (quote must exist in the PDF)  app/extractor.py
  -> rule engine (plain Python)                     app/validator.py
  -> JSON response: metrics, flags, warnings        app/main.py
```

1. **Read.** Text is extracted page by page. Image-only PDFs are rejected with a clear message.
2. **Extract.** The model is asked to report *every* mention of revenue, users, funding ask,
   use of funds, valuation and related numbers, normalised (`$477k` becomes `477000`). It is told
   never to reconcile conflicts and never to guess; anything the deck does not state goes into
   `not_disclosed`.
3. **Ground.** Every metric must carry a short verbatim quote. If the quote cannot be found in the
   deck text, the metric is dropped and a warning is returned. A wrong page number is corrected.
4. **Judge.** Deterministic Python rules compare the grounded metrics and produce flags with
   severity and the evidence (page, slide, quote) behind each one.

## Quick start

Requires Python 3.11 or newer.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set an API key (free Gemini key from https://aistudio.google.com)
export GOOGLE_API_KEY="your-key"     # Windows PowerShell: $env:GOOGLE_API_KEY="your-key"

# 4. Run the server
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/docs>, expand `POST /analyze`, click **Try it out**, choose
`samples/paramedic.pdf` and press **Execute**.

Or call it from the command line:

```bash
curl -F "file=@samples/paramedic.pdf;type=application/pdf" http://127.0.0.1:8000/analyze
```

Or run the pipeline without the server:

```bash
python -m app.cli samples/paramedic.pdf
```

The key is read from the environment only. Never commit it to the repository.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `GOOGLE_API_KEY` (or `GEMINI_API_KEY`) | Use Google Gemini (free tier available) | none |
| `ANTHROPIC_API_KEY` | Use Claude instead (paid) | none |
| `LLM_PROVIDER` | Force `gemini` or `anthropic` when both keys are set | auto (Gemini first) |
| `GEMINI_MODEL` | Gemini model name | `gemini-3.5-flash` |
| `GEMINI_FALLBACKS` | Comma-separated backup models, tried if the main one is overloaded | `gemini-3.5-flash-lite` |
| `ANTHROPIC_MODEL` | Claude model name | `claude-sonnet-5-5` |

Free-tier model availability changes often. If you get a `404 NOT_FOUND` for a model, list the models
your key can use and set `GEMINI_MODEL` to one with `flash` in the name:

```bash
python -c "from google import genai; import os; c=genai.Client(api_key=os.environ['GOOGLE_API_KEY']); [print(m.name) for m in c.models.list() if 'generateContent' in (m.supported_actions or [])]"
```

The Gemini client retries `503` and `429` errors with a short backoff and then falls back to the next
model, because free tiers are frequently overloaded. Note that free-tier prompts may be used by the
provider to improve its models, so do not upload confidential decks with a free key.

## API

### `GET /health`
Returns `{"status": "ok", "llm_provider": "gemini" | "anthropic" | null}`.

### `POST /analyze`
Multipart upload with a single field `file` (PDF, up to 15 MB and 60 pages).

Response shape:

```jsonc
{
  "filename": "paramedic.pdf",
  "pages": 42,
  "company": "Paramedic",
  "summary": {
    "revenue":     [ /* Metric, ... */ ],
    "users":       [ /* Metric, ... */ ],
    "funding_ask": [ /* Metric, ... */ ]
  },
  "not_disclosed": ["users"],          // core items the deck never states
  "other_metrics": [ /* valuation, use of funds, opex, ... */ ],
  "flags": [
    {
      "rule": "investor_return_conflict",
      "severity": "high",              // high | medium | low, sorted most severe first
      "message": "Investor return multiple is 1.95x in one place and 7.4x in another.",
      "evidence": [ /* Metric, ... */ ]
    }
  ],
  "warnings": []                       // e.g. metrics dropped because their quote was not found
}
```

A `Metric` looks like:

```jsonc
{
  "kind": "revenue",                   // revenue | users | funding_ask | equity_offered | valuation | use_of_funds | ...
  "label": "Revenue 2028",
  "value": 477000,                     // normalised; null when the deck gives no number
  "unit": "usd",                       // usd | count | percent | months | multiple
  "basis": "annual",                   // arr | mrr | mau | clients | headline | ...
  "period": "2028",
  "is_forecast": true,
  "slide": "16/28",                    // footer number, when visible
  "page": 21,                          // PDF page
  "quote": "$477k revenue in 2028",
  "grounded": true
}
```

Error codes:

| Code | Meaning |
|---|---|
| 400 | Not a PDF, corrupt, password-protected or too many pages |
| 413 | File larger than 15 MB |
| 422 | PDF has no text layer (image-only slides). Run OCR first |
| 502 | The LLM call failed or returned output that does not match the schema |
| 503 | No API key is configured on the server |

## Consistency rules

Implemented in `app/validator.py`. Only grounded metrics are used.

| Rule | What it checks | Severity |
|---|---|---|
| `funding_ask_conflict` | The ask differs between slides | high |
| `arr_vs_mrr` | ARR does not match MRR x 12 | high |
| `revenue_conflict` | Same period and basis, different revenue | high |
| `users_conflict` | Same user definition and period, different counts | high |
| `investor_return_conflict` | Investor return multiple differs between slides | high |
| `use_of_funds_percent_sum` | Use-of-funds percentages do not total 100% | medium / high |
| `use_of_funds_amount_sum` | Use-of-funds amounts do not match the ask | high |
| `arpu_mismatch` | Stated ARPU disagrees with revenue / users | medium |
| `valuation_vs_equity` | Valuation does not match ask / equity share (pre- or post-money) | medium |
| `funding_ask_not_quantified` | The ask is mentioned but has no amount | medium |
| `revenue_forecast_only` | Every revenue figure is a projection | low |
| `not_disclosed` | Revenue, users or funding ask is absent | low |
| `opex_breakdown_sum` | Opex categories do not add up to yearly totals | low |
| `runway_mismatch` | Ask / burn disagrees with the stated runway | low |

Tolerances: 5% for "same number" (so `$1.2M` vs `$1.19M` is not flagged), 15% for ARPU because
definitions vary, 25% for runway because burn changes after funding, 10% for investor return.

## Sample decks

| File | Purpose |
|---|---|
| `samples/paramedic.pdf` | A real example deck, already OCR'd so it has a text layer. Revenue is forecast-only, users are not disclosed, and it contains genuine inconsistencies |
| `samples/sample_deck.pdf` | Synthetic 8-slide deck with planted errors: two different asks, use of funds adding to 105%, ARR vs MRR mismatch, two MAU figures, wrong ARPU |
| `samples/generate_sample_deck.py` | Regenerates the synthetic deck |

Expected findings on `samples/paramedic.pdf` (given a correct extraction):

```
[HIGH] investor_return_conflict: Investor return multiple is 1.95x in one place and 7.4x in another.
[LOW]  not_disclosed: Users is not disclosed anywhere in the deck.
[LOW]  revenue_forecast_only: All revenue figures are forecasts; no actual or current revenue (ARR/MRR) is stated.
[LOW]  opex_breakdown_sum: Opex categories add up to $597k but yearly opex totals $640k (93% covered).
```

Things that are consistent in that deck (valuation vs equity share, EBITDA and cash roll-forward)
are deliberately *not* flagged. Exact LLM output can vary slightly from run to run.

## Project structure

```
app/
  main.py        FastAPI app: /health and /analyze, error mapping
  pdf_utils.py   PDF text extraction, validation, no-text-layer detection
  extractor.py   Extraction prompt, schema validation, grounding check
  llm.py         Gemini and Anthropic clients behind one interface, retries, provider choice
  validator.py   Consistency rules (pure Python)
  schemas.py     Pydantic models: Metric, DeckExtraction, Flag, AnalysisResponse
  cli.py         Run the pipeline from the command line
samples/         Example decks and the generator for the synthetic one
tests/           pytest suite (uses a fake LLM, no key or network needed)
```

## Tests

```bash
pytest -q
```

The suite uses a fake LLM, so it needs no API key and no network. It covers:

- every rule firing on the planted errors in the synthetic deck;
- the real `paramedic.pdf` run through the full API with a canned model response, checking every
  quote is grounded in the real PDF text and that consistent numbers do not produce flags;
- a clean deck producing no flags, and a deck with missing data (Uber-style) producing "not disclosed" flags;
- hallucinated quotes being dropped, wrong page numbers corrected;
- each error code (non-PDF, image-only PDF, LLM failure, malformed model output, missing key);
- provider selection and Gemini retry / fallback behaviour.

The tests verify the pipeline and rules. Extraction quality on a given deck still depends on the
live model, so run the sample decks once with a real key before relying on the output.

## Design decisions

- **The LLM reads, Python judges.** The model only extracts numbers. Every inconsistency check is
  plain, unit-tested code, so each flag is explainable and reproducible.
- **Grounding check.** Quotes must exist in the deck text (compared ignoring case and punctuation, so
  OCR noise does not cause false rejections). This blocks hallucinated numbers.
- **Missing data is a finding, not an error.** Many real decks omit revenue or user counts, or give a
  vague ask ("raise a few million"). The service reports that instead of inventing values.
- **Two providers behind one interface.** Only `app/llm.py` talks to a model, so providers can be
  swapped without touching the rest of the code or the tests.
- **Fail clearly.** Image-only PDFs, oversized files, bad model output and missing keys each return a
  specific status code and message.

## Limitations and next steps

- Image-only decks need OCR first (for example `ocrmypdf --force-ocr in.pdf out.pdf`). A per-page
  vision fallback is the natural next step; `pypdfium2` can already render pages to images.
- Numbers that appear only inside chart images are not read.
- Slides converted by OCR can produce scrambled tables (labels and values separated). The prompt tells the
  model to rebuild them, but extraction on such decks is less reliable than on clean text.
- Rules assume USD and do not check growth rates or CAGR against underlying figures.
- Live model calls (Gemini and Claude) are covered in tests only through a fake client. Check results
  on a real deck after changing the model or the prompt.