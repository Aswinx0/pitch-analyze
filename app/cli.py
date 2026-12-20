"""Run the pipeline without the server:  python -m app.cli samples/paramedic.pdf"""
import sys
from pathlib import Path

from . import extractor, validator
from .llm import default_llm
from .pdf_utils import extract_pages


def main(path: str) -> None:
    pages = extract_pages(Path(path).read_bytes())
    extraction, warnings = extractor.extract(default_llm(), pages)
    for w in warnings:
        print("WARN:", w)
    print(extraction.model_dump_json(indent=2))
    for f in validator.analyze(extraction):
        print(f"[{f.severity.upper()}] {f.rule}: {f.message}")


if __name__ == "__main__":
    main(sys.argv[1])
