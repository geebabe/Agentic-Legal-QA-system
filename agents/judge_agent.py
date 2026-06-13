"""Sufficiency & contradiction logic."""

import json
import os

import openai

from config import MODEL_NAME, OPENAI_API_KEY, TEMPERATURE
from prompts.agent_prompts import JUDGE_AGENT_PROMPT
from schema.state import AgentState
from utils.trace import detail, step

_client = openai.OpenAI(api_key=OPENAI_API_KEY)
_MAX_ITERATIONS = int(os.getenv("L_MARS_MAX_ITERATIONS", "3"))


def _format_evidence(evidence: list[dict]) -> str:
    parts = []
    for i, chunk in enumerate(evidence, 1):
        breadcrumb = chunk.get("breadcrumb") or chunk.get("chunk_id", "")
        ten = chunk.get("ten") or chunk.get("source", "")
        so_hieu = chunk.get("so_hieu", "")
        tinh_trang = chunk.get("tinh_trang", "không rõ")
        text = chunk.get("text", "")[:600]
        parts.append(
            f"[{i}] {breadcrumb} — {ten} ({so_hieu})\n"
            f"    Hiệu lực: {tinh_trang}\n"
            f"    Nội dung: {text}"
        )
    return "\n\n".join(parts)


def judge_agent(state: AgentState) -> dict:
    """Evaluate whether retrieved evidence is sufficient and consistent."""
    question = state["question"]
    evidence = state.get("evidence") or []
    iteration = state.get("iteration", 0)

    step("Judge", f"Iteration {iteration + 1}/{_MAX_ITERATIONS} — evaluating {len(evidence)} evidence chunks...")

    evidence_text = _format_evidence(evidence) if evidence else "(Chưa có bằng chứng)"
    user_msg = f"Câu hỏi: {question}\n\n=== Bằng chứng ===\n{evidence_text}"

    resp = _client.chat.completions.create(
        model=MODEL_NAME,
        temperature=TEMPERATURE,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": JUDGE_AGENT_PROMPT},
            {"role": "user", "content": user_msg},
        ],
    )

    data = json.loads(resp.choices[0].message.content)
    sufficient = bool(data.get("sufficient", False))
    refinement_notes = data.get("refinement_notes")

    detail(f"Sufficient: {sufficient}")
    if not sufficient and refinement_notes:
        detail(f"Refinement: {refinement_notes}")
    if data.get("contradictions"):
        detail(f"Contradictions: {data['contradictions']}")

    return {
        **state,
        "sufficient": sufficient,
        "contradictions": data.get("contradictions") or [],
        "refinement_notes": refinement_notes,
        "iteration": iteration + 1,
    }
