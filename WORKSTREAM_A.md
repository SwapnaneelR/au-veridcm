# Workstream A — Data Engine

**Owner:** Person A  
**Owns:** Ingestion → PDF Parsing → LLM Extraction → Formula Engine → Populates `ExtractionStore`

---

## Interface Contract (Day 1 Morning — agree with Person B before writing code)

Both engineers share `store/schemas.py`. Key schemas Person A produces:

- `ExtractedField` — every extracted value with source file, page, confidence score
- `CalculatedMetric` — every formula result with inputs and formula string
- `AnchorRecord` — one row per anchor investor
- `ExceptionRecord` — missing fields, conflicts, calc failures
- `DocumentMetadata` — ingested file inventory
- `ExtractionStore` — top-level container, serialized to `store/extraction_store.json`

**Person A delivers by Day 1 PM:** `store/mock_store.json` — hardcoded fixture with known Tonbo values so Person B can build outputs immediately without waiting for real extraction.

---

## Stack

```
pip install pymupdf pdfplumber python-docx openpyxl anthropic pydantic
```

| Component | Library |
|-----------|---------|
| PDF text extraction | `pymupdf` (fast) |
| Table extraction | `pdfplumber` (better for complex tables) |
| LLM extraction | Anthropic Claude API (`temperature=0`, `tool_use`) |
| Data store | JSON + Python dataclasses |
| Validation | `pydantic` v2 |

---

## A-1: Document Ingestion (Day 1, AM)

**File:** `ingestion/ingestor.py`

**`DocumentIngestor` class:**
- Accept file path → detect type (PDF / XLSX / DOCX / PPTX)
- Compute SHA-256 checksum, record ingestion timestamp
- Store `DocumentMetadata` in `ExtractionStore.documents`
- For PDFs: use `pymupdf` `get_text('dict')` → page-indexed `{page_num: str}`
- Flag pages with zero text blocks → `has_scanned_pages = True` → mark as `MANUAL_REVIEW` exception (skip OCR for 1-2 day scope)

**Priority input files:**

| File | Priority | Notes |
|------|----------|-------|
| `Tonbo imaging India limited RHP.pdf` | 1 (highest) | 554 pages |
| `Anchor Intimation Letter.pdf` | 3 | Anchor table |
| `Issue Information - NSE India.pdf` | 2 | Exchange data |
| `Rating Rationale.pdf` | 2 | Credit rating |
| `POSTANCHOR_PARAMETERS_TONBO.pdf` | 2 | Post-anchor params |
| `Equity_Investments_IPO_Extract.pdf` | 4 | Scanned — flag for manual review |
| `Capital Market Exposure as on Sep 2026.pptx` | 4 | Bank exposure data |

---

## A-2: PDF Parsing (Day 1, AM–PM)

**File:** `ingestion/pdf_parser.py`

### `RHPParser`

Targeted page ranges (do NOT parse all 554 pages with LLM — too slow/expensive):

| Section | Pages (approx) | What to extract |
|---------|----------------|-----------------|
| Cover page | 1–5 | Issuer name, price band, lot size, dates, BRLMs, registrar, exchange |
| Financial statements | 89–100 | P&L, Balance Sheet, Cash Flow — revenue, EBITDA, PAT, net worth, debt |
| KPI / valuation section | 138–155 | Valuation multiples, peer comparison table |
| Promoter background | 300–320 | Promoter names and bios |
| Risk factors | Risk section | Top 5 risks |
| Objects of issue | Early sections | Use of proceeds (OFS-only → flag as N/A) |

Use `pdfplumber` for financial tables (multi-column layouts). Use `pymupdf` for plain text sections. Return page-indexed dict: `{page_num: {"text": str, "tables": [list_of_dicts]}}`.

### `AnchorParser`

Parse `Anchor Intimation Letter.pdf`:
- Extract 7-page anchor investor table
- Columns: investor name, category, shares, allocation price, total amount, % of anchor
- Return `List[AnchorRecord]`

### `NSEParser`

Parse `Issue Information - NSE India.pdf` and `POSTANCHOR_PARAMETERS_TONBO.pdf`:
- Symbol, issue period, lot size, price range, face value, registrar, bid timings

---

## A-3: LLM Field Extraction (Day 1, PM — Day 2, AM)

**File:** `extraction/field_extractor.py`  
**File:** `extraction/prompts.py`

Use `claude-haiku-4-5` for speed (fall back to `claude-sonnet-4-6` for complex tables). `temperature=0`. Use `tool_use` to enforce JSON schema matching `ExtractedField`.

Each call: provide relevant page text as context + field definition + explicit instruction to return source page number. Return `null` + `confidence < 0.5` if not found.

