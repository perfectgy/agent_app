from typing import Annotated
from datetime import datetime, timezone

from langchain_core.tools import tool, InjectedToolArg

from app.persistence.ltm import (
    is_ltm_ready,
    ltm_put,
    ltm_search,
)


@tool
def remember_memory(
    key: str,
    value: str,
    user_id: Annotated[str, InjectedToolArg] = "",
) -> dict:
    """写入当前用户的长期偏好或稳定事实。

    Args:
        key: 记忆键名，例如 temperature_unit、preferred_city。
        value: 记忆值，例如 fahrenheit、上海。
    """
    if not user_id:
        return {
            "llm_content": "缺少 user_id，无法写入长期记忆",
            "state_patch": {},
        }
    if not is_ltm_ready():
        return {
            "llm_content": "长期记忆 Store 未初始化",
            "state_patch": {},
        }

    try:
        ltm_put(user_id, key, value)
    except Exception as e:
        return {
            "llm_content": f"写入长期记忆失败：{e}",
            "state_patch": {},
        }

    return {
        "llm_content": f"已记住长期偏好：{key} = {value}",
        "state_patch": {},
    }


@tool
def recall_memory(
    query: str = "",
    user_id: Annotated[str, InjectedToolArg] = "",
) -> dict:
    """按需召回当前用户的长期记忆。

    Args:
        query: 可选关键词；为空则返回该用户的长期记忆列表。
    """
    if not user_id:
        return {
            "llm_content": "缺少 user_id，无法读取长期记忆",
            "state_patch": {},
        }
    if not is_ltm_ready():
        return {
            "llm_content": "长期记忆 Store 未初始化",
            "state_patch": {},
        }

    try:
        items = ltm_search(user_id, limit=50)
    except Exception as e:
        return {
            "llm_content": f"读取长期记忆失败：{e}",
            "state_patch": {},
        }

    q = (query or "").lower()
    lines = []
    for item in items:
        key = getattr(item, "key", "") or ""
        val_obj = getattr(item, "value", {}) or {}
        val = (
            val_obj.get("value", "")
            if isinstance(val_obj, dict)
            else str(val_obj)
        )
        text = f"{key}: {val}"
        if not q or q in text.lower():
            lines.append(text)

    if not lines:
        return {
            "llm_content": "没有找到相关长期记忆。",
            "state_patch": {},
        }

    return {
        "llm_content": "【长期记忆】\n" + "\n".join(f"- {x}" for x in lines),
        "state_patch": {},
    }