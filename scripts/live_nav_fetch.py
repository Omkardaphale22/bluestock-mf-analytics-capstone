"""Day 1 - Fetch live NAV history from mfapi.in and save as raw CSVs.

Usage:
    python scripts/live_nav_fetch.py            # HDFC Top 100 + 5 bluechip schemes
    python scripts/live_nav_fetch.py 125497     # specific scheme code(s)

API: GET https://api.mfapi.in/mf/{scheme_code}  (JSON, no auth)
Output: data/raw/live_nav_{code}.csv  (columns: date, nav, scheme_code, scheme_name, fund_house)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
BASE_URL = "https://api.mfapi.in/mf/{code}"

SCHEMES = {
    "125497": "HDFC Top 100 (Direct)",
    "119551": "SBI Bluechip",
    "120503": "ICICI Bluechip",
    "118632": "Nippon Large Cap",
    "119092": "Axis Bluechip",
    "120841": "Kotak Bluechip",
}


def fetch_nav(code: str, retries: int = 3, timeout: int = 30) -> pd.DataFrame:
    """Fetch full NAV history for one scheme and return a clean DataFrame."""
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(BASE_URL.format(code=code), timeout=timeout)
            resp.raise_for_status()
            payload = resp.json()
            records = payload.get("data", [])
            if not records:
                raise ValueError(f"No NAV data returned for scheme {code}")
            meta = payload.get("meta", {})
            df = pd.DataFrame(records)
            df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
            df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
            df = df.dropna(subset=["date", "nav"]).sort_values("date").reset_index(drop=True)
            df["scheme_code"] = str(meta.get("scheme_code", code))
            df["scheme_name"] = meta.get("scheme_name", "")
            df["fund_house"] = meta.get("fund_house", "")
            return df
        except (requests.RequestException, ValueError, KeyError) as exc:
            last_err = exc
            print(f"  [attempt {attempt}/{retries}] {code}: {exc}")
            time.sleep(2 * attempt)
    raise RuntimeError(f"Failed to fetch scheme {code}") from last_err


def main(codes: list[str]) -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    failures = []
    for code in codes:
        label = SCHEMES.get(code, code)
        print(f"Fetching {code} ({label}) ...")
        try:
            df = fetch_nav(code)
        except RuntimeError as exc:
            print(f"  FAILED: {exc.__cause__ or exc}")
            failures.append(code)
            continue
        out = RAW_DIR / f"live_nav_{code}.csv"
        df.to_csv(out, index=False)
        print(f"  saved {len(df):,} rows ({df['date'].min().date()} -> {df['date'].max().date()}) "
              f"-> {out.relative_to(ROOT)}")
        time.sleep(0.5)  # be polite to the free API
    if failures:
        print(f"\nFailed codes: {failures}")
        return 1
    print(f"\nDone. {len(codes)} scheme(s) saved to {RAW_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or list(SCHEMES)))