### Field Groups (one Claude call per group)

**Group 1 — Issuer & Issue Details** (pages 1–5, 89)
- Issuer name, CIN, sector/industry, date of incorporation
- Issue type (Fresh / OFS / combo), fresh issue amount, OFS amount
- Face value, price band (lower/upper), lot size
- Issue open/close dates, listing date
- BRLMs, registrar, exchange listing

**Group 2 — Financial Information** (pages 89–100)
- Revenue from Operations: FY24, FY25, FY26, Q1FY27
- EBITDA: FY24, FY25, FY26
- PAT: FY24, FY25, FY26
- EPS (basic and diluted): FY26, Q1FY27
- Book value per share, net worth, total debt, cash & equivalents, net debt
- Operating cash flow FY26

**Group 3 — Valuation & Market Data** (pages 138–155)
- Post-issue shares outstanding
- Implied market cap at lower and upper band
- Enterprise value
- P/E (lower/upper), EV/EBITDA, Price/Book, EV/Sales at both bands
- Free float % post-issue

**Group 4 — Peer Comparison Table** (pages 150–155)
- Peer companies: Paras Defence, Data Patterns, Astra Microwave, Zen Technologies, BEL
- For each peer: P/E, EV/EBITDA, P/Book, revenue, PAT, market cap (as of snapshot date)

**Group 5 — Risk Factors**
- Top 5 key risks, 1-line summary each, with page citation

**Group 6 — Promoter Background** (pages 300–320)
- Promoter names, designations, brief bio (2–3 sentences each)

**Group 7 — Credit Rating**
- Rating: agency, rating, outlook, date of rating
- Source: `Rating Rationale.pdf`

**Group 8 — Anchor Aggregates** (computed in Python, no LLM)
- Total anchor shares, total anchor value (₹ Cr)
- Category breakdown: MF / Insurance / AIF / FPI / Other — shares, value, %
- Top-5 investors by allocation %
- Domestic institutional share %
- MF scheme count

### Confidence thresholds

| Confidence | Action |
|------------|--------|
| ≥ 0.85 | Store as-is |
| 0.60–0.84 | Store + add `LOW_CONFIDENCE` exception (`WARNING`) |
| < 0.60 | Store + add `MISSING` exception (`CRITICAL` for mandatory fields) |

---

## A-4: Conflict Detection (Day 2, AM)

**File:** `extraction/conflict_detector.py`

After all fields extracted, compare values for the same field across multiple sources.

Source priority (highest wins):
1. RHP (final regulatory version)
2. NSE/BSE exchange filing
3. Anchor intimation letter
4. Latest investment policy
5. Approved public snapshot

For each conflict: set `conflict_flag=True`, create `ExceptionRecord(type="CONFLICT")` with both values and both sources. Never silently resolve — always flag for reviewer.

**Tonbo-specific conflict to expect:**  
Price band appears in RHP, NSE document, and two price band advertisements — verify all match ₹665–₹700.

---

## A-5: Formula Engine (Day 2, AM)

**File:** `calculations/formula_engine.py`

All Python — no LLM. Each function returns `CalculatedMetric` with formula string, inputs dict, result. On bad inputs (None, division by zero, negative denominator) → return `CalculatedMetric` with `result=None`, `exception=reason` and create `ExceptionRecord(type="CALC_ERROR")`.

### Functions to implement

**Profitability**
```
ebitda_margin(ebitda, revenue)         → ebitda / revenue * 100
pat_margin(pat, revenue)               → pat / revenue * 100
cagr(start_val, end_val, years)        → (end/start)**(1/years) - 1
```

**Balance Sheet**
```
net_debt(total_debt, cash)             → total_debt - cash
debt_equity(total_debt, net_worth)     → total_debt / net_worth
roe(pat, avg_net_worth)                → pat / avg_net_worth * 100
```

**Valuation**
```
implied_market_cap(post_issue_shares, price)  → shares * price / 1e7   # INR crore
enterprise_value(market_cap_cr, net_debt_cr)  → market_cap + net_debt
pe_ratio(issue_price, diluted_eps)             → issue_price / diluted_eps
ev_ebitda(ev_cr, ebitda_cr)                   → ev / ebitda
price_to_book(issue_price, bvps)              → issue_price / bvps
ev_sales(ev_cr, revenue_cr)                   → ev / revenue
```

**Issue Mechanics**
```
free_float_pct(public_shares, total_post_issue_shares)  → public/total * 100
anchor_portion_pct(anchor_shares, total_qib_shares)     → anchor/qib * 100
stop_loss_price(acquisition_price, pct=0.05)            → acquisition * (1 - pct)
annualised_eps(quarterly_eps)                           → quarterly_eps * 4
```

