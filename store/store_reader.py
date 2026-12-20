"""
Read-only + reviewer-update operations on ExtractionStore.
Both workstreams use this module to interact with the JSON store.
"""
import json
import os
import uuid
import shutil
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from store.schemas import (
    ExtractionStore, ExtractedField, CalculatedMetric, ComplianceResult,
    AuditEvent, AnchorRecord, ExceptionRecord, DocumentMetadata,
)


# ── Serialization helpers ──────────────────────────────────────────────────

def _load_ef(d: dict) -> ExtractedField:
    return ExtractedField(**{k: v for k, v in d.items() if k in ExtractedField.__dataclass_fields__})

def _load_cm(d: dict) -> CalculatedMetric:
    return CalculatedMetric(**{k: v for k, v in d.items() if k in CalculatedMetric.__dataclass_fields__})

def _load_cr(d: dict) -> ComplianceResult:
    return ComplianceResult(**{k: v for k, v in d.items() if k in ComplianceResult.__dataclass_fields__})

def _load_ae(d: dict) -> AuditEvent:
    return AuditEvent(**{k: v for k, v in d.items() if k in AuditEvent.__dataclass_fields__})

def _load_ar(d: dict) -> AnchorRecord:
    return AnchorRecord(**{k: v for k, v in d.items() if k in AnchorRecord.__dataclass_fields__})

def _load_er(d: dict) -> ExceptionRecord:
    return ExceptionRecord(**{k: v for k, v in d.items() if k in ExceptionRecord.__dataclass_fields__})

def _load_dm(d: dict) -> DocumentMetadata:
    return DocumentMetadata(**{k: v for k, v in d.items() if k in DocumentMetadata.__dataclass_fields__})


def _store_to_dict(store: ExtractionStore) -> dict:
    import dataclasses
    return dataclasses.asdict(store)


def load(path: str) -> ExtractionStore:
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    return ExtractionStore(
        ipo_id=d["ipo_id"],
        version=d["version"],
        created_at=d["created_at"],
        documents=[_load_dm(x) for x in d.get("documents", [])],
        extracted_fields={k: _load_ef(v) for k, v in d.get("extracted_fields", {}).items()},
        calculated_metrics={k: _load_cm(v) for k, v in d.get("calculated_metrics", {}).items()},
        compliance_results={k: _load_cr(v) for k, v in d.get("compliance_results", {}).items()},
        anchor_records=[_load_ar(x) for x in d.get("anchor_records", [])],
        exceptions=[_load_er(x) for x in d.get("exceptions", [])],
        audit_trail=[_load_ae(x) for x in d.get("audit_trail", [])],
    )


def load_mock() -> ExtractionStore:
    from store.mock_store import load_mock as _load_mock
    return _load_mock()


def save(store: ExtractionStore, path: str) -> None:
    """Atomic write: write to .tmp then rename."""
    tmp = path + ".tmp"
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_store_to_dict(store), f, indent=2, ensure_ascii=False, default=str)
    shutil.move(tmp, path)


# ── Read helpers ───────────────────────────────────────────────────────────

def get_field(store: ExtractionStore, field_id: str) -> Optional[ExtractedField]:
    return store.extracted_fields.get(field_id)


def get_field_value(store: ExtractionStore, field_id: str, default=None) -> Any:
    f = store.extracted_fields.get(field_id)
    return f.value if f is not None else default


def get_field_display(store: ExtractionStore, field_id: str) -> dict:
    f = store.extracted_fields.get(field_id)
    if f is None:
        return {"value": None, "unit": None, "source_file": None, "page": None,
                "confidence": 0.0, "citation_str": "NOT FOUND", "missing": True}
    citation = f"Source: {f.source_file}, p.{f.page}"
    if f.section:
        citation += f" ({f.section})"
    return {
        "value": f.value,
        "unit": f.unit,
        "source_file": f.source_file,
        "page": f.page,
        "confidence": f.confidence,
        "citation_str": citation,
        "missing": False,
        "conflict_flag": f.conflict_flag,
        "period": f.period,
    }


def get_all_metrics(store: ExtractionStore) -> Dict[str, CalculatedMetric]:
    return store.calculated_metrics


def get_compliance(store: ExtractionStore) -> Dict[str, ComplianceResult]:
    return store.compliance_results


def get_exceptions(store: ExtractionStore) -> List[ExceptionRecord]:
    return store.exceptions


def get_anchor_records(store: ExtractionStore) -> List[AnchorRecord]:
    return store.anchor_records


def get_audit_trail(store: ExtractionStore) -> List[AuditEvent]:
    return store.audit_trail


# ── Write helpers ──────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def update_field(store: ExtractionStore, path: str, field_id: str,
                 new_value: Any, reviewer: str, reason: str) -> None:
    """Update an extracted field value and log to audit trail. Saves store."""
    before = None
    if field_id in store.extracted_fields:
        before = store.extracted_fields[field_id].value
        store.extracted_fields[field_id].value = new_value
        store.extracted_fields[field_id].confidence = 1.0  # reviewer override = 100% confidence
    else:
        store.extracted_fields[field_id] = ExtractedField(
            field_id=field_id, value=new_value,
            unit=None, period=None, source_file="REVIEWER_OVERRIDE",
            page=0, section=None, confidence=1.0,
        )

    store.version += 1
    store.audit_trail.append(AuditEvent(
        event_id=str(uuid.uuid4()),
        event_type="REVIEWER_OVERRIDE",
        field_id=field_id,
        before_value=before,
        after_value=new_value,
        reason=reason,
        reviewer=reviewer,
        timestamp=_now_iso(),
        version=store.version,
    ))
    save(store, path)


def update_compliance(store: ExtractionStore, path: str, rule_id: str,
                      reviewer_note: str, new_status: Optional[str],
                      reviewer: str) -> None:
    """Add reviewer note (and optionally change status) to a compliance result."""
    if rule_id in store.compliance_results:
        cr = store.compliance_results[rule_id]
        before = cr.status
        cr.reviewer_note = reviewer_note
        if new_status:
            cr.status = new_status
        store.version += 1
        store.audit_trail.append(AuditEvent(
            event_id=str(uuid.uuid4()),
            event_type="COMPLIANCE_OVERRIDE",
            field_id=rule_id,
            before_value=before,
            after_value=new_status or before,
            reason=reviewer_note,
            reviewer=reviewer,
            timestamp=_now_iso(),
            version=store.version,
        ))
        save(store, path)


def log_output_generated(store: ExtractionStore, path: str,
                         output_type: str, output_path: str, reviewer: str) -> None:
    store.audit_trail.append(AuditEvent(
        event_id=str(uuid.uuid4()),
        event_type="OUTPUT_GENERATED",
        field_id=None,
        before_value=None,
        after_value=output_path,
        reason=f"Generated {output_type}",
        reviewer=reviewer,
        timestamp=_now_iso(),
        version=store.version,
    ))
    save(store, path)
