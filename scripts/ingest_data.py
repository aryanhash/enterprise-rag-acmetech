#!/usr/bin/env python3
"""Chunk PDFs, embed with BGE-small, and load Postgres/pgvector tables."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sentence_transformers import SentenceTransformer

from app.config import get_settings


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    chunks: list[str] = []
    i = 0
    while i < len(text):
        piece = text[i : i + max_chars]
        if piece:
            chunks.append(piece.strip())
        i += max_chars - overlap
    return [c for c in chunks if c]


def pdf_to_text(path: Path) -> str:
    import fitz

    doc = fitz.open(path.as_posix())
    parts: list[str] = []
    for page in doc:
        parts.append(page.get_text())
    doc.close()
    return "\n".join(parts)


def main() -> None:
    settings = get_settings()
    model = SentenceTransformer(settings.embedding_model)

    pdf_specs = [
        ("security_policy.pdf", "security"),
        ("finance_q3.pdf", "finance"),
        ("gdpr_customer_deletion.pdf", "compliance"),
    ]

    rows: list[tuple[str, str, int, str, list[float]]] = []
    pdf_dir = ROOT / "data" / "pdfs"
    for fname, bucket in pdf_specs:
        path = pdf_dir / fname
        if not path.exists():
            raise SystemExit(f"Missing PDF {path}; run scripts/create_dataset.py first.")
        text = pdf_to_text(path)
        for idx, chunk in enumerate(chunk_text(text)):
            uri = f"data/pdfs/{fname}"
            rows.append((bucket, uri, idx, chunk, []))

    texts = [r[3] for r in rows]
    embeddings = model.encode(texts, normalize_embeddings=True)
    filled: list[tuple[str, str, int, str, list[float]]] = []
    for r, emb in zip(rows, embeddings, strict=True):
        filled.append((r[0], r[1], r[2], r[3], emb.tolist()))

    conn = psycopg.connect(settings.database_url)
    register_vector(conn)
    try:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE document_chunks RESTART IDENTITY;")
            cur.executemany(
                """
                INSERT INTO document_chunks (source_bucket, source_uri, chunk_index, content, embedding)
                VALUES (%s, %s, %s, %s, %s::vector)
                """,
                filled,
            )

            cur.execute("TRUNCATE employee_records RESTART IDENTITY;")
            cur.execute("TRUNCATE quarterly_sales_sql RESTART IDENTITY;")

            employees = [
                ("E1001", "Sarah Khan", "Finance", "finance_analyst", "L5", "APAC", 420000.00),
                ("E2044", "Alex Rivera", "Engineering", "junior_engineer", "L3", "AMER", 0.00),
                ("E3310", "Dana Singh", "Security", "security_engineer", "L6", "EMEA", 0.00),
                ("E4412", "Morgan Lee", "Compliance", "compliance_officer", "L6", "APAC", 0.00),
                ("E5002", "Jordan Hayes", "Executive", "exec_vp", "L9", "AMER", 0.00),
            ]
            cur.executemany(
                """
                INSERT INTO employee_records (employee_id, full_name, department, role_key, salary_band, region, quarterly_sales)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                employees,
            )

            sales_rows = [
                ("Q2", "APAC", 118.4),
                ("Q3", "APAC", 133.6),
                ("Q3", "EMEA", 96.2),
                ("Q3", "AMER", 201.5),
            ]
            cur.executemany(
                """
                INSERT INTO quarterly_sales_sql (quarter, region, revenue)
                VALUES (%s, %s, %s)
                """,
                sales_rows,
            )
        conn.commit()
    finally:
        conn.close()

    print(f"Ingested {len(filled)} chunks into document_chunks.")


if __name__ == "__main__":
    main()
