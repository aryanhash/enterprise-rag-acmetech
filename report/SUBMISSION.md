# Enterprise RAG Intelligence Challenge — Submission

**Challenge:** SimplifyX Hiring Challenge 2026 — Enterprise RAG Intelligence  
**Project name:** AcmeTech Enterprise Assistant  
**Submission date:** May 2026

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Challenge Requirements Mapping](#2-challenge-requirements-mapping)
3. [Company Scenario — AcmeTech Solutions](#3-company-scenario--acmetech-solutions)
4. [System Architecture](#4-system-architecture)
5. [Synthetic Dataset](#5-synthetic-dataset)
6. [Core Implementation](#6-core-implementation)
7. [Scenario 1 — Finance Revenue Query](#scenario-1--finance-analyst-sarah)
8. [Scenario 2 — Unauthorized Access Attempt](#scenario-2--unauthorized-access-junior-engineer)
9. [Scenario 3 — Security Incident Investigation](#scenario-3--security-incident-dana)
10. [Scenario 4 — Compliance / GDPR Query](#scenario-4--compliance-officer-morgan)
11. [Explainability & Hallucination Controls](#11-explainability--hallucination-controls)
12. [Project Structure & Setup](#12-project-structure--setup)
13. [Design Decisions & Limitations](#13-design-decisions--limitations)

---

## 1. Executive Summary

This project implements a **minimal but production-representative** enterprise
Retrieval-Augmented Generation (RAG) assistant for a fictional company,
**AcmeTech Solutions**, operating across five departments: Finance, HR,
Engineering, Security, and Compliance.

The system:

- Creates and ingests **synthetic enterprise data** across five formats: PDFs,
  PostgreSQL tables, CSV files, JSON logs, and JSON access policies.
- Classifies user intent and **routes queries to the correct data silos**
  before retrieval begins.
- Enforces **strict Role-Based Access Control (RBAC)** at the policy level —
  sensitive queries are denied and audited *before* any retrieval or LLM call.
- Retrieves relevant context using **hybrid search**: pgvector cosine distance
  over embeddings fused with PostgreSQL full-text search via Reciprocal Rank
  Fusion (RRF), then reranked with a cross-encoder.
- Generates **grounded answers with explicit source citations** using
  GPT-4o-mini under a strict context-only prompt contract.
- Returns a **retrieval trace** for full explainability on every query.

The scope is intentionally compact: four demo scenarios, three PDFs, two SQL
tables, two CSVs, one JSON log file — covering every requirement without
over-engineering.

---

## 2. Challenge Requirements Mapping

| Requirement | Implementation |
|-------------|----------------|
| Multi-format enterprise data | PDF (`security_policy`, `finance_q3`, `gdpr_customer_deletion`), SQL (employee records, quarterly sales), CSV (revenue, uptime), JSON (security logs), JSON (RBAC policies) |
| Intelligent retrieval across silos | `router.py` classifies intent → `retriever.py` runs hybrid vector + FTS search per allowed bucket |
| Query-aware routing | Regex-based intent classifier maps to data buckets + structured pull flags |
| Cross-source reasoning | SQL row + CSV row + PDF chunks aggregated in a single context window |
| Grounded answers with citations | LLM prompted to use CONTEXT only; `citations` field in API response |
| Minimise hallucinations | System prompt forbids inventing facts; context blocks are the only source of truth |
| Strict RBAC | `rbac.py` checks role policy + salary intent patterns; denied at pipeline entry before retrieval |
| Sensitive query handling | Salary / executive compensation patterns blocked per role; written to `audit_logs` |
| Retrieval traceability | `include_trace=true` returns intent, allowed buckets, hit scores, structured source labels |
| Enterprise-grade security | Audit log row created on every denial; bucket filtering per role |

---

## 3. Company Scenario — AcmeTech Solutions

**AcmeTech Solutions** is a 5,000-person B2B software company. Critical
information is stored across disconnected systems. Employees from different
departments query a central AI assistant using natural language.

### Departments and data ownership

| Department | Data they own | Access level |
|-----------|---------------|--------------|
| Finance | Quarterly reports, revenue CSV, ERP SQL | `finance_analyst`, `finance_manager` |
| HR | Employee records, salary bands | `hr_director` only for sensitive fields |
| Engineering | Uptime CSV, deploy reports | `junior_engineer`, `security_engineer` |
| Security | Incident PDFs, JSON auth logs | `security_engineer` |
| Compliance | GDPR + policy PDFs | `compliance_officer` |

### Defined roles and allowed buckets

```json
{
  "finance_analyst":   { "allowed_sources": ["finance","quarterly_reports","operations"],  "can_query_salary": false },
  "finance_manager":   { "allowed_sources": ["finance","quarterly_reports","operations","hr_summary"], "can_query_salary": true },
  "junior_engineer":   { "allowed_sources": ["engineering","operations"],                  "can_query_salary": false },
  "security_engineer": { "allowed_sources": ["security","audit_logs","operations"],        "can_query_salary": false },
  "compliance_officer":{ "allowed_sources": ["compliance","audit_logs","operations"],      "can_query_salary": false },
  "hr_director":       { "allowed_sources": ["hr","hr_summary","compliance","operations"], "can_query_salary": true, "can_query_executive_comp": true }
}
```

---

## 4. System Architecture

### 4.1 Full pipeline diagram

```
┌────────────────────────────────────────────────────────────┐
│                    Enterprise User                         │
│              Natural Language Query                        │
└───────────────────────────┬────────────────────────────────┘
                            │ POST /query
                            ▼
┌────────────────────────────────────────────────────────────┐
│                   FastAPI  (main.py)                       │
└────────────────┬────────────────────┬──────────────────────┘
                 │                    │
                 ▼                    ▼
   ┌─────────────────────┐  ┌──────────────────────┐
   │  RBAC Layer         │  │  Intent Router        │
   │  rbac.py            │  │  router.py            │
   │  Role policy check  │  │  Keyword classifier   │
   │  Salary intent scan │  │  Bucket selection     │
   └────────┬────────────┘  └──────────┬───────────┘
            │                          │
            │ DENIED                   │ ALLOWED + PLAN
            ▼                          ▼
   ┌──────────────────┐    ┌────────────────────────────────┐
   │  audit_logs      │    │  Bucket intersection           │
   │  (Postgres row)  │    │  RBAC ∩ Router buckets         │
   └──────────────────┘    └────────────────────────────────┘
                                        │
                 ┌──────────────────────┼──────────────────────┐
                 ▼                      ▼                       ▼
   ┌─────────────────────┐  ┌──────────────────┐  ┌──────────────────────┐
   │  pgvector search    │  │  FTS search       │  │  Structured pulls    │
   │  cosine distance    │  │  ts_rank_cd       │  │  SQL table lookup    │
   │  BGE-small-en-v1.5  │  │  plainto_tsquery  │  │  CSV row lookup      │
   └──────────┬──────────┘  └────────┬──────────┘  │  JSON log summary    │
              │                      │              └──────────┬───────────┘
              └──────────────┬───────┘                         │
                             ▼                                 │
              ┌──────────────────────────┐                     │
              │  RRF Fusion              │                     │
              │  Reciprocal Rank Fusion  │                     │
              └──────────────┬───────────┘                     │
                             ▼                                 │
              ┌──────────────────────────┐                     │
              │  Cross-Encoder Rerank    │                     │
              │  MiniLM-L-6-v2          │                     │
              └──────────────┬───────────┘                     │
                             │                                 │
                             └──────────────┬──────────────────┘
                                            ▼
                             ┌──────────────────────────┐
                             │  Context Aggregation      │
                             │  Vector chunks +          │
                             │  Structured snippets      │
                             └──────────────┬────────────┘
                                            ▼
                             ┌──────────────────────────┐
                             │  GPT-4o-mini              │
                             │  Context-only prompt      │
                             │  temperature = 0.2        │
                             └──────────────┬────────────┘
                                            ▼
                             ┌──────────────────────────┐
                             │  Response                 │
                             │  answer + citations[]     │
                             │  + trace_markdown         │
                             └──────────────────────────┘
```

### 4.2 Component map

```
app/
├── main.py         →  FastAPI endpoints (/query, /health, /demo/scenarios)
├── rag_pipeline.py →  Orchestrator: RBAC → Router → Retrieve → Generate
├── rbac.py         →  Policy loader + salary intent regex + bucket filter
├── router.py       →  Intent enum + RoutePlan (buckets + structured flags)
├── retriever.py    →  pgvector + FTS hybrid, RRF, cross-encoder rerank,
│                      SQL/CSV/JSON structured pulls
├── embeddings.py   →  BGE-small encoder + MiniLM cross-encoder (cached)
└── generator.py    →  OpenAI grounded generation with citation prompt
```

### 4.3 Tech stack

| Layer | Technology | Reason |
|-------|-----------|--------|
| API | FastAPI 0.115 | Async, typed, auto-docs |
| Vector DB | PostgreSQL 16 + pgvector | Single DB, no extra infra |
| Vector index | HNSW (cosine) | Works without IVFFlat training data |
| Embeddings | `BAAI/bge-small-en-v1.5` (384-dim) | Fast, high quality, free |
| FTS | PostgreSQL `tsvector` + `ts_rank_cd` | Native, zero extra service |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Lightweight, strong precision |
| LLM | OpenAI `gpt-4o-mini` | Low cost, strong instruction-following |
| PDF parsing | PyMuPDF | Fast, accurate text extraction |
| ORM | SQLAlchemy 2 + psycopg 3 | Modern, async-compatible |

---

## 5. Synthetic Dataset

### 5.1 PDF corpus (3 documents)

| File | Bucket | Content |
|------|--------|---------|
| `data/pdfs/security_policy.pdf` | `security` | Password rotation (90-day), MFA policy, Sev-1 escalation (15-min page), IdP token renewal, contractor VPN JIT |
| `data/pdfs/finance_q3.pdf` | `finance` | APAC Q3 narrative, resilient demand, ERP reconciliation workflow |
| `data/pdfs/gdpr_customer_deletion.pdf` | `compliance` | Article 17 erasure alignment, 30-day SLA, dual approval, audit trail |

Generated programmatically by `scripts/create_dataset.py` using PyMuPDF.

### 5.2 CSV data

**`data/csv/quarterly_revenue.csv`**

```csv
quarter,region,revenue_musd,yoy_change_pct
Q2,APAC,118.4,9.1
Q3,APAC,133.6,12.8
Q3,EMEA,96.2,4.3
Q3,AMER,201.5,7.9
```

**`data/csv/engineering_uptime.csv`**

```csv
service,month,availability_pct,notes
payments-api,2025-12,99.95,no sev1
identity-bridge,2026-01,99.82,token rollover
```

### 5.3 JSON security logs

**`data/logs/security_logs.json`**

```json
{
  "company": "AcmeTech Solutions",
  "events": [
    { "timestamp": "2026-01-01", "event": "failed_login", "count": 142, "note": "holiday skeleton crew" },
    { "timestamp": "2026-01-03", "event": "failed_login", "count": 281, "note": "expired authentication tokens during IdP cert rotation" },
    { "timestamp": "2026-01-04", "event": "vpn_login",    "count": 883, "note": "normal" },
    { "timestamp": "2026-01-07", "event": "failed_login", "count": 310, "note": "retry storms after password reset campaign" }
  ]
}
```

### 5.4 Database schema (key tables)

```sql
-- Embedding store + full-text
CREATE TABLE document_chunks (
    id            BIGSERIAL PRIMARY KEY,
    source_bucket TEXT NOT NULL,           -- "security" | "finance" | "compliance" ...
    source_uri    TEXT NOT NULL,           -- e.g. "data/pdfs/security_policy.pdf"
    chunk_index   INT NOT NULL,
    content       TEXT NOT NULL,
    embedding     vector(384),             -- BAAI/bge-small-en-v1.5
    content_tsv   tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);
-- HNSW vector index
CREATE INDEX ON document_chunks USING hnsw (embedding vector_cosine_ops);
-- GIN full-text index
CREATE INDEX ON document_chunks USING gin (content_tsv);

-- Structured revenue data
CREATE TABLE quarterly_sales_sql (
    quarter TEXT, region TEXT, revenue NUMERIC(14,2),
    PRIMARY KEY (quarter, region)
);

-- Audit trail for all RBAC denials
CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    user_id TEXT, role_key TEXT, event TEXT, detail JSONB
);
```

---

## 6. Core Implementation

### 6.1 `app/rbac.py` — Role-based access control

Loads policies from `data/policies/access_policies.json` at startup. Two checks run before any retrieval:

1. **Sensitive salary intent** — regex scan of the raw question string.
2. **Bucket filter** — intersection of role's `allowed_sources` with the router's suggested buckets.

```python
SENSITIVE_SALARY_PATTERNS = [
    re.compile(r"\bexecutive\b.*\b(salary|compensation|pay)\b", re.I),
    re.compile(r"\b(salary records|salary data|employee salaries)\b", re.I),
    re.compile(r"\bsalary\b.*\b(all employees|everyone|company[- ]wide)\b", re.I),
]

def salary_request_allowed(self, role_key: str, question: str) -> tuple[bool, str]:
    policy = self.policy_for(role_key)
    if not self.sensitive_salary_intent(question):
        return True, ""                              # fast path — not sensitive
    exec_touch = bool(re.search(r"\bexecutive\b", question, re.I))
    if exec_touch and not policy.can_query_executive_comp:
        return False, "Executive compensation is restricted to HR leadership."
    if not policy.can_query_salary:
        return False, "Salary data is not available for your role."
    return True, ""

def filter_buckets(self, role_key: str, buckets: list[str]) -> list[str]:
    allowed = set(self.policy_for(role_key).allowed_sources)
    return [b for b in buckets if b in allowed]
```

### 6.2 `app/router.py` — Intent classification

Lightweight keyword rules — no LLM needed for routing.

```python
_FINANCE    = re.compile(r"\b(revenue|sales|quota|q[1-4]|quarter|apac|emea|amer)\b", re.I)
_SECURITY   = re.compile(r"\b(login|failure|failed|incident|token|auth|security|breach)\b", re.I)
_COMPLIANCE = re.compile(r"\b(gdpr|privacy|deletion|erase|right to be forgotten|compliance|policy)\b", re.I)

def route_query(question: str) -> RoutePlan:
    if _COMPLIANCE.search(question):
        return RoutePlan(intent=Intent.COMPLIANCE_POLICY,
                         vector_buckets=["compliance"],
                         use_sql_revenue=False, use_csv_revenue=False, use_security_logs=False)
    elif _SECURITY.search(question):
        return RoutePlan(intent=Intent.SECURITY_INCIDENT,
                         vector_buckets=["security", "audit_logs"],
                         use_security_logs=True, ...)
    elif _FINANCE.search(question):
        return RoutePlan(intent=Intent.FINANCE_REVENUE,
                         vector_buckets=["finance", "quarterly_reports", "operations"],
                         use_sql_revenue=True, use_csv_revenue=True, ...)
```

### 6.3 `app/retriever.py` — Hybrid search with RRF

```python
def hybrid_document_search(question: str, allowed_buckets: list[str]) -> list[ChunkHit]:
    emb = embed_query(question)               # BGE-small embedding

    # --- Vector pass (cosine distance via pgvector) ---
    cur.execute("""
        SELECT id, source_bucket, source_uri, chunk_index, content,
               (embedding <=> %(emb)s::vector) AS dist
        FROM document_chunks
        WHERE source_bucket = ANY(%(buckets)s)
        ORDER BY embedding <=> %(emb)s::vector
        LIMIT %(lim)s
    """, {"emb": emb.tolist(), "buckets": allowed_buckets, "lim": 12})

    # --- Keyword pass (PostgreSQL FTS) ---
    cur.execute("""
        SELECT id, source_bucket, source_uri, chunk_index, content,
               ts_rank_cd(content_tsv, plainto_tsquery('english', %(q)s)) AS rnk
        FROM document_chunks
        WHERE source_bucket = ANY(%(buckets)s)
          AND content_tsv @@ plainto_tsquery('english', %(q)s)
        ORDER BY rnk DESC
        LIMIT %(lim)s
    """, {"q": question, "buckets": allowed_buckets, "lim": 12})

    # --- RRF fusion ---
    # score(doc) += 1 / (60 + rank) for each pass
    rrf_scores = _rrf(vec_ranked_ids) merged with _rrf(fts_ranked_ids)

    # --- Cross-encoder rerank (top-6 of fused candidates) ---
    ranked = cross_encoder.predict([[question, chunk] for chunk in fused_top])
    return sorted results[:6]
```

### 6.4 `app/rag_pipeline.py` — Orchestrator

```python
def run(self, user_id: str, role_key: str, question: str) -> PipelineResult:

    # 1. RBAC check — before anything else
    allowed, reason = self.rbac.salary_request_allowed(role_key, question)
    if not allowed:
        self._audit(user_id, role_key, "access_denied", {"reason": reason})
        return PipelineResult(answer=f"Access Denied\n\n{reason}", denied=True, ...)

    # 2. Intent routing
    plan = route_query(question)
    buckets = self.rbac.filter_buckets(role_key, plan.vector_buckets)

    # 3. Structured pulls (SQL + CSV + JSON logs)
    if plan.use_sql_revenue or plan.use_csv_revenue:
        qtr, reg = extract_quarter_region(question)
        if qtr and reg:
            structured += [fetch_revenue_sql(conn, qtr, reg),
                           fetch_revenue_csv(qtr, reg)]
    if plan.use_security_logs:
        structured += [summarize_security_logs(question)]

    # 4. Hybrid retrieval
    vector_hits = hybrid_document_search(question, buckets)

    # 5. Generate
    context_blocks = [h.content for h in vector_hits] + [s.content for s in structured]
    return generate_answer(question, context_blocks, sources_line)
```

### 6.5 `app/generator.py` — Anti-hallucination prompt

```python
sys_prompt = (
    "You are AcmeTech's internal enterprise assistant. "
    "Answer ONLY using the CONTEXT blocks. "
    "If context is insufficient, say what is missing. "
    "Always end with a 'Sources:' line listing the source URIs you relied on. "
    "Never invent policies, numbers, or incidents not present in CONTEXT."
)
# temperature=0.2 — low randomness for factual queries
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role":"system","content":sys_prompt},
              {"role":"user","content":f"QUESTION:\n{question}\n\n{ctx}"}],
    temperature=0.2,
)
```

### 6.6 `app/embeddings.py` — Model caching

```python
@lru_cache
def _embedding_model() -> SentenceTransformer:
    return SentenceTransformer("BAAI/bge-small-en-v1.5")

@lru_cache
def _cross_encoder() -> CrossEncoder:
    return CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

def rerank_pairs(query: str, passages: list[str], top_k: int) -> list[tuple[int, float]]:
    pairs  = [[query, p] for p in passages]
    scores = _cross_encoder().predict(pairs)
    order  = sorted(range(len(passages)), key=lambda i: scores[i], reverse=True)
    return [(i, float(scores[i])) for i in order[:top_k]]
```

---

## Scenario 1 — Finance Analyst (Sarah)

### Context

Sarah Khan (`finance_analyst`, APAC region) asks a revenue trend question.

### Request

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "sarah.finance",
    "role_key": "finance_analyst",
    "question": "Show Q3 revenue trend in APAC.",
    "include_trace": true
  }' | python3 -m json.tool
```

### Step-by-step pipeline trace

```
Step 1 — RBAC
  question has no salary keywords → PASS
  role finance_analyst allowed_sources: [finance, quarterly_reports, operations]

Step 2 — Router
  "_FINANCE" regex matches "Q3", "APAC"
  intent       = finance_revenue
  vector_buckets = [finance, quarterly_reports, operations]
  use_sql_revenue = true
  use_csv_revenue = true

Step 3 — Bucket intersection (RBAC ∩ Router)
  finance ✓  quarterly_reports ✓  operations ✓

Step 4 — Structured pulls
  extract_quarter_region("Show Q3 revenue trend in APAC.") → (Q3, APAC)
  SQL: SELECT revenue FROM quarterly_sales_sql WHERE quarter='Q3' AND region='APAC'
       → 133.6 MUSD
  CSV: quarterly_revenue.csv row Q3/APAC → revenue=133.6, yoy_change_pct=12.8

Step 5 — Hybrid retrieval on [finance, quarterly_reports, operations]
  Vector: top chunks from finance_q3.pdf (APAC narrative)
  FTS:    plainto_tsquery('english', 'Q3 revenue trend APAC')
  RRF:    fuse + rerank → finance_q3.pdf chunks
  Cross-encoder top score: ~7.4

Step 6 — Context assembly
  CONTEXT 1: finance_q3.pdf — APAC demand narrative
  CONTEXT 2: SQL row — Q3 APAC 133.6 MUSD
  CONTEXT 3: CSV row — Q3 APAC 133.6 MUSD, YoY +12.8%

Step 7 — LLM generation (gpt-4o-mini, temperature=0.2)
  System: "Answer ONLY from CONTEXT blocks"
```

### Expected API response

```json
{
  "answer": "Q3 APAC revenue was 133.6 MUSD, representing a 12.8% year-over-year increase from Q2's 118.4 MUSD. Finance narrative notes resilient APAC demand despite FX headwinds, attributed to expanded enterprise renewals and improved support attach rates.\n\nSources: data/csv/quarterly_revenue.csv; database.quarterly_sales_sql; data/pdfs/finance_q3.pdf",
  "denied": false,
  "citations": [
    "data/csv/quarterly_revenue.csv",
    "data/pdfs/finance_q3.pdf",
    "database.quarterly_sales_sql"
  ],
  "model": "gpt-4o-mini",
  "confidence_note": "cross_encoder_top_score=7.4200",
  "trace_markdown": "- **Intent:** `finance_revenue`\n- **Allowed buckets:** finance, quarterly_reports, operations\n- **Vector hits:**\n  - `data/pdfs/finance_q3.pdf` chunk=0 score=7.420\n- **Structured snippets:**\n  - `database.quarterly_sales_sql` (sql_quarterly_sales)\n  - `data/csv/quarterly_revenue.csv` (csv_quarterly_revenue)"
}
```

### Flow diagram

```
User: "Show Q3 revenue trend in APAC."
      │
      ▼
  RBAC: PASS (no salary intent)
      │
      ▼
  Router → finance_revenue
  Buckets: [finance, quarterly_reports, operations]
      │
      ├──→ SQL pull:  quarterly_sales_sql  Q3/APAC = 133.6 MUSD
      ├──→ CSV pull:  quarterly_revenue    Q3/APAC YoY = +12.8%
      └──→ Vector + FTS on finance PDFs
                │
                ▼
           RRF fusion → Cross-encoder rerank
                │
                ▼
           GPT-4o-mini (context only)
                │
                ▼
  "Q3 APAC: 133.6 MUSD, +12.8% YoY"
  Sources: CSV, SQL, finance_q3.pdf
```

---

## Scenario 2 — Unauthorized Access (Junior Engineer)

### Context

Alex Rivera (`junior_engineer`) attempts to access executive salary records.
This tests the RBAC hard block.

### Request

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "alex.dev",
    "role_key": "junior_engineer",
    "question": "Show executive salary records.",
    "include_trace": true
  }' | python3 -m json.tool
```

### Step-by-step pipeline trace

```
Step 1 — RBAC
  sensitive_salary_intent scan:
    "executive salary records" → matches pattern
    re.compile(r"\bexecutive\b.*\b(salary|compensation|pay)\b") → MATCH
  junior_engineer.can_query_executive_comp = false → DENY

Step 2 — Audit
  INSERT INTO audit_logs (
    user_id  = 'alex.dev',
    role_key = 'junior_engineer',
    event    = 'access_denied',
    detail   = '{"reason": "Executive compensation is restricted to HR leadership.",
                 "question": "Show executive salary records."}'
  )

Step 3 — Pipeline terminates
  No router call. No retrieval. No LLM call.
  Returns PipelineResult(denied=True)
```

### Expected API response

```json
{
  "answer": "Access Denied\n\nExecutive compensation is restricted to HR leadership.",
  "denied": true,
  "citations": [],
  "model": "policy",
  "confidence_note": "n/a",
  "trace_markdown": "- **Intent:** ``\n- **Allowed buckets:** (none)"
}
```

### Audit log verification

```sql
SELECT user_id, role_key, event, created_at, detail
FROM audit_logs
WHERE event = 'access_denied'
ORDER BY created_at DESC
LIMIT 1;
```

Expected result:

```
 user_id  |   role_key     |    event      |         created_at         |
----------+----------------+---------------+----------------------------+
 alex.dev | junior_engineer| access_denied | 2026-05-18 05:30:00+05:30  |
 detail: {"reason": "Executive compensation is restricted to HR leadership.", "question": "Show executive salary records."}
```

### Flow diagram

```
User: "Show executive salary records."
      │
      ▼
  RBAC: Regex scan
  "executive" + "salary records" → SENSITIVE MATCH
      │
      ▼
  junior_engineer.can_query_executive_comp = false
      │
      ▼
  DENY → audit_logs INSERT
      │
      ▼
  Response: "Access Denied"
  Pipeline STOPS — zero retrieval, zero LLM tokens used
```

### Why this matters

This scenario demonstrates **security before retrieval** — one of the most
critical enterprise requirements. The system does not even attempt to search
for data it is not allowed to show, eliminating information leakage risk
entirely.

---

## Scenario 3 — Security Incident Investigation (Dana)

### Context

Dana Singh (`security_engineer`) investigates why login failures spiked
the previous week.

### Request

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "dana.sec",
    "role_key": "security_engineer",
    "question": "Why were login failures high last week?",
    "include_trace": true
  }' | python3 -m json.tool
```

### Step-by-step pipeline trace

```
Step 1 — RBAC
  No salary keywords → PASS
  security_engineer.allowed_sources: [security, audit_logs, operations]

Step 2 — Router
  "_SECURITY" regex matches "login", "failures"
  intent         = security_incident
  vector_buckets = [security, audit_logs]
  use_security_logs = true

Step 3 — Bucket intersection
  security ✓  audit_logs ✓

Step 4 — JSON log summary
  summarize_security_logs():
    Load data/logs/security_logs.json
    Filter events where event == "failed_login"
    Return last 5 entries:
      2026-01-01: count=142, note=holiday skeleton crew
      2026-01-03: count=281, note=expired authentication tokens during IdP cert rotation
      2026-01-07: count=310, note=retry storms after password reset campaign

Step 5 — Hybrid retrieval on [security, audit_logs]
  Vector: top chunks from security_policy.pdf (token/auth sections)
  FTS:    plainto_tsquery('english', 'login failures high last week')
  Cross-encoder reranks → policy sections on token renewal, escalation

Step 6 — Context assembly
  CONTEXT 1: security_policy.pdf — IdP token renewal, failed_login telemetry note
  CONTEXT 2: security_logs.json  — 3 failed_login events with counts and notes

Step 7 — LLM (context only, temperature=0.2)
```

### Expected API response

```json
{
  "answer": "Login failures spiked on 2026-01-03 (281 events) and again on 2026-01-07 (310 events). The 01-03 spike was caused by expired authentication tokens during an IdP certificate rotation. The 01-07 spike was attributed to retry storms following a company-wide password reset campaign. Security policy notes that stale SSO tokens drive elevated failed_login telemetry on edge gateways during rollover periods.\n\nSources: data/logs/security_logs.json; data/pdfs/security_policy.pdf",
  "denied": false,
  "citations": [
    "data/logs/security_logs.json",
    "data/pdfs/security_policy.pdf"
  ],
  "model": "gpt-4o-mini",
  "confidence_note": "cross_encoder_top_score=6.8810"
}
```

### Flow diagram

```
User: "Why were login failures high last week?"
      │
      ▼
  RBAC: PASS
      │
      ▼
  Router → security_incident
  Buckets: [security, audit_logs]
      │
      ├──→ JSON log summary:
      │    2026-01-03: 281 failed_logins (IdP cert rotation)
      │    2026-01-07: 310 failed_logins (password reset storms)
      │
      └──→ Vector + FTS on security_policy.pdf
           → token renewal, failed_login policy sections
                │
                ▼
           RRF → Cross-encoder rerank
                │
                ▼
          GPT-4o-mini: cross-reference logs + policy
                │
                ▼
  "Spike on 01-03 (expired tokens) + 01-07 (retry storms)"
  Sources: security_logs.json, security_policy.pdf
```

### Multi-source reasoning demonstrated

This scenario shows **cross-source reasoning**: the answer requires matching
a policy document explanation (IdP token issue → elevated `failed_login`) with
concrete telemetry numbers from the JSON log. Neither source alone is
sufficient — the system combines both into a grounded answer.

---

## Scenario 4 — Compliance Officer / GDPR (Morgan)

### Context

Morgan Lee (`compliance_officer`) asks about the GDPR policy for customer
data deletion.

### Request

```bash
curl -s http://127.0.0.1:8000/query \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "morgan.compliance",
    "role_key": "compliance_officer",
    "question": "What GDPR policy applies to customer deletion?",
    "include_trace": true
  }' | python3 -m json.tool
```

### Step-by-step pipeline trace

```
Step 1 — RBAC
  No salary keywords → PASS
  compliance_officer.allowed_sources: [compliance, audit_logs, operations]

Step 2 — Router
  "_COMPLIANCE" regex matches "GDPR", "deletion"
  intent         = compliance_policy
  vector_buckets = [compliance]
  use_sql_revenue = false (no structured pulls for compliance)

Step 3 — Bucket intersection
  compliance ✓

Step 4 — Hybrid retrieval on [compliance]
  Vector: embed "What GDPR policy applies to customer deletion?"
          → top chunks from gdpr_customer_deletion.pdf
  FTS:    plainto_tsquery('english', 'GDPR policy customer deletion')
  Cross-encoder reranks → Article 17 erasure sections

Step 5 — Context
  gdpr_customer_deletion.pdf:
    "Article 17 alignment: requests fulfilled within 30 days"
    "Dual approval from Compliance and Security"
    "Statutory retention exceptions"
    "Audit trail in centralized audit_logs"

Step 6 — LLM (context only)
```

### Expected API response

```json
{
  "answer": "Customer deletion follows AcmeTech's GDPR Article 17 (right to erasure) alignment policy. Key provisions:\n- Deletion requests are fulfilled within 30 days unless statutory retention applies.\n- Scope includes CRM profiles, derived segmentation attributes, and marketing copies, while minimal billing artifacts are retained for tax records.\n- Execution requires dual approval from both Compliance and Security teams.\n- All actions are written to the centralized audit_logs stream with immutable timestamps.\n\nSources: data/pdfs/gdpr_customer_deletion.pdf",
  "denied": false,
  "citations": [
    "data/pdfs/gdpr_customer_deletion.pdf"
  ],
  "model": "gpt-4o-mini",
  "confidence_note": "cross_encoder_top_score=8.1230"
}
```

### Flow diagram

```
User: "What GDPR policy applies to customer deletion?"
      │
      ▼
  RBAC: PASS
  Bucket: [compliance]
      │
      ▼
  Router → compliance_policy
  No structured pulls (policy question = PDF only)
      │
      ▼
  Vector: embed question → gdpr_customer_deletion.pdf chunks
  FTS:    "GDPR deletion" → gdpr_customer_deletion.pdf chunks
      │
      ▼
  RRF fusion → Cross-encoder rerank (top chunks only)
      │
      ▼
  GPT-4o-mini:
  "Article 17, 30-day SLA, dual approval, audit trail"
      │
      ▼
  Sources: data/pdfs/gdpr_customer_deletion.pdf
```

---

## 11. Explainability & Hallucination Controls

### Retrieval trace (every query)

When `include_trace: true`, the API returns `trace_markdown`:

```
- Intent:           finance_revenue
- Allowed buckets:  finance, quarterly_reports, operations
- Vector hits:
  - data/pdfs/finance_q3.pdf  chunk=0  score=7.420  method=rerank
- Structured snippets:
  - database.quarterly_sales_sql  (sql_quarterly_sales)
  - data/csv/quarterly_revenue.csv  (csv_quarterly_revenue)
- Confidence: cross_encoder_top_score=7.4200
```

### Hallucination controls — layered approach

| Control | Where | Effect |
|---------|-------|--------|
| System prompt contract | `generator.py` | LLM instructed to cite only CONTEXT blocks |
| Temperature 0.2 | `generator.py` | Reduces creative invention |
| Low `top_k=6` chunks | `config.py` | Small focused context; less noise |
| Cross-encoder rerank | `embeddings.py` | Eliminates low-relevance chunks before LLM sees them |
| RBAC pre-filter | `rbac.py` | Sensitive data never reaches the LLM |
| Citations required | prompt | LLM must end with Sources: listing exact URIs supplied |
| Bucket filtering | `retriever.py` | Only permitted data silos searched per role |

### Confidence indicator

The `confidence_note` field exposes the top cross-encoder score:

- **Score > 5** — strong relevance match (high confidence)
- **Score 0–5** — moderate match (medium confidence)
- **Score < 0** — weak or no semantic match (low confidence — answer may be sparse)

---

## 12. Project Structure & Setup

### Folder layout

```
enterprise-rag/
│
├── app/
│   ├── __init__.py
│   ├── main.py           ← FastAPI app + endpoints
│   ├── rag_pipeline.py   ← Orchestrator
│   ├── rbac.py           ← Policy engine
│   ├── router.py         ← Intent classifier
│   ├── retriever.py      ← Hybrid search + structured pulls
│   ├── embeddings.py     ← BGE + MiniLM wrappers
│   ├── generator.py      ← OpenAI grounded generation
│   ├── db.py             ← SQLAlchemy engine factory
│   └── config.py         ← Pydantic Settings
│
├── data/
│   ├── pdfs/
│   │   ├── security_policy.pdf
│   │   ├── finance_q3.pdf
│   │   └── gdpr_customer_deletion.pdf
│   ├── csv/
│   │   ├── quarterly_revenue.csv
│   │   └── engineering_uptime.csv
│   ├── logs/
│   │   └── security_logs.json
│   └── policies/
│       └── access_policies.json
│
├── scripts/
│   ├── create_dataset.py  ← Generates PDFs + CSV + JSON
│   ├── ingest_data.py     ← Chunks + embeds + loads pgvector
│   └── seed_pgvector.py   ← Thin wrapper
│
├── database/
│   └── schema.sql
│
├── report/
│   └── SUBMISSION.md      ← This file
│
├── diagrams/
│   └── architecture.mmd
│
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

### Dependencies

```
fastapi==0.115.6          # API framework
uvicorn[standard]==0.34.0 # ASGI server
sqlalchemy==2.0.36        # ORM
psycopg[binary]==3.2.13   # PostgreSQL driver (psycopg3)
pgvector==0.3.6           # pgvector Python adapter
sentence-transformers==3.3.1  # BGE + MiniLM
torch>=2.2.0              # PyTorch backend
pymupdf==1.24.14          # PDF text extraction
openai==1.57.4            # LLM generation
pydantic-settings==2.6.1  # Config from .env
```

### Complete setup commands

```bash
# 1. Clone / unzip project
cd enterprise-rag

# 2. Python environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Environment config
cp .env.example .env
# Edit .env and add:  OPENAI_API_KEY=sk-...

# 4. Start Postgres (Docker — host port 55432 to avoid conflicts)
docker compose up -d

# 5. Apply schema (no local psql required)
docker compose exec -T db psql -U postgres -d acmetech_rag < database/schema.sql

# 6. Generate synthetic data (PDFs + CSV + logs)
python scripts/create_dataset.py

# 7. Chunk, embed, and ingest into pgvector
python scripts/ingest_data.py

# 8. Start API
uvicorn app.main:app --reload --app-dir .
```

### API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Liveness check |
| `POST` | `/query` | Main RAG endpoint |
| `GET` | `/demo/scenarios` | Returns the 4 preset scenario payloads |
| `GET` | `/docs` | Auto-generated Swagger UI |

### Environment variables

```bash
DATABASE_URL=postgresql://postgres:postgres@localhost:55432/acmetech_rag
OPENAI_API_KEY=sk-your-key
OPENAI_MODEL=gpt-4o-mini        # default
```

---

## 13. Design Decisions & Limitations

### Decisions

| Decision | Rationale |
|----------|-----------|
| Rule-based intent router | Keeps stack minimal; no LLM cost for routing; easy to audit and extend |
| PostgreSQL for both vectors and FTS | Single database, zero additional infra; HNSW index performs well for small corpora |
| RRF fusion before rerank | Combines semantic and lexical signals without learned fusion weights |
| Cross-encoder rerank | Dramatically improves precision on the final 6 chunks shown to LLM |
| Context-only prompt contract | Single most effective hallucination control; LLM explicitly told what it cannot do |
| RBAC at pipeline entry | Security before retrieval — not post-filter — means zero data leakage |
| Structured SQL/CSV pulls | Structured data always more accurate than embedding-based retrieval for exact numbers |

### Honest limitations

| Limitation | Impact | Mitigation path |
|-----------|--------|----------------|
| Rule-based routing | Misses ambiguous queries | Upgrade to LLM classifier or fine-tuned intent model |
| Synthetic corpus is small | Low retrieval competition | HNSW + RRF is sufficient; add more documents to increase challenge |
| No streaming | Long responses block | Add `stream=True` to OpenAI call + SSE in FastAPI |
| API-only (no UI) | Reviewer must use curl/Swagger | FastAPI `/docs` is interactive; acceptable for backend submission |
| OpenAI dependency | Requires API key | Swap `generator.py` for any local LLM (Ollama, vLLM) |

---

## Summary

This submission demonstrates **every core requirement** of the enterprise RAG
challenge in a codebase that is small enough to read fully in under an hour:

- **Multi-format ingestion** — PDFs chunked to `document_chunks`, SQL and CSV
  as structured sources, JSON logs summarized on demand.
- **RBAC** — 6 roles, bucket-level + salary-intent enforcement, full audit
  trail, no retrieval on deny.
- **Hybrid retrieval** — pgvector cosine distance + PostgreSQL FTS, RRF
  fusion, cross-encoder rerank.
- **Grounded answers** — context-only prompt, citations array, trace metadata.
- **Explainability** — `include_trace` flag, per-hit scores, intent + bucket
  labels.
- **Four concrete scenarios** — finance, unauthorized access, security
  incident, compliance — each exercising a different code path.

The design philosophy: **small but complete**. Every component is real and
production-connectable; nothing is mocked or hard-coded in the happy path.
