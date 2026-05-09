-- ============================================================================
-- 01_bronze_landing.sql
-- Bronze layer: append-only raw landing tables, schema-on-read.
-- One landing table per source system. No transformations. Full audit trail.
-- Idempotency key: (source_system, source_record_id, ingest_batch_id).
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS bronze;

-- ---- Audit / lineage ------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.ingest_batch (
    batch_id         UUID PRIMARY KEY,
    source_system    TEXT NOT NULL,
    source_table     TEXT NOT NULL,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at     TIMESTAMPTZ,
    row_count        BIGINT,
    bytes_loaded     BIGINT,
    sha256_payload   TEXT,
    upstream_sla_ts  TIMESTAMPTZ,           -- when source promised the data
    status           TEXT CHECK (status IN ('running','succeeded','failed','quarantined'))
);

CREATE INDEX IF NOT EXISTS ix_batch_source_status
    ON bronze.ingest_batch (source_system, status, started_at DESC);


-- ---- Source: SAP ECC (Legacy ERP) -----------------------------------------
CREATE TABLE IF NOT EXISTS bronze.sap_ecc_sales_order (
    batch_id           UUID NOT NULL REFERENCES bronze.ingest_batch (batch_id),
    source_record_id   TEXT NOT NULL,
    ingested_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload            JSONB NOT NULL,
    payload_hash       TEXT,
    schema_version     TEXT,
    PRIMARY KEY (batch_id, source_record_id)
);

CREATE INDEX IF NOT EXISTS ix_sap_ecc_ingested
    ON bronze.sap_ecc_sales_order (ingested_at DESC);


-- ---- Source: Salesforce CRM -----------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.salesforce_account (
    batch_id           UUID NOT NULL REFERENCES bronze.ingest_batch (batch_id),
    source_record_id   TEXT NOT NULL,
    ingested_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload            JSONB NOT NULL,
    payload_hash       TEXT,
    schema_version     TEXT,
    PRIMARY KEY (batch_id, source_record_id)
);


-- ---- Source: e-commerce (Shopify-style, 3 stores) -------------------------
CREATE TABLE IF NOT EXISTS bronze.ecommerce_order (
    batch_id           UUID NOT NULL REFERENCES bronze.ingest_batch (batch_id),
    store_code         TEXT NOT NULL,        -- US, EU, APAC
    source_record_id   TEXT NOT NULL,
    ingested_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload            JSONB NOT NULL,
    payload_hash       TEXT,
    schema_version     TEXT,
    PRIMARY KEY (batch_id, store_code, source_record_id)
);


-- ---- Source: IoT sensor stream (220 stores) -------------------------------
CREATE TABLE IF NOT EXISTS bronze.iot_sensor_event (
    batch_id           UUID NOT NULL REFERENCES bronze.ingest_batch (batch_id),
    store_id           TEXT NOT NULL,
    sensor_id          TEXT NOT NULL,
    event_ts           TIMESTAMPTZ NOT NULL,
    payload            JSONB NOT NULL,
    payload_hash       TEXT,
    schema_version     TEXT,
    ingested_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (batch_id, store_id, sensor_id, event_ts)
);


-- ---- Source: Partner Returns API ------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.partner_return (
    batch_id           UUID NOT NULL REFERENCES bronze.ingest_batch (batch_id),
    partner_code       TEXT NOT NULL,
    source_record_id   TEXT NOT NULL,
    ingested_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    payload            JSONB NOT NULL,
    payload_hash       TEXT,
    schema_version     TEXT,
    PRIMARY KEY (batch_id, partner_code, source_record_id)
);


-- ---- DQ rejection bucket --------------------------------------------------
-- Rows that fail the Bronze->Silver promotion gate land here for inspection.
CREATE TABLE IF NOT EXISTS bronze.dq_quarantine (
    quarantine_id    UUID PRIMARY KEY,
    batch_id         UUID NOT NULL,
    source_system    TEXT NOT NULL,
    source_table     TEXT NOT NULL,
    rule_id          TEXT NOT NULL,
    rule_severity    TEXT CHECK (rule_severity IN ('block','warn','info')),
    payload          JSONB NOT NULL,
    captured_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at      TIMESTAMPTZ,
    reviewer         TEXT,
    resolution       TEXT
);

CREATE INDEX IF NOT EXISTS ix_quarantine_unreviewed
    ON bronze.dq_quarantine (source_system, captured_at DESC)
    WHERE reviewed_at IS NULL;
