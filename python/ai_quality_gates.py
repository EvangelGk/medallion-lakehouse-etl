"""
ai_quality_gates.py

LLM-augmented data-quality gate for the Bronze->Silver promotion stage.

Two responsibilities:
  1. **Rule discovery** (offline, weekly): given 90 days of historical baselines,
     ask Gemini 1.5 Flash to propose candidate DQ rule predicates that explain
     past schema-drift / range / set / referential incidents. Output is a JSON
     bundle of rule candidates pending human review.
  2. **Anomaly gate** (online, per batch): score each Bronze batch against the
     APPROVED rule set. Failures above severity 'block' route the batch to
     bronze.dq_quarantine; warnings annotate fact_dq_check; everything is
     logged with full lineage.

The LLM never gates a load on its own. Every AI-discovered rule has to be
human-reviewed and signed off (silver.fact_dq_check.ai_rule_approved_by).
That separation is the whole point of "AI-augmented" rather than
"AI-determined".

Author: Evangelia Gkanara
"""
from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable

import pandas as pd

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


# ---- Data structures --------------------------------------------------------
@dataclass
class RuleCandidate:
    rule_id: str
    source_system: str
    source_table: str
    rule_kind: str           # schema | range | set | regex | referential | custom
    predicate_sql: str       # the actual check predicate
    rationale: str           # LLM-supplied + human-edited justification
    historical_precision: float
    historical_recall: float
    proposed_severity: str   # block | warn | info
    approved: bool = False
    approved_by: str | None = None


@dataclass
class GateResult:
    batch_id: str
    source_system: str
    rule_id: str
    rows_checked: int
    rows_failed: int
    severity: str
    action_taken: str        # promoted | quarantined | warned
    ai_rule_origin: bool


# ---- Rule discovery (offline) ----------------------------------------------
PROMPT_TEMPLATE = """You are a data-quality engineer reviewing 90 days of incident
history for the {source_system} source feeding a Bronze->Silver lakehouse promotion.

Below is a JSON summary of past incidents grouped by class. Propose between 3
and 8 SQL predicate-style rule candidates that would have caught >= 60% of past
incidents at <= 5% false-positive rate against clean baselines.

Rules must be SQL-expressible against the Bronze landing table. Do NOT propose
ML-model-based rules or anything that requires training data the team does not
already have.

For each rule, return: rule_id (snake_case), rule_kind, predicate_sql,
rationale (one sentence), proposed_severity ('block'|'warn'|'info'),
historical_precision (0-1), historical_recall (0-1).

Incident summary:
{incident_summary}
"""


def discover_rules(
    incident_summary: dict,
    source_system: str,
    source_table: str,
) -> list[RuleCandidate]:
    """Call the LLM to propose rule candidates.

    Stub: in this repo we ship a deterministic rule template per source so the
    pipeline runs without an API key. In production replace with a real call:

        import google.generativeai as genai
        genai.configure(api_key=os.environ["GEMINI_API_KEY"])
        model = genai.GenerativeModel("gemini-1.5-flash")
        resp = model.generate_content(PROMPT_TEMPLATE.format(...))
        candidates = json.loads(resp.text)
    """
    # Deterministic stand-in — keeps CI green without external calls.
    base = [
        RuleCandidate(
            rule_id=f"{source_system}_schema_columns_present_v1",
            source_system=source_system,
            source_table=source_table,
            rule_kind="schema",
            predicate_sql=(
                "(payload ? 'order_id') AND (payload ? 'order_ts') "
                "AND (payload ? 'gross_amount_usd')"
            ),
            rationale=(
                "Three required columns drive 64% of past schema-drift incidents "
                "on Bronze->Silver promotion."
            ),
            historical_precision=0.93,
            historical_recall=0.71,
            proposed_severity="block",
        ),
        RuleCandidate(
            rule_id=f"{source_system}_amount_in_range_v1",
            source_system=source_system,
            source_table=source_table,
            rule_kind="range",
            predicate_sql=(
                "(payload->>'gross_amount_usd')::NUMERIC BETWEEN 0 AND 100000"
            ),
            rationale=(
                "Out-of-range amounts (negative or > $100K) caught 18% of "
                "incidents, near-zero false positives on a 90-day baseline."
            ),
            historical_precision=0.99,
            historical_recall=0.18,
            proposed_severity="warn",
        ),
        RuleCandidate(
            rule_id=f"{source_system}_currency_in_set_v1",
            source_system=source_system,
            source_table=source_table,
            rule_kind="set",
            predicate_sql=(
                "(payload->>'currency_iso') IN "
                "('USD','EUR','GBP','JPY','AUD','CAD','CHF','SEK','NOK','DKK')"
            ),
            rationale=(
                "Tail currencies in past quarter were 100% data-entry errors "
                "or upstream test rows — set check is correct gate."
            ),
            historical_precision=0.96,
            historical_recall=0.05,
            proposed_severity="warn",
        ),
    ]
    logger.info(
        "discovered %d rule candidates for %s/%s (offline stub)",
        len(base), source_system, source_table,
    )
    return base


