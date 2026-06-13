"""Final answer synthesis."""

import openai

from config import MODEL_NAME, OPENAI_API_KEY, TEMPERATURE
from prompts.agent_prompts import SUMMARY_AGENT_PROMPT
from schema.state import AgentState
from utils.trace import detail, step

_client = openai.OpenAI(api_key=OPENAI_API_KEY)


def _format_evidence(evidence: list[dict]) -> str:
    parts = []
    for i, chunk in enumerate(evidence, 1):
        breadcrumb = chunk.get("breadcrumb") or chunk.get("chunk_id", "")
        ten = chunk.get("ten") or chunk.get("source", "")
        so_hieu = chunk.get("so_hieu", "")
        text = chunk.get("text", "")
        parts.append(f"[{i}] {breadcrumb} — {ten} ({so_hieu})\n{text}")
    return "\n\n".join(parts)


def summary_agent(state: AgentState) -> dict:
    """Synthesize a final answer from collected evidence."""
    question = state["question"]
    evidence = state.get("evidence") or []

    step("Summary", f"Synthesizing final answer from {len(evidence)} evidence chunks...")

    evidence_text = _format_evidence(evidence) if evidence else "(Không có bằng chứng)"
    user_msg = (
        f"Câu hỏi: {question}\n\n"
        f"=== Bằng chứng pháp lý ===\n{evidence_text}\n\n"
        "Hãy tổng hợp câu trả lời dựa trên bằng chứng trên."
    )

    resp = _client.chat.completions.create(
        model=MODEL_NAME,
        temperature=TEMPERATURE,
        messages=[
            {"role": "system", "content": SUMMARY_AGENT_PROMPT},
            {"role": "user", "content": user_msg},
        ],
    )

    detail("Answer generated.")
    return {**state, "answer": resp.choices[0].message.content}
