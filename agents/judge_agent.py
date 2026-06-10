"""Sufficiency & contradiction logic."""

from schema.state import AgentState


def judge_agent(state: AgentState) -> AgentState:
    """Evaluate whether retrieved evidence is sufficient and consistent."""
    raise NotImplementedError
