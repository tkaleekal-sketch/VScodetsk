# OPTN Lung Transplant Automation

This repository automates monthly collection of lung-only transplant counts by center from OPTN reports, publishes results to Google Sheets, and emails a run summary.

## Immediate next steps

1. Create Google Cloud service account and enable Sheets + Gmail APIs.
2. Add required GitHub repository secrets.
3. Populate center list in `config/centers.yaml`.
4. Run backfill (`36` months) manually via GitHub Actions `workflow_dispatch`.
5. Enable monthly schedule on the 5th UTC.

## Required GitHub Secrets

- `GOOGLE_SERVICE_ACCOUNT_JSON`
- `SHEET_ID`
- `EMAIL_TO`

## Pipeline entrypoint

- `scripts/run_pipeline.py`

## Modes

- `monthly`: Pull current month/window update.
- `backfill`: Pull N historical months.
