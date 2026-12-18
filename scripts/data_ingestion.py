"""Day 1 - Load all 10 provided CSV datasets, profile them, and validate AMFI codes.

Usage:
    python scripts/data_ingestion.py

Outputs:
    reports/data_quality_report.txt   (full console output + data quality summary)
"""
from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
REPORT_PATH = ROOT / "reports" / "data_quality_report.txt"

DATASETS = {
    "fund_master": "01_fund_master.csv",
    "nav_history": "02_nav_history.csv",
    "aum_by_fund_house": "03_aum_by_fund_house.csv",
    "monthly_sip_inflows": "04_monthly_sip_inflows.csv",
    "category_inflows": "05_category_inflows.csv",
    "industry_folio_count": "06_industry_folio_count.csv",
    "scheme_performance": "07_scheme_performance.csv",
    "investor_transactions": "08_investor_transactions.csv",
    "portfolio_holdings": "09_portfolio_holdings.csv",
    "benchmark_indices": "10_benchmark_indices.csv",
}

# amfi_code must stay text: leading zeros / joins across files depend on it.
DTYPES = {"amfi_code": "string"}


def load_all(raw_dir: Path = RAW_DIR) -> dict[str, pd.DataFrame]:
    """Load every dataset into a dict of DataFrames."""
    data = {}
    for name, fname in DATASETS.items():
        path = raw_dir / fname
        if not path.exists():
            raise FileNotFoundError(f"Missing dataset: {path}")
        cols = pd.read_csv(path, nrows=0).columns
        dtype = {c: t for c, t in DTYPES.items() if c in cols}
        data[name] = pd.read_csv(path, dtype=dtype)
    return data


def profile(name: str, df: pd.DataFrame) -> list[str]:
    """Print shape/dtypes/head and return a list of anomaly notes."""
    print("=" * 80)
    print(f"{name}  ->  shape = {df.shape}")
    print("-" * 80)
    print("dtypes:")
    print(df.dtypes.to_string())
    print("\nhead():")
    print(df.head().to_string())
    print()

    notes = []
    nulls = df.isna().sum()
    for col, n in nulls[nulls > 0].items():
        notes.append(f"{name}.{col}: {n} null values ({n / len(df):.1%})")
    dups = int(df.duplicated().sum())
    if dups:
        notes.append(f"{name}: {dups} fully duplicated rows")
    return notes


def dataset_specific_checks(data: dict[str, pd.DataFrame]) -> list[str]:
    """Targeted sanity checks per dataset."""
    notes = []

    nav = data["nav_history"]
    if (nav["nav"] <= 0).any():
        notes.append(f"nav_history: {(nav['nav'] <= 0).sum()} non-positive NAV values")
    dup_keys = int(nav.duplicated(["amfi_code", "date"]).sum())
    if dup_keys:
        notes.append(f"nav_history: {dup_keys} duplicate (amfi_code, date) keys")
    nav_dates = pd.to_datetime(nav["date"], errors="coerce")
    if nav_dates.isna().any():
        notes.append(f"nav_history: {nav_dates.isna().sum()} unparseable dates")
    else:
        print(f"nav_history date range: {nav_dates.min().date()} -> {nav_dates.max().date()}")
        weekend = int((nav_dates.dt.dayofweek >= 5).sum())
        if weekend:
            notes.append(f"nav_history: {weekend} rows fall on weekends")
        per_fund = nav.groupby("amfi_code").size()
        if per_fund.nunique() > 1:
            notes.append(
                f"nav_history: uneven rows per fund (min {per_fund.min()}, max {per_fund.max()})"
            )

    tx = data["investor_transactions"]
    if (tx["amount_inr"] <= 0).any():
        notes.append(f"investor_transactions: {(tx['amount_inr'] <= 0).sum()} amounts <= 0")
    print("transaction_type values:", sorted(tx["transaction_type"].dropna().unique()))
    print("kyc_status values:", tx["kyc_status"].value_counts(dropna=False).to_dict())
    print("city_tier values:", sorted(tx["city_tier"].dropna().unique()))
    print("unique investors:", tx["investor_id"].nunique(), "| unique states:", tx["state"].nunique())
    tx_dates = pd.to_datetime(tx["transaction_date"], errors="coerce")
    if tx_dates.isna().any():
        notes.append(f"investor_transactions: {tx_dates.isna().sum()} unparseable dates")

    perf = data["scheme_performance"]
    neg_sharpe = int((perf["sharpe_ratio"] < 0).sum())
    if neg_sharpe:
        notes.append(f"scheme_performance: {neg_sharpe} schemes with negative Sharpe ratio")
    er = data["fund_master"]["expense_ratio_pct"]
    if ((er < 0.1) | (er > 2.5)).any():
        notes.append("fund_master: expense_ratio_pct outside 0.1-2.5% range")

    bench = data["benchmark_indices"]
    print("benchmark indices:", sorted(bench["index_name"].unique()))
    return notes


