"""Targeted parsers for the Tonbo public filing documents."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from store.schemas import AnchorRecord


ParsedPage = dict[str, Any]
PageMap = dict[int, ParsedPage]


def _normalise_cell(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _rows_as_dicts(rows: list[list[Any]] | None) -> list[dict[str, str]]:
    if not rows:
        return []
    cleaned = [[_normalise_cell(cell) for cell in row] for row in rows]
    cleaned = [row for row in cleaned if any(row)]
    if not cleaned:
        return []
    headers = cleaned[0]
    if len(headers) < 2:
        return []
    output: list[dict[str, str]] = []
    for row in cleaned[1:]:
        if len(row) < 2:
            continue
        output.append({
            (headers[index] or f"column_{index + 1}"): (row[index] if index < len(row) else "")
            for index in range(len(headers))
        })
    return output


def _read_pdf(path: str | Path, page_numbers: set[int] | None = None, extract_tables: bool = False) -> PageMap:
    path = Path(path)
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("PDF parsing requires PyMuPDF; install requirements.txt") from exc

    page_text: dict[int, str] = {}
    with fitz.open(path) as pdf:
        for page_number, page in enumerate(pdf, start=1):
            if page_numbers is None or page_number in page_numbers:
                page_text[page_number] = page.get_text("text").strip()

    table_map: dict[int, list[dict[str, str]]] = {}
    if extract_tables and page_text:
        try:
            import pdfplumber
        except ImportError as exc:
            raise RuntimeError("Table parsing requires pdfplumber; install requirements.txt") from exc
        with pdfplumber.open(path) as pdf:
            for page_number in page_text:
                page = pdf.pages[page_number - 1]
                found: list[dict[str, str]] = []
                for table in page.extract_tables() or []:
                    found.extend(_rows_as_dicts(table))
                table_map[page_number] = found

    return {
        number: {"text": text, "tables": table_map.get(number, [])}
        for number, text in page_text.items()
    }


def _range_pages(*ranges: tuple[int, int]) -> set[int]:
    return {number for start, end in ranges for number in range(start, end + 1)}


class RHPParser:
    """Extract text from required RHP sections and tables from numeric sections."""

    # The prospectus has five unnumbered front-matter pages before its printed
    # page 1; translate the brief's printed page references to PDF page numbers.
    FINANCIAL_PAGES = (94, 105)
    VALUATION_PAGES = (143, 160)
    PROMOTER_PAGES = (305, 325)

    @staticmethod
    def _heading_pages(text_pages: dict[int, str], patterns: tuple[str, ...]) -> set[int]:
        result: set[int] = set()
        for number, text in text_pages.items():
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if any(re.search(pattern, line, flags=re.IGNORECASE) for line in lines for pattern in patterns):
                result.add(number)
                if number > 1:
                    result.add(number - 1)
                result.add(number + 1)
        return result

    def parse(self, file_path: str | Path) -> PageMap:
        # The requested fixed sections are explicit; keyword hits locate the
        # variable-length risk and objects sections without sending the whole RHP
        # to an LLM.
        try:
            import fitz
        except ImportError as exc:
            raise RuntimeError("RHP parsing requires PyMuPDF; install requirements.txt") from exc
        full_text: dict[int, str] = {}
        with fitz.open(file_path) as pdf:
            for number, page in enumerate(pdf, start=1):
                full_text[number] = page.get_text("text").strip()
        selected = set(range(1, 6))
        selected |= _range_pages(self.FINANCIAL_PAGES, self.VALUATION_PAGES, self.PROMOTER_PAGES)
        risk_start = next((
            number for number, text in full_text.items()
            if number > 15 and any(re.fullmatch(r"(?:SECTION\s+II\s*[–-]\s*)?RISK FACTORS", line.strip(), re.I) for line in text.splitlines())
        ), None)
        if risk_start is not None:
            risk_end = next((
                number for number, text in full_text.items()
                if number > risk_start and re.search(r"SECTION\s+III\s*[–-]\s*INTRODUCTION", text, re.I)
            ), len(full_text) + 1)
            selected.update(range(risk_start, risk_end))
        selected |= self._heading_pages(full_text, (
            r"^risk factors$", r"^objects of the offer$", r"^objects of the issue$",
        ))
        selected = {page for page in selected if 1 <= page <= len(full_text)}
        table_pages = _range_pages(self.FINANCIAL_PAGES, self.VALUATION_PAGES)
        parsed = _read_pdf(file_path, selected, extract_tables=False)
        # Add pdfplumber tables only to the financial and valuation ranges.
        table_data = _read_pdf(file_path, table_pages, extract_tables=True)
        for number, record in parsed.items():
            if number in table_data:
                record["tables"] = table_data[number]["tables"]
        return parsed


class AnchorParser:
    """Parse anchor allocation rows into contract-shaped AnchorRecord values."""

    CATEGORY_PATTERNS = (
        ("Mutual Fund", re.compile(r"mutual\s+fund|\bMF\b|scheme", re.I)),
        ("Insurance", re.compile(r"insurance|life\s+insurer|general\s+insurer", re.I)),
        ("AIF", re.compile(r"\bAIF\b|alternative\s+investment", re.I)),
        ("FPI", re.compile(r"\bFPI\b|foreign\s+portfolio|foreign\s+institution", re.I)),
    )
    DOMESTIC_FUND_NAMES = (
        "SBI ", "ICICI PRUDENTIAL", "HDFC MUTUAL FUND", "KOTAK ", "NIPPON LIFE INDIA",
        "ADITYA BIRLA", "AXIS MUTUAL FUND", "ALTIVA ", "MIRAE ASSET", "HELIOS ",
        "TITANIUM ", "CANARA ROBECO",
    )
    FOREIGN_INSTITUTION_NAMES = (
        "ARANDA INVESTMENTS", "GOLDMAN SACHS", "WHITEOAK CAPITAL EQUITY TRUST",
        "ASHOKA INDIA EQUITY", "BLACKROCK GLOBAL FUNDS", "PUBLIC SECTOR PENSION",
        "PRUDENTIAL ASSURANCE COMPANY", "ALLIANZ GLOBAL INVESTORS",
    )

    @classmethod
    def _category(cls, *values: str) -> str:
        combined = " ".join(values)
        for category, pattern in (cls.CATEGORY_PATTERNS[1], cls.CATEGORY_PATTERNS[2]):
            if pattern.search(combined):
                return category
        upper = combined.upper()
        if "HELIOS INDIA EMERGING STAR" in upper:
            return "AIF"
        if any(marker in upper for marker in cls.DOMESTIC_FUND_NAMES):
            return "Mutual Fund"
        if any(marker in upper for marker in cls.FOREIGN_INSTITUTION_NAMES):
            return "FPI"
        for category, pattern in (cls.CATEGORY_PATTERNS[0], cls.CATEGORY_PATTERNS[3]):
            if pattern.search(combined):
                return category
        return "Other"

    @staticmethod
    def _number(text: str) -> float | None:
        normalized = text.replace(",", "").replace("₹", "").replace("Rs.", "").strip()
        match = re.search(r"-?\d+(?:\.\d+)?", normalized)
        return float(match.group()) if match else None

    def parse_pages(self, file_path: str | Path) -> PageMap:
        return _read_pdf(file_path, extract_tables=True)

    def parse(self, file_path: str | Path) -> list[AnchorRecord]:
        pages = self.parse_pages(file_path)
        output: list[AnchorRecord] = []
        allocation_table_ended = False
        for page_number, page in pages.items():
            if page_number > 4 or allocation_table_ended:
                break
            for row in page["tables"]:
                cells = list(row.values())
                joined = " | ".join(cells)
                if len(cells) < 6:
                    continue
                name = cells[1]
                if not name or re.search(r"investor name|category|shares allocated", name, re.I):
                    continue
                if re.fullmatch(r"\s*total\s*", name, flags=re.IGNORECASE):
                    allocation_table_ended = True
                    break
                row_number = self._number(cells[0])
                shares_value = self._number(cells[2])
                pct = self._number(cells[3])
                allocation_price = self._number(cells[4])
                allocation_value_inr = self._number(cells[5])
                if row_number is None or shares_value is None or not float(shares_value).is_integer():
                    continue
                output.append(AnchorRecord(
                    investor_name=name,
                    category=self._category(joined),
                    shares_allocated=int(shares_value),
                    allocation_price=allocation_price or 0.0,
                    allocation_value_inr=allocation_value_inr or int(shares_value) * (allocation_price or 0.0),
                    pct_of_anchor_portion=pct or 0.0,
                    source_file=Path(file_path).name,
                    page=page_number,
                ))
        return output


class NSEParser:
    """Read issue terms from NSE and post-anchor parameter PDFs."""

    def parse(self, file_path: str | Path) -> PageMap:
        return _read_pdf(file_path, extract_tables=True)

    def parse_many(self, file_paths: list[str | Path]) -> dict[str, PageMap]:
        return {Path(path).name: self.parse(path) for path in file_paths}
