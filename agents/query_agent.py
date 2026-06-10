"""Structured query generation."""

from schema.state import AgentState


def query_agent(state: AgentState) -> AgentState:
    """Generate structured search queries from the user question."""
    raise NotImplementedError
