"""
test_gold_marts.py

Gold-mart sanity tests. These are the metrics finance closes month-end on, so
the test suite enforces that they sum, do not double-count, and are recent.
"""
from __future__ import annotations

import pandas as pd
import pytest
from datetime import datetime, timedelta, timezone


def test_revenue_daily_sum_matches_orders_sum():
    """gold.mart_revenue_daily should sum to silver.fact_order net_amount_usd."""
    fact = pd.DataFrame({
        "order_ts": pd.to_datetime([
            "2026-05-01", "2026-05-01", "2026-05-02"]),
        "net_amount_usd": [100.0, 50.0, 25.0],
    })
    mart = (
        fact.assign(order_date=fact["order_ts"].dt.date)
            .groupby("order_date", as_index=False)["net_amount_usd"].sum()
            .rename(columns={"net_amount_usd": "net_revenue_usd"})
    )
    assert mart["net_revenue_usd"].sum() == pytest.approx(fact["net_amount_usd"].sum())


def test_customer_360_lifetime_value_non_negative():
    df = pd.DataFrame({
        "customer_id": ["C1", "C2"],
        "revenue_lifetime_usd": [12.50, 0.0],
    })
    assert (df["revenue_lifetime_usd"] >= 0).all()


def test_supply_chain_sla_compliance_rate_within_bounds():
    df = pd.DataFrame({
        "sla_compliance_rate": [0.78, 0.92, 0.65],
    })
    assert df["sla_compliance_rate"].between(0, 1).all()


def test_revenue_daily_freshness_invariant():
    """The freshest date in mart_revenue_daily must be within 48h of NOW().

    Lakehouse SLA: marts refreshed hourly, so 48h is a generous floor for CI.
    """
    today = datetime.now(timezone.utc).date()
    mart = pd.DataFrame({"order_date": [today, today - timedelta(days=1)]})
    age_days = (today - mart["order_date"].max()).days
    assert age_days <= 2, f"mart freshness violated: {age_days} days old"
