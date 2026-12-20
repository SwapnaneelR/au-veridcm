# Workstream B — Output & Compliance Engine

**Owner:** Person B  
**Owns:** Compliance Engine → Excel Working → Word IC Note → Exception Report → Reviewer UI

---

## Interface Contract (Day 1 Morning — agree with Person A before writing code)

Both engineers share `store/schemas.py`. Key schemas Person B consumes:

- `ExtractedField` — read via `store_reader.get_field(field_id)`
- `CalculatedMetric` — read via `store_reader.get_all_metrics()`
- `ComplianceResult` — Person B writes these (compliance engine outputs)
- `AnchorRecord` — read for anchor analysis sections
- `ExceptionRecord` — read for exception report
- `AuditEvent` — Person B writes these on reviewer overrides
- `ExtractionStore` — top-level container loaded from JSON

**Person B starts Day 1 AM against `store/mock_store.json`** (hardcoded Tonbo fixture that Person A commits Day 1 PM). Swap to real `extraction_store.json` on Day 2 morning.

---

## Stack

```
pip install pymupdf pdfplumber python-docx openpyxl anthropic streamlit pydantic
```

| Component | Library |
|-----------|---------|
| Excel output | `openpyxl` |
| Word output | `python-docx` |
| Reviewer UI | `streamlit` |
| Data store (read) | JSON + Python dataclasses |

---

## B-1: Mock Store + Store Reader (Day 1, AM)

**File:** `store/mock_store.py`  
**File:** `store/store_reader.py`

### `mock_store.py`
Hardcode a fully populated `ExtractionStore` using known Tonbo values:

```
issuer_name:         Tonbo Imaging India Limited
sector:              Defence Electronics
issue_type:          OFS (100%)
offer_size_cr:       852.09
price_band_lower:    665
price_band_upper:    700
lot_size:            21
issue_open:          2026-10-15
issue_close:         2026-10-19
brlms:               JM Financial Ltd, IIFL Capital Services Ltd
registrar:           Link Intime India Pvt Ltd
exchange:            NSE, BSE

revenue_fy24:        428.19   (₹ Cr)
revenue_fy25:        356.91
revenue_fy26:        362.65
ebitda_fy26:         104.62
ebitda_margin_fy26:  28.85    (%)
pat_fy24:            68.54
pat_fy25:            72.76
pat_fy26:            50.88
pat_margin_fy26:     14.03    (%)
diluted_eps_fy26:    8.882    (annualized)
net_worth:           300.0    (approx)
total_debt:          0.0      (approx — defence cos often low debt)
cash:                50.0     (approx)

post_issue_shares:   57282143
market_cap_upper_cr: 4009.75
pe_upper:            78.83
credit_rating:       CRISIL BBB+/Stable

anchor_total_cr:     255.36
anchor_shares:       3648013
free_float_pct:      ~20%     (approx — OFS, promoter reduces)
```

Include 5 sample `AnchorRecord` entries (SBI Infra Fund, HDFC MF, etc.) and all 7 `ComplianceResult` stubs with status `MANUAL_REVIEW` for fields not yet computed.

### `store_reader.py`

```python
def load(path: str) -> ExtractionStore
def get_field(store, field_id) -> Optional[ExtractedField]
def get_field_value(store, field_id, default=None) -> Any
def get_field_display(store, field_id) -> dict   # {value, unit, source_file, page, confidence, citation_str}
def get_all_metrics(store) -> Dict[str, CalculatedMetric]
def get_compliance(store) -> Dict[str, ComplianceResult]
def get_exceptions(store) -> List[ExceptionRecord]
def get_anchor_records(store) -> List[AnchorRecord]
def update_field(store, path, field_id, new_value, reviewer, reason) -> None
    # saves AuditEvent + writes store back to JSON atomically
def update_compliance(store, path, rule_id, reviewer_note, new_status) -> None
    # for compliance overrides
```

---

## B-2: Policy Compliance Engine (Day 1, PM)

**File:** `compliance/rating_utils.py`  
**File:** `compliance/policy_engine.py`

### `rating_utils.py`

