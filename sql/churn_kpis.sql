-- Churn KPIs in SQL (DuckDB dialect; runs on Postgres/Snowflake with small changes).
-- Run from the repo root:  python -m churnkit sql sql/churn_kpis.sql
--
-- To reuse with another dataset, edit ONLY the mapping view in step 0.
-- Everything below it uses the generic names: customer_id, churned, revenue, tenure, segment.

-- 0. Map your columns to generic names
CREATE OR REPLACE VIEW customers AS
SELECT
    customerID                                  AS customer_id,
    CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END    AS churned,
    MonthlyCharges                              AS revenue,
    tenure                                      AS tenure,
    Contract                                    AS segment
FROM read_csv_auto('data/raw/telco_customer_churn.csv', header = true);

-- 1. Headline KPIs: churn rate and the share of revenue that left with churners
SELECT
    COUNT(*)                                            AS customers,
    SUM(churned)::INTEGER                               AS churned,
    ROUND(AVG(churned), 4)                              AS churn_rate,
    ROUND(SUM(revenue), 2)                              AS revenue,
    ROUND(SUM(revenue * churned), 2)                    AS churned_revenue,
    ROUND(SUM(revenue * churned) / SUM(revenue), 4)     AS churned_revenue_share
FROM customers;

-- 2. Churn by segment, with each segment's share of all lost revenue (window over the grouped rows)
SELECT
    segment,
    COUNT(*)                                                            AS customers,
    SUM(churned)::INTEGER                                               AS churned,
    ROUND(AVG(churned), 4)                                              AS churn_rate,
    ROUND(SUM(revenue * churned), 2)                                    AS churned_revenue,
    ROUND(SUM(revenue * churned) / SUM(SUM(revenue * churned)) OVER (), 4) AS share_of_churned_revenue
FROM customers
GROUP BY segment
ORDER BY churn_rate DESC;

-- 3. Churn by tenure band, with a running total of churners from newest to oldest customers
WITH banded AS (
    SELECT
        *,
        CASE
            WHEN tenure <= 6  THEN '0-6'
            WHEN tenure <= 12 THEN '6-12'
            WHEN tenure <= 24 THEN '12-24'
            WHEN tenure <= 36 THEN '24-36'
            WHEN tenure <= 48 THEN '36-48'
            WHEN tenure <= 60 THEN '48-60'
            ELSE '60-72'
        END AS tenure_band,
        CASE
            WHEN tenure <= 6 THEN 1 WHEN tenure <= 12 THEN 2 WHEN tenure <= 24 THEN 3
            WHEN tenure <= 36 THEN 4 WHEN tenure <= 48 THEN 5 WHEN tenure <= 60 THEN 6 ELSE 7
        END AS band_order
    FROM customers
)
SELECT
    tenure_band,
    COUNT(*)                                          AS customers,
    SUM(churned)::INTEGER                             AS churned,
    ROUND(AVG(churned), 4)                            AS churn_rate,
    SUM(SUM(churned)) OVER (ORDER BY band_order)::INTEGER AS churned_running_total
FROM banded
GROUP BY tenure_band, band_order
ORDER BY band_order;

-- 4. The ten highest-revenue customers who churned (ranked with a window function)
SELECT customer_id, segment, tenure, revenue, revenue_rank
FROM (
    SELECT *, RANK() OVER (ORDER BY revenue DESC) AS revenue_rank
    FROM customers
    WHERE churned = 1
)
WHERE revenue_rank <= 10
ORDER BY revenue_rank, customer_id;
