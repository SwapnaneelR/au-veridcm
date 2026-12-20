"""Document inventory and text ingestion for Workstream A."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
from typing import Iterable

from store.schemas import DocumentMetadata, ExceptionRecord, ExtractionStore


SUPPORTED_TYPES = {
    ".pdf": "PDF",
    ".xlsx": "XLSX",
    ".docx": "DOCX",
    ".pptx": "PPTX",
}


def _next_exception_id(store: ExtractionStore) -> str:
    numbers = []
    for item in store.exceptions:
        try:
            numbers.append(int(item.exception_id.removeprefix("EX-")))
        except (TypeError, ValueError):
            continue
    return f"EX-{max(numbers, default=0) + 1:03d}"


class DocumentIngestor:
    """Hash and inventory supported documents; extract searchable PDF text.

    PDF page numbers are one-based throughout the data engine so that citations
    match the page numbers printed in the source documents.
    """

    def __init__(self, store: ExtractionStore | None = None):
        self.store = store
        self.pdf_pages: dict[str, dict[int, str]] = {}

    @staticmethod
    def _file_type(path: Path) -> str:
        try:
            return SUPPORTED_TYPES[path.suffix.lower()]
        except KeyError as exc:
            raise ValueError(f"Unsupported document type: {path.suffix or '(no extension)'}") from exc

    @staticmethod
    def _source_priority(filename: str) -> int:
        name = filename.casefold()
        if "rhp" in name:
            return 1
        if "nse" in name or "bse" in name or "issue information" in name or "postanchor" in name or "parameters" in name:
            return 2
        if "anchor" in name:
            return 3
        if "investment policy" in name:
            return 4
        return 5

    def ingest_file(self, file_path: str | Path, store: ExtractionStore | None = None) -> DocumentMetadata:
        target_store = store or self.store
        if target_store is None:
            raise ValueError("An ExtractionStore is required to record document metadata")

        path = Path(file_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        file_type = self._file_type(path)
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        checksum = digest.hexdigest()

        page_count: int | None = None
        has_scanned_pages = False
        if file_type == "PDF":
            try:
                import fitz
            except ImportError as exc:
                raise RuntimeError("PDF ingestion requires PyMuPDF; install requirements.txt") from exc
            pages: dict[int, str] = {}
            with fitz.open(path) as pdf:
                page_count = len(pdf)
                for page_number, page in enumerate(pdf, start=1):
                    page_dict = page.get_text("dict")
                    text_blocks: list[str] = []
                    for block in page_dict.get("blocks", []):
                        if block.get("type") != 0:
                            continue
                        block_text = str(block.get("text", ""))
                        if not block_text:
                            block_text = "\n".join(
                                "".join(str(span.get("text", "")) for span in line.get("spans", []))
                                for line in block.get("lines", [])
                            )
                        if block_text.strip():
                            text_blocks.append(block_text)
                    pages[page_number] = "\n".join(text_blocks).strip()
                    has_scanned_pages = has_scanned_pages or not text_blocks
            self.pdf_pages[str(path)] = pages

        doc_id = f"DOC-{checksum[:16]}"
        existing = next((doc for doc in target_store.documents if doc.doc_id == doc_id), None)
        metadata = existing or DocumentMetadata(
            doc_id=doc_id,
            filename=path.name,
            file_path=str(path),
            file_type=file_type,
            page_count=page_count,
            sha256=checksum,
            ingested_at=datetime.now(timezone.utc).isoformat(),
            has_scanned_pages=has_scanned_pages,
            source_priority=self._source_priority(path.name),
        )
        if existing is None:
            target_store.documents.append(metadata)
        elif file_type == "PDF":
            existing.page_count = page_count
            existing.has_scanned_pages = has_scanned_pages

        if has_scanned_pages:
            detail = f"{path.name} contains one or more pages with no extractable text; OCR was skipped."
            if not any(e.type == "MANUAL_REVIEW" and e.detail == detail for e in target_store.exceptions):
                target_store.exceptions.append(ExceptionRecord(
                    exception_id=_next_exception_id(target_store),
                    type="MANUAL_REVIEW",
                    field_id=None,
                    detail=detail,
                    severity="WARNING",
                ))
        return metadata

    def ingest_directory(
        self,
        directory: str | Path,
        store: ExtractionStore | None = None,
        recursive: bool = False,
    ) -> list[DocumentMetadata]:
        root = Path(directory).expanduser().resolve()
        if not root.is_dir():
            raise NotADirectoryError(root)
        paths: Iterable[Path] = root.rglob("*") if recursive else root.iterdir()
        supported = sorted(
            (p for p in paths if p.is_file() and p.suffix.lower() in SUPPORTED_TYPES),
            key=lambda p: p.name.casefold(),
        )
        return [self.ingest_file(path, store) for path in supported]
