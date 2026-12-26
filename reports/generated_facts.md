# Zippto Night Owl — verified report evidence

Generated from the same analysis as the dashboard. Rebuild instead of manually editing.

## Official answers and SQL

### Q1 — Delivered orders after cleaning (all 16 weeks)

```text
 delivered_orders
           316981
```

```sql
SELECT COUNT(*) AS delivered_orders FROM orders;
```

### Q2 — Net GMV by city since launch, ranked

```text
     city  net_gmv_inr  city_rank
Bengaluru  32123771.74          1
   Mumbai  29164027.49          2
 Gurugram  17017372.66          3
Hyderabad  16815852.52          4
```

```sql
SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv_inr,
       RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM orders WHERE since_launch
GROUP BY city ORDER BY city_rank;
```

### Q3 — Percentage of post-launch orders placed at night

```text
 total_orders  night_orders  night_share_pct
       173726       29343.0          16.8904
```

```sql
SELECT COUNT(*) AS total_orders,
       SUM(CASE WHEN period = 'Night' THEN 1 ELSE 0 END) AS night_orders,
       ROUND(100.0 * SUM(CASE WHEN period = 'Night' THEN 1 ELSE 0 END)
       / COUNT(*), 4) AS night_share_pct
FROM orders WHERE since_launch;
```

### Q4 — Night and day average order value (gross GMV)

```text
period  aov_inr
   Day   575.30
 Night   475.08
```

```sql
SELECT period, ROUND(AVG(gmv), 2) AS aov_inr
FROM orders WHERE since_launch GROUP BY period ORDER BY period;
```

### Q5 — Night and day on-time delivery rate

```text
period  on_time_pct
   Day      66.5840
 Night      80.3122
```

```sql
SELECT period, ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
            THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct
FROM orders WHERE since_launch GROUP BY period ORDER BY period;
```

### Q6 — Night and day contribution per order (full store-night costs)

```text
period  orders  net_revenue_inr  rider_packaging_inr  store_cost_inr  contribution_per_order_inr
   Day  144383      20067264.76            6036951.0             0.0                       97.17
 Night   29343       3336581.57            1907295.0       2060800.0                      -21.52
```

```sql
WITH o AS (
    SELECT period, COUNT(*) AS orders, SUM(net_revenue) AS revenue,
           SUM(rider_cost + packaging_cost) AS variable_cost
    FROM orders WHERE since_launch GROUP BY period
), f AS (
    SELECT period, SUM(fixed_cost) AS fixed_cost
    FROM store_costs GROUP BY period
)
SELECT o.period, o.orders, ROUND(o.revenue, 2) AS net_revenue_inr,
       ROUND(o.variable_cost, 2) AS rider_packaging_inr,
       ROUND(COALESCE(f.fixed_cost, 0), 2) AS store_cost_inr,
       ROUND((o.revenue-o.variable_cost-COALESCE(f.fixed_cost,0))/o.orders, 2)
         AS contribution_per_order_inr
FROM o LEFT JOIN f USING(period) ORDER BY o.period;
```

### Q7 — City with the lowest night contribution margin per order

```text
     city  orders  cm_per_order_inr
Hyderabad    5061            -52.14
```

```sql
WITH o AS (
    SELECT city, COUNT(*) AS orders, SUM(variable_margin) AS variable_margin
    FROM orders WHERE since_launch AND period='Night' GROUP BY city
), f AS (
    SELECT city, SUM(fixed_cost) AS fixed_cost FROM store_costs GROUP BY city
)
SELECT o.city, o.orders,
       ROUND((o.variable_margin-COALESCE(f.fixed_cost,0))/o.orders, 2) AS cm_per_order_inr
FROM o LEFT JOIN f USING(city)
ORDER BY (o.variable_margin-COALESCE(f.fixed_cost,0))/o.orders ASC LIMIT 1;
```

### Q8 — Night repeat rate (2+ night orders among night customers)

```text
 night_customers  repeat_customers  night_repeat_pct
            8968            7687.0           85.7159
```

```sql
WITH customer_counts AS (
    SELECT customer_id, COUNT(*) AS n
    FROM orders WHERE since_launch AND period='Night' GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0*AVG(CASE WHEN n>=2 THEN 1.0 ELSE 0.0 END),4) AS night_repeat_pct
FROM customer_counts;
```

### Q9 — Refund rate as refunded GMV divided by gross GMV

```text
period  refunded_gmv_inr  refund_rate_pct
   Day        1503782.75           1.8104
 Night         378998.28           2.7188
```

```sql
SELECT period, ROUND(SUM(refund_gmv),2) AS refunded_gmv_inr,
       ROUND(100.0*SUM(refund_gmv)/SUM(gmv),4) AS refund_rate_pct
FROM orders WHERE since_launch GROUP BY period ORDER BY period;
```

### Q10 — Duplicate rows removed (all statuses, exact and equivalent-ID)

```text
 duplicates_removed
               3702
```

```sql
SELECT rows_affected AS duplicates_removed FROM audit
WHERE issue='All duplicates removed';
```

### Q11 — Raw UTC timestamp rows (before deduplication)

```text
 raw_utc_rows
       102224
```

```sql
SELECT rows_affected AS raw_utc_rows FROM audit
WHERE issue='UTC timestamps (raw)';
```

### Q12 — Night orders per assigned user and percent lift

```text
 free_users  control_users  free_orders  control_orders  free_orders_per_user  control_orders_per_user  lift_pct
      21098          20902      15754.0         13589.0              0.746706                 0.650129    14.855
```

