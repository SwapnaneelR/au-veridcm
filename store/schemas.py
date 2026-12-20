"""
Interface contract between Workstream A (Data Engine) and Workstream B (Output Engine).
Both engineers import from this file. Changes require mutual agreement.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any


@dataclass
class ExtractedField:
    field_id: str
    value: Any
    unit: Optional[str]
    period: Optional[str]        # "FY24" | "FY25" | "FY26" | "Q1FY27" | None
    source_file: str
    page: int
    section: Optional[str]
    confidence: float            # 0.0–1.0; <0.6 triggers MISSING exception
    conflict_flag: bool = False
    conflict_detail: Optional[str] = None


@dataclass
class CalculatedMetric:
    metric_id: str
    label: str
    result: Optional[float]
    formula: str                 # human-readable: "Issue Price / Diluted EPS"
    inputs: Dict[str, Any]       # {name: {value, unit, field_id}}
    unit: str                    # "x" | "%" | "INR Cr" | "INR" | ""
    exception: Optional[str] = None  # reason when result is None


@dataclass
class ComplianceResult:
    rule_id: str
    label: str
    policy_clause: str
    threshold: str
    actual_value: Any
    status: str                  # "PASS" | "FAIL" | "MANUAL_REVIEW"
    breach_detail: Optional[str] = None
    reviewer_note: Optional[str] = None


@dataclass
class AuditEvent:
    event_id: str                # uuid4 string
    event_type: str              # "EXTRACTION" | "REVIEWER_OVERRIDE" | "OUTPUT_GENERATED" | "COMPLIANCE_OVERRIDE"
    field_id: Optional[str]
    before_value: Any
    after_value: Any
    reason: str
    reviewer: str
    timestamp: str               # ISO8601
    version: int


@dataclass
class AnchorRecord:
    investor_name: str
    category: str                # "Mutual Fund" | "Insurance" | "AIF" | "FPI" | "Other"
    shares_allocated: int
    allocation_price: float
    allocation_value_inr: float  # in INR (not crore)
    pct_of_anchor_portion: float
    source_file: str
    page: int


@dataclass
class ExceptionRecord:
    exception_id: str            # "EX-001" sequential
    type: str                    # "MISSING" | "CONFLICT" | "STALE" | "CALC_ERROR" | "POLICY_BREACH" | "LOW_CONFIDENCE"
    field_id: Optional[str]
    detail: str
    severity: str                # "CRITICAL" | "WARNING" | "INFO"


@dataclass
class DocumentMetadata:
    doc_id: str
    filename: str
    file_path: str
    file_type: str               # "PDF" | "XLSX" | "DOCX" | "PPTX"
    page_count: Optional[int]
    sha256: str
    ingested_at: str             # ISO8601
    has_scanned_pages: bool = False
    source_priority: int = 5    # 1=RHP (highest) → 5=public snapshot


@dataclass
class ExtractionStore:
    ipo_id: str
    version: int
    created_at: str
    documents: List[DocumentMetadata] = field(default_factory=list)
    extracted_fields: Dict[str, ExtractedField] = field(default_factory=dict)
    calculated_metrics: Dict[str, CalculatedMetric] = field(default_factory=dict)
    compliance_results: Dict[str, ComplianceResult] = field(default_factory=dict)
    anchor_records: List[AnchorRecord] = field(default_factory=list)
    exceptions: List[ExceptionRecord] = field(default_factory=list)
    audit_trail: List[AuditEvent] = field(default_factory=list)
