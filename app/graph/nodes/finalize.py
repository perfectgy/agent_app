from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.models.llm import llm
from app.models.state import AgentState
from app.persistence.audit import write_audit


def _last_human(state: AgentState) -> str:
    for m in reversed(state["messages"]):
        if isinstance(m, HumanMessage):
            return m.content if isinstance(m.content, str) else str(m.content)
    return ""


def finalize_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    requirement = _last_human(state)
    code = state.get("code_artifact", "") or ""
    passed = bool(state.get("review_passed"))
    comments = state.get("review_comments", "") or ""
    rounds = state.get("review_round", 0)

    status = "已通过审查" if passed else f"达到最大审查轮次（{rounds}）仍未完全通过"

    prompt = [
        SystemMessage(content=(
            "你是最终回复助手。根据最终代码和审查结论，用简洁中文回复用户。\n"
            "必须包含最终代码，并说明审查状态。不要编造。"
        )),
        HumanMessage(content=(
            f"用户需求：{requirement}\n\n"
            f"审查状态：{status}\n"
            f"审查意见：\n{comments}\n\n"
            f"最终代码：\n{code}"
        )),
    ]

    response = llm.invoke(prompt)

    print(f"  🧾 [E6] finalize 完成，passed={passed}, rounds={rounds}")
    write_audit(
        thread_id,
        "code_finalized",
        {"passed": passed, "rounds": rounds},
        user_id=user_id,
    )

    return {"messages": [response]}