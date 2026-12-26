# Zippto Night Owl Analytics

A data analytics case study evaluating late-night grocery delivery profitability across four cities, the effectiveness of a randomized free-delivery experiment, customer behaviour and future demand.

## Analysis

- Audited data cleaning, IST timestamp normalization and refund linkage.
- Unit economics by city and hour, including the full store-night operating cost.
- Twelve business questions answered with executable DuckDB SQL.
- User-level experiment analysis, confidence intervals and novelty checks.
- Daytime behaviour, four-week forecasts, profitability scenarios and a SQL-backed question interface.

## Run locally

Python 3.11 or 3.12 is recommended. From the repository root:

```bash
python -m pip install -r requirements.txt
python -m src.data_loader --download
python -m src.cleaning
python -m src.economics
python -m src.business_analysis
python -m src.experiment
python -m src.bonus_analysis
python -m src.forecasting
python -m src.validate_day2
python -m streamlit run dashboard/app.py
```

The dashboard uses the original organizer-provided dataset in `data/raw/`, or retrieves the competition ZIP where available. Raw and processed records are not included in Git. Aggregated outputs are stored in `reports/`.

## Stack

Python, Pandas, NumPy, DuckDB, SciPy, Plotly, Streamlit and Jupyter.

## Project context

India AI Open — Data Analyst (Gen AI), Round 2. Study period: 3 Aug–22 Nov 2026. See `docs/analysis_methodology.md` for analytical definitions and assumptions.
## Executive findings

| Evidence | Result |
|---|---:|
| Clean delivered orders (all 16 weeks) | 316,981 |
| Post-launch night orders | 29,343 |
| Night margin per order (cost-sheet formula) | −₹21.52 |
| Day margin per order | ₹97.17 |
| Night frequency lift, free delivery vs control | +14.8550% |
| Variable contribution effect per assigned user | −₹12.48 |