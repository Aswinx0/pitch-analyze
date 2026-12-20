from __future__ import annotations

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from . import extractor, validator
from .llm import LLM, LLMError, LLMNotConfigured, default_llm, provider_name
from .pdf_utils import NoTextLayerError, PdfError, extract_pages
from .schemas import AnalysisResponse, Summary

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
CORE = {"revenue", "users", "funding_ask"}

app = FastAPI(
    title="Pitch Deck Analyzer",
    description="Upload a startup pitch deck PDF. An LLM extracts revenue, users and funding ask; "
    "rule-based checks flag inconsistencies.",
    version="1.0.0",
)


def get_llm() -> LLM:
    try:
        return default_llm()
    except LLMNotConfigured as e:
        raise HTTPException(503, str(e))


@app.get("/health")
def health():
    return {"status": "ok", "llm_provider": provider_name()}


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze(file: UploadFile = File(...), llm: LLM = Depends(get_llm)):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 15 MB).")
    return await run_in_threadpool(_run, file.filename or "deck.pdf", data, llm)


def _run(filename: str, data: bytes, llm: LLM) -> AnalysisResponse:
    try:
        pages = extract_pages(data)
    except NoTextLayerError as e:
        raise HTTPException(422, str(e))
    except PdfError as e:
        raise HTTPException(400, str(e))
    try:
        extraction, warnings = extractor.extract(llm, pages)
    except LLMError as e:
        raise HTTPException(502, str(e))

    good = [m for m in extraction.metrics if m.grounded]
    flags = validator.analyze(extraction)
    return AnalysisResponse(
        filename=filename,
        pages=len(pages),
        company=extraction.company,
        summary=Summary(
            revenue=[m for m in good if m.kind == "revenue"],
            users=[m for m in good if m.kind == "users"],
            funding_ask=[m for m in good if m.kind == "funding_ask"],
        ),
        not_disclosed=sorted(k for k in CORE if not validator._numeric(good, k)),
        other_metrics=[m for m in good if m.kind not in CORE],
        flags=flags,
        warnings=warnings,
    )