```python
RATING_SCALE = [
    "D","C","CC","CCC-","CCC","CCC+",
    "B-","B","B+","BB-","BB","BB+",
    "BBB-","BBB","BBB+","A-","A","A+","AA-","AA","AA+","AAA"
]

def rating_at_least(actual: str, minimum: str) -> bool:
    # Return True if actual >= minimum in RATING_SCALE order
    # Handle suffixes: "/Stable", "/Positive", "(SO)" — strip before comparison
```

### `policy_engine.py`

7 rules — each is a function `(ExtractionStore) → ComplianceResult`. Missing fields → `status="MANUAL_REVIEW"`. Never raise, always return a result.

| Rule ID | Label | Threshold | Policy Clause | Tonbo Expected |
|---------|-------|-----------|---------------|----------------|
| `credit_rating_min` | Minimum Credit Rating | ≥ BBB- | Sec 3.1 | BBB+ → **PASS** |
| `market_cap_min` | Min Post-Issue Market Cap | ≥ ₹2,000 Cr | Sec 3.2 | ₹4,009.75 Cr → **PASS** |
| `profitability_3yr` | 3-Year Profitability | PAT > 0 for FY24+FY25+FY26 | Sec 3.3 | All positive → **PASS** |
| `free_float_min` | Min Free Float Post-Issue | ≥ 10% | Sec 3.4 | OFS → verify → likely **PASS** |
| `bank_holding_max` | Bank Holding in Issuer | < 1% post-issue | Sec 3.5 | From internal data → **MANUAL_REVIEW** |
| `concentration_max` | Single-Issuer Concentration | ≤ ₹50 Cr proposed | Sec 3.6 | Requires proposed input → **MANUAL_REVIEW** |
| `stop_loss_config` | Stop-Loss Trigger | 5% below acquisition price | Sec 3.7 | Config note → **PASS** (always) |

```python
def run_all_checks(store: ExtractionStore) -> Dict[str, ComplianceResult]:
    # Run all 7 rules, return dict of rule_id → ComplianceResult
    # Also append results to store.compliance_results
```

**Output per rule:**
```
rule_id, label, policy_clause, threshold, actual_value, status, breach_detail
```

---

## B-3: Excel IPO Working Generator (Day 1 PM — Day 2, AM)

**File:** `outputs/excel_generator.py`

Tech: `openpyxl` with named styles. Match structure of `04 Expected Output/Tonbo imaging India limited.xlsx`.

### Sheet 1: "IPO Working"

**Section A — Issue Mechanics**
| Row | Label | Value Source |
|-----|-------|-------------|
| Issuer Name | | `issuer_name` |
| Sector / Industry | | `sector` |
| Issue Type | | `issue_type` |
| Total Issue Size (₹ Cr) | | `offer_size_cr` |
| Fresh Issue (₹ Cr) | | `fresh_issue_cr` or N/A |
| OFS (₹ Cr) | | `ofs_amount_cr` |
| Face Value (₹) | | `face_value` |
| Price Band (₹) | | `price_band_lower` – `price_band_upper` |
| Lot Size (shares) | | `lot_size` |
| Issue Open Date | | `issue_open` |
| Issue Close Date | | `issue_close` |
| Listing Exchange | | `exchange` |
| BRLMs | | `brlms` |
| Registrar | | `registrar` |

**Section B — Investment Calculations**
| Row | Label | Formula |
|-----|-------|---------|
| Bid Amount (₹ Cr) | Proposed investment | Reviewer input |
| Application Shares | | bid_amount / price_upper × lot_size (rounded to lot) |
| TREPS Rate (%) | | Reviewer input (default 6.5%) |
| FD Rate (%) | | Reviewer input (default 7.0%) |
| Days to Listing | | Estimated 6–7 days |
| Cost of Funds (₹ Lakh) | | bid_amount × rate × days / 365 |
| Expected Allotment (shares) | | application_shares / QIB_subscription_times |
| Acquisition Price (₹) | | bid_price (= price_upper) |
| Stop-Loss Trigger (₹) | | acquisition × 0.95 |
| Expected Return at Listing | | Reviewer input (GMP-based estimate) |

