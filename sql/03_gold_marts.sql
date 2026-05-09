-- ============================================================================
-- 03_gold_marts.sql
-- Gold layer: business-ready marts. Star schema, friendly column names,
-- documented in a data catalog that finance can self-serve from.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS gold;


-- ---- Mart: revenue (the one finance closes month-end on) -------------------
DROP MATERIALIZED VIEW IF EXISTS gold.mart_revenue_daily;
CREATE MATERIALIZED VIEW gold.mart_revenue_daily AS
SELECT
    DATE_TRUNC('day', f.order_ts)::DATE      AS order_date,
    s.region                                  AS region,
    p.category                                AS category,
    f.source_system                           AS source_system,
    COUNT(*)                                  AS orders,
    SUM(f.quantity)                           AS units,
    SUM(f.gross_amount_usd)                   AS gross_revenue_usd,
    SUM(f.discount_usd)                       AS discount_usd,
    SUM(f.net_amount_usd)                     AS net_revenue_usd
FROM silver.fact_order  f
LEFT JOIN silver.dim_store    s ON s.store_id   = f.store_id   AND s.is_current
LEFT JOIN silver.dim_product  p ON p.product_id = f.product_id AND p.is_current
GROUP BY 1, 2, 3, 4;

CREATE INDEX IF NOT EXISTS ix_mart_rev_daily_date
    ON gold.mart_revenue_daily (order_date);


-- ---- Mart: customer 360 ----------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS gold.mart_customer_360;
CREATE MATERIALIZED VIEW gold.mart_customer_360 AS
WITH agg AS (
    SELECT
        f.customer_id,
        MIN(f.order_ts)             AS first_order_ts,
        MAX(f.order_ts)             AS last_order_ts,
        COUNT(*)                    AS orders_lifetime,
        SUM(f.net_amount_usd)       AS revenue_lifetime_usd,
        AVG(f.net_amount_usd)       AS aov_usd
    FROM silver.fact_order f
    GROUP BY f.customer_id
)
SELECT
    c.customer_id,
    c.region,
    c.segment,
    a.first_order_ts,
    a.last_order_ts,
    a.orders_lifetime,
    a.revenue_lifetime_usd,
    a.aov_usd,
    -- recency / churn proxy
    NOW()::DATE - a.last_order_ts::DATE AS days_since_last_order
FROM silver.dim_customer c
LEFT JOIN agg a ON a.customer_id = c.customer_id
WHERE c.is_current;


-- ---- Mart: supply-chain SLA -----------------------------------------------
-- Tracks order-to-shipment SLAs by source-system × region.
-- Calibrated to public Fortune-500 retail benchmarks (24h first-shortlist SLA).
DROP MATERIALIZED VIEW IF EXISTS gold.mart_supply_chain_sla;
CREATE MATERIALIZED VIEW gold.mart_supply_chain_sla AS
SELECT
    DATE_TRUNC('week', f.order_ts)::DATE     AS week_start,
    f.source_system,
    s.region,
    COUNT(*)                                  AS orders,
    SUM(CASE WHEN f.promotion_ts_in_window THEN 1 ELSE 0 END) AS sla_hits,
    AVG(CASE WHEN f.promotion_ts_in_window THEN 1.0 ELSE 0.0 END) AS sla_compliance_rate
FROM silver.fact_order f
LEFT JOIN silver.dim_store s ON s.store_id = f.store_id AND s.is_current
GROUP BY 1, 2, 3;

CREATE INDEX IF NOT EXISTS ix_mart_sla_week
    ON gold.mart_supply_chain_sla (week_start);
