from app.models.state import AgentState

from app.config import MAX_REVIEW_ROUNDS


def should_continue(state: AgentState):
    last_msg = state["messages"][-1]
    if not getattr(last_msg, "tool_calls", None):
        return "end"
    return "continue"


def after_router(state: AgentState):
    return state.get("route", "general")


def after_supervisor(state: AgentState):
    if state.get("current_task_id"):
        return "worker"
    return "aggregator"


def after_worker_agent(state: AgentState):
    worker_messages = state.get("worker_messages") or []
    if worker_messages and getattr(worker_messages[-1], "tool_calls", None):
        return "tools"
    return "supervisor"


def after_tools(state: AgentState):
    if state.get("route") == "multi" and state.get("current_task_id") is not None:
        return "worker_agent"
    return "agent"


def after_reviewer(state: AgentState):
    if state.get("review_passed"):
        return "finalize"
    if (state.get("review_round") or 0) >= MAX_REVIEW_ROUNDS:
        return "finalize"
    return "coder"