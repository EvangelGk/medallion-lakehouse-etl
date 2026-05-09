"""
test_bronze_schema.py

Pandera schema tests for the Bronze landing tables. Bronze is schema-on-read,
but every payload that lands MUST have a sha256_hash and a non-null batch_id —
that is the audit-trail invariant.
"""
from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
import pytest


@pytest.fixture
def bronze_schema() -> pa.DataFrameSchema:
    return pa.DataFrameSchema({
        "batch_id": pa.Column(str, nullable=False),
        "source_record_id": pa.Column(str, nullable=False),
        "ingested_at": pa.Column("datetime64[ns]", nullable=False),
        "payload_hash": pa.Column(str, nullable=False,
                                   checks=pa.Check.str_length(min_value=64, max_value=64)),
    })


def test_bronze_schema_accepts_valid_rows(bronze_schema):
    df = pd.DataFrame({
        "batch_id": ["b-1", "b-2"],
        "source_record_id": ["r-1", "r-2"],
        "ingested_at": pd.to_datetime(["2026-05-09", "2026-05-09"]),
        "payload_hash": ["a" * 64, "b" * 64],
    })
    bronze_schema.validate(df)


def test_bronze_schema_rejects_missing_batch_id(bronze_schema):
    df = pd.DataFrame({
        "batch_id": [None, "b-2"],
        "source_record_id": ["r-1", "r-2"],
        "ingested_at": pd.to_datetime(["2026-05-09", "2026-05-09"]),
        "payload_hash": ["a" * 64, "b" * 64],
    })
    with pytest.raises(pa.errors.SchemaError):
        bronze_schema.validate(df)


def test_bronze_schema_rejects_short_hash(bronze_schema):
    df = pd.DataFrame({
        "batch_id": ["b-1"],
        "source_record_id": ["r-1"],
        "ingested_at": pd.to_datetime(["2026-05-09"]),
        "payload_hash": ["abc"],   # not 64 chars
    })
    with pytest.raises(pa.errors.SchemaError):
        bronze_schema.validate(df)
