"""Detect cross-document disagreements and retain all source candidates."""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from typing import Any, Iterable

from store.schemas import ExceptionRecord, ExtractedField, ExtractionStore


def _normal(value: Any) -> Any:
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value.strip()).casefold()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return value


def _values_equal(left: Any, right: Any) -> bool:
    a, b = _normal(left), _normal(right)
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-8)
    return a == b


def _next_exception_id(store: ExtractionStore) -> str:
    numbers = []
    for item in store.exceptions:
        try:
            numbers.append(int(item.exception_id.removeprefix("EX-")))
        except (TypeError, ValueError):
            continue
    return f"EX-{max(numbers, default=0) + 1:03d}"


def _source_priority(store: ExtractionStore, source_file: str) -> int:
    matches = [doc.source_priority for doc in store.documents if doc.filename == source_file]
    return min(matches, default=5)


def _storage_key(field: ExtractedField, used: set[str]) -> str:
    base = field.field_id
    if base not in used:
        return base
    suffix = re.sub(r"[^A-Za-z0-9_.-]+", "_", field.source_file).strip("_") or "source"
    key = f"{base}@{suffix}:{field.page}"
    counter = 2
    while key in used:
        key = f"{base}@{suffix}:{field.page}:{counter}"
        counter += 1
    return key


def add_candidates(store: ExtractionStore, candidates: Iterable[ExtractedField]) -> None:
    """Add candidates without discarding another source's value."""
    used = set(store.extracted_fields)
    for candidate in candidates:
        key = _storage_key(candidate, used)
        store.extracted_fields[key] = candidate
        used.add(key)


def detect_conflicts(store: ExtractionStore) -> list[ExceptionRecord]:
    grouped: dict[str, list[tuple[str, ExtractedField]]] = defaultdict(list)
    for key, candidate in store.extracted_fields.items():
        if candidate.value is not None and candidate.confidence >= 0.60:
            grouped[candidate.field_id].append((key, candidate))

    created: list[ExceptionRecord] = []
    for field_id, entries in grouped.items():
        if len(entries) < 2:
            continue
        ordered = sorted(
            entries,
            key=lambda pair: (
                _source_priority(store, pair[1].source_file),
                -pair[1].confidence,
                pair[1].source_file.casefold(),
                pair[1].page,
            ),
        )
        primary_key, primary = ordered[0]
        distinct = [pair for pair in ordered[1:] if not _values_equal(primary.value, pair[1].value)]
        if not distinct:
            continue
        all_values = [(primary_key, primary)] + distinct
        details = "; ".join(
            f"{field.source_file} p.{field.page}: {json.dumps(field.value, ensure_ascii=False, default=str)}"
            for _, field in all_values
        )
        detail = f"Conflicting values for {field_id}; highest-priority source is {primary.source_file} p.{primary.page}. {details}"
        for _, field in all_values:
            field.conflict_flag = True
            field.conflict_detail = detail
        if not any(item.type == "CONFLICT" and item.field_id == field_id and item.detail == detail for item in store.exceptions):
            exception = ExceptionRecord(
                exception_id=_next_exception_id(store),
                type="CONFLICT",
                field_id=field_id,
                detail=detail,
                severity="WARNING",
            )
            store.exceptions.append(exception)
            created.append(exception)
        # The shared schema has a dict for fields rather than a candidates list.
        # Keep the source-priority winner under the canonical field ID and store
        # other values under source-qualified keys for review.
        if primary_key != field_id:
            old_primary = store.extracted_fields.get(field_id)
            if old_primary is not None:
                del store.extracted_fields[field_id]
                reserved = set(store.extracted_fields)
                reserved.add(field_id)
                alternate_key = _storage_key(old_primary, reserved)
                store.extracted_fields[alternate_key] = old_primary
            del store.extracted_fields[primary_key]
            store.extracted_fields[field_id] = primary
    return created
