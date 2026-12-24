import json

from langchain_core.messages import AIMessage, ToolMessage, SystemMessage, HumanMessage


def sanitize_tool_pairs(messages: list) -> list:
    """删除孤立 ToolMessage / 未完整回复的 tool_calls 组，防止 API 400。"""
    issued = set()
    for m in messages:
        if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
            for tc in m.tool_calls:
                issued.add(tc["id"])

    step1 = []
    for m in messages:
        if isinstance(m, ToolMessage):
            if getattr(m, "tool_call_id", None) in issued:
                step1.append(m)
        else:
            step1.append(m)

    answered = set()
    for m in step1:
        if isinstance(m, ToolMessage):
            answered.add(getattr(m, "tool_call_id", None))

    final = []
    for m in step1:
        if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
            ids = [tc["id"] for tc in m.tool_calls]
            if all(i in answered for i in ids):
                final.append(m)
        else:
            final.append(m)
    return final


def group_by_turn(messages: list) -> tuple[list, list[list]]:
    """按 HumanMessage 切分成轮次组；System 单独保留。"""
    system = [m for m in messages if isinstance(m, SystemMessage)]
    rest = [m for m in messages if not isinstance(m, SystemMessage)]
    groups = []
    cur = []
    for m in rest:
        if isinstance(m, HumanMessage) and cur:
            groups.append(cur)
            cur = [m]
        else:
            cur.append(m)
    if cur:
        groups.append(cur)
    return system, groups


def split_into_atomic_units(messages: list) -> list[list]:
    """把消息切成原子组：AIMessage(tool_calls) + 紧随其后的 ToolMessage 为一组。"""
    units = []
    i = 0
    while i < len(messages):
        m = messages[i]
        if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
            unit = [m]
            i += 1
            while i < len(messages) and isinstance(messages[i], ToolMessage):
                unit.append(messages[i])
                i += 1
            units.append(unit)
        else:
            units.append([m])
            i += 1
    return units


def count_tokens_safe(llm, messages, all_tools) -> int:
    try:
        return llm.get_num_tokens_from_messages(messages, tools=all_tools)
    except Exception:
        char_len = sum(len(str(getattr(m, "content", ""))) + 80 for m in messages)
        tool_overhead = 800
        return char_len // 2 + tool_overhead


def trim_messages_safely(messages: list, llm, all_tools, max_tokens: int = 1800) -> list:
    messages = sanitize_tool_pairs(messages)
    system_msgs, groups = group_by_turn(messages)

    kept_groups = []
    total = count_tokens_safe(llm, system_msgs, all_tools)

    for g in reversed(groups):
        g_tokens = count_tokens_safe(llm, g, all_tools)
        if kept_groups and total + g_tokens > max_tokens:
            break
        kept_groups.append(g)
        total += g_tokens

    kept_groups.reverse()
    result = list(system_msgs)
    for g in kept_groups:
        result.extend(g)

    return sanitize_tool_pairs(result)


def count_message_chars(messages: list) -> int:
    total = 0
    for m in messages:
        content = getattr(m, "content", "")
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, default=str)
        total += len(content)
        tool_calls = getattr(m, "tool_calls", None)
        if tool_calls:
            total += len(json.dumps(tool_calls, ensure_ascii=False, default=str))
    return total