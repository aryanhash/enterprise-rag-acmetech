"""Orchestrates RBAC, routing, retrieval, and generation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from sqlalchemy import text

from app.db import get_engine
from app.generator import generate_answer
from app.rbac import RBACService
from app.retriever import (
    StructuredSnippet,
    extract_quarter_region,
    fetch_revenue_csv,
    fetch_revenue_sql,
    hybrid_document_search,
    summarize_security_logs,
)
from app.router import route_query


@dataclass
class RetrievalTrace:
    intent: str
    allowed_buckets: list[str]
    vector_hits: list[dict[str, object]] = field(default_factory=list)
    structured: list[dict[str, str]] = field(default_factory=list)


@dataclass
class PipelineResult:
    answer: str
    denied: bool
    denial_reason: str
    confidence_note: str
    trace: RetrievalTrace
    citations: list[str]
    model: str


class RAGPipeline:
    def __init__(self) -> None:
        self.rbac = RBACService()
        self.engine = get_engine()

    def _audit(self, user_id: str, role_key: str, event: str, detail: dict) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO audit_logs (user_id, role_key, event, detail)
                    VALUES (:uid, :rk, :ev, CAST(:det AS jsonb))
                    """
                ),
                {"uid": user_id, "rk": role_key, "ev": event, "det": json.dumps(detail)},
            )

    def run(self, user_id: str, role_key: str, question: str) -> PipelineResult:
        trace = RetrievalTrace(intent="", allowed_buckets=[], vector_hits=[], structured=[])

        allowed, reason = self.rbac.salary_request_allowed(role_key, question)
        if not allowed:
            self._audit(user_id, role_key, "access_denied", {"reason": reason, "question": question})
            return PipelineResult(
                answer=f"Access Denied\n\n{reason}",
                denied=True,
                denial_reason=reason,
                confidence_note="n/a",
                trace=trace,
                citations=[],
                model="policy",
            )

        plan = route_query(question)
        trace.intent = plan.intent.value
        buckets = self.rbac.filter_buckets(role_key, plan.vector_buckets)
        trace.allowed_buckets = buckets

        structured: list[StructuredSnippet] = []

        if plan.use_sql_revenue or plan.use_csv_revenue:
            qtr, reg = extract_quarter_region(question)
            if qtr and reg:
                fin_ok = "finance" in buckets or "quarterly_reports" in buckets
                with self.engine.connect() as conn:
                    if plan.use_sql_revenue and fin_ok:
                        hit = fetch_revenue_sql(conn, qtr, reg)
                        if hit:
                            structured.append(hit)
                    if plan.use_csv_revenue and fin_ok:
                        hit = fetch_revenue_csv(qtr, reg)
                        if hit:
                            structured.append(hit)

        if plan.use_security_logs and "audit_logs" in buckets:
            hit = summarize_security_logs(question)
            if hit:
                structured.append(hit)

        vector_hits: list = []
        citations: list[str] = []
        vector_hits = hybrid_document_search(question, buckets)

        for h in vector_hits:
            trace.vector_hits.append(
                {
                    "source_uri": h.source_uri,
                    "bucket": h.source_bucket,
                    "chunk_index": h.chunk_index,
                    "score": h.score,
                    "retrieval": h.retrieval,
                }
            )
            citations.append(h.source_uri)

        for s in structured:
            trace.structured.append({"label": s.label, "source_uri": s.source_uri})
            citations.append(s.source_uri)

        context_blocks = [h.content for h in vector_hits] + [s.content for s in structured]
        sources_line = "; ".join(sorted(set(citations)))

        if not context_blocks:
            return PipelineResult(
                answer=(
                    "No permitted sources matched this query after routing/RBAC. "
                    "Try rephrasing or request access from IT."
                ),
                denied=False,
                denial_reason="",
                confidence_note="low — empty context",
                trace=trace,
                citations=[],
                model="n/a",
            )

        top = vector_hits[0].score if vector_hits else 0.0
        gen = generate_answer(question, context_blocks, sources_line=sources_line)

        return PipelineResult(
            answer=gen.text,
            denied=False,
            denial_reason="",
            confidence_note=f"cross_encoder_top_score={top:.4f}",
            trace=trace,
            citations=sorted(set(citations)),
            model=gen.model,
        )


def format_trace_markdown(res: PipelineResult) -> str:
    lines = [
        f"- **Intent:** `{res.trace.intent}`",
        f"- **Allowed buckets:** {', '.join(res.trace.allowed_buckets) or '(none)'}",
        "- **Vector hits:**",
    ]
    for h in res.trace.vector_hits:
        lines.append(f"  - `{h['source_uri']}` chunk={h['chunk_index']} score={h['score']:.3f}")
    lines.append("- **Structured snippets:**")
    for s in res.trace.structured:
        lines.append(f"  - `{s['source_uri']}` ({s['label']})")
    lines.append(f"- **Confidence:** {res.confidence_note}")
    return "\n".join(lines)
