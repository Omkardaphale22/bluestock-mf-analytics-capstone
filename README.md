# Bluestock Fintech - Mutual Fund Analytics Capstone

End-to-end MF analytics platform: ETL -> SQLite -> EDA -> risk metrics -> dashboard.

## Status
- [x] Day 1 - Project setup + data ingestion
- [ ] Day 2 - Cleaning + SQL DB
- [ ] Day 3 - EDA
- [ ] Day 4 - Performance analytics
- [ ] Day 5 - Dashboard
- [ ] Day 6 - Advanced analytics
- [ ] Day 7 - Report + deck

## Setup
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Day 1 usage
```bash
python scripts/data_ingestion.py     # profiles 10 CSVs, validates AMFI codes -> reports/data_quality_report.txt
python scripts/live_nav_fetch.py     # fetches live NAV for 6 schemes from mfapi.in -> data/raw/live_nav_<code>.csv
```

## Structure
```
data/raw/        original CSVs (+ live_nav_*.csv)
data/processed/  cleaned CSVs
data/db/         SQLite DB (git-ignored)
notebooks/  scripts/  sql/  dashboard/  reports/
```
Data: AMFI India, mfapi.in, NSE/BSE public data. Educational use only; not financial advice.
