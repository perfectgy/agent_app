from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, convert_to_openai_messages
from langchain_core.runnables import RunnableConfig

from app.models.llm import llm
from app.models.state import AgentState
from app.persistence.audit import write_audit
from app.tools import worker_tools_map
from app.context.trim import sanitize_tool_pairs

import json
    


def worker_agent_node(state: AgentState, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "unknown")
    user_id = (
        state.get("user_id")
        or config.get("configurable", {}).get("user_id", "")
        or ""
    )

    task = next(
        (t for t in (state.get("plan") or []) if t.get("id") == state.get("current_task_id")),
        None,
    )
    if not task:
        return {
            "messages": [AIMessage(content="E2 worker: 找不到当前任务")],
            "current_task_id": None,
        }

    worker = task["worker"]
    tools = worker_tools_map.get(worker, [])
    print(f"  👷 [E2] worker={worker} 执行任务：{task['instruction']}")

    worker_messages = list(state.get("worker_messages") or [])
    completed = state.get("worker_results") or []
    results_block = ""
    if completed:
        lines = [
            f"- {r.get('task_id')} ({r.get('worker')}): {r.get('result', '')}"
            for r in completed
        ]
        results_block = "\n已完成任务结果（供参考）：\n" + "\n".join(lines)

    task_human = HumanMessage(content=(
        f"请执行当前任务：{task['instruction']}{results_block}"
    ))

    prompt_messages = sanitize_tool_pairs([
        SystemMessage(content=(
            f"你是 {worker} worker。只完成当前任务，不要做额外任务。\n"
            "不要宣称完成了其他任务。完成后直接回复结果，不要输出多余解释。\n"
            "保存温度单位时，key 用 temperature_unit，value 必须用规范枚举："
            "fahrenheit 或 celsius，不要存中文。"
        )),
        task_human,
        *worker_messages,
    ])

    response = llm.bind_tools(tools).invoke(
        prompt_messages,
        config={"tags": ["internal_worker"]},
    )

    if response.tool_calls:
        print(f"  👷 [E2] worker={worker} 决定调用工具")
        return {"worker_messages": [*worker_messages, response]}


    content = response.content or ""
    new_plan = []
    for t in state.get("plan") or []:
        if t.get("id") == task["id"]:
            nt = dict(t)
            nt["status"] = "done"
            nt["result"] = content
            new_plan.append(nt)
        else:
            new_plan.append(t)

    new_results = list(state.get("worker_results") or [])
    new_results.append({
        "task_id": task["id"],
        "worker": worker,
        "instruction": task["instruction"],
        "result": content,
    })

    print(f"  ✅ [E2] worker={worker} 完成任务：{content[:80]}")
    write_audit(
        thread_id,
        "worker_completed",
        {"task_id": task["id"], "worker": worker, "result": content},
        user_id=user_id,
    )

    return {
        "plan": new_plan,
        "worker_results": new_results,
        "current_task_id": None,
    }