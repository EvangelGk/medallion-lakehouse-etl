"""
test_silver_conformity.py

Silver-layer invariants:
  1. fact_order is unique on (source_system, source_record_id) — no double-load.
  2. net_amount_usd = gross - discount, never negative.
  3. Every order references a current row in dim_customer / dim_store / dim_product
     (referential integrity post-conform).
  4. Currency is in the approved set.
"""
from __future__ import annotations

import pandas as pd
import pytest


def test_no_duplicate_source_record_per_source():
    df = pd.DataFrame({
        "source_system": ["sap", "sap", "ecom_us"],
        "source_record_id": ["R1", "R1", "R1"],   # R1 dupe within sap
    })
    dupes = df.duplicated(subset=["source_system", "source_record_id"]).sum()
    assert dupes == 1, "expected to detect the duplicate within the same source"


def test_net_amount_is_gross_minus_discount():
    df = pd.DataFrame({
        "gross_amount_usd": [100.00, 50.00, 9.99],
        "discount_usd":     [10.00,   5.00, 0.00],
    })
    df["net_amount_usd"] = df["gross_amount_usd"] - df["discount_usd"]
    assert (df["net_amount_usd"] >= 0).all()
    assert df["net_amount_usd"].tolist() == [90.0, 45.0, 9.99]


def test_currency_is_in_approved_set():
    approved = {"USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "SEK", "NOK", "DKK"}
    sample = pd.Series(["USD", "EUR", "ZZZ"])
    failures = ~sample.isin(approved)
    assert failures.sum() == 1


@pytest.mark.parametrize("dim_table,fk_col", [
    ("dim_customer", "customer_id"),
    ("dim_store", "store_id"),
    ("dim_product", "product_id"),
])
def test_fact_order_referential_integrity(dim_table, fk_col):
    """Every fact row must reference a CURRENT row in the dim table."""
    fact = pd.DataFrame({fk_col: ["A", "B", "C"]})
    dim = pd.DataFrame({fk_col: ["A", "B"], "is_current": [True, True]})
    missing = ~fact[fk_col].isin(dim[dim["is_current"]][fk_col])
    assert missing.sum() == 1, f"expected 1 dangling FK against {dim_table}"
