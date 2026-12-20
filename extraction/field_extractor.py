"""Gemini function-calling extractor with confidence and citation enforcement."""
from __future__ import annotations

import json
import os
from typing import Any

from store.schemas import ExceptionRecord, ExtractedField, ExtractionStore
from store.store import add_audit_event

from extraction.prompts import FIELD_GROUPS, group_prompt


COMPLEX_GROUPS = {3, 4, 10}
TOOL_NAME = "submit_extracted_fields"


def _next_exception_id(store: ExtractionStore) -> str:
    numbers = []
    for item in store.exceptions:
        try:
            numbers.append(int(item.exception_id.removeprefix("EX-")))
        except (TypeError, ValueError):
            continue
    return f"EX-{max(numbers, default=0) + 1:03d}"


def _json_value_schema() -> dict[str, Any]:
    return {"anyOf": [
        {"type": "string"}, {"type": "number"}, {"type": "integer"},
        {"type": "boolean"}, {"type": "null"},
        {"type": "array", "items": {"type": "string"}},
        {"type": "object", "additionalProperties": {"type": "string"}},
    ]}


def _tool_schema(group_id: int) -> dict[str, Any]:
    ids = [item[0] for item in FIELD_GROUPS[group_id]]
    field_schema = {
        "type": "object",
        "properties": {
            "field_id": {"type": "string", "enum": ids},
            "value": _json_value_schema(),
            "unit": {"type": ["string", "null"]},
            "period": {"type": ["string", "null"]},
            "source_file": {"type": "string"},
            "page": {"type": "integer", "minimum": 1},
            "section": {"type": ["string", "null"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "required": ["field_id", "value", "unit", "period", "source_file", "page", "section", "confidence"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"fields": {"type": "array", "items": field_schema}},
        "required": ["fields"],
        "additionalProperties": False,
    }


def _page_text(record: Any) -> str:
    if isinstance(record, str):
        return record
    if isinstance(record, dict):
        text = str(record.get("text", ""))
        tables = record.get("tables") or []
        if tables:
            text += "\nTABLES: " + json.dumps(tables, ensure_ascii=False, default=str)
        return text
    return str(record)


class FieldExtractor:
    def __init__(
        self,
        store: ExtractionStore,
        client: Any | None = None,
        model: str = "gemini-3.8-flash",
        fallback_model: str = "gemini-4-carbon",
    ):
        self.store = store
        self.model = model
        self.fallback_model = fallback_model
        self._client = client
        self._client_loaded = client is not None
        self._client_error: str | None = None

    def _get_client(self) -> Any | None:
        if self._client_loaded:
            return self._client
        self._client_loaded = True
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            self._client_error = "GEMINI_API_KEY or GOOGLE_API_KEY is not configured"
            return None
        try:
            from google import genai
        except ImportError:
            self._client_error = "google-genai is not installed"
            return None
        self._client = genai.Client(api_key=api_key)
        return self._client

    @staticmethod
    def _context(source_pages: dict[str, dict[int, Any]]) -> tuple[str, list[tuple[str, int]]]:
        chunks: list[str] = []
        citations: list[tuple[str, int]] = []
        for filename, pages in source_pages.items():
            for page_number in sorted(pages):
                text = _page_text(pages[page_number])
                if not text.strip():
                    continue
                chunks.append(f"[SOURCE FILE: {filename} | PAGE: {page_number}]\n{text}")
                citations.append((filename, page_number))
        return "\n\n".join(chunks), citations

    def _call(self, group_id: int, context: str, model: str) -> list[dict[str, Any]]:
        client = self._get_client()
        if client is None:
            raise RuntimeError(self._client_error or "Gemini client is unavailable")
        from google.genai import types

        declaration = types.FunctionDeclaration(
            name=TOOL_NAME,
            description="Return source-cited extracted fields for this group.",
            parameters_json_schema=_tool_schema(group_id),
        )
        response = client.models.generate_content(
            model=model,
            contents=context,
            config=types.GenerateContentConfig(
                system_instruction=group_prompt(group_id),
                max_output_tokens=8192,
                temperature=0,
                tools=[types.Tool(function_declarations=[declaration])],
                tool_config=types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(
                        mode=types.FunctionCallingConfigMode.ANY,
                        allowed_function_names=[TOOL_NAME],
                    )
                ),
            ),
        )
        for call in getattr(response, "function_calls", None) or []:
            if getattr(call, "name", None) == TOOL_NAME:
                payload = getattr(call, "args", None)
                if isinstance(payload, dict) and isinstance(payload.get("fields"), list):
                    return payload["fields"]
        raise ValueError("Gemini response did not contain the required function call")

    def _missing_field(self, group_id: int, definition: tuple, source_file: str, page: int) -> ExtractedField:
        field_id, _, unit, period, _ = definition
        return ExtractedField(field_id, None, unit, period, source_file, page, None, 0.0)

    def _record_exception(self, kind: str, field: ExtractedField, detail: str, severity: str) -> None:
        self.store.exceptions.append(ExceptionRecord(
            exception_id=_next_exception_id(self.store),
            type=kind,
            field_id=field.field_id,
            detail=detail,
            severity=severity,
        ))

    def extract_group(self, group_id: int, source_pages: dict[str, dict[int, Any]]) -> list[ExtractedField]:
        if group_id not in FIELD_GROUPS:
            raise KeyError(f"Unknown extraction group: {group_id}")
        context, citations = self._context(source_pages)
        default_file, default_page = citations[0] if citations else ("unknown", 1)
        records: list[dict[str, Any]] = []
        error: Exception | None = None
        if context:
            try:
                records = self._call(group_id, context, self.model)
            except Exception as exc:
                error = exc
                if group_id in COMPLEX_GROUPS and self.fallback_model != self.model:
                    try:
                        records = self._call(group_id, context, self.fallback_model)
                        error = None
                    except Exception as fallback_exc:
                        error = fallback_exc
        else:
            error = ValueError("No source text supplied for this field group")

        expected = {definition[0]: definition for definition in FIELD_GROUPS[group_id]}
        received: dict[str, dict[str, Any]] = {}
        for record in records:
            if not isinstance(record, dict) or record.get("field_id") not in expected:
                continue
            received[record["field_id"]] = record

        output: list[ExtractedField] = []
        for field_id, definition in expected.items():
            record = received.get(field_id)
            if record is None:
                existing = self.store.extracted_fields.get(field_id)
                if existing is not None and existing.value is not None and existing.confidence >= 0.60:
                    output.append(existing)
                    continue
                field = self._missing_field(group_id, definition, default_file, default_page)
            else:
                cited_file = str(record.get("source_file") or default_file)
                try:
                    cited_page = int(record.get("page", default_page))
                except (TypeError, ValueError):
                    cited_page = default_page
                if (cited_file, cited_page) not in citations:
                    cited_file, cited_page = default_file, default_page
                try:
                    confidence = float(record.get("confidence", 0.0))
                except (TypeError, ValueError):
                    confidence = 0.0
                confidence = max(0.0, min(1.0, confidence))
                value = record.get("value")
                if value is None:
                    confidence = min(confidence, 0.49)
                field = ExtractedField(
                    field_id=field_id,
                    value=value,
                    unit=definition[2],
                    period=definition[3],
                    source_file=cited_file,
                    page=cited_page,
                    section=record.get("section"),
                    confidence=confidence,
                )

            existing = self.store.extracted_fields.get(field_id)
            if existing is not None and existing.value is not None and field.value is not None and existing.value != field.value:
                suffix = f"{field.source_file.replace('/', '_')}:{field.page}"
                key = f"{field_id}@{suffix}"
                serial = 2
                while key in self.store.extracted_fields:
                    key = f"{field_id}@{suffix}:{serial}"
                    serial += 1
                field.conflict_flag = True
                existing.conflict_flag = True
                self.store.extracted_fields[key] = field
            else:
                self.store.extracted_fields[field_id] = field
            output.append(field)
            add_audit_event(
                self.store,
                event_type="EXTRACTION",
                field_id=field_id,
                before=None,
                after=field.value,
                reason=f"LLM field extraction group {group_id}",
                reviewer="system",
            )
            if field.confidence < 0.60:
                reason = "Value not found with confidence 0.60 or higher in the supplied source pages."
                if error is not None:
                    if isinstance(error, RuntimeError):
                        reason += f" Gemini enrichment was skipped: {error}; manual source review is needed."
                    else:
                        reason += f" Extraction failed: {type(error).__name__}."
                mandatory = definition[4]
                self._record_exception(
                    "MISSING", field, reason, "CRITICAL" if mandatory else "WARNING",
                )
            elif field.confidence < 0.85:
                self._record_exception(
                    "LOW_CONFIDENCE", field,
                    f"Confidence {field.confidence:.2f} is below the 0.85 auto-accept threshold.",
                    "WARNING",
                )
        return output

    def extract_all(self, group_sources: dict[int, dict[str, dict[int, Any]]]) -> dict[int, list[ExtractedField]]:
        """Run each requested field group once and keep groups deterministic."""
        return {
            group_id: self.extract_group(group_id, group_sources.get(group_id, {}))
            for group_id in sorted(FIELD_GROUPS)
        }
