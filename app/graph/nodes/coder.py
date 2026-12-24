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


def coder_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    requirement = _last_human(state)
    review_comments = state.get("review_comments", "") or ""
    round_no = (state.get("review_round") or 0) + 1

    prompt = [
        SystemMessage(content=(
            "你是代码生成器。根据用户需求生成可运行的 Python 代码。\n"
            "只输出代码和简短说明，不要输出无关内容。\n"
            "如果提供了上一轮审查意见，必须逐条修正。"
        )),
        HumanMessage(content=(
            f"用户需求：{requirement}\n\n"
            f"上一轮审查意见（无则忽略）：\n{review_comments or '无'}"
        )),
    ]

    response = llm.invoke(
        prompt,
        config={"tags": ["internal_coder"]},
    )
    code = response.content or ""

    print(f"  🧑‍💻 [E6] coder 第 {round_no} 轮生成代码，长度={len(code)}")
    write_audit(
        thread_id,
        "code_generated",
        {"round": round_no, "code_preview": code[:200]},
        user_id=user_id,
    )

    return {
        "code_artifact": code,
        "review_round": round_no,
    }