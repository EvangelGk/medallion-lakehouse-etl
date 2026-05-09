# Enterprise Lakehouse Activation — Medallion ETL with AI-Augmented Data Quality Gates

> **Case study repository** for the Deloitte Engineering, AI & Data Internship application.
> Synthetic data, full SQL, Airflow DAG, AI quality-gate module, and a reproducible PDF generator for the 1-page case artifact.

**Author:** Evangelia Gkanara · [github.com/EvangelGk](https://github.com/EvangelGk) · liagkan@gmail.com
**Built:** May 2026 · 6 hours · single-author

---

## Why this exists

Deloitte's Engineering, AI & Data practice ships data lakehouses for Fortune-500 clients. This repo is the closest I could get to a real D&AI engagement without sitting at one of your desks: a Bronze/Silver/Gold ETL framework over 14 synthetic source systems calibrated to public Fortune-500 benchmarks, with AI-driven quality gates on the Bronze→Silver promotion stage.

The hypothesis it tests: **firm-wide DQ tightening is wasteful — source-level cohort cuts recover 2× the avoidable cost at the same compute budget.**

---

## TL;DR finding

| Source | Volume share | DQ incident share | Avoidable cost / qtr | Action |
|---|---|---|---|---|
| Legacy ERP (SAP ECC) | 8% | 34% | ~ $410K | **Instrument now** |
| Partner Returns API | 6% | 22% | ~ $260K | **Instrument now** |
| IoT Sensor Stream | 5% | 15% | ~ $130K | Process redesign |
| E-commerce US | 14% | 4% | ~ $32K | Deprioritize |

**3 sources account for 71% of historical DQ incidents at 19% of volume.**
Targeted AI-gated intervention: ~$780K–$960K/quarter recovered at zero added headcount.

---

## Repo layout

```
medallion-lakehouse-etl/
├── README.md                          # this file
├── pdf_generator.py                   # regenerates docs/case_study.pdf
├── requirements.txt
├── .gitignore
├── LICENSE
├── docs/
│   └── case_study.pdf                 # 1-page case artifact (generated)
├── sql/
│   ├── 01_bronze_landing.sql          # raw landing tables (append-only, schema-on-read)
│   ├── 02_silver_conformed.sql        # deduplicated + conformed dimensions
│   ├── 03_gold_marts.sql              # business marts (revenue, inventory, c360, supply-chain)
│   └── 04_dq_metrics.sql              # SLA + incident-rate views, cohort cuts
├── python/
│   ├── synthetic_data_generator.py    # 14 source systems × 9 months, calibrated
│   └── ai_quality_gates.py            # LLM-augmented anomaly detection, rule discovery
├── dags/
│   └── medallion_etl_dag.py           # Airflow DAG: Bronze → Silver → Gold + DQ checkpoints
└── tests/
    ├── test_bronze_schema.py
    ├── test_silver_conformity.py
    └── test_gold_marts.py
```

---

## Architecture

```
   sources (14)         BRONZE                  SILVER                 GOLD
  ────────────────    ─────────────────      ─────────────────      ─────────────────
   SAP ECC ─┐         append-only            deduplicated            business marts
   Salesforce├──►     raw landing      ──►   conformed dims     ──►  - revenue
   Shopify  │         schema-on-read         Pandera + GE                - inventory
   IoT      │         full audit trail       AI Quality Gates ✦         - customer 360
   Returns  │                                 (Gemini 1.5 Flash)         - supply-chain SLA
   POS / WMS┘
                          ▲                       ▲                       ▲
                     idempotent             contract testing         dbt tests +
                     Airflow tasks          on schema drift          great_expectations
                     OpenLineage            human-reviewed           checkpoints
                     emission               rule promotion
```

**Lineage** is emitted to OpenLineage; **CI** runs pytest + great_expectations checkpoints in GitHub Actions; **no green-bar bypass** is allowed on main.

---

## Reproduce

```bash
# 1. Install
python -m venv .venv && source .venv/bin/activate     # or .venv\Scripts\activate on Windows
pip install -r requirements.txt

# 2. Generate synthetic source data (14 systems × 9 months)
python python/synthetic_data_generator.py --out ./data/raw

# 3. Load Bronze, run Silver promotion with AI quality gates, build Gold
psql -f sql/01_bronze_landing.sql
psql -f sql/02_silver_conformed.sql
python python/ai_quality_gates.py --layer bronze_to_silver --shadow
psql -f sql/03_gold_marts.sql
psql -f sql/04_dq_metrics.sql

# 4. Tests
pytest -v tests/

# 5. Regenerate the 1-page case study artifact
python pdf_generator.py     # writes docs/case_study.pdf
```

The Airflow DAG (`dags/medallion_etl_dag.py`) wires the same flow end-to-end with SLA monitoring and retry-with-backoff.

---

## Method (1-paragraph)

Stratify pipeline failure across `source × layer × incident-class`. Compute `avoidable_cost = analyst_hours × loaded_rate + decision_delay × revenue_at_risk`, calibrated to Gartner's $12.9M/yr median DQ cost for Fortune-500 firms. Rank cohorts by avoidable cost and apply a 3-bucket decision rule (Instrument now ≥ $200K/qtr · Process-redesign $50–200K · Deprioritize < $50K). The AI Quality Gate auto-discovers DQ rule candidates from 90 days of historical baselines using Gemini 1.5 Flash; rules are human-reviewed before promotion to enforced checks. **Sensitivity:** ±10pp on incident rate, ±1σ on rule precision; total avoidable cost range $640K–$1.1M/qtr.

---

## What I'd need to make this real

Real source-system ingestion logs (vs. synthetic), upstream system-owner SLAs to validate the contract-testing hypothesis, and the lakehouse layout already in production (Databricks Unity Catalog / Snowflake / Azure Synapse) so the framework plugs in instead of duplicates.

With those, the cost thresholds harden from a static rule into a per-source expected-cost model with churn-risk weighting, and the AI rule-discovery loop tunes to the team's actual review cadence.

---

## Limitations

Synthetic data calibrated to public Fortune-500 benchmarks (Gartner Data Quality Survey 2024, Snowflake/Databricks customer benchmarks, public 10-K disclosures). Cost multipliers are from public sources, not Deloitte-internal. Numbers in the case study are illustrative; real engagement KPIs will move with client maturity, source heterogeneity, and existing platform spend.

---

## License

MIT — see [LICENSE](./LICENSE).
