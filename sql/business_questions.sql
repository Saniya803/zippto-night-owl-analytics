-- Q1 | Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2 | Net GMV by city since launch, ranked
SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv_inr,
       RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM orders WHERE since_launch
GROUP BY city ORDER BY city_rank;

-- Q3 | Percentage of post-launch orders placed at night
SELECT COUNT(*) AS total_orders,
       SUM(CASE WHEN period = 'Night' THEN 1 ELSE 0 END) AS night_orders,
       ROUND(100.0 * SUM(CASE WHEN period = 'Night' THEN 1 ELSE 0 END)
       / COUNT(*), 4) AS night_share_pct
FROM orders WHERE since_launch;

-- Q4 | Night and day average order value (gross GMV)
SELECT period, ROUND(AVG(gmv), 2) AS aov_inr
FROM orders WHERE since_launch GROUP BY period ORDER BY period;

-- Q5 | Night and day on-time delivery rate
SELECT period, ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
            THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct
FROM orders WHERE since_launch GROUP BY period ORDER BY period;

-- Q6 | Night and day contribution per order (full store-night costs)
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

-- Q7 | City with the lowest night contribution margin per order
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

-- Q8 | Night repeat rate (2+ night orders among night customers)
WITH customer_counts AS (
    SELECT customer_id, COUNT(*) AS n
    FROM orders WHERE since_launch AND period='Night' GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0*AVG(CASE WHEN n>=2 THEN 1.0 ELSE 0.0 END),4) AS night_repeat_pct
FROM customer_counts;

-- Q9 | Refund rate as refunded GMV divided by gross GMV
SELECT period, ROUND(SUM(refund_gmv),2) AS refunded_gmv_inr,
       ROUND(100.0*SUM(refund_gmv)/SUM(gmv),4) AS refund_rate_pct
FROM orders WHERE since_launch GROUP BY period ORDER BY period;

-- Q10 | Duplicate rows removed (all statuses, exact and equivalent-ID)
SELECT rows_affected AS duplicates_removed FROM audit
WHERE issue='All duplicates removed';

-- Q11 | Raw UTC timestamp rows (before deduplication)
SELECT rows_affected AS raw_utc_rows FROM audit
WHERE issue='UTC timestamps (raw)';

-- Q12 | Night orders per assigned user and percent lift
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