**Section C — Subscription Data** (reviewer fills live data day of allotment)
| Category | Times Subscribed | Shares Applied | Shares Allotted |
|----------|-----------------|----------------|-----------------|
| QIB | — | — | — |
| Non-Institutional (HNI) | — | — | — |
| Retail | — | — | — |
| Employee | — | — | — |
| **Overall** | — | — | — |

**Section D — Compliance Summary**
| Rule | Threshold | Actual | Status |
|------|-----------|--------|--------|
| (all 7 rules from compliance engine) | | | PASS/FAIL/MANUAL |

### Sheet 2: "Financial Summary"

P&L table: Revenue / EBITDA / EBITDA Margin / PAT / PAT Margin for FY24, FY25, FY26 with YoY growth % column and 2yr CAGR.

Valuation table at both price bands:
| Metric | Lower Band (₹665) | Upper Band (₹700) |
|--------|------------------|------------------|
| Implied Mkt Cap (₹ Cr) | | |
| P/E (x) | | |
| EV/EBITDA (x) | | |
| Price/Book (x) | | |
| EV/Sales (x) | | |

Peer comparison table (from Group 4 extraction):
| Company | P/E | EV/EBITDA | P/Book | Revenue (₹ Cr) |
|---------|-----|-----------|--------|----------------|
| Paras Defence | | | | |
| Data Patterns | | | | |
| Astra Microwave | | | | |
| Zen Technologies | | | | |
| BEL | | | | |
| **Median** | | | | |
| **Tonbo (upper band)** | | | | |
| **Premium/(Discount) to median** | | | | |

### Sheet 3: "Anchor Analysis"

Full anchor investor table sorted by allocation % (from `anchor_records`).

Category breakdown table:
| Category | No. of Investors | Shares | Value (₹ Cr) | % of Anchor |
|----------|-----------------|--------|--------------|-------------|
| Mutual Fund | | | | |
| Insurance | | | | |
| AIF | | | | |
| FPI | | | | |
| Other | | | | |

Top-5 investor concentration: sum of top 5 by value as % of total anchor.

Domestic institutional share: (MF + Insurance) / total anchor value × 100.

### Citation mechanism

Every cell sourced from extraction → `openpyxl` `Comment`:
```
Source: {source_file}, p.{page}
Confidence: {confidence:.0%}
Extracted: {extracted_at}
```

Confidence < 0.70 → yellow fill (`FFD700`).  
`MANUAL_REVIEW` values → orange fill (`FFA500`).  
`FAIL` compliance → red fill (`FF4444`).  
`PASS` compliance → green fill (`44BB44`).

---

## B-4: Word IC Note Generator (Day 2, AM)

**File:** `outputs/word_generator.py`

Tech: `python-docx`. Match sections from `04 Expected Output/Tonbo imaging India limited.docx`.

### Document Structure

**1. Header Table**
```
Date:     [extracted: issue_close date or today]
To:       Investment Committee
From:     Treasury Front Office
Subject:  IPO Investment Proposal — [issuer_name]
Classification: Confidential
```

**2. Executive Summary Table**
| Field | Value |
|-------|-------|
| Issuer | [issuer_name] |
| Sector | [sector] |
| Business Description | [1-line AI-generated summary] |
| Promoters | [promoter_names] |
| Registered Office | [reg_office] |
| CIN | [cin] |

**3. Issue Details Table**
| Field | Value |
|-------|-------|
| Issue Type | OFS (100%) |
| Offer Size | ₹852.09 Cr |
| Price Band | ₹665 – ₹700 per share |
| Lot Size | 21 shares |
| Issue Dates | Oct 15–19, 2026 |
| Listing Exchange | NSE, BSE |
| BRLMs | JM Financial Ltd, IIFL Capital Services Ltd |
| Registrar | Link Intime India Pvt Ltd |

**4. Company Background** `[AI-GENERATED]`
Narrative paragraph — use Claude to summarize extracted RHP business section text. Label clearly. Max 150 words.

**5. Competitive Strengths** `[EXTRACTED]`
Bullet list from RHP (pages 70–90, strengths section). Cite page number per bullet.

