"""Collect lung-only transplant counts from OPTN report pages using Playwright.

This module is built for resilient automation with per-center error handling and CSV output.
Selectors and report URL are configurable through CLI args for easier maintenance if OPTN UI changes.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import yaml
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


@dataclass
class Center:
    code: str
    name: str
    active: bool = True


@dataclass
class Selectors:
    organ_dropdown: str
    center_dropdown: str
    start_date_input: str
    end_date_input: str
    submit_button: str
    table_rows: str
    month_cell: str
    count_cell: str


DEFAULT_SELECTORS = Selectors(
    organ_dropdown="select[name='organ']",
    center_dropdown="select[name='center']",
    start_date_input="input[name='startDate']",
    end_date_input="input[name='endDate']",
    submit_button="button[type='submit']",
    table_rows="table tbody tr",
    month_cell="td:nth-child(1)",
    count_cell="td:nth-child(2)",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect OPTN lung transplant center counts")
    parser.add_argument("--report-url", required=True, help="OPTN report URL")
    parser.add_argument("--centers-file", default="config/centers.yaml")
    parser.add_argument("--months", type=int, default=36)
    parser.add_argument("--out-dir", default="artifacts")
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--selectors-json", help="Optional JSON overriding CSS selectors")
    return parser.parse_args()


def load_centers(path: Path) -> list[Center]:
    data = yaml.safe_load(path.read_text())
    centers = [Center(**c) for c in data.get("centers", [])]
    return [c for c in centers if c.active]


def compute_date_range(months: int) -> tuple[str, str]:
    today = dt.date.today()
    start_month = today.month - (months - 1)
    start_year = today.year
    while start_month <= 0:
        start_month += 12
        start_year -= 1
    start = dt.date(start_year, start_month, 1)
    end = dt.date(today.year, today.month, 1)
    return start.isoformat(), end.isoformat()


def merge_selectors(selectors_json: str | None) -> Selectors:
    if not selectors_json:
        return DEFAULT_SELECTORS
    raw = json.loads(selectors_json)
    merged = DEFAULT_SELECTORS.__dict__ | raw
    return Selectors(**merged)


def normalize_month(text: str) -> str:
    clean = text.strip()
    match = re.search(r"(\d{4})[-/](\d{1,2})", clean)
    if match:
        year = int(match.group(1))
        month = int(match.group(2))
        return f"{year:04d}-{month:02d}"
    parsed = dt.datetime.strptime(clean[:7], "%Y-%m")
    return parsed.strftime("%Y-%m")


def to_int_count(text: str) -> int:
    digits = re.sub(r"[^0-9]", "", text)
    return int(digits) if digits else 0


def parse_rows(page, selectors: Selectors) -> list[tuple[str, int]]:
    rows = page.locator(selectors.table_rows)
    count = rows.count()
    parsed: list[tuple[str, int]] = []
    for idx in range(count):
        row = rows.nth(idx)
        month_text = row.locator(selectors.month_cell).inner_text().strip()
        value_text = row.locator(selectors.count_cell).inner_text().strip()
        parsed.append((normalize_month(month_text), to_int_count(value_text)))
    return parsed


def collect_for_center(page, report_url: str, center: Center, selectors: Selectors, start_date: str, end_date: str, timeout_ms: int) -> list[dict]:
    page.goto(report_url, timeout=timeout_ms)

    page.select_option(selectors.organ_dropdown, label="Lung")
    page.select_option(selectors.center_dropdown, label=center.name)
    page.fill(selectors.start_date_input, start_date)
    page.fill(selectors.end_date_input, end_date)
    page.click(selectors.submit_button)
    page.wait_for_selector(selectors.table_rows, timeout=timeout_ms)

    records = []
    for month, value in parse_rows(page, selectors):
        records.append(
            {
                "center_code": center.code,
                "center_name": center.name,
                "year_month": month,
                "lung_tx_count": value,
                "source": "OPTN",
            }
        )
    return records


def write_csv(path: Path, rows: Iterable[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main() -> int:
    args = parse_args()
    selectors = merge_selectors(args.selectors_json)
    centers = load_centers(Path(args.centers_file))
    start_date, end_date = compute_date_range(args.months)
    run_id = str(uuid.uuid4())
    pulled_at = dt.datetime.now(dt.timezone.utc).isoformat()

    success_rows: list[dict] = []
    error_rows: list[dict] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=args.headless)
        page = browser.new_page()
        page.goto(args.report_url, timeout=args.timeout_ms)

        for center in centers:
            try:
                records = collect_for_center(
                    page=page,
                    report_url=args.report_url,
                    center=center,
                    selectors=selectors,
                    start_date=start_date,
                    end_date=end_date,
                    timeout_ms=args.timeout_ms,
                )
                for row in records:
                    row["run_id"] = run_id
                    row["pulled_at_utc"] = pulled_at
                    success_rows.append(row)
            except (PlaywrightTimeoutError, ValueError) as exc:
                error_rows.append(
                    {
                        "run_id": run_id,
                        "center_code": center.code,
                        "center_name": center.name,
                        "error_type": exc.__class__.__name__,
                        "error_message": str(exc),
                        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                    }
                )

        browser.close()

    out_dir = Path(args.out_dir)
    data_csv = out_dir / f"lung_counts_{run_id}.csv"
    error_csv = out_dir / f"lung_errors_{run_id}.csv"

    write_csv(
        data_csv,
        success_rows,
        [
            "center_code",
            "center_name",
            "year_month",
            "lung_tx_count",
            "source",
            "pulled_at_utc",
            "run_id",
        ],
    )
    write_csv(
        error_csv,
        error_rows,
        [
            "run_id",
            "center_code",
            "center_name",
            "error_type",
            "error_message",
            "timestamp_utc",
        ],
    )

    summary = {
        "run_id": run_id,
        "report_url": args.report_url,
        "start_date": start_date,
        "end_date": end_date,
        "requested_centers": len(centers),
        "succeeded_centers": len({r["center_code"] for r in success_rows}),
        "failed_centers": len(error_rows),
        "rows": len(success_rows),
        "data_csv": str(data_csv),
        "error_csv": str(error_csv),
    }
    print(json.dumps(summary, indent=2))

    return 0 if success_rows else 2


if __name__ == "__main__":
    sys.exit(main())
