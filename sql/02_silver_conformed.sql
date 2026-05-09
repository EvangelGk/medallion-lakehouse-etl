-- ============================================================================
-- 02_silver_conformed.sql
-- Silver layer: deduplicated, conformed, validated.
-- Pandera + Great Expectations checkpoints run BEFORE rows arrive here.
-- AI Quality Gates auto-discover candidate rules; humans approve before enforce.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS silver;


-- ---- Conformed dimension: store -------------------------------------------
CREATE TABLE IF NOT EXISTS silver.dim_store (
    store_id           TEXT PRIMARY KEY,
    store_name         TEXT NOT NULL,
    region             TEXT NOT NULL CHECK (region IN ('NA','EMEA','APAC','LATAM')),
    country_iso        CHAR(2),
    open_date          DATE,
    close_date         DATE,
    sqft               INT,
    is_flagship        BOOLEAN NOT NULL DEFAULT FALSE,
    -- SCD-2 envelope
    valid_from         TIMESTAMPTZ NOT NULL,
    valid_to           TIMESTAMPTZ,
    is_current         BOOLEAN NOT NULL DEFAULT TRUE,
    record_hash        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_dim_store_current ON silver.dim_store (is_current);


-- ---- Conformed dimension: product -----------------------------------------
CREATE TABLE IF NOT EXISTS silver.dim_product (
    product_id         TEXT PRIMARY KEY,
    sku                TEXT UNIQUE NOT NULL,
    product_name       TEXT NOT NULL,
    category           TEXT,
    subcategory        TEXT,
    brand              TEXT,
    list_price_usd     NUMERIC(12,2),
    valid_from         TIMESTAMPTZ NOT NULL,
    valid_to           TIMESTAMPTZ,
    is_current         BOOLEAN NOT NULL DEFAULT TRUE,
    record_hash        TEXT NOT NULL
);


-- ---- Conformed dimension: customer ----------------------------------------
CREATE TABLE IF NOT EXISTS silver.dim_customer (
    customer_id        TEXT PRIMARY KEY,
    email_hash         TEXT,                  -- PII hashed at silver
    first_seen_at      TIMESTAMPTZ NOT NULL,
    region             TEXT,
    segment            TEXT,
    lifetime_value_usd NUMERIC(14,2),
    valid_from         TIMESTAMPTZ NOT NULL,
    valid_to           TIMESTAMPTZ,
    is_current         BOOLEAN NOT NULL DEFAULT TRUE,
    record_hash        TEXT NOT NULL
);


-- ---- Conformed fact: order -------------------------------------------------
-- Source-system codes: SAP, SF, ECOM, IOT, RET, POS, WMS, ...
CREATE TABLE IF NOT EXISTS silver.fact_order (
    order_uid          UUID PRIMARY KEY,             -- conformed surrogate
    source_system      TEXT NOT NULL,
    source_record_id   TEXT NOT NULL,
    customer_id        TEXT REFERENCES silver.dim_customer (customer_id),
    store_id           TEXT REFERENCES silver.dim_store (store_id),
    product_id         TEXT REFERENCES silver.dim_product (product_id),
    order_ts           TIMESTAMPTZ NOT NULL,
    quantity           INT NOT NULL CHECK (quantity > 0),
    gross_amount_usd   NUMERIC(12,2) NOT NULL CHECK (gross_amount_usd >= 0),
    discount_usd       NUMERIC(12,2) NOT NULL DEFAULT 0,
    net_amount_usd     NUMERIC(12,2) GENERATED ALWAYS AS (gross_amount_usd - discount_usd) STORED,
    currency_iso       CHAR(3) NOT NULL DEFAULT 'USD',
    promotion_ts_in_window BOOLEAN,             -- DQ flag from AI gate
    silver_promoted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_system, source_record_id)
);

CREATE INDEX IF NOT EXISTS ix_fact_order_ts ON silver.fact_order (order_ts);
CREATE INDEX IF NOT EXISTS ix_fact_order_customer ON silver.fact_order (customer_id);


-- ---- DQ checkpoint registry -----------------------------------------------
-- Every Pandera/GE checkpoint that runs against Bronze->Silver lands a row here.
CREATE TABLE IF NOT EXISTS silver.fact_dq_check (
    check_uid          UUID PRIMARY KEY,
    batch_id           UUID NOT NULL,
    source_system      TEXT NOT NULL,
    source_table       TEXT NOT NULL,
    layer              TEXT NOT NULL CHECK (layer IN ('bronze_to_silver','silver_to_gold')),
    rule_id            TEXT NOT NULL,
    rule_kind          TEXT CHECK (rule_kind IN ('schema','range','set','regex','referential','custom','ai_discovered')),
    rule_severity      TEXT CHECK (rule_severity IN ('block','warn','info')),
    rows_checked       BIGINT NOT NULL,
    rows_failed        BIGINT NOT NULL,
    failure_rate       NUMERIC(8,5) GENERATED ALWAYS AS
                       (CASE WHEN rows_checked = 0 THEN 0
                             ELSE rows_failed::NUMERIC / rows_checked END) STORED,
    ai_rule_origin     BOOLEAN NOT NULL DEFAULT FALSE,
    ai_rule_approved_by TEXT,
    checked_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_dq_check_source_layer
    ON silver.fact_dq_check (source_system, layer, checked_at DESC);