def validate_amfi_codes(data: dict[str, pd.DataFrame]) -> list[str]:
    """Cross-check AMFI codes across all datasets that carry them."""
    master = set(data["fund_master"]["amfi_code"])
    notes = []
    print("=" * 80)
    print("AMFI CODE VALIDATION")
    print("-" * 80)
    print(f"fund_master: {len(master)} unique codes ({len(data['fund_master'])} rows)")

    equity = set(data["fund_master"].loc[data["fund_master"]["category"] == "Equity", "amfi_code"])
    for name in ("nav_history", "scheme_performance", "investor_transactions", "portfolio_holdings"):
        codes = set(data[name]["amfi_code"].dropna())
        # Equity holdings are only expected for equity schemes (debt/liquid/gilt have none).
        expected = equity if name == "portfolio_holdings" else master
        missing_in_ds = expected - codes
        orphan = codes - master
        if name == "portfolio_holdings":
            print(f"  (portfolio_holdings checked against {len(equity)} equity schemes; "
                  f"{len(master - equity)} debt schemes have no equity holdings by design)")
        status = "OK" if not missing_in_ds and not orphan else "MISMATCH"
        print(f"{name:<24} codes={len(codes):<3} master-not-in-dataset={len(missing_in_ds):<3} "
              f"dataset-not-in-master={len(orphan):<3} [{status}]")
        if missing_in_ds:
            notes.append(
                f"AMFI codes in fund_master but absent from {name}: {sorted(missing_in_ds)}"
            )
        if orphan:
            notes.append(f"AMFI codes in {name} but absent from fund_master: {sorted(orphan)}")
    return notes


def explore_fund_master(master: pd.DataFrame) -> None:
    """Task 6 - unique fund houses, categories, sub-categories, risk grades."""
    print("=" * 80)
    print("FUND MASTER EXPLORATION")
    print("-" * 80)
    for col in ("fund_house", "category", "sub_category", "plan", "risk_category",
                "sebi_category_code", "benchmark"):
        vals = sorted(master[col].dropna().unique())
        print(f"\n{col} ({len(vals)}): {vals}")
    print("\nSchemes per fund house:")
    print(master["fund_house"].value_counts().to_string())
    print("\nSub-category x risk grade:")
    print(pd.crosstab(master["sub_category"], master["risk_category"]).to_string())
    print("\nAMFI code structure: 6-digit numeric IDs; consecutive codes (e.g. "
          "119551 Regular / 119552 Direct) usually denote plan variants of the same scheme.")
    print("Code length distribution:",
          {int(k): int(v) for k, v in master["amfi_code"].str.len().value_counts().items()})


def main() -> int:
    buf = io.StringIO()

    class Tee(io.TextIOBase):
        def write(self, s):
            sys.__stdout__.write(s)
            buf.write(s)
            return len(s)

    with redirect_stdout(Tee()):
        data = load_all()
        notes: list[str] = []
        for name, df in data.items():
            notes += profile(name, df)
        explore_fund_master(data["fund_master"])
        print("=" * 80)
        print("DATASET-SPECIFIC CHECKS")
        print("-" * 80)
        notes += dataset_specific_checks(data)
        notes += validate_amfi_codes(data)

        print("=" * 80)
        print("DATA QUALITY SUMMARY")
        print("-" * 80)
        total_rows = sum(len(d) for d in data.values())
        print(f"Datasets loaded: {len(data)} | total rows: {total_rows:,}")
        if notes:
            print(f"{len(notes)} issue(s)/anomalie(s) found:")
            for n in notes:
                print(f"  - {n}")
        else:
            print("No anomalies found.")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(buf.getvalue(), encoding="utf-8")
    print(f"\nReport written to {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
