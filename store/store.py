"""JSON persistence and audit helpers for :class:`ExtractionStore`."""
from __future__ import annotations

from dataclasses import asdict, fields
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import uuid
from typing import Any, TypeVar

from store.schemas import (
    AnchorRecord,
    AuditEvent,
    CalculatedMetric,
    ComplianceResult,
    DocumentMetadata,
    ExceptionRecord,
    ExtractedField,
    ExtractionStore,
)


T = TypeVar("T")


def _construct(cls: type[T], value: dict[str, Any]) -> T:
    allowed = {item.name for item in fields(cls)}
    return cls(**{key: item for key, item in value.items() if key in allowed})


def save(store: ExtractionStore, path: str | Path) -> None:
    """Write JSON beside the target and atomically replace the target."""
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    payload = json.dumps(asdict(store), ensure_ascii=False, indent=2, sort_keys=True, default=str)
    with temporary.open("w", encoding="utf-8", newline="\n") as output:
        output.write(payload)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, target)


def load(path: str | Path) -> ExtractionStore:
    target = Path(path).expanduser()
    with target.open("r", encoding="utf-8") as source:
        raw = json.load(source)
    if not isinstance(raw, dict):
        raise ValueError(f"Extraction store must be a JSON object: {target}")

    result = _construct(ExtractionStore, raw)
    result.documents = [_construct(DocumentMetadata, item) for item in raw.get("documents", [])]
    result.extracted_fields = {
        key: _construct(ExtractedField, item)
        for key, item in raw.get("extracted_fields", {}).items()
    }
    result.calculated_metrics = {
        key: _construct(CalculatedMetric, item)
        for key, item in raw.get("calculated_metrics", {}).items()
    }
    result.compliance_results = {
        key: _construct(ComplianceResult, item)
        for key, item in raw.get("compliance_results", {}).items()
    }
    result.anchor_records = [_construct(AnchorRecord, item) for item in raw.get("anchor_records", [])]
    result.exceptions = [_construct(ExceptionRecord, item) for item in raw.get("exceptions", [])]
    result.audit_trail = [_construct(AuditEvent, item) for item in raw.get("audit_trail", [])]
    return result


def add_audit_event(
    store: ExtractionStore,
    event_type: str,
    field_id: str | None,
    before: Any,
    after: Any,
    reason: str,
    reviewer: str,
) -> AuditEvent:
    event = AuditEvent(
        event_id=str(uuid.uuid4()),
        event_type=event_type,
        field_id=field_id,
        before_value=before,
        after_value=after,
        reason=reason,
        reviewer=reviewer,
        timestamp=datetime.now(timezone.utc).isoformat(),
        version=store.version,
    )
    store.audit_trail.append(event)
    return event


def update_field(
    store: ExtractionStore,
    field_id: str,
    new_value: Any,
    reviewer: str,
    reason: str,
) -> None:
    matches = [(key, value) for key, value in store.extracted_fields.items() if key == field_id or value.field_id == field_id]
    if not matches:
        raise KeyError(f"Field not found: {field_id}")
    if len(matches) > 1:
        canonical = next((entry for entry in matches if entry[0] == field_id), None)
        if canonical:
            matches = [canonical]
        else:
            raise ValueError(f"Field ID is ambiguous across sources: {field_id}")
    key, field = matches[0]
    before = field.value
    field.value = new_value
    store.version += 1
    add_audit_event(
        store,
        event_type="REVIEWER_OVERRIDE",
        field_id=field_id,
        before=before,
        after=new_value,
        reason=reason,
        reviewer=reviewer,
    )
