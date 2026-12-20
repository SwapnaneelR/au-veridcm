# AU VeriDCM — AI-Powered IPO Note & Investment Working Automation

Automates first-draft IPO analysis for a bank's DCM team. Ingests regulatory documents, extracts data with LLM, runs deterministic calculations, checks investment policy compliance, and generates a pre-filled Excel working + Word IC Note + Exception Report — with full source citations and audit trail.

**Reference case:** Tonbo Imaging India Limited IPO (Oct 2026)

---

## What it does

```
INPUT DOCUMENTS              PIPELINE                    OUTPUTS
────────────────             ────────────────────        ──────────────────────
RHP (PDF)           →   Extract 75+ fields (LLM)   →   Excel IPO Working
Anchor Letter       →   Run calculations (Python)  →   Word IC Note (draft)
NSE / Rating docs   →   Check 7 policy rules       →   Exception Report (HTML)
Investment policy   →   Flag exceptions            →   Audit Trail (CSV)
```

Every extracted value carries a source citation (file + page number). Every calculation shows its formula. Every reviewer change is logged with reason + timestamp.

---

## Quick Start

```bash
pip install -r requirements.txt
```

**Generate outputs from mock data (no documents needed):**
```bash
python generate_outputs.py --mock
# Outputs land in outputs/generated/
```

**Run the reviewer UI:**
```bash
streamlit run ui/app.py
# Opens at http://localhost:8501
# Click "Load Mock Store (Tonbo Fixture)" on Tab 1
```

**Run full pipeline on real documents:**
```bash
# Place input PDFs in inputs/tonbo/
python main.py --ipo-dir inputs/tonbo/
python generate_outputs.py
```

---

## Project Structure

```
aureka/
├── store/
│   ├── schemas.py          # Shared data contract (ExtractedField, CalculatedMetric, etc.)
│   ├── mock_store.py       # Hardcoded Tonbo fixture — 75 fields, 27 metrics, 10 anchors
│   ├── store_reader.py     # Load / save / reviewer override / audit log
│   └── store.py            # Atomic write helpers (Workstream A)
│
├── ingestion/              # Workstream A — PDF parsing
│   ├── ingestor.py
│   └── pdf_parser.py
│
├── extraction/             # Workstream A — LLM field extraction
│   ├── field_extractor.py
│   ├── prompts.py
│   ├── local_extractor.py
│   └── conflict_detector.py
│
├── calculations/           # Workstream A — deterministic formula engine
│   └── formula_engine.py
│
├── compliance/             # Workstream B — policy rule checks
│   ├── policy_engine.py    # 7 rules: rating, market cap, 3yr profit, free float, etc.
│   └── rating_utils.py
│
├── outputs/                # Workstream B — document generators
│   ├── excel_generator.py  # 3-sheet Excel working with cell citations
│   ├── word_generator.py   # 12-section IC Note with [EXTRACTED]/[CALCULATED] labels
│   └── exception_report.py # HTML report with EX-NNN references
│
├── ui/
│   └── app.py              # Streamlit reviewer UI — 6 tabs
│
├── main.py                 # CLI entry point — full extraction pipeline
├── generate_outputs.py     # CLI — generate all 3 outputs from store
└── requirements.txt
```

---

## Outputs

| File | Description |
|------|-------------|
| `*_IPO_Working.xlsx` | 3 sheets: Issue Mechanics, Financial Summary, Anchor Analysis. Every cell has a source citation comment. |
| `*_IC_Note.docx` | 12-section Investment Committee note. Sections labelled `[EXTRACTED]` / `[CALCULATED]` / `[AI-GENERATED]`. |
| `*_Exception_Report.html` | All missing fields, source conflicts, low-confidence extractions, policy breaches — each with an `EX-NNN` reference. |

---

## Policy Compliance Checks (7 rules)

| Rule | Threshold | Tonbo Result |
|------|-----------|--------------|
| Credit Rating | ≥ BBB- | CRISIL BBB+/Stable → PASS |
| Post-Issue Market Cap | ≥ ₹2,000 Cr | ₹4,009.75 Cr → PASS |
| 3-Year Profitability | PAT > 0 for FY24–26 | All positive → PASS |
| Free Float | ≥ 10% post-issue | 21.24% → PASS |
| Bank Holding in Issuer | < 1% | Scanned doc → MANUAL REVIEW |
| Single-Issuer Concentration | ≤ ₹50 Cr | Reviewer input → MANUAL REVIEW |
| Stop-Loss Configuration | 5% below acquisition | ₹665 at ₹700 acq. → PASS |

---

## Deploy (free)

1. Push repo to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect repo → set main file: `ui/app.py` → Deploy

> On Streamlit Cloud, click **"Load Mock Store"** each session (filesystem is ephemeral).

---

## Tech Stack

| Component | Library |
|-----------|---------|
| PDF extraction | `pymupdf` + `pdfplumber` |
| LLM extraction | Anthropic Claude API |
| Excel output | `openpyxl` |
| Word output | `python-docx` |
| Reviewer UI | `streamlit` |
| Data store | JSON + Python dataclasses |

---

## Key Constraints

- App does **not** make investment decisions — human IC approval mandatory
- Every material fact must have source file + page number
- All calculations are deterministic Python — no LLM in formula engine
- Reviewer overrides require a reason and are logged immutably
