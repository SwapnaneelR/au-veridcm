"""
Exception Report generator — outputs an HTML file with all EX-NNN entries.
"""
import os
from datetime import datetime, timezone
from store.schemas import ExtractionStore, ExceptionRecord
from store.store_reader import get_field_value


_SEVERITY_BADGE = {
    "CRITICAL": '<span class="badge critical">🔴 CRITICAL</span>',
    "WARNING":  '<span class="badge warning">🟡 WARNING</span>',
    "INFO":     '<span class="badge info">🟢 INFO</span>',
}

_TYPE_LABEL = {
    "MISSING":       "Missing Mandatory Field",
    "CONFLICT":      "Source Conflict",
    "STALE":         "Stale Market Data",
    "CALC_ERROR":    "Calculation Failure",
    "POLICY_BREACH": "Policy Breach",
    "LOW_CONFIDENCE":"Low-Confidence Extraction",
}


def _css() -> str:
    return """
    <style>
      body { font-family: Arial, sans-serif; font-size: 13px; margin: 30px; color: #222; }
      h1 { color: #1a3a5c; border-bottom: 2px solid #1a3a5c; padding-bottom: 6px; }
      h2 { color: #2c5f8a; margin-top: 28px; font-size: 15px; }
      table { border-collapse: collapse; width: 100%; margin-bottom: 20px; }
      th { background: #1a3a5c; color: white; padding: 7px 10px; text-align: left; }
      td { padding: 6px 10px; border-bottom: 1px solid #ddd; vertical-align: top; }
      tr:nth-child(even) td { background: #f5f8fb; }
      .badge { font-size: 11px; padding: 2px 6px; border-radius: 3px; font-weight: bold; }
      .badge.critical { background: #ffe0e0; color: #c00; }
      .badge.warning  { background: #fff3cd; color: #856404; }
      .badge.info     { background: #d4edda; color: #155724; }
      .ex-id { font-family: monospace; font-weight: bold; color: #1a3a5c; }
      .summary-box { background: #f0f4f8; border-left: 4px solid #1a3a5c;
                     padding: 10px 16px; margin-bottom: 20px; border-radius: 2px; }
      .ts { color: #888; font-size: 11px; }
      .no-items { color: #888; font-style: italic; padding: 10px 0; }
    </style>
    """


def _section(title: str, exceptions: list, type_filter: str) -> str:
    rows = [e for e in exceptions if e.type == type_filter]
    if not rows:
        return f"<h2>{title}</h2><p class='no-items'>No items in this category.</p>"

    html = f"<h2>{title} ({len(rows)} item{'s' if len(rows)!=1 else ''})</h2>"
    html += "<table><tr><th>Ref</th><th>Field / Area</th><th>Severity</th><th>Detail</th></tr>"
    for e in rows:
        badge = _SEVERITY_BADGE.get(e.severity, e.severity)
        field = e.field_id or "—"
        html += f"<tr><td class='ex-id'>{e.exception_id}</td><td>{field}</td><td>{badge}</td><td>{e.detail}</td></tr>"
    html += "</table>"
    return html


def _compliance_breach_section(store: ExtractionStore) -> str:
    fails = [(rid, cr) for rid, cr in store.compliance_results.items()
             if cr.status == "FAIL"]
    manuals = [(rid, cr) for rid, cr in store.compliance_results.items()
               if cr.status == "MANUAL_REVIEW"]

    if not fails and not manuals:
        return "<h2>Policy Compliance — No Breaches</h2><p class='no-items'>All rules PASS.</p>"

    html = f"<h2>Policy Compliance Issues ({len(fails)} FAIL, {len(manuals)} MANUAL REVIEW)</h2>"
    html += "<table><tr><th>Rule</th><th>Clause</th><th>Threshold</th><th>Actual</th><th>Status</th><th>Detail</th></tr>"
    for rid, cr in store.compliance_results.items():
        if cr.status == "PASS":
            continue
        status_cell = (
            '<span class="badge critical">FAIL</span>' if cr.status == "FAIL"
            else '<span class="badge warning">MANUAL REVIEW</span>'
        )
        html += (
            f"<tr><td>{cr.label}</td><td>{cr.policy_clause}</td>"
            f"<td>{cr.threshold}</td><td>{cr.actual_value}</td>"
            f"<td>{status_cell}</td><td>{cr.breach_detail or '—'}</td></tr>"
        )
    html += "</table>"
    return html


def generate_exception_report(store: ExtractionStore, output_path: str) -> str:
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    total = len(store.exceptions)
    critical_count = sum(1 for e in store.exceptions if e.severity == "CRITICAL")
    warning_count  = sum(1 for e in store.exceptions if e.severity == "WARNING")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8">
<title>Exception Report — {store.ipo_id}</title>
{_css()}
</head>
<body>
<h1>Exception Report</h1>
<div class="summary-box">
  <strong>IPO:</strong> {store.ipo_id} &nbsp;|&nbsp;
  <strong>Store Version:</strong> {store.version} &nbsp;|&nbsp;
  <strong>Generated:</strong> <span class="ts">{ts}</span><br>
  <strong>Total Exceptions:</strong> {total} &nbsp;|&nbsp;
  🔴 Critical: {critical_count} &nbsp;|&nbsp;
  🟡 Warning: {warning_count} &nbsp;|&nbsp;
  🟢 Info: {total - critical_count - warning_count}
</div>

<p><strong>Purpose:</strong> This report lists all data quality, extraction, and policy issues
identified during automated processing. Each exception carries a unique reference (EX-NNN)
for reviewer tracking. All material facts remain subject to human validation.</p>

"""

    for type_key, type_title in _TYPE_LABEL.items():
        if type_key == "POLICY_BREACH":
            html += _compliance_breach_section(store)
        else:
            html += _section(type_title, store.exceptions, type_key)

    # Audit log section
    if store.audit_trail:
        html += "<h2>Reviewer Actions Log</h2>"
        html += "<table><tr><th>Event ID</th><th>Type</th><th>Field</th><th>Before</th><th>After</th><th>Reviewer</th><th>Reason</th><th>Timestamp</th></tr>"
        for ev in store.audit_trail:
            if ev.event_type == "EXTRACTION":
                continue  # skip system events
            html += (
                f"<tr><td class='ex-id'>{ev.event_id[:8]}</td>"
                f"<td>{ev.event_type}</td>"
                f"<td>{ev.field_id or '—'}</td>"
                f"<td>{ev.before_value}</td><td>{ev.after_value}</td>"
                f"<td>{ev.reviewer}</td><td>{ev.reason}</td>"
                f"<td class='ts'>{ev.timestamp}</td></tr>"
            )
        html += "</table>"

    html += """
<hr>
<p class="ts">Generated by AU VeriDCM — AI-Powered IPO Note Automation &nbsp;|&nbsp;
FOR INTERNAL USE ONLY — CONFIDENTIAL &nbsp;|&nbsp;
All extractions subject to reviewer validation before use in investment decisions.</p>
</body></html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    return output_path
