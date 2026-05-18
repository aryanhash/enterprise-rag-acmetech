"""OpenAI chat completion with strict grounding instructions."""

from __future__ import annotations

from dataclasses import dataclass

from openai import OpenAI

from app.config import get_settings


@dataclass
class GeneratedAnswer:
    text: str
    model: str
    raw_messages: list[dict[str, str]]


def generate_answer(question: str, context_blocks: list[str], sources_line: str) -> GeneratedAnswer:
    settings = get_settings()
    if not settings.openai_api_key.strip():
        raise ValueError("OPENAI_API_KEY is not set. Copy .env.example to .env and add your key.")

    client = OpenAI(api_key=settings.openai_api_key)
    sys_prompt = (
        "You are AcmeTech's internal enterprise assistant. Answer ONLY using the CONTEXT blocks. "
        "If context is insufficient, say what is missing. "
        "Always end with a 'Sources:' line listing the provided source URIs you relied on "
        f"(subset of: {sources_line}). "
        "Never invent policies, numbers, or incidents not present in CONTEXT."
    )
    ctx = "\n\n".join(f"[CONTEXT {i+1}]\n{c}" for i, c in enumerate(context_blocks))
    user_prompt = f"QUESTION:\n{question}\n\n{ctx}"
    resp = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
    )
    text = resp.choices[0].message.content or ""
    return GeneratedAnswer(text=text.strip(), model=settings.openai_model, raw_messages=[])
