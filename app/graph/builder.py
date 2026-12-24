from langgraph.graph import StateGraph, END

from app.models.state import AgentState
from app.graph.routing import (
    should_continue,
    after_router,
    after_supervisor,
    after_worker_agent,
    after_tools,
    after_reviewer,
)
from app.graph.nodes.router import router_node
from app.graph.nodes.agent import agent_node
from app.graph.nodes.tools_node import tools_node
from app.graph.nodes.planner import planner_node
from app.graph.nodes.supervisor import supervisor_node
from app.graph.nodes.worker import worker_agent_node
from app.graph.nodes.aggregator import aggregator_node
from app.graph.nodes.coder import coder_node
from app.graph.nodes.reviewer import reviewer_node
from app.graph.nodes.finalize import finalize_node

def build_workflow():
    workflow = StateGraph(AgentState)

    workflow.add_node("router", router_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("worker_agent", worker_agent_node)
    workflow.add_node("aggregator", aggregator_node)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tools_node)
    workflow.add_node("coder", coder_node)
    workflow.add_node("reviewer", reviewer_node)
    workflow.add_node("finalize", finalize_node)

    workflow.set_entry_point("router")

    workflow.add_conditional_edges(
        "router",
        after_router,
        {
            "weather": "agent",
            "memory": "agent",
            "general": "agent",
            "multi": "planner",
            "code": "coder",
        },
    )

    workflow.add_edge("planner", "supervisor")

    workflow.add_conditional_edges(
        "supervisor",
        after_supervisor,
        {
            "worker": "worker_agent",
            "aggregator": "aggregator",
        },
    )

    workflow.add_conditional_edges(
        "worker_agent",
        after_worker_agent,
        {
            "tools": "tools",
            "supervisor": "supervisor",
        },
    )

    workflow.add_conditional_edges(
        "tools",
        after_tools,
        {
            "agent": "agent",
            "worker_agent": "worker_agent",
        },
    )

    workflow.add_conditional_edges(
        "agent",
        should_continue,
        {
            "continue": "tools",
            "end": END,
        },
    )

    workflow.add_edge("aggregator", END)

    workflow.add_edge("coder", "reviewer")
    workflow.add_conditional_edges(
        "reviewer",
        after_reviewer,
        {
            "finalize": "finalize",
            "coder": "coder",
        },
    )
    workflow.add_edge("finalize", END)
    return workflow