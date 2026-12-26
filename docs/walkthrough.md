# Analysis walkthrough preparation

Use this outline to practise explaining your own work; do not memorize claims you cannot reproduce.

| Minutes | Explain and demonstrate |
|---|---|
| 0–2 | CFO vs Growth, contribution not GMV, decision and three strongest figures |
| 2–5 | Data quality: raw row order of operations, UTC boundary, deduplicated event ID, refund parent linkage |
| 5–8 | Revenue formula, rider by IST hour, packaging, full 896-store-night ledger and empty-night edge case |
| 8–11 | Execute one official query and show independent CSV/Decimal reconciliation, including all assigned users |
| 11–14 | Frequency versus variable margin, conversion/AOV uncertainty, pre-activity imbalance, novelty comparison |
| 14–17 | Store hurdle, operating scenario assumptions, customer cohort censoring, forecast-to-break-even gap |
| 17–19 | Change real dashboard city/week/group/hour filters, show report evidence and validation |
| 19–20 | AI judgment, remaining uncertainty, four-week controlled pilot design |

## Questions to answer in your own words

1. Why deduplicate event IDs before stripping -R? How did you verify equivalent records?
2. What goes wrong if an already-IST timestamp gets treated as UTC? What happens to an order placed at 04:00?
3. Why does a store-night with zero orders still cost money? How does the ledger preserve it?
4. Why can a margin calculated only from order rows be wrong?
5. What does the given cost-sheet formula include? Why report refund adjustment separately?
6. Why use all 42,000 assigned users rather than only purchasers?
7. What does pre-launch activity imbalance imply? What does adjustment accomplish and not accomplish?
8. Why is a significant frequency lift not sufficient for a promotion decision?
9. What does a confidence interval mean? Why is weekly exploratory testing different from a primary endpoint?
10. Why is night-repeat rate not causal proof of habit formation? How does fixed follow-up reduce censoring bias?
11. Why doesn't allocating fixed cost to an hour imply that it can be saved by closing that hour?
12. Why is a scenario different from a forecast? What if the company cannot avoid the fixed cost?
13. How did you stop future data leaking into the forecast? What do the uncertainty bands mean?
14. How can you show that the SQL, dashboard and evidence agree?
15. Where was AI useful, and what was an actual mistake you personally observed and checked?

## Follow-up experiment

Propose a limited paid-night pilot rather than a simultaneous full rollout. Pre-specify contribution per assigned user as primary, track order frequency and retention as secondary, and monitor refunds, delivery speed and cancellations as guardrails. Measure store-night costs that actually disappear, not only accounting allocations. A new pilot needs a prospectively chosen sample size, run duration and stopping rule; current results do not establish the causal effects of closing stores.
