"""Graph definition & entry point."""

from langgraph.graph import END, StateGraph

from agents.judge_agent import judge_agent
from agents.query_agent import query_agent
from agents.search_agent import search_agent
from agents.summary_agent import summary_agent
from schema.state import AgentState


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
        lambda state: "summary" if state.get("sufficient") else "query",
        {"summary": "summary", "query": "query"},
    )
    graph.add_edge("summary", END)

    return graph


def main() -> None:
    app = build_graph().compile()
    result = app.invoke({"question": "", "messages": []})
    print(result.get("answer", ""))


if __name__ == "__main__":
    main()
