# OPTN Lung Transplant Monthly Automation Plan

## 1) Confirmed requirements (from stakeholder)

- **Metric**: Lung-only transplants.
- **Source priority**: OPTN center report only.
- **Pilot centers (6 provided)**:
  1. University of Alabama Hospital (`ALUA-TX1`)
  2. Emory University Hospital (`GAEM-TX1`)
  3. AdventHealth Orlando (`FLFH-TX1`)
  4. Tampa General (`FLTG-TX1`)
  5. UF Health Shands Hospital (`FLUF-TX1`)
  6. Mayo Clinic Hospital (`FLSL-TX1`)
- **Google setup**: Google account available, but no service account and no target sheet yet.
- **Email recipient**: `awesomechris2005@gmail.com`.
- **Schedule timezone**: UTC.
- **Backfill**: 36 historical months.
- **Failure policy**: Send partial report if some centers fail; include failure summary.
- **Hosting**: GitHub Actions.
- **Security/compliance**: Public aggregate counts only; no additional PHI constraints.
- **Ops visibility**: Simple status/history dashboard required.
- **Budget**: Low-cost.

---

## 2) Feasibility and recommendation

### Feasibility: **High**

This is a good fit for a low-cost monthly automation because:
- Scope is modest for the pilot (6 centers currently listed).
- Data is public and tabular from a single primary source.
- Monthly cadence allows resilient retry/recovery and light infrastructure.
- GitHub Actions + Google Sheets + Gmail API is essentially zero infrastructure cost.

### Recommended architecture

- **Collector**: Python + Playwright for OPTN form-driven retrieval.
- **Parser/Normalizer**: Python + pandas.
- **Storage/Reporting**: Google Sheets (source-of-truth for stakeholders).
- **Notification**: Gmail API email with summary + CSV attachment.
- **Orchestration**: GitHub Actions scheduled workflow on the 5th UTC.
- **Observability**: run history tab in Sheet + JSON artifacts from Actions.

---

## 3) Stepwise implementation pathway (specific)

## Phase A — Bootstrap and credentials (Day 1)

1. Create Google Cloud project (or reuse existing personal project).
2. Enable APIs:
   - Google Sheets API
   - Gmail API
3. Create service account and JSON key.
4. Create target Google Sheet with these tabs:
   - `monthly_counts`
   - `run_history`
   - `errors`
   - `center_config`
5. Share the sheet with the service account email as **Editor**.
6. Store secrets in GitHub repository secrets:
   - `GOOGLE_SERVICE_ACCOUNT_JSON` (full JSON, base64 or raw multiline)
   - `EMAIL_TO=awesomechris2005@gmail.com`
   - `SHEET_ID=<google_sheet_id>`

## Phase B — Data collection script (Days 2–4)

Build `scripts/collect_optn_lung.py`:

- Input:
  - center code list (from `center_config` tab or local YAML)
  - date range (backfill mode or monthly mode)
- Behavior:
  - open OPTN report page with Playwright
  - set report filters (organ = lung, center, date range)
  - submit and extract table values
  - capture center/month/count rows
- Output:
  - standardized CSV in `artifacts/`:
    - `center_code,center_name,year_month,lung_tx_count,source,pulled_at_utc,run_id`

### Robustness details
- Use explicit waits and selector retries.
- Write per-center error handling so one center failure does not fail entire run.
- Log raw page state (or screenshot) on failure for debugging.

## Phase C — Validation and quality checks (Day 5)

Build `scripts/validate.py`:

- Checks:
  - no duplicate `(center_code, year_month)`
  - all counts are integers >= 0
  - all requested centers attempted
  - at least one row for run (else hard fail)
- Produce summary object:
  - success_count / total_centers
  - failed_centers list
  - rows_written

Policy mapping:
- If some centers fail but at least one center succeeded => **partial success**.
- If all centers fail => **run failure**.

## Phase D — Google Sheets writer (Day 6)

Build `scripts/publish_sheets.py`:

- Upsert strategy:
  - key = `(center_code, year_month)`
  - overwrite existing key rows, append new ones
- Write operations:
  - `monthly_counts`: cleaned fact table
  - `run_history`: run metadata
  - `errors`: center-level failure records
- Add computed fields for dashboarding:
  - `% centers succeeded`
  - run status (`SUCCESS`, `PARTIAL`, `FAILED`)

## Phase E — Email reporting (Day 6)

Build `scripts/send_email.py`:

Email subject examples:
- `OPTN Lung Monthly Report - SUCCESS - 2026-05-05 UTC`
- `OPTN Lung Monthly Report - PARTIAL - 2026-05-05 UTC`

Email body includes:
- run_id and timestamp
- centers requested vs succeeded
- failed centers (if any)
- rows written
- link to Google Sheet

Attach run CSV and optional error CSV.

## Phase F — GitHub Actions schedule and runbook (Day 7)

Create workflow `.github/workflows/monthly_lung.yml`:

- Schedule: `0 6 5 * *` (5th day, 06:00 UTC; adjust as desired)
- Steps:
  1. checkout
  2. setup python
  3. install dependencies
  4. run collector
  5. run validation
  6. publish to sheets
  7. send email
  8. upload artifacts

Add manual trigger (`workflow_dispatch`) with inputs:
- mode: `monthly | backfill`
- backfill_months (default 36)

---

## 4) Data model and sheet schema

### `monthly_counts`
- `center_code`
- `center_name`
- `year_month` (YYYY-MM)
- `lung_tx_count`
- `source` (always `OPTN`)
- `pulled_at_utc`
- `run_id`

### `run_history`
- `run_id`
- `run_timestamp_utc`
- `mode` (`monthly`/`backfill`)
- `requested_centers`
- `succeeded_centers`
- `failed_centers_count`
- `rows_written`
- `status`

### `errors`
- `run_id`
- `center_code`
- `error_stage`
- `error_message`
- `timestamp_utc`

### `center_config`
- `center_code`
- `center_name`
- `active` (`TRUE/FALSE`)

---

## 5) Rollout plan

1. **Week 1**: Implement scripts + configure Google + first manual run.
2. **Week 1 end**: Backfill 36 months and verify sample months manually.
3. **Week 2**: Enable scheduled monthly run and alerting.
4. **Week 2+**: Expand center list from 6 to 15 then all active lung centers.

---

## 6) Budget-oriented choices (low cost)

- GitHub Actions as scheduler/runner (free tier likely sufficient).
- Google Sheets as stakeholder datastore (no DB needed initially).
- Gmail API for direct report email.
- No paid orchestration or BI tool in phase 1.

---

## 7) Open items to finalize before coding

1. Confirm exact monthly execution time (UTC hour/minute).
2. Confirm if script should retry automatically later the same day on partial failure.
3. Confirm desired email subject/body format preference.
4. Confirm whether to include a second recipient as backup.
5. Confirm if center list should be managed in-sheet (`center_config`) from day 1.

---

## 8) Suggested repository structure

```text
.
├── scripts/
│   ├── collect_optn_lung.py
│   ├── validate.py
│   ├── publish_sheets.py
│   ├── send_email.py
│   └── run_pipeline.py
├── config/
│   └── centers.yaml
├── artifacts/
├── .github/workflows/
│   └── monthly_lung.yml
├── requirements.txt
└── README.md
```

