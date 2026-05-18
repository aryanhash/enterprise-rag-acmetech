#!/usr/bin/env python3
"""Generate synthetic AcmeTech datasets (PDFs, CSV, JSON logs)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import fitz  # PyMuPDF


ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _write_pdf(name: str, text: str, bucket_note: str = "") -> Path:
    DATA.mkdir(parents=True, exist_ok=True)
    pdf_dir = DATA / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    path = pdf_dir / name
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    block = (text + ("\n\nBucket: " + bucket_note if bucket_note else "")).strip()
    page.insert_textbox(
        fitz.Rect(56, 56, 539, 786),
        block,
        fontsize=11,
        align=fitz.TEXT_ALIGN_LEFT,
    )
    doc.save(path.as_posix())
    doc.close()
    return path


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "csv").mkdir(parents=True, exist_ok=True)
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
    (DATA / "policies").mkdir(parents=True, exist_ok=True)

    security_text = """
AcmeTech Solutions — Information Security Policy (Excerpt)

Password rotation: workforce passwords expire every 90 days; service accounts every 180 days with vault rotation.
Privileged accounts require MFA and quarterly access reviews.

Incident escalation: Sev-1 affecting authentication must page Security Operations within 15 minutes.
Customer-impacting incidents require Legal and Compliance notification within 24 hours.

Authentication hygiene: expired SSO tokens must be renewed via the corporate IdP; stale tokens drive elevated
failed_login telemetry on edge gateways during rollover weekends.

Remote access: contractor VPN usage requires Just-In-Time access approval tied to a ticket ID.
""".strip()

    finance_text = """
AcmeTech Solutions — Finance Narrative (Q3 Highlights)

APAC demand remained resilient despite FX headwinds. Sales leadership attributed growth to expanded enterprise
renewals and attach-rate improvements on premium support.

Quarterly reporting combines ERP extracts with regional CSV submissions from country controllers. Any discrepancy
greater than 1.5% triggers a reconciliation workbook prior to SEC-adjacent disclosures.

Guidance: Finance analysts should cite both the consolidated SQL extracts and regional CSV files when discussing
regional revenue momentum.
""".strip()

    gdpr_text = """
AcmeTech Solutions — GDPR Customer Deletion Policy (Article 17 alignment)

Data Subject Requests for erasure are fulfilled within 30 days unless statutory retention applies.

Deletion scope includes primary CRM profiles, derived segmentation attributes, and redundant marketing copies while
preserving minimal billing artifacts required for tax records.

Verification requires dual approval from Compliance and Security prior to executing destructive workflows.
All actions are written to the centralized audit_logs stream with immutable timestamps.
""".strip()

    _write_pdf("security_policy.pdf", security_text, bucket_note="security")
    _write_pdf("finance_q3.pdf", finance_text, bucket_note="finance / quarterly_reports")
    _write_pdf("gdpr_customer_deletion.pdf", gdpr_text, bucket_note="compliance")

    csv_path = DATA / "csv" / "quarterly_revenue.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["quarter", "region", "revenue_musd", "yoy_change_pct"])
        w.writeheader()
        rows = [
            {"quarter": "Q2", "region": "APAC", "revenue_musd": "118.4", "yoy_change_pct": "9.1"},
            {"quarter": "Q3", "region": "APAC", "revenue_musd": "133.6", "yoy_change_pct": "12.8"},
            {"quarter": "Q3", "region": "EMEA", "revenue_musd": "96.2", "yoy_change_pct": "4.3"},
            {"quarter": "Q3", "region": "AMER", "revenue_musd": "201.5", "yoy_change_pct": "7.9"},
        ]
        w.writerows(rows)

    uptime_path = DATA / "csv" / "engineering_uptime.csv"
    with uptime_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["service", "month", "availability_pct", "notes"])
        w.writeheader()
        w.writerows(
            [
                {"service": "payments-api", "month": "2025-12", "availability_pct": "99.95", "notes": "no sev1"},
                {"service": "identity-bridge", "month": "2026-01", "availability_pct": "99.82", "notes": "token rollover"},
            ]
        )

    logs = {
        "company": "AcmeTech Solutions",
        "events": [
            {
                "timestamp": "2026-01-01",
                "event": "failed_login",
                "count": 142,
                "note": "holiday skeleton crew",
            },
            {
                "timestamp": "2026-01-03",
                "event": "failed_login",
                "count": 281,
                "note": "expired authentication tokens during IdP cert rotation",
            },
            {
                "timestamp": "2026-01-04",
                "event": "vpn_login",
                "count": 883,
                "note": "normal",
            },
            {
                "timestamp": "2026-01-07",
                "event": "failed_login",
                "count": 310,
                "note": "retry storms after password reset campaign",
            },
        ],
    }
    (DATA / "logs" / "security_logs.json").write_text(json.dumps(logs, indent=2), encoding="utf-8")

    print("Synthetic dataset written under:", DATA)


if __name__ == "__main__":
    main()
