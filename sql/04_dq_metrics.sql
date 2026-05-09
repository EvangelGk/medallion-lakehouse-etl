-- ============================================================================
-- 04_dq_metrics.sql
-- DQ metric views: cohort cuts that produced the case-study finding.
-- Source-level incident rate, avoidable-cost ranking, intervention bucketing.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS dq;


-- ---- v_incidents_by_source -------------------------------------------------
-- 90-day rolling DQ incident rate per source × layer.
DROP VIEW IF EXISTS dq.v_incidents_by_source CASCADE;
CREATE VIEW dq.v_incidents_by_source AS
WITH window_checks AS (
    SELECT *
    FROM silver.fact_dq_check
    WHERE checked_at >= NOW() - INTERVAL '90 days'
)
SELECT
    source_system,
    layer,
    COUNT(*)                                              AS checks_run,
    SUM(rows_checked)                                     AS rows_checked,
    SUM(rows_failed)                                      AS rows_failed,
    CASE WHEN SUM(rows_checked) = 0 THEN 0
         ELSE SUM(rows_failed)::NUMERIC / SUM(rows_checked) END AS incident_rate,
    SUM(CASE WHEN rule_severity = 'block' THEN rows_failed ELSE 0 END) AS blocked_rows,
    SUM(CASE WHEN ai_rule_origin THEN 1 ELSE 0 END)       AS ai_rules_fired
FROM window_checks
GROUP BY source_system, layer
ORDER BY incident_rate DESC;


-- ---- v_volume_share --------------------------------------------------------
-- Share of total Bronze->Silver volume per source.
DROP VIEW IF EXISTS dq.v_volume_share CASCADE;
CREATE VIEW dq.v_volume_share AS
WITH totals AS (
    SELECT SUM(rows_checked) AS total_rows
    FROM silver.fact_dq_check
    WHERE checked_at >= NOW() - INTERVAL '90 days'
      AND layer = 'bronze_to_silver'
)
SELECT
    c.source_system,
    SUM(c.rows_checked)                                            AS rows_checked,
    SUM(c.rows_checked)::NUMERIC / NULLIF(t.total_rows, 0)         AS volume_share
FROM silver.fact_dq_check c
CROSS JOIN totals t
WHERE c.checked_at >= NOW() - INTERVAL '90 days'
  AND c.layer = 'bronze_to_silver'
GROUP BY c.source_system, t.total_rows;


-- ---- v_avoidable_cost ------------------------------------------------------
-- Avoidable cost calibrated to public Fortune-500 DQ-cost benchmarks.
-- Coefficients are SQL constants here so finance can audit them in the catalog.
DROP VIEW IF EXISTS dq.v_avoidable_cost CASCADE;
CREATE VIEW dq.v_avoidable_cost AS
WITH constants AS (
    SELECT
        180.00::NUMERIC  AS analyst_loaded_rate_usd_per_hour,
        2.5::NUMERIC     AS analyst_hours_per_incident,
        0.04::NUMERIC    AS revenue_at_risk_pct,        -- per Gartner DQ Survey 2024
        500000.0::NUMERIC AS daily_revenue_at_risk_usd  -- ~$45M/qtr / 90 days
)
SELECT
    i.source_system,
    i.layer,
    i.rows_failed,
    i.incident_rate,
    -- avoidable cost per quarter (90 days)
    (i.rows_failed * c.analyst_hours_per_incident * c.analyst_loaded_rate_usd_per_hour
     + i.rows_failed * c.revenue_at_risk_pct * c.daily_revenue_at_risk_usd / 1000.0
    )::NUMERIC(14,2) AS avoidable_cost_usd_qtr
FROM dq.v_incidents_by_source i
CROSS JOIN constants c;


-- ---- v_intervention_decisions ----------------------------------------------
-- Bucket sources into Instrument-now / Process-redesign / Deprioritize.
DROP VIEW IF EXISTS dq.v_intervention_decisions CASCADE;
CREATE VIEW dq.v_intervention_decisions AS
SELECT
    a.source_system,
    a.avoidable_cost_usd_qtr,
    v.volume_share,
    a.incident_rate,
    CASE
        WHEN a.avoidable_cost_usd_qtr >= 200000 THEN 'Instrument now'
        WHEN a.avoidable_cost_usd_qtr >=  50000 THEN 'Process redesign'
        ELSE 'Deprioritize'
    END AS recommended_action
FROM dq.v_avoidable_cost a
LEFT JOIN dq.v_volume_share v ON v.source_system = a.source_system
WHERE a.layer = 'bronze_to_silver'
ORDER BY a.avoidable_cost_usd_qtr DESC;
