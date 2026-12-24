from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.models.llm import llm
from app.models.state import AgentState
from app.persistence.audit import write_audit


def aggregator_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    results = state.get("worker_results") or []

    last_user = ""
    for m in reversed(state["messages"]):
        if isinstance(m, HumanMessage):
            last_user = m.content if isinstance(m.content, str) else str(m.content)
            break

    lines = [f"- {r['worker']}: {r['result']}" for r in results]
    prompt = [
        SystemMessage(content="你是汇总助手。根据各 worker 结果，用简洁中文回答用户。不要编造。"),
        HumanMessage(content=(
            f"用户请求：{last_user}\n\n"
            f"Worker 结果：\n" + "\n".join(lines)
        )),
    ]

    response = llm.invoke(prompt)
    print("  🧾 [E2] aggregator 汇总完成")
    write_audit(thread_id, "aggregated", {"worker_results": results}, user_id=user_id)

    return {"messages": [response]}