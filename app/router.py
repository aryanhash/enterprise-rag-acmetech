"""Lightweight intent routing (keyword + rules). Keeps stack minimal."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class Intent(str, Enum):
    FINANCE_REVENUE = "finance_revenue"
    SECURITY_INCIDENT = "security_incident"
    COMPLIANCE_POLICY = "compliance_policy"
    ENGINEERING_GENERAL = "engineering_general"
    GENERAL = "general"


@dataclass
class RoutePlan:
    intent: Intent
    vector_buckets: list[str]
    use_sql_revenue: bool
    use_csv_revenue: bool
    use_security_logs: bool


_FINANCE = re.compile(r"\b(revenue|sales|quota|q[1-4]|quarter|apac|emea|amer)\b", re.I)
_SECURITY = re.compile(r"\b(login|failure|failed|incident|token|auth|security|breach)\b", re.I)
_COMPLIANCE = re.compile(r"\b(gdpr|privacy|deletion|erase|right to be forgotten|compliance|policy)\b", re.I)


def route_query(question: str) -> RoutePlan:
    q = question.strip()
    buckets: list[str] = []
    use_sql = False
    use_csv = False
    use_logs = False
    intent = Intent.GENERAL

    if _COMPLIANCE.search(q):
        intent = Intent.COMPLIANCE_POLICY
        buckets = ["compliance"]
    elif _SECURITY.search(q):
        intent = Intent.SECURITY_INCIDENT
        buckets = ["security", "audit_logs"]
        use_logs = True
    elif _FINANCE.search(q):
        intent = Intent.FINANCE_REVENUE
        buckets = ["finance", "quarterly_reports", "operations"]
        use_sql = True
        use_csv = True
    elif re.search(r"\b(engineering|deploy|service|uptime)\b", q, re.I):
        intent = Intent.ENGINEERING_GENERAL
        buckets = ["engineering", "operations"]

    if intent == Intent.GENERAL:
        buckets = ["operations"]

    # De-duplicate preserving order
    seen: set[str] = set()
    buckets = [b for b in buckets if not (b in seen or seen.add(b))]

    return RoutePlan(
        intent=intent,
        vector_buckets=buckets,
        use_sql_revenue=use_sql,
        use_csv_revenue=use_csv,
        use_security_logs=use_logs,
    )
