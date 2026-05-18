"""Hybrid retrieval (pgvector + FTS) with optional structured pulls."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.embeddings import embed_query, rerank_pairs


@dataclass
class ChunkHit:
    source_bucket: str
    source_uri: str
    chunk_index: int
    content: str
    score: float
    retrieval: str  # "vector" | "fts" | "rerank"


@dataclass
class StructuredSnippet:
    label: str
    content: str
    source_uri: str


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _rrf(ids: list[tuple[str, float]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for rank, (cid, _) in enumerate(ids):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return scores


def hybrid_document_search(question: str, allowed_buckets: list[str]) -> list[ChunkHit]:
    """Vector + keyword fusion (RRF), then cross-encoder rerank."""
    settings = get_settings()
    if not allowed_buckets:
        return []

    emb = embed_query(question)
    emb_list = emb.tolist()

    conn = psycopg.connect(settings.database_url)
    register_vector(conn)
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, source_bucket, source_uri, chunk_index, content,
                       (embedding <=> %(emb)s::vector) AS dist
                FROM document_chunks
                WHERE source_bucket = ANY(%(buckets)s)
                ORDER BY embedding <=> %(emb)s::vector
                LIMIT %(lim)s
                """,
                {"emb": emb_list, "buckets": allowed_buckets, "lim": settings.vector_candidate_k},
            )
            vec_rows = cur.fetchall()
            cur.execute(
                """
                SELECT id, source_bucket, source_uri, chunk_index, content,
                       ts_rank_cd(content_tsv, plainto_tsquery('english', %(q)s)) AS rnk
                FROM document_chunks
                WHERE source_bucket = ANY(%(buckets)s)
                  AND content_tsv @@ plainto_tsquery('english', %(q)s)
                ORDER BY rnk DESC
                LIMIT %(lim)s
                """,
                {"q": question, "buckets": allowed_buckets, "lim": settings.fts_candidate_k},
            )
            fts_rows = cur.fetchall()
    finally:
        conn.close()

    keyed: dict[str, ChunkHit] = {}

    def cid(r: Any) -> str:
        return f"{r['source_uri']}#{r['chunk_index']}"

    vec_order = [(cid(r), float(r["dist"])) for r in vec_rows]
    fts_order = [(cid(r), float(r["rnk"])) for r in fts_rows]

    rrf_scores = _rrf(vec_order)
    for i, x in enumerate(fts_order):
        rrf_scores[x[0]] = rrf_scores.get(x[0], 0.0) + 1.0 / (60 + i + 1)

    for r in vec_rows:
        key = cid(r)
        keyed[key] = ChunkHit(
            source_bucket=r["source_bucket"],
            source_uri=r["source_uri"],
            chunk_index=int(r["chunk_index"]),
            content=r["content"],
            score=rrf_scores.get(key, 0.0),
            retrieval="vector",
        )
    for r in fts_rows:
        key = cid(r)
        prev = keyed.get(key)
        if prev:
            prev.score = rrf_scores.get(key, prev.score)
            prev.retrieval = "vector+fts"
        else:
            keyed[key] = ChunkHit(
                source_bucket=r["source_bucket"],
                source_uri=r["source_uri"],
                chunk_index=int(r["chunk_index"]),
                content=r["content"],
                score=rrf_scores.get(key, 0.0),
                retrieval="fts",
            )

    fused = sorted(keyed.values(), key=lambda h: h.score, reverse=True)[: max(settings.final_top_k * 3, 12)]
    passages = [h.content for h in fused]
    ranked = rerank_pairs(question, passages, settings.final_top_k)

    out: list[ChunkHit] = []
    for idx, sc in ranked:
        base = fused[idx]
        out.append(
            ChunkHit(
                source_bucket=base.source_bucket,
                source_uri=base.source_uri,
                chunk_index=base.chunk_index,
                content=base.content,
                score=sc,
                retrieval="rerank",
            )
        )
    return out


_QUARTER_REGION = re.compile(
    r"\b(?P<q>Q[1-4])\b.*\b(?P<reg>APAC|EMEA|AMER)\b|\b(?P<reg2>APAC|EMEA|AMER)\b.*\b(?P<q2>Q[1-4])\b",
    re.I,
)


def extract_quarter_region(question: str) -> tuple[str | None, str | None]:
    m = _QUARTER_REGION.search(question.replace(" ", " "))
    if not m:
        q = re.search(r"\bQ[1-4]\b", question, re.I)
        reg = re.search(r"\b(APAC|EMEA|AMER)\b", question, re.I)
        return (q.group(0).upper() if q else None, reg.group(1).upper() if reg else None)
    quarter = (m.group("q") or m.group("q2") or "").upper()
    region = (m.group("reg") or m.group("reg2") or "").upper()
    return quarter or None, region or None


def fetch_revenue_sql(conn: Connection, quarter: str, region: str) -> StructuredSnippet | None:
    row = conn.execute(
        text(
            """
            SELECT revenue FROM quarterly_sales_sql
            WHERE lower(quarter) = lower(:q) AND lower(region) = lower(:r)
            """
        ),
        {"q": quarter, "r": region},
    ).first()
    if not row:
        return None
    rev = float(row[0])
    return StructuredSnippet(
        label="sql_quarterly_sales",
        content=f"SQL table quarterly_sales_sql: {quarter} {region} revenue USD {rev:,.2f} million.",
        source_uri="database.quarterly_sales_sql",
    )


def fetch_revenue_csv(quarter: str, region: str) -> StructuredSnippet | None:
    path = _project_root() / "data" / "csv" / "quarterly_revenue.csv"
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("quarter", "").upper() == quarter.upper() and row.get("region", "").upper() == region.upper():
                rev = row.get("revenue_musd", "")
                trend = row.get("yoy_change_pct", "")
                return StructuredSnippet(
                    label="csv_quarterly_revenue",
                    content=(
                        f"CSV quarterly_revenue.csv: {quarter} {region} revenue {rev} MUSD, "
                        f"YoY change {trend}%."
                    ),
                    source_uri="data/csv/quarterly_revenue.csv",
                )
    return None


def summarize_security_logs(question: str) -> StructuredSnippet | None:
    path = _project_root() / "data" / "logs" / "security_logs.json"
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    events = payload.get("events", [])
    fails = [e for e in events if e.get("event") == "failed_login"]
    if not fails:
        return StructuredSnippet(
            label="security_logs",
            content="No failed_login events present in security_logs.json sample.",
            source_uri="data/logs/security_logs.json",
        )

    lines = [
        f"{e['timestamp']}: failed_login count={e['count']} note={e.get('note','')}" for e in fails[-5:]
    ]
    body = "Recent failed_login samples:\n" + "\n".join(lines)
    return StructuredSnippet(label="security_logs", content=body, source_uri="data/logs/security_logs.json")
