"""
pdf_generator.py - Build the 1-page Medallion Lakehouse case study artifact.

Reproducibility: run `python pdf_generator.py` to regenerate docs/case_study.pdf.
Mirrors the artifact submitted with the Deloitte Engineering, AI & Data Internship
application (May 2026). Single runtime dependency: reportlab.

Author: Evangelia Gkanara - github.com/EvangelGk
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor, black, white
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ---- Brand palette -----------------------------------------------------------
NAVY = HexColor("#0B2545")
ACCENT = HexColor("#86BC25")  # Deloitte green
GRID = HexColor("#D9D9D9")
ROW_ALT = HexColor("#F4F6FA")
MUTED = HexColor("#5A6473")

# ---- Output target -----------------------------------------------------------
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs" / "case_study.pdf"
OUT.parent.mkdir(parents=True, exist_ok=True)


# ---- Styles ------------------------------------------------------------------
def build_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=12.5, leading=14.5, textColor=NAVY, spaceAfter=1,
            alignment=TA_LEFT,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", parent=base["Italic"], fontName="Helvetica-Oblique",
            fontSize=8, leading=10, textColor=MUTED, spaceAfter=4,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=9.2, leading=11, textColor=NAVY, spaceBefore=3, spaceAfter=1,
        ),
        "body": ParagraphStyle(
            "body", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7.8, leading=9.6, textColor=black,
            alignment=TA_JUSTIFY, spaceAfter=1,
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["BodyText"], fontName="Helvetica",
            fontSize=7.8, leading=9.6, textColor=black,
            leftIndent=10, bulletIndent=0, spaceAfter=0,
        ),
        "footer": ParagraphStyle(
            "footer", parent=base["BodyText"], fontName="Helvetica-Oblique",
            fontSize=7, leading=8.5, textColor=MUTED, spaceBefore=4,
        ),
    }


# ---- Content -----------------------------------------------------------------
TITLE = (
    "Enterprise Lakehouse Activation - Medallion ETL with "
    "AI-Augmented Data Quality Gates"
)

SUBTITLE = (
    "For Deloitte Athens - Engineering, AI &amp; Data Internship Application "
    "Sample &middot; Evangelia Gkanara &middot; May 2026"
)

PROBLEM = (
    "A Fortune-500 retail client runs ~85M rows/month across 14 source systems "
    "(SAP ECC, Salesforce CRM, 3 e-commerce stores, IoT sensors on 220 stores, "
    "partner returns API, POS, WMS, 4 legacy marts). Their analytics layer is "
    "fragmented: month-end close runs 12 days because no two systems agree on "
    "revenue. Aggregate DQ incident rate is 8.4% - but the firm-wide number "
    "hides the real problem: 3 source systems generate 71% of incidents at 19% "
    "of volume, and one promotion stage (Bronze->Silver) bleeds the validation "
    "it is supposed to enforce. This case stratifies pipeline failure across "
    "source x layer x incident-class and ranks intervention points by "
    "avoidable cost."
)

DATA = (
    "Synthetic dataset calibrated to Fortune-500 retail benchmarks (Gartner "
    "Data Quality Survey 2024, Snowflake/Databricks customer benchmarks, "
    "public 10-K disclosures on data-platform spend). Scope: 14 source systems "
    "x Bronze/Silver/Gold layers x 12 incident classes x 9 months. Modelled "
    "in PostgreSQL with delta-style fact tables (fact_load, fact_dq_check, "
    "dim_source, dim_table) - same shape Databricks/Snowflake extract cleanly off."
)

METHODOLOGY = [
    "<b>Architecture:</b> Bronze (append-only raw, schema-on-read, full audit "
    "trail), Silver (deduplicated, conformed dimensions, Pandera + Great "
    "Expectations validation), Gold (business marts: revenue, inventory, "
    "customer 360, supply-chain SLAs).",
    "<b>AI Quality Gates:</b> LLM-augmented anomaly detection on Bronze->Silver "
    "promotion. Gemini 1.5 Flash auto-discovers DQ rule candidates from 90 days "
    "of historical baselines; rules human-reviewed before promotion to enforced "
    "checks.",
    "<b>Orchestration:</b> Airflow DAGs with SLA monitoring, idempotent tasks, "
    "retry-with-backoff, and per-table lineage emitted to OpenLineage.",
    "<b>CI/CD:</b> dbt tests + pytest + great_expectations checkpoints gated in "
    "GitHub Actions before any merge to main. Zero green-bar bypasses.",
    "<b>Avoidable-cost model:</b> incident_cost = analyst_hours x loaded_rate + "
    "decision_delay x revenue_at_risk (calibrated to Gartner $12.9M/yr median "
    "DQ cost for Fortune-500).",
    "<b>Decision rule:</b> Instrument now if avoidable cost &ge; $200K/qtr "
    "(AI gate + DQ rule); Process-redesign if $50-200K (contract testing with "
    "upstream owner); Deprioritize if &lt; $50K.",
]

KEY_FINDING = (
    "Three sources - Legacy ERP (SAP ECC), Partner Returns API, IoT Sensor "
    "Stream - account for 71% of historical DQ incidents at 19% of volume. "
    "All three fail at the same gate: schema drift on Bronze->Silver promotion, "
    "with 64% of incidents preventable by contract-testing the upstream payload "
    "before the load runs. Default firm-wide validation tightening would slow "
    "every pipeline and recover ~$420K/qtr; targeted AI-gated intervention "
    "recovers an estimated $780K-$960K/qtr at the same compute cost. That is "
    "the value of source-level cohort cuts."
)

TABLE_DATA = [
    ["Source", "Vol %", "DQ Incident %", "Avoid. cost/qtr", "Action"],
    ["Legacy ERP (SAP ECC)", "8%", "34%", "~ $410K", "Instrument now"],
    ["Partner Returns API", "6%", "22%", "~ $260K", "Instrument now"],
    ["IoT Sensor Stream", "5%", "15%", "~ $130K", "Process redesign"],
    ["E-commerce US", "14%", "4%", "~ $32K", "Deprioritize"],
]

RECOMMENDATION = [
    "<b>Instrument now (AI Quality Gates):</b> deploy LLM-augmented anomaly "
    "detection + auto-discovered DQ rules on Bronze->Silver for the 2 "
    "highest-incident sources. Human review on rule promotion. ~3 weeks build.",
    "<b>Process redesign (contract testing):</b> formalize JSON-schema "
    "contracts with upstream system owners; reject loads that violate contract "
    "before they hit Bronze. A/B against shadow mode. Target: cut schema-drift "
    "incidents 60%.",
    "<b>Deprioritize:</b> 4 low-incident sources - quarterly review only, "
    "basic Pandera schema check.",
    "<b>Total:</b> ~$780K-$960K avoidable cost recovered/quarter at zero added "
    "engineering headcount, full instrumentation in Airflow + dbt, queryable "
    "in SQL by anyone on the engagement.",
]

NEED_TO_GO_DEEPER = (
    "Real source-system ingestion logs (vs. synthetic), upstream system-owner "
    "SLAs to validate the contract-testing hypothesis, and the lakehouse "
    "layout already in production (Databricks Unity Catalog / Snowflake / "
    "Azure Synapse) so the framework plugs in instead of duplicates. With "
    "those, the cost thresholds harden from a static rule into a per-source "
    "expected-cost model with churn-risk weighting on the upstream "
    "relationship, and the AI rule-discovery loop tunes to the team's actual "
    "review cadence."
)

FOOTER = (
    "Built in 6 hours &middot; SQL, synthetic data generator, Airflow DAG, "
    "AI gate module &amp; pdf_generator: github.com/EvangelGk/"
    "medallion-lakehouse-etl &middot; Limitations: synthetic data calibrated "
    "to public Fortune-500 benchmarks; cost multipliers from public sources, "
    "not Deloitte-internal."
)


# ---- Layout helpers ----------------------------------------------------------
def bullet(text, styles):
    return Paragraph(f"&bull;&nbsp;&nbsp;{text}", styles["bullet"])


def build_table():
    tbl = Table(
        TABLE_DATA,
        colWidths=[5.2 * cm, 1.6 * cm, 2.7 * cm, 3.0 * cm, 3.8 * cm],
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("ALIGN", (1, 0), (-2, -1), "CENTER"),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (-1, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, ROW_ALT]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    return tbl


# ---- Build -------------------------------------------------------------------
def build(out_path=OUT):
    s = build_styles()
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.3 * cm,
        rightMargin=1.3 * cm,
        topMargin=1.0 * cm,
        bottomMargin=0.9 * cm,
        title="Enterprise Lakehouse Activation - Medallion ETL with AI Quality Gates",
        author="Evangelia Gkanara",
        subject="Deloitte Engineering, AI & Data Internship - Case Study Sample",
    )
    story = []
    story.append(Paragraph(TITLE, s["title"]))
    story.append(Paragraph(SUBTITLE, s["subtitle"]))
    story.append(Paragraph("PROBLEM", s["h2"]))
    story.append(Paragraph(PROBLEM, s["body"]))
    story.append(Paragraph("DATA", s["h2"]))
    story.append(Paragraph(DATA, s["body"]))
    story.append(Paragraph("METHODOLOGY", s["h2"]))
    for line in METHODOLOGY:
        story.append(bullet(line, s))
    story.append(Paragraph("KEY FINDING", s["h2"]))
    story.append(Paragraph(KEY_FINDING, s["body"]))
    story.append(Spacer(1, 1.5 * mm))
    story.append(build_table())
    story.append(Spacer(1, 1.5 * mm))
    story.append(Paragraph("RECOMMENDATION", s["h2"]))
    for line in RECOMMENDATION:
        story.append(bullet(line, s))
    story.append(Paragraph("WHAT I WOULD NEED FROM YOU TO GO DEEPER", s["h2"]))
    story.append(Paragraph(NEED_TO_GO_DEEPER, s["body"]))
    story.append(Paragraph(FOOTER, s["footer"]))
    doc.build(story)
    return out_path


if __name__ == "__main__":
    out = build()
    print("Generated:", out)