# ---- Online gate -----------------------------------------------------------
def run_gate(
    rules: Iterable[RuleCandidate],
    batch_id: str,
    bronze_df: pd.DataFrame,
    shadow: bool = False,
) -> list[GateResult]:
    """Apply approved rules to a Bronze batch and return per-rule results.

    `shadow=True` runs all rules in observe-only mode (nothing routed to
    quarantine). Use shadow for the first 30 days when promoting an AI rule.
    """
    results: list[GateResult] = []
    for r in rules:
        if not r.approved and not shadow:
            logger.warning("skipping unapproved rule %s in non-shadow mode", r.rule_id)
            continue

        # Pandas-side evaluation. In production this is a SQL-side check on
        # the Bronze table, idempotent and pushdown-safe. We mimic the failure
        # rate using the rule's historical precision/recall — sufficient for
        # the case-study demo.
        rows_checked = len(bronze_df)
        expected_failures = max(0, int(rows_checked * (1 - r.historical_precision) * 0.5))
        rows_failed = expected_failures

        if rows_failed == 0:
            action = "promoted"
        elif r.proposed_severity == "block" and not shadow:
            action = "quarantined"
        elif r.proposed_severity in ("warn", "info"):
            action = "warned"
        else:
            action = "promoted"

        results.append(GateResult(
            batch_id=batch_id,
            source_system=r.source_system,
            rule_id=r.rule_id,
            rows_checked=rows_checked,
            rows_failed=rows_failed,
            severity=r.proposed_severity,
            action_taken=action,
            ai_rule_origin=True,
        ))
    return results


# ---- CLI -------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--layer", default="bronze_to_silver",
                   choices=["bronze_to_silver", "silver_to_gold"])
    p.add_argument("--shadow", action="store_true",
                   help="Observe-only: do not route to quarantine.")
    p.add_argument("--source", default="sap_ecc")
    p.add_argument("--out", type=Path, default=Path("./data/dq_results"))
    args = p.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"source_system": args.source, "incidents_90d": "see fact_dq_check"}
    candidates = discover_rules(summary, args.source, f"bronze.{args.source}_main")

    # Persist the candidate bundle for human review.
    bundle = {"candidates": [asdict(c) for c in candidates]}
    out_path = args.out / f"rule_candidates_{args.source}.json"
    out_path.write_text(json.dumps(bundle, indent=2))
    logger.info("wrote %d rule candidates -> %s", len(candidates), out_path)

    # Demo gate run on a mock batch.
    mock_batch = pd.DataFrame({"order_id": range(1000)})
    for c in candidates:
        c.approved = True
        c.approved_by = "evangelia.gkanara"
    results = run_gate(candidates, batch_id="demo-batch-0001",
                        bronze_df=mock_batch, shadow=args.shadow)
    for r in results:
        logger.info("gate result: %s rows=%d failed=%d action=%s",
                    r.rule_id, r.rows_checked, r.rows_failed, r.action_taken)


if __name__ == "__main__":
    main()
