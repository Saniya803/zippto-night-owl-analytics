# Day 2: Methodology and reproducibility

## M1 — data cleaning
- Read all seven source files; preserve originals. created_ist is the normalized local timestamp, not a reinterpreted UTC label. Raw created_at is retained for audit.
- Count raw UTC timestamps before filtering. App timestamps are IST and legacy POS timestamps have the Z UTC suffix.
- First remove identical rows, then normalize source-specific representations and verify same-ID business fields agree. Deduplicate by original event ID, before changing refund IDs.
- Exclude test transactions, cancelled orders, and refund event rows from the delivered fact table. Refund IDs in this version end in -R; strip only this suffix for linkage, sum positive refund magnitude, left join to delivered orders, use zero when no refund. Refunds follow original delivery order date, city and hour, even if posted later.
- Missing promotion codes are legitimate. Missing delivery duration in cancelled/refund rows is expected; all delivered durations are present.
- Study start 2026-08-03; launch inclusive at 2026-09-28 00:00 IST; study end exclusive at 2026-11-23 00:00 IST. Night is midnight inclusive to 04:00 exclusive.
- Validate unique orders and foreign keys, status, cost coverage, delivery values and city agreement. The audit records overlapping raw diagnostics separately from mutually exclusive removals.

## M2 — unit economics
Supplied revenue formula: 0.22 × (gross GMV − discount) + delivery fee. Subtract hourly rider cost and ₹7 packaging. Store cost is ₹2,300 for each enabled store for each post-launch night, 16 × 56 = 896 store-nights. Full cost ₹2,060,800.
- The cost sheet does not explicitly deduct refunded goods in its revenue formula; Q6/7 use the supplied formula. Alternative sensitivity subtracts 22% of refunded GMV from revenue. Q2 net GMV and Q9 refund rate always use linked refunds.
- Occupied store-night cost is spread equally across its orders. Empty store-nights remain in an independent fixed-cost ledger. For hour/experiment filtering only, allocate empty store costs by city-night observed group/hour demand; if no city-night orders, split evenly across hour/group cells. Store drill-down retains actual store IDs; no empty-store costs vanish.
- This is modeled contribution, not GAAP profit or full company operating profit; no unprovided overheads are invented.

## M3 — SQL
sql/business_questions.sql is the executable source. DuckDB registers the enriched delivered-order table, fixed cost ledger, original assignment dimension and audit. answer_table.csv includes the result and query for every question. Q1 uses all weeks; Q2–9 and 12 use post-launch; Q10–11 are raw quality measurements. Gross AOV uses GMV, not net GMV.

## M4 — experiment
- Unit of assignment and statistical inference: customer. Denominators include every assigned user, including zero orders. Assignment is not inferred from fee.
- Chi-square sample ratio mismatch test against 50:50, city balance, prior activity/frequency/AOV checks and promotion compliance. A small pre-launch active-rate imbalance is statistically detectable; show it rather than asserting perfect randomisation.
- Conversion and frequency are ITT; report absolute differences, 95% confidence intervals and nominal two-sided p-values. AOV uses ratio of total GMV to orders, with user-cluster delta method to respect repeated orders by customer. Conditional AOV is descriptive; selection of buyers can change after treatment.
- User-level mean variable margin is the clearer incremental economics metric; allocated margin includes shared fixed costs and is descriptive accounting. Confidence intervals do not reflect uncertainty in the cost sheet or in shared-cost allocation. Relative percentages of negative margins are not interpreted.
- Report regression sensitivity adjusting for pre-launch order count, prior activity and city, with robust standard errors.
- Novelty: weekly treatment vs control orders per assigned user (same denominators); compare last two weeks vs first two within users, then compare the groups. Weekly tests are exploratory, not multiple-comparison adjusted.
- Significance does not guarantee commercial value. The experiment tests free delivery, not whether launching night delivery itself caused daytime growth. No causal claim from night-user versus non-night-user comparison.

## M5 — dashboard
Overview and unit economics share city, night/day band, week, hour and experiment-group filters. The fixed-cost ledger is filtered separately at the same grain. Drill down by city/store, week/date, hour. Repeat rate is defined for the selected orders; Q8 specifically uses post-launch night orders. Audit, all 12 official SQL answers and experiment readout retain their fixed populations and clearly state this.

## AI judgment notes to verify and extend on Day 3
AI assisted with code, reviewing the dataset, deduplication logic, audit and statistical implementation. A preliminary exact-duplicate check found 1,133, but treating that as all duplicates would be wrong: 2,569 additional records share IDs and agree after city/time normalization. Also, refund event IDs have an -R suffix, so direct joining by raw ID fails. Validate the real numbers independently by running python -m src.validate_day2. Keep the actual AI assistance and your own checks explicit in the final report.
