import time

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.config import (
    RECENT_CHARS_BUDGET,
    MIN_SUMMARIZE_CHARS,
    MIN_SUMMARIZE_MESSAGES,
)
from app.context.summarize import summarize_old_messages
from app.context.trim import (
    sanitize_tool_pairs,
    split_into_atomic_units,
    count_message_chars,
    count_tokens_safe,
)
from app.models.llm import llm
from app.models.state import AgentState
from app.persistence.ltm import is_ltm_ready, ltm_search
from app.tools import tools_for_route


def agent_node(state: AgentState, config: RunnableConfig):
    all_messages = sanitize_tool_pairs(state["messages"])
    system_msgs = [m for m in all_messages if isinstance(m, SystemMessage)]
    rest = [m for m in all_messages if not isinstance(m, SystemMessage)]

    summary = state.get("summary", "") or ""
    summary_upto = state.get("summary_upto", 0) or 0
    if summary_upto > len(rest):
        summary_upto = len(rest)

    tail = rest[summary_upto:]
    units = split_into_atomic_units(tail)

    kept_units = []
    used_chars = 0
    for unit in reversed(units):
        u_chars = count_message_chars(unit)
        if kept_units and used_chars + u_chars > RECENT_CHARS_BUDGET:
            break
        kept_units.append(unit)
        used_chars += u_chars
    kept_units.reverse()

    kept_flat_count = sum(len(u) for u in kept_units)
    recent_start = len(rest) - kept_flat_count
    to_summarize = rest[summary_upto:recent_start]

    new_summary = summary
    new_upto = summary_upto
    to_summarize_chars = count_message_chars(to_summarize)

    should_summarize = (
        len(to_summarize) >= MIN_SUMMARIZE_MESSAGES
        or to_summarize_chars >= MIN_SUMMARIZE_CHARS
    )

    if to_summarize and should_summarize:
        t0 = time.time()
        new_summary = summarize_old_messages(summary, to_summarize)
        new_upto = recent_start
        print(
            f"  🗜️ [C3] 滚动摘要更新：压缩 {len(to_summarize)} 条 / "
            f"{to_summarize_chars} chars，summary_upto {summary_upto} -> {new_upto}，"
            f"耗时 {time.time() - t0:.2f}s"
        )
    elif to_summarize:
        print(
            f"  ⏭️ [C3] 跳过摘要：仅 {len(to_summarize)} 条 / "
            f"{to_summarize_chars} chars，未到阈值"
        )

    base_sys = system_msgs[0].content if system_msgs else "你是一个任务助手。"
    if not isinstance(base_sys, str):
        base_sys = str(base_sys)

    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    memory_block = ""
    if user_id and is_ltm_ready():
        try:
            mem_items = ltm_search(user_id, limit=10)
            print(f"  🧠 [C4] user_id={user_id}, 长期记忆命中={len(mem_items)}")
            if mem_items:
                mem_lines = []
                for item in mem_items:
                    key = getattr(item, "key", "")
                    val_obj = getattr(item, "value", {}) or {}
                    val = (
                        val_obj.get("value", "")
                        if isinstance(val_obj, dict)
                        else str(val_obj)
                    )
                    mem_lines.append(f"- {key}: {val}")
                memory_block = (
                    "\n\n【已知用户长期记忆（可通过 recall_memory 查更多）】\n"
                    + "\n".join(mem_lines)
                )
        except Exception as e:
            print(f"  ⚠️ [C4] 读取长期记忆失败：{e}")

    sys_content = base_sys + memory_block
    if new_summary:
        sys_content += f"\n\n【历史对话摘要（非逐字）】\n{new_summary}"

    prompt_messages = [SystemMessage(content=sys_content)]
    for u in kept_units:
        prompt_messages.extend(u)
    prompt_messages = sanitize_tool_pairs(prompt_messages)

    route = state.get("route", "general") or "general"
    selected_tools = tools_for_route(route)

    print(
        f"\n  🧠 [Node: agent] 模型正在思考... "
        f"route={route}，"
        f"原始消息数：{len(state['messages'])}，本次送入：{len(prompt_messages)}，"
        f"估算 tokens：{count_tokens_safe(llm, prompt_messages, selected_tools)}，"
        f"summary_upto={new_upto}"
    )

    llm_with_tools = llm.bind_tools(selected_tools)
    response = llm_with_tools.invoke(prompt_messages)

    print(f"  🧠 [Node: agent] 模型决定：{'调用工具' if response.tool_calls else '直接回复'}")

    return {
        "messages": [response],
        "summary": new_summary,
        "summary_upto": new_upto,
    }