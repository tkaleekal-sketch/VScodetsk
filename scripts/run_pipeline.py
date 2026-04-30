"""Pipeline orchestrator stub for OPTN lung transplant monthly automation."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import uuid


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run OPTN lung pipeline")
    parser.add_argument("--mode", choices=["monthly", "backfill"], default="monthly")
    parser.add_argument("--backfill-months", type=int, default=36)
    return parser.parse_args()


def build_run_metadata(mode: str, backfill_months: int) -> dict:
    run_timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
    return {
        "run_id": str(uuid.uuid4()),
        "run_timestamp_utc": run_timestamp,
        "mode": mode,
        "backfill_months": backfill_months if mode == "backfill" else 0,
        "status": "NOT_IMPLEMENTED",
        "message": "Collector/publisher modules are not implemented yet.",
    }


def main() -> None:
    args = parse_args()
    metadata = build_run_metadata(mode=args.mode, backfill_months=args.backfill_months)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