**6. Financial Highlights** `[CALCULATED]`
`python-docx` table — FY24 / FY25 / FY26 with YoY growth %:
- Revenue from Operations (₹ Cr)
- EBITDA (₹ Cr) & EBITDA Margin (%)
- PAT (₹ Cr) & PAT Margin (%)
- Diluted EPS (₹)

**7. Valuation Analysis** `[CALCULATED]`
Paragraph: "At the upper price band of ₹700, the issue is priced at **78.83x P/E** (FY26 annualized EPS of ₹8.88), **38.x EV/EBITDA**, and **x.xx P/Book**. The peer median P/E is xx.x, implying a premium/(discount) of xx%."

Then peer comparison table (same as Excel Sheet 2).

**8. Anchor Book Assessment** `[EXTRACTED + CALCULATED]`
Paragraph: Total anchor size ₹255.36 Cr (3,648,013 shares at ₹700). Domestic institutional participation: xx%. Top MFs: [name 1], [name 2], [name 3]. FPI participation: xx%.

**9. Compliance Summary** `[CALCULATED]`
Table of all 7 policy rules — same data as Excel Section D.

**10. Recommendation** `[REVIEWER FILLS]`
```
Proposed Investment:   ₹___ Cr  |  ___ shares at ₹700
Investment Rationale:  [blank — reviewer fills]
Key Risks:             [extracted top 3 risks]
```
Non-binding. Clearly labelled "FOR DISCUSSION ONLY — SUBJECT TO IC APPROVAL".

**11. Approval Block**
```
Proposed By:   _________________ | Date: _____
Checked By:    _________________ | Date: _____
Submitted To:  Investment Committee
Approved By:   _________________ | Date: _____
IC Reference:  _________________
```

**12. Annexure — Key Financial Data**
Full financial table with all extracted fields (FY24/FY25/FY26).  
Pre/post-issue share capital and promoter holding table.

### Labelling convention

Prefix every paragraph/table with one of:
- `[EXTRACTED — Source: {filename}, p.{page}]`
- `[CALCULATED — Formula: {formula_string}]`
- `[AI-GENERATED — Review required]`
- `[REVIEWER INPUT REQUIRED]`

---

## B-5: Exception Report (Day 2, AM)

**File:** `outputs/exception_report.py`

Output: HTML file (simple, no extra dependencies) or Word doc.

### Sections

**Section 1 — Missing Mandatory Fields** (type=`MISSING`, severity=`CRITICAL`)
| Exception ID | Field | Criticality | Sources Searched | Action |
|-------------|-------|-------------|-----------------|--------|
| EX-001 | bank_holding_pct | CRITICAL | Equity_Investments_IPO_Extract.pdf (scanned) | Manual review required |

**Section 2 — Source Conflicts** (type=`CONFLICT`)
| Exception ID | Field | Value (Source A) | Value (Source B) | Resolution |
|-------------|-------|-----------------|-----------------|------------|
| EX-002 | price_band | ₹665–700 (RHP p.1) | ₹665–700 (NSE doc p.3) | Match — no action |

**Section 3 — Low-Confidence Extractions** (type=`LOW_CONFIDENCE`)
| Exception ID | Field | Confidence | Extracted Value | Source |
|-------------|-------|-----------|-----------------|--------|

**Section 4 — Calculation Failures** (type=`CALC_ERROR`)
| Exception ID | Metric | Reason |
|-------------|--------|--------|

**Section 5 — Policy Breaches** (type=`POLICY_BREACH`)
| Exception ID | Rule | Threshold | Actual | Magnitude |
|-------------|------|-----------|--------|-----------|

Each exception row: `EX-NNN` reference number + severity badge (🔴 CRITICAL / 🟡 WARNING / 🟢 INFO).

---

## B-6: Reviewer UI — Streamlit (Day 2, PM)

**File:** `ui/app.py`

**If Streamlit takes too long:** replace with `generate_outputs.py` CLI script that reads the store and dumps all three output files. Streamlit is polish.

### Tab structure

