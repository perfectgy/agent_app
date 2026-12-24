from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.models.llm import router_llm
from app.models.schemas import RouteDecision
from app.models.state import AgentState
from app.persistence.audit import write_audit


def router_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    last_human = ""
    for m in reversed(state["messages"]):
        if isinstance(m, HumanMessage):
            last_human = m.content if isinstance(m.content, str) else str(m.content)
            break

    route = "general"
    reason = "no human message"

    WEATHER_KEYWORDS = ("天气", "气温", "下雨", "晴天", "多少度", "几度", "查天气", "weather")
    MEMORY_KEYWORDS = ("记住", "以后", "偏好", "记忆", "默认")
    CODE_KEYWORDS = ("写代码", "编写", "实现一个", "代码", "程序", "函数", "算法", "脚本", "python")

    if last_human:
        has_weather = any(k in last_human for k in WEATHER_KEYWORDS)
        has_memory = any(k in last_human for k in MEMORY_KEYWORDS)
        has_code = any(k in last_human.lower() for k in CODE_KEYWORDS)

        if has_code and not (has_weather or has_memory):
            route = "code"
            reason = "rule: 命中代码生成关键词"
        elif has_weather and has_memory:
            route = "multi"
            reason = "rule: 同时命中天气查询与记忆指令"
        else:
            prompt = [
                SystemMessage(content=(
                    "你是路由分类器。根据用户最新消息，选择最合适的技能路由，只输出 JSON。\n"
                    "可选 route：\n"
                    "- weather：查询天气、温度、换算温度等\n"
                    "- memory：要求记住偏好、以后默认行为、查询长期记忆\n"
                    "- multi：一次请求同时包含多个任务（例如查天气并要求记住长期偏好）\n"
                    "- general：其他闲聊或通用问题\n"
                    "- code：用户要求写代码、实现函数、编写脚本或程序\n"
                    "如果同时涉及天气和记忆，优先 multi。"
                )),
                HumanMessage(content=f"用户消息：{last_human}"),
            ]
            try:
                decision = router_llm.with_structured_output(RouteDecision).invoke(
                    prompt,
                    config={"tags": ["internal_router"]},
                )
                route = decision.route
                reason = decision.reason
            except Exception as e:
                if has_weather:
                    route = "weather"
                elif has_memory:
                    route = "memory"
                else:
                    route = "general"
                reason = f"fallback: {e}"

            # LLM 仍可能把多任务判成单任务，做一次后置纠正
            if has_weather and has_memory and route != "multi":
                reason = f"post-rule: LLM={route}; {reason}"
                route = "multi"

    print(f"  🧭 [Node: router] route={route}, reason={reason}")

    write_audit(
        thread_id,
        "route_decision",
        {"route": route, "reason": reason},
        user_id=user_id,
    )

    return {"route": route, "route_reason": reason}