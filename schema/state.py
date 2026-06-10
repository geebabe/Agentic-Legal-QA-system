"""TypedDict for LangGraph state."""

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    question: str
    queries: list[str]
    evidence: list[dict]
    sufficient: bool
    contradictions: list[str]
    answer: str
    messages: Annotated[list, add_messages]
