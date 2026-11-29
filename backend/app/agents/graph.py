from langgraph.graph import END, StateGraph

from app.agents.nodes import coder_node, planner_node, reproducer_node, verifier_node
from app.agents.state import AgentState

MAX_RETRIES = 5

_compiled_graph = None


def _route_after_verify(state: AgentState) -> str:
    if state.get("verified"):
        return END
    max_retries = state.get("max_retries", MAX_RETRIES)
    if state.get("retry_count", 0) >= max_retries:
        return END
    return "coder"


def build_bug_hunter_graph():
    graph = StateGraph(AgentState)

    graph.add_node("planner", planner_node)
    graph.add_node("reproducer", reproducer_node)
    graph.add_node("coder", coder_node)
    graph.add_node("verifier", verifier_node)

    graph.set_entry_point("planner")
    graph.add_edge("planner", "reproducer")
    graph.add_edge("reproducer", "coder")
    graph.add_edge("coder", "verifier")
    graph.add_conditional_edges(
        "verifier",
        _route_after_verify,
        {
            "coder": "coder",
            END: END,
        },
    )

    return graph.compile()


def get_bug_hunter_app():
    """Lazy singleton — only compiles the graph on first call."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_bug_hunter_graph()
    return _compiled_graph