**Investment Working Calculations**
```
total_outlay(shares_applied, price)                     → shares * price / 1e7  # INR crore
expected_allotment(qib_times_subscribed, applied_shares) → applied_shares / qib_times_subscribed
acquisition_price(total_cost, shares_allotted)          → total_cost / shares_allotted
```

**Anchor Aggregates** (computed from `List[AnchorRecord]`)
```
anchor_category_breakdown(records)   → {category: {shares, value_cr, pct}}
top_n_concentration(records, n)      → [{name, shares, value_cr, pct}] sorted by pct desc
domestic_institutional_share(records) → (MF + Insurance value) / total anchor value * 100
```

---

## A-6: Store Write + CLI Entry Point (Day 2, AM)

**File:** `store/store.py`  
**File:** `main.py`

### `store.py`
```python
def save(store: ExtractionStore, path: str) -> None:
    # Atomic write: write to .tmp then rename
    # json.dump(dataclasses.asdict(store), ...)

def load(path: str) -> ExtractionStore:
    # json.load → reconstruct dataclasses

def add_audit_event(store, event_type, field_id, before, after, reason, reviewer) -> None:
    # Append AuditEvent with uuid4 event_id, ISO timestamp, current version

def update_field(store, field_id, new_value, reviewer, reason) -> None:
    # Record before_value, update field, append AuditEvent, bump version if needed
```

### `main.py` — CLI entry point
```
python main.py --ipo-dir inputs/tonbo/
```

Pipeline:
1. Ingest all files in `--ipo-dir` → `DocumentMetadata` list
2. Parse each file (RHP, Anchor, NSE, Rating)
3. Run LLM extraction for all 8 field groups
4. Compute all formula metrics
5. Run conflict detection
6. Save `store/extraction_store.json`
7. Print summary: N fields extracted | N calcs | N exceptions | version

---

## Deliverables Checklist

| Item | When |
|------|------|
| `store/schemas.py` agreed with Person B | Day 1, 9AM |
| `store/mock_store.json` hardcoded fixture | Day 1, PM |
| `ingestion/ingestor.py` working | Day 1, AM |
| `ingestion/pdf_parser.py` (RHP + Anchor + NSE) | Day 1, PM |
| `extraction/field_extractor.py` all 8 groups | Day 2, AM |
| `calculations/formula_engine.py` all functions | Day 2, AM |
| `extraction/conflict_detector.py` | Day 2, AM |
| `store/store.py` (read + write) | Day 2, AM |
| `main.py` end-to-end pipeline | Day 2, AM |
| Real `store/extraction_store.json` from Tonbo files | Day 2, AM |

---

## Mock Store Values (commit Day 1 PM for Person B)

Hardcode these known Tonbo Imaging values so Person B can build immediately:

```
Issuer:          Tonbo Imaging India Limited
Sector:          Defence Electronics
Issue type:      OFS (100%)
Offer size:      ₹852.09 Cr
Price band:      ₹665 / ₹700
Lot size:        21 shares
Issue dates:     Oct 15–19, 2026
Listing:         NSE + BSE
BRLMs:           JM Financial Ltd, IIFL Capital Services Ltd

Revenue FY24:    ₹428.19 Cr
Revenue FY25:    ₹356.91 Cr (approx)
Revenue FY26:    ₹362.65 Cr
EBITDA FY26:     ₹104.62 Cr (28.85% margin)
PAT FY24:        ₹68.54 Cr
PAT FY25:        ₹72.76 Cr
PAT FY26:        ₹50.88 Cr
Diluted EPS:     ₹8.882 (FY26 annualized)
Net worth:       ~₹300 Cr (from balance sheet)

Post-issue shares:   57,282,143
Market cap (upper):  ₹4,009.75 Cr
P/E (upper band):    78.83x
EV/EBITDA:           ~38x (derive from EV calc)

Credit rating:   CRISIL BBB+/Stable
Free float:      ≥10% (OFS, promoter selling)

Anchor:          36,48,013 shares at ₹700 = ₹255.36 Cr
Top anchor MF:   SBI Infrastructure Fund
```

---

## Cut Priority (if running out of time)

1. ~~OCR for scanned docs~~ → mark `Equity_Investments_IPO_Extract.pdf` as `MANUAL_REVIEW`
2. ~~Group 5 risk factors~~ → hardcode top 3 from mock store
3. ~~Group 6 promoter bios~~ → extract names only, skip bios
4. ~~Conflict detector~~ → skip, manually note price band conflict in exception list

**Never cut:**
- Source page citation on every field
- Formula engine (100% deterministic, 0 LLM)
- Audit event on every write operation
- Mock store for Person B
