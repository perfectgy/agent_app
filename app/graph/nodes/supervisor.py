from copy import deepcopy

from langchain_core.runnables import RunnableConfig

from app.models.state import AgentState
from app.persistence.audit import write_audit


def supervisor_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    plan = deepcopy(state.get("plan") or [])
    pending = next((t for t in plan if t.get("status") == "pending"), None)

    if not pending:
        print("  ✅ [E2] supervisor: 无待执行任务")
        return {"current_task_id": None}

    pending["status"] = "running"
    print(f"  🧑‍✈️ [E2] supervisor 分派：{pending['id']} -> {pending['worker']}")

    write_audit(
        thread_id,
        "supervisor_dispatch",
        {
            "task_id": pending["id"],
            "worker": pending["worker"],
            "instruction": pending["instruction"],
        },
        user_id=user_id,
    )

    return {
        "plan": plan,
        "current_task_id": pending["id"],
        "supervisor_round": (state.get("supervisor_round") or 0) + 1,
        "worker_messages": [],
    }