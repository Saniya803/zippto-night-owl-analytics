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

## Bonus: daytime customer behaviour

Define a night user as an assigned customer with at least one post-launch night order. Compare eight weeks before and eight weeks after launch using every assigned customer, including those with zero day orders. These adoption cohorts are observational and subject to self-selection. Separately, compare treatment versus control using the randomized assignment, both post-launch daytime order frequency and the pre/post change; user-level confidence intervals retain the correct denominator. An insignificant contrast does not prove no effect.

## Bonus: four-week night demand forecast

Aggregate daily delivered night orders over the complete 56-day launch period. Compare seasonal naive, recent weekday average and trend-plus-weekday regression using the first 28 days for training and the last 28 days for holdout; also report rolling seven-day backtests as a diagnostic. Select the lowest holdout MAE. Refit on all 56 days and forecast 23 Nov–20 Dec 2026, after the final observed date. The displayed empirical absolute-error envelope is a descriptive uncertainty heuristic, not a calibrated prediction interval; only eight observed weeks are available.

## Additional scenario calculator

A city-specific baseline uses observed orders, number of store-nights, variable margin/order and fixed operating cost. Holding store-nights constant, change assumed demand, average delivery fee, rider cost and store cost. Compute total contribution and break-even volume; no demand elasticity is assumed. A nonpositive variable contribution cannot cover positive fixed store costs.

## Bonus: ask the data

A deterministic natural-language router maps a constrained set of questions to the official SQL queries or aggregate SQL templates with bound parameters. It cannot execute arbitrary user-provided SQL or return raw individual records. The interface displays the actual query and scope and declines unsupported requests. No external LLM or API key is required; this is a lightweight SQL-backed chat rather than an unrestricted Gen AI agent.

## Deployment and verification

Use portable dependencies rather than a full Windows pip freeze. Raw and processed datasets remain ignored. The app reads local organizer files or fetches the original competition ZIP if missing, and recomputes the core analyses with cached read-only results. Verify both the dataset URL from the cloud and that the app opens without login. Public hosting has not been verified merely by passing local tests.

## Final decision-support and validation upgrades

- **Independent reconciliation:** `src/reconcile.py` directly reads the original CSVs with Python's csv module, parses aware timestamps with datetime, uses the store master for canonical cities and Decimal for financial sums. It separately deduplicates event IDs, links negative refund events to parent orders, includes every assigned user, and computes all twelve questions. It compares every SQL result cell within only the query's declared display rounding. It does not import the cleaning or unit-economics implementation. This verifies agreement between two implementations, not truth beyond the supplied cost and data definitions.
- **Shared build:** `src/pipeline.py` creates canonical in-memory data, independent checks, answer table, official result JSON, aggregate outputs and SHA-256 manifest. Dashboard calls the same build; notebooks verify provenance and read/recompute from the same sources. The generated evidence Markdown is the source for the final report, not the final report itself. When editing any analytical source, rerun the pipeline and tests.
- **Store and week decisions:** aggregate from the complete 56-night calendar, not order rows. Break-even density = fixed cost per store-night / variable contribution per order; no finite positive break-even when variable contribution is nonpositive. Whole-order hurdle is rounded upward. Density gaps are measured before rounding. A closure improves margin only when avoided fixed cost exceeds the variable contribution lost, with no transfer assumed.
- **Operating decisions:** restoring fees affects only the originally waived arm; demand changes are explicit scenario assumptions, not estimated elasticities. Closing stores loses their demand; only the selected avoidable fraction of fixed cost disappears. Basket GMV increases hold discount amount and gross margin rate constant. Rider savings are per-order assumptions. The decision frontier pauses the two cities with the largest total observed contribution loss and applies the observed control fee; the heatmap varies cost avoidability and free-arm demand response. No operational feasibility, customer transfer or capacity is inferred.
- **Hourly economics:** allocation of store-night cost by order mix is accounting attribution, not hourly avoidable cost. Dropping an hour with positive variable contribution requires realizable savings greater than lost variable contribution.
- **Service:** both official promise-relative on-time rate and common 10/15-minute thresholds appear. Promo code comparisons are descriptive, before shared fixed cost, not causal.
- **Retention:** group by first post-launch night order calendar week. Week zero includes every adopter; later cells are activity in that specific week, not cumulative retention. Cells beyond week 16 are missing. 7/14/28-day repeat uses exact elapsed time and complete follow-up only. Group slices condition on night adoption, so they do not estimate causal treatment effects.
- **Forecast finance:** forecast network orders times observed variable margin/order minus the full fixed cost over forecast nights. Break-even volume and required extra variable margin quantify a planning gap; no scenario intervention is encoded in the forecast. The daily error envelope is not a calibrated prediction interval.
- **CI:** synthetic tests cover UTC boundaries, refunds, duplicates, empty store-nights, no finite break-even and cohort censoring. Integration tests recalculate all Q1–Q12 cells and compare dashboard KPIs after actual widget changes. All nine pages and scenario/chat interactions are smoke-tested.
