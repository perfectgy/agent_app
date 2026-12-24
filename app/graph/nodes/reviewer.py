from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.models.llm import router_llm
from app.models.schemas import ReviewDecision
from app.models.state import AgentState
from app.persistence.audit import write_audit


def _last_human(state: AgentState) -> str:
    for m in reversed(state["messages"]):
        if isinstance(m, HumanMessage):
            return m.content if isinstance(m.content, str) else str(m.content)
    return ""


def reviewer_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    requirement = _last_human(state)
    code = state.get("code_artifact", "") or ""

    prompt = [
        SystemMessage(content=(
            "你是代码审查员。检查代码是否正确、完整、符合用户需求、有基本边界处理。\n"
            "只输出 JSON：passed(是否通过)、issues(问题列表)、summary(一句话结论)。\n"
            "不要放水，但也不要挑无关紧要的风格问题。"
        )),
        HumanMessage(content=(
            f"用户需求：{requirement}\n\n"
            f"待审查代码：\n{code}"
        )),
    ]

    try:
        decision = router_llm.with_structured_output(ReviewDecision).invoke(
            prompt,
            config={"tags": ["internal_reviewer"]},
        )
        passed = bool(decision.passed)
        issues = decision.issues or []
        summary = decision.summary or ""
    except Exception as e:
        passed = False
        issues = [f"审查器异常：{e}"]
        summary = "review fallback"

    comments = summary
    if issues:
        comments += "\n问题：\n" + "\n".join(f"- {i}" for i in issues)

    print(f"  🧐 [E6] reviewer passed={passed}, issues={len(issues)}")
    write_audit(
        thread_id,
        "review_result",
        {
            "round": state.get("review_round", 0),
            "passed": passed,
            "issues": issues,
            "summary": summary,
        },
        user_id=user_id,
    )

    return {
        "review_passed": passed,
        "review_comments": comments,
    }