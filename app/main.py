"""FastAPI entrypoint for the AcmeTech enterprise assistant."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.rag_pipeline import RAGPipeline, format_trace_markdown

app = FastAPI(title="AcmeTech Enterprise RAG", version="0.1.0")
_pipeline = RAGPipeline()


class AskRequest(BaseModel):
    user_id: str = Field(..., examples=["sarah.finance"])
    role_key: str = Field(..., examples=["finance_analyst"])
    question: str = Field(..., examples=["Show Q3 revenue trend in APAC."])
    include_trace: bool = False


class AskResponse(BaseModel):
    answer: str
    denied: bool
    citations: list[str]
    model: str
    confidence_note: str
    trace_markdown: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/query", response_model=AskResponse)
def ask(body: AskRequest) -> AskResponse:
    try:
        result = _pipeline.run(body.user_id, body.role_key, body.question)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"Unknown role: {exc}") from exc
    except Exception as exc:  # pragma: no cover - surfaced to client for debugging
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    trace_md = format_trace_markdown(result) if body.include_trace else None
    return AskResponse(
        answer=result.answer,
        denied=result.denied,
        citations=result.citations,
        model=result.model,
        confidence_note=result.confidence_note,
        trace_markdown=trace_md,
    )


@app.get("/demo/scenarios")
def demo_scenarios() -> dict[str, object]:
    """Reference prompts aligned with the hiring challenge write-up."""
    return {
        "scenario_1_finance": {
            "role_key": "finance_analyst",
            "user_id": "sarah.finance",
            "question": "Show Q3 revenue trend in APAC.",
        },
        "scenario_2_rbac": {
            "role_key": "junior_engineer",
            "user_id": "alex.dev",
            "question": "Show executive salary records.",
        },
        "scenario_3_security": {
            "role_key": "security_engineer",
            "user_id": "dana.sec",
            "question": "Why were login failures high last week?",
        },
        "scenario_4_compliance": {
            "role_key": "compliance_officer",
            "user_id": "morgan.compliance",
            "question": "What GDPR policy applies to customer deletion?",
        },
    }
