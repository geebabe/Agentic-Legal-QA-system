"""Graph definition & entry point."""

import argparse
import os

from langgraph.graph import END, StateGraph

from agents.judge_agent import judge_agent
from agents.query_agent import query_agent
from agents.search_agent import search_agent
from agents.summary_agent import summary_agent
from schema.state import AgentState
from utils.trace import detail, step

from dotenv import load_dotenv

load_dotenv()

MAX_ITERATIONS = int(os.getenv("L_MARS_MAX_ITERATIONS", "3"))


def _route_judge(state: AgentState) -> str:
    sufficient = state.get("sufficient")
    iteration = state.get("iteration", 0)
    if sufficient or iteration >= MAX_ITERATIONS:
        reason = "evidence sufficient" if sufficient else f"max iterations ({MAX_ITERATIONS}) reached"
        step("Router", f"→ Summary ({reason})")
        return "summary"
    step("Router", f"→ Query (loop again, iteration {iteration + 1}/{MAX_ITERATIONS})")
    return "query"


def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("query", query_agent)
    graph.add_node("search", search_agent)
    graph.add_node("judge", judge_agent)
    graph.add_node("summary", summary_agent)

    graph.set_entry_point("query")
    graph.add_edge("query", "search")
    graph.add_edge("search", "judge")
    graph.add_conditional_edges(
        "judge",
        _route_judge,
        {"summary": "summary", "query": "query"},
    )
    graph.add_edge("summary", END)

    return graph


def main() -> None:
    parser = argparse.ArgumentParser(description="L-MARS Vietnamese Legal QA")
    parser.add_argument("--question", "-q", default="", help="Vietnamese legal question")
    args = parser.parse_args()

    app = build_graph().compile()
    initial_state: AgentState = {
        "question": args.question,
        "queries": [],
        "evidence": [],
        "sufficient": False,
        "contradictions": [],
        "answer": "",
        "refinement_notes": None,
        "iteration": 0,
        "messages": [],
    }
    result = app.invoke(initial_state)
    print(result.get("answer", ""))


if __name__ == "__main__":
    main()
