-- AcmeTech Enterprise RAG — PostgreSQL + pgvector
-- Run once against your database (see README).

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS employee_records (
    employee_id     TEXT PRIMARY KEY,
    full_name       TEXT NOT NULL,
    department      TEXT NOT NULL,
    role_key        TEXT NOT NULL,
    salary_band     TEXT NOT NULL,
    region          TEXT NOT NULL,
    quarterly_sales NUMERIC(14, 2)
);

CREATE TABLE IF NOT EXISTS quarterly_sales_sql (
    quarter TEXT NOT NULL,
    region  TEXT NOT NULL,
    revenue NUMERIC(14, 2) NOT NULL,
    PRIMARY KEY (quarter, region)
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id            BIGSERIAL PRIMARY KEY,
    source_bucket TEXT NOT NULL,
    source_uri    TEXT NOT NULL,
    chunk_index   INT NOT NULL,
    content       TEXT NOT NULL,
    embedding     vector(384),
    meta          JSONB DEFAULT '{}'::jsonb,
    content_tsv   tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);

-- HNSW works well for small corpora without IVFFlat training.
CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
    ON document_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS document_chunks_tsv_idx ON document_chunks USING gin (content_tsv);

CREATE INDEX IF NOT EXISTS document_chunks_bucket_idx ON document_chunks (source_bucket);

CREATE TABLE IF NOT EXISTS audit_logs (
    id         BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_id    TEXT NOT NULL,
    role_key   TEXT NOT NULL,
    event      TEXT NOT NULL,
    detail     JSONB DEFAULT '{}'::jsonb
);
