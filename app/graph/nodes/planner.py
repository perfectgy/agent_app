from copy import deepcopy

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.models.llm import router_llm
from app.models.schemas import PlanModel
from app.models.state import AgentState
from app.persistence.audit import write_audit


def planner_node(state: AgentState, config: RunnableConfig):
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

    tasks = []
    try:
        decision = router_llm.with_structured_output(PlanModel).invoke(
            [
                SystemMessage(content=(
                    "你是任务规划器。把用户请求拆成 1-3 个可执行任务，只输出 JSON。\n"
                    "可用 worker：\n"
                    "- weather：查天气、温度换算等\n"
                    "- memory：记住长期偏好、查询长期记忆\n"
                    "每个任务 instruction 要具体。"
                )),
                HumanMessage(content=f"用户请求：{last_human}"),
            ],
            config={"tags": ["internal_planner"]},
        )
        tasks = [
            {
                "id": f"task_{i+1}",
                "worker": t.worker,
                "instruction": t.instruction,
                "status": "pending",
                "result": "",
            }
            for i, t in enumerate(decision.tasks)
        ]
    except Exception as e:
        print(f"  ⚠️ [E2] planner fallback: {e}")
        has_weather = any(k in last_human for k in ("天气", "温度", "华氏", "摄氏"))
        has_memory = any(k in last_human for k in ("记住", "以后", "偏好", "记忆"))
        if has_weather:
            tasks.append({
                "id": f"task_{len(tasks)+1}",
                "worker": "weather",
                "instruction": last_human,
                "status": "pending",
                "result": "",
            })
        if has_memory:
            tasks.append({
                "id": f"task_{len(tasks)+1}",
                "worker": "memory",
                "instruction": last_human,
                "status": "pending",
                "result": "",
            })

    print(f"  🗂️ [E2] planner 生成 {len(tasks)} 个任务")
    write_audit(thread_id, "plan_created", {"tasks": tasks}, user_id=user_id)

    return {
        "plan": tasks,
        "current_task_id": None,
        "worker_results": [],
        "supervisor_round": 0,
    }