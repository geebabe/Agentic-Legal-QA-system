"""Structured query generation."""

import json

import openai

from config import MODEL_NAME, OPENAI_API_KEY, TEMPERATURE
from prompts.agent_prompts import QUERY_AGENT_PROMPT
from schema.state import AgentState
from utils.trace import detail, step

_client = openai.OpenAI(api_key=OPENAI_API_KEY)


def query_agent(state: AgentState) -> dict:
    """Generate structured search queries from the user question."""
    question = state["question"]
    refinement_notes = state.get("refinement_notes")
    iteration = state.get("iteration", 0)

    step("Query", f"Iteration {iteration + 1} — generating search queries...")
    if refinement_notes:
        detail(f"Refinement notes: {refinement_notes}")

    user_msg = f"Câu hỏi pháp lý: {question}"
    if refinement_notes:
        user_msg += f"\n\nGhi chú cải thiện từ đánh giá trước: {refinement_notes}"

    resp = _client.chat.completions.create(
        model=MODEL_NAME,
        temperature=TEMPERATURE,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": QUERY_AGENT_PROMPT},
            {"role": "user", "content": user_msg},
        ],
    )

    data = json.loads(resp.choices[0].message.content)
    queries = data.get("queries") or [question]

    detail(f"{len(queries)} queries: {queries}")
    return {**state, "queries": queries}
