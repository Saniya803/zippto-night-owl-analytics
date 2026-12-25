# Zippto Night Owl — Day 2 execution guide

This archive contains CODE ONLY, not the raw data or computed order-level files. It is intended to be merged into your existing zippto-night-owl-analytics folder. Do not replace your Day 1 notebook, raw files, Git folder, README or existing work. Review the files before overwriting empty placeholders.

## 0. Prepare
1. Extract the ZIP to a temporary folder and copy the contents into your existing project root so there is exactly one src/, notebook/, sql/, dashboard/ folder. Replace existing empty placeholders only. The minimal requirements.txt replaces your Windows-specific pip freeze for deployment, if you approve; keep a local backup outside the repo.
2. Open the VS Code terminal in the existing project. Verify:
   - Get-Location
   - Test-Path .\data\raw\orders.csv
   - python --version
   - python -m pip install -r requirements.txt
3. Add data/processed/ to the root .gitignore. Keep data/raw/ and .venv/ ignored. Never add raw/processed data to the public repository unless the organizer permits redistribution. Clear row-level notebook outputs before committing. Aggregate report tables can be committed after reviewing them.
4. Import the correct virtual-environment kernel in VS Code. Run notebooks 02, 03, 04, 05 in order. Alternatively run the four module commands below in PowerShell. Do not run both approaches unnecessarily.

## M1: Data cleaning
Read src/data_loader.py and src/cleaning.py, then run notebook/02_data_cleaning.ipynb OR:
    python -m src.cleaning

Output: data/processed/clean_orders.parquet, refunds.parquet and reports/data_quality/cleaning_audit.csv.

Expected reconciliation:
- 340,249 raw rows
- 1,133 identical duplicate rows + 2,569 normalized-ID duplicates = 3,702 removed
- 336,547 unique event rows
- 900 unique test events excluded (917 test flags initially)
- 335,647 non-test rows
- 8,661 cancelled and 10,005 linked refund events
- 316,981 delivered orders
- 102,224 raw UTC rows; 13 raw city spellings become 4, with 102,359 rows requiring normalization.
All refunds link via the -R suffix; raw data is unchanged.

Commit:
    git add src/data_loader.py src/cleaning.py notebook/02_data_cleaning.ipynb reports/data_quality/cleaning_audit.csv .gitignore requirements.txt
    git commit -m "Validate and clean Zippto transaction data"
    git push origin main

## M2: Unit economics
Read src/economics.py then run notebook/03_unit_economics.ipynb OR:
    python -m src.economics

Outputs: orders_economics.parquet, store_night_calendar.parquet, store_cost_allocations.parquet, reports/unit_economics_by_city.csv and reports/unit_economics_by_hour.csv.
Cost sheet: 22% of (GMV-discount) + delivery fee; minus rider/packaging and complete night-store costs. 896 store-nights × ₹2,300 = ₹2,060,800 (no empty store-nights in the actual data, but the ledger supports them). Night ₹-21.52/order and day ₹97.17/order. Refund sensitivity: night ₹-24.36 and day ₹94.88.

Commit:
    git add src/economics.py notebook/03_unit_economics.ipynb reports/unit_economics_by_city.csv reports/unit_economics_by_hour.csv
    git commit -m "Build complete night store cost and unit economics model"
    git push origin main

## M3: Official SQL answers
Read sql/business_questions.sql and src/business_analysis.py, run notebook/04_business_analysis.ipynb OR:
    python -m src.business_analysis
Open reports/answer_table.csv. Verify each query runs, each question has a result, and that the results match those in the notebook.

Expected:
Q1 316,981; Q2 net GMV rank in INR: Bengaluru 32,123,771.74; Mumbai 29,164,027.49; Gurugram 17,017,372.66; Hyderabad 16,815,852.52.
Q3 29,343 of 173,726 orders = 16.8904%.
Q4 AOV: Night ₹475.08, Day ₹575.30.
Q5 on-time: Night 80.3122%, Day 66.5840%.
Q6 margin: Night -₹21.52, Day ₹97.17 (literal cost-sheet formula).
Q7 Hyderabad -₹52.14/night order.
Q8 7,687 of 8,968 = 85.7159%.
Q9 refund rates: Night 2.7188%, Day 1.8104%.
Q10 3,702 duplicates; Q11 102,224 raw UTC stamps.
Q12 free 15,754/21,098 = 0.746706; control 13,589/20,902 = 0.650129; lift 14.855%.

Commit:
    git add src/business_analysis.py sql/business_questions.sql notebook/04_business_analysis.ipynb reports/answer_table.csv
    git commit -m "Answer all 12 business questions with executable SQL"
    git push origin main

## M4: Experiment
Read src/experiment.py. Run notebook/05_experiment_analysis.ipynb OR:
    python -m src.experiment
Review reports/experiment_*.csv. Treatment frequency lift +14.855%, absolute difference +0.09658 orders/user, 95% CI [0.06696,0.12619], p=1.64e-10. Conversion difference +0.353 percentage points, p=0.377. AOV difference +₹0.99, p=0.708. Variable margin per assigned user -₹12.48 treatment-control, 95% CI [-14.16,-10.80]. Sample ratio p=0.339; city balance p=0.492; prior active-rate imbalance p=0.00173. Adjusted sensitivity confirms the frequency and variable-margin results. Week 9 lift +36.57%; week 16 -0.03%, near zero. Test the decline using novelty difference, not only endpoint significance. Do not infer the launch itself caused growth.

Commit:
    git add src/experiment.py notebook/05_experiment_analysis.ipynb reports/experiment_*.csv docs/day2_methodology.md
    git commit -m "Analyze randomized free-delivery experiment and novelty effect"
    git push origin main

## Validation and M5: Dashboard
Run:
    python -m src.validate_day2
    python -m streamlit run dashboard/app.py
The first command verifies the SQL reconciliations and simulates a full zero-order city-night. The local dashboard should open at localhost:8501; if it does not open automatically, use the terminal's Local URL. Test each page, default weeks 9–16, city filters, Night/Day, hour/week/experiment-group filters and drill-downs. With Night only: 29,343 orders, net GMV ₹13,561,155.98, AOV ₹475.08, margin -₹21.52/order, repeat rate 85.72%, on-time 80.31%. Test an empty selection too.

Commit:
    git add dashboard/app.py src/validate_day2.py DAY2_START_HERE.md
    git commit -m "Build interactive Streamlit dashboard and verify core requirements"
    git push origin main

Streamlit uses the local raw files on your computer. If missing during deployment, it attempts the organizer's original dataset ZIP (the URL is in src/data_loader.py). The official download must remain reachable by the cloud server; it has not been tested from Streamlit Community Cloud. If it fails, obtain organizer permission before uploading any raw or processed data. No paid domain required. Day 3: deploy publicly, verify incognito and uptime, finish bonus features and CFO/report/AI judgment.

## Study for the walkthrough
Explain duplicate ID vs exact row, the -R refund suffix, UTC conversion, why 04:00 is day, why fixed-cost ledger needs a calendar, why zero-order assigned users matter, why confidence intervals are based on independent customers rather than orders, and why treatment can increase orders yet decrease contribution. Review docs/day2_methodology.md and make sure you can reproduce every result before submission.