```sql
WITH user_nights AS (
    SELECT customer_id, COUNT(*) AS night_orders FROM orders
    WHERE since_launch AND period='Night' GROUP BY customer_id
), rates AS (
    SELECT e.experiment_group,
           COUNT(*) AS assigned_users,
           SUM(COALESCE(n.night_orders,0)) AS orders,
           AVG(COALESCE(n.night_orders,0)) AS orders_per_user
    FROM assignments e LEFT JOIN user_nights n USING(customer_id)
    GROUP BY e.experiment_group
)
SELECT
    MAX(CASE WHEN experiment_group='free_delivery' THEN assigned_users END) AS free_users,
    MAX(CASE WHEN experiment_group='control' THEN assigned_users END) AS control_users,
    MAX(CASE WHEN experiment_group='free_delivery' THEN orders END) AS free_orders,
    MAX(CASE WHEN experiment_group='control' THEN orders END) AS control_orders,
    ROUND(MAX(CASE WHEN experiment_group='free_delivery' THEN orders_per_user END),6) AS free_orders_per_user,
    ROUND(MAX(CASE WHEN experiment_group='control' THEN orders_per_user END),6) AS control_orders_per_user,
    ROUND(100.0*(MAX(CASE WHEN experiment_group='free_delivery' THEN orders_per_user END)
         / NULLIF(MAX(CASE WHEN experiment_group='control' THEN orders_per_user END),0)-1),4) AS lift_pct
FROM rates;
```

## City Break Even

```text
     city  orders  total_margin  cm_per_order  orders_per_store_night  whole_order_hurdle  density_gap
 Gurugram    5239  -265379.9518      -50.6547                 23.3884                49.0      24.8451
Hyderabad    5061  -263896.1744      -52.1431                 22.5938                47.0      23.7259
   Mumbai    8973   -84421.5806       -9.4084                 40.0580                48.0       7.8504
Bengaluru   10070   -17815.7228       -1.7692                 44.9554                47.0       1.6102
```

## Store Profitability

```text
     city store_id  orders  total_margin  cm_per_order  whole_order_hurdle
Hyderabad   SHYD00    1260   -67813.4924      -53.8202                48.0
 Gurugram   SGUR01    1340   -67436.8172      -50.3260                51.0
 Gurugram   SGUR00    1269   -67416.6304      -53.1258                48.0
Hyderabad   SHYD02    1240   -67020.5756      -54.0489                47.0
 Gurugram   SGUR03    1322   -66291.6608      -50.1450                49.0
Hyderabad   SHYD01    1263   -66070.1546      -52.3121                47.0
 Gurugram   SGUR02    1308   -64234.8434      -49.1092                47.0
Hyderabad   SHYD03    1298   -62991.9518      -48.5300                46.0
   Mumbai   SMUM03    2245   -26060.8980      -11.6084                51.0
   Mumbai   SMUM01    2248   -21989.7352       -9.7819                49.0
   Mumbai   SMUM00    2169   -21832.7010      -10.0658                47.0
   Mumbai   SMUM02    2311   -14538.2464       -6.2909                47.0
Bengaluru   SBEN02    2494    -6855.6000       -2.7488                48.0
Bengaluru   SBEN00    2517    -5952.6188       -2.3650                48.0
Bengaluru   SBEN03    2471    -5644.1204       -2.2841                47.0
Bengaluru   SBEN01    2588      636.6164        0.2460                46.0
```

## Operating Scenarios

```text
                                                       scenario  projected_orders  contribution  change_vs_baseline
                                              Observed baseline          29343.00  -631513.4296              0.0000
                                  Restore fee; unchanged demand          29343.00  -237663.4296         393850.0000
                              Restore fee; free-arm orders -15%          26979.90  -384786.2166         246727.2130
                Pause two largest-loss cities; 50% cost avoided          19043.00  -617437.3034          14076.1262
               Pause two largest-loss cities; 100% cost avoided          19043.00  -102237.3034         529276.1262
Two-city pilot; restore fee; free demand -15%; 75% cost avoided          17506.25  -199695.4849         431817.9447
                      Improve economics; rider -₹5, basket +₹50          29343.00  -162025.4296         469488.0000
```

## Retention Followup

```text
          group  followup_days  eligible_users  repeat_users  repeat_pct
All night users              7            8793          2892     32.8898
All night users             14            8504          4665     54.8565
All night users             28            7496          5907     78.8020
        control              7            4325          1273     29.4335
        control             14            4165          2147     51.5486
        control             28            3570          2733     76.5546
  free_delivery              7            4468          1619     36.2355
  free_delivery             14            4339          2518     58.0318
  free_delivery             28            3926          3174     80.8456
```

## Experiment Value

```text
                                                            metric     estimate       ci_low      ci_high        unit
                        Incremental night orders per assigned user       0.0966       0.0670       0.1262 orders/user
                     Incremental variable margin per assigned user     -12.4774     -14.1554     -10.7993    INR/user
         Estimated incremental orders at treatment population size    2037.5747    1412.7291    2662.4202      orders
Estimated incremental variable margin at treatment population size -263247.9042 -298651.1976 -227844.6108         INR
```

## Forecast Financial Plan

```text
 forecast_week  forecast_orders  break_even_orders  projected_contribution  required_extra_vm_per_order
             1           3538.0          5288.4823             -85265.3414                      24.0999
             2           3538.0          5288.4823             -85265.3414                      24.0999
             3           3538.0          5288.4823             -85265.3414                      24.0999
             4           3538.0          5288.4823             -85265.3414                      24.0999
```

## Verification

Independent raw CSV/Decimal checks: 57 passed across 12 questions.

Scenario results are conditional, not predictions. Cohorts are descriptive; forecast bands are not calibrated intervals.
The supplied contribution formula and refund-adjusted sensitivity are separate.
