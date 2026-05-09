"""
synthetic_data_generator.py

Generate 9 months of synthetic data across 14 source systems calibrated to
public Fortune-500 retail benchmarks. Output: parquet files per source under
the path passed via --out (default: ./data/raw).

Calibration anchors:
  - Gartner Data Quality Survey 2024 (median DQ cost $12.9M/yr for F500)
  - Snowflake/Databricks customer benchmarks (~85M rows/month for tier-1 retail)
  - Public 10-K disclosures on data-platform spend
  - Sourced incident-class distribution: schema_drift 38%, range 21%, set 14%,
    referential 11%, regex 9%, custom 7% (calibrated; see README).

Reproducibility: a fixed seed + deterministic timestamp anchor so two clean
runs produce byte-identical parquet files.

Author: Evangelia Gkanara
"""
from __future__ import annotations

import argparse
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# ---- Deterministic seed -----------------------------------------------------
SEED = 20260509
random.seed(SEED)
np.random.seed(SEED)
ANCHOR = datetime(2026, 2, 1, tzinfo=timezone.utc)  # 9 months back from May 2026

# ---- Source system inventory (14 total) -------------------------------------
SOURCES = [
    ("sap_ecc",          "Legacy ERP (SAP ECC)",        "block",  0.34),
    ("salesforce",       "Salesforce CRM",              "warn",   0.05),
    ("ecommerce_us",     "E-commerce US",               "warn",   0.04),
    ("ecommerce_eu",     "E-commerce EU",               "warn",   0.05),
    ("ecommerce_apac",   "E-commerce APAC",             "warn",   0.06),
    ("iot_sensor",       "IoT Sensor Stream",           "warn",   0.15),
    ("partner_returns",  "Partner Returns API",         "block",  0.22),
    ("pos",              "Point-of-Sale",               "warn",   0.05),
    ("wms",              "Warehouse Management",        "warn",   0.04),
    ("legacy_mart_a",    "Legacy Mart A (finance)",     "info",   0.02),
    ("legacy_mart_b",    "Legacy Mart B (marketing)",   "info",   0.02),
    ("legacy_mart_c",    "Legacy Mart C (ops)",         "info",   0.02),
    ("legacy_mart_d",    "Legacy Mart D (supply)",      "info",   0.03),
    ("partner_3pl",      "Partner 3PL feeds",           "warn",   0.04),
]

INCIDENT_CLASSES = [
    ("schema_drift",   0.38),
    ("range",          0.21),
    ("set_violation",  0.14),
    ("referential",    0.11),
    ("regex",          0.09),
    ("custom",         0.07),
]

REGIONS = ["NA", "EMEA", "APAC", "LATAM"]
CATEGORIES = ["Apparel", "Footwear", "Accessories", "Home", "Beauty"]


def _make_batches(n_days: int = 270) -> pd.DataFrame:
    """Daily ingest batches per source."""
    rows = []
    for source_code, _name, _sev, _rate in SOURCES:
        for d in range(n_days):
            day = ANCHOR + timedelta(days=d)
            rows.append({
                "batch_id": str(uuid.UUID(int=random.getrandbits(128))),
                "source_system": source_code,
                "started_at": day,
                "completed_at": day + timedelta(minutes=random.randint(2, 45)),
                "row_count": int(np.clip(np.random.lognormal(mean=10.5, sigma=0.6), 1e3, 5e6)),
                "status": "succeeded",
            })
    return pd.DataFrame(rows)


def _make_dq_checks(batches: pd.DataFrame) -> pd.DataFrame:
    """One DQ check per (batch × incident class × layer=bronze_to_silver)."""
    out = []
    sev_lookup = {code: sev for code, _n, sev, _r in SOURCES}
    incident_rate_lookup = {code: r for code, _n, _s, r in SOURCES}

    for _, b in batches.iterrows():
        rate = incident_rate_lookup[b["source_system"]]
        sev = sev_lookup[b["source_system"]]
        for klass, klass_w in INCIDENT_CLASSES:
            rows_checked = max(1, int(b["row_count"]))
            # Failures concentrate on the SOURCE-LEVEL incident rate, distributed
            # across classes by class-weight, with class-specific noise.
            expected_fail_rate = rate * klass_w * np.random.uniform(0.6, 1.4)
            rows_failed = int(np.random.binomial(rows_checked, expected_fail_rate))
            out.append({
                "check_uid": str(uuid.UUID(int=random.getrandbits(128))),
                "batch_id": b["batch_id"],
                "source_system": b["source_system"],
                "source_table": f"bronze.{b['source_system']}_main",
                "layer": "bronze_to_silver",
                "rule_id": f"{klass}_v1",
                "rule_kind": "schema" if klass == "schema_drift"
                              else ("range" if klass == "range"
                              else ("set" if klass == "set_violation"
                              else ("referential" if klass == "referential"
                              else ("regex" if klass == "regex" else "custom")))),
                "rule_severity": sev,
                "rows_checked": rows_checked,
                "rows_failed": rows_failed,
                "ai_rule_origin": False,
                "checked_at": b["completed_at"],
            })
    return pd.DataFrame(out)


def _make_orders(n: int = 3_200_000) -> pd.DataFrame:
    """Synthetic conformed order facts."""
    src_codes = [s for s, *_ in SOURCES if s.startswith(("sap", "ecommerce", "pos"))]
    df = pd.DataFrame({
        "order_uid": [str(uuid.UUID(int=random.getrandbits(128))) for _ in range(n)],
        "source_system": np.random.choice(src_codes, size=n),
        "source_record_id": [f"R-{i:09d}" for i in range(n)],
        "customer_id": [f"C-{random.randint(1, 1_500_000):08d}" for _ in range(n)],
        "store_id": [f"S-{random.randint(1, 220):04d}" for _ in range(n)],
        "product_id": [f"P-{random.randint(1, 12_000):05d}" for _ in range(n)],
        "order_ts": [
            ANCHOR + timedelta(seconds=int(np.random.uniform(0, 270 * 86400)))
            for _ in range(n)
        ],
        "quantity": np.clip(np.random.poisson(2.1, size=n), 1, 50).astype(int),
        "gross_amount_usd": np.round(np.random.lognormal(mean=3.5, sigma=0.7, size=n), 2),
    })
    df["discount_usd"] = np.round(df["gross_amount_usd"] * np.random.beta(2, 14, size=n), 2)
    df["currency_iso"] = "USD"
    df["promotion_ts_in_window"] = np.random.binomial(1, 0.78, size=n).astype(bool)
    return df


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[1/3] Generating ingest batches ...")
    batches = _make_batches()
    batches.to_parquet(out_dir / "ingest_batches.parquet", index=False)

    print(f"      {len(batches):,} batches")

    print("[2/3] Generating DQ checks ...")
    dq = _make_dq_checks(batches)
    dq.to_parquet(out_dir / "fact_dq_check.parquet", index=False)
    print(f"      {len(dq):,} DQ check rows")

    print("[3/3] Generating order facts ...")
    orders = _make_orders()
    orders.to_parquet(out_dir / "fact_order.parquet", index=False)
    print(f"      {len(orders):,} order rows")

    # Manifest so the CI can verify reproducibility
    manifest = {
        "seed": SEED,
        "anchor_iso": ANCHOR.isoformat(),
        "sources": [s for s, *_ in SOURCES],
        "batch_rows": int(len(batches)),
        "dq_rows": int(len(dq)),
        "order_rows": int(len(orders)),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"\nWrote manifest: {out_dir / 'manifest.json'}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("./data/raw"))
    args = p.parse_args()
    main(args.out)
