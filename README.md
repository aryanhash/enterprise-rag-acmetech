# AcmeTech Enterprise RAG (minimal, interview-ready)

Synthetic **AcmeTech Solutions** corpus + **FastAPI** assistant that enforces **RBAC**, routes queries to **PDF / SQL / CSV / JSON logs**, runs **hybrid retrieval** (`pgvector` cosine distance + Postgres **full-text ranking**), reranks with a **cross-encoder**, and answers with **OpenAI** using **citation-first** prompts.

## Why this scope?

The SimplifyX-style enterprise RAG hiring brief asks for *your own* enterprise-like dataset **and** a working pipeline. This repo stays small (~4 demo scenarios) while touching every requirement: siloed formats, routing, security, grounding, and explainability hooks (`include_trace=true`).

## Quickstart

```bash
cd enterprise-rag
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env  # add OPENAI_API_KEY

docker compose up -d   # Postgres 16 + pgvector (host port **55432** to avoid local collisions)

# Apply schema (pick one)
PGPASSWORD=postgres psql -h localhost -p 55432 -U postgres -d acmetech_rag -f database/schema.sql
# or, without a local psql client:
docker compose exec -T db psql -U postgres -d acmetech_rag < database/schema.sql

python scripts/create_dataset.py   # PDFs + CSV + JSON logs
python scripts/ingest_data.py      # chunks → embeddings → pgvector + seed tables

uvicorn app.main:app --reload --app-dir .
```

### Ask a question

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'content-type: application/json' \
  -d '{"user_id":"sarah.finance","role_key":"finance_analyst","question":"Show Q3 revenue trend in APAC.","include_trace":true}' \
  | jq
```

Scenario presets live at `GET /demo/scenarios`.

## Architecture

See `diagrams/architecture.mmd` (Mermaid) for a one-screen diagram.

Pipeline stages:

1. **RBAC** — JSON policies in `data/policies/access_policies.json` gate buckets + sensitive salary intents (audited).
2. **Routing** — Lightweight keyword router maps intents → retrieval buckets + structured pulls.
3. **Hybrid retrieval** — `document_chunks.embedding <=> query_embedding` **union** keyword hits via `ts_rank_cd`, fused with **RRF**, reranked with `cross-encoder/ms-marco-MiniLM-L-6-v2`.
4. **Structured sources** — parameterized SQL (`quarterly_sales_sql`), deterministic CSV reads (`quarterly_revenue.csv`), JSON log summarization (`security_logs.json`).
5. **Generation** — `gpt-4o-mini` must cite only supplied CONTEXT blocks.

## Dataset layout

| Asset | Purpose |
| --- | --- |
| `data/pdfs/*.pdf` | Policy + narrative grounding |
| `data/csv/quarterly_revenue.csv` | Regional revenue + YoY |
| `data/csv/engineering_uptime.csv` | Secondary structured silo |
| `data/logs/security_logs.json` | Auth telemetry |
| `database/schema.sql` | Tables + `vector(384)` for `bge-small-en-v1.5` |

## Roles tested in demos

- `finance_analyst` — Scenario 1 (finance SQL + CSV + PDF).
- `junior_engineer` — Scenario 2 (salary denial + audit).
- `security_engineer` — Scenario 3 (logs + security PDF).
- `compliance_officer` — Scenario 4 (GDPR PDF chunks).

## Explainability & hallucination controls

- API flag `include_trace` returns buckets, structured pulls, and vector hits.
- Prompt contract forbids facts outside CONTEXT; responses must end with explicit **Sources:** aligned with supplied URIs.
- Sensitive queries short-circuit **before** retrieval and emit `audit_logs` rows.

## Report hints

`report/outline.md` lists what to screenshot for reviewers.

## License

Synthetic data only — safe for public repos.
