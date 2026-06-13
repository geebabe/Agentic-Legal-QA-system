"""TypedDict for LangGraph state."""

from typing import Annotated, Optional, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    question: str
    queries: list[str]
    evidence: list[dict]
    sufficient: bool
    contradictions: list[str]
    answer: str
    refinement_notes: Optional[str]
    iteration: int
    messages: Annotated[list, add_messages]
