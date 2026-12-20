"""Workstream A command-line pipeline."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from typing import Any

from calculations.formula_engine import FormulaEngine
from extraction.b_compat import apply_b_contract
from extraction.conflict_detector import detect_conflicts
from extraction.field_extractor import FieldExtractor
from extraction.local_extractor import extract_known_fields
from ingestion.ingestor import DocumentIngestor
from ingestion.pdf_parser import AnchorParser, NSEParser, RHPParser
from store.schemas import ExceptionRecord, ExtractionStore
from store.store import load, save


def _exception_id(store: ExtractionStore) -> str:
    numbers = []
    for item in store.exceptions:
        try:
            numbers.append(int(item.exception_id.removeprefix("EX-")))
        except (TypeError, ValueError):
            continue
    return f"EX-{max(numbers, default=0) + 1:03d}"


def _add_parse_exception(store: ExtractionStore, file_name: str, error: Exception) -> None:
    store.exceptions.append(ExceptionRecord(
        exception_id=_exception_id(store),
        type="MISSING",
        field_id=None,
        detail=f"Parsing failed for {file_name}: {type(error).__name__}: {error}",
        severity="WARNING",
    ))


def _clear_calculated_field_placeholders(store: ExtractionStore) -> None:
    """Do not leave MISSING extraction errors for values computed by A-5."""
    aliases = {
        "market_cap_lower": "market_cap_lower",
        "market_cap_upper": "market_cap_upper",
        "enterprise_value_reported": "enterprise_value",
        "pe_lower_reported": "pe_lower",
        "pe_upper_reported": "pe_upper",
        "ev_ebitda_reported": "ev_ebitda",
        "price_to_book_reported": "price_to_book",
        "ev_sales_reported": "ev_sales",
        "free_float_pct": "free_float_pct",
    }
    resolved = {
        field_id for field_id, metric_id in aliases.items()
        if metric_id in store.calculated_metrics
        and store.calculated_metrics[metric_id].result is not None
    }
    for field_id in resolved:
        field = store.extracted_fields.get(field_id)
        if field is not None and field.value is None and field.confidence < 0.60:
            del store.extracted_fields[field_id]
    store.exceptions = [
        item for item in store.exceptions
        if not (item.type == "MISSING" and item.field_id in resolved)
    ]


def _select_pages(pages: dict[int, Any], numbers: set[int]) -> dict[int, Any]:
    return {number: pages[number] for number in sorted(numbers) if number in pages}


def _group_sources(
    all_pdf_text: dict[str, dict[int, str]],
    rhp_pages: dict[int, Any],
    nse_pages: dict[int, Any],
    post_pages: dict[int, Any],
    anchor_pages: dict[int, Any],
    rating_pages: dict[int, Any],
) -> dict[int, dict[str, dict[int, Any]]]:
    rhp_name = next((name for name in all_pdf_text if "rhp" in name.casefold()), None)
    nse_name = next((name for name in all_pdf_text if "issue information" in name.casefold()), None)
    post_name = next((name for name in all_pdf_text if "postanchor" in name.casefold()), None)
    anchor_name = next((name for name in all_pdf_text if "anchor intimation" in name.casefold()), None)
    rating_name = next((name for name in all_pdf_text if "rating rationale" in name.casefold()), None)
    result: dict[int, dict[str, dict[int, Any]]] = {group: {} for group in (*range(1, 8), 9, 10)}

    if rhp_name:
        source_text = all_pdf_text[rhp_name]
        # Keep parser-produced tables when present and supplement the two
        # reconciliation pages needed to derive net debt and net worth.
        rhp_full: dict[int, Any] = {
            number: {"text": text, "tables": []} for number, text in source_text.items()
        }
        for number, value in rhp_pages.items():
            rhp_full[number] = value
        group_ranges = {
            1: set(range(1, 6)),
            2: set(range(94, 106)) | {149, 150, 432, 433},
            3: {111, 432, 433} | set(range(143, 161)),
            4: set(range(146, 161)),
            5: set(range(26, 89)),
            6: set(range(305, 326)),
            9: set(range(40, 61)),
            10: set(range(70, 91)),
        }
        for group_id, page_numbers in group_ranges.items():
            result[group_id][rhp_name] = _select_pages(rhp_full, page_numbers)

    if nse_name:
        for group_id in (1, 3):
            result[group_id][nse_name] = _select_pages(nse_pages, set(range(1, min(3, len(nse_pages)) + 1)))
    if post_name:
        for group_id in (1, 3):
            result[group_id][post_name] = _select_pages(post_pages, set(range(1, min(2, len(post_pages)) + 1)))
    if anchor_name:
        result[1][anchor_name] = _select_pages(anchor_pages, {1})
    if rating_name:
        result[7][rating_name] = rating_pages
    return result


def run_pipeline(
    ipo_dirs: list[str | Path],
    output_path: str | Path = "store/extraction_store.json",
    ipo_id: str = "tonbo-imaging-india-limited",
    model: str = "gemini-3.8-flash",
    run_llm: bool = True,
    fallback_model: str = "gemini-4-carbon",
) -> ExtractionStore:
    store = ExtractionStore(
        ipo_id=ipo_id,
        version=1,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    ingestor = DocumentIngestor(store)
    for directory in ipo_dirs:
        ingestor.ingest_directory(directory, recursive=False)

    all_pdf_text = {
        Path(file_path).name: pages
        for file_path, pages in ingestor.pdf_pages.items()
    }
    def file_path(*terms: str) -> Path | None:
        name = next((name for name in all_pdf_text if all(term.casefold() in name.casefold() for term in terms)), None)
        if name is None:
            return None
        return Path(next(doc.file_path for doc in store.documents if doc.filename == name))

    rhp_path = file_path("rhp")
    anchor_path = file_path("anchor intimation")
    nse_path = file_path("issue information")
    post_path = file_path("postanchor")
    rating_path = file_path("rating rationale")
    rhp_pages: dict[int, Any] = {}
    nse_pages: dict[int, Any] = {}
    post_pages: dict[int, Any] = {}
    anchor_pages: dict[int, Any] = {}
    rating_pages: dict[int, Any] = {}

    for path, parser, destination in (
        (rhp_path, RHPParser(), "rhp"),
        (nse_path, NSEParser(), "nse"),
        (post_path, NSEParser(), "post"),
        (anchor_path, AnchorParser(), "anchor"),
        (rating_path, NSEParser(), "rating"),
    ):
        if path is None:
            continue
        try:
            parsed = parser.parse(path)
            if destination == "rhp":
                rhp_pages = parsed
            elif destination == "nse":
                nse_pages = parsed
            elif destination == "post":
                post_pages = parsed
            elif destination == "anchor":
                anchor_pages = parsed
            else:
                rating_pages = parsed
        except Exception as exc:
            _add_parse_exception(store, path.name, exc)

    anchor_records = AnchorParser().parse(anchor_path) if anchor_path is not None else []
    store.anchor_records = anchor_records
    extract_known_fields(store, all_pdf_text, anchor_records)

    if run_llm:
        group_sources = _group_sources(all_pdf_text, rhp_pages, nse_pages, post_pages, anchor_pages, rating_pages)
        FieldExtractor(store, model=model, fallback_model=fallback_model).extract_all(group_sources)

    FormulaEngine(store).from_fields()
    _clear_calculated_field_placeholders(store)
    apply_b_contract(store)
    detect_conflicts(store)
    save(store, output_path)
    print(
        f"{len(store.extracted_fields)} fields extracted | "
        f"{len(store.calculated_metrics)} calcs | "
        f"{len(store.exceptions)} exceptions | version {store.version}"
    )
    return store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest and extract IPO data for Workstream A")
    parser.add_argument("--ipo-dir", action="append", type=Path, help="Input directory; repeat for additional A-stream input folders")
    parser.add_argument("--output", type=Path, default=Path("store/extraction_store.json"))
    parser.add_argument("--ipo-id", default="tonbo-imaging-india-limited")
    parser.add_argument("--model", default="gemini-3.8-flash")
    parser.add_argument("--fallback-model", default="gemini-4-carbon")
    parser.add_argument("--no-llm", action="store_true", help="Use deterministic extraction only")
    parser.add_argument("--mock", action="store_true", help="Copy the checked-in Workstream A mock fixture")
    parser.add_argument("--mock-input", type=Path, default=Path("store/mock_store.json"))
    args = parser.parse_args(argv)

    try:
        if args.mock:
            fixture = load(args.mock_input)
            save(fixture, args.output)
            print(
                f"{len(fixture.extracted_fields)} fields extracted | "
                f"{len(fixture.calculated_metrics)} calcs | "
                f"{len(fixture.exceptions)} exceptions | version {fixture.version}"
            )
            return 0
        if not args.ipo_dir:
            parser.error("--ipo-dir is required unless --mock is set")
        run_pipeline(
            args.ipo_dir,
            args.output,
            args.ipo_id,
            model=args.model,
            run_llm=not args.no_llm,
            fallback_model=args.fallback_model,
        )
        return 0
    except Exception as exc:
        print(f"Workstream A pipeline failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