**Tab 1 — Pipeline Status**
- Input folder path text box
- `[Run Extraction Pipeline]` button → calls `subprocess.run(["python", "main.py", "--ipo-dir", path])`
- Status summary: `{N} fields extracted | {N} calcs | {N} exceptions | version {v}`
- Document inventory table: filename, type, pages, SHA-256 (truncated), ingested_at

**Tab 2 — Review Fields**
- `st.dataframe` with columns: field_id | value | unit | source | page | confidence | status
- Color-code confidence column: green ≥0.85, yellow 0.60–0.84, red <0.60
- Select row → sidebar expander → edit value + mandatory reason text box → `[Save Override]` button
- Save calls `store_reader.update_field(...)` → AuditEvent appended, store saved

**Tab 3 — Compliance**
- Table: rule | threshold | actual_value | status (PASS=green, FAIL=red, MANUAL=yellow)
- Each row has `[Add Reviewer Note]` expander → text box + `[Mark as Reviewed]`
- Calls `store_reader.update_compliance(...)`

**Tab 4 — Exceptions**
- Sortable table of all `ExceptionRecord` entries
- Filter by type and severity
- `[Resolve]` / `[Defer]` buttons (updates exception status)

**Tab 5 — Generate Outputs**
- `[Generate Excel Working]` → runs `excel_generator`, offers `st.download_button`
- `[Generate Word IC Note]` → runs `word_generator`, offers download
- `[Generate Exception Report]` → runs `exception_report`, offers download
- Each generation logs an `OUTPUT_GENERATED` AuditEvent

**Tab 6 — Audit Trail**
- `st.dataframe` of full `audit_trail` list
- Columns: event_id | timestamp | event_type | field_id | before | after | reviewer | reason | version
- `[Export Audit Trail CSV]` download button

---

## Deliverables Checklist

| Item | When |
|------|------|
| `store/schemas.py` agreed with Person A | Day 1, 9AM |
| `store/mock_store.py` (fixture) | Day 1, AM |
| `store/store_reader.py` (read + update) | Day 1, AM |
| `compliance/rating_utils.py` | Day 1, PM |
| `compliance/policy_engine.py` all 7 rules | Day 1, PM |
| `outputs/excel_generator.py` all 3 sheets | Day 2, AM |
| `outputs/word_generator.py` all 12 sections | Day 2, AM |
| `outputs/exception_report.py` | Day 2, AM |
| `ui/app.py` all 6 tabs (or `generate_outputs.py` CLI) | Day 2, PM |
| Integration with real store from Person A | Day 2, AM |

---

## Demo Responsibilities (Person B leads)

Walk through these 6 scenarios in the demo:

1. **Table extraction validation** — open Excel Sheet 2, show peer comparison table extracted from RHP p.151 side-by-side
2. **Valuation calculation** — click P/E metric in Tab 3 → show formula `700 / 8.882 = 78.83x` + source page
3. **Policy limit check** — show Tab 3 compliance: Market Cap ₹4,009.75 Cr ≥ ₹2,000 Cr → PASS with clause "Sec 3.2"
4. **Source conflict resolution** — show EX-002 in exception report: price band conflict flag → both sources agree → no action
5. **Reviewer override** — in Tab 2, edit GMP field → enter reason "Updated per 2026-10-16 InvestorGain snapshot" → show AuditEvent in Tab 6
6. **Clear separation** — open Word IC Note → show `[EXTRACTED]` / `[CALCULATED]` / `[AI-GENERATED]` labels per section

---

## Cut Priority (if running out of time)

1. ~~Streamlit UI~~ → use `generate_outputs.py` CLI: `python generate_outputs.py --store store/extraction_store.json`
2. ~~Word footnotes~~ → use inline `[Source: file, p.N]` brackets instead
3. ~~Excel charts~~ → tables only, skip charts
4. ~~All 7 compliance rules~~ → implement 4 critical ones (rating, market cap, 3yr profit, free float)
5. ~~Peer comparison in Word~~ → paste table from Excel Sheet 2

**Never cut:**
- Source citation on every cell in Excel
- `[EXTRACTED]` / `[CALCULATED]` / `[AI-GENERATED]` labels in Word
- All compliance rule statuses with policy clause references
- Audit trail on every reviewer override
- Exception report with EX-NNN references
