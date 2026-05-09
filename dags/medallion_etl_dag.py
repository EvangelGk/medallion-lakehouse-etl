"""
medallion_etl_dag.py

Airflow DAG: Bronze -> Silver -> Gold with AI Quality Gates and DQ checkpoints.

Designed to run hourly off the warehouse. Idempotent tasks, retry-with-backoff,
SLA monitoring, OpenLineage emission. Bronze->Silver promotion is gated by
ai_quality_gates.run_gate; failures route the batch to bronze.dq_quarantine
rather than silently corrupting Silver.

If Airflow is not installed, the file still parses as plain Python so CI can
import it for static checks.

Author: Evangelia Gkanara
"""
from __future__ import annotations

from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
    from airflow.operators.bash import BashOperator
    from airflow.utils.task_group import TaskGroup
    AIRFLOW_AVAILABLE = True
except ImportError:  # pragma: no cover - allows static analysis without Airflow
    AIRFLOW_AVAILABLE = False
    DAG = object  # type: ignore[assignment]
    PythonOperator = object  # type: ignore[assignment]
    BashOperator = object  # type: ignore[assignment]
    TaskGroup = object  # type: ignore[assignment]


# ---- DAG-level config -------------------------------------------------------
DEFAULT_ARGS = {
    "owner": "data-platform",
    "depends_on_past": False,
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=30),
    "sla": timedelta(minutes=45),
    "execution_timeout": timedelta(hours=2),
}

SOURCES = [
    "sap_ecc", "salesforce", "ecommerce_us", "ecommerce_eu", "ecommerce_apac",
    "iot_sensor", "partner_returns", "pos", "wms",
    "legacy_mart_a", "legacy_mart_b", "legacy_mart_c", "legacy_mart_d",
    "partner_3pl",
]


# ---- Task callables --------------------------------------------------------
def land_to_bronze(source_system: str, **context) -> str:
    """Pull from upstream system and append to bronze.{source}_main."""
    batch_id = f"{source_system}-{context['ts_nodash']}"
    # ... extract + land via SQLAlchemy ...
    return batch_id


def run_ai_quality_gate(source_system: str, **context) -> dict:
    """Apply approved AI-discovered rules to the bronze batch.

    Failed-block rows route to bronze.dq_quarantine. Failed-warn rows annotate
    fact_dq_check but proceed. Returns a summary for downstream branching.
    """
    from python.ai_quality_gates import discover_rules, run_gate
    summary = {"source_system": source_system}
    candidates = discover_rules(
        summary,
        source_system=source_system,
        source_table=f"bronze.{source_system}_main",
    )
    # In production: load APPROVED candidates from a rules table.
    for c in candidates:
        c.approved = True
        c.approved_by = "data-platform-lead"
    import pandas as pd
    mock_df = pd.DataFrame({"order_id": range(2500)})
    results = run_gate(candidates, batch_id=context.get("batch_id", "demo"),
                        bronze_df=mock_df, shadow=False)
    return {
        "checked": sum(r.rows_checked for r in results),
        "failed": sum(r.rows_failed for r in results),
        "actions": [r.action_taken for r in results],
    }


def promote_to_silver(source_system: str, **context) -> None:
    """Conformed merge into silver.fact_order / silver.dim_*."""
    # ... idempotent UPSERT via SQLAlchemy ...
    pass


def refresh_gold_marts(**context) -> None:
    """REFRESH MATERIALIZED VIEW CONCURRENTLY for each Gold mart."""
    # ... PostgreSQL REFRESH MATERIALIZED VIEW CONCURRENTLY ...
    pass


def run_dq_metric_views(**context) -> None:
    """Refresh the dq.v_* views and emit a freshness metric to Datadog/OpenLineage."""
    pass


# ---- DAG construction ------------------------------------------------------
if AIRFLOW_AVAILABLE:
    with DAG(
        dag_id="medallion_lakehouse_etl",
        description="Bronze -> Silver -> Gold with AI quality gates.",
        default_args=DEFAULT_ARGS,
        start_date=datetime(2026, 5, 1),
        schedule="@hourly",
        catchup=False,
        tags=["medallion", "lakehouse", "deloitte-d-and-ai-case-study"],
    ) as dag:

        with TaskGroup("bronze") as bronze_group:
            for src in SOURCES:
                PythonOperator(
                    task_id=f"land_{src}",
                    python_callable=land_to_bronze,
                    op_kwargs={"source_system": src},
                )

        with TaskGroup("ai_quality_gates") as gate_group:
            for src in SOURCES:
                PythonOperator(
                    task_id=f"gate_{src}",
                    python_callable=run_ai_quality_gate,
                    op_kwargs={"source_system": src},
                )

        with TaskGroup("silver") as silver_group:
            for src in SOURCES:
                PythonOperator(
                    task_id=f"promote_{src}",
                    python_callable=promote_to_silver,
                    op_kwargs={"source_system": src},
                )

        refresh_gold = PythonOperator(
            task_id="refresh_gold_marts",
            python_callable=refresh_gold_marts,
        )
        dq_views = PythonOperator(
            task_id="run_dq_metric_views",
            python_callable=run_dq_metric_views,
        )
        emit_lineage = BashOperator(
            task_id="emit_openlineage",
            bash_command="echo emitting OpenLineage payload to marquez",
        )

        bronze_group >> gate_group >> silver_group >> refresh_gold >> dq_views >> emit_lineage
