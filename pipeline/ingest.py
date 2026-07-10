"""Ingest CMS Medicare Part D "Spending by Drug" data from the data.cms.gov Data API.

Flow:
  1. Discover the current dataset UUID from the CMS data catalog (data.json).
  2. Page through the Data API (JSON) with retry/exponential backoff.
  3. Write the full raw extract to data/raw/part_d_spending_by_drug.csv (gitignored)
     plus a manifest (dataset id, title, modified date, row count, timestamp).

Usage:
  python pipeline/ingest.py                # full download
  python pipeline/ingest.py --make-sample  # also refresh the committed 200-row sample
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

CATALOG_URL = "https://data.cms.gov/data.json"
DATASET_TITLE = "Medicare Part D Spending by Drug"
PAGE_SIZE = 5000
MAX_RETRIES = 5
BACKOFF_BASE_SECONDS = 2.0

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw"
SAMPLE_DIR = REPO_ROOT / "data" / "sample"
RAW_CSV = RAW_DIR / "part_d_spending_by_drug.csv"
MANIFEST = RAW_DIR / "manifest.json"
SAMPLE_CSV = SAMPLE_DIR / "sample.csv"
SAMPLE_ROWS = 200


def _get_with_retry(url: str, **kwargs) -> requests.Response:
    """GET with exponential backoff on transient failures."""
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(url, timeout=120, **kwargs)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            resp.raise_for_status()
            return resp
        except (requests.RequestException, ValueError) as exc:
            last_exc = exc
            wait = BACKOFF_BASE_SECONDS * (2**attempt)
            print(f"  retry {attempt + 1}/{MAX_RETRIES} after {wait:.0f}s ({exc})")
            time.sleep(wait)
    raise RuntimeError(f"Failed to fetch {url} after {MAX_RETRIES} retries") from last_exc


def discover_dataset(title: str = DATASET_TITLE) -> dict:
    """Find the dataset in the CMS catalog and return its latest API distribution.

    The catalog lists one entry per dataset; the first API distribution is the
    most recent data-year vintage.
    """
    print(f"Discovering '{title}' via {CATALOG_URL} ...")
    catalog = _get_with_retry(CATALOG_URL).json()
    for dataset in catalog["dataset"]:
        if dataset.get("title") != title:
            continue
        api_dists = [
            d for d in dataset.get("distribution", []) if d.get("format") == "API"
        ]
        if not api_dists:
            break
        latest = api_dists[0]
        access_url = latest["accessURL"].split("?")[0]
        uuid = access_url.rstrip("/").split("/dataset/")[1].split("/")[0]
        info = {
            "dataset_title": dataset["title"],
            "dataset_uuid": uuid,
            "api_url": access_url,
            "modified": dataset.get("modified"),
            "temporal": latest.get("temporal"),
            "landing_page": dataset.get("landingPage"),
        }
        print(f"  found uuid={uuid} modified={info['modified']} temporal={info['temporal']}")
        return info
    raise RuntimeError(f"Dataset '{title}' not found in CMS catalog")


def download_all_rows(api_url: str) -> list[dict]:
    """Page through the Data API until an empty/short page is returned."""
    rows: list[dict] = []
    offset = 0
    while True:
        url = f"{api_url}?size={PAGE_SIZE}&offset={offset}"
        page = _get_with_retry(url).json()
        if not page:
            break
        rows.extend(page)
        print(f"  fetched {len(page):,} rows (total {len(rows):,})")
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def make_sample(rows: list[dict], n: int = SAMPLE_ROWS) -> list[dict]:
    """Deterministic sample: top-N drug-level rows by latest-year total spend.

    Keeps the sample analytically interesting (the drugs that matter) and stable
    across refreshes. Only 'Overall' rows (drug-level totals) are sampled so the
    sample-mode pipeline exercises the same grain as the full run.
    """
    years = sorted(
        {
            k.rsplit("_", 1)[1]
            for k in rows[0]
            if k.startswith("Tot_Spndng_") and k.rsplit("_", 1)[1].isdigit()
        }
    )
    latest_col = f"Tot_Spndng_{years[-1]}"
    overall = [r for r in rows if r.get("Mftr_Name") == "Overall"]
    overall.sort(key=lambda r: float(r.get(latest_col) or 0), reverse=True)
    return overall[:n]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--make-sample",
        action="store_true",
        help="also refresh the committed 200-row sample (data/sample/sample.csv)",
    )
    args = parser.parse_args()

    info = discover_dataset()
    print(f"Downloading full dataset (page size {PAGE_SIZE}) ...")
    rows = download_all_rows(info["api_url"])
    if not rows:
        sys.exit("No rows returned — aborting.")

    write_csv(rows, RAW_CSV)
    print(f"Wrote {len(rows):,} rows -> {RAW_CSV}")

    manifest = {
        **info,
        "row_count": len(rows),
        "columns": list(rows[0].keys()),
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_csv": str(RAW_CSV.relative_to(REPO_ROOT)),
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2))
    print(f"Wrote manifest -> {MANIFEST}")

    if args.make_sample:
        sample = make_sample(rows)
        write_csv(sample, SAMPLE_CSV)
        print(f"Wrote {len(sample)}-row sample -> {SAMPLE_CSV}")


if __name__ == "__main__":
    main()
